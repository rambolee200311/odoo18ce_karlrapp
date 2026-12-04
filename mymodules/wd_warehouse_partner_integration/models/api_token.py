from odoo import api, models
from odoo.exceptions import AccessDenied


_CUSTOMER_ENDPOINTS = {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06"}
_PARTNER_ENDPOINTS = {"WH01", "WH02", "WH03", "WH04", "WH05", "WH06", "WH07", "WH08"}


class ApiCoreToken(models.Model):
    """在 Core 已完成 Token、Endpoint 与 Scope 校验后检查 WPI 身份边界。"""

    _inherit = "wd.api.core.token"

    @api.model
    def authenticate(self, token_value, endpoint_code, path, method, scope_refs=None):
        """复用 Core 认证结果，只限制 WPI 两组 Endpoint 的身份交叉调用。

        通用 Endpoint 不受本扩展影响；未分类旧 Core 用户仍可调用现有 Customer
        Endpoint，既有 Customer 配置不会因新增 WPI 字段而中断。
        """
        auth_context = super().authenticate(
            token_value, endpoint_code, path, method, scope_refs=scope_refs,
        )
        api_user = self.env["wd.api.core.api.user"].sudo().browse(auth_context["api_user_id"])
        business_type = api_user.business_type
        if endpoint_code in _PARTNER_ENDPOINTS and business_type != "warehouse_partner":
            raise AccessDenied("Endpoint is not authorized for this business type")
        if endpoint_code in _CUSTOMER_ENDPOINTS and business_type == "warehouse_partner":
            raise AccessDenied("Endpoint is not authorized for this business type")
        if endpoint_code in _CUSTOMER_ENDPOINTS and business_type == "customer":
            project_scopes = api_user.scope_ids.filtered(lambda scope: scope.scope_type == "project")
            if len(project_scopes) > 1:
                raise AccessDenied("Customer API User has more than one Project Scope")
        return auth_context
