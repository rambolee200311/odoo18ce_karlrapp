import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlsplit

import requests
from odoo import SUPERUSER_ID, api, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase


class _MockWebhookHandler(BaseHTTPRequestHandler):
    """以真实本地 HTTP 接收端记录 Webhook 请求并可控模拟结果。"""

    requests = []
    response_status = 200
    response_delay = 0
    lock = threading.Lock()

    def do_POST(self):
        """保存收到的路径、Header 与 JSON Body 后返回可配置的 HTTP 状态。"""
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        with self.lock:
            self.requests.append({
                "path": self.path,
                "headers": dict(self.headers.items()),
                "body": json.loads(body.decode("utf-8")),
            })
            status = self.response_status
            delay = self.response_delay
        if delay:
            time.sleep(delay)
        response = b'{"accepted":true}'
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)
        except (BrokenPipeError, ConnectionResetError):
            # Read-timeout 场景中客户端会先关闭连接，属于预期的 UNKNOWN 模拟条件。
            return

    def log_message(self, format_string, *args):
        """避免测试 HTTP Server 将请求内容写入全局标准输出。"""
        return


class TestApiCoreWebhookOutbox(TransactionCase):
    """使用真实 ORM、独立事务与本地 HTTP 接收端验证 Webhook/Outbox。"""

    TEST_PREFIX = "CC04_TEST_"

    @classmethod
    def _request_handler(cls, session, prepared_request, **kwargs):
        """只放行本测试创建的 loopback HTTP Mock，其他外部请求仍由 Odoo 拦截。"""
        if urlsplit(prepared_request.url).hostname == "127.0.0.1":
            from odoo.tests.common import _super_send

            return _super_send(session, prepared_request, **kwargs)
        return super()._request_handler(session, prepared_request, **kwargs)

    @classmethod
    def setUpClass(cls):
        """建立独立身份、Scope 及真实 HTTP Mock，供提交后投递事务读取。"""
        super().setUpClass()
        cls.registry = cls.env.registry
        cls.suffix = uuid.uuid4().hex[:10]
        cls.prefix = cls.TEST_PREFIX + cls.suffix + "_"
        cls.http_server = ThreadingHTTPServer(("127.0.0.1", 0), _MockWebhookHandler)
        cls.http_server.daemon_threads = True
        cls.http_thread = threading.Thread(target=cls.http_server.serve_forever, daemon=True)
        cls.http_thread.start()
        cls.mock_url = "http://127.0.0.1:%s" % cls.http_server.server_address[1]
        cls.event_code = "test.webhook.%s" % cls.suffix
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            env["wd.api.core.event.type"].sudo().with_context(
                _wd_api_core_registry_sync=True,
            ).create({
                "event_code": cls.event_code,
                "schema_version": "1",
                "name": "CC-04 Webhook Test Event",
                "description": "Test-only Event Type; no business event is owned by API Core.",
                "protocol_available": True,
            })
            cr.commit()
        cls.endpoint_id = cls.env["wd.api.core.endpoint"].sudo().search([
            ("code", "=", "WEBHOOK_DELIVERY"),
        ], limit=1).id
        cls.event_type_id = cls.env["wd.api.core.event.type"].sudo().search([
            ("event_code", "=", cls.event_code), ("schema_version", "=", "1"),
        ], limit=1).id
        if not cls.endpoint_id or not cls.event_type_id:
            raise AssertionError("Webhook Registry definitions must be synchronized before CC-04 tests run.")
        cls.api_user_id = False
        cls.publisher_user_id = False
        cls.publisher_original_group_ids = []
        cls.scope_id = False
        cls.unused_scope_ids = []
        cls.credential_parameter = "wd_api_core_test_credential_%s" % cls.suffix
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            publisher = env.ref("base.user_admin").sudo()
            cls.publisher_original_group_ids = publisher.groups_id.ids
            publisher.write({
                "groups_id": [(4, env.ref("wd_api_integration_core.group_api_core_admin").id)],
            })
            scope = env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": cls.prefix + "PROJECT", "name": cls.prefix + "Project",
            })
            api_user = env["wd.api.core.api.user"].sudo().create({
                "name": cls.prefix + "Target API User",
                "execution_user_id": env.ref("base.user_admin").id,
                "endpoint_ids": [(6, 0, [cls.endpoint_id])],
                "scope_ids": [(6, 0, [scope.id])],
            })
            env["ir.config_parameter"].sudo().set_param(cls.credential_parameter, "cc04-test-secret")
            cls.publisher_user_id = publisher.id
            cls.scope_id = scope.id
            cls.api_user_id = api_user.id
            cr.commit()

    @classmethod
    def tearDownClass(cls):
        """只清理 CC-04 自有测试记录，保留其他 Core 与用户数据。"""
        cls.http_server.shutdown()
        cls.http_server.server_close()
        cls.http_thread.join(timeout=5)
        with cls.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            logs = env["wd.api.core.api.log"].sudo().with_context(_wd_api_core_test_cleanup=True).search([
                ("business_key", "like", cls.prefix + "%"),
            ])
            logs.unlink()
            idempotency = env["wd.api.core.idempotency.record"].sudo().with_context(
                _wd_api_core_test_cleanup=True,
            ).search([("business_key", "like", cls.prefix + "%")])
            idempotency.unlink()
            deliveries = env["wd.api.core.webhook.delivery"].sudo().with_context(
                _wd_api_core_test_cleanup=True,
            ).search([("business_key", "like", cls.prefix + "%")])
            deliveries.unlink()
            events = env["wd.api.core.webhook.event"].sudo().with_context(
                _wd_api_core_test_cleanup=True,
            ).search([("business_key", "like", cls.prefix + "%")])
            events.unlink()
            subscriptions = env["wd.api.core.webhook.subscription"].sudo().search([
                ("name", "like", cls.prefix + "%"),
            ])
            subscriptions.unlink()
            partners = env["res.partner"].sudo().search([("name", "like", cls.prefix + "%")])
            partners.unlink()
            env["wd.api.core.api.user"].sudo().browse(cls.api_user_id).exists().unlink()
            env["wd.api.core.scope"].sudo().browse(cls.scope_id).exists().unlink()
            env["wd.api.core.scope"].sudo().browse(cls.unused_scope_ids).exists().unlink()
            publisher = env["res.users"].sudo().browse(cls.publisher_user_id).exists()
            if publisher:
                publisher.write({"groups_id": [(6, 0, cls.publisher_original_group_ids)]})
            credential = env["ir.config_parameter"].sudo().search([
                ("key", "=", cls.credential_parameter),
            ])
            credential.unlink()
            env["wd.api.core.event.type"].sudo().with_context(
                _wd_api_core_registry_sync=True,
            ).search([("event_code", "=", cls.event_code)]).unlink()
            cr.commit()
        super().tearDownClass()

    def setUp(self):
        """为每项测试建立独立 Scope 并重置本地 HTTP 接收端的可观察状态。"""
        super().setUp()
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            scope = env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": self.prefix + uuid.uuid4().hex,
                "name": self.prefix + "Isolated Test Scope",
            })
            env["wd.api.core.api.user"].sudo().browse(self.api_user_id).write({
                "scope_ids": [(4, scope.id)],
            })
            cr.commit()
        self.current_scope_id = scope.id
        self.unused_scope_ids.append(scope.id)
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.requests.clear()
            _MockWebhookHandler.response_status = 200
            _MockWebhookHandler.response_delay = 0

    def _create_subscription(self, name, mode="automatic", timeout=5, scope_id=None):
        """在已提交事务中配置测试订阅，供真实投递游标验证。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            if scope_id:
                selected_scope_id = scope_id
            else:
                selected_scope_id = env["wd.api.core.scope"].sudo().create({
                    "scope_type": "project", "scope_key": self.prefix + uuid.uuid4().hex,
                    "name": self.prefix + "Subscription Scope",
                }).id
                self.unused_scope_ids.append(selected_scope_id)
            env["wd.api.core.api.user"].sudo().browse(self.api_user_id).write({
                "scope_ids": [(4, selected_scope_id)],
            })
            subscription = env["wd.api.core.webhook.subscription"].sudo().create({
                "name": self.prefix + name,
                "event_type_id": self.event_type_id,
                "endpoint_id": self.endpoint_id,
                "api_user_id": self.api_user_id,
                "scope_ids": [(6, 0, [selected_scope_id])],
                "mode": mode,
                "target_url": self.mock_url + "/" + name,
                "credential_parameter": self.credential_parameter,
                "auth_header_name": "X-Api-Key",
                "timeout_seconds": timeout,
            })
            record_id = subscription.id
            cr.commit()
        self.current_scope_id = selected_scope_id
        return record_id

    def _publish(self, business_key, payload, event_key=None, scope_ids=None):
        """以有发布权限的业务身份原子写入 Partner、Event 与匹配 Delivery。"""
        event_key = event_key or self.prefix + uuid.uuid4().hex
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            partner = env["res.partner"].create({"name": self.prefix + business_key})
            event = env["wd.api.core.webhook.service"].publish_event(
                event_code=self.event_code,
                event_key=event_key,
                business_model="res.partner",
                business_record_id=partner.id,
                business_key=self.prefix + business_key,
                payload=payload,
                scope_ids=scope_ids or [self.current_scope_id],
            )
            delivery_ids = event.delivery_ids.ids
            partner_id, event_id = partner.id, event.id
            cr.commit()
        return partner_id, event_id, delivery_ids

    def _read_delivery(self, delivery_id):
        """从新 ORM 事务读取已经提交的投递状态与固定快照。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            delivery = env["wd.api.core.webhook.delivery"].browse(delivery_id)
            values = {
                "state": delivery.state,
                "payload": json.loads(delivery.payload_snapshot),
                "attempt_count": delivery.attempt_count,
                "response": delivery.response_payload,
                "http_status": delivery.last_http_status,
                "error_code": delivery.error_code,
                "error_message": delivery.error_message,
                "error_details": delivery.error_details,
                "idempotency_id": delivery.idempotency_record_id.id,
            }
        return values

    def _dispatch_manual(self, delivery_id):
        """通过人工 UI 按钮入口执行一次 Delivery，而非直接调用 HTTP Sender。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            action = env["wd.api.core.webhook.delivery"].browse(delivery_id).action_send()
            cr.commit()
        return action

    def _dispatch_cron(self, delivery_ids=None):
        """通过真实 Cron 方法执行队列；可限定本测试的已提交记录以隔离其他数据。"""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            result = env["wd.api.core.webhook.service"]._cron_dispatch_automatic(
                delivery_ids=delivery_ids,
            )
            cr.commit()
        return result

    def _received_requests(self):
        """返回线程安全的 Mock HTTP 实际接收请求副本。"""
        with _MockWebhookHandler.lock:
            return list(_MockWebhookHandler.requests)

    def test_business_fact_event_delivery_commit_together_then_send_after_commit(self):
        """未提交事务对投递 Worker 不可见；提交后真实 HTTP 收到固定快照。"""
        self._create_subscription("commit")
        event_key = self.prefix + "COMMIT"
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            partner = env["res.partner"].create({"name": self.prefix + "CommitPartner"})
            event = env["wd.api.core.webhook.service"].publish_event(
                self.event_code, event_key, "res.partner", partner.id, self.prefix + "COMMIT",
                {"event": self.event_code, "partner": partner.name}, [self.current_scope_id],
            )
            self.assertEqual(len(event.delivery_ids), 1)
            delivery_id = event.delivery_ids.id
            with self.registry.cursor() as check_cr:
                check_env = api.Environment(check_cr, SUPERUSER_ID, {})
                self.assertFalse(check_env["wd.api.core.webhook.event"].search([("event_key", "=", event_key)]))
                claim = check_env["wd.api.core.webhook.service"]._claim_delivery(delivery_id, manual=False)
                self.assertEqual(claim.get("reason"), "delivery_not_committed")
            self.assertEqual(self._received_requests(), [])
            cr.commit()
        dispatch_results = self._dispatch_cron([delivery_id])
        delivery_state = self._read_delivery(delivery_id)
        self.assertEqual(
            len(self._received_requests()), 1,
            "Cron results=%r; Delivery=%r" % (dispatch_results, delivery_state),
        )
        request = self._received_requests()[0]
        self.assertEqual(request["body"], {"event": self.event_code, "partner": self.prefix + "CommitPartner"})
        self.assertEqual(request["headers"]["X-Api-Key"], "cc04-test-secret")
        with self.registry.cursor() as cr:
            logs = api.Environment(cr, SUPERUSER_ID, {})["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", self.prefix + "COMMIT"),
            ])
            self.assertTrue(logs)
            self.assertNotIn("cc04-test-secret", " ".join([logs[0].request_payload or "", logs[0].response_payload or ""]))

    def test_rolled_back_business_fact_rolls_back_event_and_delivery(self):
        """业务 ORM 写入、Event 与 Delivery 同事务回滚，不遗留可发送任务。"""
        self._create_subscription("rollback")
        event_key = self.prefix + "ROLLBACK"
        partner_name = self.prefix + "RollbackPartner"
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            partner = env["res.partner"].create({"name": partner_name})
            env["wd.api.core.webhook.service"].publish_event(
                self.event_code, event_key, "res.partner", partner.id, self.prefix + "ROLLBACK",
                {"event": self.event_code}, [self.current_scope_id],
            )
            cr.rollback()
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.assertFalse(env["res.partner"].search([("name", "=", partner_name)]))
            self.assertFalse(env["wd.api.core.webhook.event"].search([("event_key", "=", event_key)]))
            self.assertFalse(env["wd.api.core.webhook.delivery"].search([("business_key", "=", self.prefix + "ROLLBACK")]))
        self.assertEqual(self._received_requests(), [])

    def test_stable_event_key_reuses_same_snapshot_and_rejects_changed_payload(self):
        """同一业务 Event Key 同 Payload 复用既有 Event；不同 Payload 不覆盖历史快照。"""
        self._create_subscription("stable")
        event_key = self.prefix + "STABLE"
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            partner = env["res.partner"].create({"name": self.prefix + "StablePartner"})
            service = env["wd.api.core.webhook.service"]
            values = (self.event_code, event_key, "res.partner", partner.id, self.prefix + "STABLE")
            first = service.publish_event(*values, {"event": "stable"}, [self.current_scope_id])
            second = service.publish_event(*values, {"event": "stable"}, [self.current_scope_id])
            self.assertEqual(first.id, second.id)
            self.assertEqual(len(first.delivery_ids), 1)
            with self.assertRaises(ValidationError):
                service.publish_event(*values, {"event": "changed"}, [self.current_scope_id])
            cr.commit()
        self.assertEqual(self._received_requests(), [])

    def test_manual_subscription_waits_for_button_and_automatic_subscription_sends(self):
        """Manual Delivery 不被 Cron 发送，管理员按钮执行真实 HTTP；Automatic 由 Cron 发送。"""
        self._create_subscription("manual", mode="manual")
        _partner_id, _event_id, manual_ids = self._publish("MANUAL", {"event": "manual", "quantity": 2})
        self.assertEqual(len(manual_ids), 1)
        self._dispatch_cron(manual_ids)
        self.assertEqual(self._received_requests(), [])
        self._dispatch_manual(manual_ids[0])
        self.assertEqual(len(self._received_requests()), 1)
        self.assertEqual(self._read_delivery(manual_ids[0])["state"], "succeeded")

        self._create_subscription("automatic", mode="automatic")
        _partner_id, _event_id, auto_ids = self._publish("AUTO", {"event": "automatic"})
        self.assertEqual(len(auto_ids), 1)
        self._dispatch_cron(auto_ids)
        self.assertEqual(len(self._received_requests()), 2)
        self.assertEqual(self._read_delivery(auto_ids[0])["state"], "succeeded")

    def test_fixed_payload_survives_source_change_and_no_subscription_backfill(self):
        """投递读取固定事件快照；订阅创建后不回补此前无订阅的 Event。"""
        unused_scope_id = False
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            unused_scope_id = env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": self.prefix + "UNSUBSCRIBED",
                "name": self.prefix + "Unused scope",
            }).id
            cr.commit()
        self.unused_scope_ids.append(unused_scope_id)
        _partner_id, event_id, no_delivery_ids = self._publish(
            "NO-SUBSCRIPTION", {"event": "no-subscription"}, scope_ids=[unused_scope_id],
        )
        self.assertEqual(no_delivery_ids, [])
        self._create_subscription("late", scope_id=unused_scope_id)
        self._dispatch_cron([])
        self.assertEqual(self._received_requests(), [])
        with self.registry.cursor() as cr:
            event = api.Environment(cr, SUPERUSER_ID, {})["wd.api.core.webhook.event"].browse(event_id)
            self.assertFalse(event.delivery_ids)

        subscription_id = self._create_subscription("snapshot")
        partner_id, _event_id, delivery_ids = self._publish("SNAPSHOT", {"business_value": "original"})
        self.assertEqual(len(delivery_ids), 1)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            env["res.partner"].browse(partner_id).write({"name": "changed after event"})
            env["wd.api.core.webhook.subscription"].browse(subscription_id).write({
                "target_url": self.mock_url + "/changed-after-event",
            })
            cr.commit()
        self._dispatch_cron(delivery_ids)
        request = self._received_requests()[-1]
        self.assertEqual(request["path"], "/snapshot", "已有 Delivery 必须保留创建时的 Endpoint URL。")
        self.assertEqual(request["body"], {"business_value": "original"})
        self.assertEqual(self._read_delivery(delivery_ids[0])["payload"], {"business_value": "original"})

    def test_http_failure_allows_manual_retry_without_rolling_back_business_fact(self):
        """HTTP 4xx 是确定失败，Delivery 可人工重试且业务事实继续存在。"""
        self._create_subscription("retry")
        _partner_id, _event_id, delivery_ids = self._publish("RETRY", {"event": "retry", "line": 1})
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_status = 400
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "failed")
        self._dispatch_cron(delivery_ids)
        self.assertEqual(len(self._received_requests()), 1)
        with self.registry.cursor() as cr:
            self.assertTrue(api.Environment(cr, SUPERUSER_ID, {})["res.partner"].search([
                ("name", "=", self.prefix + "RETRY"),
            ]))
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_status = 200
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "succeeded")
        requests = self._received_requests()
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0]["body"], requests[1]["body"])
        self.assertEqual(self._read_delivery(delivery_ids[0])["attempt_count"], 2)

    def test_connect_timeout_is_a_known_failure_and_can_be_manually_retried(self):
        """连接建立前超时归为确定失败，只有人工重试才再次发送。"""
        self._create_subscription("connect-timeout")
        _partner_id, _event_id, delivery_ids = self._publish(
            "CONNECT-TIMEOUT", {"event": "connect-timeout"},
        )
        sender_path = "odoo.addons.wd_api_integration_core.models.api_webhook_service.requests.post"
        with patch(sender_path, side_effect=requests.exceptions.ConnectTimeout("mock connect timeout")) as sender:
            self._dispatch_manual(delivery_ids[0])
            self.assertEqual(sender.call_count, 1)
            self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "failed")
            self._dispatch_cron(delivery_ids)
            self.assertEqual(sender.call_count, 1, "确定失败不得由 Cron 自动重试。")
        self.assertEqual(self._received_requests(), [])

        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(len(self._received_requests()), 1)
        delivery = self._read_delivery(delivery_ids[0])
        self.assertEqual(delivery["state"], "succeeded")
        self.assertEqual(delivery["attempt_count"], 2)
        with self.registry.cursor() as cr:
            logs = api.Environment(cr, SUPERUSER_ID, {})["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", self.prefix + "CONNECT-TIMEOUT"),
            ])
            self.assertEqual(len(logs), 2)
            self.assertEqual({log.result for log in logs}, {"error", "success"})

    def test_http_5xx_is_unknown_and_never_automatically_resent(self):
        """HTTP 5xx 可能发生远端处理，必须保留 UNKNOWN 且不能自动再次发送。"""
        self._create_subscription("http-5xx")
        _partner_id, _event_id, delivery_ids = self._publish("HTTP-5XX", {"event": "server-error"})
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_status = 503

        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(len(self._received_requests()), 1)
        delivery = self._read_delivery(delivery_ids[0])
        self.assertEqual(delivery["state"], "unknown")
        self.assertEqual(delivery["http_status"], 503)
        self.assertEqual(delivery["error_code"], "HTTP503")

        self._dispatch_cron(delivery_ids)
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(len(self._received_requests()), 1)
        with self.registry.cursor() as cr:
            logs = api.Environment(cr, SUPERUSER_ID, {})["wd.api.core.api.log"].sudo().search([
                ("business_key", "=", self.prefix + "HTTP-5XX"),
                ("http_status", "=", 503),
            ])
            self.assertEqual(len(logs), 1, "UNKNOWN 后的重复触发不能产生第二次 HTTP 请求日志。")
            self.assertEqual(logs.result, "unknown")

    def test_unknown_result_is_never_automatically_resent_and_needs_resolution(self):
        """Read timeout becomes UNKNOWN; Cron/button do not send until recorded reconciliation. """
        self._create_subscription("unknown", timeout=1)
        _partner_id, _event_id, delivery_ids = self._publish("UNKNOWN", {"event": "unknown"})
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_delay = 2
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "unknown")
        self.assertEqual(len(self._received_requests()), 1)
        self._dispatch_cron(delivery_ids)
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(len(self._received_requests()), 1)

        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            wizard = env["wd.api.core.webhook.unknown.wizard"].create({
                "delivery_id": delivery_ids[0], "decision": "retry", "note": "本地 Mock 明确接收并记录了请求，测试场景人工选择允许重试。",
            })
            wizard.action_resolve()
            cr.commit()
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_delay = 0
        self._dispatch_manual(delivery_ids[0])
        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "succeeded")
        self.assertEqual(len(self._received_requests()), 2)

    def test_stale_processing_delivery_becomes_unknown_without_automatic_send(self):
        """进程中断留下的旧发送占位由真实 Cron 标为 UNKNOWN，绝不自动补发。"""
        self._create_subscription("stale-processing")
        _partner_id, _event_id, delivery_ids = self._publish(
            "STALE-PROCESSING", {"event": "stale-processing"},
        )
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            delivery = env["wd.api.core.webhook.delivery"].browse(delivery_ids[0]).sudo().with_context(
                _wd_api_core_webhook_service=True,
            )
            delivery.write({
                "state": "processing",
                "started_at": fields.Datetime.subtract(fields.Datetime.now(), seconds=600),
            })
            # Cron 使用独立事务读取；先提交模拟进程中断后留下的发送占位。
            cr.commit()
            env.ref("wd_api_integration_core.ir_cron_wd_api_core_webhook_reconcile").method_direct_trigger()
            cr.commit()

        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "unknown")
        self._dispatch_cron(delivery_ids)
        self.assertEqual(self._received_requests(), [])

    def test_concurrent_manual_clicks_send_one_http_request(self):
        """两个独立事务同时点击同一 Delivery，数据库占位只允许一次 HTTP。"""
        self._create_subscription("concurrent")
        _partner_id, _event_id, delivery_ids = self._publish("CONCURRENT", {"event": "concurrent"})
        with _MockWebhookHandler.lock:
            _MockWebhookHandler.response_delay = 1

        def dispatch():
            """每个线程使用独立 Odoo 数据库事务模拟不同 Worker。"""
            with self.registry.cursor() as cr:
                # 模块测试期间 Registry 全局锁由主线程持有，子事务复用已加载 Registry。
                cr.transaction = api.Transaction(self.registry)
                env = api.Environment(cr, self.publisher_user_id, {})
                result = env["wd.api.core.webhook.service"].sudo().dispatch_delivery(delivery_ids[0], manual=True)
                cr.commit()
                return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _item: dispatch(), range(2)))
        self.assertEqual(len(self._received_requests()), 1)
        self.assertEqual(self._read_delivery(delivery_ids[0])["state"], "succeeded")
        self.assertEqual(self._read_delivery(delivery_ids[0])["attempt_count"], 1)

    def test_publisher_authorization_and_dashboard_entry(self):
        """发布操作需要明确组授权，Core 管理 Dashboard 展示实际 Delivery 计数。"""
        with self.assertRaises(AccessError):
            self.env["wd.api.core.webhook.service"].with_user(self.env.ref("base.public_user")).publish_event(
                self.event_code, self.prefix + "UNAUTHORIZED", "res.partner", 1,
                self.prefix + "UNAUTHORIZED", {"event": "denied"}, [self.current_scope_id],
            )
        with self.registry.cursor() as cr:
            env = api.Environment(cr, self.publisher_user_id, {})
            action = env["wd.api.core.webhook.dashboard"].action_open_dashboard()
            self.assertEqual(action["res_model"], "wd.api.core.webhook.dashboard")
            dashboard = env["wd.api.core.webhook.dashboard"].browse(action["res_id"])
            self.assertGreaterEqual(dashboard.pending_count, 0)
