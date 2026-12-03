from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class ProjectProject(models.Model):
    """为原生项目增加 3PL 客户、货主及默认仓库的主数据关系。"""

    _inherit = "project.project"

    wd_code = fields.Char(string="Project Code", size=40, index=True)
    wd_customer_id = fields.Many2one(
        "res.partner",
        string="3PL Customer",
        index=True,
        ondelete="restrict",
        domain="[('wd_is_customer', '=', True)]",
    )
    wd_owner_id = fields.Many2one(
        "res.partner",
        string="Inventory Owner",
        index=True,
        ondelete="restrict",
        domain="[('wd_is_owner', '=', True)]",
    )
    wd_warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Default Warehouse",
        index=True,
        ondelete="restrict",
        check_company=True,
    )

    _sql_constraints = [
        (
            "wd_project_code_company_unique",
            "unique(company_id, wd_code)",
            "Project Code must be unique per company.",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """标准化项目代码后交由 Odoo Project 执行完整创建流程。"""
        normalized_vals = [self._wd_normalize_code(vals) for vals in vals_list]
        self._wd_check_master_data_write(normalized_vals)
        self._wd_check_unique_codes(normalized_vals)
        return super().create(normalized_vals)

    def write(self, vals):
        """标准化项目代码，并保留原生公司及项目访问控制。"""
        normalized = self._wd_normalize_code(vals)
        self._wd_check_master_data_write([normalized])
        effective_vals = [
            {
                "company_id": normalized.get("company_id", project.company_id.id),
                "wd_code": normalized.get("wd_code", project.wd_code),
            }
            for project in self
        ]
        self._wd_check_unique_codes(effective_vals, excluded_ids=self.ids)
        return super().write(normalized)

    @api.model
    def _wd_check_master_data_write(self, vals_list):
        """只有主数据管理员可维护项目编码及客户/货主/默认仓库关联。"""
        protected_fields = {
            "wd_code",
            "wd_customer_id",
            "wd_owner_id",
            "wd_warehouse_id",
        }
        if self.env.su or self.env.user.has_group("wd_master_data.group_master_data_manager"):
            return
        if any(protected_fields.intersection(vals) for vals in vals_list):
            raise AccessError(
                _("Only Master Data Managers can maintain project master data relations.")
            )

    @api.model
    def _wd_normalize_code(self, vals):
        """复制并去除项目代码首尾空白。"""
        normalized = dict(vals)
        if isinstance(normalized.get("wd_code"), str):
            normalized["wd_code"] = normalized["wd_code"].strip() or False
        return normalized

    @api.model
    def _wd_check_unique_codes(self, vals_list, excluded_ids=None):
        """写入前校验公司内项目代码，数据库唯一约束处理并发竞争。"""
        excluded_ids = excluded_ids or []
        seen_keys = set()
        for vals in vals_list:
            code = vals.get("wd_code")
            if not code:
                continue
            company_id = vals.get("company_id") or self.env.company.id
            key = (company_id, code)
            if key in seen_keys:
                raise ValidationError(_("Project Code must be unique per company."))
            seen_keys.add(key)
            domain = [("company_id", "=", company_id), ("wd_code", "=", code)]
            if excluded_ids:
                domain.append(("id", "not in", excluded_ids))
            if self.sudo().search_count(domain):
                raise ValidationError(_("Project Code must be unique per company."))

    @api.constrains("wd_customer_id", "wd_owner_id", "wd_warehouse_id", "company_id")
    def _check_wd_master_relations(self):
        """校验项目关联的客户、货主角色和仓库公司，避免保存失配关系。"""
        for project in self:
            if project.wd_customer_id and not project.wd_customer_id.wd_is_customer:
                raise ValidationError(_("The selected contact is not marked as a 3PL Customer."))
            if project.wd_owner_id and not project.wd_owner_id.wd_is_owner:
                raise ValidationError(_("The selected contact is not marked as an Inventory Owner."))
            if (
                project.wd_warehouse_id
                and project.company_id
                and project.wd_warehouse_id.company_id != project.company_id
            ):
                raise ValidationError(
                    _("The project's default warehouse must belong to the same company.")
                )
