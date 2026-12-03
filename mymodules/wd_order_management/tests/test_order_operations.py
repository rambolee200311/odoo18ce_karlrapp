import uuid

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWdOrderOperations(TransactionCase):
    """用真实业务订单入口与 Odoo 原生 Picking 验证库存作业行为。"""

    @classmethod
    def setUpClass(cls):
        """复用 Master Data 的正式 demo 主数据，不初始化库存或已完成作业。"""
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.owner = cls.env.ref("wd_master_data.demo_owner_a")
        cls.project = cls.env.ref("wd_master_data.demo_project_a")
        cls.warehouse = cls.env.ref("wd_master_data.demo_warehouse_a")
        cls.inbound_category = cls.env.ref("wd_master_data.demo_inbound_category")
        cls.outbound_category = cls.env.ref("wd_master_data.demo_outbound_category")

    def _reference(self, label):
        """为每个测试动作生成不冲突的业务引用。"""
        return "CC06-%s-%s" % (label, uuid.uuid4().hex[:10])

    def _operation_codes(self, order):
        """按发生时间读取操作节点，避免依赖 One2many 缓存的默认排序。"""
        operations = order.operation_ids.sorted(lambda record: (record.operation_time, record.id))
        return operations.mapped("operation_code")

    def _new_product(self, tracking, owner=None):
        """创建仅供当前用例使用的原生可库存产品及货主映射。"""
        product = self.env["product.template"].create({
            "name": self._reference("PRODUCT"), "type": "consu", "is_storable": True,
            "tracking": tracking, "uom_id": self.env.ref("uom.product_uom_unit").id,
            "uom_po_id": self.env.ref("uom.product_uom_unit").id,
            "categ_id": self.env.ref("wd_master_data.demo_product_category").id,
        }).product_variant_id
        product_owner = owner or self.owner
        self.env["wd.master.owner.product"].create({
            "owner_id": product_owner.id, "owner_product_code": self._reference("CODE"),
            "product_id": product.id, "owner_product_name": product.display_name,
        })
        return product

    def _quant_quantity(self, product, location, owner=None, lot=None, package=None):
        """读取原生 Quant 的物理数量，不扣除预留量。"""
        domain = [("product_id", "=", product.id), ("location_id", "=", location.id)]
        domain.append(("owner_id", "=", owner.id if owner else False))
        if lot:
            domain.append(("lot_id", "=", lot.id))
        if package:
            domain.append(("package_id", "=", package.id))
        return sum(self.env["stock.quant"].search(domain).mapped("quantity"))

    def _validate_native_picking(self, picking):
        """通过 Odoo 原生 Picking 校验入口完成实际收发或移库。"""
        result = picking.button_validate()
        self.assertNotIsInstance(result, dict, "The test picking should validate without a wizard.")
        self.assertEqual(picking.state, "done")

    def _receive(self, product, quantity, lots=None, package=None):
        """创建入库订单并经 Incoming Picking 实际收货，不直接写入 Quant。"""
        order = self.env["wd.order.inbound"].create({
            "reference": self._reference("IN"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "receipt_category_id": self.inbound_category.id,
        })
        line = self.env["wd.order.inbound.line"].create({
            "order_id": order.id, "product_id": product.id, "quantity": quantity,
        })
        order.action_confirm()
        order.action_inspection_complete()
        order.action_create_receipt()
        picking = order.picking_id
        move = picking.move_ids.filtered(lambda item: item.product_id == product)[:1]
        move_lines = []
        if product.tracking == "serial":
            for index, lot in enumerate(lots or []):
                move_lines.append({
                    "product_id": product.id,
                    "product_uom_id": product.uom_id.id, "quantity": 1.0,
                    "location_id": picking.location_id.id, "location_dest_id": picking.location_dest_id.id,
                    "owner_id": self.owner.id, "lot_id": lot.id,
                    "result_package_id": package.id if package else False, "picked": True,
                })
        elif product.tracking == "lot" and lots:
            # Lot 产品按批次分配收货数量；一个批次覆盖整行数量，多个批次均分。
            quantity_per_lot = quantity / len(lots)
            for lot in lots:
                move_lines.append({
                    "product_id": product.id,
                    "product_uom_id": product.uom_id.id, "quantity": quantity_per_lot,
                    "location_id": picking.location_id.id, "location_dest_id": picking.location_dest_id.id,
                    "owner_id": self.owner.id, "lot_id": lot.id,
                    "result_package_id": package.id if package else False, "picked": True,
                })
        else:
            move_lines.append({
                "product_id": product.id,
                "product_uom_id": product.uom_id.id, "quantity": quantity,
                "location_id": picking.location_id.id, "location_dest_id": picking.location_dest_id.id,
                "owner_id": self.owner.id, "result_package_id": package.id if package else False,
                "picked": True,
            })
        # 原生 Incoming Picking 可能已按需求数量创建空白 move lines；作业输入应填写这些行。
        existing_lines = move.move_line_ids.sorted("id")
        for index, vals in enumerate(move_lines):
            if index < len(existing_lines):
                existing_lines[index].write(vals)
            else:
                self.env["stock.move.line"].create({
                    **vals, "picking_id": picking.id, "move_id": move.id,
                })
        if len(existing_lines) > len(move_lines):
            existing_lines[len(move_lines):].filtered(lambda line: not line.quantity).unlink()
        move.picked = True
        return order, line, picking

    def test_inbound_inspection_receipt_and_putaway_have_one_inventory_effect(self):
        """检查验货/创建 Receipt 无库存副作用，单次原生验证实际入账且上架不重复入账。"""
        product = self._new_product("serial")
        warehouse_location = self.warehouse.lot_stock_id
        self.assertEqual(self._quant_quantity(product, warehouse_location, self.owner), 0.0)
        package = self.env["stock.quant.package"].create({
            "name": self._reference("PALLET"), "company_id": self.company.id, "package_use": "disposable",
        })
        lots = self.env["stock.lot"].create([
            {"name": self._reference("SN1"), "product_id": product.id, "company_id": self.company.id},
            {"name": self._reference("SN2"), "product_id": product.id, "company_id": self.company.id},
        ])
        order, line, picking = self._receive(product, 2.0, lots=lots, package=package)
        self.assertEqual(line.quantity, 2.0)
        self.assertEqual(order.state, "confirmed")
        self.assertEqual(order.inspection_state, "done")
        self.assertEqual(self._operation_codes(order), ["inspection"])
        self.assertEqual(picking.picking_type_id.code, "incoming")
        self.assertEqual(picking.wd_inbound_order_id, order)
        self.assertEqual(len(picking.move_line_ids), 2)
        self.assertEqual(set(picking.move_line_ids.mapped("lot_id").ids), set(lots.ids))
        self.assertEqual(set(picking.move_line_ids.mapped("result_package_id").ids), {package.id})
        self.assertEqual(self._quant_quantity(product, warehouse_location, self.owner), 0.0)

        self._validate_native_picking(picking)
        self.assertEqual(self._quant_quantity(product, warehouse_location, self.owner), 2.0)
        self.assertEqual(self._quant_quantity(product, warehouse_location, self.owner, lots[0], package), 1.0)
        order.action_putaway_complete()
        self.assertEqual(order.state, "done")
        self.assertEqual(self._quant_quantity(product, warehouse_location, self.owner), 2.0)
        self.assertEqual(self._operation_codes(order), ["inspection", "putaway"])
        self.assertEqual(self.env["stock.picking"].search_count([("wd_inbound_order_id", "=", order.id)]), 1)

    def test_outbound_pick_and_check_do_not_reduce_stock_departure_does_not_reduce_twice(self):
        """使用一张订单/一个 Delivery 验证预留、两个人工节点和离仓库存边界。"""
        product = self._new_product("serial")
        package = self.env["stock.quant.package"].create({
            "name": self._reference("PALLET"), "company_id": self.company.id, "package_use": "disposable",
        })
        lot = self.env["stock.lot"].create({
            "name": self._reference("SN"), "product_id": product.id, "company_id": self.company.id,
        })
        inbound, unused_line, receipt = self._receive(product, 1.0, lots=lot, package=package)
        receipt.move_ids.picked = True
        self._validate_native_picking(receipt)
        inbound.action_putaway_complete()
        stock = self.warehouse.lot_stock_id
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 1.0)

        order = self.env["wd.order.outbound"].create({
            "reference": self._reference("OUT"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "delivery_category_id": self.outbound_category.id,
        })
        self.env["wd.order.outbound.line"].create({
            "order_id": order.id, "product_id": product.id, "quantity": 1.0,
        })
        order.action_confirm()
        order.action_create_delivery()
        picking = order.picking_id
        self.assertEqual(picking.picking_type_id.code, "outgoing")
        self.assertEqual(picking.wd_outbound_order_id, order)
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 1.0)
        with self.assertRaises(UserError):
            picking.button_validate()
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 1.0)
        order.action_pick_down_complete()
        order.action_picking_inspection_complete()
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 1.0)
        # 关系集合按记录创建顺序断言，确保拣货下架先于查验拣货。
        self.assertEqual(self._operation_codes(order), ["pick_down", "pick_check"])

        picking.move_ids.picked = True
        self._validate_native_picking(picking)
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 0.0)
        order.action_departure_complete()
        self.assertEqual(order.state, "done")
        self.assertEqual(self._quant_quantity(product, stock, self.owner), 0.0)
        self.assertEqual(self._operation_codes(order), ["pick_down", "pick_check", "departure"])
        self.assertEqual(self.env["stock.picking"].search_count([("wd_outbound_order_id", "=", order.id)]), 1)

    def test_transfer_moves_owner_stock_between_locations_once(self):
        """确认内部订单创建一张 Internal Picking，只有原生验证改变两个库位的 Quant。"""
        product = self._new_product("lot")
        package = self.env["stock.quant.package"].create({
            "name": self._reference("TRANSFER-PALLET"), "company_id": self.company.id, "package_use": "disposable",
        })
        destination_package = self.env["stock.quant.package"].create({
            "name": self._reference("TRANSFER-SPLIT-PALLET"),
            "company_id": self.company.id, "package_use": "disposable",
        })
        lot = self.env["stock.lot"].create({
            "name": self._reference("TRANSFER-LOT"), "product_id": product.id, "company_id": self.company.id,
        })
        inbound, unused_line, receipt = self._receive(product, 5.0, lots=lot, package=package)
        receipt.move_ids.picked = True
        self._validate_native_picking(receipt)
        inbound.action_putaway_complete()
        source = self.warehouse.lot_stock_id
        destination = self.env["stock.location"].create({
            "name": self._reference("SHELF"), "location_id": source.id,
            "usage": "internal", "company_id": self.company.id,
        })
        self.assertEqual(self._quant_quantity(product, source, self.owner, lot, package), 5.0)
        self.assertEqual(self._quant_quantity(product, destination, self.owner), 0.0)

        order = self.env["wd.order.transfer"].create({
            "reference": self._reference("TR"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
        })
        self.env["wd.order.transfer.line"].create({
            "order_id": order.id, "product_id": product.id, "quantity": 2.0,
            "source_location_id": source.id, "destination_location_id": destination.id,
        })
        order.action_confirm()
        order.action_create_transfer()
        picking = order.picking_id
        self.assertEqual(picking.picking_type_id.code, "internal")
        self.assertEqual(picking.wd_transfer_order_id, order)
        self.assertEqual(picking.move_line_ids.mapped("lot_id"), lot)
        self.assertEqual(picking.move_line_ids.mapped("package_id"), package)
        self.assertEqual(picking.move_line_ids.quantity, 2.0)
        # 拆包移库时以实际目标托盘承载移库数量，原托盘剩余部分留在源库位。
        picking.move_line_ids.result_package_id = destination_package
        self.assertEqual(self._quant_quantity(product, source, self.owner, lot, package), 5.0)
        picking.move_ids.picked = True
        self._validate_native_picking(picking)
        self.assertEqual(self._quant_quantity(product, source, self.owner, lot, package), 3.0)
        self.assertEqual(self._quant_quantity(product, destination, self.owner, lot, destination_package), 2.0)
        order.action_transfer_complete()
        self.assertEqual(order.state, "done")
        self.assertEqual(self._operation_codes(order), ["transfer_complete"])

    def test_lot_and_partial_package_picking_preserve_remaining_package_stock(self):
        """使用原生库存分配和单张 Picking 验证 Lot 批次及拆托出库。"""
        product = self._new_product("lot")
        package = self.env["stock.quant.package"].create({
            "name": self._reference("LOT-PALLET"), "company_id": self.company.id, "package_use": "disposable",
        })
        lot = self.env["stock.lot"].create({
            "name": self._reference("LOT"), "product_id": product.id, "company_id": self.company.id,
        })
        inbound, unused_line, receipt = self._receive(product, 5.0, lots=lot, package=package)
        self.assertEqual(self._quant_quantity(product, self.warehouse.lot_stock_id, self.owner), 0.0)
        self._validate_native_picking(receipt)
        inbound.action_putaway_complete()
        stock = self.warehouse.lot_stock_id
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 5.0)

        order = self.env["wd.order.outbound"].create({
            "reference": self._reference("LOT-OUT"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "delivery_category_id": self.outbound_category.id,
        })
        self.env["wd.order.outbound.line"].create({
            "order_id": order.id, "product_id": product.id, "quantity": 2.0,
        })
        order.action_confirm()
        order.action_create_delivery()
        picking = order.picking_id
        self.assertEqual(picking.picking_type_id.code, "outgoing")
        self.assertEqual(len(picking.move_line_ids), 1)
        move_line = picking.move_line_ids
        self.assertEqual(move_line.lot_id, lot)
        self.assertEqual(move_line.package_id, package)
        self.assertEqual(move_line.quantity, 2.0)
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 5.0)
        order.action_pick_down_complete()
        order.action_picking_inspection_complete()
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 5.0)

        move_line.picked = True
        self._validate_native_picking(picking)
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 3.0)
        order.action_departure_complete()
        self.assertEqual(self._quant_quantity(product, stock, self.owner, lot, package), 3.0)
        self.assertEqual(self.env["stock.picking"].search_count([("wd_outbound_order_id", "=", order.id)]), 1)

    def test_stocktake_confirmation_records_count_without_inventory_adjustment(self):
        """盘点订单实盘结果差异仅留档，确认不创建 Picking 或修改库存。"""
        product = self._new_product("none")
        inbound, unused_line, receipt = self._receive(product, 4.0)
        receipt.move_ids.picked = True
        self._validate_native_picking(receipt)
        inbound.action_putaway_complete()
        location = self.warehouse.lot_stock_id
        before = self._quant_quantity(product, location, self.owner)
        order = self.env["wd.order.stocktake"].create({
            "reference": self._reference("COUNT"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
        })
        line = self.env["wd.order.stocktake.line"].create({
            "order_id": order.id, "product_id": product.id, "location_id": location.id,
            "counted_quantity": 3.0,
        })
        order.action_confirm()
        self.assertEqual(line.book_quantity, 4.0)
        self.assertEqual(line.variance, -1.0)
        order.action_confirm_results()
        self.assertEqual(order.state, "done")
        self.assertFalse(self.env["stock.picking"].search_count([("wd_transfer_order_id", "=", order.id)]))
        self.assertEqual(self._quant_quantity(product, location, self.owner), before)
        self.assertEqual(self._operation_codes(order), ["stocktake_complete"])

    def test_owner_mapping_and_completed_work_prevent_invalid_changes(self):
        """业务范围错误和已发生库存事实均由服务端拒绝，拒绝路径不扩库存。"""
        order_values = {
            "reference": self._reference("GUARD"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "receipt_category_id": self.inbound_category.id,
        }
        with self.assertRaises(UserError):
            self.env["wd.order.inbound"].create({**order_values, "state": "done"})
        order = self.env["wd.order.inbound"].create({
            **order_values,
        })
        with self.assertRaises(UserError):
            order.write({"state": "confirmed"})
        with self.assertRaises(UserError):
            order.write({"inspection_state": "done"})
        self.assertEqual(order.state, "draft")
        self.assertEqual(order.inspection_state, "pending")
        with self.assertRaises(ValidationError):
            self.env["wd.order.operation"].create({
                "inbound_order_id": order.id, "order_type": "inbound",
                "operation_code": "inspection", "company_id": self.company.id,
            })
        self.assertFalse(order.operation_ids)
        foreign_product = self._new_product("none", owner=self.env.ref("wd_master_data.demo_owner_b"))
        with self.assertRaises(ValidationError):
            self.env["wd.order.inbound.line"].create({
                "order_id": order.id, "product_id": foreign_product.id, "quantity": 1.0,
            })
        self.assertFalse(order.inbound_line_ids)
        self.env["wd.order.inbound.line"].create({
            "order_id": order.id, "product_id": self._new_product("none").id, "quantity": 1.0,
        })
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.operation_ids)
        self.assertEqual(self._quant_quantity(order.inbound_line_ids.product_id, self.warehouse.lot_stock_id, self.owner), 0.0)

        order.action_confirm()
        order.action_inspection_complete()
        with self.assertRaises(UserError):
            order.action_cancel()
        self.assertEqual(order.state, "confirmed")
        self.assertFalse(order.picking_id)

    def test_warehouse_user_can_log_work_but_cannot_edit_audit_record(self):
        """核对普通仓储用户按本人身份留痕，且只能读取不能改写审计记录。"""
        user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": self._reference("OPERATOR"), "login": self._reference("LOGIN"),
            "company_id": self.company.id, "company_ids": [(6, 0, [self.company.id])],
            "groups_id": [(6, 0, [self.env.ref("wd_order_management.group_wd_order_user").id])],
        })
        product = self._new_product("none")
        order = self.env["wd.order.inbound"].create({
            "reference": self._reference("USER-IN"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "receipt_category_id": self.inbound_category.id,
        })
        self.env["wd.order.inbound.line"].create({
            "order_id": order.id, "product_id": product.id, "quantity": 1.0,
        })
        order.action_confirm()
        order.with_user(user).action_inspection_complete()
        operation = self.env["wd.order.operation"].with_user(user).search([
            ("inbound_order_id", "=", order.id), ("operation_code", "=", "inspection"),
        ], limit=1)
        self.assertTrue(operation)
        self.assertEqual(operation.user_id, user)
        self.assertEqual(operation.create_uid, user)
        with self.assertRaises(ValidationError):
            operation.write({"note": "tampered"})
        with self.assertRaises(ValidationError):
            operation.unlink()
