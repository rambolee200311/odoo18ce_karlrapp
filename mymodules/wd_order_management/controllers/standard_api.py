import json
import logging
import time
import uuid

from odoo import http
from odoo.exceptions import AccessDenied
from odoo.http import request

from odoo.addons.wd_api_integration_core.errors import ApiCoreError


_logger = logging.getLogger(__name__)


class WdStandardInboundApiController(http.Controller):
    """把六个标准 HTTP Endpoint 接入 Core 身份认证和统一 Inbound Pipeline。"""

    @http.route("/wd_api/v1/inbound-orders", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def inbound_order(self, **kwargs):
        """接收入库订单请求并交给统一 Pipeline。"""
        return self._dispatch("IN01")

    @http.route("/wd_api/v1/outbound-orders", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def outbound_order(self, **kwargs):
        """接收出库订单请求并交给统一 Pipeline。"""
        return self._dispatch("IN02")

    @http.route("/wd_api/v1/transfer-orders", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def transfer_order(self, **kwargs):
        """接收内部移库请求并交给统一 Pipeline。"""
        return self._dispatch("IN03")

    @http.route("/wd_api/v1/stocktake-orders", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def stocktake_order(self, **kwargs):
        """接收盘点任务请求并交给统一 Pipeline。"""
        return self._dispatch("IN04")

    @http.route("/wd_api/v1/products/upsert", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def product_upsert(self, **kwargs):
        """接收货主产品 Upsert 请求并交给统一 Pipeline。"""
        return self._dispatch("IN05")

    @http.route("/wd_api/v1/inventory/query", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def physical_inventory(self, **kwargs):
        """查询授权项目下已记账的物理库存。"""
        return self._dispatch("IN06")

    def _dispatch(self, endpoint_code):
        """执行 HTTP 认证适配，再调用 Core Pipeline 并返回统一 JSON。"""
        started = time.monotonic()
        request_id = uuid.uuid4().hex
        http_request = request.httprequest
        payload = http_request.get_json(silent=True)
        payload_object = payload if isinstance(payload, dict) else {}
        path = http_request.path
        request_context = {
            "request_id": request_id,
            "request_path": path,
            "http_method": http_request.method,
            "source_ip": http_request.remote_addr,
            "user_agent": http_request.headers.get("User-Agent"),
            "endpoint_code": endpoint_code,
        }
        api_user = execution_user = endpoint = False

        try:
            token_value = self._bearer_value(http_request.headers.get("Authorization"))
            scope_refs = []
            project_code = payload_object.get("project_code")
            if isinstance(project_code, str) and project_code.strip():
                scope_refs.append({"scope_type": "project", "scope_key": project_code})
            auth_context = request.env["wd.api.core.token"].sudo().authenticate(
                token_value, endpoint_code, path, http_request.method, scope_refs=scope_refs,
            )
            api_user = request.env["wd.api.core.api.user"].sudo().browse(auth_context["api_user_id"])
            execution_user = request.env["res.users"].sudo().browse(auth_context["execution_user_id"])
            endpoint = request.env["wd.api.core.endpoint"].sudo().browse(auth_context["endpoint_id"])
        except AccessDenied as exception:
            # Core Token Service 区分凭据失败与 Endpoint/Scope 拒绝；公开消息仍来自 Error JSON。
            code = "AUTH01" if str(exception) == "Authentication failed" else "AUTH02"
            error = request.env["wd.api.core.error"].sudo().make_error(
                code, details="%s: %s" % (type(exception).__name__, exception),
            )
            return self._error_response(
                error, endpoint_code, request_context, payload, started, request_id,
            )
        except Exception as exception:
            _logger.exception("Standard API authentication adapter failed endpoint=%s", endpoint_code)
            error = request.env["wd.api.core.error"].sudo().safe_system_error(exception)
            return self._error_response(
                error, endpoint_code, request_context, payload, started, request_id,
            )

        idempotency_key = False
        if endpoint_code != "IN06":
            idempotency_key = (http_request.headers.get("Idempotency-Key") or "").strip()
            if not idempotency_key:
                error = request.env["wd.api.core.error"].sudo().make_error(
                    "REQ01", fields=["Idempotency-Key"], details="write Endpoint requires an Idempotency-Key header",
                )
                return self._error_response(
                    error, endpoint_code, request_context, payload, started, request_id,
                    api_user=api_user, execution_user=execution_user, endpoint=endpoint,
                )

        business_key = self._business_key(endpoint_code, payload_object)
        action = payload_object.get("action") or ("upsert" if endpoint_code == "IN05" else "query")

        def handler(execution_env, request_payload, handler_context):
            """仅将执行身份和已认证上下文传给 Order Management Service。"""
            return execution_env["wd.order.api.service"].process_endpoint(
                endpoint_code, request_payload, handler_context,
            )

        try:
            result = request.env["wd.api.core.pipeline"].sudo().execute_inbound(
                auth_context=auth_context,
                payload=payload,
                idempotency_key=idempotency_key,
                handler=handler,
                request_context=request_context,
                business_key=business_key,
                action=action,
                idempotency_scope={"request_scope_ids": auth_context.get("scope_ids", [])},
            )
            return self._json_response(result["body"], result["http_status"])
        except Exception as exception:
            # Controller 最外层只兜底 Pipeline 本身意外抛出的异常；常规错误由 Pipeline 记录。
            _logger.exception("Standard API Controller failure endpoint=%s", endpoint_code)
            error = request.env["wd.api.core.error"].sudo().safe_system_error(exception)
            return self._error_response(
                error, endpoint_code, request_context, payload, started, request_id,
                api_user=api_user, execution_user=execution_user, endpoint=endpoint,
            )

    @staticmethod
    def _bearer_value(header_value):
        """只接受标准 Bearer Authorization Header，缺失或格式错误按认证失败处理。"""
        if not isinstance(header_value, str):
            raise AccessDenied("Authentication failed")
        scheme, separator, value = header_value.partition(" ")
        if not separator or scheme.lower() != "bearer" or not value.strip():
            raise AccessDenied("Authentication failed")
        return value.strip()

    @staticmethod
    def _business_key(endpoint_code, payload):
        """为各业务能力生成便于审计的自然键；查询不生成持久化幂等身份。"""
        if endpoint_code == "IN05":
            return "%s:%s" % (payload.get("owner_code", ""), payload.get("product_code", ""))
        if endpoint_code == "IN06":
            return "%s:%s:%s" % (
                payload.get("project_code", ""), payload.get("warehouse_code", ""),
                payload.get("product_code") or "*",
            )
        return payload.get("reference") or False

    def _error_response(self, error, endpoint_code, context, payload, started, request_id,
                        api_user=False, execution_user=False, endpoint=False):
        """为 Pipeline 之前的认证/请求错误记录 Core API Log 并输出统一 Error。"""
        values = {
            **context,
            "request_id": request_id,
            "direction": "inbound",
            "result": "error",
            "endpoint_id": endpoint.id if endpoint else False,
            "endpoint_code": endpoint.code if endpoint else endpoint_code,
            "api_user_id": api_user.id if api_user else False,
            "execution_user_id": execution_user.id if execution_user else False,
            "http_status": error.http_status,
            "duration_ms": max((time.monotonic() - started) * 1000, 0.0),
            "request_payload": payload if isinstance(payload, (dict, list)) else {"body": "invalid JSON omitted"},
            "response_payload": error.to_public_dict(),
            "error_code": error.code,
            "error_message": error.public_message,
            "error_details": error.details,
        }
        try:
            request.env["wd.api.core.api.log"].sudo()._record_exchange_committed(values)
        except Exception:
            _logger.exception("Unable to persist pre-pipeline API error endpoint=%s", endpoint_code)
        return self._json_response(error.to_public_dict(), error.http_status)

    @staticmethod
    def _json_response(body, status):
        """生成 JSON HTTP 响应，不把 Core 内部 ORM 结果带到响应中。"""
        return request.make_response(
            json.dumps(body, ensure_ascii=False, separators=(",", ":")),
            headers=[("Content-Type", "application/json; charset=utf-8")],
            status=status,
        )
