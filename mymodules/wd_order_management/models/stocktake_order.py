from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WdStocktakeOrder(models.Model):
    """管理实盘范围和实盘结果，不把结果确认等同库存调整。"""

    _name = "wd.order.stocktake"
    _description = "WD Stocktake Order"
    _inherit = "wd.order.base"
    _order = "id desc"
    _wd_sequence_code = "wd.order.stocktake"
    _wd_line_field = "count_line_ids"
    _wd_operation_parent_field = "stocktake_order_id"
    _wd_picking_field = ""
    _wd_lifecycle_fields = {"state", "count_confirmed_at"}
    _wd_initial_lifecycle_values = {"state": "draft", "count_confirmed_at": False}

    count_line_ids = fields.One2many("wd.order.stocktake.line", "order_id", string="Count Results")
    operation_ids = fields.One2many("wd.order.operation", "stocktake_order_id", string="Operation History", readonly=True)
    count_confirmed_at = fields.Datetime(readonly=True, copy=False)

    _sql_constraints = [
        ("wd_stocktake_ref_company_uniq", "unique(company_id, reference)", "Stocktake reference must be unique per company."),
        ("wd_stocktake_name_company_uniq", "unique(company_id, name)", "Stocktake number must be unique per company."),
    ]

    def action_confirm_results(self):
        """确认实盘结果并留痕，明确不创建库存调整或 Picking。"""
        for order in self:
            if order.state == "done":
                raise UserError(_("Stocktake results have already been confirmed."))
            if order.state != "confirmed" or not order.count_line_ids:
                raise UserError(_("Confirm a stocktake order with at least one actual count line."))
            order._wd_write_lifecycle({"state": "done", "count_confirmed_at": fields.Datetime.now()})
            order._wd_create_operation("stocktake_complete")
            order._wd_publish_standard_event(
                "stocktake.completed",
                [{
                    "product_code": order._wd_owner_product_code(line.product_id),
                    "product_name": line.product_id.display_name,
                    "book_quantity": line.book_quantity,
                    "counted_quantity": line.counted_quantity,
                    "variance": line.variance,
                    "uom_name": line.product_uom_id.name,
                    "location": line.location_id.complete_name,
                    "lot_name": line.lot_id.name or None,
                    "package_code": line.package_id.name or None,
                } for line in order.count_line_ids.sorted(lambda item: (item.sequence, item.id))],
                operation_code="stocktake_complete",
            )
        return True


class WdStocktakeOrderLine(models.Model):
    """保存产品、位置、Lot/Package 维度的账面量和实际盘点量。"""

    _name = "wd.order.stocktake.line"
    _description = "WD Stocktake Order Line"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one("wd.order.stocktake", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    owner_id = fields.Many2one(related="order_id.owner_id", store=True, index=True)
    product_id = fields.Many2one("product.product", required=True, ondelete="restrict", check_company=True)
    location_id = fields.Many2one("stock.location", string="Count Location", required=True, ondelete="restrict", check_company=True)
    lot_id = fields.Many2one("stock.lot", string="Lot / Serial", ondelete="restrict", check_company=True)
    package_id = fields.Many2one("stock.quant.package", string="Package", ondelete="restrict", check_company=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="Unit of Measure", readonly=True)
    book_quantity = fields.Float(string="Book Physical Quantity", compute="_compute_book_quantities", digits="Product Unit of Measure")
    reserved_quantity = fields.Float(string="Reserved Quantity", compute="_compute_book_quantities", digits="Product Unit of Measure")
    counted_quantity = fields.Float(string="Actual Counted Quantity", required=True, default=0.0, digits="Product Unit of Measure")
    variance = fields.Float(string="Variance", compute="_compute_variance", digits="Product Unit of Measure")
    remark = fields.Char()

    @api.depends("product_id", "owner_id", "location_id", "lot_id", "package_id")
    def _compute_book_quantities(self):
        """按原生 Quant 数量展示物理账面量和预留量，不将预留从物理量中扣除。"""
        quant_model = self.env["stock.quant"]
        for line in self:
            line.book_quantity = 0.0
            line.reserved_quantity = 0.0
            if not (line.product_id and line.owner_id and line.location_id):
                continue
            domain = [
                ("product_id", "=", line.product_id.id), ("owner_id", "=", line.owner_id.id),
                ("location_id", "=", line.location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            if line.package_id:
                domain.append(("package_id", "=", line.package_id.id))
            quants = quant_model.search(domain)
            line.book_quantity = sum(quants.mapped("quantity"))
            line.reserved_quantity = sum(quants.mapped("reserved_quantity"))

    @api.depends("book_quantity", "counted_quantity")
    def _compute_variance(self):
        """计算实盘量与物理账面量的差值，仅供核对，不调整库存。"""
        for line in self:
            line.variance = line.counted_quantity - line.book_quantity

    @api.constrains("order_id", "product_id", "location_id", "lot_id", "package_id", "counted_quantity")
    def _check_count_line(self):
        """限制盘点行仅在草稿期编辑，并核对货主、位置和追踪身份。"""
        for line in self:
            if line.order_id.state != "draft":
                raise ValidationError(_("Stocktake lines can only be changed while the order is draft."))
            if line.counted_quantity < 0:
                raise ValidationError(_("Actual counted quantity cannot be negative."))
            if line.location_id.usage != "internal":
                raise ValidationError(_("Stocktake count locations must be internal."))
            line.order_id._wd_validate_product_owner(line.product_id)
            if line.lot_id and line.lot_id.product_id != line.product_id:
                raise ValidationError(_("The selected Lot/Serial does not belong to the counted product."))
            warehouse_root = line.order_id.warehouse_id.view_location_id
            if not self.env["stock.location"].search_count([
                ("id", "=", line.location_id.id), ("id", "child_of", warehouse_root.id),
            ]):
                raise ValidationError(_("The count location is outside the selected warehouse."))
            duplicate = self.search_count([
                ("id", "!=", line.id), ("order_id", "=", line.order_id.id),
                ("product_id", "=", line.product_id.id), ("location_id", "=", line.location_id.id),
                ("lot_id", "=", line.lot_id.id or False), ("package_id", "=", line.package_id.id or False),
            ])
            if duplicate:
                raise ValidationError(_("The same product/location/Lot/Package count scope cannot be repeated."))

    def write(self, vals):
        """订单确认后禁止修改实盘结果。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Stocktake results are locked after order confirmation."))
        return super().write(vals)

    def unlink(self):
        """仅允许删除草稿盘点结果。"""
        if any(line.order_id.state != "draft" for line in self):
            raise UserError(_("Stocktake results are locked after order confirmation."))
        return super().unlink()
