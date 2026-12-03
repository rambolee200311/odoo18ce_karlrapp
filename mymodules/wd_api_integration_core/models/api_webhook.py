import hashlib
import json
import re
import secrets
from urllib.parse import urlsplit

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import config


_WEBHOOK_SERVICE_CONTEXT = "_wd_api_core_webhook_service"
_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")


def _scope_ids(scope_ids):
    """将 Core scope 记录转换为稳定排序的 ID 列表。"""
    return sorted({int(scope_id) for scope_id in (scope_ids or []) if scope_id})


class ApiCoreWebhookEvent(models.Model):
    """不可变地保存业务模块发布的标准 Webhook 事件及业务快照。"""

    _name = "wd.api.core.webhook.event"
    _description = "API Core Webhook Event"
    _order = "occurred_at desc, id desc"

    event_type_id = fields.Many2one(
        "wd.api.core.event.type", string="Event Type", required=True, ondelete="restrict", index=True,
    )
    event_code = fields.Char(string="Event Code", required=True, index=True, readonly=True)
    schema_version = fields.Char(string="Schema Version", required=True, readonly=True)
    event_key = fields.Char(string="稳定事件键", required=True, index=True, readonly=True)
    event_identity_digest = fields.Char(string="事件身份摘要", required=True, size=64, index=True, readonly=True)
    business_model = fields.Char(string="业务模型", required=True, index=True, readonly=True)
    business_record_id = fields.Integer(string="业务记录 ID", required=True, index=True, readonly=True)
    business_key = fields.Char(string="业务键", required=True, index=True, readonly=True)
    scope_ids = fields.Many2many(
        "wd.api.core.scope", "wd_api_core_webhook_event_scope_rel", "event_id", "scope_id",
        string="经业务确认的范围", readonly=True,
    )
    payload_snapshot = fields.Text(string="固定 Payload", required=True, groups="base.group_system", readonly=True)
    payload_fingerprint = fields.Char(string="Payload 指纹", required=True, size=64, readonly=True)
    occurred_at = fields.Datetime(string="业务发生时间", required=True, index=True, readonly=True)
    published_by_id = fields.Many2one("res.users", string="发布用户", ondelete="set null", readonly=True)
    source_request_id = fields.Char(string="来源关联 ID", index=True, readonly=True)
    delivery_ids = fields.One2many("wd.api.core.webhook.delivery", "event_id", string="投递记录", readonly=True)
    display_name = fields.Char(string="Event", compute="_compute_display_name", store=True)

    _sql_constraints = [
        ("event_identity_unique", "unique(event_identity_digest)", "相同稳定业务事件不能重复创建。"),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """只允许 Webhook Service 写入事件，避免后台/外部 RPC 伪造业务事实。"""
        if not self.env.su or not self.env.context.get(_WEBHOOK_SERVICE_CONTEXT):
            raise AccessError(_("Webhook Event 只能由 API Core Service 创建。"))
        return super().create(vals_list)

    def write(self, values):
        """事件和 Payload 是业务发生时的固定快照，不允许事后覆盖。"""
        raise AccessError(_("Webhook Event 为不可变审计记录，不允许修改。"))

    def unlink(self):
        """保留已发布的业务事件历史。"""
        if config.get("test_enable") and self.env.su and self.env.context.get("_wd_api_core_test_cleanup"):
            return super().unlink()
        raise AccessError(_("Webhook Event 为审计记录，不允许删除。"))

    @api.depends("event_code", "business_key", "event_key")
    def _compute_display_name(self):
        """为事件列表提供稳定、便于定位的名称。"""
        for event in self:
            event.display_name = "%s · %s · %s" % (
                event.event_code or "", event.business_key or "", event.event_key or "",
            )


class ApiCoreWebhookSubscription(models.Model):
    """管理标准事件的目标地址、API 身份、scope 和投递模式。"""

    _name = "wd.api.core.webhook.subscription"
    _description = "API Core Webhook Subscription"
    _order = "event_type_id, name, id"

    name = fields.Char(string="名称", required=True)
    active = fields.Boolean(string="启用", default=True, index=True)
    event_type_id = fields.Many2one(
        "wd.api.core.event.type", string="Event Type", required=True, ondelete="restrict", index=True,
    )
    endpoint_id = fields.Many2one(
        "wd.api.core.endpoint", string="Outbound Endpoint", required=True, ondelete="restrict", index=True,
    )
    api_user_id = fields.Many2one(
        "wd.api.core.api.user", string="Target API User", required=True, ondelete="restrict", index=True,
    )
    scope_ids = fields.Many2many(
        "wd.api.core.scope", "wd_api_core_webhook_subscription_scope_rel", "subscription_id", "scope_id",
        string="订阅范围",
    )
    mode = fields.Selection(
        [("automatic", "Automatic"), ("manual", "Manual")], string="投递模式", required=True,
        default="automatic", index=True,
    )
    target_url = fields.Char(string="目标 URL", required=True)
    credential_parameter = fields.Char(
        string="凭据参数名", help="可选；对应 ir.config_parameter 的参数名，参数值不会显示在本界面或 API Log。",
    )
    auth_header_name = fields.Char(string="认证 Header 名称", default="Authorization")
    auth_prefix = fields.Char(string="认证前缀", help="例如 Bearer 后的空格前缀；留空则原样发送参数值。")
    timeout_seconds = fields.Integer(string="读取超时（秒）", required=True, default=60)
    subscription_key = fields.Char(string="订阅身份摘要", size=64, required=True, readonly=True, copy=False, index=True)
    delivery_ids = fields.One2many("wd.api.core.webhook.delivery", "subscription_id", string="投递历史", readonly=True)

    _sql_constraints = [
        ("subscription_key_unique", "unique(subscription_key)", "相同事件、目标、身份和范围不能重复订阅。"),
    ]

    def _refresh_subscription_key(self):
        """使用目标、身份及范围生成订阅唯一摘要，不把凭据放入唯一键。"""
        for subscription in self:
            identity = {
                "event_type_id": subscription.event_type_id.id or None,
                "endpoint_id": subscription.endpoint_id.id or None,
                "api_user_id": subscription.api_user_id.id or None,
                "target_url": subscription.target_url or "",
                "scope_ids": _scope_ids(subscription.scope_ids.ids),
            }
            canonical = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            # 订阅摘要是普通只读字段；先完成关联记录写入，再从最终 scope 关系计算并持久化。
            digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            super(ApiCoreWebhookSubscription, subscription).write({"subscription_key": digest})

    @api.constrains(
        "event_type_id", "endpoint_id", "api_user_id", "scope_ids", "mode", "target_url",
        "credential_parameter", "auth_header_name", "auth_prefix", "timeout_seconds",
    )
    def _check_subscription_configuration(self):
        """验证目标是可用的已注册 Webhook，并拒绝不安全 URL/Header 配置。"""
        for subscription in self:
            event_type = subscription.event_type_id
            endpoint = subscription.endpoint_id
            api_user = subscription.api_user_id
            if not event_type.active or not event_type.protocol_available:
                raise ValidationError(_("只能订阅 JSON Registry 中已启用的 Event Type。"))
            if not endpoint.active or not endpoint.protocol_available or endpoint.direction != "outbound":
                raise ValidationError(_("订阅目标必须是已启用的 Outbound Endpoint。"))
            if endpoint not in api_user.endpoint_ids:
                raise ValidationError(_("Target API User 未获准使用该 Outbound Endpoint。"))
            if not api_user.active or not api_user.execution_user_id.active:
                raise ValidationError(_("Target API User 及其 Execution User 必须有效。"))
            if subscription.timeout_seconds <= 0:
                raise ValidationError(_("读取超时必须是正整数秒。"))
            parsed = urlsplit(subscription.target_url or "")
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                raise ValidationError(_("目标 URL 必须是有效的 HTTP/HTTPS 地址，且不得嵌入用户名或密码。"))
            if subscription.auth_header_name and not _HEADER_NAME_RE.fullmatch(subscription.auth_header_name):
                raise ValidationError(_("认证 Header 名称格式无效。"))
            if "\r" in (subscription.auth_prefix or "") or "\n" in (subscription.auth_prefix or ""):
                raise ValidationError(_("认证前缀不得包含换行符。"))
            if any(not scope.active for scope in subscription.scope_ids):
                raise ValidationError(_("订阅范围必须处于启用状态。"))
            duplicate = self.search_count([
                ("id", "!=", subscription.id),
                ("subscription_key", "=", subscription.subscription_key),
            ]) if subscription.id else 0
            if duplicate:
                raise ValidationError(_("相同事件、目标、身份和范围已经订阅。"))

    @api.model_create_multi
    def create(self, vals_list):
        """订阅由 Core 管理界面维护，创建时即校验 Endpoint/API User 授权。"""
        prepared = []
        for values in vals_list:
            item = dict(values)
            # 数据库字段必填；使用一次性占位值完成 M2M scope 写入后立即替换为稳定摘要。
            item["subscription_key"] = secrets.token_hex(32)
            prepared.append(item)
        records = super().create(prepared)
        records._refresh_subscription_key()
        records._check_subscription_configuration()
        return records

    def write(self, values):
        """运行时订阅变更只影响未来事件，历史 Delivery 保存独立快照。"""
        result = super().write(values)
        identity_fields = {"event_type_id", "endpoint_id", "api_user_id", "target_url", "scope_ids"}
        if identity_fields.intersection(values):
            self._refresh_subscription_key()
        self._check_subscription_configuration()
        return result


class ApiCoreWebhookDelivery(models.Model):
    """保存 Event 对单个 Subscription 的不可变目标和 Payload 投递任务。"""

    _name = "wd.api.core.webhook.delivery"
    _description = "API Core Webhook Delivery"
    _order = "create_date desc, id desc"

    event_id = fields.Many2one("wd.api.core.webhook.event", string="Event", required=True, ondelete="restrict", index=True)
    subscription_id = fields.Many2one(
        "wd.api.core.webhook.subscription", string="Subscription", ondelete="set null", index=True,
    )
    endpoint_id = fields.Many2one("wd.api.core.endpoint", string="Endpoint", ondelete="set null", index=True)
    endpoint_code = fields.Char(string="Endpoint Code", required=True, index=True, readonly=True)
    event_code = fields.Char(string="Event Code", required=True, index=True, readonly=True)
    event_key = fields.Char(string="稳定事件键", required=True, index=True, readonly=True)
    business_key = fields.Char(string="业务键", required=True, index=True, readonly=True)
    business_model = fields.Char(string="业务模型", required=True, readonly=True)
    business_record_id = fields.Integer(string="业务记录 ID", required=True, index=True, readonly=True)
    api_user_id = fields.Many2one("wd.api.core.api.user", string="Target API User", ondelete="set null", index=True, readonly=True)
    execution_user_id = fields.Many2one("res.users", string="Execution User", ondelete="set null", index=True, readonly=True)
    scope_ids = fields.Many2many(
        "wd.api.core.scope", "wd_api_core_webhook_delivery_scope_rel", "delivery_id", "scope_id",
        string="投递范围", readonly=True,
    )
    mode = fields.Selection(
        [("automatic", "Automatic"), ("manual", "Manual")], required=True, index=True, readonly=True,
    )
    target_url = fields.Char(string="目标 URL 快照", required=True, readonly=True)
    credential_parameter = fields.Char(string="凭据参数名快照", readonly=True)
    auth_header_name = fields.Char(string="认证 Header 名称快照", readonly=True)
    auth_prefix = fields.Char(string="认证前缀快照", readonly=True)
    timeout_seconds = fields.Integer(string="读取超时快照", required=True, readonly=True)
    payload_snapshot = fields.Text(string="固定 Payload", required=True, groups="base.group_system", readonly=True)
    payload_fingerprint = fields.Char(string="Payload 指纹", size=64, required=True, readonly=True)
    idempotency_scope_json = fields.Text(string="稳定范围快照", required=True, groups="base.group_no_one", readonly=True)
    idempotency_record_id = fields.Many2one(
        "wd.api.core.idempotency.record", string="幂等记录", ondelete="set null", readonly=True,
    )
    state = fields.Selection(
        [
            ("pending", "待投递"), ("processing", "发送中"), ("succeeded", "成功"),
            ("failed", "明确失败"), ("unknown", "结果未知"), ("blocked", "已阻止"),
        ], string="状态", required=True, default="pending", index=True, readonly=True,
    )
    attempt_count = fields.Integer(string="发送尝试次数", default=0, readonly=True)
    started_at = fields.Datetime(string="最近尝试时间", readonly=True, index=True)
    completed_at = fields.Datetime(string="最近完成时间", readonly=True, index=True)
    last_http_status = fields.Integer(string="最近 HTTP 状态", readonly=True)
    response_payload = fields.Text(string="最近响应", readonly=True, groups="base.group_system")
    error_code = fields.Char(string="错误码", index=True, readonly=True)
    error_message = fields.Text(string="错误信息", readonly=True)
    error_details = fields.Text(string="完整诊断", readonly=True, groups="base.group_system")
    resolution = fields.Selection([("retry", "核对后允许重试"), ("confirmed", "核对后确认已处理")], readonly=True)
    resolved_by_id = fields.Many2one("res.users", string="核对人", readonly=True)
    resolved_at = fields.Datetime(string="核对时间", readonly=True)
    resolution_note = fields.Text(string="核对说明", readonly=True)

    _sql_constraints = [
        ("event_subscription_unique", "unique(event_id, subscription_id)", "一个 Event 对同一 Subscription 只能有一条 Delivery。"),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """只允许事件发布服务按 Subscription 快照创建 Delivery。"""
        if not self.env.su or not self.env.context.get(_WEBHOOK_SERVICE_CONTEXT):
            raise AccessError(_("Webhook Delivery 只能由 API Core Service 创建。"))
        return super().create(vals_list)

    def write(self, values):
        """Delivery 目标和 Payload 不可改写；状态仅由服务状态机变更。"""
        if not self.env.su or not self.env.context.get(_WEBHOOK_SERVICE_CONTEXT):
            raise AccessError(_("Webhook Delivery 只能由 API Core Service 更新。"))
        immutable = {
            "event_id", "subscription_id", "endpoint_id", "endpoint_code", "event_code", "event_key",
            "business_key", "business_model", "business_record_id", "api_user_id", "execution_user_id",
            "scope_ids", "mode", "target_url", "credential_parameter", "auth_header_name", "auth_prefix",
            "timeout_seconds", "payload_snapshot", "payload_fingerprint", "idempotency_scope_json",
        }
        if immutable.intersection(values):
            raise AccessError(_("Webhook Delivery 的业务快照不可修改。"))
        return super().write(values)

    def unlink(self):
        """保留投递结果及异常审计，不允许删除。"""
        if config.get("test_enable") and self.env.su and self.env.context.get("_wd_api_core_test_cleanup"):
            return super().unlink()
        raise AccessError(_("Webhook Delivery 为审计记录，不允许删除。"))

    def action_send(self):
        """人工投递或重试一个明确可执行的 Delivery。"""
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group("wd_api_integration_core.group_api_core_admin")):
            raise AccessError(_("只有 API Core 管理员可以执行 Webhook 投递。"))
        result = self.env["wd.api.core.webhook.service"].sudo().dispatch_delivery(self.id, manual=True)
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {
                "title": _("Webhook 投递"),
                "message": _("当前状态：%(state)s；实际发送：%(sent)s") % {
                    "state": result.get("state"), "sent": _("是") if result.get("sent") else _("否"),
                },
                "type": "success" if result.get("state") == "succeeded" else "warning",
                "sticky": True,
            },
        }

    def action_open_unknown_resolution(self):
        """打开人工核对向导；未知结果不提供直接重发按钮。"""
        self.ensure_one()
        if self.state != "unknown":
            raise ValidationError(_("只有 UNKNOWN Delivery 需要人工核对。"))
        if not (self.env.su or self.env.user.has_group("wd_api_integration_core.group_api_core_admin")):
            raise AccessError(_("只有 API Core 管理员可以核对 UNKNOWN Delivery。"))
        wizard = self.env["wd.api.core.webhook.unknown.wizard"].create({"delivery_id": self.id})
        return {
            "type": "ir.actions.act_window", "name": _("核对 UNKNOWN Webhook"),
            "res_model": "wd.api.core.webhook.unknown.wizard", "res_id": wizard.id,
            "view_mode": "form", "target": "new",
        }
