import json
import threading
import time
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from psycopg2 import IntegrityError

from odoo.addons.wd_api_integration_core.errors import ApiCoreError
from odoo.addons.wd_api_integration_core.models.api_configuration import ApiCoreConfiguration
from odoo.addons.wd_api_integration_core.models.api_idempotency import (
    OutboundAttemptError, _fingerprint, _key_digest,
)


class TestApiCoreIdempotencyRatePipeline(TransactionCase):
    """验证跨事务幂等、数据库共享限流、双向 Pipeline 和失败审计落库。"""

    TEST_PREFIX = "CC03_TEST_"
    ENDPOINTS = {
        "CC03_IN": ("inbound", "/cc03/test/inbound"),
        "CC03_REPEAT": ("inbound", "/cc03/test/repeat"),
        "CC03_OUT": ("outbound", "/cc03/test/outbound"),
        "CC03_RATE": ("inbound", "/cc03/test/rate"),
        "CC03_SCOPE": ("inbound", "/cc03/test/scoped"),
    }

    @classmethod
    def setUpClass(cls):
        """在独立游标中提交 Core API User/Endpoint，供并发事务真实读取。"""
        super().setUpClass()
        cls.registry = cls.env.registry
        cls.suffix = uuid.uuid4().hex[:10]
        cls.test_prefix = cls.TEST_PREFIX + cls.suffix + "_"
        cls.endpoint_codes = {code: "%s_%s" % (code, cls.suffix) for code in cls.ENDPOINTS}
        cls.fixture_directory = tempfile.TemporaryDirectory(prefix="wd_api_core_cc03_")
        fixture_root = Path(__file__).parent / "fixtures"
        config_root = Path(__file__).parents[1] / "config"
        cls.component_paths = {
            "field_rules": Path(cls.fixture_directory.name) / "field_rules.json",
            "idempotency_rules": Path(cls.fixture_directory.name) / "idempotency_rules.json",
            "rate_limit_rules": Path(cls.fixture_directory.name) / "rate_limit_rules.json",
            "errors": config_root / "errors.json",
        }
        for config_name in ("field_rules", "idempotency_rules", "rate_limit_rules"):
            source = json.loads((fixture_root / ("cc03_%s.json" % config_name)).read_text(encoding="utf-8"))
            source["endpoints"] = {
                cls.endpoint_codes.get(code, code): rule for code, rule in source["endpoints"].items()
            }
            cls.component_paths[config_name].write_text(
                json.dumps(source, ensure_ascii=False, sort_keys=True), encoding="utf-8",
            )
        cls.execution_user_id = cls.env.ref("base.user_admin").id
        cls.endpoint_ids = {}
        cls.scope_ids = {}
        cls.api_user_ids = []
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            scope_model = env["wd.api.core.scope"].sudo()
            for scope_key in ("PROJECT-A", "PROJECT-B"):
                scope = scope_model.create({
                    "scope_type": "project", "scope_key": "%s_%s" % (scope_key, cls.suffix),
                    "name": "%s %s" % (scope_key, cls.suffix),
                })
                cls.scope_ids[scope_key] = scope.id
            endpoint_model = env["wd.api.core.endpoint"].sudo().with_context(
                _wd_api_core_registry_sync=True,
            )
            for template_code, (direction, route) in cls.ENDPOINTS.items():
                code = cls.endpoint_codes[template_code]
                endpoint = endpoint_model.create({
                    "code": code,
                    "name": "CC-03 test %s" % code,
                    "route_path": route + "/" + cls.suffix,
                    "http_method": "POST",
                    "direction": direction,
                    "requires_scope": template_code == "CC03_SCOPE",
                    "scope_type": "project" if template_code == "CC03_SCOPE" else False,
                    "protocol_available": True,
                })
                cls.endpoint_ids[code] = endpoint.id
            api_user = env["wd.api.core.api.user"].sudo().create({
                "name": "CC-03 isolated test client %s" % cls.suffix,
                "execution_user_id": cls.execution_user_id,
                "endpoint_ids": [(6, 0, list(cls.endpoint_ids.values()))],
                "scope_ids": [(6, 0, list(cls.scope_ids.values()))],
            })
            cls.api_user_id = api_user.id
            cls.api_user_ids.append(api_user.id)
            api_user_other = env["wd.api.core.api.user"].sudo().create({
                "name": "CC-03 second isolated client %s" % cls.suffix,
                "execution_user_id": cls.execution_user_id,
                "endpoint_ids": [(6, 0, list(cls.endpoint_ids.values()))],
                "scope_ids": [(6, 0, [cls.scope_ids["PROJECT-A"]])],
            })
            cls.api_user_other_id = api_user_other.id
            cls.api_user_ids.append(api_user_other.id)
            cr.commit()

    @classmethod
    def tearDownClass(cls):
        """清理由独立并发事务提交的专用验收数据，不触碰其他业务记录。"""
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            logs = env["wd.api.core.api.log"].sudo().with_context(_wd_api_core_test_cleanup=True).search([
                ("business_key", "like", cls.test_prefix + "%"),
            ])
            if logs:
                logs.unlink()
            idempotency = env["wd.api.core.idempotency.record"].sudo().with_context(
                _wd_api_core_test_cleanup=True,
            ).search([("business_key", "like", cls.test_prefix + "%")])
            if idempotency:
                idempotency.unlink()
            partners = env["res.partner"].sudo().search([("name", "like", cls.test_prefix + "%")])
            if partners:
                partners.unlink()
            api_users = env["wd.api.core.api.user"].sudo().browse(cls.api_user_ids).exists()
            if api_users:
                api_users.unlink()
            endpoints = env["wd.api.core.endpoint"].sudo().with_context(
                _wd_api_core_registry_sync=True,
            ).browse(list(cls.endpoint_ids.values())).exists()
            if endpoints:
                endpoints.unlink()
            scopes = env["wd.api.core.scope"].sudo().browse(list(cls.scope_ids.values())).exists()
            if scopes:
                scopes.unlink()
            cr.commit()
        cls.fixture_directory.cleanup()
        super().tearDownClass()

    def setUp(self):
        """令统一 Configuration Loader 读取 CC-03 专用 Endpoint Schema 与策略。"""
        super().setUp()
        def fixture_path(_configuration, config_name):
            """让测试中的所有 Worker 读取相同且受校验的静态规则文件。"""
            return self.component_paths[config_name]

        loader_patch = patch.object(ApiCoreConfiguration, "_get_component_configuration_path", new=fixture_path)
        loader_patch.start()
        self.addCleanup(loader_patch.stop)

    def _auth_context(self, endpoint_code, api_user_id=None, scope_ids=None):
        """返回模拟已由 CC-01 Token.authenticate 建立的身份/Endpoint 上下文。"""
        endpoint_code = self.endpoint_codes[endpoint_code]
        if scope_ids is None:
            scope_ids = [self.scope_ids["PROJECT-A"]] if endpoint_code == self.endpoint_codes["CC03_SCOPE"] else []
        return {
            "api_user_id": api_user_id or self.api_user_id,
            "execution_user_id": self.execution_user_id,
            "endpoint_id": self.endpoint_ids[endpoint_code],
            "scope_ids": scope_ids,
        }

    def _run_inbound(self, env, endpoint_code, key, payload, handler, business_key, action="Add",
                     api_user_id=None, scope_ids=None, idempotency_scope=None):
        """从通用 Inbound Pipeline 入口执行一次测试请求。"""
        return env["wd.api.core.pipeline"].execute_inbound(
            self._auth_context(endpoint_code, api_user_id=api_user_id, scope_ids=scope_ids), payload, key, handler,
            request_context={"request_path": "/cc03/test/%s" % endpoint_code},
            business_key=business_key, action=action, idempotency_scope=idempotency_scope,
        )

    def _call_outbound(self, event_key, payload, sender, business_key=None, api_user_id=None, idempotency_scope=None):
        """从通用 Outbound Pipeline 调用真实幂等占位和可观测 Sender。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            result = env["wd.api.core.pipeline"].execute_outbound(
                self.endpoint_codes["CC03_OUT"], event_key, payload, sender,
                request_context={"event_code": "cc03.test.event"},
                api_user_id=api_user_id or self.api_user_id,
                execution_user_id=self.execution_user_id,
                business_key=business_key or (self.test_prefix + event_key),
                idempotency_scope=idempotency_scope,
            )
            cr.rollback()
            return result

    def test_configuration_loader_validates_component_rules_and_fingerprint_normalization(self):
        """配置由统一 Loader 读取；键顺序/无序明细排列不影响稳定 Payload 指纹。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            loader = env["wd.api.core.configuration"]
            self.assertTrue(loader.get_component_config("idempotency_rules"))
            self.assertTrue(loader.get_component_config("rate_limit_rules"))
            first = {"name": "x", "details": [{"sku": "B"}, {"sku": "A"}], "amount": 1.0}
            reordered = {"amount": 1, "details": [{"sku": "A"}, {"sku": "B"}], "name": "x"}
            self.assertNotEqual(_fingerprint(first), _fingerprint(reordered))
            self.assertEqual(_fingerprint(first, ["details"]), _fingerprint(reordered, ["details"]))
            cr.rollback()

    def test_inbound_pipeline_executes_once_replays_result_and_uses_execution_user(self):
        """真实 ORM Handler 只创建一次，并以 API User 关联的 Execution User 留痕。"""
        calls = []
        business_key = self.test_prefix + "IN-ONCE"
        payload = {"name": business_key}

        def handler(execution_env, request_payload, _context):
            """在业务执行身份下创建隔离 Partner 并返回 JSON 响应。"""
            calls.append(1)
            partner = execution_env["res.partner"].create({"name": request_payload["name"]})
            return {"partner_id": partner.id, "create_uid": partner.create_uid.id}

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            first = self._run_inbound(env, "CC03_IN", business_key, payload, handler, business_key)
            second = self._run_inbound(env, "CC03_IN", business_key, payload, handler, business_key)
            self.assertEqual(first["http_status"], 200)
            self.assertFalse(first["idempotency"]["replayed"])
            self.assertTrue(second["idempotency"]["replayed"])
            self.assertEqual(first["body"]["data"], second["body"]["data"])
            self.assertEqual(calls, [1])
            cr.commit()

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            partner = env["res.partner"].sudo().search([("name", "=", business_key)])
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("business_key", "=", business_key), ("direction", "=", "inbound"),
            ])
            self.assertEqual(len(partner), 1)
            self.assertEqual(partner.create_uid.id, self.execution_user_id)
            self.assertEqual(len(record), 1)
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(record.attempt_count, 1)
            cr.rollback()

    def test_inbound_stable_key_isolated_by_api_user_and_authorized_scope(self):
        """相同 Endpoint/稳定键在不同 API User 或授权项目范围内独立防重。"""
        business_key = self.test_prefix + "IN-SCOPED-IDENTITY"
        calls = []

        def handler(execution_env, payload, context):
            """记录业务副作用并返回经 Core 核准的范围身份。"""
            calls.append((context["api_user_id"], tuple(context["scope_ids"])))
            return {"partner_id": 1, "create_uid": self.execution_user_id,
                    "scope_ids": context["scope_ids"]}

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            first = self._run_inbound(
                env, "CC03_IN", business_key, {"name": business_key}, handler, business_key,
                idempotency_scope={"project": "P-1"},
            )
            other_api_user = self._run_inbound(
                env, "CC03_IN", business_key, {"name": business_key}, handler, business_key,
                api_user_id=self.api_user_other_id, idempotency_scope={"project": "P-1"},
            )
            scope_a = self._run_inbound(
                env, "CC03_SCOPE", business_key, {"name": business_key}, handler, business_key,
                scope_ids=[self.scope_ids["PROJECT-A"]],
            )
            scope_b = self._run_inbound(
                env, "CC03_SCOPE", business_key, {"name": business_key}, handler, business_key,
                scope_ids=[self.scope_ids["PROJECT-B"]],
            )
            scope_a_repeat = self._run_inbound(
                env, "CC03_SCOPE", business_key, {"name": business_key}, handler, business_key,
                scope_ids=[self.scope_ids["PROJECT-A"]],
            )
            self.assertFalse(first["idempotency"]["replayed"])
            self.assertFalse(other_api_user["idempotency"]["replayed"])
            self.assertFalse(scope_a["idempotency"]["replayed"])
            self.assertFalse(scope_b["idempotency"]["replayed"])
            self.assertTrue(scope_a_repeat["idempotency"]["replayed"])
            self.assertEqual(len(calls), 4)
            self.assertEqual(scope_a["body"]["data"]["scope_ids"], [self.scope_ids["PROJECT-A"]])
            self.assertEqual(scope_b["body"]["data"]["scope_ids"], [self.scope_ids["PROJECT-B"]])
            cr.commit()

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            records = env["wd.api.core.idempotency.record"].sudo().search([
                ("business_key", "=", business_key), ("direction", "=", "inbound"),
            ])
            self.assertEqual(len(records), 4)
            self.assertEqual(set(records.mapped("api_user_id").ids), {self.api_user_id, self.api_user_other_id})
            self.assertEqual(set(records.mapped("state")), {"succeeded"})
            cr.rollback()

    def test_pipeline_discards_unverified_scope_values_for_global_endpoint(self):
        """不要求 scope 的 Endpoint 不将认证上下文中未授权范围加入稳定键。"""
        business_key = self.test_prefix + "IN-UNVERIFIED-SCOPE"
        calls = []

        def handler(_execution_env, _payload, context):
            """保持响应契约完整，并暴露 Core 传给 Handler 的已验证范围。"""
            calls.append(context["scope_ids"])
            return {"partner_id": 1, "create_uid": self.execution_user_id,
                    "scope_ids": context["scope_ids"]}

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            first = self._run_inbound(
                env, "CC03_IN", business_key, {"name": business_key}, handler, business_key,
                scope_ids=[self.scope_ids["PROJECT-A"]],
            )
            second = self._run_inbound(
                env, "CC03_IN", business_key, {"name": business_key}, handler, business_key,
                scope_ids=[self.scope_ids["PROJECT-B"]],
            )
            self.assertEqual(first["http_status"], 200)
            self.assertTrue(second["idempotency"]["replayed"])
            self.assertEqual(calls, [[]])
            cr.rollback()

    def test_inbound_business_exception_rolls_back_record_and_persists_independent_log(self):
        """Handler 写入后抛业务错误时，业务与幂等一起回滚，API Log 独立提交保留。"""
        business_key = self.test_prefix + "IN-ROLLBACK"
        payload = {"name": business_key}

        def failing_handler(execution_env, request_payload, _context):
            """制造先写 Partner 再失败的事务原子性场景。"""
            execution_env["res.partner"].create({"name": request_payload["name"]})
            raise ApiCoreError("BUS01", "business", "Test business rejection", 400, "diagnostic marker")

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            response = self._run_inbound(env, "CC03_IN", business_key, payload, failing_handler, business_key)
            self.assertEqual(response["http_status"], 400)
            self.assertEqual(response["body"]["error"]["code"], "BUS01")
            cr.rollback()

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.assertFalse(env["res.partner"].sudo().search([("name", "=", business_key)]))
            self.assertFalse(env["wd.api.core.idempotency.record"].sudo().search([
                ("business_key", "=", business_key), ("direction", "=", "inbound"),
            ]))
            log = env["wd.api.core.api.log"].sudo().search([("business_key", "=", business_key)])
            self.assertEqual(len(log), 1)
            self.assertEqual(log.error_code, "BUS01")
            self.assertEqual(log.api_user_id.id, self.api_user_id)
            self.assertEqual(log.execution_user_id.id, self.execution_user_id)
            self.assertIn("diagnostic marker", log.error_details)
            cr.rollback()

        def corrected_handler(execution_env, request_payload, _context):
            """修正后使用相同稳定键重试，证明失败没有留下成功幂等占位。"""
            partner = execution_env["res.partner"].create({"name": request_payload["name"]})
            return {"partner_id": partner.id, "create_uid": partner.create_uid.id}

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            retried = self._run_inbound(env, "CC03_IN", business_key, payload, corrected_handler, business_key)
            self.assertEqual(retried["http_status"], 200)
            cr.commit()
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            partner = env["res.partner"].sudo().search([("name", "=", business_key)])
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("business_key", "=", business_key), ("direction", "=", "inbound"),
            ])
            logs = env["wd.api.core.api.log"].sudo().search([("business_key", "=", business_key)])
            self.assertEqual(len(partner), 1)
            self.assertEqual(partner.create_uid.id, self.execution_user_id)
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(len(logs), 2)
            self.assertEqual(set(logs.mapped("result")), {"error", "success"})
            cr.rollback()

    def test_required_and_type_errors_stop_handler_and_commit_audit_log(self):
        """Required/Type 在 Handler 前拒绝，且完整字段错误在业务回滚后可查询。"""
        handler_calls = []

        def handler(_execution_env, request_payload, _context):
            """若校验顺序错误则留下调用标记。"""
            handler_calls.append(request_payload)
            return {"partner_id": 1, "create_uid": self.execution_user_id}

        cases = [
            (self.test_prefix + "IN-REQ", {}, "REQ01"),
            (self.test_prefix + "IN-TYPE", {"name": 42}, "TYP01"),
        ]
        for business_key, payload, expected_code in cases:
            with self.registry.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                result = self._run_inbound(env, "CC03_IN", business_key, payload, handler, business_key)
                self.assertEqual(result["body"]["error"]["code"], expected_code)
                cr.rollback()
        self.assertFalse(handler_calls)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            logs = env["wd.api.core.api.log"].sudo().search([
                ("business_key", "in", [case[0] for case in cases]),
            ])
            self.assertEqual(set(logs.mapped("error_code")), {"REQ01", "TYP01"})
            self.assertEqual(len(logs), 2)
            cr.rollback()

    def test_repeatable_inbound_executes_identical_payload_each_time(self):
        """JSON 配置声明 repeatable 时，相同请求内容也每次执行且不写 once 记录。"""
        count = []
        key = self.test_prefix + "IN-REPEAT"

        def handler(_execution_env, _payload, _context):
            count.append(1)
            return {"count": len(count)}

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            first = self._run_inbound(env, "CC03_REPEAT", key, {"name": "same"}, handler, key, action="Edit")
            second = self._run_inbound(env, "CC03_REPEAT", key, {"name": "same"}, handler, key, action="Edit")
            self.assertEqual(first["body"]["data"]["count"], 1)
            self.assertEqual(second["body"]["data"]["count"], 2)
            self.assertEqual(first["idempotency"]["record_id"], False)
            self.assertEqual(second["idempotency"]["record_id"], False)
            cr.rollback()

    def test_inbound_concurrent_requests_create_one_partner_and_one_idempotency_result(self):
        """两个独立数据库事务竞争同一稳定键，只允许一个 ORM Handler 产生副作用。"""
        barrier = threading.Barrier(2)
        counter_lock = threading.Lock()
        handler_calls = []
        business_key = self.test_prefix + "IN-CONCURRENT"
        payload = {"name": business_key}

        def worker():
            """模拟 Odoo 对数据库并发异常开启新请求事务后重试。"""
            for retry_index in range(5):
                try:
                    with self.registry.cursor() as cr:
                        # 测试加载期间 Registry 全局锁由主线程持有，子事务沿用已加载 Registry。
                        cr.transaction = api.Transaction(self.registry)
                        env = api.Environment(cr, SUPERUSER_ID, {})
                        if retry_index == 0:
                            barrier.wait(timeout=10)

                        def operation():
                            with counter_lock:
                                handler_calls.append(1)
                            time.sleep(0.15)
                            partner = env["res.partner"].with_user(self.execution_user_id).create({"name": business_key})
                            return {"partner_id": partner.id, "create_uid": partner.create_uid.id}

                        result = env["wd.api.core.idempotency"].execute_inbound(
                            self.endpoint_codes["CC03_IN"], business_key, payload, operation,
                            api_user_id=self.api_user_id, execution_user_id=self.execution_user_id,
                            business_key=business_key, action="Add",
                        )
                        cr.commit()
                        return result
                except (IntegrityError,) + tuple(PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                    if retry_index == 4:
                        raise
            raise AssertionError("concurrent request retry loop exhausted")

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _index: worker(), range(2)))
        self.assertEqual(len(handler_calls), 1)
        self.assertEqual(sum(bool(result["replayed"]) for result in results), 1)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            partner = env["res.partner"].sudo().search([("name", "=", business_key)])
            idem = env["wd.api.core.idempotency.record"].sudo().search([
                ("endpoint_code", "=", self.endpoint_codes["CC03_IN"]), ("direction", "=", "inbound"),
                ("business_key", "=", business_key),
            ])
            self.assertEqual(len(partner), 1)
            self.assertEqual(partner.create_uid.id, self.execution_user_id)
            self.assertEqual(len(idem), 1)
            self.assertEqual(idem.state, "succeeded")
            cr.rollback()

    def test_shared_rate_limit_is_atomic_across_worker_transactions(self):
        """十二个并发事务共享同一固定窗口，数据库原子计数只放行配置的三个名额。"""
        instant = datetime(2026, 12, 3, 4, 5, 6)
        barrier = threading.Barrier(12)

        def worker(_index):
            """每个线程各自打开数据库游标模拟一个独立 Odoo Worker 请求。"""
            with self.registry.cursor() as cr:
                cr.transaction = api.Transaction(self.registry)
                env = api.Environment(cr, SUPERUSER_ID, {})
                barrier.wait(timeout=10)
                result = env["wd.api.core.rate.limiter"].reserve(
                    self.api_user_id, self.endpoint_codes["CC03_RATE"], now=instant,
                )
                cr.rollback()
                return result["allowed"]

        with ThreadPoolExecutor(max_workers=12) as pool:
            allowed = list(pool.map(worker, range(12)))
        self.assertEqual(sum(allowed), 3)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            counters = env["wd.api.core.rate.counter"].sudo().search([
                ("api_user_id", "=", self.api_user_id),
                ("endpoint_code", "=", self.endpoint_codes["CC03_RATE"]),
                ("window_start", "=", datetime(2026, 12, 3, 4, 5, 0)),
            ])
            self.assertEqual(len(counters), 1)
            self.assertEqual(counters.request_count, 12)
            cr.rollback()

    def test_pipeline_limit_rejects_before_handler_and_business_write(self):
        """Pipeline 达到 Endpoint 阈值后返回 RATE01，不调用 Handler 或创建业务记录。"""
        handler_calls = []
        for index in range(4):
            business_key = self.test_prefix + "RATE-PIPE-%s" % index
            payload = {"name": business_key}

            def handler(execution_env, request_payload, _context):
                """仅在限流放行时写入独立测试 Partner。"""
                handler_calls.append(request_payload["name"])
                partner = execution_env["res.partner"].create({"name": request_payload["name"]})
                return {"partner_id": partner.id, "create_uid": partner.create_uid.id}

            with self.registry.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                result = self._run_inbound(
                    env, "CC03_RATE", business_key, payload, handler, business_key,
                )
                if index < 3:
                    self.assertEqual(result["http_status"], 200)
                else:
                    self.assertEqual(result["http_status"], 429)
                    self.assertEqual(result["body"]["error"]["code"], "RATE01")
                cr.commit()

        self.assertEqual(len(handler_calls), 3)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            partners = env["res.partner"].sudo().search([("name", "like", self.test_prefix + "RATE-PIPE-%")])
            self.assertEqual(len(partners), 3)
            denied_log = env["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", self.test_prefix + "RATE-PIPE-3"),
            ])
            self.assertEqual(len(denied_log), 1)
            self.assertEqual(denied_log.error_code, "RATE01")
            cr.rollback()

    def test_rate_counter_retention_cleanup_uses_static_configuration(self):
        """定时清理只删除超过 JSON retention_days 的窗口计数。"""
        old_time = fields.Datetime.to_datetime(fields.Datetime.now()) - timedelta(days=5)
        self.env["wd.api.core.rate.limiter"].reserve(
            self.api_user_id, self.endpoint_codes["CC03_RATE"], now=old_time,
        )
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            old_counters = env["wd.api.core.rate.counter"].sudo().search([
                ("api_user_id", "=", self.api_user_id),
                ("endpoint_code", "=", self.endpoint_codes["CC03_RATE"]),
                ("window_start", "<", fields.Datetime.subtract(fields.Datetime.now(), days=2)),
            ])
            self.assertTrue(old_counters)
            cron = env.ref("wd_api_integration_core.ir_cron_wd_api_core_cleanup_rate_windows")
            self.assertEqual(cron.user_id, env.ref("base.user_root"))
            cron.method_direct_trigger()
            self.assertFalse(old_counters.exists())
            cr.rollback()

    def test_outbound_pipeline_claims_before_send_and_skips_duplicate_success(self):
        """真实 Sender 只执行一次；相同稳定事件成功后不以历史结果伪造新发送。"""
        event_key = self.test_prefix + "OUT-ONCE"
        business_key = self.test_prefix + "OUT-ONCE"
        payload = {"event": "ready", "meta": {"a": 1, "b": 2}}
        sent = []

        def sender(snapshot):
            sent.append(snapshot)
            return {"state": "succeeded", "http_status": 200, "response_payload": {"event": "ready"}}

        first = self._call_outbound(event_key, payload, sender, business_key)
        reordered = {"meta": {"b": 2, "a": 1}, "event": "ready"}
        second = self._call_outbound(event_key, reordered, sender, business_key)
        changed = self._call_outbound(event_key, {"event": "changed"}, sender, business_key)
        self.assertTrue(first["sent"])
        self.assertEqual(first["state"], "succeeded")
        self.assertFalse(second["sent"])
        self.assertEqual(second["state"], "succeeded")
        self.assertFalse(changed["sent"])
        self.assertEqual(changed["state"], "payload_changed")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["event"], "ready")
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("direction", "=", "outbound"), ("business_key", "=", business_key),
            ])
            logs = env["wd.api.core.api.log"].sudo().search([("business_key", "=", business_key)])
            self.assertEqual(len(record), 1)
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(record.attempt_count, 1)
            self.assertEqual(len(logs), 3)
            self.assertEqual(sum(log.result == "success" for log in logs), 1)
            self.assertEqual(sum(log.result == "blocked" for log in logs), 2)
            cr.rollback()

    def test_outbound_known_failure_retries_but_unknown_waits_for_manual_resolution(self):
        """确定失败可按策略重试；UNKNOWN 阻断后续发送，须记录管理员核对再放行。"""
        failed_key = self.test_prefix + "OUT-FAILED"
        failed_calls = []

        def fail_once(snapshot):
            failed_calls.append(snapshot)
            if len(failed_calls) == 1:
                return {
                    "state": "failed", "http_status": 503,
                    "error_code": "SYS01", "error_message": "Remote rejected",
                    "error_details": "known remote rejection",
                }
            return {"state": "succeeded", "http_status": 200, "response_payload": {"event": "retry"}}

        first = self._call_outbound(failed_key, {"event": "retry"}, fail_once)
        second = self._call_outbound(failed_key, {"event": "retry"}, fail_once)
        self.assertEqual(first["state"], "failed")
        self.assertTrue(first["sent"])
        self.assertEqual(second["state"], "succeeded")
        self.assertTrue(second["sent"])
        self.assertEqual(len(failed_calls), 2)

        unknown_key = self.test_prefix + "OUT-UNKNOWN"
        unknown_calls = []

        def uncertain(snapshot):
            unknown_calls.append(snapshot)
            if len(unknown_calls) == 1:
                raise OutboundAttemptError("unknown", "Read timed out", "request may have reached receiver")
            return {"state": "succeeded", "http_status": 200, "response_payload": {"event": "checked"}}

        unknown = self._call_outbound(unknown_key, {"event": "checked"}, uncertain, unknown_key)
        blocked = self._call_outbound(unknown_key, {"event": "checked"}, uncertain, unknown_key)
        self.assertEqual(unknown["state"], "unknown")
        self.assertTrue(unknown["sent"])
        self.assertEqual(blocked["state"], "unknown")
        self.assertFalse(blocked["sent"])
        self.assertEqual(len(unknown_calls), 1)

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            resolved = env["wd.api.core.idempotency"].resolve_unknown(
                self.endpoint_codes["CC03_OUT"], unknown_key, "retry", "Test receiver was checked; permit one explicit retry.",
                api_user_id=self.api_user_id,
            )
            self.assertEqual(resolved["state"], "failed")
            cr.rollback()
        retried = self._call_outbound(unknown_key, {"event": "checked"}, uncertain, unknown_key)
        self.assertEqual(retried["state"], "succeeded")
        self.assertTrue(retried["sent"])
        self.assertEqual(len(unknown_calls), 2)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("direction", "=", "outbound"), ("business_key", "=", unknown_key),
            ])
            resolution_log = env["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", unknown_key), ("event_code", "=", "UNKNOWN_RESOLUTION"),
            ])
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(record.resolution, "retry")
            self.assertEqual(len(resolution_log), 1)
            cr.rollback()

    def test_stale_outbound_claim_becomes_unknown_without_automatic_send(self):
        """超时未完成的发送占位转 UNKNOWN，Cron 只记录核对请求而不重发。"""
        event_key = self.test_prefix + "OUT-STALE"
        business_key = self.test_prefix + "OUT-STALE"
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            endpoint_code = self.endpoint_codes["CC03_OUT"]
            rule = env["wd.api.core.idempotency"]._rules(endpoint_code, "outbound")
            self.assertEqual(rule["processing_timeout_seconds"], 1)
            # 直接用 ORM 建立“进程中断后遗留的占位”夹具，避免 _claim_outbound 的独立事务与
            # TransactionCase TestCursor 保存点模拟相互干扰；占位创建仍走模型服务保护入口。
            stale_started_at = fields.Datetime.subtract(fields.Datetime.now(), seconds=600)
            record = env["wd.api.core.idempotency.record"].sudo().with_context(
                _wd_api_core_idempotency_service=True,
            ).create({
                "endpoint_code": endpoint_code,
                "direction": "outbound",
                "idempotency_key": _key_digest_for_test(endpoint_code, event_key, self.api_user_id),
                "business_key": business_key,
                "api_user_id": self.api_user_id,
                "execution_user_id": self.execution_user_id,
                "request_fingerprint": _fingerprint({"event": "stale"}),
                "request_snapshot": json.dumps({"event": "stale"}),
                "response_json": "null",
                "state": "processing",
                "attempt_count": 1,
                "active_claim_id": "cc03-stale-claim",
                "started_at": stale_started_at,
            })
            age = fields.Datetime.to_datetime(fields.Datetime.now()) - record.started_at
            self.assertGreaterEqual(age.total_seconds(), rule["processing_timeout_seconds"])
            self.assertEqual(record.state, "processing")
            self.assertEqual(record.direction, "outbound")
            changed = env["wd.api.core.idempotency"]._cron_mark_stale_outbound_unknown()
            self.assertEqual(changed, 1)
            cr.commit()
            env.invalidate_all()
            record = env["wd.api.core.idempotency.record"].sudo().browse(record.id)
            logs = env["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", business_key), ("error_code", "=", "IDM02"),
            ])
            self.assertEqual(record.state, "unknown")
            self.assertEqual(len(logs), 1)
            cr.rollback()

    def test_unknown_confirmed_by_operator_never_sends_again(self):
        """人工确认远端已处理后，后续相同事件直接拦截且不再次调用 Sender。"""
        event_key = self.test_prefix + "OUT-UNKNOWN-CONFIRMED"
        business_key = self.test_prefix + "OUT-UNKNOWN-CONFIRMED"
        calls = []

        def uncertain_sender(snapshot):
            """记录可观察的发送次数，并模拟读响应超时。"""
            calls.append(snapshot)
            raise OutboundAttemptError("unknown", "Read timed out", "remote outcome is uncertain")

        first = self._call_outbound(event_key, {"event": "confirmed"}, uncertain_sender, business_key)
        self.assertEqual(first["state"], "unknown")
        self.assertTrue(first["sent"])

        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            resolved = env["wd.api.core.idempotency"].resolve_unknown(
                self.endpoint_codes["CC03_OUT"], event_key, "confirmed",
                "测试接收方已确认本事件成功处理。", api_user_id=self.api_user_id,
            )
            self.assertEqual(resolved["state"], "succeeded")
            cr.rollback()

        repeated = self._call_outbound(event_key, {"event": "confirmed"}, uncertain_sender, business_key)
        self.assertFalse(repeated["sent"])
        self.assertEqual(repeated["state"], "succeeded")
        self.assertEqual(len(calls), 1)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("direction", "=", "outbound"), ("business_key", "=", business_key),
            ])
            resolution_log = env["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", business_key), ("event_code", "=", "UNKNOWN_RESOLUTION"),
            ])
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(record.resolution, "confirmed")
            self.assertEqual(len(resolution_log), 1)
            cr.rollback()

    def test_outbound_concurrent_workers_send_same_event_once(self):
        """两个独立 Worker 同时处理稳定事件时，提交占位保证只有一个 HTTP Sender 执行。"""
        barrier = threading.Barrier(2)
        calls = []
        call_lock = threading.Lock()
        event_key = self.test_prefix + "OUT-CONCURRENT"
        business_key = self.test_prefix + "OUT-CONCURRENT"
        payload = {"event": "concurrent"}

        def worker(_index):
            with self.registry.cursor() as cr:
                cr.transaction = api.Transaction(self.registry)
                env = api.Environment(cr, SUPERUSER_ID, {})
                barrier.wait(timeout=10)

                def sender(snapshot):
                    with call_lock:
                        calls.append(snapshot)
                    time.sleep(0.2)
                    return {"state": "succeeded", "http_status": 200, "response_payload": snapshot}

                result = env["wd.api.core.idempotency"].execute_outbound(
                    self.endpoint_codes["CC03_OUT"], event_key, payload, sender,
                    api_user_id=self.api_user_id, execution_user_id=self.execution_user_id,
                    business_key=business_key,
                )
                cr.rollback()
                return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, range(2)))
        self.assertEqual(len(calls), 1)
        self.assertEqual(sum(bool(result["sent"]) for result in results), 1)
        self.assertIn("processing", {result["state"] for result in results} | {"succeeded"})
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            record = env["wd.api.core.idempotency.record"].sudo().search([
                ("direction", "=", "outbound"), ("business_key", "=", business_key),
            ])
            self.assertEqual(len(record), 1)
            self.assertEqual(record.state, "succeeded")
            self.assertEqual(record.attempt_count, 1)
            cr.rollback()

    def test_outbound_stable_event_isolated_by_subscription_scope(self):
        """同一 API User 的同一事件键可在两个独立订阅范围各发送一次。"""
        event_key = self.test_prefix + "OUT-SCOPED"
        business_key = self.test_prefix + "OUT-SCOPED"
        calls = []

        def sender(snapshot):
            calls.append(snapshot)
            return {"state": "succeeded", "http_status": 200, "response_payload": snapshot}

        scope_a = {"project": self.scope_ids["PROJECT-A"]}
        scope_b = {"project": self.scope_ids["PROJECT-B"]}
        first = self._call_outbound(event_key, {"event": "done"}, sender, business_key,
                                    idempotency_scope=scope_a)
        second = self._call_outbound(event_key, {"event": "done"}, sender, business_key,
                                     idempotency_scope=scope_b)
        repeated_a = self._call_outbound(event_key, {"event": "done"}, sender, business_key,
                                         idempotency_scope=scope_a)
        self.assertTrue(first["sent"])
        self.assertTrue(second["sent"])
        self.assertFalse(repeated_a["sent"])
        self.assertEqual(len(calls), 2)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            records = env["wd.api.core.idempotency.record"].sudo().search([
                ("endpoint_code", "=", self.endpoint_codes["CC03_OUT"]),
                ("direction", "=", "outbound"), ("business_key", "=", business_key),
            ])
            self.assertEqual(len(records), 2)
            self.assertEqual(set(records.mapped("state")), {"succeeded"})
            self.assertEqual(set(records.mapped("api_user_id").ids), {self.api_user_id})
            cr.rollback()

    def test_audit_and_idempotency_records_are_read_only_to_administrators(self):
        """Core 管理员可以查询运行记录，但不能通过 ORM 修改或删除审计状态。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            result = env["wd.api.core.idempotency"].execute_inbound(
                self.endpoint_codes["CC03_IN"], self.test_prefix + "READONLY", {"name": "readonly"},
                lambda: {"partner_id": 1, "create_uid": self.execution_user_id},
                api_user_id=self.api_user_id, execution_user_id=self.execution_user_id,
                business_key=self.test_prefix + "READONLY", action="Add",
            )
            record = env["wd.api.core.idempotency.record"].sudo().browse(result["record_id"])
            admin = env.ref("base.user_admin")
            with self.assertRaises(AccessError):
                record.with_user(admin).write({"state": "failed"})
            with self.assertRaises(AccessError):
                record.sudo().unlink()
            cr.rollback()


def _key_digest_for_test(endpoint_code, event_key, api_user_id=False, scope=None):
    """按 Core 的稳定键作用域生成测试占位摘要，避免复制存储密钥实现。"""
    return _key_digest(endpoint_code, "outbound", event_key, api_user_id=api_user_id, scope=scope)
