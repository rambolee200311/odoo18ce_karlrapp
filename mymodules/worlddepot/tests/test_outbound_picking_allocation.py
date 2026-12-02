from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOutboundPickingAllocation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        """创建出库分配测试共用的项目、货主、仓库和收货方。"""
        super().setUpClass()
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.owner = cls.env["res.partner"].create({
            "name": "Outbound allocation test owner",
            "is_company": True,
        })
        cls.project = cls.env["project.project"].create({
            "name": "Outbound allocation test project",
            "owner": cls.owner.id,
            "category": cls.env.ref("product.product_category_all").id,
            "warehouse": cls.warehouse.id,
            "is_check_origin_doc": False,
        })
        cls.recipient = cls.env["res.partner"].create({
            "name": "Outbound allocation test recipient",
            "is_company": True,
        })

    def _create_product(self, name, tracking="none"):
        """创建库存测试产品。

        参数：
            name: 测试产品名称。
            tracking: Odoo 产品 tracking 值。

        返回：
            新建的 product.product 记录。
        """
        return self.env["product.product"].create({
            "name": name,
            "default_code": "WD-OUT-%s" % name.replace(" ", "-")[:40],
            "type": "consu",
            "is_storable": True,
            "tracking": tracking,
        })

    def _receive_stock(self, product, package, quantity, lot_name=None):
        """通过标准已完成 Incoming Picking 准备库存，不直接写入 Quant。

        参数：
            product: 收货产品。
            package: 收货后的目标 Package。
            quantity: 本次实际收货数量。
            lot_name: 可选 SN/Lot 名称；序列号产品每次调用收一件。

        返回：
            已完成的 Incoming Picking。
        """
        picking_type = self.warehouse.in_type_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": picking_type.default_location_src_id.id,
            "location_dest_id": picking_type.default_location_dest_id.id,
        })
        move = self.env["stock.move"].create({
            "name": product.display_name,
            "product_id": product.id,
            "product_uom_qty": quantity,
            "product_uom": product.uom_id.id,
            "picking_id": picking.id,
            "location_id": picking.location_id.id,
            "location_dest_id": picking.location_dest_id.id,
        })
        line_values = {
            "picking_id": picking.id,
            "move_id": move.id,
            "product_id": product.id,
            "product_uom_id": product.uom_id.id,
            "location_id": picking.location_id.id,
            "location_dest_id": picking.location_dest_id.id,
            "quantity": quantity,
            "result_package_id": package.id,
        }
        if lot_name:
            lot = self.env["stock.lot"].create({
                "name": lot_name,
                "product_id": product.id,
                "company_id": picking.company_id.id,
            })
            line_values["lot_id"] = lot.id
        self.env["stock.move.line"].create(line_values)
        picking.action_confirm()
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def _create_order(self, line_values, reference, project=None):
        """建立已确认的测试出库订单及其明细。"""
        order = self.env["world.depot.outbound.order"].create({
            "project": (project or self.project).id,
            "warehouse": self.warehouse.id,
            "unload_company": self.recipient.id,
            "reference": reference,
            "pick_type": self.warehouse.out_type_id.id,
            "p_date": fields.Date.today(),
            "is_auto_moves": True,
        })
        for values in line_values:
            self.env["world.depot.outbound.order.product"].create({
                "outbound_order_id": order.id,
                **values,
            })
        order.action_confirm()
        return order

    def _stock_snapshot(self, products):
        """读取产品当前现存量与预留量，供操作前后断言。"""
        quants = self.env["stock.quant"].sudo().search([
            ("product_id", "in", products.ids),
            ("location_id", "child_of", self.warehouse.view_location_id.id),
        ])
        return {
            product.id: {
                "quantity": sum(quants.filtered(lambda quant: quant.product_id == product).mapped("quantity")),
                "reserved": sum(quants.filtered(lambda quant: quant.product_id == product).mapped("reserved_quantity")),
            }
            for product in products
        }

    def test_fifo_exact_package_and_serial_allocation_only_reserve_until_validate(self):
        """验证 FIFO、精确托盘、SN 定位及 Validate 前不扣减物理库存。"""
        bulk = self._create_product("Outbound allocation bulk")
        serial = self._create_product("Outbound allocation serial", tracking="serial")
        pallet_old = self.env["stock.quant.package"].create({"name": "ALLOC-PALLET-OLD"})
        pallet_new = self.env["stock.quant.package"].create({"name": "ALLOC-PALLET-NEW"})
        self._receive_stock(bulk, pallet_old, 2)
        self._receive_stock(bulk, pallet_new, 2)
        self._receive_stock(serial, pallet_old, 1, "ALLOC-SN-OLD")
        self._receive_stock(serial, pallet_new, 1, "ALLOC-SN-NEW")

        bulk_quants = self.env["stock.quant"].sudo().search([("product_id", "=", bulk.id)])
        bulk_quants.filtered(lambda quant: quant.package_id == pallet_old).write({
            "in_date": fields.Datetime.to_datetime("2020-01-01 00:00:00"),
        })
        bulk_quants.filtered(lambda quant: quant.package_id == pallet_new).write({
            "in_date": fields.Datetime.to_datetime("2021-01-01 00:00:00"),
        })

        order = self._create_order([
            {"product_id": bulk.id, "pallets": 1, "quantity": 1},
            {"product_id": bulk.id, "pallets": 1, "quantity": 1, "pallet_no": pallet_new.name},
            {"product_id": serial.id, "pallets": 1, "quantity": 1, "serial_numbers": "ALLOC-SN-NEW"},
            {
                "product_id": serial.id,
                "pallets": 1,
                "quantity": 1,
                "pallet_no": pallet_old.name,
                "serial_numbers": "ALLOC-SN-OLD",
            },
        ], "WD-OUT-ALLOC-VALID")
        before = self._stock_snapshot(bulk | serial)

        order.action_create_picking_PICK()

        picking = order.picking_PICK
        self.assertTrue(picking)
        self.assertEqual(picking.picking_type_id.code, "outgoing")
        self.assertEqual(self.env["stock.picking"].search_count([
            ("outbound_order_id", "=", order.id), ("state", "!=", "cancel"),
        ]), 1)
        self.assertEqual(picking.state, "assigned")
        lines = picking.move_line_ids
        self.assertEqual(sum(lines.mapped("quantity")), 4)
        by_product = {
            product.id: lines.filtered(lambda move_line: move_line.product_id == product)
            for product in (bulk | serial)
        }
        self.assertEqual(by_product[bulk.id].filtered(lambda row: row.move_id.outbound_order_product_id == order.outbound_order_product_ids[0].id).package_id, pallet_old)
        self.assertEqual(by_product[bulk.id].filtered(lambda row: row.move_id.outbound_order_product_id == order.outbound_order_product_ids[1].id).package_id, pallet_new)
        self.assertEqual(by_product[serial.id].filtered(lambda row: row.lot_id.name == "ALLOC-SN-NEW").package_id, pallet_new)
        self.assertEqual(by_product[serial.id].filtered(lambda row: row.lot_id.name == "ALLOC-SN-OLD").package_id, pallet_old)
        self.assertTrue(all(line.location_id.usage == "internal" for line in lines))
        self.assertEqual(self._stock_snapshot(bulk | serial)[bulk.id]["quantity"], before[bulk.id]["quantity"])
        self.assertEqual(self._stock_snapshot(bulk | serial)[serial.id]["quantity"], before[serial.id]["quantity"])
        self.assertEqual(self._stock_snapshot(bulk | serial)[bulk.id]["reserved"], before[bulk.id]["reserved"] + 2)
        self.assertEqual(self._stock_snapshot(bulk | serial)[serial.id]["reserved"], before[serial.id]["reserved"] + 2)

        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        after_validate = self._stock_snapshot(bulk | serial)
        self.assertEqual(after_validate[bulk.id]["quantity"], before[bulk.id]["quantity"] - 2)
        self.assertEqual(after_validate[serial.id]["quantity"], before[serial.id]["quantity"] - 2)

    def test_full_mixed_pallet_and_split_serial_pallet(self):
        """验证整托混合产品与另一托盘拆出单件 SN 的绑定及库存预留。"""
        bulk = self._create_product("Outbound full pallet bulk")
        serial = self._create_product("Outbound split pallet serial", tracking="serial")
        full_pallet = self.env["stock.quant.package"].create({"name": "ALLOC-FULL-MIXED-PALLET"})
        split_pallet = self.env["stock.quant.package"].create({"name": "ALLOC-SPLIT-SERIAL-PALLET"})
        self._receive_stock(bulk, full_pallet, 2)
        self._receive_stock(serial, full_pallet, 1, "ALLOC-FULL-PALLET-SN")
        self._receive_stock(serial, split_pallet, 1, "ALLOC-SPLIT-PALLET-SN-OUT")
        self._receive_stock(serial, split_pallet, 1, "ALLOC-SPLIT-PALLET-SN-REMAIN")

        order = self._create_order([
            {"product_id": bulk.id, "pallets": 1, "quantity": 2, "pallet_no": full_pallet.name},
            {"product_id": serial.id, "pallets": 1, "quantity": 1, "pallet_no": full_pallet.name,
             "serial_numbers": "ALLOC-FULL-PALLET-SN"},
            {"product_id": serial.id, "pallets": 1, "quantity": 1, "pallet_no": split_pallet.name,
             "serial_numbers": "ALLOC-SPLIT-PALLET-SN-OUT"},
        ], "WD-OUT-ALLOC-FULL-AND-SPLIT")
        before = self._stock_snapshot(bulk | serial)

        order.action_create_picking_PICK()

        picking = order.picking_PICK
        self.assertEqual(picking.picking_type_id.code, "outgoing")
        self.assertEqual(picking.state, "assigned")
        self.assertEqual(len(picking), 1)
        lines = picking.move_line_ids
        self.assertEqual(sum(lines.mapped("quantity")), 4)
        full_pallet_lines = lines.filtered(lambda line: line.package_id == full_pallet)
        self.assertEqual(sum(full_pallet_lines.mapped("quantity")), 3)
        self.assertEqual(set(full_pallet_lines.mapped("product_id").ids), {bulk.id, serial.id})
        split_line = lines.filtered(lambda line: line.package_id == split_pallet)
        self.assertEqual(len(split_line), 1)
        self.assertEqual(split_line.lot_id.name, "ALLOC-SPLIT-PALLET-SN-OUT")
        remaining_quant = self.env["stock.quant"].search([
            ("product_id", "=", serial.id), ("package_id", "=", split_pallet.id),
            ("lot_id.name", "=", "ALLOC-SPLIT-PALLET-SN-REMAIN"),
        ])
        self.assertEqual(sum(remaining_quant.mapped("quantity")), 1)
        self.assertEqual(self._stock_snapshot(bulk | serial)[bulk.id]["quantity"], before[bulk.id]["quantity"])
        self.assertEqual(self._stock_snapshot(bulk | serial)[serial.id]["quantity"], before[serial.id]["quantity"])
        self.assertEqual(self._stock_snapshot(bulk | serial)[bulk.id]["reserved"], before[bulk.id]["reserved"] + 2)
        self.assertEqual(self._stock_snapshot(bulk | serial)[serial.id]["reserved"], before[serial.id]["reserved"] + 2)

    def test_linglong_entry_uses_same_outgoing_allocation(self):
        """验证 Linglong 专用按钮复用同一出库分配，不生成第二步内部 Picking。"""
        product = self._create_product("Outbound Linglong route")
        package = self.env["stock.quant.package"].create({"name": "ALLOC-LINGLONG-PALLET"})
        self._receive_stock(product, package, 2)
        project = self.env["project.project"].create({
            "name": "LINGLONG",
            "owner": self.owner.id,
            "category": self.env.ref("product.product_category_all").id,
            "warehouse": self.warehouse.id,
            "is_check_origin_doc": False,
        })
        order = self._create_order([
            {"product_id": product.id, "pallets": 1, "quantity": 1, "pallet_no": package.name},
        ], "WD-OUT-ALLOC-LINGLONG", project=project)

        order.action_create_picking_PICK_linglong()

        self.assertEqual(order.picking_PICK.picking_type_id.code, "outgoing")
        self.assertEqual(self.env["stock.picking"].search_count([
            ("outbound_order_id", "=", order.id),
            ("state", "!=", "cancel"),
        ]), 1)
        self.assertEqual(order.picking_PICK.move_line_ids.package_id, package)
        self.assertEqual(order.picking_PICK.move_line_ids.quantity, 1)

    def test_all_lines_are_preflighted_without_partial_picking_or_reservation(self):
        """验证多行及重复产品总需求不足时，整单在任何 Picking/预留写入前失败。"""
        enough = self._create_product("Outbound atomic enough")
        short = self._create_product("Outbound atomic short")
        pallet = self.env["stock.quant.package"].create({"name": "ALLOC-ATOMIC-PALLET"})
        self._receive_stock(enough, pallet, 5)
        self._receive_stock(short, pallet, 1)
        order = self._create_order([
            {"product_id": enough.id, "pallets": 1, "quantity": 3},
            {"product_id": enough.id, "pallets": 1, "quantity": 3},
            {"product_id": short.id, "pallets": 1, "quantity": 2, "pallet_no": "ALLOC-MISSING-PALLET"},
        ], "WD-OUT-ALLOC-ATOMIC")
        before = self._stock_snapshot(enough | short)

        with self.assertRaises(UserError) as raised:
            order.action_create_picking_PICK()

        message = str(raised.exception)
        self.assertIn(enough.display_name, message)
        self.assertIn(short.display_name, message)
        self.assertIn("ALLOC-MISSING-PALLET", message)
        self.assertIn("requested", message)
        self.assertIn("available", message)
        self.assertFalse(order.picking_PICK)
        self.assertFalse(self.env["stock.picking"].search([("outbound_order_id", "=", order.id)]))
        self.assertFalse(self.env["stock.move"].search([("outbound_order_product_id", "in", order.outbound_order_product_ids.ids)]))
        self.assertEqual(self._stock_snapshot(enough | short), before)

    def test_existing_reservation_is_excluded_from_available_stock(self):
        """验证另一个未完成 Picking 的现有预留不被本订单重复分配。"""
        product = self._create_product("Outbound reserved stock")
        pallet = self.env["stock.quant.package"].create({"name": "ALLOC-RESERVED-PALLET"})
        self._receive_stock(product, pallet, 4)

        reserved_picking = self.env["stock.picking"].create({
            "picking_type_id": self.warehouse.out_type_id.id,
            "location_id": self.warehouse.out_type_id.default_location_src_id.id,
            "location_dest_id": self.warehouse.out_type_id.default_location_dest_id.id,
        })
        reserved_move = self.env["stock.move"].create({
            "name": product.display_name,
            "product_id": product.id,
            "product_uom_qty": 2,
            "product_uom": product.uom_id.id,
            "picking_id": reserved_picking.id,
            "location_id": reserved_picking.location_id.id,
            "location_dest_id": reserved_picking.location_dest_id.id,
        })
        reserved_picking.action_confirm()
        reserved_move._action_assign()
        self.assertEqual(reserved_move.quantity, 2)
        reserved_before = self._stock_snapshot(product)[product.id]["reserved"]

        order = self._create_order([
            {"product_id": product.id, "pallets": 1, "quantity": 3},
        ], "WD-OUT-ALLOC-RESERVED")
        with self.assertRaises(UserError) as raised:
            order.action_create_picking_PICK()

        self.assertIn("requested 3", str(raised.exception))
        self.assertIn("available 2", str(raised.exception))
        self.assertFalse(order.picking_PICK)
        self.assertEqual(self._stock_snapshot(product)[product.id]["reserved"], reserved_before)

    def test_package_and_serial_selection_never_substitute_stock(self):
        """验证托盘与 SN 同时指定时严格匹配，库存不足不得自动替换。"""
        product = self._create_product("Outbound strict serial", tracking="serial")
        actual_package = self.env["stock.quant.package"].create({"name": "ALLOC-STRICT-ACTUAL"})
        other_package = self.env["stock.quant.package"].create({"name": "ALLOC-STRICT-OTHER"})
        self._receive_stock(product, actual_package, 1, "ALLOC-STRICT-SN")
        order = self._create_order([
            {
                "product_id": product.id,
                "pallets": 1,
                "quantity": 1,
                "pallet_no": other_package.name,
                "serial_numbers": "ALLOC-STRICT-SN",
            },
        ], "WD-OUT-ALLOC-STRICT")
        before = self._stock_snapshot(product)

        with self.assertRaises(UserError) as raised:
            order.action_create_picking_PICK()

        message = str(raised.exception)
        self.assertIn(product.display_name, message)
        self.assertIn(other_package.name, message)
        self.assertIn("ALLOC-STRICT-SN", message)
        self.assertIn("requested 1", message)
        self.assertIn("available 0", message)
        self.assertFalse(order.picking_PICK)
        self.assertEqual(self._stock_snapshot(product), before)

    def test_same_serial_cannot_be_allocated_twice_within_one_order(self):
        """验证同一订单的重复订单行不能对同一序列号库存双重分配。"""
        product = self._create_product("Outbound duplicate serial", tracking="serial")
        pallet = self.env["stock.quant.package"].create({"name": "ALLOC-DUP-SN-PALLET"})
        self._receive_stock(product, pallet, 1, "ALLOC-DUP-SN-001")
        order = self._create_order([
            {"product_id": product.id, "pallets": 1, "quantity": 1, "serial_numbers": "ALLOC-DUP-SN-001"},
            {"product_id": product.id, "pallets": 1, "quantity": 1, "serial_numbers": "ALLOC-DUP-SN-001"},
        ], "WD-OUT-ALLOC-DUP-SN")
        before = self._stock_snapshot(product)

        with self.assertRaises(UserError) as raised:
            order.action_create_picking_PICK()

        self.assertIn("ALLOC-DUP-SN-001", str(raised.exception))
        self.assertIn("available 0", str(raised.exception))
        self.assertFalse(order.picking_PICK)
        self.assertFalse(self.env["stock.picking"].search([("outbound_order_id", "=", order.id)]))
        self.assertEqual(self._stock_snapshot(product), before)
