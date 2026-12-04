import copy
import json
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessDenied, AccessError, ValidationError
from odoo.tests import TransactionCase

from odoo.addons.wd_api_integration_core.models.api_configuration import ApiCoreConfiguration


class TestApiCoreIdentity(TransactionCase):
    """验证 API Core 凭据、Token、授权范围和注册目录的实际 ORM 行为。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["wd.api.core.api.user"].create({
            "name": "Core test client",
            "execution_user_id": cls.env.ref("base.user_admin").id,
        })
        cls.wizard_action = cls.user.action_generate_credentials()
        cls.wizard = cls.env["wd.api.core.credential.wizard"].browse(cls.wizard_action["res_id"])
        cls.api_key = cls.wizard.api_key
        cls.api_secret = cls.wizard.api_secret

    def setUp(self):
        super().setUp()
        fixture_path = Path(__file__).parent / "fixtures" / "registry.json"
        config_path = patch.object(ApiCoreConfiguration, "_get_configuration_path", return_value=fixture_path)
        config_path.start()
        self.addCleanup(config_path.stop)
        # Core 单测只验证自身 JSON Registry；业务模块配置合并由 Order Management 集成测试覆盖。
        provider_paths = patch.object(ApiCoreConfiguration, "_get_provider_configuration_paths", return_value=[])
        provider_paths.start()
        self.addCleanup(provider_paths.stop)
        self.config = self.env["wd.api.core.configuration"].sudo()
        self.config.synchronize_registry()

    def test_secret_is_hashed_and_cleared_from_wizard(self):
        """确认 Secret 只以摘要保存，关闭一次性向导后不再可读。"""
        self.assertTrue(self.user.secret_digest.startswith("pbkdf2_sha256$"))
        self.assertNotIn(self.api_secret, self.user.secret_digest)
        self.assertTrue(self.user._verify_secret(self.api_secret))
        self.assertFalse(self.user._verify_secret("wrong-secret"))
        self.wizard.action_close()
        self.assertFalse(self.wizard.api_secret)

    def test_endpoint_and_scope_are_checked_without_business_models(self):
        """验证 Endpoint 授权和 scope 精确匹配，不以范围标签替代业务查询。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.inbound.order")], limit=1)
        self.assertTrue(endpoint)
        self.user.write({"endpoint_ids": [(4, endpoint.id)]})
        scope = self.env["wd.api.core.scope"].create({
            "name": "Test project",
            "scope_type": "project",
            "scope_key": "PROJECT-1",
        })
        self.user.write({"scope_ids": [(4, scope.id)]})
        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)

        context = self.env["wd.api.core.token"].authenticate(
            raw_token,
            endpoint.code,
            path="/standard/inbound/",
            method="POST",
            scope_refs=[{"scope_type": "project", "scope_key": "PROJECT-1"}],
        )
        self.assertEqual(context["api_user_id"], self.user.id)
        self.assertEqual(context["execution_user_id"], self.user.execution_user_id.id)
        self.assertEqual(context["endpoint_id"], endpoint.id)
        self.assertEqual(context["scope_ids"], [scope.id])

        for path, method in (("/wrong/path", "POST"), (endpoint.route_path, "GET")):
            with self.assertRaises(AccessDenied):
                self.env["wd.api.core.token"].authenticate(
                    raw_token,
                    endpoint.code,
                    path=path,
                    method=method,
                    scope_refs=[{"scope_type": "project", "scope_key": "PROJECT-1"}],
                )

        endpoint.write({"active": False})
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(
                raw_token,
                endpoint.code,
                path=endpoint.route_path,
                method=endpoint.http_method,
                scope_refs=[{"scope_type": "project", "scope_key": "PROJECT-1"}],
            )
        endpoint.write({"active": True})

        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(
                raw_token,
                endpoint.code,
                path="/standard/inbound",
                method="POST",
                scope_refs=[{"scope_type": "project", "scope_key": "OTHER-PROJECT"}],
            )
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(
                raw_token,
                "unregistered.endpoint",
                path="/standard/inbound",
                method="POST",
                scope_refs=[{"scope_type": "project", "scope_key": "PROJECT-1"}],
            )

    def test_expired_and_revoked_token_are_rejected(self):
        """确认过期或撤销的 Token 不可继续用于 Endpoint 认证。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        self.user.write({"endpoint_ids": [(4, endpoint.id)]})
        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)
        token = self.env["wd.api.core.token"].sudo().search([], order="id desc", limit=1)
        expired_at = fields.Datetime.to_datetime(fields.Datetime.now()) - timedelta(seconds=1)
        token.write({"expires_at": expired_at})
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(raw_token, endpoint.code, endpoint.route_path, endpoint.http_method)

        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)
        token = self.env["wd.api.core.token"].sudo().search([], order="id desc", limit=1)
        token.write({"revoked_at": fields.Datetime.now()})
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(raw_token, endpoint.code, endpoint.route_path, endpoint.http_method)

    def test_deactivated_user_revokes_tokens_permanently(self):
        """确认停用 API User 会撤销 Token，重新启用后旧 Token 不会恢复。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.deactivate")], limit=1)
        self.user.write({"endpoint_ids": [(4, endpoint.id)]})
        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)
        self.user.write({"active": False})
        self.user.write({"active": True})
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(raw_token, endpoint.code, endpoint.route_path, endpoint.http_method)

    def test_event_code_and_schema_version_must_be_unique(self):
        """确认 JSON 配置拒绝相同事件版本的重复声明。"""
        config = self.config.get_runtime_config()
        duplicate = copy.deepcopy(config)
        duplicate["event_types"].append(copy.deepcopy(duplicate["event_types"][0]))
        with self.assertRaises(ValidationError):
            self.config._validate_registry_configuration(duplicate)

    def test_registry_protocol_metadata_is_read_only_but_runtime_fields_are_writable(self):
        """确认协议元数据不能由后台用户/RPC 改写，运行启停和授权关系仍可维护。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        administrator = self.env.ref("base.user_admin")
        endpoint_as_admin = endpoint.with_user(administrator)
        with self.assertRaises(AccessError):
            self.env["wd.api.core.endpoint"].with_user(administrator).create({
                "code": "manual.endpoint",
                "name": "Manual endpoint",
                "route_path": "/manual/endpoint",
                "http_method": "POST",
                "direction": "inbound",
                "requires_scope": False,
            })
        with self.assertRaises(AccessError):
            endpoint_as_admin.write({"route_path": "/modified/by/ui"})
        with self.assertRaises(AccessError):
            endpoint_as_admin.write({"code": "modified.endpoint"})
        with self.assertRaises(AccessError):
            endpoint_as_admin.unlink()

        event_type = self.env["wd.api.core.event.type"].search([("event_code", "=", "test.event")], limit=1)
        with self.assertRaises(AccessError):
            self.env["wd.api.core.event.type"].with_user(administrator).create({
                "event_code": "manual.event",
                "schema_version": "1",
                "name": "Manual event",
            })
        with self.assertRaises(AccessError):
            event_type.with_user(administrator).write({"name": "Modified by UI"})
        with self.assertRaises(AccessError):
            event_type.with_user(administrator).unlink()

        administrator.write({"groups_id": [(4, self.env.ref("wd_api_integration_core.group_api_core_admin").id)]})
        endpoint_as_admin = endpoint.with_user(administrator)
        endpoint_as_admin.write({"active": False, "api_user_ids": [(4, self.user.id)]})
        self.assertFalse(endpoint.active)
        self.assertIn(self.user, endpoint.api_user_ids)

    def test_registry_sync_updates_protocol_fields_and_preserves_runtime_fields(self):
        """确认新 JSON 同步协议字段，但保留管理员启停和 API User 授权。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        endpoint.write({"active": False})
        self.user.write({"endpoint_ids": [(4, endpoint.id)]})

        config = self.config.get_runtime_config()
        changed = copy.deepcopy(config)
        target = next(item for item in changed["endpoints"] if item["code"] == endpoint.code)
        target["route_path"] = "/standard/test-v2"
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "registry.json"
            config_path.write_text(json.dumps(changed), encoding="utf-8")
            with patch.object(ApiCoreConfiguration, "_get_configuration_path", return_value=config_path):
                result = self.config.synchronize_registry()
                runtime_snapshot = self.config.get_runtime_config()

        self.assertTrue(result["changed"])
        self.assertEqual(endpoint.route_path, "/standard/test-v2")
        self.assertFalse(endpoint.active)
        self.assertIn(self.user, endpoint.api_user_ids)
        self.assertEqual(runtime_snapshot["endpoints"], changed["endpoints"])

    def test_invalid_json_is_reported_without_partial_registry_update(self):
        """确认配置错误明确失败，且先校验后同步，不留下部分 Registry 更新。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        previous_path = endpoint.route_path
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "registry.json"
            config_path.write_text('{"schema_version":', encoding="utf-8")
            with patch.object(ApiCoreConfiguration, "_get_configuration_path", return_value=config_path):
                with self.assertRaises(ValidationError):
                    self.config.synchronize_registry()
        self.assertEqual(endpoint.route_path, previous_path)

    def test_required_execution_user_and_execution_identity_audit(self):
        """确认 API User 必须绑定 Execution User，ORM 审计使用该用户且保留 ACL。"""
        with self.assertRaises(ValidationError):
            self.env["wd.api.core.api.user"].create({"name": "Missing execution user"})

        execution_user = self.user.execution_user_id
        second_api_user = self.env["wd.api.core.api.user"].create({
            "name": "Second client sharing execution identity",
            "execution_user_id": execution_user.id,
        })
        self.assertEqual(second_api_user.execution_user_id, self.user.execution_user_id)
        partner_model = self.user._model_as_execution_user("res.partner")
        self.assertEqual(partner_model.env.uid, execution_user.id)
        self.assertFalse(partner_model.env.su)
        partner = partner_model.create({"name": "CC01 execution identity probe"})
        self.assertEqual(partner.create_uid.id, execution_user.id)
        partner_model.browse(partner.id).write({"comment": "written by API execution user"})
        self.assertEqual(partner.sudo().write_uid.id, execution_user.id)

        public_user = self.env["res.users"].sudo().with_context(active_test=False).search(
            [("login", "=", "public")], limit=1
        )
        self.assertTrue(public_user)
        public_user.write({"active": True})
        self.user.write({"execution_user_id": public_user.id})
        restricted_model = self.user._model_as_execution_user("wd.api.core.api.user")
        self.assertEqual(restricted_model.env.uid, public_user.id)
        self.assertFalse(restricted_model.env.su)
        self.assertFalse(restricted_model.has_access("read"))
        with self.assertRaises(AccessError):
            restricted_model.search_count([])
        public_user.write({"active": False})

    def test_inactive_execution_user_blocks_existing_token(self):
        """确认 Execution User 停用后已签发 Token 不能继续获得 API 执行权限。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        self.user.write({"endpoint_ids": [(4, endpoint.id)]})
        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)
        execution_user = self.env["res.users"].sudo().with_context(active_test=False).search(
            [("login", "=", "public")], limit=1
        )
        self.assertTrue(execution_user)
        self.user.write({"execution_user_id": execution_user.id})
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(
                raw_token, endpoint.code, endpoint.route_path, endpoint.http_method
            )

    def test_settings_reload_reports_invalid_configuration(self):
        """确认 Settings 重载捕获配置异常、报告状态且不破坏 Registry。"""
        endpoint = self.env["wd.api.core.endpoint"].search([("code", "=", "test.no.scope")], limit=1)
        previous_path = endpoint.route_path
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "registry.json"
            config_path.write_text("{invalid", encoding="utf-8")
            with patch.object(ApiCoreConfiguration, "_get_configuration_path", return_value=config_path):
                settings = self.env["res.config.settings"].create({})
                action = settings.action_reload_api_registry()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(
            self.env["ir.config_parameter"].sudo().get_param("wd_api_integration_core.registry_load_status"),
            "加载失败",
        )
        self.assertEqual(endpoint.route_path, previous_path)

    def test_token_ttl_must_be_positive(self):
        """确认系统设置拒绝零或负数 Token 有效期。"""
        with self.assertRaises(ValidationError):
            self.env["res.config.settings"].create({"api_core_token_ttl_seconds": 0})

    def test_admin_acl_and_token_audit_read_only(self):
        """确认普通业务用户无权管理 Core，管理员只能经撤销动作变更 Token。"""
        # 复用基础模块已有管理员账号切换权限，避免测试依赖 mail 等可选模块的用户字段。
        ordinary = self.env.ref("base.user_admin")
        ordinary.write({"groups_id": [(6, 0, [self.env.ref("base.group_user").id])]})
        with self.assertRaises(AccessError):
            self.env["wd.api.core.api.user"].with_user(ordinary).search_count([])

        core_admin = ordinary
        core_admin.write({
            "groups_id": [(6, 0, [self.env.ref("wd_api_integration_core.group_api_core_admin").id])]
        })
        self.assertTrue(self.env["wd.api.core.api.user"].with_user(core_admin).search_count([]))
        raw_token, _expires_at = self.env["wd.api.core.token"].issue_for_user(self.user, 300)
        token = self.env["wd.api.core.token"].sudo().search([], order="id desc", limit=1)
        with self.assertRaises(AccessError):
            token.with_user(core_admin).write({"revoked_at": fields.Datetime.now()})
        token.with_user(core_admin).action_revoke()
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].authenticate(raw_token, "missing", "/", "POST")
