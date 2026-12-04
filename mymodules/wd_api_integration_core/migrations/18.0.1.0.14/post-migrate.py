"""重建由 Core 与已安装配置提供模块合并后的只读 Registry。"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """升级后同步全部已安装模块的 JSON Endpoint/Event 注册声明。"""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["wd.api.core.configuration"].synchronize_registry()
