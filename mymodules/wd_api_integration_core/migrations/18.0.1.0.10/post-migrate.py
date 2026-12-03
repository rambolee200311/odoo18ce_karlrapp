from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """升级既有 Core Cron，使受控系统任务具备执行服务模型的权限。

    普通管理员没有 Idempotency/Rate Limiter 服务模型的 write ACL；Cron 必须由
    Odoo root 执行。并将这两条技术定义恢复为可随版本升级维护的 XML 数据。
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    root_user = env.ref("base.user_root")
    for xmlid in (
        "ir_cron_wd_api_core_mark_stale_outbound_unknown",
        "ir_cron_wd_api_core_cleanup_rate_windows",
    ):
        data = env["ir.model.data"].sudo().search([
            ("module", "=", "wd_api_integration_core"), ("name", "=", xmlid),
        ], limit=1)
        if not data:
            continue
        cron = env[data.model].sudo().browse(data.res_id).exists()
        if cron and data.model == "ir.cron":
            cron.write({"user_id": root_user.id})
        if data.noupdate:
            data.write({"noupdate": False})
