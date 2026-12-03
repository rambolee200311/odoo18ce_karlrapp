import hashlib
import secrets
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessDenied


class ApiCoreToken(models.Model):
    """只保存不可逆 Token 摘要及其有效期和撤销状态。"""

    _name = "wd.api.core.token"
    _description = "API Core Access Token"
    _order = "issued_at desc, id desc"

    api_user_id = fields.Many2one("wd.api.core.api.user", string="API User", required=True, ondelete="cascade", index=True)
    token_digest = fields.Char(string="Token 摘要", required=True, copy=False, index=True)
    issued_at = fields.Datetime(string="签发时间", required=True, default=fields.Datetime.now, readonly=True)
    expires_at = fields.Datetime(string="过期时间", required=True, readonly=True, index=True)
    revoked_at = fields.Datetime(string="撤销时间", readonly=True, index=True)

    _sql_constraints = [
        ("token_digest_unique", "unique(token_digest)", "Token 摘要必须唯一。"),
    ]

    def action_revoke(self):
        """撤销所选 Token；原始 Token 不可恢复或显示。"""
        active_tokens = self.filtered(lambda token: not token.revoked_at)
        if active_tokens:
            active_tokens.sudo().write({"revoked_at": fields.Datetime.now()})
        return True

    @api.model
    def issue_for_user(self, api_user, ttl_seconds):
        """签发高熵 Bearer Token，仅持久化其 SHA-256 摘要。

        参数：api_user 为有效 API User，ttl_seconds 为正整数有效期。
        返回：原始 Token 和 UTC 过期时间；原始值不写入数据库。
        """
        if ttl_seconds <= 0:
            raise ValueError("Token TTL must be positive")
        token_value = secrets.token_urlsafe(48)
        # Odoo 的 now() 使用服务器 UTC 字符串；转为 datetime 后才能安全计算 TTL。
        issued_at = fields.Datetime.to_datetime(fields.Datetime.now())
        expires_at = issued_at + timedelta(seconds=ttl_seconds)
        digest = hashlib.sha256(token_value.encode("utf-8")).hexdigest()
        self.sudo().create({
            "api_user_id": api_user.id,
            "token_digest": digest,
            "issued_at": issued_at,
            "expires_at": expires_at,
        })
        return token_value, expires_at

    @api.model
    def authenticate(self, token_value, endpoint_code, path, method, scope_refs=None):
        """验证 Bearer Token、Endpoint 授权及 Core 范围匹配。

        参数：token_value 是调用方 Bearer Token；endpoint_code 标识已注册端点；
        path/method 为 HTTP Adapter 实际请求；scope_refs 为调用方提供的规范化范围对。
        返回：可交给业务模块的 API User、Endpoint 及匹配范围 ID，不读取业务模型。
        """
        if not isinstance(token_value, str) or not token_value:
            raise AccessDenied("Authentication failed")
        # 认证前同步协议 Registry；只有 JSON 当前定义的 Endpoint 才能参与授权。
        self.env["wd.api.core.configuration"].sudo().synchronize_registry()
        digest = hashlib.sha256(token_value.encode("utf-8")).hexdigest()
        now = fields.Datetime.now()
        token = self.sudo().search([
            ("token_digest", "=", digest),
            ("revoked_at", "=", False),
            ("expires_at", ">", now),
        ], limit=1)
        if (
            not token
            or not token.api_user_id.active
            or not token.api_user_id.execution_user_id
            or not token.api_user_id.execution_user_id.active
        ):
            raise AccessDenied("Authentication failed")

        user = token.api_user_id
        endpoint = self.env["wd.api.core.endpoint"].sudo().search([
            ("code", "=", endpoint_code),
            ("active", "=", True),
            ("protocol_available", "=", True),
        ], limit=1)
        if not endpoint or endpoint not in user.endpoint_ids:
            raise AccessDenied("Endpoint is not authorized")
        if not endpoint.matches_request(path, method):
            raise AccessDenied("Endpoint does not match the request")

        matched_scope_ids = []
        if endpoint.requires_scope:
            requested = {
                (item.get("scope_type"), item.get("scope_key"))
                for item in (scope_refs or [])
                if isinstance(item, dict) and item.get("scope_type") and item.get("scope_key")
            }
            allowed = {
                (scope.scope_type, scope.scope_key): scope.id
                for scope in user.scope_ids
                if scope.active and scope.scope_type == endpoint.scope_type
            }
            matched_scope_ids = [allowed[pair] for pair in requested if pair in allowed]
            if not matched_scope_ids:
                raise AccessDenied("Authorization scope is not allowed")

        return {
            "api_user_id": user.id,
            "execution_user_id": user.execution_user_id.id,
            "endpoint_id": endpoint.id,
            "scope_ids": matched_scope_ids,
        }
