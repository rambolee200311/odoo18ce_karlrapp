import json
import uuid

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStandardWebhookBusinessEvents(TransactionCase):
    """验证六个标准业务节点向 Core Outbox 发布事实快照且不重复改变库存。"""

    @classmethod
    def setUpClass(cls):
        """复用正式主数据，创建仅供本测试使用的 Scope 和 Manual 订阅。"""
        super().setUpClass()
        cls.env["wd.api.core.configuration"].sudo().synchronize_registry()
        cls.suffix = uuid.uuid4().hex[:10]
        cls.company = cls.env.ref("base.main_company")
        cls.owner = cls.env.ref("wd_master_data.demo_owner_a")
        cls.project = cls.env.ref("wd_master_data.demo_project_a")
        cls.warehouse = cls.env.ref("wd_master_data.demo_warehouse_a")
        cls.inbound_category = cls.env.ref("wd_master_data.demo_inbound_category")
        cls.outbound_category = cls.env.ref("wd_master_data.demo_outbound_category")
        cls.product_mapping = cls.env["wd.master.owner.product"].search([
            ("owner_id", "=", cls.owner.id), ("owner_product_code", "=", "MD-SHARED-001"),
        ], limit=1)
        cls.endpoint = cls.env["wd.api.core.endpoint"].sudo().search([
            ("code", "=", "WEBHOOK_DELIVERY"), ("protocol_available", "=", True),
        ], limit=1)
        cls.event_types = cls.env["wd.api.core.event.type"].sudo().search([
            ("event_code", "in", [
                "inbound.received", "inbound.completed", "outbound.prepared",
                "outbound.shipped", "transfer.completed", "stocktake.completed",
            ]), ("protocol_available", "=", True),
        ])
        cls.scope = cls.env["wd.api.core.scope"].sudo().search([
            ("scope_type", "=", "project"), ("scope_key", "=", cls.project.wd_code),
        ], limit=1)
        if not cls.scope:
            cls.scope = cls.env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": cls.project.wd_code,
                "name": cls.project.name,
            })
        cls.api_user = cls.env["wd.api.core.api.user"].sudo().create({
            "name": "CC08 webhook target %s" % cls.suffix,
            "execution_user_id": cls.env.ref("base.user_admin").id,
            "endpoint_ids": [(6, 0, cls.endpoint.ids)],
            "scope_ids": [(6, 0, cls.scope.ids)],
        })
        cls.subscriptions = cls.env["wd.api.core.webhook.subscription"].sudo().create([
            {
                "name": "CC08 %s %s" % (event.event_code, cls.suffix),
                "event_type_id": event.id,
                "endpoint_id": cls.endpoint.id,
                "api_user_id": cls.api_user.id,
                "scope_ids": [(6, 0, cls.scope.ids)],
                "mode": "manual",
                "target_url": "http://127.0.0.1:9/cc08/%s" % event.event_code,
                "timeout_seconds": 2,
            }
            for event in cls.event_types
        ])

    def _reference(self, tag):
        """生成隔离于其他订单测试的外部业务引用。"""
        return "CC08-%s-%s" % (self.suffix, tag)

    def _payload(self, event):
        """解析 Core 中保存的固定 JSON 事件快照。"""
        return json.loads(event.payload_snapshot)

    def _physical_quantity(self):
        """读取仓库内部 Quant 物理量，保留已预留数量口径。"""
        quants = self.env["stock.quant"].sudo().search([
            ("product_id", "=", self.product_mapping.product_id.id),
            ("owner_id", "=", self.owner.id),
            ("location_id", "child_of", self.warehouse.view_location_id.id),
            ("location_id.usage", "=", "internal"),
        ])
        return sum(quants.mapped("quantity"))

    def _events(self):
        """读取本测试业务单据生成的六个事件。"""
        return self.env["wd.api.core.webhook.event"].sudo().search([
            ("business_key", "like", "CC08-%s-%%" % self.suffix),
        ])

    def _complete_receipt(self, order, quantity):
        """经实际 Incoming Picking 入口完成收货，不能直接写 Quant。"""
        if order.state == "draft":
            order.action_confirm()
        if order.inspection_state == "pending":
            order.action_inspection_complete()
        order.action_create_receipt()
        picking = order.picking_id
        move = picking.move_ids.filtered(lambda item: item.product_id == self.product_mapping.product_id)[:1]
        lines = move.move_line_ids
        values = {
            "product_id": self.product_mapping.product_id.id,
            "product_uom_id": self.product_mapping.product_id.uom_id.id,
            "quantity": quantity,
            "location_id": picking.location_id.id,
            "location_dest_id": picking.location_dest_id.id,
            "owner_id": self.owner.id,
            "picked": True,
        }
        if lines:
            lines[:1].write(values)
        else:
            self.env["stock.move.line"].create({"picking_id": picking.id, "move_id": move.id, **values})
        move.picked = True
        picking.button_validate()
        return picking

    def _validate_picking_lines(self, picking):
        """确认现有 Move Line 已完成拣选后通过 Odoo 原生过账入口。"""
        for move in picking.move_ids:
            move.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def test_six_business_nodes_publish_scoped_snapshots_once(self):
        """以真实订单操作方法触发六事件，检查快照、Outbox 原子性和库存边界。"""
        self.assertEqual(len(self.event_types), 6)
        self.assertEqual(len(self.subscriptions), 6)
        start_quantity = self._physical_quantity()
        product = self.product_mapping.product_id

        inbound = self.env["wd.order.inbound"].create({
            "reference": self._reference("IN"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "receipt_category_id": self.inbound_category.id,
        })
        self.env["wd.order.inbound.line"].create({
            "order_id": inbound.id, "product_id": product.id, "quantity": 2,
        })
        inbound.action_confirm()
        inbound.action_inspection_complete()
        received_event = self._events().filtered(lambda event: event.event_code == "inbound.received")
        self.assertEqual(len(received_event), 1)
        received_payload = self._payload(received_event)
        self.assertEqual(received_payload["details"][0]["product_code"], self.product_mapping.owner_product_code)
        self.assertEqual(received_payload["details"][0]["quantity"], 2)
        self.assertEqual(self._physical_quantity(), start_quantity)

        receipt = self._complete_receipt(inbound, 2)
        after_receive = self._physical_quantity()
        self.assertEqual(after_receive, start_quantity + 2)
        inbound.action_putaway_complete()
        inbound_completed = self._events().filtered(lambda event: event.event_code == "inbound.completed")
        self.assertEqual(len(inbound_completed), 1)
        inbound_payload = self._payload(inbound_completed)
        self.assertEqual(inbound_payload["picking_name"], receipt.name)
        self.assertEqual(inbound_payload["details"][0]["quantity"], 2)
        self.assertEqual(inbound_payload["details"][0]["product_code"], self.product_mapping.owner_product_code)
        self.assertEqual(self._physical_quantity(), after_receive)

        transfer_destination = self.env["stock.location"].create({
            "name": "CC08 transfer destination %s" % self.suffix,
            "location_id": self.warehouse.lot_stock_id.id,
            "usage": "internal", "company_id": self.company.id,
        })
        transfer = self.env["wd.order.transfer"].create({
            "reference": self._reference("TR"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
        })
        self.env["wd.order.transfer.line"].create({
            "order_id": transfer.id, "product_id": product.id, "quantity": 2,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "destination_location_id": transfer_destination.id,
        })
        transfer.action_confirm()
        transfer.action_create_transfer()
        transfer_picking = transfer.picking_id
        transfer_move = transfer_picking.move_ids.filtered(lambda item: item.product_id == product)[:1]
        transfer_lines = transfer_move.move_line_ids
        transfer_values = {
            "product_id": product.id, "product_uom_id": product.uom_id.id,
            "quantity": 2, "location_id": self.warehouse.lot_stock_id.id,
            "location_dest_id": transfer_destination.id, "owner_id": self.owner.id, "picked": True,
        }
        if transfer_lines:
            transfer_lines[:1].write(transfer_values)
        else:
            self.env["stock.move.line"].create({
                "picking_id": transfer_picking.id, "move_id": transfer_move.id, **transfer_values,
            })
        transfer_move.picked = True
        self._validate_picking_lines(transfer_picking)
        quantity_before_transfer_event = self._physical_quantity()
        transfer.action_transfer_complete()
        transfer_event = self._events().filtered(lambda event: event.event_code == "transfer.completed")
        self.assertEqual(len(transfer_event), 1)
        self.assertEqual(self._payload(transfer_event)["details"][0]["destination_location"], transfer_destination.complete_name)
        self.assertEqual(self._physical_quantity(), quantity_before_transfer_event)

        outbound = self.env["wd.order.outbound"].create({
            "reference": self._reference("OUT"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "delivery_category_id": self.outbound_category.id,
        })
        self.env["wd.order.outbound.line"].create({
            "order_id": outbound.id, "product_id": product.id, "quantity": 1,
        })
        outbound.action_confirm()
        outbound.action_create_delivery()
        outbound.action_pick_down_complete()
        outbound.action_picking_inspection_complete()
        prepared_event = self._events().filtered(lambda event: event.event_code == "outbound.prepared")
        self.assertEqual(len(prepared_event), 1)
        self.assertEqual(self._payload(prepared_event)["operation_code"], "pick_check")
        before_outbound_validate = self._physical_quantity()
        self.assertEqual(before_outbound_validate, quantity_before_transfer_event)

        delivery = outbound.picking_id
        self._validate_picking_lines(delivery)
        after_outbound_validate = self._physical_quantity()
        self.assertEqual(after_outbound_validate, before_outbound_validate - 1)
        outbound.action_departure_complete()
        shipped_event = self._events().filtered(lambda event: event.event_code == "outbound.shipped")
        self.assertEqual(len(shipped_event), 1)
        self.assertEqual(self._payload(shipped_event)["picking_name"], delivery.name)
        self.assertEqual(self._physical_quantity(), after_outbound_validate)

        stocktake = self.env["wd.order.stocktake"].create({
            "reference": self._reference("ST"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
        })
        self.env["wd.order.stocktake.line"].create({
            "order_id": stocktake.id, "product_id": product.id,
            "location_id": transfer_destination.id, "counted_quantity": 1,
        })
        stocktake.action_confirm()
        before_stocktake_event = self._physical_quantity()
        stocktake.action_confirm_results()
        stocktake_event = self._events().filtered(lambda event: event.event_code == "stocktake.completed")
        self.assertEqual(len(stocktake_event), 1)
        stocktake_payload = self._payload(stocktake_event)
        self.assertEqual(stocktake_payload["details"][0]["counted_quantity"], 1)
        self.assertEqual(stocktake_payload["details"][0]["product_code"], self.product_mapping.owner_product_code)
        self.assertEqual(self._physical_quantity(), before_stocktake_event)

        events = self._events()
        self.assertEqual(set(events.mapped("event_code")), {
            "inbound.received", "inbound.completed", "outbound.prepared",
            "outbound.shipped", "transfer.completed", "stocktake.completed",
        })
        self.assertEqual(len(events), 6)
        self.assertEqual(len(events.mapped("delivery_ids")), 6)
        self.assertEqual(set(events.mapped("delivery_ids.state")), {"pending"})
        for event in events:
            self.assertEqual(event.scope_ids, self.scope)
            self.assertEqual(event.payload_fingerprint, event.delivery_ids.payload_fingerprint)
            self.assertEqual(event.delivery_ids.mode, "manual")
            self.assertEqual(event.delivery_ids.target_url, "http://127.0.0.1:9/cc08/%s" % event.event_code)

    def test_failed_business_node_rolls_back_operation_event_and_delivery(self):
        """验证无法发布事件时，作业状态/操作记录与 Outbox 在同一事务回滚。"""
        order = self.env["wd.order.inbound"].create({
            "reference": self._reference("ROLLBACK"), "company_id": self.company.id,
            "project_id": self.project.id, "warehouse_id": self.warehouse.id,
            "receipt_category_id": self.inbound_category.id,
        })
        self.env["wd.order.inbound.line"].create({
            "order_id": order.id, "product_id": self.product_mapping.product_id.id, "quantity": 1,
        })
        order.action_confirm()
        event_type = self.event_types.filtered(lambda event: event.event_code == "inbound.received")
        with self.assertRaises(ValidationError):
            with self.cr.savepoint():
                event_type.write({"active": False})
                order.action_inspection_complete()
        order.invalidate_recordset()
        self.assertEqual(order.inspection_state, "pending")
        self.assertFalse(order.operation_ids.filtered(lambda item: item.operation_code == "inspection"))
        self.assertFalse(self._events().filtered(lambda event: event.business_record_id == order.id))
