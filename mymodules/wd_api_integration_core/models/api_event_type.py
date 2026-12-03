from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


_PROTOCOL_FIELDS = {"event_code", "schema_version", "name", "description", "protocol_available", "config_fingerprint"}


class ApiCoreEventType(models.Model):
    """保存由业务模块显式注册的 Webhook Event 类型目录。"""

    _name = "wd.api.core.event.type"
    _description = "API Core Event Type Registry"
    _order = "event_code, schema_version"
    _rec_name = "display_name"

    event_code = fields.Char(string="Event Code", required=True, index=True)
    schema_version = fields.Char(string="Schema Version", required=True, default="1")
    name = fields.Char(string="名称", required=True)
    description = fields.Text(string="说明")
    active = fields.Boolean(string="启用", default=True)
    protocol_available = fields.Boolean(string="已加载协议定义", default=False, readonly=True, copy=False)
    config_fingerprint = fields.Char(string="配置指纹", readonly=True, copy=False)
    display_name = fields.Char(string="显示名称", compute="_compute_display_name", store=True)

    _sql_constraints = [
        (
            "event_code_schema_version_unique",
            "unique(event_code, schema_version)",
            "相同 Event Code 的 Schema Version 只能登记一次。",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """只接受 JSON 同步写入的协议元数据，并检查事件版本唯一性。

        普通用户和 RPC 不得创建协议目录项；唯一允许的来源是受控 JSON 同步。
        数据库唯一约束仍作为并发创建的最终保护。
        """
        if not self._is_configuration_sync():
            for values in vals_list:
                if _PROTOCOL_FIELDS.intersection(values):
                    raise AccessError(_("Event Type 协议元数据只能由 JSON 配置加载器维护。"))
        seen = set()
        for vals in vals_list:
            code = vals.get("event_code")
            version = vals.get("schema_version", "1")
            identity = (code, version)
            if code and (identity in seen or self.search_count([
                ("event_code", "=", code),
                ("schema_version", "=", version),
            ])):
                raise ValidationError(_("该 Event Code 与 Schema Version 已注册。"))
            seen.add(identity)
        return super().create(vals_list)

    def unlink(self):
        """保留事件目录历史项，由 JSON 同步标记定义是否仍可用。"""
        if not self._is_configuration_sync():
            raise AccessError(_("Event Type Registry 不允许手工删除。"))
        return super().unlink()

    def write(self, vals):
        """更新前检查新事件版本是否与其他 Registry 记录冲突。"""
        if _PROTOCOL_FIELDS.intersection(vals) and not self._is_configuration_sync():
            raise AccessError(_("Event Type 协议元数据为只读；请通过版本化 JSON 更新。"))
        if "event_code" in vals or "schema_version" in vals:
            for record in self:
                code = vals.get("event_code", record.event_code)
                version = vals.get("schema_version", record.schema_version)
                duplicate = self.search_count([
                    ("event_code", "=", code),
                    ("schema_version", "=", version),
                    ("id", "!=", record.id),
                ])
                if duplicate:
                    raise ValidationError(_("该 Event Code 与 Schema Version 已注册。"))
        return super().write(vals)

    def _is_configuration_sync(self):
        """仅允许内部受控超级用户上下文写入协议定义。"""
        return bool(self.env.su and self.env.context.get("_wd_api_core_registry_sync"))

    @api.depends("event_code", "schema_version")
    def _compute_display_name(self):
        """显示 Event Code 及其 Schema Version。"""
        for record in self:
            record.display_name = f"{record.event_code} v{record.schema_version}"
