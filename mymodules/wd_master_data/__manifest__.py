{
    "name": "WD Master Data",
    "summary": "独立的 3PL 主数据管理与标准主数据初始化",
    "version": "18.0.1.0.4",
    "category": "Inventory",
    "license": "LGPL-3",
    "depends": ["base", "contacts", "product", "project", "stock"],
    "data": [
        "security/master_data_security.xml",
        "security/ir.model.access.csv",
        "views/master_data_views.xml",
        "views/master_data_menus.xml",
    ],
    "demo": [
        "demo/standard_master_data.xml",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
}
