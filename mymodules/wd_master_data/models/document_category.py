from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class DocumentCategory(models.Model):
    """维护入库收货类别和出库发货类别，并可选关联原生作业类型。"""

    _name = "wd.master.document.category"
    _description = "Inbound / Outbound Document Category"
    _order = "direction, sequence, name, id"

    name = fields.Char(string="Name", required=True, size=80, translate=True)
    code = fields.Char(string="Code", required=True, size=40, index=True)
    direction = fields.Selection(
        [("inbound", "Inbound Receipt"), ("outbound", "Outbound Delivery")],
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="restrict",
    )
    operation_type_id = fields.Many2one(
        "stock.picking.type",
        string="Default Operation Type",
        index=True,
        ondelete="restrict",
        check_company=True,
        help="可选关联 Odoo 原生作业类型；业务类别本身不会执行库存移动。",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True, index=True)

    _sql_constraints = [
        (
            "wd_document_category_unique",
            "unique(company_id, direction, code)",
            "Category Code must be unique per company and direction.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """标准化类别代码后创建记录。"""
        normalized_vals = [self._normalize_code(vals) for vals in vals_list]
        self._check_unique_codes(normalized_vals)
        return super().create(normalized_vals)

    def write(self, vals):
        """更新类别代码时去除首尾空白。"""
        normalized = self._normalize_code(vals)
        effective_vals = [
            {
                "company_id": normalized.get("company_id", category.company_id.id),
                "direction": normalized.get("direction", category.direction),
                "code": normalized.get("code", category.code),
            }
            for category in self
        ]
        self._check_unique_codes(effective_vals, excluded_ids=self.ids)
        return super().write(normalized)

    @api.model
    def _normalize_code(self, vals):
        """复制并标准化类别代码。"""
        normalized = dict(vals)
        if isinstance(normalized.get("code"), str):
            normalized["code"] = normalized["code"].strip()
        return normalized

    @api.model
    def _check_unique_codes(self, vals_list, excluded_ids=None):
        """写入前校验公司、方向和类别代码，数据库约束覆盖并发竞争。"""
        excluded_ids = excluded_ids or []
        seen_keys = set()
        for vals in vals_list:
            if not all(vals.get(field_name) for field_name in ("company_id", "direction", "code")):
                continue
            key = (vals["company_id"], vals["direction"], vals["code"])
            if key in seen_keys:
                raise ValidationError(_("Category Code must be unique per company and direction."))
            seen_keys.add(key)
            domain = [
                ("company_id", "=", key[0]),
                ("direction", "=", key[1]),
                ("code", "=", key[2]),
            ]
            if excluded_ids:
                domain.append(("id", "not in", excluded_ids))
            if self.sudo().search_count(domain):
                raise ValidationError(_("Category Code must be unique per company and direction."))

    @api.constrains("direction", "company_id", "operation_type_id", "code")
    def _check_operation_type(self):
        """确保可选作业类型与类别方向及公司相符。"""
        for category in self:
            if not category.code or not category.code.strip():
                raise ValidationError(_("Category Code cannot be empty."))
            operation = category.operation_type_id
            if not operation:
                continue
            expected_code = "incoming" if category.direction == "inbound" else "outgoing"
            if operation.code != expected_code:
                raise ValidationError(
                    _("The operation type direction does not match the document category.")
                )
            if operation.company_id and operation.company_id != category.company_id:
                raise ValidationError(
                    _("The operation type and document category must belong to the same company.")
                )
