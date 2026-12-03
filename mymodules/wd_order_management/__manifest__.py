{
    "name": "WD Order Management",
    "summary": "独立 3PL 订单与仓储作业管理",
    "version": "18.0.1.0.2",
    "category": "Inventory",
    "license": "LGPL-3",
    "depends": ["wd_master_data", "wd_api_integration_core", "mail", "stock"],
    "data": [
        "security/order_security.xml",
        "security/ir.model.access.csv",
        "data/order_sequences.xml",
        "views/order_views.xml",
        "views/order_menus.xml",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
}
