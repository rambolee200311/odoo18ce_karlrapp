from odoo import api, fields, models, _


class ApiCoreScope(models.Model):
    """保存 Core 可比较的标准化授权范围标识，不关联业务主数据。"""

    _name = "wd.api.core.scope"
    _description = "API Core Authorization Scope"
    _order = "scope_type, scope_key"
    _rec_name = "display_name"

    name = fields.Char(string="名称")
    scope_type = fields.Char(string="范围类型", required=True, index=True)
    scope_key = fields.Char(string="范围标识", required=True, index=True)
    active = fields.Boolean(string="启用", default=True)
    display_name = fields.Char(string="显示名称", compute="_compute_display_name", store=True)

    _sql_constraints = [
        ("scope_type_key_unique", "unique(scope_type, scope_key)", "同一范围类型及标识只能登记一次。"),
    ]

    @api.depends("name", "scope_type", "scope_key")
    def _compute_display_name(self):
        """生成便于管理员辨认的范围名称。"""
        for record in self:
            label = record.name or record.scope_key
            record.display_name = f"{record.scope_type}: {label}"
