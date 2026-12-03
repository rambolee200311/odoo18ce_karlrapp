import logging
import time
import uuid

from odoo import SUPERUSER_ID, api, models, _
from odoo.exceptions import AccessDenied, AccessError, UserError, ValidationError

from ..errors import ApiCoreError


_logger = logging.getLogger(__name__)


class ApiCorePipeline(models.AbstractModel):
    """集中编排入站/出站通用组件，Controller 和业务模块只提供适配 Handler。"""

    _name = "wd.api.core.pipeline"
    _description = "API Core Inbound and Outbound Pipeline"

    @api.model
    def execute_inbound(self, auth_context, payload, idempotency_key, handler, request_context=None,
                        business_key=False, action=False, idempotency_scope=None):
        """认证上下文已建立后，依序执行限流、字段校验、幂等、业务 Handler 和日志。

        handler 签名为 ``handler(execution_env, payload, context)``，必须通过传入的
        Execution User Environment 操作业务 ORM；Core 不查询 Master Data/WMS 模型。
        返回值是给 HTTP Controller 使用的标准结果 envelope，不规定业务 Payload 字段。
        """
        started = time.monotonic()
        request_id = uuid.uuid4().hex
        context = dict(request_context or {})
        endpoint = api_user = False
        try:
            endpoint, api_user, execution_user, authorized_scope_ids = self._resolve_inbound_identity(auth_context)
            endpoint_code = endpoint.code
            # 先计量已认证 Endpoint 的调用，再执行业务字段校验，避免非法报文绕过限流。
            rate = self.env["wd.api.core.rate.limiter"].sudo().reserve(api_user.id, endpoint_code)
            if not rate["allowed"]:
                raise self.env["wd.api.core.error"].sudo().make_error("RATE01")

            with self.env.cr.savepoint():
                self.env["wd.api.core.validator"].sudo().validate_payload(
                    endpoint_code, payload, direction="request",
                )
                execution_env = api.Environment(
                    self.env.cr, execution_user.id, dict(self.env.context), su=execution_user.id == SUPERUSER_ID,
                )
                handler_context = {
                    "request_id": request_id,
                    "api_user_id": api_user.id,
                    "execution_user_id": execution_user.id,
                    "endpoint_id": endpoint.id,
                    "scope_ids": authorized_scope_ids,
                }

                def run_handler():
                    """将业务异常转换为统一错误，确保幂等占位与业务写入一起回滚。"""
                    try:
                        response_payload = handler(execution_env, payload, handler_context)
                        self.env["wd.api.core.validator"].sudo().validate_payload(
                            endpoint_code, response_payload, direction="response",
                        )
                        return response_payload
                    except ApiCoreError:
                        raise
                    except (AccessDenied, AccessError) as exception:
                        raise self.env["wd.api.core.error"].sudo().make_error(
                            "AUTH02", details="%s: %s" % (type(exception).__name__, exception),
                        ) from exception
                    except UserError as exception:
                        raise self.env["wd.api.core.error"].sudo().make_error(
                            "BUS01", details="%s: %s" % (type(exception).__name__, exception),
                        ) from exception

                result = self.env["wd.api.core.idempotency"].sudo().execute_inbound(
                    endpoint_code=endpoint_code,
                    idempotency_key=idempotency_key,
                    payload=payload,
                    operation=run_handler,
                    api_user_id=api_user.id,
                    execution_user_id=execution_user.id,
                    business_key=business_key,
                    action=action,
                    idempotency_scope={
                        "authorization_scope_ids": authorized_scope_ids,
                        # Core 不查询业务模型；业务模块传入经归属校验的标准业务范围标识。
                        "business_scope": idempotency_scope,
                    },
                )
                body = {
                    "request_id": request_id,
                    "data": result["response"],
                    "replayed": result["replayed"],
                }
                self.env["wd.api.core.api.log"].sudo()._record_exchange(self._log_values(
                    request_id, "inbound", "success", endpoint, api_user, execution_user,
                    payload, body, context, business_key, action, started,
                ))
            return {"http_status": 200, "body": body, "idempotency": result}
        except ApiCoreError as error:
            return self._inbound_error(
                error, request_id, endpoint, api_user, context, payload, business_key, action, started,
            )
        except (AccessDenied, AccessError) as exception:
            error = self.env["wd.api.core.error"].sudo().make_error(
                "AUTH02", details="%s: %s" % (type(exception).__name__, exception),
            )
            return self._inbound_error(
                error, request_id, endpoint, api_user, context, payload, business_key, action, started,
            )
        except ValidationError as exception:
            # 静态规则、Loader 或限流配置无效时失败关闭，不将内部配置细节回传。
            error = self.env["wd.api.core.error"].sudo().make_error(
                "CFG01", details="%s: %s" % (type(exception).__name__, exception),
            )
            return self._inbound_error(
                error, request_id, endpoint, api_user, context, payload, business_key, action, started,
            )
        except Exception as exception:
            _logger.exception("Unexpected API Core inbound pipeline failure endpoint=%s", getattr(endpoint, "code", ""))
            error = self.env["wd.api.core.error"].sudo().safe_system_error(exception)
            return self._inbound_error(
                error, request_id, endpoint, api_user, context, payload, business_key, action, started,
            )

    @api.model
    def _resolve_inbound_identity(self, auth_context):
        """验证 Token Controller 产生的认证上下文及当前用户/Endpoint 运行状态。"""
        if not isinstance(auth_context, dict):
            raise self.env["wd.api.core.error"].sudo().make_error("AUTH01")
        user_model = self.env["wd.api.core.api.user"].sudo()
        endpoint_model = self.env["wd.api.core.endpoint"].sudo()
        api_user = user_model.browse(auth_context.get("api_user_id", 0)).exists()
        execution_user = self.env["res.users"].sudo().browse(auth_context.get("execution_user_id", 0)).exists()
        endpoint = endpoint_model.browse(auth_context.get("endpoint_id", 0)).exists()
        if not api_user or not execution_user or not endpoint or not api_user.active or not execution_user.active:
            raise self.env["wd.api.core.error"].sudo().make_error("AUTH01")
        if (
            api_user.execution_user_id != execution_user
            or endpoint not in api_user.endpoint_ids
            or not endpoint.active
            or not endpoint.protocol_available
            or endpoint.direction != "inbound"
        ):
            raise self.env["wd.api.core.error"].sudo().make_error("AUTH02")
        requested_scope_ids = set(auth_context.get("scope_ids") or [])
        matched_scope_ids = set()
        if endpoint.requires_scope:
            allowed_scope_ids = set(api_user.scope_ids.filtered(
                lambda scope: scope.active and scope.scope_type == endpoint.scope_type,
            ).ids)
            matched_scope_ids = requested_scope_ids.intersection(allowed_scope_ids)
            if not matched_scope_ids:
                raise self.env["wd.api.core.error"].sudo().make_error("AUTH02")
        # 仅使用已通过 API User 授权匹配的范围；无范围要求的 Endpoint 不采信外部上下文附带值。
        return endpoint, api_user, execution_user, sorted(matched_scope_ids)

    @api.model
    def _inbound_error(self, error, request_id, endpoint, api_user, context, payload, business_key, action, started):
        """在业务/幂等 savepoint 回滚后独立提交失败日志，再返回统一安全错误。"""
        execution_user = api_user.execution_user_id if api_user else False
        values = self._log_values(
            request_id, "inbound", "error", endpoint, api_user, execution_user,
            payload, error.to_public_dict(), context, business_key, action, started,
            error=error,
        )
        self._record_committed_log(values)
        return {"http_status": error.http_status, "body": error.to_public_dict(), "error": error}

    @api.model
    def execute_outbound(self, endpoint_code, event_key, payload, sender, request_context=None,
                         api_user_id=False, execution_user_id=False, business_key=False, idempotency_scope=None):
        """校验出站快照、占用共享限流名额，再交给 HTTP Adapter 实际发送一次。"""
        started = time.monotonic()
        request_id = uuid.uuid4().hex
        context = dict(request_context or {})
        endpoint = self.env["wd.api.core.endpoint"].sudo().search([
            ("code", "=", endpoint_code), ("active", "=", True), ("protocol_available", "=", True),
        ], limit=1)
        if not endpoint or endpoint.direction != "outbound":
            error = self.env["wd.api.core.error"].sudo().make_error(
                "AUTH02", details="outbound Endpoint is unavailable or has the wrong direction",
            )
            result = {"sent": False, "state": "blocked", "error": error.to_public_dict()}
            self._record_outbound_log(
                request_id, endpoint_code, event_key, payload, result, context,
                api_user_id, execution_user_id, business_key, started, error,
            )
            return result

        try:
            self.env["wd.api.core.validator"].sudo().validate_payload(
                endpoint_code, payload, direction="response",
            )
            # 若订阅/调用身份存在，则出站也共享该身份在该 Endpoint 的数据库限流窗口。
            if api_user_id:
                rate = self.env["wd.api.core.rate.limiter"].sudo().reserve(api_user_id, endpoint_code)
                if not rate["allowed"]:
                    error = self.env["wd.api.core.error"].sudo().make_error("RATE01")
                    result = {"sent": False, "state": "blocked", "error": error.to_public_dict()}
                    self._record_outbound_log(
                        request_id, endpoint_code, event_key, payload, result, context,
                        api_user_id, execution_user_id, business_key, started, error,
                    )
                    return result
            else:
                rate = None
            result = self.env["wd.api.core.idempotency"].sudo().execute_outbound(
                endpoint_code, event_key, payload, sender,
                api_user_id=api_user_id, execution_user_id=execution_user_id,
                business_key=business_key, idempotency_scope=idempotency_scope,
            )
            error = self._outbound_error(result)
            if error:
                result["error"] = error.to_public_dict()
            self._record_outbound_log(
                request_id, endpoint_code, event_key, payload, result, context,
                api_user_id, execution_user_id, business_key, started, error,
            )
            return result
        except ApiCoreError as error:
            self._record_outbound_log(
                request_id, endpoint_code, event_key, payload, {"sent": False, "state": "blocked"},
                context, api_user_id, execution_user_id, business_key, started, error,
            )
            return {"sent": False, "state": "blocked", "http_status": error.http_status,
                    "error": error.to_public_dict()}
        except ValidationError as exception:
            error = self.env["wd.api.core.error"].sudo().make_error(
                "CFG01", details="%s: %s" % (type(exception).__name__, exception),
            )
            self._record_outbound_log(
                request_id, endpoint_code, event_key, payload, {"sent": False, "state": "blocked"},
                context, api_user_id, execution_user_id, business_key, started, error,
            )
            return {"sent": False, "state": "blocked", "http_status": error.http_status,
                    "error": error.to_public_dict()}
        except Exception as exception:
            _logger.exception("Unexpected API Core outbound pipeline failure endpoint=%s", endpoint_code)
            error = self.env["wd.api.core.error"].sudo().safe_system_error(exception)
            result = {"sent": False, "state": "blocked", "http_status": error.http_status,
                      "error": error.to_public_dict()}
            self._record_outbound_log(
                request_id, endpoint_code, event_key, payload, result,
                context, api_user_id, execution_user_id, business_key, started, error,
            )
            return result

    @api.model
    def _outbound_error(self, result):
        """将幂等结果转换为统一 Error，成功和确定失败不伪造 UNKNOWN。"""
        state = result.get("state")
        if state == "unknown":
            return self.env["wd.api.core.error"].sudo().make_error(
                "IDM02", details=(result.get("result") or {}).get("error_details", ""),
            )
        if state == "payload_changed":
            return self.env["wd.api.core.error"].sudo().make_error(
                "IDM03", details="stable outbound event key was reused with a different payload",
            )
        if state == "processing":
            return self.env["wd.api.core.error"].sudo().make_error(
                "IDM01", details="stable outbound event is currently being sent",
            )
        if state == "succeeded" and not result.get("sent"):
            return self.env["wd.api.core.error"].sudo().make_error(
                "IDM01", details="stable outbound event was already sent successfully",
            )
        if state == "failed" and not result.get("sent"):
            return self.env["wd.api.core.error"].sudo().make_error(
                "IDM01", details="configured policy does not allow retrying the failed event",
            )
        if state == "failed":
            return self.env["wd.api.core.error"].sudo().make_error(
                "SYS01", details=(result.get("result") or {}).get("error_details", ""),
            )
        return False

    @api.model
    def _record_outbound_log(self, request_id, endpoint_code, event_key, payload, result, context,
                             api_user_id, execution_user_id, business_key, started, error):
        """为实际外发尝试及被幂等/限流拦截的调用追加日志，不制造 HTTP 成功记录。"""
        outcome = result.get("state")
        sent = bool(result.get("sent"))
        log_result = "success" if sent and outcome == "succeeded" else (
            "unknown" if sent and outcome == "unknown" else "error" if sent else "blocked"
        )
        attempt_result = result.get("result") or {}
        if error and not sent:
            public_error = error.to_public_dict()
            error_code = error.code
            error_message = error.public_message
            error_details = error.details
        else:
            error_code = attempt_result.get("error_code") or (error.code if error else False)
            error_message = attempt_result.get("error_message") or (error.public_message if error else False)
            error_details = attempt_result.get("error_details") or (error.details if error else False)
            public_error = error.to_public_dict() if error else False
        body = attempt_result.get("response_payload") or attempt_result.get("response") or public_error or result
        values = {
            "request_id": request_id,
            "direction": "outbound",
            "result": log_result,
            "endpoint_id": endpoint.id if (endpoint := self.env["wd.api.core.endpoint"].sudo().search(
                [("code", "=", endpoint_code)], limit=1,
            )) else False,
            "endpoint_code": endpoint_code,
            "event_code": context.get("event_code") or False,
            "api_user_id": api_user_id or False,
            "execution_user_id": execution_user_id or False,
            "business_key": business_key or event_key,
            "business_model": context.get("business_model") or False,
            "business_record_id": context.get("business_record_id") or False,
            "http_method": context.get("http_method") or "POST",
            "request_path": context.get("request_path") or False,
            "http_status": attempt_result.get("http_status") or False,
            "duration_ms": max((time.monotonic() - started) * 1000, 0.0),
            "source_ip": context.get("source_ip") or False,
            "user_agent": context.get("user_agent") or False,
            "request_payload": result.get("snapshot") or payload,
            "response_payload": body,
            "error_code": error_code or False,
            "error_message": error_message or False,
            "error_details": error_details or False,
        }
        self._record_committed_log(values)

    @api.model
    def _log_values(self, request_id, direction, result, endpoint, api_user, execution_user,
                    request_payload, response_payload, request_context, business_key, action,
                    started, error=None):
        """集中构造双身份 API Log，Controller/业务 Handler 不重复拼接通用日志字段。"""
        return {
            "request_id": request_id,
            "direction": direction,
            "result": result,
            "endpoint_id": endpoint.id if endpoint else False,
            "endpoint_code": endpoint.code if endpoint else request_context.get("endpoint_code") or False,
            "event_code": request_context.get("event_code") or False,
            "api_user_id": api_user.id if api_user else False,
            "execution_user_id": execution_user.id if execution_user else False,
            "business_key": business_key or False,
            "action": action or False,
            "business_model": request_context.get("business_model") or False,
            "business_record_id": request_context.get("business_record_id") or False,
            "http_method": request_context.get("http_method") or "POST",
            "request_path": request_context.get("request_path") or False,
            "http_status": error.http_status if error else 200,
            "duration_ms": max((time.monotonic() - started) * 1000, 0.0),
            "source_ip": request_context.get("source_ip") or False,
            "user_agent": request_context.get("user_agent") or False,
            "request_payload": request_payload,
            "response_payload": response_payload,
            "error_code": error.code if error else False,
            "error_message": error.public_message if error else False,
            "error_details": error.details if error else False,
        }

    @api.model
    def _record_committed_log(self, values):
        """独立提交失败/外发日志；日志故障只写服务器日志，不覆盖原始 API 结果。"""
        try:
            return self.env["wd.api.core.api.log"].sudo()._record_exchange_committed(values)
        except Exception:
            _logger.exception("Unable to persist API Core pipeline audit log endpoint=%s", values.get("endpoint_code"))
            return False
