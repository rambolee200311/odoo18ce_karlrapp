import hashlib
import json
import logging
import time

import requests
from psycopg2 import sql

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from ..errors import safe_text
from .api_idempotency import OutboundAttemptError, _canonical_json, _fingerprint
from .api_utils import environment_on_registry_cursor


_logger = logging.getLogger(__name__)
_WEBHOOK_SERVICE_CONTEXT = "_wd_api_core_webhook_service"


class ApiCoreWebhookService(models.AbstractModel):
    """在业务事务内登记事件与投递快照，并在提交后通过 Pipeline 发送。"""

    _name = "wd.api.core.webhook.service"
    _description = "API Core Webhook and Outbox Service"

    @api.model
    def publish_event(self, event_code, event_key, business_model, business_record_id,
                      business_key, payload, scope_ids=None, source_request_id=None):
        """在当前业务事务中写入不可变 Event 和匹配到的 Delivery。

        业务事实的写入者必须在同一 ORM transaction 调用本方法；本方法不提交该
        transaction，也不执行 HTTP。Core 只校验标准 Scope 标识，不访问业务模型。
        """
        if not (self.env.su or self.env.user.has_group("wd_api_integration_core.group_api_core_webhook_publisher")):
            raise AccessError(_("当前用户无权发布标准 Webhook Event。"))
        self._validate_event_input(event_code, event_key, business_model, business_record_id, business_key, payload)
        scopes = self.env["wd.api.core.scope"].sudo().browse(sorted(set(scope_ids or []))).exists()
        if len(scopes) != len(set(scope_ids or [])) or any(not item.active for item in scopes):
            raise ValidationError(_("Webhook Event 包含不存在或已停用的授权范围。"))

        event_type = self.env["wd.api.core.event.type"].sudo().search([
            ("event_code", "=", event_code), ("active", "=", True), ("protocol_available", "=", True),
        ], limit=1)
        if not event_type:
            raise ValidationError(_("Event Code 未在启用的 JSON Registry 中注册。"))
        payload_snapshot = _canonical_json(payload)
        payload_digest = hashlib.sha256(payload_snapshot.encode("utf-8")).hexdigest()
        identity = {
            "event_code": event_type.event_code,
            "schema_version": event_type.schema_version,
            "event_key": event_key,
            "scope_ids": sorted(scopes.ids),
        }
        identity_digest = hashlib.sha256(_canonical_json(identity).encode("utf-8")).hexdigest()
        event_model = self.env["wd.api.core.webhook.event"].sudo().with_context(**{_WEBHOOK_SERVICE_CONTEXT: True})
        existing = event_model.search([("event_identity_digest", "=", identity_digest)], limit=1)
        if existing:
            if existing.payload_fingerprint != payload_digest:
                raise ValidationError(_("相同稳定 Event Key 已对应不同 Payload，拒绝覆盖历史事件。"))
            return existing

        event = event_model.create({
            "event_type_id": event_type.id,
            "event_code": event_type.event_code,
            "schema_version": event_type.schema_version,
            "event_key": event_key,
            "event_identity_digest": identity_digest,
            "business_model": business_model,
            "business_record_id": int(business_record_id),
            "business_key": business_key,
            "scope_ids": [(6, 0, scopes.ids)],
            "payload_snapshot": payload_snapshot,
            "payload_fingerprint": payload_digest,
            "occurred_at": fields.Datetime.now(),
            "published_by_id": self.env.user.id if self.env.user.id != SUPERUSER_ID else False,
            "source_request_id": safe_text(source_request_id) if source_request_id else False,
        })

        subscriptions = self.env["wd.api.core.webhook.subscription"].sudo().search([
            ("active", "=", True), ("event_type_id", "=", event_type.id),
        ])
        for subscription in subscriptions.filtered(lambda item: self._subscription_matches(item, scopes)):
            self._create_delivery(event, subscription, payload_snapshot, payload_digest)
        return event

    @api.model
    def _validate_event_input(self, event_code, event_key, business_model, business_record_id,
                              business_key, payload):
        """拒绝不完整或不可序列化的事件身份，确保快照可稳定重试。"""
        for value, label in (
            (event_code, "event_code"), (event_key, "event_key"),
            (business_model, "business_model"), (business_key, "business_key"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(_("Webhook %(field)s 必须是非空字符串。") % {"field": label})
        if not isinstance(business_record_id, int) or isinstance(business_record_id, bool) or business_record_id <= 0:
            raise ValidationError(_("business_record_id 必须是正整数。"))
        if not isinstance(payload, dict):
            raise ValidationError(_("Webhook Payload 必须是 JSON 对象。"))
        try:
            _canonical_json(payload)
        except (TypeError, ValueError) as exception:
            raise ValidationError(_("Webhook Payload 必须只包含有限的 JSON 数据。")) from exception

    @api.model
    def _subscription_matches(self, subscription, event_scopes):
        """只有订阅范围包含于事件已确认范围时才匹配，避免无范围订阅泄露范围数据。"""
        event_ids = set(event_scopes.ids)
        subscription_ids = set(subscription.scope_ids.ids)
        if not event_ids:
            return not subscription_ids
        return bool(subscription_ids) and subscription_ids.issubset(event_ids)

    @api.model
    def _create_delivery(self, event, subscription, payload_snapshot, payload_digest):
        """在业务事务内快照订阅目标和固定 Payload；订阅之后新增不回补历史 Event。"""
        scope_snapshot = {
            "subscription_id": subscription.id,
            "event_scope_ids": sorted(event.scope_ids.ids),
            "subscription_scope_ids": sorted(subscription.scope_ids.ids),
        }
        delivery_model = self.env["wd.api.core.webhook.delivery"].sudo().with_context(
            **{_WEBHOOK_SERVICE_CONTEXT: True},
        )
        return delivery_model.create({
            "event_id": event.id,
            "subscription_id": subscription.id,
            "endpoint_id": subscription.endpoint_id.id,
            "endpoint_code": subscription.endpoint_id.code,
            "event_code": event.event_code,
            "event_key": event.event_key,
            "business_key": event.business_key,
            "business_model": event.business_model,
            "business_record_id": event.business_record_id,
            "api_user_id": subscription.api_user_id.id,
            "execution_user_id": subscription.api_user_id.execution_user_id.id,
            "scope_ids": [(6, 0, subscription.scope_ids.ids)],
            "mode": subscription.mode,
            "target_url": subscription.target_url,
            "credential_parameter": subscription.credential_parameter or False,
            "auth_header_name": subscription.auth_header_name or False,
            "auth_prefix": subscription.auth_prefix or False,
            "timeout_seconds": subscription.timeout_seconds,
            "payload_snapshot": payload_snapshot,
            "payload_fingerprint": payload_digest,
            "idempotency_scope_json": json.dumps(
                scope_snapshot, sort_keys=True, separators=(",", ":"),
            ),
            "state": "pending",
        })

    @api.model
    def _claim_delivery(self, delivery_id, manual):
        """用独立事务原子占位；只有可见的已提交 Outbox 记录才允许发送。"""
        try:
            with self.env.registry.cursor() as cr:
                env = environment_on_registry_cursor(cr, self.env.registry)
                model = env["wd.api.core.webhook.delivery"].sudo().with_context(
                    **{_WEBHOOK_SERVICE_CONTEXT: True},
                )
                delivery = model.browse(delivery_id).exists()
                if not delivery:
                    return {"sent": False, "state": "blocked", "reason": "delivery_not_committed"}
                allowed = {"pending", "failed", "blocked"} if manual else {"pending"}
                if delivery.state not in allowed:
                    return {"sent": False, "state": delivery.state, "reason": "state_not_retryable"}
                if not manual and delivery.mode != "automatic":
                    return {"sent": False, "state": delivery.state, "reason": "manual_subscription"}
                if not delivery.api_user_id or not delivery.api_user_id.active:
                    delivery.write({"state": "blocked", "error_code": "AUTH01", "error_message": "Target API User is inactive."})
                    cr.commit()
                    return {"sent": False, "state": "blocked", "reason": "inactive_api_user"}
                if not delivery.execution_user_id or not delivery.execution_user_id.active:
                    delivery.write({"state": "blocked", "error_code": "AUTH01", "error_message": "Execution User is inactive."})
                    cr.commit()
                    return {"sent": False, "state": "blocked", "reason": "inactive_execution_user"}
                endpoint = delivery.endpoint_id
                if not endpoint or not endpoint.active or not endpoint.protocol_available or endpoint.direction != "outbound":
                    delivery.write({"state": "blocked", "error_code": "AUTH02", "error_message": "Outbound Endpoint is unavailable."})
                    cr.commit()
                    return {"sent": False, "state": "blocked", "reason": "inactive_endpoint"}
                if endpoint not in delivery.api_user_id.endpoint_ids:
                    delivery.write({"state": "blocked", "error_code": "AUTH02", "error_message": "API User is no longer authorized for Endpoint."})
                    cr.commit()
                    return {"sent": False, "state": "blocked", "reason": "endpoint_not_authorized"}
                snapshot = {
                    key: delivery[key]
                    for key in (
                        "id", "endpoint_code", "event_code", "event_key", "business_key", "business_model",
                        "business_record_id", "api_user_id", "execution_user_id", "mode", "target_url",
                        "credential_parameter", "auth_header_name", "auth_prefix", "timeout_seconds",
                        "payload_snapshot", "payload_fingerprint", "idempotency_scope_json",
                    )
                }
                snapshot["api_user_id"] = delivery.api_user_id.id
                snapshot["execution_user_id"] = delivery.execution_user_id.id

                # 用状态条件更新作为 compare-and-set：并发事务即使都先读到 pending，数据库也只允许一个取得发送权。
                now = fields.Datetime.now()
                params = [
                    "processing", now, SUPERUSER_ID, now, delivery_id, list(allowed),
                ]
                mode_clause = ""
                if not manual:
                    mode_clause = " AND mode = 'automatic'"
                table = sql.Identifier(model._table)
                cr.execute(sql.SQL("""
                    UPDATE {} SET state = %s, attempt_count = attempt_count + 1,
                        started_at = %s, completed_at = NULL, last_http_status = NULL,
                        response_payload = NULL, error_code = NULL, error_message = NULL,
                        error_details = NULL, write_uid = %s, write_date = %s
                    WHERE id = %s AND state = ANY(%s) {}
                    RETURNING attempt_count
                """).format(table, sql.SQL(mode_clause)), params)
                claimed = cr.fetchone()
                if not claimed:
                    cr.rollback()
                    with self.env.registry.cursor() as state_cr:
                        state_env = environment_on_registry_cursor(state_cr, self.env.registry)
                        current = state_env["wd.api.core.webhook.delivery"].sudo().browse(delivery_id).exists()
                        return {
                            "sent": False, "state": current.state if current else "blocked",
                            "reason": "state_not_retryable",
                        }
                attempt_count = claimed[0]
                cr.commit()
                return {"sent": True, "state": "processing", "snapshot": snapshot, "attempt": attempt_count}
        except tuple(PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            # Repeatable Read 下的竞争事务可能得到序列化冲突；读取获胜事务状态后不再发送。
            with self.env.registry.cursor() as cr:
                env = environment_on_registry_cursor(cr, self.env.registry)
                current = env["wd.api.core.webhook.delivery"].sudo().browse(delivery_id).exists()
                return {
                    "sent": False, "state": current.state if current else "blocked",
                    "reason": "concurrent_claim",
                }

    @api.model
    def dispatch_delivery(self, delivery_id, manual=False):
        """调用通用 Outbound Pipeline，保证并发占位后只执行一次真实 HTTP 请求。"""
        claim = self._claim_delivery(delivery_id, manual)
        if not claim.get("sent"):
            return claim
        data = claim["snapshot"]
        try:
            payload = json.loads(data["payload_snapshot"])
            scope = json.loads(data["idempotency_scope_json"] or "{}")
        except (TypeError, ValueError) as exception:
            return self._finish_delivery(data["id"], {
                "state": "blocked", "error_code": "CFG01", "error_message": "Stored webhook snapshot is invalid.",
                "error_details": safe_text(exception),
            })

        result = self.env["wd.api.core.pipeline"].sudo().execute_outbound(
            endpoint_code=data["endpoint_code"],
            event_key=data["event_key"],
            payload=payload,
            sender=lambda fixed_payload: self._send_http(data, fixed_payload),
            api_user_id=data["api_user_id"],
            execution_user_id=data["execution_user_id"],
            business_key=data["business_key"],
            idempotency_scope=scope,
            request_context={
                "event_code": data["event_code"],
                "business_model": data["business_model"],
                "business_record_id": data["business_record_id"],
                # 不把订阅目标 URL/query 写入 API Log，避免意外记录 URL 凭据。
                "request_path": "/_api_core/webhook/delivery",
                "http_method": "POST",
            },
        )
        attempt = result.get("result") or {}
        state = result.get("state") or "blocked"
        if state == "succeeded":
            values = {
                "state": "succeeded", "idempotency_record_id": result.get("record_id") or False,
                "completed_at": fields.Datetime.now(), "last_http_status": attempt.get("http_status") or False,
                "response_payload": attempt.get("response_payload") or attempt.get("response") or False,
            }
        elif state in {"failed", "unknown"}:
            values = {
                "state": state, "idempotency_record_id": result.get("record_id") or False,
                "completed_at": fields.Datetime.now(), "last_http_status": attempt.get("http_status") or False,
                "response_payload": attempt.get("response_payload") or attempt.get("response") or False,
                "error_code": attempt.get("error_code") or result.get("error", {}).get("code") or False,
                "error_message": attempt.get("error_message") or result.get("error", {}).get("message") or False,
                "error_details": attempt.get("error_details") or False,
            }
        elif state == "succeeded" and result.get("sent") is False:
            # 进程可能在幂等成功提交后、Delivery 更新前退出；恢复状态但不重发。
            values = {"state": "succeeded", "idempotency_record_id": result.get("record_id") or False,
                      "completed_at": fields.Datetime.now()}
        else:
            values = {
                "state": "blocked" if state in {"blocked", "processing", "payload_changed"} else state,
                "idempotency_record_id": result.get("record_id") or False,
                "completed_at": fields.Datetime.now(),
                "error_code": result.get("error", {}).get("code") or "SYS01",
                "error_message": result.get("error", {}).get("message") or "Webhook delivery was not sent.",
                "error_details": (result.get("result") or {}).get("error_details") or result.get("reason") or False,
            }
        return self._finish_delivery(data["id"], values, sent=bool(result.get("sent")))

    @api.model
    def _send_http(self, delivery, payload):
        """向订阅目标发送固定 JSON 快照；无法判断远端结果时返回 UNKNOWN。"""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if delivery.get("credential_parameter"):
            credential = self.env["ir.config_parameter"].sudo().get_param(delivery["credential_parameter"])
            if credential:
                headers[delivery.get("auth_header_name") or "Authorization"] = (
                    (delivery.get("auth_prefix") or "") + credential
                )
        timeout = (15, int(delivery["timeout_seconds"]))
        started = time.monotonic()
        try:
            response = requests.post(delivery["target_url"], json=payload, headers=headers, timeout=timeout)
        except requests.exceptions.ConnectTimeout as exception:
            raise OutboundAttemptError("failed", "Webhook connection timed out before connection.", safe_text(exception)) from exception
        except requests.exceptions.RequestException as exception:
            raise OutboundAttemptError("unknown", "Webhook request outcome is unknown.", safe_text(exception)) from exception

        response_text = response.text
        common = {
            "http_status": response.status_code,
            "response_payload": response_text,
            "duration_ms": max((time.monotonic() - started) * 1000, 0.0),
        }
        if 200 <= response.status_code < 300:
            return dict(common, state="succeeded")
        if 400 <= response.status_code < 500:
            return dict(common, state="failed", error_code="HTTP%03d" % response.status_code,
                        error_message="Webhook receiver rejected the request.", error_details=response_text)
        if response.status_code >= 500:
            return dict(common, state="unknown", error_code="HTTP%03d" % response.status_code,
                        error_message="Webhook receiver returned a server error; processing is uncertain.",
                        error_details=response_text)
        return dict(common, state="failed", error_code="HTTP%03d" % response.status_code,
                    error_message="Webhook receiver returned an unexpected redirect.", error_details=response_text)

    @api.model
    def _finish_delivery(self, delivery_id, values, sent=False):
        """将一次 Pipeline 结果独立写回，避免调用方业务事务影响 HTTP 审计。"""
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            delivery = env["wd.api.core.webhook.delivery"].sudo().with_context(
                **{_WEBHOOK_SERVICE_CONTEXT: True},
            ).browse(delivery_id).exists()
            if not delivery or delivery.state != "processing":
                return {"sent": sent, "state": delivery.state if delivery else "blocked"}
            delivery.write(values)
            cr.commit()
            return {"sent": sent, "state": values.get("state")}

    @api.model
    def _cron_dispatch_automatic(self, limit=100, delivery_ids=None):
        """仅发送已提交的 Automatic pending Delivery；失败和 UNKNOWN 不由 Cron 重试。"""
        domain = [
            ("state", "=", "pending"), ("mode", "=", "automatic"),
        ]
        # 限定 ID 仅供组件测试隔离样本；生产 Cron 不传该参数，处理完整队列。
        if delivery_ids is not None:
            domain.append(("id", "in", list(delivery_ids)))
        pending = self.env["wd.api.core.webhook.delivery"].sudo().search(
            domain, order="id", limit=limit,
        )
        results = []
        for delivery in pending:
            results.append(self.dispatch_delivery(delivery.id, manual=False))
        return results

    @api.model
    def _cron_reconcile_processing(self, limit=100):
        """将缺少有效发送占位的陈旧 Delivery 转 UNKNOWN，不自动重发。"""
        cutoff = fields.Datetime.subtract(fields.Datetime.now(), seconds=180)
        changed = 0
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            stale = env["wd.api.core.webhook.delivery"].sudo().search([
                ("state", "=", "processing"), ("started_at", "<", cutoff),
            ], order="started_at", limit=limit)
            now = fields.Datetime.now()
            now_dt = fields.Datetime.to_datetime(now)
            model = env["wd.api.core.webhook.delivery"].sudo().with_context(
                **{_WEBHOOK_SERVICE_CONTEXT: True},
            )
            for delivery in stale:
                age_seconds = (now_dt - fields.Datetime.to_datetime(delivery.started_at)).total_seconds()
                # 给订阅配置的最大读取超时、连接超时及数据库回写留出完整时间。
                if age_seconds < max(180, delivery.timeout_seconds + 45):
                    continue
                # 进程可能在 HTTP 结果写回前中断；此时以 Idempotency 结果恢复，绝不自动重新发 HTTP。
                idempotency = delivery.idempotency_record_id
                if idempotency and idempotency.state == "succeeded":
                    values = {"state": "succeeded", "completed_at": idempotency.completed_at or now}
                elif idempotency and idempotency.state == "failed":
                    values = {"state": "failed", "completed_at": idempotency.completed_at or now,
                              "error_code": idempotency.error_code, "error_message": idempotency.error_message,
                              "error_details": idempotency.error_details}
                else:
                    values = {"state": "unknown", "completed_at": now, "error_code": "IDM02",
                              "error_message": "Delivery processing stopped; remote result requires reconciliation.",
                              "error_details": "No automatic resend was performed."}
                model.browse(delivery.id).write(values)
                changed += 1
            cr.commit()
        return changed


class ApiCoreWebhookUnknownWizard(models.TransientModel):
    """要求管理员明确记录 UNKNOWN 的外部核对结果，再决定是否开放人工重试。"""

    _name = "wd.api.core.webhook.unknown.wizard"
    _description = "API Core Webhook UNKNOWN Resolution"

    delivery_id = fields.Many2one("wd.api.core.webhook.delivery", required=True, readonly=True)
    event_code = fields.Char(related="delivery_id.event_code", readonly=True)
    business_key = fields.Char(related="delivery_id.business_key", readonly=True)
    decision = fields.Selection([("retry", "远端确认未处理，允许人工重试"), ("confirmed", "远端确认已处理")], required=True)
    note = fields.Text(string="核对依据", required=True)

    def action_resolve(self):
        """一次性消费 UNKNOWN 核对；重试只解锁一次人工发送，不自动发送。"""
        self.ensure_one()
        if not self.env.user.has_group("wd_api_integration_core.group_api_core_admin"):
            raise AccessError(_("只有 API Core 管理员可以核对 UNKNOWN Event。"))
        # 核对操作本身需要读取 Core 内部的幂等范围快照，但不向用户暴露该字段。
        delivery = self.delivery_id.sudo()
        if delivery.state != "unknown":
            raise ValidationError(_("该 Delivery 已核对或不再处于 UNKNOWN 状态。"))
        scope = json.loads(delivery.idempotency_scope_json or "{}")
        result = self.env["wd.api.core.idempotency"].sudo().resolve_unknown(
            delivery.endpoint_code, delivery.event_key, self.decision, self.note,
            api_user_id=delivery.api_user_id.id,
            idempotency_scope=scope,
        )
        delivery.sudo().with_context(**{_WEBHOOK_SERVICE_CONTEXT: True}).write({
            "state": "failed" if self.decision == "retry" else "succeeded",
            "resolution": self.decision,
            "resolved_by_id": self.env.user.id,
            "resolved_at": fields.Datetime.now(),
            "resolution_note": safe_text(self.note),
            "completed_at": fields.Datetime.now(),
            "idempotency_record_id": result.get("record_id"),
        })
        return {"type": "ir.actions.act_window_close"}


class ApiCoreWebhookDashboard(models.TransientModel):
    """提供轻量 Delivery 状态计数，不建设独立监控平台。"""

    _name = "wd.api.core.webhook.dashboard"
    _description = "API Core Webhook Dashboard"

    pending_count = fields.Integer(compute="_compute_counts", string="待投递")
    processing_count = fields.Integer(compute="_compute_counts", string="发送中")
    succeeded_count = fields.Integer(compute="_compute_counts", string="成功")
    failed_count = fields.Integer(compute="_compute_counts", string="失败")
    unknown_count = fields.Integer(compute="_compute_counts", string="结果未知")
    blocked_count = fields.Integer(compute="_compute_counts", string="已阻止")

    @api.depends_context("uid")
    def _compute_counts(self):
        """统计当前数据库 Delivery 状态，供管理员快速进入异常记录列表。"""
        model = self.env["wd.api.core.webhook.delivery"].sudo()
        for dashboard in self:
            for state in ("pending", "processing", "succeeded", "failed", "unknown", "blocked"):
                dashboard["%s_count" % state] = model.search_count([("state", "=", state)])

    @api.model
    def action_open_dashboard(self):
        """创建轻量统计页并返回 Odoo 表单动作。"""
        if not self.env.user.has_group("wd_api_integration_core.group_api_core_admin"):
            raise AccessError(_("只有 API Core 管理员可以查看 Webhook Dashboard。"))
        dashboard = self.create({})
        return {
            "type": "ir.actions.act_window", "name": _("Webhook Dashboard"),
            "res_model": self._name, "res_id": dashboard.id, "view_mode": "form", "target": "current",
        }
