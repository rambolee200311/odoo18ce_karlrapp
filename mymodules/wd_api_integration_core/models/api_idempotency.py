import hashlib
import json
import logging
import math
import time
import uuid
from decimal import Decimal, InvalidOperation

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import config
from psycopg2 import IntegrityError

from ..errors import safe_text
from .api_utils import environment_on_registry_cursor


_logger = logging.getLogger(__name__)


class OutboundAttemptError(Exception):
    """让发送适配器明确区分确定失败与可能已到达远端的结果未知。"""

    def __init__(self, outcome, message, details=""):
        """outcome 只能为 failed 或 unknown；details 仅供内部审计使用。"""
        if outcome not in {"failed", "unknown"}:
            raise ValueError("Outbound outcome must be failed or unknown")
        self.outcome = outcome
        self.message = safe_text(message)
        self.details = safe_text(details or message)
        super().__init__(self.message)


def _normalize_json(value, path=(), unordered_paths=()):
    """规范化 JSON 数值并按配置排序无业务顺序的数组，不修改原始报文。"""
    if isinstance(value, dict):
        return {key: _normalize_json(item, path + (str(key),), unordered_paths) for key, item in value.items()}
    if isinstance(value, list):
        items = [_normalize_json(item, path, unordered_paths) for item in value]
        if ".".join(path) in unordered_paths:
            items.sort(key=lambda item: json.dumps(
                item, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            ))
        return items
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite numbers are not valid JSON values")
        normalized = value.normalize()
        return int(normalized) if normalized == normalized.to_integral_value() else float(normalized)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite numbers are not valid JSON values")
        try:
            normalized = Decimal(str(value)).normalize()
        except (InvalidOperation, ValueError):
            return value
        return int(normalized) if normalized == normalized.to_integral_value() else float(normalized)
    raise TypeError("Payload contains a non-JSON value: %s" % type(value).__name__)


def _canonical_json(value, unordered_paths=()):
    """返回稳定的 JSON 表达，排除对象键顺序和序列化空格的影响。"""
    normalized = _normalize_json(value, unordered_paths=tuple(unordered_paths or ()))
    return json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _fingerprint(value, unordered_paths=()):
    """计算规范化 Payload 的 SHA-256 指纹。"""
    return hashlib.sha256(_canonical_json(value, unordered_paths).encode("utf-8")).hexdigest()


def _normalize_key_scope(scope):
    """将调用方已验证的业务授权范围转为稳定、顺序无关的 JSON 值。"""
    if scope is None or scope is False:
        return []
    if isinstance(scope, (set, tuple, list)):
        normalized_items = [_normalize_json(item) for item in scope]
        return sorted(normalized_items, key=lambda item: _canonical_json(item))
    if isinstance(scope, dict):
        return {
            str(key): _normalize_key_scope(value) if isinstance(value, (set, tuple, list)) else _normalize_json(value)
            for key, value in sorted(scope.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(scope, (str, int)) and not isinstance(scope, bool):
        return scope
    raise TypeError("Idempotency scope must contain JSON-safe scope identifiers")


def _key_digest(endpoint_code, direction, key, api_user_id=False, scope=None):
    """按 Endpoint、方向、外部身份、业务范围和稳定键隔离幂等记录。"""
    raw_key = str(key or "").strip()
    if not raw_key:
        raise ValueError("A stable idempotency key is required")
    identity = {
        "endpoint": endpoint_code,
        "direction": direction,
        "api_user_id": int(api_user_id) if api_user_id else None,
        "scope": _normalize_key_scope(scope),
        "stable_key": raw_key,
    }
    return hashlib.sha256(_canonical_json(identity).encode("utf-8")).hexdigest()


class ApiCoreIdempotencyRecord(models.Model):
    """保存入站事务型幂等结果及出站稳定事件的最近协调状态。"""

    _name = "wd.api.core.idempotency.record"
    _description = "API Core Idempotency Record"
    _order = "write_date desc, id desc"

    endpoint_code = fields.Char(string="Endpoint Code", required=True, index=True, readonly=True)
    direction = fields.Selection([("inbound", "入站"), ("outbound", "出站")], required=True, index=True, readonly=True)
    idempotency_key = fields.Char(string="稳定键摘要", required=True, size=64, index=True, readonly=True)
    business_key = fields.Char(string="业务键", index=True, readonly=True)
    action = fields.Char(string="动作", index=True, readonly=True)
    api_user_id = fields.Many2one("wd.api.core.api.user", string="API User", ondelete="set null", index=True, readonly=True)
    execution_user_id = fields.Many2one("res.users", string="Execution User", ondelete="set null", index=True, readonly=True)
    request_fingerprint = fields.Char(string="Payload 指纹", size=64, index=True, readonly=True)
    request_snapshot = fields.Text(string="固定请求快照", groups="base.group_no_one", readonly=True, copy=False)
    response_json = fields.Text(string="处理结果", groups="base.group_no_one", readonly=True, copy=False)
    state = fields.Selection(
        [("processing", "处理中"), ("succeeded", "成功"), ("failed", "失败"), ("unknown", "结果未知")],
        string="状态", required=True, index=True, readonly=True,
    )
    attempt_count = fields.Integer(string="发送尝试次数", default=0, readonly=True)
    active_claim_id = fields.Char(string="当前占位", size=36, readonly=True, copy=False)
    started_at = fields.Datetime(string="开始时间", readonly=True, index=True)
    completed_at = fields.Datetime(string="完成时间", readonly=True, index=True)
    error_code = fields.Char(string="错误码", index=True, readonly=True)
    error_message = fields.Text(string="错误信息", readonly=True)
    error_details = fields.Text(string="完整诊断", groups="base.group_no_one", readonly=True)
    resolution = fields.Selection(
        [("retry", "人工核对后允许重试"), ("confirmed", "人工核对后确认已处理")], readonly=True,
    )
    resolved_by_id = fields.Many2one("res.users", string="核对人", readonly=True)
    resolved_at = fields.Datetime(string="核对时间", readonly=True)
    resolution_note = fields.Text(string="核对说明", readonly=True)

    _sql_constraints = [
        (
            "endpoint_direction_key_unique",
            "unique(endpoint_code, direction, idempotency_key)",
            "同一 Endpoint 的稳定操作键只能有一条幂等协调记录。",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """只接受 Core 幂等服务写入，不允许普通 RPC 伪造执行状态。"""
        if not self.env.su or not self.env.context.get("_wd_api_core_idempotency_service"):
            raise AccessError(_("幂等记录只能由 API Core 服务创建。"))
        return super().create(vals_list)

    def write(self, values):
        """保护处理状态、快照与结果，服务端状态机是唯一更新入口。"""
        if not self.env.su or not self.env.context.get("_wd_api_core_idempotency_service"):
            raise AccessError(_("幂等记录只能由 API Core 服务更新。"))
        return super().write(values)

    def unlink(self):
        """保留所有幂等审计记录，不允许 UI/RPC 删除。"""
        if config.get("test_enable") and self.env.su and self.env.context.get("_wd_api_core_test_cleanup"):
            return super().unlink()
        raise AccessError(_("幂等记录为审计数据，不允许删除。"))


class ApiCoreIdempotencyService(models.AbstractModel):
    """提供入站原子事务、出站持久化占位和 UNKNOWN 人工核对能力。"""

    _name = "wd.api.core.idempotency"
    _description = "API Core Idempotency Service"

    @api.model
    def _rules(self, endpoint_code, direction):
        """按 Endpoint 读取静态策略；无规则时只采用 JSON 中明示的默认值。"""
        config = self.env["wd.api.core.configuration"].sudo().get_component_config("idempotency_rules")
        default_rule = config["defaults"][direction]
        endpoint_rule = config["endpoints"].get(endpoint_code, {}).get(direction, {})
        return dict(default_rule, **endpoint_rule)

    @api.model
    def execute_inbound(self, endpoint_code, idempotency_key, payload, operation,
                        api_user_id=False, execution_user_id=False, business_key=False, action=False,
                        idempotency_scope=None):
        """在当前业务事务内占位、执行 Handler 并保存结果，保证失败时全部回滚。

        operation 是内部 Python Handler。返回字典含 state、response、record_id 和 replayed；
        并发唯一键冲突交由 Odoo 请求事务重试，重试后会读取已提交的首个结果。
        """
        rule = self._rules(endpoint_code, "inbound")
        if rule["mode"] == "repeatable":
            return {"state": "succeeded", "response": operation(), "record_id": False, "replayed": False}

        key_digest = _key_digest(
            endpoint_code, "inbound", idempotency_key, api_user_id=api_user_id, scope=idempotency_scope,
        )
        fingerprint = _fingerprint(payload, rule.get("unordered_array_paths", []))
        record_model = self.env["wd.api.core.idempotency.record"].sudo().with_context(
            _wd_api_core_idempotency_service=True,
        )
        domain = [
            ("endpoint_code", "=", endpoint_code),
            ("direction", "=", "inbound"),
            ("idempotency_key", "=", key_digest),
        ]
        try:
            with self.env.cr.savepoint():
                record = record_model.search(domain, limit=1)
                if record:
                    return self._continue_inbound_record(record, fingerprint, rule, operation)
                record = record_model.create({
                    "endpoint_code": endpoint_code,
                    "direction": "inbound",
                    "idempotency_key": key_digest,
                    "business_key": business_key or False,
                    "action": action or False,
                    "api_user_id": api_user_id or False,
                    "execution_user_id": execution_user_id or False,
                    "request_fingerprint": fingerprint,
                    "request_snapshot": _canonical_json(payload, rule.get("unordered_array_paths", [])),
                    "response_json": "null",
                    "state": "processing",
                    "attempt_count": 1,
                    "started_at": fields.Datetime.now(),
                })
                record.flush_recordset()
                response = operation()
                response_json = json.dumps(
                    response, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
                )
                record.write({
                    "state": "succeeded", "response_json": response_json,
                    "completed_at": fields.Datetime.now(),
                })
                record.flush_recordset(["state", "response_json", "completed_at"])
                return {"state": "succeeded", "response": response, "record_id": record.id, "replayed": False}
        except IntegrityError as exception:
            # 并发创建同一幂等键时，唯一约束会等待首个事务提交。失败 savepoint 回滚后，
            # 用新快照读取获胜事务，避免把正常重复请求误报为系统故障。
            constraint = getattr(getattr(exception, "diag", None), "constraint_name", "") or ""
            if not constraint.endswith("endpoint_direction_key_unique"):
                raise
            return self._read_inbound_concurrent_result(
                domain, fingerprint, rule,
            )

    @api.model
    def _continue_inbound_record(self, record, fingerprint, rule, operation):
        """读取已有入站结果或在允许重试时继续当前事务中的 Handler。"""
        if record.request_fingerprint != fingerprint:
            raise self.env["wd.api.core.error"].make_error(
                "IDM03", details="same inbound stable key was reused with a different payload",
            )
        if record.state == "succeeded":
            if rule.get("on_duplicate", "return_previous") == "reject":
                raise self.env["wd.api.core.error"].make_error(
                    "IDM01", details="inbound stable key already succeeded",
                )
            return {
                "state": "succeeded", "response": json.loads(record.response_json or "null"),
                "record_id": record.id, "replayed": True,
            }
        if record.state == "unknown":
            raise self.env["wd.api.core.error"].make_error(
                "IDM02", details="inbound idempotency state is unknown",
            )
        if record.state == "processing":
            raise self.env["wd.api.core.error"].make_error(
                "IDM01", details="inbound stable key is already processing",
            )
        if record.state == "failed" and not rule.get("retry_failed", True):
            raise self.env["wd.api.core.error"].make_error(
                "IDM01", details="inbound failure retry is disabled by configuration",
            )
        record.write({
            "state": "processing", "attempt_count": record.attempt_count + 1,
            "started_at": fields.Datetime.now(), "completed_at": False,
            "error_code": False, "error_message": False, "error_details": False,
        })
        record.flush_recordset()
        response = operation()
        record.write({
            "state": "succeeded",
            "response_json": json.dumps(response, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False),
            "completed_at": fields.Datetime.now(),
        })
        record.flush_recordset(["state", "response_json", "completed_at"])
        return {"state": "succeeded", "response": response, "record_id": record.id, "replayed": False}

    @api.model
    def _read_inbound_concurrent_result(self, domain, fingerprint, rule):
        """用新数据库快照读取并发获胜者，不在旧事务快照中重复执行副作用。"""
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            record = env["wd.api.core.idempotency.record"].sudo().search(domain, limit=1)
            if not record:
                raise self.env["wd.api.core.error"].sudo().make_error(
                    "SYS01", details="idempotency unique conflict without a committed winner",
                )
            state = record.state
            values = {
                "id": record.id,
                "request_fingerprint": record.request_fingerprint,
                "response_json": record.response_json,
                "state": state,
            }
        if values["request_fingerprint"] != fingerprint:
            raise self.env["wd.api.core.error"].sudo().make_error(
                "IDM03", details="concurrent request reused an inbound stable key with a different payload",
            )
        if values["state"] == "succeeded":
            if rule.get("on_duplicate", "return_previous") == "reject":
                raise self.env["wd.api.core.error"].sudo().make_error(
                    "IDM01", details="concurrent inbound stable key already succeeded",
                )
            return {
                "state": "succeeded", "response": json.loads(values["response_json"] or "null"),
                "record_id": values["id"], "replayed": True,
            }
        if values["state"] == "unknown":
            raise self.env["wd.api.core.error"].sudo().make_error(
                "IDM02", details="concurrent inbound idempotency state is unknown",
            )
        if values["state"] == "processing":
            raise self.env["wd.api.core.error"].sudo().make_error(
                "IDM01", details="concurrent inbound stable key is already processing",
            )
        # 当前实现的入站幂等状态与业务事务共同提交；因此提交后的失败记录不应出现。
        raise self.env["wd.api.core.error"].sudo().make_error(
            "SYS01", details="unexpected committed inbound idempotency state: %s" % values["state"],
        )

    @api.model
    def execute_outbound(self, endpoint_code, event_key, payload, sender,
                         api_user_id=False, execution_user_id=False, business_key=False, idempotency_scope=None):
        """先独立提交稳定事件发送占位，再调用一次 Sender 并持久化结果。

        UNKNOWN 与处理中状态不自动重发。sender 必须返回包含 state 的字典，或抛出
        OutboundAttemptError；未分类异常按保守原则记录为 UNKNOWN。
        """
        rule = self._rules(endpoint_code, "outbound")
        fingerprint = _fingerprint(payload, rule.get("unordered_array_paths", []))
        key_digest = _key_digest(
            endpoint_code, "outbound", event_key, api_user_id=api_user_id, scope=idempotency_scope,
        )
        claim = self._claim_outbound(
            endpoint_code, key_digest, event_key, payload, fingerprint, rule,
            api_user_id, execution_user_id, business_key,
        )
        if not claim.get("send"):
            # 对外保持统一结果结构，Pipeline 和调用方不必区分占位内部字段。
            return {
                "sent": False,
                "state": claim.get("state"),
                "record_id": claim.get("record_id"),
                "result": claim.get("result"),
            }

        try:
            response = sender(json.loads(claim["snapshot"]))
            if not isinstance(response, dict) or response.get("state") not in {"succeeded", "failed", "unknown"}:
                raise OutboundAttemptError("unknown", "Sender returned an invalid result", "invalid sender result shape")
            state = response["state"]
            result = dict(response)
        except OutboundAttemptError as exception:
            state = exception.outcome
            result = {
                "state": state,
                "error_message": exception.message,
                "error_details": exception.details,
            }
        except Exception as exception:
            # 未标明请求是否已送达时采用 UNKNOWN，禁止把可能已执行的业务当作可自动重试失败。
            _logger.exception("Unclassified outbound sender exception endpoint=%s", endpoint_code)
            state = "unknown"
            result = {
                "state": state,
                "error_message": _("发送结果无法确定，需要人工核对。"),
                "error_details": "%s: %s" % (type(exception).__name__, safe_text(exception)),
            }
        self._finish_outbound(claim["record_id"], claim["claim_id"], state, result)
        return {
            "sent": True, "state": state, "record_id": claim["record_id"],
            "attempt_count": claim["attempt_count"], "result": result,
            "snapshot": json.loads(claim["snapshot"]),
        }

    @api.model
    def _claim_outbound(self, endpoint_code, key_digest, event_key, payload, fingerprint, rule,
                        api_user_id, execution_user_id, business_key):
        """用独立事务原子取得稳定事件发送权，提交占位后才允许 HTTP。"""
        serialized_snapshot = _canonical_json(payload, rule.get("unordered_array_paths", []))
        model_name = "wd.api.core.idempotency.record"
        domain = [
            ("endpoint_code", "=", endpoint_code), ("direction", "=", "outbound"),
            ("idempotency_key", "=", key_digest),
        ]
        for attempt in range(1, 9):
            try:
                with self.env.registry.cursor() as cr:
                    env = environment_on_registry_cursor(cr, self.env.registry)
                    records = env[model_name].sudo().with_context(_wd_api_core_idempotency_service=True)
                    record = records.search(domain, limit=1)
                    if record:
                        if record.request_fingerprint != fingerprint:
                            return {"send": False, "state": "payload_changed", "record_id": record.id}
                        if record.state == "succeeded":
                            return {
                                "send": False, "state": "succeeded", "record_id": record.id,
                                "result": json.loads(record.response_json or "null"),
                            }
                        if record.state in {"processing", "unknown"}:
                            return {
                                "send": False, "state": record.state, "record_id": record.id,
                                "result": json.loads(record.response_json or "null"),
                            }
                        if record.state == "failed" and not rule.get("retry_failed", True):
                            return {
                                "send": False, "state": "failed", "record_id": record.id,
                                "result": json.loads(record.response_json or "null"),
                            }
                        claim_id = str(uuid.uuid4())
                        attempt_count = record.attempt_count + 1
                        record.write({
                            "state": "processing", "attempt_count": attempt_count,
                            "active_claim_id": claim_id, "started_at": fields.Datetime.now(),
                            "completed_at": False, "error_code": False,
                            "error_message": False, "error_details": False,
                        })
                    else:
                        claim_id = str(uuid.uuid4())
                        attempt_count = 1
                        record = records.create({
                            "endpoint_code": endpoint_code,
                            "direction": "outbound",
                            "idempotency_key": key_digest,
                            "business_key": business_key or event_key,
                            "api_user_id": api_user_id or False,
                            "execution_user_id": execution_user_id or False,
                            "request_fingerprint": fingerprint,
                            "request_snapshot": serialized_snapshot,
                            "response_json": "null",
                            "state": "processing",
                            "attempt_count": attempt_count,
                            "active_claim_id": claim_id,
                            "started_at": fields.Datetime.now(),
                        })
                    record.flush_recordset()
                    cr.commit()
                    return {
                        "send": True, "record_id": record.id, "claim_id": claim_id,
                        "attempt_count": attempt_count, "snapshot": record.request_snapshot,
                    }
            except (IntegrityError,) + tuple(PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                # 唯一键竞争或 Repeatable Read 冲突后，用全新快照读取获胜 Worker 的状态。
                if attempt == 8:
                    raise
                time.sleep(min(attempt * 0.01, 0.08))
        raise RuntimeError("Unable to coordinate outbound event after concurrent retries")

    @api.model
    def _finish_outbound(self, record_id, claim_id, state, result):
        """以发送占位令牌保护结果更新，防止旧 Worker 覆盖后续人工重试。"""
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            record = env["wd.api.core.idempotency.record"].sudo().with_context(
                _wd_api_core_idempotency_service=True,
            ).browse(record_id).exists()
            if not record or record.active_claim_id != claim_id or record.state not in {"processing", "unknown"}:
                return False
            safe_result = result
            response_json = json.dumps(
                safe_result, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
            )
            error_code = result.get("error_code") or False
            record.write({
                "state": state,
                "response_json": response_json,
                "completed_at": fields.Datetime.now(),
                "error_code": error_code,
                "error_message": safe_text(result.get("error_message")) if result.get("error_message") else False,
                "error_details": safe_text(result.get("error_details")) if result.get("error_details") else False,
            })
            cr.commit()
        return True

    @api.model
    def resolve_unknown(self, endpoint_code, event_key, decision, note, api_user_id=False, idempotency_scope=None):
        """由 Core 管理员人工核对 UNKNOWN；只能确认已处理或显式放行后续重试。"""
        if not (self.env.su or self.env.user.has_group("wd_api_integration_core.group_api_core_admin")):
            raise AccessError(_("只有 API Core 管理员可以核对 UNKNOWN 结果。"))
        if decision not in {"retry", "confirmed"} or not str(note or "").strip():
            raise ValidationError(_("必须选择有效核对决定并填写处理依据。"))
        key_digest = _key_digest(
            endpoint_code, "outbound", event_key, api_user_id=api_user_id, scope=idempotency_scope,
        )
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            model = env["wd.api.core.idempotency.record"].sudo().with_context(
                _wd_api_core_idempotency_service=True,
            )
            record = model.search([
                ("endpoint_code", "=", endpoint_code), ("direction", "=", "outbound"),
                ("idempotency_key", "=", key_digest),
            ], limit=1)
            if not record or record.state != "unknown":
                raise ValidationError(_("仅 UNKNOWN 回传事件允许人工核对。"))
            now = fields.Datetime.now()
            values = {
                "resolution": decision, "resolved_by_id": self.env.user.id,
                "resolved_at": now, "resolution_note": safe_text(note),
                "active_claim_id": False,
            }
            if decision == "retry":
                values.update({"state": "failed", "completed_at": now})
            else:
                values.update({"state": "succeeded", "completed_at": now})
                values["response_json"] = json.dumps({
                    "state": "succeeded", "manually_confirmed": True,
                    "resolution_note": safe_text(note),
                }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            record.write(values)
            record.flush_recordset()
            cr.commit()
            record_id = record.id
            business_key = record.business_key
            resolved_api_user_id = record.api_user_id.id or False
            resolved_execution_user_id = record.execution_user_id.id or False
        self.env["wd.api.core.api.log"].sudo()._record_exchange_committed({
            "direction": "outbound", "result": "blocked", "endpoint_code": endpoint_code,
            "event_code": "UNKNOWN_RESOLUTION", "business_key": business_key or event_key,
            "api_user_id": resolved_api_user_id,
            "execution_user_id": resolved_execution_user_id,
            "request_payload": {"decision": decision, "note": safe_text(note)},
            "response_payload": {"state": "failed" if decision == "retry" else "succeeded"},
            "error_code": "IDM02", "error_message": "UNKNOWN event was manually reconciled.",
            "error_details": safe_text(note),
        })
        return {"record_id": record_id, "state": "failed" if decision == "retry" else "succeeded"}

    @api.model
    def _cron_mark_stale_outbound_unknown(self):
        """将超时仍未完成的已提交发送占位转为 UNKNOWN；绝不触发自动重发。"""
        config = self.env["wd.api.core.configuration"].sudo().get_component_config("idempotency_rules")
        now = fields.Datetime.to_datetime(fields.Datetime.now())
        records = self.env["wd.api.core.idempotency.record"].sudo().search([
            ("direction", "=", "outbound"), ("state", "=", "processing"),
        ])
        changed = 0
        for record in records:
            rule = dict(config["defaults"]["outbound"], **config["endpoints"].get(record.endpoint_code, {}).get("outbound", {}))
            timeout = rule.get("processing_timeout_seconds", 120)
            if not record.started_at or (now - fields.Datetime.to_datetime(record.started_at)).total_seconds() < timeout:
                continue
            note = _("发送占位超过配置时限，远端结果无法确认；需人工核对，系统不会自动重发。")
            record.with_context(_wd_api_core_idempotency_service=True).write({
                "state": "unknown", "completed_at": fields.Datetime.now(),
                "error_code": "IDM02", "error_message": note, "error_details": note,
            })
            self.env["wd.api.core.api.log"].sudo()._record_exchange({
                "direction": "outbound", "result": "unknown", "endpoint_code": record.endpoint_code,
                "business_key": record.business_key, "api_user_id": record.api_user_id.id or False,
                "execution_user_id": record.execution_user_id.id or False,
                "request_payload": record.request_snapshot, "response_payload": record.response_json,
                "error_code": "IDM02", "error_message": note, "error_details": note,
            })
            changed += 1
        return changed


class ApiCoreOutboundAttemptService(models.AbstractModel):
    """导出稳定异常类型，供未来 HTTP Adapter 标注请求是否可能送达。"""

    _name = "wd.api.core.outbound.attempt"
    _description = "API Core Outbound Attempt Errors"

    @api.model
    def known_failure(self, message, details=""):
        """构造可安全重试的确定失败，例如连接尚未建立的异常。"""
        return OutboundAttemptError("failed", message, details)

    @api.model
    def unknown(self, message, details=""):
        """构造需人工核对的 UNKNOWN，例如请求发送后读取响应超时。"""
        return OutboundAttemptError("unknown", message, details)
