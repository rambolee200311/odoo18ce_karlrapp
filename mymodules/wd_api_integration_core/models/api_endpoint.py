from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


_PROTOCOL_FIELDS = {
    "code", "name", "route_path", "http_method", "direction", "requires_scope",
    "scope_type", "protocol_available", "config_fingerprint",
}


class ApiCoreEndpoint(models.Model):
    """登记可由 Core 授权的 API Endpoint 元数据。"""

    _name = "wd.api.core.endpoint"
    _description = "API Core Endpoint Registry"
    _order = "code"

    code = fields.Char(string="Endpoint Code", required=True, index=True)
    name = fields.Char(string="名称", required=True)
    route_path = fields.Char(string="路由路径", required=True, index=True)
    http_method = fields.Selection(
        [(value, value) for value in ("GET", "POST", "PUT", "PATCH", "DELETE")],
        string="HTTP Method",
        required=True,
        default="POST",
    )
    direction = fields.Selection(
        [("inbound", "入站"), ("outbound", "出站")],
        string="方向",
        required=True,
        default="inbound",
    )
    requires_scope = fields.Boolean(string="要求授权范围", default=True)
    scope_type = fields.Char(string="授权范围类型")
    active = fields.Boolean(string="启用", default=True)
    protocol_available = fields.Boolean(string="已加载协议定义", default=False, readonly=True, copy=False)
    config_fingerprint = fields.Char(string="配置指纹", readonly=True, copy=False)
    api_user_ids = fields.Many2many(
        "wd.api.core.api.user",
        "wd_api_core_user_endpoint_rel",
        "endpoint_id",
        "user_id",
        string="允许的 API User",
    )

    _sql_constraints = [
        ("endpoint_code_unique", "unique(code)", "Endpoint Code 必须唯一。"),
        ("endpoint_route_method_unique", "unique(route_path, http_method)", "相同路由和 HTTP Method 只能登记一次。"),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """阻止 UI/RPC 创建协议项，配置加载器是协议定义的唯一写入者。"""
        for values in vals_list:
            if _PROTOCOL_FIELDS.intersection(values) and not self._is_configuration_sync():
                raise AccessError(_("Endpoint 协议元数据只能由 JSON 配置加载器维护。"))
        return super().create(vals_list)

    def write(self, values):
        """协议元数据只允许受控配置同步修改，运行启停和授权仍可独立维护。"""
        if _PROTOCOL_FIELDS.intersection(values) and not self._is_configuration_sync():
            raise AccessError(_("Endpoint 协议元数据为只读；请通过版本化 JSON 更新。"))
        return super().write(values)

    def unlink(self):
        """保留 Registry 历史项，停用或移出配置由加载器标记不可用。"""
        if not self._is_configuration_sync():
            raise AccessError(_("Endpoint Registry 不允许手工删除。"))
        return super().unlink()

    def _is_configuration_sync(self):
        """仅允许内部受控超级用户上下文写入协议定义。"""
        return bool(self.env.su and self.env.context.get("_wd_api_core_registry_sync"))

    @api.constrains("route_path", "requires_scope", "scope_type")
    def _check_endpoint_configuration(self):
        """拒绝无效路由及缺少范围类型的授权配置。"""
        for record in self:
            if not record.route_path or not record.route_path.startswith("/"):
                raise ValidationError(_("Endpoint 路由必须是以 / 开始的绝对路径。"))
            if record.requires_scope and not (record.scope_type or "").strip():
                raise ValidationError(_("要求授权范围的 Endpoint 必须配置范围类型。"))

    def matches_request(self, path, method):
        """比较请求路径和方法，供 HTTP Adapter 在授权前校验 Registry。"""
        self.ensure_one()
        normalized_path = (path or "").rstrip("/") or "/"
        registered_path = (self.route_path or "").rstrip("/") or "/"
        return bool(
            self.active and self.protocol_available
            and normalized_path == registered_path
            and (method or "").upper() == self.http_method
        )
