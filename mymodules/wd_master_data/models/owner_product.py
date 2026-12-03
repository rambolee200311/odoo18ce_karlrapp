from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class OwnerProduct(models.Model):
    """关联货主外部产品代码与 Odoo 原生产品变体，不复制产品档案。"""

    _name = "wd.master.owner.product"
    _description = "Owner Product"
    _rec_name = "owner_product_code"
    _order = "owner_id, owner_product_code, id"

    owner_id = fields.Many2one(
        "res.partner",
        string="Inventory Owner",
        required=True,
        index=True,
        ondelete="restrict",
        domain="[('wd_is_owner', '=', True)]",
    )
    owner_product_code = fields.Char(string="Owner Product Code", required=True, size=100, index=True)
    product_id = fields.Many2one(
        "product.product",
        string="Odoo Product Variant",
        required=True,
        index=True,
        ondelete="restrict",
    )
    owner_product_name = fields.Char(string="Owner Product Name")
    active = fields.Boolean(default=True, index=True)

    _sql_constraints = [
        (
            "wd_owner_product_code_unique",
            "unique(owner_id, owner_product_code)",
            "Owner Product Code must be unique for the selected owner.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """标准化货主产品代码并创建映射。"""
        normalized_vals = [self._normalize_code(vals) for vals in vals_list]
        self._check_unique_codes(normalized_vals)
        return super().create(normalized_vals)

    def write(self, vals):
        """更新货主产品映射时使用相同的代码标准化规则。"""
        normalized = self._normalize_code(vals)
        effective_vals = [
            {
                "owner_id": normalized.get("owner_id", mapping.owner_id.id),
                "owner_product_code": normalized.get(
                    "owner_product_code", mapping.owner_product_code
                ),
            }
            for mapping in self
        ]
        self._check_unique_codes(effective_vals, excluded_ids=self.ids)
        return super().write(normalized)

    @api.model
    def _normalize_code(self, vals):
        """复制并去除外部产品代码首尾空白。"""
        normalized = dict(vals)
        if isinstance(normalized.get("owner_product_code"), str):
            normalized["owner_product_code"] = normalized["owner_product_code"].strip()
        return normalized

    @api.model
    def _check_unique_codes(self, vals_list, excluded_ids=None):
        """写入前检查同一货主的代码，数据库约束覆盖并发冲突。"""
        excluded_ids = excluded_ids or []
        seen_keys = set()
        for vals in vals_list:
            owner_id = vals.get("owner_id")
            code = vals.get("owner_product_code")
            if not owner_id or not code:
                continue
            key = (owner_id, code)
            if key in seen_keys:
                raise ValidationError(_("Owner Product Code must be unique per owner."))
            seen_keys.add(key)
            domain = [("owner_id", "=", owner_id), ("owner_product_code", "=", code)]
            if excluded_ids:
                domain.append(("id", "not in", excluded_ids))
            if self.sudo().search_count(domain):
                raise ValidationError(_("Owner Product Code must be unique per owner."))

    @api.constrains("owner_id", "owner_product_code", "product_id")
    def _check_owner_product(self):
        """保证映射指向货主和已追踪的 Odoo 产品变体。"""
        for mapping in self:
            if not mapping.owner_id.wd_is_owner:
                raise ValidationError(_("The selected contact is not marked as an Inventory Owner."))
            if not mapping.owner_product_code:
                raise ValidationError(_("Owner Product Code cannot be empty."))
            if not mapping.product_id:
                raise ValidationError(_("An Odoo Product Variant is required."))
            if (
                mapping.owner_id.company_id
                and mapping.product_id.company_id
                and mapping.owner_id.company_id != mapping.product_id.company_id
            ):
                raise ValidationError(
                    _("The owner and product variant must belong to the same company.")
                )

    @api.model
    def _initialize_standard_demo_mappings(self):
        """幂等初始化 demo 主数据映射；仅供 Odoo 安装/升级数据阶段调用。"""
        mapping_specs = [
            ("demo_owner_a", "demo_product_owner_a", "MD-SHARED-001"),
            ("demo_owner_b", "demo_product_owner_b", "MD-SHARED-001"),
            ("demo_owner_a", "demo_product_lot", "MD-LOT-001"),
            ("demo_owner_a", "demo_product_serial", "MD-SERIAL-001"),
        ]
        for owner_xmlid, product_xmlid, owner_code in mapping_specs:
            owner = self.env.ref(f"wd_master_data.{owner_xmlid}")
            template = self.env.ref(f"wd_master_data.{product_xmlid}")
            product = template.product_variant_id
            mapping = self.search(
                [
                    ("owner_id", "=", owner.id),
                    ("owner_product_code", "=", owner_code),
                ],
                limit=1,
            )
            if mapping:
                if mapping.product_id != product:
                    raise ValidationError(
                        _(
                            "The standard mapping %(code)s for owner %(owner)s already points to "
                            "another product; it was not overwritten.",
                            code=owner_code,
                            owner=owner.display_name,
                        )
                    )
                if mapping.owner_product_name != template.name:
                    mapping.write({"owner_product_name": template.name})
                continue
            self.create(
                {
                    "owner_id": owner.id,
                    "owner_product_code": owner_code,
                    "product_id": product.id,
                    "owner_product_name": template.name,
                }
            )
