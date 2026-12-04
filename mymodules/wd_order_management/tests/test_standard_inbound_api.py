import json
import uuid

from odoo import api, fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestStandardInboundApis(HttpCase):
    """通过真实 HTTP 路由和执行用户 ORM 验证六个标准入站 API。"""

    @classmethod
    def setUpClass(cls):
        """建立只供本测试类使用的 Core 身份、范围及标准主数据引用。"""
        super().setUpClass()
        cls.env["wd.api.core.configuration"].sudo().synchronize_registry()
        cls.company = cls.env.ref("base.main_company")
        cls.project = cls.env.ref("wd_master_data.demo_project_a")
        cls.owner = cls.env.ref("wd_master_data.demo_owner_a")
        cls.warehouse = cls.env.ref("wd_master_data.demo_warehouse_a")
        cls.inbound_category = cls.env.ref("wd_master_data.demo_inbound_category")
        cls.outbound_category = cls.env.ref("wd_master_data.demo_outbound_category")
        cls.product_mapping = cls.env["wd.master.owner.product"].search([
            ("owner_id", "=", cls.owner.id), ("owner_product_code", "=", "MD-SHARED-001"),
        ], limit=1)
        cls.execution_user = cls.env["res.users"].sudo().create({
            "name": "CC07 Standard API Execution User",
            "login": "cc07-api-%s" % uuid.uuid4().hex[:10],
            "company_id": cls.company.id,
            "company_ids": [(6, 0, [cls.company.id])],
            "groups_id": [(6, 0, [
                cls.env.ref("wd_order_management.group_wd_order_manager").id,
                cls.env.ref("wd_master_data.group_master_data_manager").id,
            ])],
        })
        cls.scope = cls.env["wd.api.core.scope"].sudo().search([
            ("scope_type", "=", "project"), ("scope_key", "=", cls.project.wd_code),
        ], limit=1)
        if not cls.scope:
            cls.scope = cls.env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": cls.project.wd_code,
                "name": "CC07 HTTP Project Scope",
            })
        cls.endpoints = cls.env["wd.api.core.endpoint"].sudo().search([
            ("code", "in", ["IN01", "IN02", "IN03", "IN04", "IN05", "IN06"]),
            ("protocol_available", "=", True),
        ])
        cls.api_user = cls.env["wd.api.core.api.user"].sudo().create({
            "name": "CC07 Standard API HTTP Client",
            "execution_user_id": cls.execution_user.id,
            "endpoint_ids": [(6, 0, cls.endpoints.ids)],
            "scope_ids": [(6, 0, cls.scope.ids)],
        })
        cls.access_token, _expires_at = cls.env["wd.api.core.token"].sudo().issue_for_user(cls.api_user, 3600)
        cls.destination = cls.env["stock.location"].sudo().create({
            "name": "CC07 API Shelf %s" % uuid.uuid4().hex[:6],
            "location_id": cls.warehouse.lot_stock_id.id,
            "usage": "internal",
            "company_id": cls.company.id,
        })

    def _post(self, path, payload, idempotency_key=None, token=None):
        """通过真实 Odoo HTTP 路由发送 JSON，并按需传入幂等键。"""
        headers = {
            "Authorization": "Bearer %s" % (token or self.access_token),
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return self.url_open(path, data=json.dumps(payload), headers=headers)

    def _order_payload(self, reference, kind, action="create", **overrides):
        """构造使用同一 Project/Owner/Warehouse/Product 的标准订单报文。"""
        payload = {
            "action": action,
            "reference": reference,
            "project_code": self.project.wd_code,
            "owner_code": self.owner.wd_owner_code,
            "warehouse_code": self.warehouse.code,
            "order_date": fields.Date.to_string(fields.Date.today()),
            "details": [{"product_code": self.product_mapping.owner_product_code, "quantity": 2}],
        }
        if kind == "inbound":
            payload["receipt_category_code"] = self.inbound_category.code
        elif kind == "outbound":
            payload["delivery_category_code"] = self.outbound_category.code
        elif kind == "transfer":
            payload["details"][0].update({
                "source_location": self.warehouse.lot_stock_id.complete_name,
                "destination_location": self.destination.complete_name,
            })
        elif kind == "stocktake":
            payload["details"][0] = {
                "product_code": self.product_mapping.owner_product_code,
                "counted_quantity": 0,
                "location": self.warehouse.lot_stock_id.complete_name,
            }
        payload.update(overrides)
        return payload

    def _request_id(self, response):
        """断言 HTTP 成功后提取统一响应 envelope 中的业务结果。"""
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body.get("request_id"), body)
        self.assertIsInstance(body.get("data"), dict, body)
        return body

    def test_six_standard_endpoints_execute_through_http_and_execution_user(self):
        """验证六个入口、订单 CRUD、产品 Upsert 与实际库存查询的持久化行为。"""
        suffix = uuid.uuid4().hex[:10]
        runtime_registry = self.env["wd.api.core.configuration"].sudo().get_runtime_config()
        self.assertEqual(
            {item["code"] for item in runtime_registry["endpoints"] if item["code"].startswith("IN")},
            {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06"},
        )
        field_rules = self.env["wd.api.core.configuration"].sudo().get_component_config("field_rules")
        self.assertEqual(
            {code for code in field_rules["endpoints"] if code.startswith("IN")},
            {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06"},
        )
        idempotency_rules = self.env["wd.api.core.configuration"].sudo().get_component_config("idempotency_rules")
        self.assertEqual(
            {code for code in idempotency_rules["endpoints"] if code.startswith("IN")},
            {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06"},
        )
        self.assertEqual(idempotency_rules["endpoints"]["IN06"]["inbound"]["mode"], "repeatable")
        physical_domain = [
            ("product_id", "=", self.product_mapping.product_id.id),
            ("owner_id", "=", self.owner.id),
            ("location_id", "child_of", self.warehouse.view_location_id.id),
            ("location_id.usage", "=", "internal"),
        ]
        physical_before = sum(self.env["stock.quant"].sudo().search(physical_domain).mapped("quantity"))
        inbound_reference = "CC07-IN-%s" % suffix
        idempotency_key = "cc07-in-create-%s" % suffix
        inbound_payload = self._order_payload(inbound_reference, "inbound")

        first = self._request_id(self._post(
            "/wd_api/v1/inbound-orders", inbound_payload, idempotency_key=idempotency_key,
        ))
        order = self.env["wd.order.inbound"].with_user(self.execution_user).search(
            [("reference", "=", inbound_reference)], limit=1,
        )
        self.assertTrue(order)
        self.assertEqual(order.create_uid, self.execution_user)
        self.assertEqual(order.state, "draft")
        self.assertEqual(order.inbound_line_ids.product_id, self.product_mapping.product_id)
        self.assertEqual(order.inbound_line_ids.quantity, 2)
        self.assertFalse(self.env["stock.picking"].sudo().search_count([("origin", "=", inbound_reference)]))

        repeated = self._request_id(self._post(
            "/wd_api/v1/inbound-orders", inbound_payload, idempotency_key=idempotency_key,
        ))
        self.assertTrue(repeated["replayed"])
        self.assertEqual(repeated["data"], first["data"])
        self.assertEqual(self.env["wd.order.inbound"].with_user(self.execution_user).search_count([
            ("reference", "=", inbound_reference),
        ]), 1)

        edited_payload = self._order_payload(inbound_reference, "inbound", action="update")
        edited_payload["details"][0]["quantity"] = 3
        self._request_id(self._post(
            "/wd_api/v1/inbound-orders", edited_payload, idempotency_key="cc07-in-edit-%s" % suffix,
        ))
        order.invalidate_recordset()
        self.assertEqual(order.inbound_line_ids.quantity, 3)
        cancelled_payload = {
            key: value for key, value in edited_payload.items()
            if key not in {"details", "receipt_category_code"}
        }
        cancelled_payload["action"] = "cancel"
        cancelled = self._request_id(self._post(
            "/wd_api/v1/inbound-orders", cancelled_payload,
            idempotency_key="cc07-in-cancel-%s" % suffix,
        ))
        order.invalidate_recordset()
        self.assertEqual(cancelled["data"]["state"], "cancelled")
        self.assertEqual(order.state, "cancelled")
        self.assertEqual(order.operation_ids[-1].user_id, self.execution_user)
        self.assertFalse(self.env["stock.picking"].sudo().search_count([("origin", "=", inbound_reference)]))

        outbound_reference = "CC07-OUT-%s" % suffix
        outbound = self._request_id(self._post(
            "/wd_api/v1/outbound-orders", self._order_payload(outbound_reference, "outbound"),
            idempotency_key="cc07-out-%s" % suffix,
        ))
        outbound_order = self.env["wd.order.outbound"].with_user(self.execution_user).search(
            [("reference", "=", outbound_reference)], limit=1,
        )
        self.assertEqual(outbound["data"]["state"], "draft")
        self.assertTrue(outbound_order)
        self.assertEqual(outbound_order.create_uid, self.execution_user)
        self.assertEqual(outbound_order.outbound_line_ids.quantity, 2)
        self.assertFalse(self.env["stock.picking"].sudo().search_count([("origin", "=", outbound_reference)]))
        outbound_update = self._order_payload(outbound_reference, "outbound", action="update")
        outbound_update["details"][0]["quantity"] = 4
        self._request_id(self._post(
            "/wd_api/v1/outbound-orders", outbound_update,
            idempotency_key="cc07-out-update-%s" % suffix,
        ))
        outbound_order.invalidate_recordset()
        self.assertEqual(outbound_order.outbound_line_ids.quantity, 4)
        outbound_cancel = {key: value for key, value in outbound_update.items()
                           if key not in {"details", "delivery_category_code"}}
        outbound_cancel["action"] = "cancel"
        self.assertEqual(self._request_id(self._post(
            "/wd_api/v1/outbound-orders", outbound_cancel,
            idempotency_key="cc07-out-cancel-%s" % suffix,
        ))["data"]["state"], "cancelled")
        outbound_order.invalidate_recordset()
        self.assertEqual(outbound_order.state, "cancelled")
        self.assertEqual(outbound_order.operation_ids[-1].user_id, self.execution_user)

        transfer_reference = "CC07-TR-%s" % suffix
        transfer = self._request_id(self._post(
            "/wd_api/v1/transfer-orders", self._order_payload(transfer_reference, "transfer"),
            idempotency_key="cc07-tr-%s" % suffix,
        ))
        transfer_order = self.env["wd.order.transfer"].with_user(self.execution_user).search(
            [("reference", "=", transfer_reference)], limit=1,
        )
        self.assertEqual(transfer["data"]["state"], "draft")
        self.assertEqual(transfer_order.transfer_line_ids.source_location_id, self.warehouse.lot_stock_id)
        self.assertEqual(transfer_order.transfer_line_ids.destination_location_id, self.destination)
        self.assertFalse(transfer_order.picking_id)
        transfer_update = self._order_payload(transfer_reference, "transfer", action="update")
        transfer_update["details"][0]["quantity"] = 5
        self._request_id(self._post(
            "/wd_api/v1/transfer-orders", transfer_update,
            idempotency_key="cc07-tr-update-%s" % suffix,
        ))
        transfer_order.invalidate_recordset()
        self.assertEqual(transfer_order.transfer_line_ids.quantity, 5)
        transfer_cancel = {key: value for key, value in transfer_update.items() if key != "details"}
        transfer_cancel["action"] = "cancel"
        self.assertEqual(self._request_id(self._post(
            "/wd_api/v1/transfer-orders", transfer_cancel,
            idempotency_key="cc07-tr-cancel-%s" % suffix,
        ))["data"]["state"], "cancelled")
        transfer_order.invalidate_recordset()
        self.assertEqual(transfer_order.state, "cancelled")
        self.assertEqual(transfer_order.operation_ids[-1].user_id, self.execution_user)

        stocktake_reference = "CC07-ST-%s" % suffix
        stocktake = self._request_id(self._post(
            "/wd_api/v1/stocktake-orders", self._order_payload(stocktake_reference, "stocktake"),
            idempotency_key="cc07-st-%s" % suffix,
        ))
        stocktake_order = self.env["wd.order.stocktake"].with_user(self.execution_user).search(
            [("reference", "=", stocktake_reference)], limit=1,
        )
        self.assertEqual(stocktake["data"]["state"], "draft")
        self.assertEqual(stocktake_order.count_line_ids.counted_quantity, 0)
        self.assertFalse(stocktake_order.operation_ids)
        self.assertFalse(self.env["stock.picking"].sudo().search_count([("origin", "=", stocktake_reference)]))
        stocktake_update = self._order_payload(stocktake_reference, "stocktake", action="update")
        stocktake_update["details"][0]["counted_quantity"] = 2
        self._request_id(self._post(
            "/wd_api/v1/stocktake-orders", stocktake_update,
            idempotency_key="cc07-st-update-%s" % suffix,
        ))
        stocktake_order.invalidate_recordset()
        self.assertEqual(stocktake_order.count_line_ids.counted_quantity, 2)
        stocktake_cancel = {key: value for key, value in stocktake_update.items() if key != "details"}
        stocktake_cancel["action"] = "cancel"
        self.assertEqual(self._request_id(self._post(
            "/wd_api/v1/stocktake-orders", stocktake_cancel,
            idempotency_key="cc07-st-cancel-%s" % suffix,
        ))["data"]["state"], "cancelled")
        stocktake_order.invalidate_recordset()
        self.assertEqual(stocktake_order.state, "cancelled")
        self.assertEqual(stocktake_order.operation_ids[-1].user_id, self.execution_user)
        self.assertEqual(
            sum(self.env["stock.quant"].sudo().search(physical_domain).mapped("quantity")),
            physical_before,
        )

        product_code = "CC07-PROD-%s" % suffix
        product_payload = {
            "project_code": self.project.wd_code,
            "owner_code": self.owner.wd_owner_code,
            "product_code": product_code,
            "product_name": "CC07 API Product",
            "uom_name": self.product_mapping.product_id.uom_id.name,
            "tracking": "serial",
        }
        created_product = self._request_id(self._post(
            "/wd_api/v1/products/upsert", product_payload,
            idempotency_key="cc07-product-create-%s" % suffix,
        ))
        self.assertEqual(created_product["data"]["operation"], "created")
        mapping = self.env["wd.master.owner.product"].with_user(self.execution_user).search([
            ("owner_id", "=", self.owner.id), ("owner_product_code", "=", product_code),
        ], limit=1)
        self.assertTrue(mapping)
        self.assertEqual(mapping.product_id.tracking, "serial")
        self.assertEqual(mapping.create_uid, self.execution_user)

        product_payload["product_name"] = "CC07 API Product Updated"
        updated_product = self._request_id(self._post(
            "/wd_api/v1/products/upsert", product_payload,
            idempotency_key="cc07-product-update-%s" % suffix,
        ))
        mapping.invalidate_recordset()
        self.assertEqual(updated_product["data"]["operation"], "updated")
        self.assertEqual(mapping.owner_product_name, product_payload["product_name"])
        self.assertEqual(self.env["wd.master.owner.product"].with_user(self.execution_user).search_count([
            ("owner_id", "=", self.owner.id), ("owner_product_code", "=", product_code),
        ]), 1)
        product = self.product_mapping.product_id

        # 使用该 HTTP 创建的入库单执行真实业务/原生 Picking，给 IN06 提供已记账库存。
        stock_order_payload = self._order_payload("CC07-STOCK-%s" % suffix, "inbound")
        stock_order_payload["details"][0]["quantity"] = 4
        self._request_id(self._post(
            "/wd_api/v1/inbound-orders", stock_order_payload,
            idempotency_key="cc07-stock-in-%s" % suffix,
        ))
        stock_order = self.env["wd.order.inbound"].with_user(self.execution_user).search([
            ("reference", "=", stock_order_payload["reference"]),
        ], limit=1)
        stock_order.action_confirm()
        stock_order.action_inspection_complete()
        stock_order.action_create_receipt()
        picking = stock_order.picking_id
        move = picking.move_ids.filtered(lambda item: item.product_id == product)[:1]
        move_lines = move.move_line_ids
        if move_lines:
            move_lines[:1].write({
                "quantity": 4,
                "owner_id": self.owner.id,
                "picked": True,
            })
        else:
            self.env["stock.move.line"].with_user(self.execution_user).create({
                "picking_id": picking.id,
                "move_id": move.id,
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "quantity": 4,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "owner_id": self.owner.id,
                "picked": True,
            })
        picking.move_ids.picked = True
        picking.button_validate()
        stock_order.action_putaway_complete()
        self.assertEqual(picking.state, "done")

        reservation_payload = self._order_payload("CC07-RESERVE-%s" % suffix, "outbound")
        reservation_payload["details"][0]["quantity"] = 2
        self._request_id(self._post(
            "/wd_api/v1/outbound-orders", reservation_payload,
            idempotency_key="cc07-reserve-%s" % suffix,
        ))
        reservation_order = self.env["wd.order.outbound"].with_user(self.execution_user).search([
            ("reference", "=", reservation_payload["reference"]),
        ], limit=1)
        reservation_order.action_confirm()
        reservation_order.action_create_delivery()
        stock_quants = self.env["stock.quant"].with_user(self.execution_user).search([
            ("product_id", "=", product.id), ("owner_id", "=", self.owner.id),
            ("location_id", "child_of", self.warehouse.view_location_id.id),
            ("location_id.usage", "=", "internal"),
        ])
        self.assertEqual(sum(stock_quants.mapped("quantity")), 4)
        self.assertGreater(sum(stock_quants.mapped("reserved_quantity")), 0)

        query_path = "/wd_api/v1/inventory/query"
        query_payload = {
            "project_code": self.project.wd_code,
            "owner_code": self.owner.wd_owner_code,
            "warehouse_code": self.warehouse.code,
            "product_code": self.product_mapping.owner_product_code,
        }
        idem_before = self.env["wd.api.core.idempotency.record"].sudo().search_count([
            ("endpoint_code", "=", "IN06"),
        ])
        inventory = self._request_id(self._post(query_path, query_payload))
        self.assertEqual(sum(item["quantity"] for item in inventory["data"]["items"]), physical_before + 4)
        self.assertTrue(inventory["data"]["items"])
        self.assertTrue(all("available_quantity" not in item for item in inventory["data"]["items"]))
        # 再次读取应重新访问 Quant，而不是返回持久化幂等快照。
        second_inventory = self._request_id(self._post(query_path, query_payload))
        self.assertEqual(second_inventory["data"], inventory["data"])
        self.assertEqual(self.env["wd.api.core.idempotency.record"].sudo().search_count([
            ("endpoint_code", "=", "IN06"),
        ]), idem_before)

        logs = self.env["wd.api.core.api.log"].sudo().search([
            ("request_path", "in", [
                "/wd_api/v1/inbound-orders", "/wd_api/v1/outbound-orders",
                "/wd_api/v1/transfer-orders", "/wd_api/v1/stocktake-orders",
                "/wd_api/v1/products/upsert", query_path,
            ]),
            ("api_user_id", "=", self.api_user.id),
        ])
        self.assertTrue(logs)
        self.assertTrue(all(log.execution_user_id == self.execution_user for log in logs))

    def test_scope_and_validation_failures_leave_no_business_order(self):
        """通过 HTTP 验证错误作用域和嵌套类型错误均在业务持久化前拒绝。"""
        suffix = uuid.uuid4().hex[:10]
        bad_scope_payload = self._order_payload("CC07-SCOPE-%s" % suffix, "inbound")
        bad_scope_payload["warehouse_code"] = self.env.ref("wd_master_data.demo_warehouse_b").code
        response = self._post(
            "/wd_api/v1/inbound-orders", bad_scope_payload,
            idempotency_key="cc07-scope-%s" % suffix,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "BUS01")
        self.assertFalse(self.env["wd.order.inbound"].sudo().search_count([
            ("reference", "=", bad_scope_payload["reference"]),
        ]))

        bad_type_payload = self._order_payload("CC07-TYPE-%s" % suffix, "outbound")
        bad_type_payload["details"][0]["quantity"] = "not-a-decimal"
        response = self._post(
            "/wd_api/v1/outbound-orders", bad_type_payload,
            idempotency_key="cc07-type-%s" % suffix,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "TYP01")
        self.assertFalse(self.env["wd.order.outbound"].sudo().search_count([
            ("reference", "=", bad_type_payload["reference"]),
        ]))

        missing_details = self._order_payload("CC07-MISSING-%s" % suffix, "inbound")
        missing_details.pop("details")
        response = self._post(
            "/wd_api/v1/inbound-orders", missing_details,
            idempotency_key="cc07-missing-%s" % suffix,
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "REQ01")
        self.assertFalse(self.env["wd.order.inbound"].sudo().search_count([
            ("reference", "=", missing_details["reference"]),
        ]))

    def test_inventory_query_does_not_require_a_persistent_idempotency_key(self):
        """只读 IN06 在真实 HTTP 入口不要求 Idempotency-Key 且只写 API Log。"""
        response = self._post("/wd_api/v1/inventory/query", {
            "project_code": self.project.wd_code,
            "owner_code": self.owner.wd_owner_code,
            "warehouse_code": self.warehouse.code,
        })
        body = self._request_id(response)
        self.assertEqual(body["data"]["project_code"], self.project.wd_code)
        self.assertEqual(body["data"]["owner_code"], self.owner.wd_owner_code)
        self.assertEqual(body["data"]["warehouse_code"], self.warehouse.code)
