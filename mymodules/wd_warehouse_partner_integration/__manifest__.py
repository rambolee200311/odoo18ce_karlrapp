{
    "name": "Warehouse Partner Integration",
    "summary": "合作仓标准 API 注册与身份授权基础",
    "version": "18.0.1.0.5",
    "category": "Operations",
    "license": "LGPL-3",
    "depends": ["wd_api_integration_core", "wd_master_data", "wd_order_management", "stock"],
    "data": ["views/api_user_views.xml"],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
