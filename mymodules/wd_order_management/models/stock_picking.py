from odoo import fields, models, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    """在 Odoo 原生 Picking 上仅增加来源 WMS 单据的可追溯关联。"""

    _inherit = "stock.picking"

    wd_inbound_order_id = fields.Many2one("wd.order.inbound", string="WD Inbound Order", index=True, ondelete="restrict")
    wd_outbound_order_id = fields.Many2one("wd.order.outbound", string="WD Outbound Order", index=True, ondelete="restrict")
    wd_transfer_order_id = fields.Many2one("wd.order.transfer", string="WD Transfer Order", index=True, ondelete="restrict")

    _sql_constraints = [
        ("wd_picking_inbound_once", "unique(wd_inbound_order_id)", "An inbound order can have only one receipt picking."),
        ("wd_picking_outbound_once", "unique(wd_outbound_order_id)", "An outbound order can have only one delivery picking."),
        ("wd_picking_transfer_once", "unique(wd_transfer_order_id)", "A transfer order can have only one internal picking."),
    ]

    def button_validate(self):
        """出库实际过账前要求拣货下架、查验拣货均已有业务留痕。"""
        for picking in self:
            order = picking.wd_outbound_order_id
            if order and (order.pick_down_state != "done" or order.inspection_state != "done"):
                raise UserError(_("Complete picking down and picking inspection before validating the delivery."))
        return super().button_validate()
