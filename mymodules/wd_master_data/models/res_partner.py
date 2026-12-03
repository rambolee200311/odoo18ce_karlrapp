from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class ResPartner(models.Model):
    """在原生联系人上维护可复用的客户与货主身份。"""

    _inherit = "res.partner"

    wd_is_customer = fields.Boolean(string="3PL Customer", index=True)
    wd_customer_code = fields.Char(string="Customer Code", size=40, index=True)
    wd_is_owner = fields.Boolean(string="Inventory Owner", index=True)
    wd_owner_code = fields.Char(string="Owner Code", size=40, index=True)

    _sql_constraints = [
        (
            "wd_customer_code_unique",
            "unique(wd_customer_code)",
            "Customer Code must be unique.",
        ),
        (
            "wd_owner_code_unique",
            "unique(wd_owner_code)",
            "Owner Code must be unique.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """创建联系人时去除业务代码首尾空白，保留 Odoo 原生创建流程。"""
        normalized_vals = [self._wd_normalize_codes(vals) for vals in vals_list]
        self._wd_check_master_data_write(normalized_vals)
        self._wd_check_unique_codes(normalized_vals)
        return super().create(normalized_vals)

    def write(self, vals):
        """更新联系人时统一标准化代码，避免空白导致重复身份。"""
        normalized = self._wd_normalize_codes(vals)
        self._wd_check_master_data_write([normalized])
        code_fields = (
            "wd_customer_code",
            "wd_is_customer",
            "wd_owner_code",
            "wd_is_owner",
        )
        effective_vals = [
            {
                field_name: normalized.get(field_name, getattr(partner, field_name))
                for field_name in code_fields
            }
            for partner in self
        ]
        self._wd_check_unique_codes(effective_vals, excluded_ids=self.ids)
        return super().write(normalized)

    @api.model
    def _wd_check_master_data_write(self, vals_list):
        """限制客户/货主角色字段的维护权，普通用户仍可编辑联系人常规信息。"""
        protected_fields = {
            "wd_is_customer",
            "wd_customer_code",
            "wd_is_owner",
            "wd_owner_code",
        }
        if self.env.su or self.env.user.has_group("wd_master_data.group_master_data_manager"):
            return
        if any(protected_fields.intersection(vals) for vals in vals_list):
            raise AccessError(
                _("Only Master Data Managers can maintain customer and owner roles/codes.")
            )

    @api.model
    def _wd_normalize_codes(self, vals):
        """复制并标准化客户/货主代码，不修改调用方提供的字典。"""
        normalized = dict(vals)
        for field_name in ("wd_customer_code", "wd_owner_code"):
            if field_name in normalized and isinstance(normalized[field_name], str):
                normalized[field_name] = normalized[field_name].strip() or False
        return normalized

    @api.model
    def _wd_check_unique_codes(self, vals_list, excluded_ids=None):
        """写入前检查角色代码，数据库唯一约束仍负责并发事务竞争。"""
        excluded_ids = excluded_ids or []
        for field_name, role_field, label in (
            ("wd_customer_code", "wd_is_customer", _("Customer Code")),
            ("wd_owner_code", "wd_is_owner", _("Owner Code")),
        ):
            seen_codes = set()
            for vals in vals_list:
                code = vals.get(field_name)
                if code and vals.get(role_field, True):
                    if code in seen_codes:
                        raise ValidationError(_("%s must be unique.") % label)
                    seen_codes.add(code)
                    domain = [(field_name, "=", code)]
                    if excluded_ids:
                        domain.append(("id", "not in", excluded_ids))
                    if self.sudo().search_count(domain):
                        raise ValidationError(_("%s must be unique.") % label)

    @api.constrains("wd_is_customer", "wd_customer_code", "wd_is_owner", "wd_owner_code")
    def _check_wd_role_codes(self):
        """确保只有启用对应主数据角色的联系人才能配置角色代码。"""
        for partner in self:
            if partner.wd_customer_code and not partner.wd_is_customer:
                raise ValidationError(
                    _("Enable the 3PL Customer role before setting a Customer Code.")
                )
            if partner.wd_owner_code and not partner.wd_is_owner:
                raise ValidationError(
                    _("Enable the Inventory Owner role before setting an Owner Code.")
                )
