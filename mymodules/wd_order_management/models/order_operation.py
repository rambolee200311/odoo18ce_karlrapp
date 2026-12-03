from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class WdOrderOperation(models.Model):
    """以只追加记录保存订单确认、实际作业节点和操作人员时间。"""

    _name = "wd.order.operation"
    _description = "WD Warehouse Operation Log"
    _order = "operation_time desc, id desc"

    _sql_constraints = [
        ("wd_operation_inbound_once", "unique(inbound_order_id, operation_code)", "An inbound operation can be logged only once."),
        ("wd_operation_outbound_once", "unique(outbound_order_id, operation_code)", "An outbound operation can be logged only once."),
        ("wd_operation_transfer_once", "unique(transfer_order_id, operation_code)", "A transfer operation can be logged only once."),
        ("wd_operation_stocktake_once", "unique(stocktake_order_id, operation_code)", "A stocktake operation can be logged only once."),
    ]

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one("res.company", required=True, index=True, ondelete="restrict")
    inbound_order_id = fields.Many2one("wd.order.inbound", ondelete="restrict", index=True)
    outbound_order_id = fields.Many2one("wd.order.outbound", ondelete="restrict", index=True)
    transfer_order_id = fields.Many2one("wd.order.transfer", ondelete="restrict", index=True)
    stocktake_order_id = fields.Many2one("wd.order.stocktake", ondelete="restrict", index=True)
    order_type = fields.Selection(
        [("inbound", "Inbound"), ("outbound", "Outbound"), ("transfer", "Transfer"), ("stocktake", "Stocktake")],
        required=True, index=True,
    )
    operation_code = fields.Selection(
        [
            ("inspection", "Inbound Inspection"), ("putaway", "Putaway Complete"),
            ("pick_down", "Picking Down Complete"), ("pick_check", "Picking Inspection Complete"),
            ("departure", "Departure Confirmed"), ("transfer_complete", "Transfer Complete"),
            ("stocktake_complete", "Stocktake Confirmed"), ("cancelled", "Order Cancelled"),
        ], required=True, index=True,
    )
    operation_time = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    user_id = fields.Many2one("res.users", string="Operator", required=True, default=lambda self: self.env.user, ondelete="restrict")
    picking_id = fields.Many2one("stock.picking", string="Related Stock Picking", ondelete="restrict", index=True)
    note = fields.Text()

    @api.depends("order_type", "operation_code", "operation_time")
    def _compute_name(self):
        """生成可检索的简短作业记录标题。"""
        for record in self:
            record.name = "%s / %s" % (record.order_type or "", record.operation_code or "")

    @api.constrains("inbound_order_id", "outbound_order_id", "transfer_order_id", "stocktake_order_id", "order_type")
    def _check_single_order(self):
        """确保每条操作记录恰好属于一个同类型订单。"""
        relations = {
            "inbound": "inbound_order_id", "outbound": "outbound_order_id",
            "transfer": "transfer_order_id", "stocktake": "stocktake_order_id",
        }
        for record in self:
            linked = [record[field_name] for field_name in relations.values() if record[field_name]]
            expected_field = relations.get(record.order_type)
            if len(linked) != 1 or not expected_field or not record[expected_field]:
                raise ValidationError(_("An operation must reference exactly one order of its selected type."))
            if record[expected_field].company_id != record.company_id:
                raise ValidationError(_("The operation and its order must belong to the same company."))

    @api.constrains(
        "inbound_order_id", "outbound_order_id", "transfer_order_id", "stocktake_order_id",
        "operation_code", "picking_id",
    )
    def _check_operation_matches_business_fact(self):
        """只允许业务按钮在对应状态已落地后记录相符作业节点。"""
        for operation in self:
            order = (
                operation.inbound_order_id or operation.outbound_order_id
                or operation.transfer_order_id or operation.stocktake_order_id
            )
            if not order:
                raise ValidationError(_("An operation must reference its business document."))
            valid = operation.operation_code == "cancelled" and order.state == "cancelled"
            if operation.order_type == "inbound":
                if operation.operation_code == "inspection":
                    valid = order.state == "confirmed" and order.inspection_state == "done" and not operation.picking_id
                elif operation.operation_code == "putaway":
                    valid = (
                        order.state == "done" and order.putaway_state == "done"
                        and order.picking_id.state == "done" and operation.picking_id == order.picking_id
                    )
            elif operation.order_type == "outbound":
                if operation.operation_code == "pick_down":
                    valid = (
                        order.state == "confirmed" and order.pick_down_state == "done"
                        and operation.picking_id == order.picking_id
                    )
                elif operation.operation_code == "pick_check":
                    valid = (
                        order.state == "confirmed" and order.pick_down_state == "done"
                        and order.inspection_state == "done" and operation.picking_id == order.picking_id
                    )
                elif operation.operation_code == "departure":
                    valid = (
                        order.state == "done" and order.departure_state == "done"
                        and order.picking_id.state == "done" and operation.picking_id == order.picking_id
                    )
            elif operation.order_type == "transfer" and operation.operation_code == "transfer_complete":
                valid = (
                    order.state == "done" and order.picking_id.state == "done"
                    and operation.picking_id == order.picking_id
                )
            elif operation.order_type == "stocktake" and operation.operation_code == "stocktake_complete":
                valid = order.state == "done" and bool(order.count_confirmed_at) and not operation.picking_id
            if not valid:
                raise ValidationError(_("The operation record must match a completed business action and its source document."))

    def write(self, vals):
        """操作记录只允许读取，不接受后续编辑以保留审计事实。"""
        raise ValidationError(_("Warehouse operation records are append-only."))

    def unlink(self):
        """禁止删除操作记录。"""
        raise ValidationError(_("Warehouse operation records cannot be deleted."))
