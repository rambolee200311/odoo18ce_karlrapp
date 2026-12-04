"""将 Order Management 自有接口和事件配置注册到独立 Core Registry。"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """同步本模块的 Registry 片段，避免依赖升级中的模块状态顺序。"""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["wd.api.core.configuration"].synchronize_registry(
        provider_module_names=["wd_order_management"],
    )
