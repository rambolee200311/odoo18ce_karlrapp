import json
import uuid

from odoo import api, fields, models, _
from odoo.exceptions import AccessError
from odoo.tools import config

from ..errors import redact_sensitive, safe_text
from .api_utils import environment_on_registry_cursor


class ApiCoreLog(models.Model):
    """追加保存 API 请求、响应及双身份审计信息的只读日志。"""

    _name = "wd.api.core.api.log"
    _description = "API Core Log"
    _order = "occurred_at desc, id desc"

    request_id = fields.Char(string="Request ID", required=True, index=True, readonly=True, copy=False)
    occurred_at = fields.Datetime(string="发生时间", required=True, default=fields.Datetime.now, index=True, readonly=True)
    direction = fields.Selection(
        [("inbound", "入站"), ("outbound", "出站")], required=True, index=True, readonly=True,
    )
    result = fields.Selection(
        [("success", "成功"), ("error", "失败"), ("unknown", "结果未知"), ("blocked", "拦截")],
        required=True, index=True, readonly=True,
    )
    endpoint_id = fields.Many2one(
        "wd.api.core.endpoint", string="Endpoint", ondelete="set null", index=True, readonly=True,
    )
    endpoint_code = fields.Char(string="Endpoint Code", index=True, readonly=True)
    event_code = fields.Char(string="Event Code", index=True, readonly=True)
    action = fields.Char(string="Action", index=True, readonly=True)
    api_user_id = fields.Many2one(
        "wd.api.core.api.user", string="API User", ondelete="set null", index=True, readonly=True,
        help="认证成功时记录外部 API User；未识别身份的请求可为空。",
    )
    execution_user_id = fields.Many2one(
        "res.users", string="Execution User", ondelete="set null", index=True, readonly=True,
        help="已确认 ORM 执行身份时记录；认证失败或身份未解析时可为空。",
    )
    business_key = fields.Char(string="业务键", index=True, readonly=True)
    business_model = fields.Char(string="业务模型", readonly=True)
    business_record_id = fields.Integer(string="业务记录 ID", readonly=True)
    http_method = fields.Char(string="HTTP Method", readonly=True)
    request_path = fields.Char(string="请求路径", index=True, readonly=True)
    http_status = fields.Integer(string="HTTP 状态码", index=True, readonly=True)
    duration_ms = fields.Float(string="耗时（ms）", readonly=True)
    source_ip = fields.Char(string="来源 IP", readonly=True)
    user_agent = fields.Char(string="User Agent", readonly=True)
    request_payload = fields.Text(string="Request Payload", readonly=True, copy=False)
    response_payload = fields.Text(string="Response Payload", readonly=True, copy=False)
    error_code = fields.Char(string="Error Code", index=True, readonly=True)
    error_message = fields.Text(string="Error Message", readonly=True)
    error_details = fields.Text(string="Error Details", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """仅允许 Core 日志服务以受控超级用户上下文写入审计记录。"""
        if not self.env.su:
            raise AccessError(_("API Log 只能通过 Core 日志服务创建。"))
        return super().create(vals_list)

    def write(self, values):
        """审计记录采用追加模式，禁止 UI/RPC 或服务修改历史内容。"""
        raise AccessError(_("API Log 为只读审计记录，不允许修改。"))

    def unlink(self):
        """保留审计历史，禁止通过 UI/RPC 删除日志。"""
        if config.get("test_enable") and self.env.su and self.env.context.get("_wd_api_core_test_cleanup"):
            return super().unlink()
        raise AccessError(_("API Log 为只读审计记录，不允许删除。"))

    @api.model
    def _record_exchange(self, values):
        """安全保存一次实际 HTTP 尝试，不截断业务 Payload 或完整错误诊断。

        values 应包含 direction/result、HTTP 元数据、可选身份和原始 JSON Payload。
        该私有入口仅供服务端 Pipeline/Controller 调用，避免普通 RPC 用户伪造审计记录。
        Secret/Token 等敏感键会在序列化前递归遮蔽；认证 Header 不作为字段保存。
        """
        payload = self._prepare_exchange_values(values)
        return self.sudo().create(payload)

    @api.model
    def _record_exchange_committed(self, values):
        """在独立数据库事务提交审计记录，供业务回滚后的失败日志使用。

        返回新建日志 ID。该方法只持久化安全化的 API Log，不提交或访问业务事务。
        """
        with self.env.registry.cursor() as cr:
            env = environment_on_registry_cursor(cr, self.env.registry)
            log_model = env["wd.api.core.api.log"].sudo()
            record = log_model.create(log_model._prepare_exchange_values(values))
            cr.commit()
            return record.id

    @api.model
    def _prepare_exchange_values(self, values):
        """规范化日志元数据并递归遮蔽凭据，供事务内/独立事务写入共用。"""
        payload = dict(values or {})
        payload["request_id"] = safe_text(payload.get("request_id") or uuid.uuid4().hex)
        payload["occurred_at"] = payload.get("occurred_at") or fields.Datetime.now()
        payload["request_payload"] = self._serialize_safe_payload(payload.get("request_payload"))
        payload["response_payload"] = self._serialize_safe_payload(payload.get("response_payload"))
        for key in ("business_key", "business_model", "request_path", "source_ip", "user_agent", "error_code"):
            if payload.get(key):
                payload[key] = safe_text(payload[key])
        for key in ("error_message", "error_details"):
            if payload.get(key):
                payload[key] = safe_text(payload[key])
        return payload

    @api.model
    def _serialize_safe_payload(self, value):
        """序列化并遮蔽 JSON 凭据字段；保留其余完整内容，不设置长度截断。"""
        if value is None or value is False:
            return False
        if isinstance(value, (bytes, bytearray)):
            try:
                value = json.loads(value.decode("utf-8"))
            except (UnicodeError, ValueError):
                return safe_text(value.decode("utf-8", errors="replace"))
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return safe_text(value)
        return json.dumps(redact_sensitive(value), ensure_ascii=False, separators=(",", ":"))
