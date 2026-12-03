from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """载入 CC-04 的只读协议 Registry，并确保新任务由系统用户执行。"""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["wd.api.core.configuration"].sudo().synchronize_registry()
    root_user = env.ref("base.user_root")
    for xmlid in (
        "ir_cron_wd_api_core_mark_stale_outbound_unknown",
        "ir_cron_wd_api_core_cleanup_rate_windows",
        "ir_cron_wd_api_core_webhook_dispatch",
        "ir_cron_wd_api_core_webhook_reconcile",
    ):
        data = env["ir.model.data"].sudo().search([
            ("module", "=", "wd_api_integration_core"), ("name", "=", xmlid),
        ], limit=1)
        if data and data.model == "ir.cron":
            cron = env["ir.cron"].sudo().browse(data.res_id).exists()
            if cron:
                cron.write({"user_id": root_user.id})
            if data.noupdate:
                data.write({"noupdate": False})
