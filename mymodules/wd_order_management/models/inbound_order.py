from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WdInboundOrder(models.Model):
    """管理入库指令、验货留痕和一个实际 Incoming Picking。"""

    _name = "wd.order.inbound"
    _description = "WD Inbound Order"
    _inherit = "wd.order.base"
    _order = "id desc"
    _wd_sequence_code = "wd.order.inbound"
    _wd_line_field = "inbound_line_ids"
    _wd_operation_parent_field = "inbound_order_id"
    _wd_picking_field = "picking_id"
    _wd_lifecycle_fields = {"state", "inspection_state", "putaway_state"}
    _wd_initial_lifecycle_values = {
        "state": "draft", "inspection_state": "pending", "putaway_state": "pending",
    }

    receipt_category_id = fields.Many2one(
        "wd.master.document.category", string="Receipt Category", required=True, ondelete="restrict",
        domain="[('direction', '=', 'inbound'), ('company_id', '=', company_id)]",
    )
    inbound_line_ids = fields.One2many("wd.order.inbound.line", "order_id", string="Products")
    operation_ids = fields.One2many("wd.order.operation", "inbound_order_id", string="Operation History", readonly=True)
    picking_id = fields.Many2one("stock.picking", string="Receipt Picking", readonly=True, copy=False, ondelete="restrict")
    inspection_state = fields.Selection(
        [("pending", "Pending Inspection"), ("done", "Inspection Complete")], default="pending", required=True, tracking=True,
    )
    putaway_state = fields.Selection(
        [("pending", "Pending Putaway"), ("done", "Putaway Complete")], default="pending", required=True, tracking=True,
    )

    _sql_constraints = [
        ("wd_inbound_ref_company_uniq", "unique(company_id, reference)", "Inbound reference must be unique per company."),
        ("wd_inbound_name_company_uniq", "unique(company_id, name)", "Inbound number must be unique per company."),
    ]

    @api.constrains("receipt_category_id", "company_id")
    def _check_receipt_category(self):
        """确认收货类别方向及公司与订单一致。"""
        for order in self:
            if order.receipt_category_id and (
                order.receipt_category_id.direction != "inbound"
                or order.receipt_category_id.company_id != order.company_id
            ):
                raise ValidationError(_("The receipt category must be inbound and belong to the order company."))

    def action_inspection_complete(self):
        """独立确认验货，只记录业务事实而不创建库存移动。"""
        for order in self:
            if order.state != "confirmed" or order.inspection_state != "pending":
                raise UserError(_("Inspection can only be confirmed once on a confirmed inbound order."))
            order._wd_write_lifecycle({"inspection_state": "done"})
            order._wd_create_operation("inspection")
            order._wd_publish_standard_event(
                "inbound.received",
                order._wd_order_line_event_values(order.inbound_line_ids),
                operation_code="inspection",
            )
        return True

    def action_create_receipt(self):
        """根据入库订单生成唯一 Incoming Picking，库存仍待原生验证时入账。"""
        for order in self:
            if order.state != "confirmed" or order.inspection_state != "done":
                raise UserError(_("Complete inbound inspection before creating the receipt."))
            if order.picking_id:
                return order._wd_open_picking(order.picking_id)
            order._wd_validate_lines("inbound_line_ids")
            picking_type = order.receipt_category_id.operation_type_id or order.warehouse_id.in_type_id
            if not picking_type or picking_type.code != "incoming" or picking_type.company_id != order.company_id:
                raise UserError(_("The receipt category must resolve to an incoming operation type for this company."))
            source = picking_type.default_location_src_id
            destination = picking_type.default_location_dest_id
            moves = []
            for line in order.inbound_line_ids:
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
                order, picking_type, moves, "wd_inbound_order_id",
            )
            order.write({"picking_id": picking.id})
            return order._wd_open_picking(picking)
        return True

    def action_putaway_complete(self):
        """在已完成的 Receipt 上记录上架完成，不重复创建库存移动。"""
        for order in self:
            if order.state != "confirmed" or order.inspection_state != "done":
                raise UserError(_("Inbound inspection must be complete before putaway."))
            if not order.picking_id or order.picking_id.state != "done":
                raise UserError(_("Validate the related incoming picking before confirming putaway."))
            if order.putaway_state == "done":
                raise UserError(_("Putaway has already been confirmed."))
            order._wd_write_lifecycle({"putaway_state": "done", "state": "done"})
            order._wd_create_operation("putaway", picking=order.picking_id)
            order._wd_publish_standard_event(
                "inbound.completed",
                order._wd_picking_event_values(order.picking_id),
                picking=order.picking_id,
                operation_code="putaway",
            )
        return True

    def action_open_picking(self):
        """打开当前订单关联的唯一原生 Receipt。"""
        self.ensure_one()
        if not self.picking_id:
            raise UserError(_("No receipt picking has been created."))
        return self._wd_open_picking(self.picking_id)

    def _wd_open_picking(self, picking):
        """返回原生 Picking 表单动作供用户处理实际库存明细。"""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Receipt"),
            "res_model": "stock.picking", "res_id": picking.id, "view_mode": "form", "target": "current",
        }


class WdInboundOrderLine(models.Model):
    """保存入库订单需求行，实际数量、Lot 和 Package 由原生 Receipt 记录。"""

    _name = "wd.order.inbound.line"
    _description = "WD Inbound Order Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one("wd.order.inbound", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    owner_id = fields.Many2one(related="order_id.owner_id", store=True, index=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", check_company=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit of Measure", readonly=True)
    quantity = fields.Float(required=True, default=1.0, digits="Product Unit of Measure")
    remark = fields.Char()

    @api.constrains("order_id", "product_id", "quantity")
    def _check_line(self):
        """保证入库行属于草稿订单、数量为正且产品映射到同一货主。"""
        for line in self:
            if line.order_id.state != "draft":
                raise ValidationError(_("Inbound order lines can only be changed while the order is draft."))
            if line.quantity <= 0:
                raise ValidationError(_("Inbound quantity must be greater than zero."))
            line.order_id._wd_validate_product_owner(line.product_id)

    def write(self, vals):
        """订单确认后禁止修改需求行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Inbound order lines are locked after order confirmation."))
        return super().write(vals)

    def unlink(self):
        """仅允许删除草稿入库行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Inbound order lines are locked after order confirmation."))
        return super().unlink()
