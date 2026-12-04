from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WdOrderBase(models.AbstractModel):
    """为四类 WMS 订单提供共同身份、主数据关系和受限生命周期。"""

    _name = "wd.order.base"
    _description = "WD Warehouse Order Base"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _abstract = True

    _wd_sequence_code = ""
    _wd_line_field = "line_ids"
    _wd_operation_field = "operation_ids"
    _wd_operation_parent_field = ""
    _wd_picking_field = ""
    _wd_lifecycle_fields = {"state"}
    _wd_initial_lifecycle_values = {"state": "draft"}

    name = fields.Char(string="Order Number", required=True, copy=False, readonly=True, default="New", index=True)
    reference = fields.Char(string="External Reference", required=True, index=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company,
        index=True, tracking=True, ondelete="restrict",
    )
    project_id = fields.Many2one(
        "project.project", string="Project", required=True, index=True, tracking=True,
        ondelete="restrict", check_company=True,
    )
    owner_id = fields.Many2one(
        related="project_id.wd_owner_id", string="Inventory Owner", store=True, readonly=True, index=True,
    )
    customer_id = fields.Many2one(
        related="project_id.wd_customer_id", string="3PL Customer", store=True, readonly=True, index=True,
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse", string="Warehouse", required=True, index=True, tracking=True,
        ondelete="restrict", check_company=True,
    )
    order_date = fields.Date(string="Order Date", required=True, default=fields.Date.context_today, tracking=True)
    remark = fields.Text(string="Remark")
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed"), ("done", "Done"), ("cancelled", "Cancelled")],
        string="State", required=True, default="draft", index=True, tracking=True,
    )

    _sql_constraints = [
        ("wd_order_reference_company_unique", "unique(company_id, reference)", "The reference must be unique per company."),
        ("wd_order_name_company_unique", "unique(company_id, name)", "The order number must be unique per company."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """给草稿业务单分配独立序号，拒绝创建时伪造已执行的作业状态。"""
        prepared = []
        for values in vals_list:
            vals = dict(values)
            for field_name, initial_value in self._wd_initial_lifecycle_values.items():
                requested_value = vals.get(field_name, self.env.context.get("default_" + field_name, initial_value))
                if requested_value != initial_value:
                    raise UserError(_("Warehouse operation states can only be changed through business actions."))
            if vals.get("name", "New") == "New":
                code = self._wd_sequence_code
                vals["name"] = self.env["ir.sequence"].next_by_code(code) if code else False
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        """锁定已确认订单，并阻止 RPC/表单直接改写必须留痕的生命周期字段。"""
        protected = {
            "reference", "company_id", "project_id", "warehouse_id", "order_date", "remark",
            "line_ids", "inbound_line_ids", "outbound_line_ids", "transfer_line_ids", "count_line_ids",
        }
        if self._wd_lifecycle_fields.intersection(vals):
            raise UserError(_("Use the corresponding warehouse business action to change operation status."))
        if protected.intersection(vals) and any(order.state != "draft" for order in self):
            raise UserError(_("Confirmed orders cannot be edited; cancel before warehouse work starts."))
        return super().write(vals)

    def _wd_write_lifecycle(self, vals):
        """仅供经过前置条件验证的模型按钮写入生命周期状态。"""
        return super(WdOrderBase, self).write(vals)

    @api.constrains("company_id", "project_id", "warehouse_id")
    def _check_order_scope(self):
        """确保订单项目、货主关系和仓库公司来自同一业务范围。"""
        for order in self:
            if order.project_id.company_id and order.project_id.company_id != order.company_id:
                raise ValidationError(_("The project must belong to the order company."))
            if not order.project_id.wd_owner_id or not order.project_id.wd_owner_id.wd_is_owner:
                raise ValidationError(_("The project must have a valid inventory owner."))
            if order.warehouse_id.company_id != order.company_id:
                raise ValidationError(_("The warehouse must belong to the order company."))

    def _wd_validate_product_owner(self, product):
        """校验产品变体已通过 Master Data 映射到当前订单货主。"""
        self.ensure_one()
        mapping = self.env["wd.master.owner.product"].search_count([
            ("owner_id", "=", self.owner_id.id), ("product_id", "=", product.id), ("active", "=", True),
        ])
        if not mapping:
            raise ValidationError(_("Product %(product)s is not mapped to owner %(owner)s.",
                                    product=product.display_name, owner=self.owner_id.display_name))

    def _wd_validate_lines(self, line_field):
        """确认订单至少有一行，并逐行验证货主产品映射。"""
        self.ensure_one()
        lines = self[line_field]
        if not lines:
            raise UserError(_("An order must contain at least one product line."))
        for line in lines:
            self._wd_validate_product_owner(line.product_id)

    def action_confirm(self):
        """确认订单指令；该动作只改变订单状态，不移动库存。"""
        for order in self:
            if order.state != "draft":
                raise UserError(_("Only draft orders can be confirmed."))
            order._wd_validate_lines(order._wd_line_field)
            order._wd_write_lifecycle({"state": "confirmed"})
        return True

    def _wd_create_operation(self, operation_code, picking=False, note=False):
        """在当前业务事务中记录操作节点、人员、时间和关联 Picking。"""
        self.ensure_one()
        parent_field = self._wd_operation_parent_field
        if not parent_field:
            raise UserError(_("The operation log relation is not configured."))
        vals = {
            parent_field: self.id,
            "order_type": {
                "wd.order.inbound": "inbound", "wd.order.outbound": "outbound",
                "wd.order.transfer": "transfer", "wd.order.stocktake": "stocktake",
            }[self._name],
            "operation_code": operation_code,
            "user_id": self.env.user.id,
            "operation_time": fields.Datetime.now(),
            "picking_id": picking.id if picking else False,
            "note": note or False,
            "company_id": self.company_id.id,
        }
        self.env["wd.order.operation"].create(vals)

    def _wd_owner_product_code(self, product):
        """返回订单货主下产品的外部编码，供标准 Webhook 使用。"""
        self.ensure_one()
        mapping = self.env["wd.master.owner.product"].search([
            ("owner_id", "=", self.owner_id.id), ("product_id", "=", product.id), ("active", "=", True),
        ], limit=2)
        if len(mapping) != 1:
            raise ValidationError(_("The product must have one active owner product code before publishing an event."))
        return mapping.owner_product_code

    def _wd_order_line_event_values(self, lines, quantity_field="quantity"):
        """把订单明细转换成标准 Webhook 行，不暴露 Odoo 内部记录 ID。"""
        self.ensure_one()
        return [{
            "product_code": self._wd_owner_product_code(line.product_id),
            "product_name": line.product_id.display_name,
            "quantity": line[quantity_field],
            "uom_name": line.product_uom_id.name,
        } for line in lines.sorted(lambda item: (item.sequence, item.id))]

    def _wd_picking_event_values(self, picking):
        """从一张实际 Picking 的 move line 生成不可变的物理作业快照。"""
        self.ensure_one()
        values = []
        for line in picking.move_line_ids.sorted(lambda item: (item.id,)):
            if not line.quantity:
                continue
            package = line.result_package_id or line.package_id
            values.append({
                "product_code": self._wd_owner_product_code(line.product_id),
                "product_name": line.product_id.display_name,
                "quantity": line.quantity,
                "uom_name": line.product_uom_id.name,
                "lot_name": line.lot_id.name or None,
                "package_code": package.name or None,
                "source_location": line.location_id.complete_name,
                "destination_location": line.location_dest_id.complete_name,
            })
        return values

    def _wd_publish_standard_event(self, event_code, details, picking=False, operation_code=None):
        """在当前业务事务中登记 Event/Delivery，HTTP 由已提交的 Core Outbox 后续发送。

        Project Scope 采用业务 Project 的稳定代码；如果 Core 尚无该范围标识，则由
        Order Management 在本事务内补建，避免事件意外匹配无范围的全局订阅。
        """
        self.ensure_one()
        project_code = self.project_id.wd_code
        if not project_code:
            raise ValidationError(_("A project code is required to publish a scoped business event."))
        scope_model = self.env["wd.api.core.scope"].sudo()
        scope = scope_model.search([
            ("scope_type", "=", "project"), ("scope_key", "=", project_code), ("active", "=", True),
        ], limit=2)
        if len(scope) > 1:
            raise ValidationError(_("The project has more than one active Core scope identity."))
        if not scope:
            scope = scope_model.create({
                "scope_type": "project", "scope_key": project_code, "name": self.project_id.name,
            })
        document_type = {
            "wd.order.inbound": "inbound", "wd.order.outbound": "outbound",
            "wd.order.transfer": "transfer", "wd.order.stocktake": "stocktake",
        }.get(self._name)
        payload = {
            "event_code": event_code,
            "schema_version": "1",
            "occurred_at": fields.Datetime.to_string(fields.Datetime.now()),
            "company_name": self.company_id.name,
            "project_code": project_code,
            "owner_code": self.owner_id.wd_owner_code,
            "warehouse_code": self.warehouse_id.code,
            "order_type": document_type,
            "order_number": self.name,
            "reference": self.reference,
            "order_state": self.state,
            "details": details,
        }
        if picking:
            payload["picking_name"] = picking.name
        if operation_code:
            payload["operation_code"] = operation_code
        return self.env["wd.api.core.webhook.service"].sudo().publish_event(
            event_code=event_code,
            event_key="%s:%s:%s" % (self._name, self.id, event_code),
            business_model=self._name,
            business_record_id=self.id,
            business_key=self.reference,
            payload=payload,
            scope_ids=scope.ids,
        )

    def action_cancel(self):
        """在无已发生作业事实时取消订单，并保留可撤销的原生 Picking。"""
        for order in self:
            if order.state not in ("draft", "confirmed"):
                raise UserError(_("Only unfinished orders can be cancelled."))
            operation_field = getattr(order, order._wd_operation_field)
            if operation_field:
                raise UserError(_("An order with recorded warehouse operations cannot be cancelled."))
            picking = getattr(order, order._wd_picking_field) if order._wd_picking_field else False
            if picking and picking.state == "done":
                raise UserError(_("An order with a completed stock operation cannot be cancelled."))
            if picking and picking.state not in ("cancel", "done"):
                picking.action_cancel()
            order._wd_write_lifecycle({"state": "cancelled"})
            order._wd_create_operation("cancelled", picking=picking)
        return True

    @api.model
    def _wd_create_stock_picking(self, order, picking_type, moves, relation_field):
        """按订单和仓库原生作业类型创建唯一 Picking，不创建平行库存事实。"""
        if not picking_type or not picking_type.default_location_src_id or not picking_type.default_location_dest_id:
            raise UserError(_("The warehouse operation type needs default source and destination locations."))
        vals = {
            "picking_type_id": picking_type.id,
            "company_id": order.company_id.id,
            "location_id": picking_type.default_location_src_id.id,
            "location_dest_id": picking_type.default_location_dest_id.id,
            "owner_id": order.owner_id.id,
            "origin": order.reference,
            relation_field: order.id,
            "move_ids": [(0, 0, move) for move in moves],
        }
        picking = self.env["stock.picking"].create(vals)
        picking.action_confirm()
        return picking
