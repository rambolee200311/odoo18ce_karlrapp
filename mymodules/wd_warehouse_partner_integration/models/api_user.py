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

    @api.constrains("business_type")
    def _check_business_type(self):
        """只允许两个 WPI 业务身份或空值，兼容 API Core 通用用途。"""
        valid_types = {False, "customer", "warehouse_partner"}
        for record in self:
            if record.business_type not in valid_types:
                raise ValidationError(_("Business Type 只能是 Customer、Warehouse Partner 或空值。"))
