"""WPI 只读查询适配层。"""

import base64
import hashlib
import hmac
import json
from datetime import timezone

from odoo import fields
from odoo.addons.wd_api_integration_core.errors import ApiCoreError
from odoo.exceptions import AccessError, UserError
from odoo.tools import config


_QUERY_FIELDS = {
    "WH01": {"project_code", "product_code", "location", "lot_name", "package_code", "page_size", "cursor"},
    "WH02": {"project_code", "product_code", "location", "lot_name", "package_code"},
    "WH04": {"project_code", "order_type", "reference"},
}
_ORDER_MODELS = {
    "inbound": ("wd.order.inbound", "inbound_line_ids"),
    "outbound": ("wd.order.outbound", "outbound_line_ids"),
    "transfer": ("wd.order.transfer", "transfer_line_ids"),
    "stocktake": ("wd.order.stocktake", "count_line_ids"),
}


class WarehousePartnerReadService:
    """在 Core Execution User 环境中执行只读库存及订单查询。"""

    def __init__(self, env):
        """保存 Core 创建的 Execution User 环境，不提升业务 ORM 权限。"""
        self.env = env

    def process(self, endpoint_code, payload, context):
        """分派已完成 Core 校验的查询请求并返回 Endpoint 业务数据。"""
        self._reject_unknown_fields(endpoint_code, payload)
        if endpoint_code == "WH01":
            return self._inventory_list(payload, context)
        if endpoint_code == "WH02":
            return self._inventory_item(payload, context)
        if endpoint_code == "WH04":
            return self._order_item(payload, context)
        raise self._error("CFG01", "No WPI read handler is registered for %s" % endpoint_code)

    def _reject_unknown_fields(self, endpoint_code, payload):
        """字段规则校验器只校验已声明字段；此处拒绝协议未定义的查询参数。"""
        unexpected = sorted(set(payload or {}) - _QUERY_FIELDS.get(endpoint_code, set()))
        if unexpected:
            raise self._error("TYP01", "Unsupported query fields: %s" % ", ".join(unexpected), fields=unexpected)

    def _project_scope(self, payload, context):
        """从已授权 Project 解析唯一 Owner/Warehouse，并复用订单服务的主数据校验。"""
        project_code = payload.get("project_code")
        if not isinstance(project_code, str) or not project_code:
            raise self._error("REQ01", "project_code is required", fields=["project_code"])
        project_service = self.env["wd.order.api.service"]
        project_model = self.env["project.project"]
        projects = project_model.search([("wd_code", "=", project_code)], limit=2)
        if len(projects) != 1 or not projects.wd_owner_id or not projects.wd_warehouse_id:
            raise self._error("BUS01", "The authorized Project has no unique Owner/Warehouse mapping.")
        project = projects
        try:
            return project_service._resolve_project_scope({
                "project_code": project_code,
                "owner_code": project.wd_owner_id.wd_owner_code,
                "warehouse_code": project.wd_warehouse_id.code,
            }, context)
        except AccessError:
            raise
        except ApiCoreError:
            raise
        except UserError as exception:
            raise self._error("BUS01", str(exception)) from exception

    def _query_inventory(self, payload, context):
        """调用 Order Management 的现有 Owner+Warehouse Quant 查询，不写库存数据。"""
        project, owner, warehouse = self._project_scope(payload, context)
        query_payload = {
            "project_code": project.wd_code,
            "owner_code": owner.wd_owner_code,
            "warehouse_code": warehouse.code,
        }
        if payload.get("product_code"):
            query_payload["product_code"] = payload["product_code"]
        try:
            inventory = self.env["wd.order.api.service"]._query_physical_inventory(
                query_payload, context,
            )
        except AccessError:
            raise
        except ApiCoreError:
            raise
        except UserError as exception:
            raise self._error("BUS01", str(exception)) from exception
        return project, owner, warehouse, inventory["items"]

    def _inventory_list(self, payload, context):
        """过滤并以签名 Keyset Cursor 稳定分页，静态数据集不重复也不遗漏。"""
        project, owner, warehouse, items = self._query_inventory(payload, context)
        filters = {
            name: payload[name]
            for name in ("product_code", "location", "lot_name", "package_code")
            if name in payload
        }
        for name, value in filters.items():
            if not isinstance(value, str) or not value:
                raise self._error("TYP01", "%s must be a non-empty string" % name, fields=[name])
        if "location" in filters:
            items = [item for item in items if item["location_name"] == filters["location"]]
        if "lot_name" in filters:
            items = [item for item in items if item["lot_name"] == filters["lot_name"]]
        if "package_code" in filters:
            items = [item for item in items if item["package_code"] == filters["package_code"]]

        page_size = payload.get("page_size", 100)
        if not isinstance(page_size, int) or isinstance(page_size, bool) or not 1 <= page_size <= 500:
            raise self._error("TYP01", "page_size must be an integer between 1 and 500", fields=["page_size"])
        items = sorted(items, key=self._inventory_key)
        start = 0
        cursor = payload.get("cursor")
        if cursor:
            after = self._decode_cursor(cursor, payload, context, filters, page_size)
            start = next((index for index, item in enumerate(items) if self._inventory_key(item) > after), len(items))

        page = items[start:start + page_size]
        has_more = start + len(page) < len(items)
        next_cursor = None
        if has_more and page:
            next_cursor = self._encode_cursor(
                page[-1], payload, context, filters, page_size,
            )
        return {
            "project_code": project.wd_code,
            "owner_code": owner.wd_owner_code,
            "warehouse_code": warehouse.code,
            "items": page,
            "next_cursor": next_cursor,
        }

    def _inventory_item(self, payload, context):
        """严格比较产品、内部库位、Lot 和 Package；省略维度只匹配 null。"""
        project, owner, warehouse, items = self._query_inventory(payload, context)
        for name in ("product_code", "location"):
            value = payload.get(name)
            if not isinstance(value, str) or not value:
                raise self._error("TYP01", "%s must be a non-empty string" % name, fields=[name])
        for name in ("lot_name", "package_code"):
            if name in payload and (not isinstance(payload[name], str) or not payload[name]):
                raise self._error("TYP01", "%s must be a non-empty string" % name, fields=[name])

        expected_lot = payload.get("lot_name")
        expected_package = payload.get("package_code")
        matches = [item for item in items if (
            item["product_code"] == payload["product_code"]
            and item["location_name"] == payload["location"]
            and item["lot_name"] == expected_lot
            and item["package_code"] == expected_package
        )]
        if len(matches) > 1:
            raise self._error("BUS01", "The requested inventory dimensions are not unique.")
        return {
            "project_code": project.wd_code,
            "owner_code": owner.wd_owner_code,
            "warehouse_code": warehouse.code,
            "item": matches[0] if matches else None,
        }

    def _order_item(self, payload, context):
        """按类型读取单个授权订单，并委托共享序列化函数生成可复用快照。"""
        project, owner, warehouse = self._project_scope(payload, context)
        order_type = payload.get("order_type")
        if order_type not in _ORDER_MODELS:
            raise self._error("TYP01", "order_type is unsupported", fields=["order_type"])
        reference = payload.get("reference")
        if not isinstance(reference, str) or not reference:
            raise self._error("TYP01", "reference must be a non-empty string", fields=["reference"])
        model_name, _line_field = _ORDER_MODELS[order_type]
        order = self.env[model_name].search([
            ("reference", "=", reference),
            ("project_id", "=", project.id),
            ("owner_id", "=", owner.id),
            ("warehouse_id", "=", warehouse.id),
            ("company_id", "=", project.company_id.id),
        ], limit=2)
        if len(order) != 1:
            # 同一错误响应覆盖不存在与不在授权 Project 内的记录，避免枚举其他对象。
            raise self._error("BUS01", "No order matches the authorized Project and supplied reference.")
        return {"order": self.serialize_order(order, order_type)}

    def serialize_order(self, order, order_type=None):
        """序列化单笔订单；WH03 后续列表可复用此方法保持两种读取口径一致。"""
        order.ensure_one()
        order_type = order_type or self._order_type(order)
        _model_name, line_field = _ORDER_MODELS[order_type]
        lines = order[line_field].sorted(lambda line: (line.sequence, line.id))
        planned_lines = []
        for line in lines:
            is_stocktake = order_type == "stocktake"
            planned_lines.append({
                "product_code": order._wd_owner_product_code(line.product_id),
                "product_name": line.product_id.display_name,
                # 盘点模型只存实盘结果，没有计划量；不把实盘值伪装成订单计划量。
                "planned_quantity": None if is_stocktake else line.quantity,
                "uom_name": line.product_uom_id.name,
            })
        operations = order.operation_ids.filtered(
            lambda operation: operation.operation_code != "cancelled",
        ).sorted(lambda operation: (operation.operation_time, operation.id))
        return {
            "order_type": order_type,
            "reference": order.reference,
            "order_number": order.name,
            "project_code": order.project_id.wd_code,
            "owner_code": order.owner_id.wd_owner_code,
            "warehouse_code": order.warehouse_id.code,
            "order_date": fields.Date.to_string(order.order_date),
            "state": order.state,
            "remark": order.remark or None,
            "planned_lines": planned_lines,
            "operations": [self._serialize_operation(order, operation) for operation in operations],
        }

    def _serialize_operation(self, order, operation):
        """读取已落地 Operation 的可证实人员、时间及原生实际明细。"""
        external_operator = getattr(operation, "operator_code", False) or None
        return {
            "operation_code": operation.operation_code,
            "operation_time": self._utc_string(operation.operation_time),
            "operator_code": external_operator,
            "details": self._operation_details(order, operation),
        }

    def _operation_details(self, order, operation):
        """从原生 Move Line 或 Stocktake Line 取实际结果，不回填订单计划量。"""
        if operation.order_type == "stocktake" and operation.operation_code == "stocktake_complete":
            details = []
            for line in order.count_line_ids.sorted(lambda item: (item.sequence, item.id)):
                details.append({
                    "product_code": order._wd_owner_product_code(line.product_id),
                    "quantity": None,
                    "uom_name": line.product_uom_id.name,
                    "lot_name": line.lot_id.name or None,
                    "package_code": line.package_id.name or None,
                    "source_location": None,
                    "destination_location": None,
                    "counted_quantity": line.counted_quantity,
                    "location": line.location_id.complete_name,
                })
            return details

        picking = operation.picking_id
        if not picking:
            # 现有验货/查验操作只记录节点及时间，不持有可公开的实际明细快照。
            return []
        details = []
        for line in picking.move_line_ids.sorted("id"):
            if not line.quantity:
                continue
            details.append({
                "product_code": order._wd_owner_product_code(line.product_id),
                "quantity": line.quantity,
                "uom_name": line.product_uom_id.name,
                "lot_name": line.lot_id.name or None,
                "package_code": (line.result_package_id or line.package_id).name or None,
                "source_location": line.location_id.complete_name,
                "destination_location": line.location_dest_id.complete_name,
                "counted_quantity": None,
                "location": None,
            })
        return details

    @staticmethod
    def _order_type(order):
        """按已注册四类订单模型返回外部契约类型。"""
        return {
            "wd.order.inbound": "inbound",
            "wd.order.outbound": "outbound",
            "wd.order.transfer": "transfer",
            "wd.order.stocktake": "stocktake",
        }[order._name]

    @staticmethod
    def _inventory_key(item):
        """使用契约规定的产品、库位、Package、Lot 次序生成唯一稳定键。"""
        return (
            item["product_code"], item["location_name"],
            item["package_code"] or "", item["lot_name"] or "",
        )

    def _encode_cursor(self, item, payload, context, filters, page_size):
        """签名 WH01 游标并绑定身份、Project、过滤条件及页大小。"""
        body = {
            "v": 1,
            "api_user_id": context["api_user_id"],
            "project_code": payload["project_code"],
            "filters": filters,
            "page_size": page_size,
            "after": list(self._inventory_key(item)),
        }
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(self._cursor_key(), raw, hashlib.sha256).digest()
        return "%s.%s" % (self._b64encode(raw), self._b64encode(signature))

    def _decode_cursor(self, cursor, payload, context, filters, page_size):
        """校验游标签名与查询绑定；损坏或跨查询复用按 Core BUS01 拒绝。"""
        try:
            encoded_body, encoded_signature = cursor.split(".", 1)
            raw = self._b64decode(encoded_body)
            signature = self._b64decode(encoded_signature)
            expected = hmac.new(self._cursor_key(), raw, hashlib.sha256).digest()
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("cursor payload is not an object")
            if not hmac.compare_digest(signature, expected):
                raise ValueError("invalid signature")
            expected_binding = {
                "v": 1,
                "api_user_id": context["api_user_id"],
                "project_code": payload["project_code"],
                "filters": filters,
                "page_size": page_size,
            }
            if any(body.get(key) != value for key, value in expected_binding.items()):
                raise ValueError("cursor query binding differs")
            after = body.get("after")
            if not isinstance(after, list) or len(after) != 4 or any(not isinstance(value, str) for value in after):
                raise ValueError("cursor sort key is invalid")
            return tuple(after)
        except (AttributeError, ValueError, TypeError, UnicodeError, json.JSONDecodeError) as exception:
            raise self._error("BUS01", "The WH01 cursor is invalid or does not match this query.") from exception

    def _cursor_key(self):
        """以 Odoo 管理密码配置派生数据库隔离的游标签名密钥。"""
        secret = config.get("admin_passwd")
        if not isinstance(secret, str) or not secret:
            raise self._error("CFG01", "Odoo admin_passwd is required to sign WH01 cursors.")
        return hashlib.sha256((self.env.cr.dbname + "\0" + secret).encode("utf-8")).digest()

    @staticmethod
    def _b64encode(value):
        """生成无填充 URL-safe Base64 文本，保持游标可安全放入 Query。"""
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    @staticmethod
    def _b64decode(value):
        """按 Base64 长度补齐填充并解码游标分段。"""
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    def _utc_string(self, value):
        """将 Odoo UTC Datetime 转成契约所需的 RFC 3339 UTC 字符串。"""
        value = fields.Datetime.to_datetime(value)
        if value.tzinfo:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _error(self, code, details, **context):
        """通过 Core Error Catalog 生成统一查询错误。"""
        return self.env["wd.api.core.error"].sudo().make_error(code, details=details, **context)
