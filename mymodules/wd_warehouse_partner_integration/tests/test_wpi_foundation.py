import json
import uuid

from odoo.exceptions import AccessDenied, AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged

from ..hooks import post_init_hook


_ENDPOINTS = {
    "WH01": ("GET", "/wd_api/v1/warehouse-partner/inventory"),
    "WH02": ("GET", "/wd_api/v1/warehouse-partner/inventory/item"),
    "WH03": ("GET", "/wd_api/v1/warehouse-partner/orders"),
    "WH04": ("GET", "/wd_api/v1/warehouse-partner/orders/item"),
    "WH05": ("POST", "/wd_api/v1/warehouse-partner/inbound-facts"),
    "WH06": ("POST", "/wd_api/v1/warehouse-partner/outbound-facts"),
    "WH07": ("POST", "/wd_api/v1/warehouse-partner/transfer-facts"),
    "WH08": ("POST", "/wd_api/v1/warehouse-partner/stocktake-facts"),
}


@tagged("post_install", "-at_install")
class TestWpiFoundation(HttpCase):
    """通过 Odoo ORM 和真实 HTTP 路由验证 CC-01 身份及授权基础。"""

    @classmethod
    def setUpClass(cls):
        """准备 Core Scope、Endpoint、执行用户和不同类型的 API User。"""
        super().setUpClass()
        cls.env["wd.api.core.configuration"].sudo().synchronize_registry()
        cls.project = cls.env.ref("wd_master_data.demo_project_a")
        cls.second_project = cls.env.ref("wd_master_data.demo_project_b")
        cls.execution_user = cls.env.ref("base.user_admin")
        cls.scope = cls.env["wd.api.core.scope"].sudo().search([
            ("scope_type", "=", "project"), ("scope_key", "=", cls.project.wd_code),
        ], limit=1)
        if not cls.scope:
            cls.scope = cls.env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": cls.project.wd_code,
                "name": "WPI CC-01 project scope",
            })
        cls.second_scope = cls.env["wd.api.core.scope"].sudo().search([
            ("scope_type", "=", "project"), ("scope_key", "=", cls.second_project.wd_code),
        ], limit=1)
        if not cls.second_scope:
            cls.second_scope = cls.env["wd.api.core.scope"].sudo().create({
                "scope_type": "project", "scope_key": cls.second_project.wd_code,
                "name": "WPI CC-01 second project scope",
            })
        cls.partner_endpoints = cls.env["wd.api.core.endpoint"].sudo().search([
            ("code", "in", list(_ENDPOINTS)), ("protocol_available", "=", True),
        ])
        if set(cls.partner_endpoints.mapped("code")) != set(_ENDPOINTS):
            raise AssertionError("WH01–WH08 Endpoint Registry is incomplete")
        cls.partner, cls.partner_token = cls._make_api_user(
            "warehouse_partner", cls.partner_endpoints | cls._inbound_endpoints(), cls.scope | cls.second_scope,
        )
        cls.customer, cls.customer_token = cls._make_api_user(
            "customer", cls.partner_endpoints | cls._inbound_endpoints(), cls.scope,
        )
        cls.generic, cls.generic_token = cls._make_api_user(
            False, cls.env["wd.api.core.endpoint"].sudo().search([("code", "=", "WEBHOOK_DELIVERY")]),
            cls.env["wd.api.core.scope"],
        )

    @classmethod
    def _inbound_endpoints(cls):
        """返回已注册 Customer IN01–IN06 Endpoint。"""
        return cls.env["wd.api.core.endpoint"].sudo().search([
            ("code", "in", ["IN01", "IN02", "IN03", "IN04", "IN05", "IN06"]),
            ("protocol_available", "=", True),
        ])

    @classmethod
    def _make_api_user(cls, business_type, endpoints, scopes):
        """创建本测试 API User 并签发短期 Token。"""
        values = {
            "name": "WPI CC-01 %s %s" % (business_type or "generic", uuid.uuid4().hex[:8]),
            "execution_user_id": cls.execution_user.id,
            "endpoint_ids": [(6, 0, endpoints.ids)],
            "scope_ids": [(6, 0, scopes.ids)],
        }
        if business_type:
            values["business_type"] = business_type
        api_user = cls.env["wd.api.core.api.user"].sudo().create(values)
        access_token, _expires_at = cls.env["wd.api.core.token"].sudo().issue_for_user(api_user, 3600)
        return api_user, access_token

    def _request_endpoint(self, code, token, project_code=None):
        """通过 HTTP 调用一个已注册 Endpoint，不提交业务处理字段。"""
        method, path = _ENDPOINTS[code]
        headers = {"Authorization": "Bearer %s" % token}
        if method == "GET":
            query = "?project_code=%s" % project_code if project_code else ""
            return self.url_open(path + query, headers=headers)
        headers["Content-Type"] = "application/json"
        payload = {"project_code": project_code} if project_code else {}
        return self.url_open(path, data=json.dumps(payload), headers=headers)

    def test_registry_contains_all_eight_http_contract_endpoints_without_new_events(self):
        """断言八个路由方法/路径与冻结契约一致，WPI 不注册合作仓 Webhook Event。"""
        runtime = self.env["wd.api.core.configuration"].sudo().get_runtime_config()
        endpoints = {item["code"]: item for item in runtime["endpoints"] if item["code"].startswith("WH")}
        self.assertEqual(set(endpoints), set(_ENDPOINTS))
        for code, (method, path) in _ENDPOINTS.items():
            self.assertEqual(endpoints[code]["http_method"], method)
            self.assertEqual(endpoints[code]["route_path"], path)
            self.assertEqual(endpoints[code]["scope_type"], "project")
            self.assertTrue(endpoints[code]["requires_scope"])
        wpi_event_codes = [
            event["event_code"] for event in runtime["event_types"]
            if event["event_code"].startswith("warehouse_partner.")
        ]
        self.assertEqual(wpi_event_codes, [])

    def test_all_partner_routes_authenticate_then_return_explicit_not_implemented(self):
        """真实调用八个 HTTP 路由，授权成功只返回 501 且不生成业务副作用。"""
        before_orders = sum(self.env[model].sudo().search_count([]) for model in (
            "wd.order.inbound", "wd.order.outbound", "wd.order.transfer", "wd.order.stocktake",
        ))
        before_pickings = self.env["stock.picking"].sudo().search_count([])
        before_quants = self.env["stock.quant"].sudo().search_count([])
        before_events = self.env["wd.api.core.webhook.event"].sudo().search_count([])
        for code in _ENDPOINTS:
            response = self._request_endpoint(code, self.partner_token, self.project.wd_code)
            self.assertEqual(response.status_code, 501, "%s: %s" % (code, response.text))
            self.assertEqual(response.json()["error"]["code"], "NOT_IMPLEMENTED")
            self.assertIn("not implemented in WPI-CC-01", response.json()["error"]["message"])
            self.assertNotIn("data", response.json())
        after_orders = sum(self.env[model].sudo().search_count([]) for model in (
            "wd.order.inbound", "wd.order.outbound", "wd.order.transfer", "wd.order.stocktake",
        ))
        self.assertEqual(after_orders, before_orders)
        self.assertEqual(self.env["stock.picking"].sudo().search_count([]), before_pickings)
        self.assertEqual(self.env["stock.quant"].sudo().search_count([]), before_quants)
        self.assertEqual(self.env["wd.api.core.webhook.event"].sudo().search_count([]), before_events)
        logs = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "in", list(_ENDPOINTS)),
            ("api_user_id", "=", self.partner.id),
            ("error_code", "=", "NOT_IMPLEMENTED"),
        ])
        self.assertEqual(set(logs.mapped("endpoint_code")), set(_ENDPOINTS))
        self.assertGreaterEqual(len(logs), 8)
        self.assertEqual(set(logs.mapped("result")), {"error"})
        self.assertEqual(set(logs.mapped("http_status")), {501})

    def test_partner_scope_reuse_supports_multiple_projects(self):
        """使用同一 Core API User/Token 对第二个已授权 Project 完成 Scope 匹配。"""
        response = self._request_endpoint("WH01", self.partner_token, self.second_project.wd_code)
        self.assertEqual(response.status_code, 501, response.text)
        self.assertEqual(response.json()["error"]["code"], "NOT_IMPLEMENTED")

    def test_customer_project_scope_is_single_but_partner_can_have_multiple(self):
        """拒绝 Customer 多 Project Scope 配置且阻断遗留多 Scope Customer 请求。"""
        self.assertEqual(set(self.partner.scope_ids.ids), set((self.scope | self.second_scope).ids))
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self.customer.write({"scope_ids": [(6, 0, (self.scope | self.second_scope).ids)]})
        self.assertEqual(self.customer.scope_ids, self.scope)

        # 升级迁移必须保留历史关联；若遗留配置违反新边界，认证时拒绝继续访问。
        inbound = self._inbound_endpoints()
        legacy = self.env["wd.api.core.api.user"].sudo().create({
            "name": "WPI CC-01 legacy multi-scope Customer %s" % uuid.uuid4().hex[:8],
            "execution_user_id": self.execution_user.id,
            "endpoint_ids": [(6, 0, inbound.ids)],
            "scope_ids": [(6, 0, (self.scope | self.second_scope).ids)],
        })
        raw_token, _expires_at = self.env["wd.api.core.token"].sudo().issue_for_user(legacy, 3600)
        post_init_hook(self.env)
        legacy.invalidate_recordset()
        self.assertEqual(legacy.business_type, "customer")
        self.assertEqual(set(legacy.scope_ids.ids), set((self.scope | self.second_scope).ids))
        endpoint = inbound.filtered(lambda item: item.code == "IN01")
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].sudo().authenticate(
                raw_token, endpoint.code, endpoint.route_path, endpoint.http_method,
                scope_refs=[{"scope_type": "project", "scope_key": self.project.wd_code}],
            )

    def test_revoked_partner_project_scope_is_rejected_immediately(self):
        """撤销已用 Project Scope 后，紧接的真实 HTTP 请求立即被 Core 拒绝。"""
        before = self._request_endpoint("WH01", self.partner_token, self.project.wd_code)
        self.assertEqual(before.status_code, 501, before.text)
        try:
            self.scope.sudo().write({"active": False})
            denied = self._request_endpoint("WH01", self.partner_token, self.project.wd_code)
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(denied.json()["error"]["code"], "AUTH02")
        finally:
            self.scope.sudo().write({"active": True})
        restored = self._request_endpoint("WH01", self.partner_token, self.project.wd_code)
        self.assertEqual(restored.status_code, 501, restored.text)

    def test_execution_user_acl_and_company_record_rule_are_applied(self):
        """WPI 复用 Core Execution User；订单 ACL 生效且公司 Record Rule 隔离数据。"""
        company_a = self.env.ref("base.main_company")
        company_b = self.env["res.company"].sudo().create({
            "name": "WPI CC-01 Rule Company %s" % uuid.uuid4().hex[:6],
        })
        warehouse_b = self.env["stock.warehouse"].sudo().create({
            "name": "WPI CC-01 Rule Warehouse",
            "code": "W%04d" % (uuid.uuid4().int % 10000),
            "company_id": company_b.id,
        })
        project_b = self.env["project.project"].sudo().create({
            "name": "WPI CC-01 Rule Project",
            "company_id": company_b.id,
            "wd_code": "WPI-RULE-%s" % uuid.uuid4().hex[:8],
            "wd_customer_id": self.env.ref("wd_master_data.demo_customer_a").id,
            "wd_owner_id": self.env.ref("wd_master_data.demo_owner_a").id,
            "wd_warehouse_id": warehouse_b.id,
        })
        category_b = self.env["wd.master.document.category"].sudo().create({
            "name": "WPI CC-01 Rule Receipt",
            "code": "WPI-R-%s" % uuid.uuid4().hex[:8],
            "direction": "inbound",
            "company_id": company_b.id,
        })
        order_a = self.env["wd.order.inbound"].sudo().create({
            "reference": "WPI-RULE-A-%s" % uuid.uuid4().hex[:8],
            "company_id": company_a.id,
            "project_id": self.project.id,
            "warehouse_id": self.project.wd_warehouse_id.id,
            "receipt_category_id": self.env.ref("wd_master_data.demo_inbound_category").id,
        })
        order_b = self.env["wd.order.inbound"].sudo().create({
            "reference": "WPI-RULE-B-%s" % uuid.uuid4().hex[:8],
            "company_id": company_b.id,
            "project_id": project_b.id,
            "warehouse_id": warehouse_b.id,
            "receipt_category_id": category_b.id,
        })
        execution_user = self.env["res.users"].sudo().create({
            "name": "WPI CC-01 Restricted Execution User",
            "login": "wpi-rule-%s" % uuid.uuid4().hex[:10],
            "company_id": company_a.id,
            "company_ids": [(6, 0, [company_a.id])],
            "groups_id": [(6, 0, [self.env.ref("wd_order_management.group_wd_order_user").id])],
        })
        api_user = self.env["wd.api.core.api.user"].sudo().create({
            "name": "WPI CC-01 Restricted Execution API User",
            "execution_user_id": execution_user.id,
            "business_type": "warehouse_partner",
        })
        execution_model = api_user._model_as_execution_user("wd.order.inbound")
        self.assertEqual(execution_model.env.uid, execution_user.id)
        self.assertFalse(execution_model.env.su)
        self.assertTrue(execution_model.has_access("read"))
        visible_order_ids = set(execution_model.search([("id", "in", [order_a.id, order_b.id])]).ids)
        self.assertEqual(visible_order_ids, {order_a.id})

    def test_project_owner_warehouse_mismatch_is_rejected_by_shared_order_service(self):
        """现有订单服务拒绝授权 Project 与 Owner、Warehouse 或订单归属不一致。"""
        project_a = self.project
        project_b = self.second_project
        owner_a = self.env.ref("wd_master_data.demo_owner_a")
        owner_b = self.env.ref("wd_master_data.demo_owner_b")
        warehouse_a = self.env.ref("wd_master_data.demo_warehouse_a")
        warehouse_b = self.env.ref("wd_master_data.demo_warehouse_b")
        service = self.env["wd.order.api.service"]
        context = {"scope_ids": [self.scope.id]}
        with self.assertRaises(UserError):
            service._resolve_project_scope({
                "project_code": project_a.wd_code,
                "owner_code": owner_b.wd_owner_code,
                "warehouse_code": warehouse_a.code,
            }, context)
        with self.assertRaises(UserError):
            service._resolve_project_scope({
                "project_code": project_a.wd_code,
                "owner_code": owner_a.wd_owner_code,
                "warehouse_code": warehouse_b.code,
            }, context)
        order_a = self.env["wd.order.inbound"].sudo().create({
            "reference": "WPI-MAP-%s" % uuid.uuid4().hex[:8],
            "company_id": project_a.company_id.id,
            "project_id": project_a.id,
            "warehouse_id": warehouse_a.id,
            "receipt_category_id": self.env.ref("wd_master_data.demo_inbound_category").id,
        })
        with self.assertRaises(AccessError):
            service._require_scoped_order(
                order_a, project_b, owner_b, warehouse_b, {"reference": order_a.reference},
            )

    def test_test_scope_data_can_be_initialized_cleaned_and_reinitialized(self):
        """测试 Scope/User 初始化、显式清理及再次初始化后配置一致且无残留。"""
        scope_key = "WPI-REPEAT-%s" % uuid.uuid4().hex[:10]
        scope_model = self.env["wd.api.core.scope"].sudo()
        user_model = self.env["wd.api.core.api.user"].sudo()

        def initialize_fixture():
            scope = scope_model.create({
                "name": "WPI CC-01 repeatable fixture",
                "scope_type": "project",
                "scope_key": scope_key,
            })
            user = user_model.create({
                "name": "WPI CC-01 repeatable user",
                "execution_user_id": self.execution_user.id,
                "business_type": "warehouse_partner",
                "endpoint_ids": [(6, 0, self.partner_endpoints.ids)],
                "scope_ids": [(6, 0, scope.ids)],
            })
            return scope, user

        first_scope, first_user = initialize_fixture()
        expected = (first_scope.scope_type, first_scope.scope_key, first_user.business_type,
                    set(first_user.endpoint_ids.ids), set(first_user.scope_ids.ids))
        first_user.unlink()
        first_scope.unlink()
        self.assertFalse(scope_model.search([("scope_key", "=", scope_key)]))
        self.assertFalse(user_model.search([("name", "=", "WPI CC-01 repeatable user")]))

        second_scope, second_user = initialize_fixture()
        actual = (second_scope.scope_type, second_scope.scope_key, second_user.business_type,
                  set(second_user.endpoint_ids.ids), set(second_user.scope_ids.ids))
        self.assertEqual(actual[:3], expected[:3])
        self.assertEqual(actual[3], expected[3])
        self.assertEqual(actual[4], {second_scope.id})
        second_user.unlink()
        second_scope.unlink()
        self.assertFalse(scope_model.search([("scope_key", "=", scope_key)]))

    def test_endpoint_authentication_rejects_wrong_identity_and_scope(self):
        """无 Token、Customer 身份和未授权 Project 均按 Core 认证/授权错误拒绝。"""
        no_token = self._request_endpoint("WH01", "", self.project.wd_code)
        self.assertEqual(no_token.status_code, 401)
        self.assertEqual(no_token.json()["error"]["code"], "AUTH01")
        wrong_type = self._request_endpoint("WH01", self.customer_token, self.project.wd_code)
        self.assertEqual(wrong_type.status_code, 403)
        self.assertEqual(wrong_type.json()["error"]["code"], "AUTH02")

        no_scope_user, no_scope_token = self._make_api_user(
            "warehouse_partner", self.partner_endpoints, self.env["wd.api.core.scope"],
        )
        self.assertTrue(no_scope_user)
        denied_scope = self._request_endpoint("WH01", no_scope_token, self.project.wd_code)
        self.assertEqual(denied_scope.status_code, 403)
        self.assertEqual(denied_scope.json()["error"]["code"], "AUTH02")
        auth_logs = self.env["wd.api.core.api.log"].sudo().search([
            ("endpoint_code", "=", "WH01"),
            ("error_code", "in", ["AUTH01", "AUTH02"]),
        ], order="id desc", limit=3)
        self.assertEqual(set(auth_logs.mapped("error_code")), {"AUTH01", "AUTH02"})
        self.assertEqual(set(auth_logs.mapped("result")), {"error"})

    def test_partner_cannot_call_customer_endpoints_but_generic_endpoint_remains_usable(self):
        """验证 WPI 两类 Endpoint 互斥，同时 Core 通用 Endpoint 不被角色扩展限制。"""
        inbound = self._inbound_endpoints().filtered(lambda endpoint: endpoint.code == "IN01")
        customer_context = self.env["wd.api.core.token"].sudo().authenticate(
            self.customer_token, "IN01", inbound.route_path, inbound.http_method,
            scope_refs=[{"scope_type": "project", "scope_key": self.project.wd_code}],
        )
        self.assertEqual(customer_context["api_user_id"], self.customer.id)
        with self.assertRaises(AccessDenied):
            self.env["wd.api.core.token"].sudo().authenticate(
                self.partner_token, "IN01", inbound.route_path, inbound.http_method,
                scope_refs=[{"scope_type": "project", "scope_key": self.project.wd_code}],
            )
        generic_endpoint = self.env["wd.api.core.endpoint"].sudo().search([
            ("code", "=", "WEBHOOK_DELIVERY"), ("protocol_available", "=", True),
        ], limit=1)
        self.assertTrue(generic_endpoint)
        context = self.env["wd.api.core.token"].sudo().authenticate(
            self.generic_token, generic_endpoint.code, generic_endpoint.route_path,
            generic_endpoint.http_method,
        )
        self.assertEqual(context["api_user_id"], self.generic.id)

    def test_customer_user_upgrade_classification_preserves_credentials_and_authorization(self):
        """模拟旧 Customer User 升级，断言除业务类型外认证授权配置逐项保持。"""
        inbound = self._inbound_endpoints()
        legacy = self.env["wd.api.core.api.user"].sudo().create({
            "name": "WPI CC-01 legacy Customer %s" % uuid.uuid4().hex[:8],
            "execution_user_id": self.execution_user.id,
            "api_key": "legacy-key-%s" % uuid.uuid4().hex,
            "secret_digest": "preserved-secret-digest",
            "endpoint_ids": [(6, 0, inbound.ids)],
            "scope_ids": [(6, 0, self.scope.ids)],
        })
        token, _expires_at = self.env["wd.api.core.token"].sudo().issue_for_user(legacy, 3600)
        before = {
            "api_key": legacy.api_key,
            "secret_digest": legacy.secret_digest,
            "token_ids": set(legacy.token_ids.ids),
            "token_digest": legacy.token_ids.token_digest,
            "endpoint_ids": set(legacy.endpoint_ids.ids),
            "scope_ids": set(legacy.scope_ids.ids),
            "execution_user_id": legacy.execution_user_id.id,
            "active": legacy.active,
        }
        post_init_hook(self.env)
        legacy.invalidate_recordset()
        self.assertEqual(legacy.business_type, "customer")
        self.assertEqual(legacy.api_key, before["api_key"])
        self.assertEqual(legacy.secret_digest, before["secret_digest"])
        self.assertEqual(set(legacy.token_ids.ids), before["token_ids"])
        self.assertEqual(legacy.token_ids.token_digest, before["token_digest"])
        self.assertEqual(set(legacy.endpoint_ids.ids), before["endpoint_ids"])
        self.assertEqual(set(legacy.scope_ids.ids), before["scope_ids"])
        self.assertEqual(legacy.execution_user_id.id, before["execution_user_id"])
        self.assertEqual(legacy.active, before["active"])
        self.assertTrue(token)

        generic_before = {
            "endpoint_ids": set(self.generic.endpoint_ids.ids),
            "scope_ids": set(self.generic.scope_ids.ids),
            "execution_user_id": self.generic.execution_user_id.id,
        }
        post_init_hook(self.env)
        self.generic.invalidate_recordset()
        self.assertFalse(self.generic.business_type)
        self.assertEqual(set(self.generic.endpoint_ids.ids), generic_before["endpoint_ids"])
        self.assertEqual(set(self.generic.scope_ids.ids), generic_before["scope_ids"])
        self.assertEqual(self.generic.execution_user_id.id, generic_before["execution_user_id"])

    def test_business_type_rejects_unknown_values_but_allows_generic_empty_value(self):
        """校验两个 WPI 角色和空值合法，未知标签由模型验证拒绝。"""
        self.assertEqual(self.partner.business_type, "warehouse_partner")
        self.assertEqual(self.customer.business_type, "customer")
        self.assertFalse(self.generic.business_type)
        with self.assertRaises(ValueError):
            self.partner.write({"business_type": "other_business"})
