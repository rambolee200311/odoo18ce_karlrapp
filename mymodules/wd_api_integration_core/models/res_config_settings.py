import logging

from odoo import api, fields, models, _
from odoo.exceptions import AccessError
from odoo.exceptions import ValidationError


_logger = logging.getLogger(__name__)


class ApiCoreSettings(models.TransientModel):
    """提供 API Core 的基础 Token 有效期配置。"""

    _inherit = "res.config.settings"

    api_core_token_ttl_seconds = fields.Integer(
        string="Token 有效期（秒）",
        config_parameter="wd_api_integration_core.token_ttl_seconds",
        default=3600,
    )
    api_core_registry_status = fields.Char(string="Registry 配置状态", readonly=True, compute="_compute_api_core_registry_status")
    api_core_registry_loaded_at = fields.Char(string="最近加载时间", readonly=True, compute="_compute_api_core_registry_status")
    api_core_registry_load_error = fields.Text(string="最近加载错误", readonly=True, compute="_compute_api_core_registry_status")

    @api.constrains("api_core_token_ttl_seconds")
    def _check_api_core_token_ttl(self):
        """阻止配置零或负数 Token 有效期。"""
        for record in self:
            if record.api_core_token_ttl_seconds <= 0:
                raise ValidationError(_("Token 有效期必须大于 0 秒。"))

    @api.depends_context("uid")
    def _compute_api_core_registry_status(self):
        """从 Core 运行配置读取 Registry 最近加载结果。"""
        params = self.env["ir.config_parameter"].sudo()
        status = params.get_param("wd_api_integration_core.registry_load_status", "未加载")
        loaded_at = params.get_param("wd_api_integration_core.registry_loaded_at", "")
        load_error = params.get_param("wd_api_integration_core.registry_load_error", "")
        for record in self:
            record.api_core_registry_status = status
            record.api_core_registry_loaded_at = loaded_at
            record.api_core_registry_load_error = load_error

    def action_reload_api_registry(self):
        """加载 JSON 并同步只读 Registry；校验失败时保留之前已加载配置。"""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("只有系统管理员可以重载 API Registry 配置。"))
        params = self.env["ir.config_parameter"].sudo()
        try:
            # Savepoint 保证同步过程发生数据库异常时整批 Registry 更新回滚。
            with self.env.cr.savepoint():
                result = self.env["wd.api.core.configuration"].sudo().synchronize_registry()
        except ValidationError as exc:
            params.set_param("wd_api_integration_core.registry_load_status", "加载失败")
            params.set_param("wd_api_integration_core.registry_load_error", str(exc))
            _logger.warning("API Registry configuration reload rejected: %s", exc)
            message = str(exc)
            notification_type = "warning"
        except Exception:
            params.set_param("wd_api_integration_core.registry_load_status", "加载失败")
            params.set_param("wd_api_integration_core.registry_load_error", _("发生未预期的配置加载错误，请检查服务日志。"))
            _logger.exception("Unexpected API Registry configuration reload failure")
            message = _("发生未预期的配置加载错误，请检查服务日志。")
            notification_type = "danger"
        else:
            params.set_param("wd_api_integration_core.registry_load_status", "已加载")
            params.set_param("wd_api_integration_core.registry_loaded_at", fields.Datetime.now())
            params.set_param("wd_api_integration_core.registry_load_error", False)
            message = _("Registry 配置已加载：%(endpoints)s 个 Endpoint、%(events)s 个 Event Type。") % {
                "endpoints": result["endpoint_count"],
                "events": result["event_type_count"],
            }
            notification_type = "success"
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": _("API Registry"), "message": message, "type": notification_type, "sticky": True},
        }
