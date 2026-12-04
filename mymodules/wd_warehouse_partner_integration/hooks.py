"""WPI addon 安装钩子。"""


def post_init_hook(env):
    """识别升级前已配置 Customer Endpoint 的 API User。

    只补充业务身份分类，不修改凭据、Token、Endpoint、Scope、Execution User
    或启用状态，确保在已有 Core 数据库中安装 WPI 时不重置认证授权配置。
    """
    # Core 在依赖加载阶段可能早于 WPI addon；安装后显式合并本模块 Registry，
    # 确保 WH Endpoint 无须等待第一笔外部请求才出现在 Core Registry。
    env["wd.api.core.configuration"].sudo().synchronize_registry(
        provider_module_names=["wd_warehouse_partner_integration"],
    )
    inbound_endpoints = env["wd.api.core.endpoint"].sudo().search([
        ("code", "in", ["IN01", "IN02", "IN03", "IN04", "IN05", "IN06"]),
    ])
    if not inbound_endpoints:
        return
    legacy_users = env["wd.api.core.api.user"].sudo().search([
        ("business_type", "=", False),
        ("endpoint_ids", "in", inbound_endpoints.ids),
    ])
    if legacy_users:
        # 保留升级前全部 Scope 关系；后续配置写入及认证仍执行 Customer 单 Project 规则。
        legacy_users.with_context(wpi_preserve_legacy_scope=True).write({"business_type": "customer"})
