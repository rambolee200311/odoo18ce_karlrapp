from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WdOutboundOrder(models.Model):
    """管理出库订单、拣货/查验/离仓留痕及唯一原生 Outgoing Picking。"""

    _name = "wd.order.outbound"
    _description = "WD Outbound Order"
    _inherit = "wd.order.base"
    _order = "id desc"
    _wd_sequence_code = "wd.order.outbound"
    _wd_line_field = "outbound_line_ids"
    _wd_operation_parent_field = "outbound_order_id"
    _wd_picking_field = "picking_id"
    _wd_lifecycle_fields = {"state", "pick_down_state", "inspection_state", "departure_state"}
    _wd_initial_lifecycle_values = {
        "state": "draft", "pick_down_state": "pending",
        "inspection_state": "pending", "departure_state": "pending",
    }

    delivery_category_id = fields.Many2one(
        "wd.master.document.category", string="Delivery Category", required=True, ondelete="restrict",
        domain="[('direction', '=', 'outbound'), ('company_id', '=', company_id)]",
    )
    recipient_id = fields.Many2one("res.partner", string="Recipient", ondelete="restrict")
    outbound_line_ids = fields.One2many("wd.order.outbound.line", "order_id", string="Products")
    operation_ids = fields.One2many("wd.order.operation", "outbound_order_id", string="Operation History", readonly=True)
    picking_id = fields.Many2one("stock.picking", string="Delivery Picking", readonly=True, copy=False, ondelete="restrict")
    pick_down_state = fields.Selection(
        [("pending", "Pending"), ("done", "Picking Down Complete")], default="pending", required=True, tracking=True,
    )
    inspection_state = fields.Selection(
        [("pending", "Pending"), ("done", "Picking Inspection Complete")], default="pending", required=True, tracking=True,
    )
    departure_state = fields.Selection(
        [("pending", "Pending"), ("done", "Departure Confirmed")], default="pending", required=True, tracking=True,
    )

    _sql_constraints = [
        ("wd_outbound_ref_company_uniq", "unique(company_id, reference)", "Outbound reference must be unique per company."),
        ("wd_outbound_name_company_uniq", "unique(company_id, name)", "Outbound number must be unique per company."),
    ]

    @api.constrains("delivery_category_id", "company_id")
    def _check_delivery_category(self):
        """确认发货类别方向及公司与订单一致。"""
        for order in self:
            if order.delivery_category_id and (
                order.delivery_category_id.direction != "outbound"
                or order.delivery_category_id.company_id != order.company_id
            ):
                raise ValidationError(_("The delivery category must be outbound and belong to the order company."))

    def action_create_delivery(self):
        """创建并分配唯一 Outgoing Picking；预留阶段不扣减物理库存。"""
        for order in self:
            if order.state != "confirmed":
                raise UserError(_("Confirm the outbound order before creating its delivery picking."))
            if order.picking_id:
                return order._wd_open_picking(order.picking_id)
            order._wd_validate_lines("outbound_line_ids")
            picking_type = order.delivery_category_id.operation_type_id or order.warehouse_id.out_type_id
            if not picking_type or picking_type.code != "outgoing" or picking_type.company_id != order.company_id:
                raise UserError(_("The delivery category must resolve to an outgoing operation type for this company."))
            source = picking_type.default_location_src_id
            destination = picking_type.default_location_dest_id
            moves = []
            for line in order.outbound_line_ids:
                moves.append({
                    "name": line.product_id.display_name,
                    "product_id": line.product_id.id,
                    "product_uom": line.product_uom_id.id,
                    "product_uom_qty": line.quantity,
                    "location_id": source.id,
                    "location_dest_id": destination.id,
                    "restrict_partner_id": order.owner_id.id,
                })
            picking = self.env["wd.order.base"]._wd_create_stock_picking(
                order, picking_type, moves, "wd_outbound_order_id",
            )
            order.write({"picking_id": picking.id})
            picking.action_assign()
            return order._wd_open_picking(picking)
        return True

    def action_pick_down_complete(self):
        """独立确认拣货下架，只记录作业事实，不创建额外 Picking 或扣库存。"""
        for order in self:
            if order.state != "confirmed" or not order.picking_id:
                raise UserError(_("Create the delivery picking before confirming picking down."))
            if order.pick_down_state == "done":
                raise UserError(_("Picking down has already been confirmed."))
            order._wd_write_lifecycle({"pick_down_state": "done"})
            order._wd_create_operation("pick_down", picking=order.picking_id)
        return True

    def action_picking_inspection_complete(self):
        """独立确认查验拣货，不改变 Stock Move 或库存数量。"""
        for order in self:
            if order.state != "confirmed" or order.pick_down_state != "done":
                raise UserError(_("Confirm picking down before completing picking inspection."))
            if order.inspection_state == "done":
                raise UserError(_("Picking inspection has already been confirmed."))
            order._wd_write_lifecycle({"inspection_state": "done"})
            order._wd_create_operation("pick_check", picking=order.picking_id)
            order._wd_publish_standard_event(
                "outbound.prepared",
                order._wd_picking_event_values(order.picking_id),
                picking=order.picking_id,
                operation_code="pick_check",
            )
        return True

    def action_departure_complete(self):
        """在实际 Outgoing Picking 已完成后记录离仓事实，不重复扣减库存。"""
        for order in self:
            if order.state != "confirmed" or order.inspection_state != "done":
                raise UserError(_("Complete picking inspection before confirming departure."))
            if not order.picking_id or order.picking_id.state != "done":
                raise UserError(_("Validate the related outgoing picking before confirming departure."))
            if order.departure_state == "done":
                raise UserError(_("Departure has already been confirmed."))
            order._wd_write_lifecycle({"departure_state": "done", "state": "done"})
            order._wd_create_operation("departure", picking=order.picking_id)
            order._wd_publish_standard_event(
                "outbound.shipped",
                order._wd_picking_event_values(order.picking_id),
                picking=order.picking_id,
                operation_code="departure",
            )
        return True

    def action_open_picking(self):
        """打开当前订单关联的原生 Delivery Picking。"""
        self.ensure_one()
        if not self.picking_id:
            raise UserError(_("No delivery picking has been created."))
        return self._wd_open_picking(self.picking_id)

    def _wd_open_picking(self, picking):
        """返回原生 Picking 表单动作。"""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Delivery"),
            "res_model": "stock.picking", "res_id": picking.id, "view_mode": "form", "target": "current",
        }


class WdOutboundOrderLine(models.Model):
    """保存出库需求；实际 Package、Lot/SN 和分配数量位于原生作业行。"""

    _name = "wd.order.outbound.line"
    _description = "WD Outbound Order Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one("wd.order.outbound", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    owner_id = fields.Many2one(related="order_id.owner_id", store=True, index=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", check_company=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit of Measure", readonly=True)
    quantity = fields.Float(required=True, default=1.0, digits="Product Unit of Measure")
    remark = fields.Char()

    @api.constrains("order_id", "product_id", "quantity")
    def _check_line(self):
        """校验出库行只属于草稿订单，数量为正且货主产品映射有效。"""
        for line in self:
            if line.order_id.state != "draft":
                raise ValidationError(_("Outbound order lines can only be changed while the order is draft."))
            if line.quantity <= 0:
                raise ValidationError(_("Outbound quantity must be greater than zero."))
            line.order_id._wd_validate_product_owner(line.product_id)

    def write(self, vals):
        """订单确认后禁止修改出库需求行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Outbound order lines are locked after order confirmation."))
        return super().write(vals)

    def unlink(self):
        """仅允许删除草稿出库行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Outbound order lines are locked after order confirmation."))
        return super().unlink()
