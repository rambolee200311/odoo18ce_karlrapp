import copy
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase

from odoo.addons.wd_api_integration_core.errors import ApiCoreError
from odoo.addons.wd_api_integration_core.models.api_configuration import ApiCoreConfiguration


class TestApiCoreValidationErrorLog(TransactionCase):
    """验证静态字段校验、结构化错误与 API Log 的真实 ORM 行为。"""

    @classmethod
    def setUpClass(cls):
        """为全组测试准备测试专用的嵌套字段 Schema。"""
        super().setUpClass()
        cls.fixture_path = Path(__file__).parent / "fixtures" / "field_rules.json"

    def setUp(self):
        """令统一 Configuration Loader 在本事务内读取测试 Schema。"""
        super().setUp()

        def fixture_path(_configuration, config_name):
            names = {"field_rules": "field_rules.json", "errors": "errors.json"}
            if config_name not in names:
                raise AssertionError("unexpected config name")
            return Path(__file__).parent / "fixtures" / names[config_name] if config_name == "field_rules" else (
                Path(__file__).parents[1] / "config" / names[config_name]
            )

        loader_patch = patch.object(
            ApiCoreConfiguration,
            "_get_component_configuration_path",
            new=fixture_path,
        )
        loader_patch.start()
        self.addCleanup(loader_patch.stop)
        self.validator = self.env["wd.api.core.validator"]

    def _valid_payload(self):
        """返回一份含嵌套明细、零值及 false 值的合法输入。"""
        return {
            "name": "Sample",
            "amount": 0,
            "active": False,
            "operation_time": "2026-12-03 12:30:00",
            "note": None,
            "details": [
                {"product_code": "P-1", "quantity": 0, "memo": ""},
            ],
        }

    def test_required_collects_all_nested_errors_and_accepts_zero_false(self):
        """Required 一次报告全部缺失/null/空值路径，不把 0/false 判为空。"""
        payload = {
            "name": None,
            "amount": None,
            "active": False,
            "operation_time": "2026-12-03 12:30:00",
            "details": [
                {"product_code": "   ", "quantity": 0},
                {},
            ],
        }
        snapshot = copy.deepcopy(payload)
        with self.assertRaises(ApiCoreError) as raised:
            self.validator.validate_required("TEST_NESTED", payload)
        self.assertEqual(raised.exception.code, "REQ01")
        details = raised.exception.details
        for path in ("name", "amount", "details[0].product_code", "details[1].product_code", "details[1].quantity"):
            self.assertIn(path, details)
        self.assertNotIn("active", details)
        self.assertNotIn("details[0].quantity", details)
        self.assertEqual(payload, snapshot)

    def test_optional_nullable_empty_and_missing_follow_static_rules(self):
        """非必填缺失/null/allow_empty 由字段规则处理，合法输入不被修改。"""
        payload = self._valid_payload()
        snapshot = copy.deepcopy(payload)
        self.assertTrue(self.validator.validate_required("TEST_NESTED", payload))
        self.assertTrue(self.validator.validate_types("TEST_NESTED", payload))
        self.assertEqual(payload, snapshot)
        del payload["note"]
        del payload["details"][0]["memo"]
        self.assertTrue(self.validator.validate_payload("TEST_NESTED", payload))

    def test_type_validation_is_strict_and_collects_full_nested_paths(self):
        """Type 拒绝 bool 冒充数值及非法日期，且收集所有嵌套错误。"""
        payload = {
            "name": 7,
            "amount": "12.345",
            "active": "false",
            "operation_time": "2026-02-30 12:30:00",
            "details": [
                {"product_code": True, "quantity": False},
                3,
            ],
        }
        snapshot = copy.deepcopy(payload)
        with self.assertRaises(ApiCoreError) as raised:
            self.validator.validate_types("TEST_NESTED", payload)
        self.assertEqual(raised.exception.code, "TYP01")
        for path in (
            "name", "amount", "active", "operation_time",
            "details[0].product_code", "details[0].quantity", "details[1]",
        ):
            self.assertIn(path, raised.exception.details)
        self.assertEqual(payload, snapshot)

    def test_string_length_constraints_come_from_json_schema(self):
        """字符串长度从静态规则读取，边界值通过且超界值返回字段诊断。"""
        payload = self._valid_payload()
        payload["name"] = "ab"
        snapshot = copy.deepcopy(payload)
        self.assertTrue(self.validator.validate_types("TEST_NESTED", payload))
        self.assertEqual(payload, snapshot)
        payload["name"] = "x"
        with self.assertRaises(ApiCoreError) as error:
            self.validator.validate_types("TEST_NESTED", payload)
        self.assertIn("name", error.exception.details)
        payload["name"] = "x" * 21
        with self.assertRaises(ApiCoreError) as error:
            self.validator.validate_types("TEST_NESTED", payload)
        self.assertIn("name", error.exception.details)

    def test_nested_array_items_keep_full_paths_for_both_validators(self):
        """多层数组中的对象继续按 Schema 校验并返回完整索引路径。"""
        payload = self._valid_payload()
        payload["nested_groups"] = [[{}]]
        snapshot = copy.deepcopy(payload)
        with self.assertRaises(ApiCoreError) as required_error:
            self.validator.validate_required("TEST_NESTED", payload)
        self.assertIn("nested_groups[0][0].sku", required_error.exception.details)
        self.assertEqual(payload, snapshot)

        payload["nested_groups"] = [[{"sku": False}]]
        snapshot = copy.deepcopy(payload)
        with self.assertRaises(ApiCoreError) as type_error:
            self.validator.validate_types("TEST_NESTED", payload)
        self.assertIn("nested_groups[0][0].sku", type_error.exception.details)
        self.assertEqual(payload, snapshot)

    def test_required_and_type_are_independent_but_pipeline_is_ordered(self):
        """独立校验可分别调用；组合入口在 Required 失败时按契约停止。"""
        payload = {"name": None, "amount": "bad", "active": False, "details": []}
        with self.assertRaises(ApiCoreError) as required_error:
            self.validator.validate_required("TEST_NESTED", payload)
        self.assertEqual(required_error.exception.code, "REQ01")
        with self.assertRaises(ApiCoreError) as type_error:
            self.validator.validate_types("TEST_NESTED", payload)
        self.assertEqual(type_error.exception.code, "TYP01")
        with self.assertRaises(ApiCoreError) as pipeline_error:
            self.validator.validate_payload("TEST_NESTED", payload)
        self.assertEqual(pipeline_error.exception.code, "REQ01")

    def test_configuration_errors_fail_before_partial_validator_execution(self):
        """未知字段类型在静态配置加载时被拒绝，不进入运行时校验。"""
        valid_config = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        valid_config["endpoints"]["TEST_NESTED"]["request"]["properties"]["name"]["type"] = "currency"
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "field_rules.json"
            config_path.write_text(json.dumps(valid_config), encoding="utf-8")

            def invalid_path(_configuration, config_name):
                return config_path if config_name == "field_rules" else (
                    Path(__file__).parents[1] / "config" / "errors.json"
                )

            with patch.object(ApiCoreConfiguration, "_get_component_configuration_path", new=invalid_path):
                with self.assertRaises(ApiCoreError) as error:
                    self.validator.validate_required("TEST_NESTED", self._valid_payload())
                self.assertEqual(error.exception.code, "CFG01")

    def test_error_catalog_separates_public_message_from_diagnostic(self):
        """稳定错误码来自 JSON；公开响应不含内部诊断，诊断仍可入日志。"""
        error = self.env["wd.api.core.error"].make_error(
            "REQ01",
            fields=["owner", "details[0].product_code"],
            details="owner is null; internal trace marker",
        )
        public = error.to_public_dict()
        self.assertEqual(public["error"]["code"], "REQ01")
        self.assertIn("owner", public["error"]["message"])
        self.assertNotIn("internal trace marker", json.dumps(public))
        self.assertIn("internal trace marker", error.details)
        self.assertEqual(error.http_status, 400)

    def test_api_log_records_both_identities_redacts_secrets_and_is_immutable(self):
        """API Log保存双身份和完整非敏感内容，凭据遮蔽且不允许修改删除。"""
        api_user = self.env["wd.api.core.api.user"].create({
            "name": "Log test client",
            "execution_user_id": self.env.ref("base.user_admin").id,
        })
        body = "x" * 5000
        log = self.env["wd.api.core.api.log"].sudo()._record_exchange({
            "direction": "inbound",
            "result": "error",
            "endpoint_code": "TEST_NESTED",
            "api_user_id": api_user.id,
            "execution_user_id": api_user.execution_user_id.id,
            "request_payload": {"api_key": "secret-key", "api_secret": "secret-value", "name": "ok"},
            "response_payload": {"access_token": "raw-token", "error": "bad request"},
            "error_code": "REQ01",
            "error_message": "Required fields are invalid",
            "error_details": body,
        })
        self.assertEqual(log.api_user_id, api_user)
        self.assertEqual(log.execution_user_id, api_user.execution_user_id)
        request_payload = json.loads(log.request_payload)
        response_payload = json.loads(log.response_payload)
        self.assertEqual(request_payload["api_secret"], "[redacted]")
        self.assertEqual(request_payload["api_key"], "[redacted]")
        self.assertEqual(response_payload["access_token"], "[redacted]")
        self.assertEqual(log.error_details, body)
        administrator = self.env.ref("base.user_admin")
        administrator.write({"groups_id": [(4, self.env.ref("wd_api_integration_core.group_api_core_admin").id)]})
        self.assertEqual(log.with_user(administrator).id, log.id)
        with self.assertRaises(AccessError):
            self.env["wd.api.core.api.log"].with_user(administrator).create({
                "direction": "inbound", "result": "success", "endpoint_code": "FORGED",
            })
        with self.assertRaises(AccessError):
            log.with_user(administrator).write({"error_message": "edited"})
        with self.assertRaises(AccessError):
            log.sudo().unlink()

    def test_api_log_allows_unidentified_request_and_keeps_long_payload(self):
        """认证失败可将 API/Execution 身份置空，日志正文不按字段长度截断。"""
        payload = {"message": "m" * 6000}
        log = self.env["wd.api.core.api.log"].sudo()._record_exchange({
            "direction": "inbound",
            "result": "error",
            "endpoint_code": "CORE_TOKEN",
            "api_user_id": False,
            "execution_user_id": False,
            "request_payload": payload,
            "response_payload": {"error": {"code": "AUTH01"}},
            "error_code": "AUTH01",
            "error_details": "diagnostic-" + ("d" * 6000),
        })
        self.assertFalse(log.api_user_id)
        self.assertFalse(log.execution_user_id)
        self.assertEqual(len(json.loads(log.request_payload)["message"]), 6000)
        self.assertEqual(len(log.error_details), 6011)
