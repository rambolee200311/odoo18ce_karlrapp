import base64
import hashlib
import hmac
import secrets

from odoo import api, fields, models, _
from odoo.exceptions import AccessDenied, UserError, ValidationError


class ApiCoreUser(models.Model):
    """管理独立外部认证身份及其受 Odoo ACL 约束的执行用户。"""

    _name = "wd.api.core.api.user"
    _description = "API Core User"
    _order = "name, id"

    name = fields.Char(string="名称", required=True)
    execution_user_id = fields.Many2one(
        "res.users",
        string="Execution User",
        required=True,
        ondelete="restrict",
        help="该外部身份的 ORM 操作用户；其 ACL、Record Rule 及审计归属仍由 Odoo 执行。",
    )
    api_key = fields.Char(string="API Key", readonly=True, copy=False, index=True)
    secret_digest = fields.Char(string="API Secret 摘要", readonly=True, copy=False)
    active = fields.Boolean(string="启用", default=True)
    endpoint_ids = fields.Many2many(
        "wd.api.core.endpoint",
        "wd_api_core_user_endpoint_rel",
        "user_id",
        "endpoint_id",
        string="允许的 Endpoint",
    )
    scope_ids = fields.Many2many(
        "wd.api.core.scope",
        "wd_api_core_user_scope_rel",
        "user_id",
        "scope_id",
        string="授权范围",
    )
    token_ids = fields.One2many("wd.api.core.token", "api_user_id", string="Token 记录", readonly=True)

    _sql_constraints = [
        ("api_key_unique", "unique(api_key)", "API Key 必须唯一。"),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """创建 API User 前给出可读错误，避免缺失执行身份落入数据库约束异常。"""
        default_execution_user = self.default_get(["execution_user_id"]).get("execution_user_id")
        for values in vals_list:
            if not values.get("execution_user_id") and not default_execution_user:
                raise ValidationError(_("必须为 API User 指定 Execution User。"))
        return super().create(vals_list)

    def write(self, vals):
        """停用 API User 时同时撤销其未失效 Token，避免重新启用后旧 Token 复活。"""
        result = super().write(vals)
        if vals.get("active") is False:
            tokens = self.mapped("token_ids").filtered(lambda token: not token.revoked_at)
            if tokens:
                tokens.sudo().write({"revoked_at": fields.Datetime.now()})
        return result

    @api.model
    def _hash_secret(self, secret):
        """使用 PBKDF2-SHA256 与随机盐生成 API Secret 摘要。"""
        salt = secrets.token_bytes(16)
        iterations = 310000
        digest = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, iterations)
        salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
        digest_text = base64.urlsafe_b64encode(digest).decode("ascii")
        return f"pbkdf2_sha256${iterations}${salt_text}${digest_text}"

    def _verify_secret(self, candidate):
        """恒时比较候选 Secret 与持久化摘要。"""
        self.ensure_one()
        if not isinstance(candidate, str) or not self.secret_digest:
            return False
        try:
            algorithm, iterations_text, salt_text, expected_text = self.secret_digest.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
            expected = base64.urlsafe_b64decode(expected_text.encode("ascii"))
            actual = hashlib.pbkdf2_hmac("sha256", candidate.encode("utf-8"), salt, int(iterations_text))
        except (ValueError, TypeError):
            return False
        return hmac.compare_digest(actual, expected)

    def _model_as_execution_user(self, model_name):
        """以绑定的 Odoo 用户返回模型记录集，不使用 sudo 绕过业务权限。

        参数：model_name 为后续业务 Handler 要访问的 Odoo 模型名称。
        返回：切换到 Execution User 的模型记录集；用户或 API User 停用时拒绝。
        """
        self.ensure_one()
        execution_user = self.execution_user_id
        if not self.active or not execution_user or not execution_user.active:
            raise AccessDenied("API execution identity is inactive")
        return self.env[model_name].with_user(execution_user)

    def action_generate_credentials(self):
        """轮换 API Key/Secret 并打开只显示新 Secret 的临时凭据向导。"""
        self.ensure_one()
        if not self.active:
            raise UserError(_("必须先启用 API User 才能生成凭据。"))
        api_key = secrets.token_urlsafe(24)
        api_secret = secrets.token_urlsafe(36)
        self.write({"api_key": api_key, "secret_digest": self._hash_secret(api_secret)})
        # 轮换凭据会撤销旧 Token，避免旧访问令牌继续代表已更换的 Secret。
        self.token_ids.filtered(lambda token: not token.revoked_at).sudo().write({"revoked_at": fields.Datetime.now()})
        wizard = self.env["wd.api.core.credential.wizard"].create({
            "api_user_id": self.id,
            "api_key": api_key,
            "api_secret": api_secret,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("新 API 凭据"),
            "res_model": "wd.api.core.credential.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def issue_token(self, api_key, api_secret):
        """验证 API User 凭据并签发短期 Bearer Token。"""
        if not isinstance(api_key, str) or not api_key or not isinstance(api_secret, str) or not api_secret:
            raise AccessDenied("Authentication failed")
        user = self.sudo().search([("api_key", "=", api_key), ("active", "=", True)], limit=1)
        if (
            not user
            or not user._verify_secret(api_secret)
            or not user.execution_user_id
            or not user.execution_user_id.active
        ):
            raise AccessDenied("Authentication failed")
        raw_ttl = self.env["ir.config_parameter"].sudo().get_param(
            "wd_api_integration_core.token_ttl_seconds", "3600"
        )
        try:
            ttl_seconds = int(raw_ttl)
        except (TypeError, ValueError):
            raise ValidationError(_("Token 有效期配置必须是正整数。"))
        if ttl_seconds <= 0:
            raise ValidationError(_("Token 有效期配置必须大于 0。"))
        return self.env["wd.api.core.token"].issue_for_user(user, ttl_seconds)


class ApiCoreCredentialWizard(models.TransientModel):
    """在临时记录中展示一次新生成的 API Secret。"""

    _name = "wd.api.core.credential.wizard"
    _description = "API Core Credential Wizard"

    api_user_id = fields.Many2one("wd.api.core.api.user", required=True, readonly=True)
    api_key = fields.Char(string="API Key", readonly=True)
    api_secret = fields.Char(string="API Secret", readonly=True, copy=False)

    def action_close(self):
        """关闭向导并清除临时凭据，避免后续再次查看 Secret。"""
        self.ensure_one()
        self.write({"api_key": False, "api_secret": False})
        return {"type": "ir.actions.act_window_close"}
