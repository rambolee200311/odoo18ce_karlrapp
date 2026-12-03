import json
import logging
import time
import uuid

from odoo import fields, http
from odoo.exceptions import AccessDenied, ValidationError
from odoo.http import request

from ..errors import ApiCoreError


_logger = logging.getLogger(__name__)


class ApiCoreTokenController(http.Controller):
    """处理外部凭据换取 Token，并将请求纳入 Core API Log。"""

    @http.route(
        "/wd_api/v1/auth/token",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def issue_token(self, **kwargs):
        """验证凭据、记录完整安全化请求结果，并返回配置定义的错误结构。"""
        started_at = time.monotonic()
        request_id = uuid.uuid4().hex
        payload = request.httprequest.get_json(silent=True)
        api_user = execution_user = False
        error = False
        response_body = {}
        status = 200

        try:
            if not isinstance(payload, dict):
                error = request.env["wd.api.core.error"].sudo().make_error(
                    "REQ01", fields=["$"], details="request body must be a JSON object",
                )
                raise error

            request.env["wd.api.core.validator"].sudo().validate_payload(
                "CORE_TOKEN", payload, direction="request",
            )
            access_token, expires_at = request.env["wd.api.core.api.user"].sudo().issue_token(
                payload["api_key"], payload["api_secret"],
            )
            # 仅凭已成功验证并签发的凭据关联日志身份；认证失败不会通过 api_key 猜测用户。
            api_user = request.env["wd.api.core.api.user"].sudo().search(
                [("api_key", "=", payload["api_key"]), ("active", "=", True)], limit=1,
            )
            execution_user = api_user.execution_user_id
            response_body = {
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_at": expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            request.env["wd.api.core.validator"].sudo().validate_required(
                "CORE_TOKEN", response_body, direction="response",
            )
        except ApiCoreError as exception:
            error = exception
            status = exception.http_status
            response_body = exception.to_public_dict()
        except AccessDenied:
            error = request.env["wd.api.core.error"].sudo().make_error("AUTH01")
            status = error.http_status
            response_body = error.to_public_dict()
        except ValidationError as exception:
            # 配置和服务异常不得泄露内部消息；诊断只进入受控日志。
            error = request.env["wd.api.core.error"].sudo().make_error(
                "SYS01", details="ValidationError: %s" % exception,
            )
            status = error.http_status
            response_body = error.to_public_dict()
        except Exception as exception:
            _logger.exception("Unexpected API Core token issuance failure")
            error = request.env["wd.api.core.error"].sudo().safe_system_error(exception)
            status = error.http_status
            response_body = error.to_public_dict()

        response = self._json_response(response_body, status)
        try:
            request.env["wd.api.core.api.log"].sudo()._record_exchange({
                "request_id": request_id,
                "direction": "inbound",
                "result": "success" if status < 400 else "error",
                "endpoint_code": "CORE_TOKEN",
                "http_method": request.httprequest.method,
                "request_path": request.httprequest.path,
                "http_status": status,
                "duration_ms": max((time.monotonic() - started_at) * 1000, 0.0),
                "source_ip": request.httprequest.remote_addr,
                "user_agent": request.httprequest.headers.get("User-Agent"),
                "api_user_id": api_user.id if api_user else False,
                "execution_user_id": execution_user.id if execution_user else False,
                "request_payload": payload if isinstance(payload, dict) else {"body": "invalid JSON omitted"},
                "response_payload": response_body,
                "error_code": error.code if error else False,
                "error_message": error.public_message if error else False,
                "error_details": error.details if error else False,
            })
        except Exception:
            # 审计写入故障不得把原始认证或业务响应改写成另一种结果。
            _logger.exception("Unable to persist API Core token request log")
        return response

    @staticmethod
    def _json_response(payload, status):
        """生成 UTF-8 JSON HTTP 响应。"""
        return request.make_response(
            json.dumps(payload, ensure_ascii=False),
            headers=[("Content-Type", "application/json; charset=utf-8")],
            status=status,
        )
