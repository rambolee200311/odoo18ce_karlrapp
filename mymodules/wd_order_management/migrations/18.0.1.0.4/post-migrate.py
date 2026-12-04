"""加载 Order Management 所属的入站 API 与 Webhook Event 静态配置。"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """模块升级后同步本模块提供的 Core Registry 及组件配置元数据。"""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["wd.api.core.configuration"].synchronize_registry(
        provider_module_names=["wd_order_management"],
    )
