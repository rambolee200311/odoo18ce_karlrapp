import json
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.addons.wd_api_integration_core.models.api_user import ApiCoreUser


@tagged("post_install", "-at_install")
class TestApiCoreTokenHttp(HttpCase):
    """通过真实 HTTP 路由验证 API User 凭据换取 Token。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        user = cls.env["wd.api.core.api.user"].create({
            "name": "HTTP test client",
            "execution_user_id": cls.env.ref("base.user_admin").id,
        })
        cls.api_user_id = user.id
        action = user.action_generate_credentials()
        wizard = cls.env["wd.api.core.credential.wizard"].browse(action["res_id"])
        cls.api_key = wizard.api_key
        cls.api_secret = wizard.api_secret

    def test_valid_and_invalid_credentials(self):
        """检查 HTTP 状态、成功响应及无效凭据不泄露 Secret。"""
        valid = self.url_open(
            "/wd_api/v1/auth/token",
            data=json.dumps({"api_key": self.api_key, "api_secret": self.api_secret}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(valid.status_code, 200)
        body = valid.json()
        self.assertTrue(body.get("access_token"))
        self.assertEqual(body.get("token_type"), "Bearer")
        self.assertIn("expires_at", body)
        self.assertNotIn(self.api_secret, valid.text)
        valid_log = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "CORE_TOKEN"), ("result", "=", "success"),
        ], order="id desc", limit=1)
        self.assertTrue(valid_log)
        self.assertEqual(valid_log.api_user_id.id, self.api_user_id)
        self.assertEqual(valid_log.execution_user_id.id, self.env.ref("base.user_admin").id)
        self.assertEqual(json.loads(valid_log.request_payload)["api_secret"], "[redacted]")
        self.assertEqual(json.loads(valid_log.response_payload)["access_token"], "[redacted]")

        invalid = self.url_open(
            "/wd_api/v1/auth/token",
            data=json.dumps({"api_key": self.api_key, "api_secret": "invalid-secret"}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(invalid.status_code, 401)
        self.assertNotIn("invalid-secret", invalid.text)
        invalid_log = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "CORE_TOKEN"), ("result", "=", "error"),
        ], order="id desc", limit=1)
        self.assertTrue(invalid_log)
        self.assertFalse(invalid_log.api_user_id)
        self.assertFalse(invalid_log.execution_user_id)
        self.assertEqual(invalid_log.error_code, "AUTH01")
        self.assertEqual(json.loads(invalid_log.request_payload)["api_secret"], "[redacted]")

    def test_inactive_execution_user_cannot_obtain_token_over_http(self):
        """通过真实 Token HTTP 入口确认停用 Execution User 的 API 身份不能继续使用。"""
        execution_user = self.env["res.users"].sudo().with_context(active_test=False).search(
            [("login", "=", "public")], limit=1
        )
        self.assertTrue(execution_user)
        api_user = self.env["wd.api.core.api.user"].browse(self.api_user_id)
        api_user.write({"execution_user_id": execution_user.id})

        response = self.url_open(
            "/wd_api/v1/auth/token",
            data=json.dumps({"api_key": self.api_key, "api_secret": self.api_secret}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(self.api_secret, response.text)
        log = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "CORE_TOKEN"), ("error_code", "=", "AUTH01"),
        ], order="id desc", limit=1)
        self.assertTrue(log)
        self.assertFalse(log.api_user_id)
        self.assertFalse(log.execution_user_id)

    def test_required_validation_failure_is_logged_without_identity(self):
        """真实 HTTP 缺少必填字段时返回 REQ01，并记录空身份日志。"""
        response = self.url_open(
            "/wd_api/v1/auth/token",
            data=json.dumps({"api_key": self.api_key}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "REQ01")
        log = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "CORE_TOKEN"), ("error_code", "=", "REQ01"),
        ], order="id desc", limit=1)
        self.assertTrue(log)
        self.assertFalse(log.api_user_id)
        self.assertFalse(log.execution_user_id)
        self.assertIn("api_secret", log.error_details)

    def test_unexpected_http_failure_is_safe_and_logged(self):
        """真实 HTTP 未预期异常映射 SYS01，响应不泄露诊断但日志保留原因。"""
        with patch.object(ApiCoreUser, "issue_token", side_effect=RuntimeError("private diagnostic")):
            response = self.url_open(
                "/wd_api/v1/auth/token",
                data=json.dumps({"api_key": self.api_key, "api_secret": self.api_secret}),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "SYS01")
        self.assertNotIn("private diagnostic", response.text)
        self.assertNotIn("Traceback", response.text)
        log = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "CORE_TOKEN"), ("error_code", "=", "SYS01"),
        ], order="id desc", limit=1)
        self.assertTrue(log)
        self.assertFalse(log.api_user_id)
        self.assertFalse(log.execution_user_id)
        self.assertIn("private diagnostic", log.error_details)
        self.assertEqual(json.loads(log.request_payload)["api_secret"], "[redacted]")
