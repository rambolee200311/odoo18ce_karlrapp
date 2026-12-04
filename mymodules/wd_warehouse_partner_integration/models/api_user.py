from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ApiCoreUser(models.Model):
    """为 Core API User 添加 WPI 身份标签，同时保留通用用户身份。"""

    _inherit = "wd.api.core.api.user"

    business_type = fields.Selection(
        [("customer", "Customer"), ("warehouse_partner", "Warehouse Partner")],
        string="Business Type",
        help="WPI 业务身份；留空表示不受 WPI 身份边界限制的通用 API Core 用户。",
        copy=False,
    )

    @api.constrains("business_type", "scope_ids")
    def _check_business_type(self):
        """校验 WPI 身份标签，并限制 Customer 只能配置一个 Project Scope。

        安装迁移可保留历史 Scope 配置；正常 API User 配置仍在写入时执行基数校验。
        """
        valid_types = {False, "customer", "warehouse_partner"}
        for record in self:
            if record.business_type not in valid_types:
                raise ValidationError(_("Business Type 只能是 Customer、Warehouse Partner 或空值。"))
            is_legacy_migration = (
                self.env.uid == 1 and self.env.context.get("wpi_preserve_legacy_scope")
            )
            if record.business_type == "customer" and not is_legacy_migration:
                project_scopes = record.scope_ids.filtered(lambda scope: scope.scope_type == "project")
                if len(project_scopes) > 1:
                    raise ValidationError(_("Customer API User 只能配置一个 Project Scope。"))
