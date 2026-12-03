import logging
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import timedelta

_logger = logging.getLogger(__name__)


class InboundOrder(models.Model):
    _inherit = 'world.depot.inbound.order'    
    
    def action_create_stock_picking(self):
        """按订单三级明细创建唯一待收货 Picking，不提前过账库存。

        有 ``pallet_no`` 的订单托盘直接成为 Package；子行中的序列号只在
        创建 Receipt 时映射为产品 Lot。普通 WMS 订单继续使用原有托盘编号规则。
        """
        for record in self:
            if record.state != 'confirm':
                raise UserError(_("Stock picking can only be created from confirmed orders."))
            if not record.reference:
                raise UserError(_("Reference must be set before creating a stock picking."))
            if not record.pick_type:
                raise UserError(_("Picking Type is required to create a stock picking."))

            existing_picking = self.env['stock.picking'].search(
                [('inbound_order_id', '=', record.id), ('state', '!=', 'cancel')], limit=1)
            if existing_picking:
                raise UserError(_("A stock picking already exists for this Inbound Order."))

            charge_of_pallet = record.project.charge_of_pallet

            picking = self.env['stock.picking'].create({
                'picking_type_id': record.pick_type.id,
                'location_id': record.pick_type.default_location_src_id.id,
                'location_dest_id': record.pick_type.default_location_dest_id.id,
                'origin': record.billno,
                'partner_id': record.owner.id,
                'inbound_order_id': record.id,
                'owner_id': record.owner.id,
                'bill_of_lading': record.bl_no,
                'cntrno': record.cntr_no,
                'ref_1': record.reference,
                'planning_date': record.a_date,
            })
            container_segment = f"-{record.cntr_no}" if record.cntr_no else ""
            allocations = []
            legacy_pallet_index = 1
            for order_product in record.inbound_order_product_ids:
                if order_product.pallet_no:
                    # 同一编号代表同一个物理托盘；不同产品行共享相同 Package。
                    pallet_key = ('numbered', order_product.pallet_no)
                    for product_row in order_product.inbound_order_product_pallet_ids:
                        allocations.append({
                            'product': product_row.product_id,
                            'quantity': product_row.quantity * order_product.pallets,
                            'serial_number': product_row.serial_number,
                            'named_pallet': True,
                            'pallet_key': pallet_key,
                            'pallet_code': order_product.pallet_no,
                        })
                else:
                    # 无托盘编号的既有 WMS 订单保持订单号+序号的生成规则。
                    for pallet_number in range(1, int(order_product.pallets) + 1):
                        pallet_key = ('legacy', order_product.id, pallet_number)
                        for product_row in order_product.inbound_order_product_pallet_ids:
                            allocations.append({
                                'product': product_row.product_id,
                                'quantity': product_row.quantity,
                                'serial_number': product_row.serial_number,
                                'named_pallet': False,
                                'pallet_key': pallet_key,
                                'pallet_code': False,
                                'legacy_pallet_index': legacy_pallet_index,
                            })
                        legacy_pallet_index += 1

            # 订单的 SN 行拆分后，move 数量仍以同一产品的行数量合计为准。
            product_move_map = {}
            for allocation in allocations:
                if not allocation['product']:
                    raise UserError(_("Inbound order pallet detail is missing a product."))
                product = allocation['product']
                product_data = product_move_map.setdefault(product.id, {
                    'product': product,
                    'total_quantity': 0.0,
                })
                product_data['total_quantity'] += allocation['quantity']

            product_moves = {}
            for product_id, product_data in product_move_map.items():
                product = product_data['product']
                total_quantity = product_data['total_quantity']
                if total_quantity <= 0:
                    raise UserError(_("Invalid total quantity for product '%s'.") % product.name)

                product_moves[product_id] = self.env['stock.move'].create({
                    'name': product.name,
                    'product_id': product_id,
                    'product_uom_qty': total_quantity,
                    'product_uom': product.uom_id.id,
                    'picking_id': picking.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                    'description_picking': f"{product.name}",
                })

            package_by_key = {}
            pallet_index_by_key = {}
            next_pallet_index = 1
            for allocation in allocations:
                pallet_key = allocation['pallet_key']
                if pallet_key not in package_by_key:
                    if allocation['named_pallet']:
                        package_name = allocation['pallet_code']
                    else:
                        pallet_index = allocation['legacy_pallet_index']
                        package_name = (
                            f"{record.reference}{container_segment}-{str(pallet_index).zfill(4)}"
                        )
                    package = self.env['stock.quant.package'].search(
                        [('name', '=', package_name)], limit=1,
                    )
                    if not package:
                        package = self.env['stock.quant.package'].create({
                            'name': package_name,
                            'package_use': 'disposable',
                            'company_id': picking.company_id.id,
                        })
                    package_by_key[pallet_key] = package
                    pallet_index_by_key[pallet_key] = next_pallet_index
                    next_pallet_index += 1

            # 只有产品启用 serial 跟踪时，订单子行 serial_number 才创建/复用 Lot。
            for allocation in allocations:
                product = allocation['product']
                move = product_moves[product.id]
                package = package_by_key[allocation['pallet_key']]
                lot = False

                if product.tracking == 'serial' and allocation['serial_number']:
                    lot = self.env['stock.lot'].search([
                        ('name', '=', allocation['serial_number']),
                        ('product_id', '=', product.id),
                    ], limit=1)
                    if not lot:
                        lot = self.env['stock.lot'].create({
                            'name': allocation['serial_number'],
                            'product_id': product.id,
                            'company_id': picking.company_id.id,
                        })
                elif product.tracking == 'lot':
                    # 通用批次产品沿用既有 WMS 命名规则；API01 productSN 不冒充批次号。
                    lot_reference = record.cntr_no or record.reference
                    lot_name = (
                        f"{record.a_date.strftime('%Y%m')}-{lot_reference}-"
                        f"{str(pallet_index_by_key[allocation['pallet_key']]).zfill(4)}"
                    )
                    lot = self.env['stock.lot'].search([
                        ('name', '=', lot_name), ('product_id', '=', product.id),
                    ], limit=1)
                    if not lot:
                        lot = self.env['stock.lot'].create({
                            'name': lot_name,
                            'product_id': product.id,
                            'company_id': picking.company_id.id,
                        })

                if product.tracking == 'lot' and not lot:
                    raise UserError(_("Failed to create or find lot for product '%s'.") % product.name)

                if product.tracking == 'serial' and not lot and record.is_scan_sn:
                    # 未提供客户 SN 预报的普通 WMS 订单继续由现场扫描补充真实 SN。
                    for _unit_index in range(1, int(allocation['quantity']) + 1):
                        self.env['stock.move.line'].create({
                            'move_id': move.id,
                            'picking_id': picking.id,
                            'product_id': product.id,
                            'product_uom_id': product.uom_id.id,
                            'quantity': 1.0,
                            'location_id': picking.location_id.id,
                            'location_dest_id': picking.location_dest_id.id,
                            'result_package_id': package.id if charge_of_pallet else False,
                        })
                else:
                    self.env['stock.move.line'].create({
                        'move_id': move.id,
                        'picking_id': picking.id,
                        'product_id': product.id,
                        'product_uom_id': product.uom_id.id,
                        'quantity': allocation['quantity'],
                        'location_id': picking.location_id.id,
                        'location_dest_id': picking.location_dest_id.id,
                        'lot_id': lot.id if lot else False,
                        'lot_name': lot.name if lot else False,
                        # 有订单托盘号时必须保留其 Package 关联；普通订单遵循原计费配置。
                        'result_package_id': package.id if (
                            allocation['named_pallet'] or charge_of_pallet
                        ) else False,
                    })

            record.stock_picking_id = picking.id

        # Return a success message
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Stock Picking Created'),
                'message': _('Stock picking with packages has been created successfully.'),
                'sticky': False,
            }
        }    
        
    def action_create_stock_picking_old2(self):
        """兼容旧流程，按订单数据创建 Picking、托盘及 move line。"""
        for record in self:
            # Ensure the order is confirmed
            if record.state != 'confirm':
                raise UserError(_("Stock picking can only be created from confirmed orders."))
            if not record.reference:
                raise UserError(_("Reference must be set before creating a stock picking."))
            if not record.pick_type:
                raise UserError(_("Picking Type is required to create a stock picking."))

            # Check if stock picking already exists
            existing_picking = self.env['stock.picking'].search(
                [('inbound_order_id', '=', record.id), ('state', '!=', 'cancel')], limit=1)
            if existing_picking:
                raise UserError(_("A stock picking already exists for this Inbound Order."))

            charge_of_pallet = record.project.charge_of_pallet

            # Create the stock picking
            picking = self.env['stock.picking'].create({
                'picking_type_id': record.pick_type.id,
                'location_id': record.pick_type.default_location_src_id.id,
                'location_dest_id': record.pick_type.default_location_dest_id.id,
                'origin': record.billno,
                'partner_id': record.owner.id,
                'inbound_order_id': record.id,
                'owner_id': record.owner.id,
                'bill_of_lading': record.bl_no,
                'cntrno': record.cntr_no,
                'ref_1': record.reference,
                'planning_date': record.a_date,
            })
            pallet_index = 1
            # 柜号可缺省；无柜号时仍以订单号和托盘序号生成稳定标识。
            container_segment = f"-{record.cntr_no}" if record.cntr_no else ""

            # Group same products together to merge quantities
            product_pallet_map = {}
            for product in record.inbound_order_product_ids:
                for pallet in product.inbound_order_product_pallet_ids:
                    product_id = pallet.product_id.id
                    if product_id not in product_pallet_map:
                        product_pallet_map[product_id] = {
                            'product': pallet.product_id,
                            'total_quantity': 0,
                            'pallets': []
                        }
                    
                    # Calculate total quantity for this pallet (considering number of pallets)
                    pallet_quantity = pallet.quantity * product.pallets
                    product_pallet_map[product_id]['total_quantity'] += pallet_quantity
                    product_pallet_map[product_id]['pallets'].append({
                        'pallet_obj': pallet,
                        'quantity': pallet_quantity,
                        'product_pallets': product.pallets
                    })

            # Create one stock move for each product (merged)
            for product_id, product_data in product_pallet_map.items():
                product = product_data['product']
                total_quantity = product_data['total_quantity']
                
                if total_quantity <= 0:
                    raise UserError(_("Invalid total quantity for product '%s'.") % product.name)
                
                # Create stock move for the merged product
                move = self.env['stock.move'].create({
                    'name': product.name,
                    'product_id': product_id,
                    'product_uom_qty': total_quantity,
                    'product_uom': product.uom_id.id,
                    'picking_id': picking.id,
                    'location_id': picking.location_id.id,
                    'location_dest_id': picking.location_dest_id.id,
                    'description_picking': f"Merged move - {product.name}",
                })

                # Create move lines for each pallet but with merged product quantities
                for pallet_data in product_data['pallets']:
                    pallet = pallet_data['pallet_obj']
                    pallet_quantity = pallet_data['quantity']
                    
                    # Create package
                    package_name = f"{record.reference}{container_segment}-{str(pallet_index).zfill(4)}"
                    package = self.env['stock.quant.package'].search([('name', '=', package_name)])
                    if not package:
                        package = self.env['stock.quant.package'].create({
                            'name': package_name,
                            'package_use': 'disposable',
                        })
                    
                    # Create lot if product is lot tracked
                    lot = False
                    if pallet.product_id.tracking == 'lot':
                        # 缺少柜号时用订单编号替代该命名段，避免空值导致批次无法追溯。
                        lot_reference = record.cntr_no or record.reference
                        lot_name = f"{record.a_date.strftime('%Y%m')}-{lot_reference}-{str(pallet_index).zfill(4)}"
                        lot = self.env['stock.lot'].search(
                            [('name', '=', lot_name),
                             ('product_id', '=', pallet.product_id.id)], limit=1)
                        if not lot:
                            lot = self.env['stock.lot'].create({
                                'name': lot_name,
                                'product_id': pallet.product_id.id,
                            })
                        lot = self.env['stock.lot'].search(
                            [('name', '=', lot_name),
                             ('product_id', '=', pallet.product_id.id)], limit=1)
                    if not lot and pallet.product_id.tracking == 'lot':
                        raise UserError(
                            _("Failed to create or find lot for product '%s'.") % pallet.product_id.name)

                    # Handle serial-tracked products with scanning enabled
                    if pallet.product_id.tracking == 'serial' and record.is_scan_sn:
                        for unit_index in range(1, int(pallet.quantity) + 1):
                            self.env['stock.move.line'].create({
                                'move_id': move.id,
                                'picking_id': picking.id,
                                'product_id': pallet.product_id.id,
                                'product_uom_id': pallet.product_id.uom_id.id,
                                'quantity': 1.00,  # Planned quantity
                                'location_id': picking.location_id.id,
                                'location_dest_id': picking.location_dest_id.id,
                                'result_package_id': package.id if charge_of_pallet else False,
                            })
                    else:
                        # Create stock move line with merged product quantity
                        self.env['stock.move.line'].create({
                            'move_id': move.id,
                            'picking_id': picking.id,
                            'product_id': pallet.product_id.id,
                            'product_uom_id': pallet.product_id.uom_id.id,
                            'quantity': pallet_quantity,  # Planned quantity
                            'location_id': picking.location_id.id,
                            'location_dest_id': picking.location_dest_id.id,                            
                            'lot_id': lot.id if lot else False,
                            'lot_name': lot.name if lot else False,
                            'result_package_id': package.id if charge_of_pallet else False,
                        })  

                    pallet_index += 1

            record.stock_picking_id = picking.id

        # Return a success message
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Stock Picking Created'),
                'message': _('Stock picking with packages has been created successfully.'),
                'sticky': False,
            }
        }
