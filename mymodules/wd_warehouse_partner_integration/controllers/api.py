import json
import logging
import time
import uuid

from odoo import http
from odoo.exceptions import AccessDenied
from odoo.http import request

from ..services.read_service import WarehousePartnerReadService


_logger = logging.getLogger(__name__)
_BASE_PATH = "/wd_api/v1/warehouse-partner"
_READ_ENDPOINTS = {"WH01", "WH02", "WH04"}


class WarehousePartnerApiController(http.Controller):
    """提供已注册 WPI 路由的认证授权验证入口。"""

    @http.route(_BASE_PATH + "/inventory", type="http", auth="public", methods=["GET"], csrf=False, save_session=False)
    def inventory_list(self, **kwargs):
        """通过 Core Pipeline 查询已授权 Project 的实际库存列表。"""
        return self._dispatch("WH01")

    @http.route(_BASE_PATH + "/inventory/item", type="http", auth="public", methods=["GET"], csrf=False, save_session=False)
    def inventory_item(self, **kwargs):
        """通过 Core Pipeline 按精确库存维度查询单项库存。"""
        return self._dispatch("WH02")

    @http.route(_BASE_PATH + "/orders", type="http", auth="public", methods=["GET"], csrf=False, save_session=False)
    def order_list(self, **kwargs):
        """登记并验证 WH03；全量/增量订单同步由后续 CC 实施。"""
        return self._dispatch("WH03")

    @http.route(_BASE_PATH + "/orders/item", type="http", auth="public", methods=["GET"], csrf=False, save_session=False)
    def order_item(self, **kwargs):
        """通过 Core Pipeline 查询一个授权的四类业务订单。"""
        return self._dispatch("WH04")

    @http.route(_BASE_PATH + "/inbound-facts", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def inbound_fact(self, **kwargs):
        """登记并验证 WH05；入库事实处理由后续 CC 实施。"""
        return self._dispatch("WH05")

    @http.route(_BASE_PATH + "/outbound-facts", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def outbound_fact(self, **kwargs):
        """登记并验证 WH06；出库事实处理由后续 CC 实施。"""
        return self._dispatch("WH06")

    @http.route(_BASE_PATH + "/transfer-facts", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def transfer_fact(self, **kwargs):
        """登记并验证 WH07；移库事实处理由后续 CC 实施。"""
        return self._dispatch("WH07")

    @http.route(_BASE_PATH + "/stocktake-facts", type="http", auth="public", methods=["POST"], csrf=False, save_session=False)
    def stocktake_fact(self, **kwargs):
        """登记并验证 WH08；盘点事实处理由后续 CC 实施。"""
        return self._dispatch("WH08")

    def _dispatch(self, endpoint_code):
        """调用 Core 认证和 Inbound Pipeline；仅为 CC-02 已交付查询提供业务响应。"""
        started_at = time.monotonic()
        request_id = uuid.uuid4().hex
        http_request = request.httprequest
        if http_request.method == "GET":
            payload = http_request.args.to_dict(flat=True)
            page_size = payload.get("page_size")
            if isinstance(page_size, str) and page_size.isascii() and page_size.isdigit():
                payload["page_size"] = int(page_size)
        else:
            payload = http_request.get_json(silent=True)
        payload_object = payload if isinstance(payload, dict) else {}
        project_code = payload_object.get("project_code")
        scope_refs = []
        if isinstance(project_code, str) and project_code.strip():
            scope_refs.append({"scope_type": "project", "scope_key": project_code.strip()})

        api_user = execution_user = endpoint = False
        try:
            auth_context = request.env["wd.api.core.token"].sudo().authenticate(
                self._bearer_value(http_request.headers.get("Authorization")),
                endpoint_code,
                http_request.path,
                http_request.method,
                scope_refs=scope_refs,
            )
            api_user = request.env["wd.api.core.api.user"].sudo().browse(auth_context["api_user_id"])
            execution_user = api_user.execution_user_id
            endpoint = request.env["wd.api.core.endpoint"].sudo().browse(auth_context["endpoint_id"])
        except AccessDenied as exception:
            error_code = "AUTH01" if str(exception) == "Authentication failed" else "AUTH02"
            error = request.env["wd.api.core.error"].sudo().make_error(
                error_code, details="%s: %s" % (type(exception).__name__, exception),
            )
            self._record_auth_error(endpoint_code, payload, error, started_at, request_id)
            return self._json_response(error.to_public_dict(), error.http_status)
        except Exception as exception:
            _logger.exception("Warehouse Partner authentication failed endpoint=%s", endpoint_code)
            error = request.env["wd.api.core.error"].sudo().safe_system_error(exception)
            self._record_auth_error(endpoint_code, payload, error, started_at, request_id)
            return self._json_response(error.to_public_dict(), error.http_status)

        if endpoint_code in _READ_ENDPOINTS:
            request_context = {
                "request_id": request_id,
                "request_path": http_request.path,
                "http_method": http_request.method,
                "source_ip": http_request.remote_addr,
                "user_agent": http_request.headers.get("User-Agent"),
                "endpoint_code": endpoint_code,
            }

            def handler(execution_env, request_payload, handler_context):
                """将查询交给以 Core Execution User 运行的 WPI 只读服务。"""
                return WarehousePartnerReadService(execution_env).process(
                    endpoint_code, request_payload, handler_context,
                )

            try:
                result = request.env["wd.api.core.pipeline"].sudo().execute_inbound(
                    auth_context=auth_context,
                    payload=payload,
                    idempotency_key=False,
                    handler=handler,
                    request_context=request_context,
                    business_key=False,
                    action="query",
                    idempotency_scope={"request_scope_ids": auth_context.get("scope_ids", [])},
                )
                return self._json_response(result["body"], result["http_status"])
            except Exception as exception:
                _logger.exception("WPI query pipeline failed endpoint=%s", endpoint_code)
                error = request.env["wd.api.core.error"].sudo().safe_system_error(exception)
                self._record_auth_error(endpoint_code, payload, error, started_at, request_id)
                return self._json_response(error.to_public_dict(), error.http_status)

        response_body = {
            "error": {
                "code": "NOT_IMPLEMENTED",
                "message": "Endpoint authentication is available; business processing is not implemented in the current WPI release.",
                "request_id": request_id,
            },
        }
        self._record_not_implemented(
            endpoint_code, endpoint, api_user, execution_user, payload, response_body,
            started_at, request_id,
        )
        return self._json_response(response_body, 501)

    @staticmethod
    def _bearer_value(header_value):
        """解析标准 Bearer Header；无效凭据交由 Core 认证错误处理。"""
        if not isinstance(header_value, str):
            raise AccessDenied("Authentication failed")
        scheme, separator, value = header_value.partition(" ")
        if not separator or scheme.lower() != "bearer" or not value.strip():
            raise AccessDenied("Authentication failed")
        return value.strip()

    def _record_not_implemented(self, endpoint_code, endpoint, api_user, execution_user,
                                payload, response_body, started_at, request_id):
        """记录尚未实现的 Endpoint 响应，避免把占位响应记为业务成功。"""
        try:
            request.env["wd.api.core.api.log"].sudo()._record_exchange_committed({
                "request_id": request_id,
                "direction": "inbound",
                "result": "error",
                "endpoint_id": endpoint.id,
                "endpoint_code": endpoint_code,
                "api_user_id": api_user.id,
                "execution_user_id": execution_user.id,
                "http_method": request.httprequest.method,
                "request_path": request.httprequest.path,
                "http_status": 501,
                "duration_ms": max((time.monotonic() - started_at) * 1000, 0.0),
                "source_ip": request.httprequest.remote_addr,
                "user_agent": request.httprequest.headers.get("User-Agent"),
                "request_payload": payload if isinstance(payload, dict) else {},
                "response_payload": response_body,
                "error_code": "NOT_IMPLEMENTED",
                "error_message": response_body["error"]["message"],
            })
        except Exception:
            _logger.exception("Unable to record WPI placeholder response endpoint=%s", endpoint_code)

    def _record_auth_error(self, endpoint_code, payload, error, started_at, request_id):
        """通过 Core API Log 记录认证/授权失败，不保留未经验证的身份。"""
        try:
            request.env["wd.api.core.api.log"].sudo()._record_exchange_committed({
                "request_id": request_id,
                "direction": "inbound",
                "result": "error",
                "endpoint_code": endpoint_code,
                "http_method": request.httprequest.method,
                "request_path": request.httprequest.path,
                "http_status": error.http_status,
                "duration_ms": max((time.monotonic() - started_at) * 1000, 0.0),
                "source_ip": request.httprequest.remote_addr,
                "user_agent": request.httprequest.headers.get("User-Agent"),
                "request_payload": payload if isinstance(payload, dict) else {},
                "response_payload": error.to_public_dict(),
                "error_code": error.code,
                "error_message": error.public_message,
                "error_details": error.details,
            })
        except Exception:
            _logger.exception("Unable to record WPI authentication error endpoint=%s", endpoint_code)

    @staticmethod
    def _json_response(body, status):
        """生成明确状态码的 JSON HTTP 响应。"""
        return request.make_response(
            json.dumps(body, ensure_ascii=False, separators=(",", ":")),
            headers=[("Content-Type", "application/json; charset=utf-8")],
            status=status,
        )
