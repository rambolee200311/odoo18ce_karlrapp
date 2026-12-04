"""升级后校验并同步 API Core 自有静态 Registry。"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """同步 Core 通用 Endpoint；业务模块的配置由各自升级钩子注册。"""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["wd.api.core.configuration"].synchronize_registry()
