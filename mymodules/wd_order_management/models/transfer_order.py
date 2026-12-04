from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WdTransferOrder(models.Model):
    """管理移库指令并通过唯一原生 Internal Picking 执行实际库位转移。"""

    _name = "wd.order.transfer"
    _description = "WD Internal Transfer Order"
    _inherit = "wd.order.base"
    _order = "id desc"
    _wd_sequence_code = "wd.order.transfer"
    _wd_line_field = "transfer_line_ids"
    _wd_operation_parent_field = "transfer_order_id"
    _wd_picking_field = "picking_id"
    _wd_lifecycle_fields = {"state"}
    _wd_initial_lifecycle_values = {"state": "draft"}

    transfer_line_ids = fields.One2many("wd.order.transfer.line", "order_id", string="Transfer Lines")
    operation_ids = fields.One2many("wd.order.operation", "transfer_order_id", string="Operation History", readonly=True)
    picking_id = fields.Many2one("stock.picking", string="Internal Picking", readonly=True, copy=False, ondelete="restrict")

    _sql_constraints = [
        ("wd_transfer_ref_company_uniq", "unique(company_id, reference)", "Transfer reference must be unique per company."),
        ("wd_transfer_name_company_uniq", "unique(company_id, name)", "Transfer number must be unique per company."),
    ]

    def action_create_transfer(self):
        """为移库订单创建一张 Internal Picking，并按行指定源/目标库位。"""
        for order in self:
            if order.state != "confirmed":
                raise UserError(_("Confirm the transfer order before creating its picking."))
            if order.picking_id:
                return order._wd_open_picking(order.picking_id)
            order._wd_validate_lines("transfer_line_ids")
            picking_type = order.warehouse_id.int_type_id
            if not picking_type or picking_type.code != "internal" or picking_type.company_id != order.company_id:
                raise UserError(_("The warehouse needs a valid internal operation type."))
            moves = []
            for line in order.transfer_line_ids:
                moves.append({
                    "name": line.product_id.display_name,
                    "product_id": line.product_id.id,
                    "product_uom": line.product_uom_id.id,
                    "product_uom_qty": line.quantity,
                    "location_id": line.source_location_id.id,
                    "location_dest_id": line.destination_location_id.id,
                    "restrict_partner_id": order.owner_id.id,
                })
            picking = self.env["wd.order.base"]._wd_create_stock_picking(
                order, picking_type, moves, "wd_transfer_order_id",
            )
            order.write({"picking_id": picking.id})
            picking.action_assign()
            return order._wd_open_picking(picking)
        return True

    def action_transfer_complete(self):
        """在原生 Internal Picking 完成后结束订单并记录操作事实。"""
        for order in self:
            if order.state != "confirmed" or not order.picking_id or order.picking_id.state != "done":
                raise UserError(_("Validate the related internal picking before completing the transfer."))
            order._wd_write_lifecycle({"state": "done"})
            order._wd_create_operation("transfer_complete", picking=order.picking_id)
            order._wd_publish_standard_event(
                "transfer.completed",
                order._wd_picking_event_values(order.picking_id),
                picking=order.picking_id,
                operation_code="transfer_complete",
            )
        return True

    def action_open_picking(self):
        """打开当前订单的原生 Internal Picking。"""
        self.ensure_one()
        if not self.picking_id:
            raise UserError(_("No internal picking has been created."))
        return self._wd_open_picking(self.picking_id)

    def _wd_open_picking(self, picking):
        """返回原生 Picking 表单动作。"""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Internal Transfer"),
            "res_model": "stock.picking", "res_id": picking.id, "view_mode": "form", "target": "current",
        }


class WdTransferOrderLine(models.Model):
    """保存移库产品数量及实际来源、目标内部库位。"""

    _name = "wd.order.transfer.line"
    _description = "WD Transfer Order Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one("wd.order.transfer", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    owner_id = fields.Many2one(related="order_id.owner_id", store=True, index=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", check_company=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit of Measure", readonly=True)
    quantity = fields.Float(required=True, default=1.0, digits="Product Unit of Measure")
    source_location_id = fields.Many2one("stock.location", string="Source Location", required=True, ondelete="restrict", check_company=True)
    destination_location_id = fields.Many2one("stock.location", string="Destination Location", required=True, ondelete="restrict", check_company=True)

    @api.constrains("order_id", "product_id", "quantity", "source_location_id", "destination_location_id")
    def _check_line(self):
        """验证内部库位、库位差异、订单仓库范围和货主产品映射。"""
        for line in self:
            if line.order_id.state != "draft":
                raise ValidationError(_("Transfer lines can only be changed while the order is draft."))
            if line.quantity <= 0:
                raise ValidationError(_("Transfer quantity must be greater than zero."))
            if line.source_location_id == line.destination_location_id:
                raise ValidationError(_("Source and destination locations must be different."))
            if line.source_location_id.usage != "internal" or line.destination_location_id.usage != "internal":
                raise ValidationError(_("Both transfer locations must be internal locations."))
            warehouse_root = line.order_id.warehouse_id.view_location_id
            location_model = line.env["stock.location"]
            if not location_model.search_count([("id", "=", line.source_location_id.id), ("id", "child_of", warehouse_root.id)]):
                raise ValidationError(_("The source location is outside the selected warehouse."))
            if not location_model.search_count([("id", "=", line.destination_location_id.id), ("id", "child_of", warehouse_root.id)]):
                raise ValidationError(_("The destination location is outside the selected warehouse."))
            line.order_id._wd_validate_product_owner(line.product_id)

    def write(self, vals):
        """订单确认后禁止修改移库行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Transfer lines are locked after order confirmation."))
        return super().write(vals)

    def unlink(self):
        """仅允许删除草稿移库行。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Transfer lines are locked after order confirmation."))
        return super().unlink()
