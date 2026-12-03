import logging
import re
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo import _
from odoo.tools.float_utils import float_compare, float_is_zero
_logger = logging.getLogger(__name__)


class OutboundOrder(models.Model):
    _inherit = 'world.depot.outbound.order'    
    
    def action_create_picking_PICK_old3(self):
        """
        Create a stock picking for the outbound order
        """
        # Pre-condition validation
        if self.state != 'confirm':
            raise UserError(_("Outbound order must be confirmed before creating a stock picking."))
        if not self.pick_type:
            raise UserError(_("Picking type must be set before creating a stock picking."))
        if not self.p_date:
            raise UserError(_("Planning date must be set before creating a stock picking."))
        if not self.reference:
            raise UserError(_("Reference must be set before creating a stock picking."))

        for record in self:
            # Check if stock picking already exists
            existing_picking = self.env['stock.picking'].search([
                ('outbound_order_id', '=', record.id),
                ('picking_type_id', '=', record.pick_type.id),
                ('state', '!=', 'cancel')
            ], limit=1)
            
            if existing_picking:
                raise UserError(_("A stock picking already exists for this Outbound Order."))

            # Find or create procurement group
            group = self.env['procurement.group'].search([('name', '=', record.billno)], limit=1)
            if not group:
                group = self.env['procurement.group'].create({'name': record.billno})

            # Create the stock picking
            picking_vals = {
                'picking_type_id': record.pick_type.id,
                'location_id': record.pick_type.default_location_src_id.id,
                'location_dest_id': record.pick_type.default_location_dest_id.id,
                'origin': record.billno,
                'partner_id': record.unload_company.id,
                'outbound_order_id': record.id,
                'planning_date': record.p_date,
                'ref_1': record.reference,
                'load_ref': record.load_ref,
                'group_id': group.id,
            }
            picking = self.env['stock.picking'].create(picking_vals)

            # Create stock moves for each product line
            for product_line in record.outbound_order_product_ids:
                # Create stock move
                stock_move = self.env['stock.move'].create({
                    'name': product_line.product_id.name,
                    'product_id': product_line.product_id.id,
                    'product_uom_qty': product_line.quantity,
                    'product_uom': product_line.product_id.uom_id.id,
                    'picking_id': picking.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                    'outbound_order_product_id': product_line.id,
                    'group_id': group.id,
                })
                
                # Validate stock move was created successfully
                if not stock_move.exists():
                    raise UserError(_("Failed to create stock move for product %s.") % product_line.product_id.name)
                
                if record.is_auto_moves:
                    # Direct allocation logic (no separate method)
                    moves = []
                    remaining_qty = product_line.quantity
                    allocated_locations = []
                    allocated_any = False
                    prefix = product_line.pallet_prefix_code or ''
                    
                    # Search for pallets with available stock
                    pallet_domain = [
                        ('quant_ids.quantity', '>', 0),
                        ('quant_ids.product_id', '=', product_line.product_id.id),
                        ('quant_ids.location_id.usage', '=', 'internal'),
                    ]
                    if prefix:
                        pallet_domain.append(('name', '=ilike', f'%{prefix}%'))
                    
                    all_pallets = self.env['stock.quant.package'].search(pallet_domain, order='create_date,name')
                    
                    # Filter pallets with available stock
                    for pallet in all_pallets:
                        if remaining_qty <= 0:
                            break
                        
                        # Calculate available quantity (considering reserved)
                        available_qty = sum(
                            quant.quantity - quant.reserved_quantity 
                            for quant in pallet.quant_ids 
                            if quant.product_id.id == product_line.product_id.id and quant.quantity > quant.reserved_quantity
                        )
                        
                        if available_qty <= 0:
                            continue
                        
                        alloc_qty = min(available_qty, remaining_qty)
                        allocated_any = True

                        # Record location
                        if pallet.location_id and pallet.location_id.complete_name not in allocated_locations:
                            allocated_locations.append(pallet.location_id.complete_name)

                        # Create move lines
                        if product_line.product_id.tracking == 'serial':
                            for i in range(int(alloc_qty)):
                                moves.append({
                                    'move_id': stock_move.id,
                                    'picking_id': picking.id,
                                    'product_id': product_line.product_id.id,
                                    'product_uom_id': product_line.product_id.uom_id.id,
                                    'quantity': 1,
                                    'location_id': pallet.location_id.id,
                                    'location_dest_id': picking.location_dest_id.id,
                                    'package_id': pallet.id,
                                    'owner_id': pallet.owner_id.id if pallet.owner_id else False,
                                })
                        else:
                            moves.append({
                                'move_id': stock_move.id,
                                'picking_id': picking.id,
                                'product_id': product_line.product_id.id,
                                'product_uom_id': product_line.product_id.uom_id.id,
                                'quantity': alloc_qty,
                                'location_id': pallet.location_id.id,
                                'location_dest_id': picking.location_dest_id.id,
                                'package_id': pallet.id,
                                'owner_id': pallet.owner_id.id if pallet.owner_id else False,
                            })
                        
                        remaining_qty -= alloc_qty
                        if remaining_qty <= 0:
                            break

                    # Search for non-pallet stock
                    if remaining_qty > 0:
                        no_pallet_quants = self.env['stock.quant'].search([
                            ('product_id', '=', product_line.product_id.id),
                            ('quantity', '>', 0),
                            ('location_id.usage', '=', 'internal'),
                            ('package_id', '=', False),
                        ]).filtered(lambda q: q.quantity > q.reserved_quantity)
                        
                        # Group by location
                        location_quants = {}
                        for quant in no_pallet_quants:
                            if quant.location_id.id not in location_quants:
                                location_quants[quant.location_id.id] = []
                            location_quants[quant.location_id.id].append(quant)
                        
                        # Allocate from non-pallet stock
                        for location_id, quants_in_location in location_quants.items():
                            if remaining_qty <= 0:
                                break
                            
                            available_qty = sum(
                                quant.quantity - quant.reserved_quantity 
                                for quant in quants_in_location
                            )
                            alloc_qty = min(available_qty, remaining_qty)
                            
                            if alloc_qty > 0:
                                allocated_any = True
                                location = quants_in_location[0].location_id
                                
                                if location.complete_name not in allocated_locations:
                                    allocated_locations.append(location.complete_name)
                                
                                if product_line.product_id.tracking == 'serial':
                                    for i in range(int(alloc_qty)):
                                        moves.append({
                                            'move_id': stock_move.id,
                                            'picking_id': picking.id,
                                            'product_id': product_line.product_id.id,
                                            'product_uom_id': product_line.product_id.uom_id.id,
                                            'quantity': 1,
                                            'location_id': location.id,
                                            'location_dest_id': picking.location_dest_id.id,
                                            'package_id': False,
                                            'owner_id': False,
                                        })
                                else:
                                    moves.append({
                                        'move_id': stock_move.id,
                                        'picking_id': picking.id,
                                        'product_id': product_line.product_id.id,
                                        'product_uom_id': product_line.product_id.uom_id.id,
                                        'quantity': alloc_qty,
                                        'location_id': location.id,
                                        'location_dest_id': picking.location_dest_id.id,
                                        'package_id': False,
                                        'owner_id': False,
                                    })
                                remaining_qty -= alloc_qty

                    # Handle insufficient stock if not allocated_any and product_line.quantity > 0:
                        raise UserError(_("Insufficient available stock for %s (prefix: %s)! No allocatable stock found.") % 
                                    (product_line.product_id.name, prefix))
                    elif remaining_qty > 0:
                        raise UserError(_("Insufficient available stock for %s (prefix: %s)! Shortfall: %s units") %
                                    (product_line.product_id.name, prefix, remaining_qty))

                    # Record locations
                    try:
                        if allocated_locations:
                            product_line.locations = ', '.join(allocated_locations)
                    except Exception as e:
                        _logger.exception('Failed to write locations for product line %s: %s', product_line.id, str(e))

                    # Create move lines
                    if moves:
                        try:
                            self.env['stock.move.line'].create(moves)
                            if not stock_move.exists():
                                _logger.error('Stock move %s was deleted before confirmation', stock_move.id)
                                continue
                            # Process the stock move
                            stock_move._action_confirm()
                            if not stock_move.exists():
                                _logger.error('Stock move %s was deleted during confirmation', stock_move.id)
                                continue
                            stock_move._action_assign()
                            
                            if stock_move.state != 'assigned':
                                _logger.warning('Stock move %s could not be fully assigned. State: %s', 
                                            stock_move.id, stock_move.state)
                            else:
                                _logger.info('Stock move %s successfully assigned. Reserved quantity: %s', 
                                        stock_move.id, stock_move.quantity)
                        except Exception as e:
                            _logger.error('Error creating move lines for product line %s: %s', product_line.id, str(e))
                            raise

            # Update the outbound order with the picking reference
            record.picking_PICK = picking.id

            # Return a success message
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Stock Picking Created'),
                    'message': _('Stock picking has been created successfully.'),
                    'sticky': False,
                }
            }    
    
    def action_create_picking_PICK(self):
        """为出库订单创建单张 Picking，并在提交前完成整单预检和库存预留。"""
        return self._create_outgoing_picking_with_allocation()

    def action_create_picking_PICK_linglong(self):
        """复用统一分配逻辑创建 Linglong 出库 Picking，不另建内部备货流程。"""
        if any(not order.project or order.project.name != "LINGLONG" for order in self):
            raise UserError(_("Only LINGLONG can use this picking entry."))
        return self._create_outgoing_picking_with_allocation()

    def _resolve_requested_lots(self, line):
        """将订单行填写的 SN/Lot 文本解析为本产品的现有 lot 记录。

        参数：
            line: 出库订单产品行。

        返回：
            按用户输入顺序排列的 stock.lot 记录列表；未指定时返回空列表。

        说明：先按完整原文匹配，避免把合法的逗号型 SN 拆开；只有完整值
        不存在时，才兼容历史表单的逗号、分号或换行分隔格式。
        """
        raw_value = (line.serial_numbers or "").strip()
        if not raw_value:
            return []

        lot_model = self.env["stock.lot"].sudo()
        exact_lot = lot_model.search([
            ("product_id", "=", line.product_id.id),
            ("name", "=", raw_value),
        ], limit=1)
        if exact_lot:
            return [exact_lot]

        if re.search(r"[\n;|]", raw_value):
            names = [part.strip() for part in re.split(r"[\n;|]+", raw_value) if part.strip()]
        else:
            names = [part.strip() for part in raw_value.split(",") if part.strip()]

        lots = []
        for name in names:
            lot = lot_model.search([
                ("product_id", "=", line.product_id.id),
                ("name", "=", name),
            ], limit=1)
            if not lot:
                raise UserError(_("Product %(product)s has no matching SN/Lot %(lot)s.") % {
                    "product": line.product_id.display_name,
                    "lot": name,
                })
            lots.append(lot)
        return lots

    def _get_outbound_quant_candidates(self, order, line, lots):
        """按源货位、托盘、SN 及 FIFO 顺序读取符合订单行的库存 Quant。"""
        source_location = order.pick_type.default_location_src_id
        domain = [
            ("product_id", "=", line.product_id.id),
            ("quantity", ">", 0),
            ("location_id", "child_of", source_location.id),
            ("location_id.usage", "=", "internal"),
        ]
        if line.product_id.tracking != "none":
            domain.append(("lot_id", "!=", False))
        if line.pallet_no:
            domain.append(("package_id.name", "=", line.pallet_no.strip()))
        if line.pallet_prefix_code:
            prefix = line.pallet_prefix_code.strip()
            domain.append(("package_id.name", "ilike", "%%%s%%" % prefix))
        if lots:
            domain.append(("lot_id", "in", [lot.id for lot in lots]))
        return self.env["stock.quant"].sudo().search(domain, order="in_date asc, id asc")

    def _prepare_outbound_allocation_plan(self, order):
        """在任何 Picking/Move 写入前为订单全部行建立可用库存分配计划。

        本次订单内共享 quant 余量及序列号占用集合，防止重复订单行重复
        使用同一库存。返回结果只用于本次事务，不作为进程级共享状态。
        """
        plan = []
        errors = []
        remaining_by_quant = {}
        used_serials = set()

        for line in order.outbound_order_product_ids:
            product = line.product_id
            if not product:
                errors.append(_("Outbound order line %(line)s has no product.") % {"line": line.display_name})
                continue

            required = line.quantity or 0.0
            rounding = product.uom_id.rounding
            if float_compare(required, 0, precision_rounding=rounding) <= 0:
                plan.append({"line": line, "allocations": [], "locations": []})
                continue

            try:
                requested_lots = self._resolve_requested_lots(line)
            except UserError as error:
                errors.append(_(
                    "Insufficient stock for product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(required)s, available 0. %(detail)s"
                ) % {
                    "product": product.display_name,
                    "pallet": line.pallet_no or line.pallet_prefix_code or _("any pallet"),
                    "sn": line.serial_numbers or _("any SN"),
                    "required": required,
                    "detail": str(error),
                })
                requested_lots = []
                invalid_selection = True
            else:
                invalid_selection = False

            if line.serial_numbers and product.tracking == "none":
                errors.append(_("Insufficient stock for product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(qty)s, available 0; product is not lot/SN tracked.") % {
                    "product": product.display_name,
                    "pallet": line.pallet_no or line.pallet_prefix_code or _("any pallet"),
                    "sn": line.serial_numbers,
                    "qty": required,
                })
                continue

            if invalid_selection:
                continue

            if product.tracking == "serial":
                if float_compare(required, int(required), precision_rounding=rounding) != 0:
                    errors.append(_("Insufficient stock for serial product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(qty)s, available 0; quantity must be a whole number.") % {
                        "product": product.display_name,
                        "pallet": line.pallet_no or line.pallet_prefix_code or _("any pallet"),
                        "sn": line.serial_numbers or _("any SN"),
                        "qty": required,
                    })
                    continue
                if requested_lots and len(requested_lots) != int(required):
                    errors.append(_("Insufficient stock for product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(qty)s, available %(count)s; specified SN count does not match.") % {
                        "product": product.display_name,
                        "pallet": line.pallet_no or line.pallet_prefix_code or _("any pallet"),
                        "sn": ", ".join(lot.name for lot in requested_lots) or line.serial_numbers or _("any SN"),
                        "qty": required,
                        "count": len(requested_lots),
                    })
                    continue

            quants = self._get_outbound_quant_candidates(order, line, requested_lots)
            allocations = []
            locations = []
            available_total = 0.0
            remaining_need = required
            seen_serial_lots = set()

            for quant in quants:
                quant_remaining = remaining_by_quant.setdefault(
                    quant.id, max(quant.quantity - quant.reserved_quantity, 0.0)
                )
                if product.tracking == "serial":
                    lot_key = (product.id, quant.lot_id.id)
                    if not quant.lot_id or lot_key in used_serials or lot_key in seen_serial_lots:
                        continue
                    seen_serial_lots.add(lot_key)
                    if float_compare(quant_remaining, 1, precision_rounding=rounding) < 0:
                        continue
                    quant_remaining = min(quant_remaining, 1.0)

                available_total += quant_remaining
                if float_compare(remaining_need, 0, precision_rounding=rounding) <= 0:
                    continue

                take = min(quant_remaining, remaining_need)
                if product.tracking == "serial":
                    take = 1.0
                if float_compare(take, 0, precision_rounding=rounding) <= 0:
                    continue

                allocations.append((quant, take))
                remaining_by_quant[quant.id] -= take
                remaining_need -= take
                if product.tracking == "serial":
                    used_serials.add((product.id, quant.lot_id.id))
                if quant.location_id.complete_name not in locations:
                    locations.append(quant.location_id.complete_name)

            if float_compare(remaining_need, 0, precision_rounding=rounding) > 0:
                pallet = line.pallet_no or line.pallet_prefix_code or _("any pallet")
                serials = ", ".join(lot.name for lot in requested_lots) if requested_lots else _("any SN")
                errors.append(_(
                    "Insufficient stock for product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(required)s, available %(available)s."
                ) % {
                    "product": product.display_name,
                    "pallet": pallet,
                    "sn": serials,
                    "required": required,
                    "available": available_total,
                })
                continue

            plan.append({"line": line, "allocations": allocations, "locations": locations})

        if errors:
            raise UserError("\n".join(errors))
        return plan

    def _create_outgoing_picking_with_allocation(self):
        """整单预检后，原子创建一张 Picking 并按计划调用 Odoo 原生库存预留。

        所有候选库存先完成 ORM 预检；创建 Picking、Move、Move Line、预留及
        订单关联统一置于数据库 savepoint。并发库存变化导致预留不足时回滚整个操作。
        """
        self.ensure_one()
        prepared = []
        for order in self:
            if order.state != "confirm":
                raise UserError(_("Outbound order must be confirmed before creating a stock picking."))
            if not order.pick_type:
                raise UserError(_("Picking type must be set before creating a stock picking."))
            if not order.p_date:
                raise UserError(_("Planning date must be set before creating a stock picking."))
            if not order.reference:
                raise UserError(_("Reference must be set before creating a stock picking."))
            if not order.pick_type.default_location_src_id or not order.pick_type.default_location_dest_id:
                raise UserError(_("The selected operation type must define source and destination locations."))
            if order.project and order.project.name == "LINGLONG" and order.pick_type.code != "outgoing":
                raise UserError(_("LINGLONG outbound orders require an Outgoing operation type."))

            existing = self.env["stock.picking"].sudo().search([
                ("outbound_order_id", "=", order.id),
                ("state", "!=", "cancel"),
            ], limit=1)
            if existing:
                raise UserError(_("An active stock picking already exists for this Outbound Order."))
            if not order.outbound_order_product_ids:
                raise UserError(_("Add at least one product line before creating a stock picking."))

            prepared.append((order, order._prepare_outbound_allocation_plan(order)))

        created_pickings = self.env["stock.picking"]
        with self.env.cr.savepoint():
            for order, allocation_plan in prepared:
                group = self.env["procurement.group"].sudo().search(
                    [("name", "=", order.billno)], limit=1
                )
                if not group:
                    group = self.env["procurement.group"].create({"name": order.billno})

                picking = self.env["stock.picking"].create({
                    "picking_type_id": order.pick_type.id,
                    "location_id": order.pick_type.default_location_src_id.id,
                    "location_dest_id": order.pick_type.default_location_dest_id.id,
                    "origin": order.billno,
                    "partner_id": order.unload_company.id,
                    "outbound_order_id": order.id,
                    "planning_date": order.p_date,
                    "ref_1": order.reference,
                    "load_ref": order.load_ref,
                    "group_id": group.id,
                })
                created_pickings |= picking

                moves_by_line = {}
                for row in allocation_plan:
                    line = row["line"]
                    move = self.env["stock.move"].create({
                        "name": line.product_id.display_name,
                        "product_id": line.product_id.id,
                        "product_uom_qty": line.quantity,
                        "product_uom": line.product_id.uom_id.id,
                        "picking_id": picking.id,
                        "location_id": picking.location_id.id,
                        "location_dest_id": picking.location_dest_id.id,
                        "outbound_order_product_id": line.id,
                        "group_id": group.id,
                    })
                    moves_by_line[line.id] = move

                for row in allocation_plan:
                    line = row["line"]
                    move = moves_by_line[line.id]
                    remaining = line.quantity or 0.0
                    rounding = line.product_id.uom_id.rounding
                    for quant, planned_qty in row["allocations"]:
                        reserved = move._update_reserved_quantity(
                            planned_qty,
                            quant.location_id,
                            lot_id=quant.lot_id,
                            package_id=quant.package_id,
                            owner_id=quant.owner_id,
                            strict=True,
                        )
                        if float_compare(reserved, planned_qty, precision_rounding=rounding) != 0:
                            raise UserError(_(
                                "Stock changed while reserving product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(required)s, available %(available)s. No picking was kept; retry the operation."
                            ) % {
                                "product": line.product_id.display_name,
                                "pallet": quant.package_id.name or line.pallet_no or _("any pallet"),
                                "sn": quant.lot_id.name or _("any SN"),
                                "required": planned_qty,
                                "available": reserved,
                            })
                        remaining -= reserved

                    if float_compare(remaining, 0, precision_rounding=rounding) > 0:
                        raise UserError(_(
                            "Could not reserve product %(product)s, pallet %(pallet)s, SN %(sn)s: requested %(required)s, available %(available)s."
                        ) % {
                            "product": line.product_id.display_name,
                            "pallet": line.pallet_no or line.pallet_prefix_code or _("any pallet"),
                            "sn": line.serial_numbers or _("any SN"),
                            "required": line.quantity,
                            "available": line.quantity - remaining,
                        })
                    if row["locations"]:
                        line.locations = ", ".join(row["locations"])

                # 保持每个订单行独立映射，禁止 merge 丢失托盘/SN 选择来源。
                picking.move_ids_without_package._action_confirm(merge=False)
                picking.move_ids_without_package._action_assign()
                for move in picking.move_ids_without_package:
                    rounding = move.product_uom.rounding
                    if float_compare(move.product_uom_qty, 0, precision_rounding=rounding) > 0 and float_compare(
                        move.quantity,
                        move.product_uom_qty,
                        precision_rounding=rounding,
                    ) < 0:
                        raise UserError(_(
                            "Product %(product)s was not fully reserved after confirmation: requested %(required)s, available %(available)s."
                        ) % {
                            "product": move.product_id.display_name,
                            "required": move.product_uom_qty,
                            "available": move.quantity,
                        })
                order.picking_PICK = picking.id

        if len(created_pickings) == 1:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Outgoing Picking Created"),
                    "message": _("One picking was created and all available stock was reserved."),
                    "sticky": False,
                },
            }
        return True

    def action_check_available(self):
        """使用与 Create Picking 相同的整单分配计划检查可用库存，不写业务记录。"""
        for order in self:
            if not order.pick_type or not order.pick_type.default_location_src_id:
                raise UserError(_("Select a picking type with a source location before checking stock."))
            order._prepare_outbound_allocation_plan(order)
        if len(self) == 1:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Stock Availability Check Passed"),
                    "message": _("All order lines can be allocated from available stock."),
                    "sticky": False,
                },
            }
        return True

    def action_check_available_linglong(self):
        """检查 Linglong 出库订单的完整托盘/SN 库存分配，不创建 Picking。"""
        if any(not order.project or order.project.name != "LINGLONG" for order in self):
            raise UserError(_("Only LINGLONG can use this stock check entry."))
        return self.action_check_available()
