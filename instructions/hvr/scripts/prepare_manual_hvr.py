"""在 Odoo shell 中幂等准备独立的项目负责人人工 HVR 主数据和身份。"""

import json
import os
import re
import secrets
import stat
from pathlib import Path

from odoo.exceptions import UserError, ValidationError


ROOT = Path.cwd()
RUN_ID = re.sub(r"[^A-Za-z0-9]", "", os.getenv("WD_HVR_RUN_ID", "20261203A")).upper()
if not RUN_ID:
    raise UserError("WD_HVR_RUN_ID 必须包含英文字母或数字。")
RUN_ID = RUN_ID[-12:]
RUN_TAG = "HVR" + RUN_ID
RUN_SLUG = RUN_ID.lower()
DATE_DIGITS = "".join(re.findall(r"\d", RUN_ID))
WAREHOUSE_CODE = "H" + (DATE_DIGITS[-4:] if len(DATE_DIGITS) >= 4 else (RUN_ID[-4:]).upper())
DATA_DIR = ROOT / "debug_logs" / "hvr_manual"
CREDENTIALS_PATH = DATA_DIR / (RUN_TAG + "-credentials.json")


def _one_or_create(model_name, domain, values, label):
    """按稳定业务键查找或创建一条记录，发现重复数据时停止而不覆盖。"""
    model = env[model_name].sudo()
    records = model.search(domain, limit=2)
    if len(records) > 1:
        raise ValidationError("%s 的稳定键匹配到多条记录，初始化已停止。" % label)
    return records or model.create(values)


def _ensure_user(login, name, email, groups, credentials, credential_key, company):
    """建立指定角色的专用本地账号，并将随机密码只存入本机凭据文件。"""
    user_model = env["res.users"].sudo().with_context(no_reset_password=True)
    users = user_model.search([("login", "=", login)], limit=2)
    if len(users) > 1:
        raise ValidationError("测试登录名 %s 不唯一。" % login)
    user = users[:1]
    password = credentials.get(credential_key)
    if not user:
        password = password or secrets.token_urlsafe(24)
        user = user_model.create({
            "name": name,
            "login": login,
            "email": email,
            "password": password,
            "company_id": company.id,
            "company_ids": [(6, 0, [company.id])],
            "groups_id": [(6, 0, groups)],
        })
    else:
        # 仅覆盖本脚本命名空间内的专用 HVR 账号；普通项目账号不在此范围。
        if not password:
            password = secrets.token_urlsafe(24)
            user.write({"password": password})
        user.write({
            "name": name,
            "email": email,
            "company_id": company.id,
            "company_ids": [(6, 0, [company.id])],
            "groups_id": [(6, 0, groups)],
            "active": True,
        })
    credentials[credential_key] = password
    credentials[credential_key + "_login"] = login
    return user


def main(odoo_env):
    """初始化测试账号、授权范围、主数据和订阅，不创建业务单据或库存。"""
    global env
    env = odoo_env
    if env.cr.dbname != "odoo18ce_api":
        raise UserError("当前数据库不是 odoo18ce_api；为防止误写，已停止初始化。")

    company = env.ref("base.main_company").sudo()
    credential_doc = {}
    if CREDENTIALS_PATH.exists():
        try:
            credential_doc = json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise UserError("本地凭据文件无法解析；请先备份该文件后再重试。")
    credentials = credential_doc.get("credentials", {})
    credentials["api_user_name"] = RUN_TAG + " API Client"

    # 新建空仓库，使用 CC-09 已验证的一步收货/一次出库路线；业务节点分别留痕。
    warehouse_name = RUN_TAG + " Empty Warehouse"
    warehouse_matches = env["stock.warehouse"].sudo().search([("code", "=", WAREHOUSE_CODE)], limit=2)
    if len(warehouse_matches) > 1:
        raise ValidationError("仓库代码 %s 已重复，停止初始化。" % WAREHOUSE_CODE)
    if warehouse_matches and warehouse_matches.name != warehouse_name:
        raise ValidationError(
            "仓库代码 %s 已被 %s 使用。请设置新的 WD_HVR_RUN_ID（末四位数字必须唯一）。"
            % (WAREHOUSE_CODE, warehouse_matches.name)
        )
    warehouse = warehouse_matches or env["stock.warehouse"].sudo().create({
        "name": warehouse_name,
        "code": WAREHOUSE_CODE,
        "company_id": company.id,
        "reception_steps": "one_step",
        "delivery_steps": "ship_only",
    })
    if warehouse.reception_steps != "one_step" or warehouse.delivery_steps != "ship_only":
        raise ValidationError("人工验收仓库的路线与 CC-09 已验证的一步收货/一次出库设置不一致。")

    customer = _one_or_create("res.partner", [("wd_customer_code", "=", RUN_TAG + "-CUSTOMER")], {
        "name": RUN_TAG + " Customer", "company_type": "company", "company_id": company.id,
        "wd_is_customer": True, "wd_customer_code": RUN_TAG + "-CUSTOMER",
    }, "客户")
    owner = _one_or_create("res.partner", [("wd_owner_code", "=", RUN_TAG + "-OWNER")], {
        "name": RUN_TAG + " Inventory Owner", "company_type": "company", "company_id": company.id,
        "wd_is_owner": True, "wd_owner_code": RUN_TAG + "-OWNER",
    }, "货主")
    project = _one_or_create("project.project", [("wd_code", "=", RUN_TAG + "-PROJECT")], {
        "name": RUN_TAG + " Project", "company_id": company.id,
        "wd_code": RUN_TAG + "-PROJECT", "wd_customer_id": customer.id,
        "wd_owner_id": owner.id, "wd_warehouse_id": warehouse.id,
    }, "项目")
    if project.company_id != company or project.wd_customer_id != customer or project.wd_owner_id != owner or project.wd_warehouse_id != warehouse:
        raise ValidationError("已存在的项目与本次 HVR 主数据关联不一致，未覆盖现有数据。")

    transfer_name = RUN_TAG + " Transfer Bin"
    transfer_location = _one_or_create("stock.location", [
        ("name", "=", transfer_name), ("location_id", "=", warehouse.lot_stock_id.id),
    ], {
        "name": transfer_name, "location_id": warehouse.lot_stock_id.id,
        "usage": "internal", "company_id": company.id,
    }, "移库目标库位")
    product_category = _one_or_create("product.category", [("name", "=", RUN_TAG + " Products")], {
        "name": RUN_TAG + " Products", "parent_id": env.ref("product.product_category_all").id,
    }, "产品大类")
    unit = env["uom.uom"].sudo().search([("name", "=", "Units"), ("active", "=", True)], limit=2)
    if len(unit) != 1:
        raise ValidationError("必须有且仅有一个启用的 Units 计量单位。")

    # 预建三个空库存产品和货主映射；人工 HVR 的 IN05 会通过真实 Upsert 更新它们。
    product_specs = [
        ("STD", "Ordinary", "none"),
        ("LOT", "Lot Tracked", "lot"),
        ("SERIAL", "Serial Tracked", "serial"),
    ]
    products = []
    for suffix, description, tracking in product_specs:
        code = RUN_TAG + "-" + suffix
        template = _one_or_create("product.template", [("default_code", "=", code)], {
            "name": RUN_TAG + " " + description,
            "default_code": code,
            "company_id": company.id,
            "categ_id": product_category.id,
            "type": "consu",
            "is_storable": True,
            "tracking": tracking,
            "uom_id": unit.id,
            "uom_po_id": unit.id,
        }, "产品模板 " + code)
        if template.tracking != tracking or template.categ_id != product_category:
            raise ValidationError("产品 %s 已存在但追踪方式/产品大类不符，停止覆盖。" % code)
        variant = template.product_variant_id
        mapping = _one_or_create("wd.master.owner.product", [
            ("owner_id", "=", owner.id), ("owner_product_code", "=", code),
        ], {
            "owner_id": owner.id, "owner_product_code": code,
            "product_id": variant.id, "owner_product_name": template.name,
        }, "货主产品映射 " + code)
        if mapping.product_id != variant:
            raise ValidationError("货主产品 %s 已指向不同产品，停止覆盖。" % code)
        products.append({"code": code, "name": template.name, "tracking": tracking, "template": template})

    inbound_category = _one_or_create("wd.master.document.category", [
        ("company_id", "=", company.id), ("direction", "=", "inbound"),
        ("code", "=", RUN_TAG + "-RECEIPT"),
    ], {
        "name": RUN_TAG + " Receipt", "code": RUN_TAG + "-RECEIPT", "direction": "inbound",
        "company_id": company.id, "operation_type_id": warehouse.in_type_id.id,
    }, "收货类别")
    outbound_category = _one_or_create("wd.master.document.category", [
        ("company_id", "=", company.id), ("direction", "=", "outbound"),
        ("code", "=", RUN_TAG + "-DELIVERY"),
    ], {
        "name": RUN_TAG + " Delivery", "code": RUN_TAG + "-DELIVERY", "direction": "outbound",
        "company_id": company.id, "operation_type_id": warehouse.out_type_id.id,
    }, "发货类别")
    if inbound_category.operation_type_id != warehouse.in_type_id or outbound_category.operation_type_id != warehouse.out_type_id:
        raise ValidationError("收发类别未关联本次测试仓库的 Incoming/Outgoing Operation Type。")

    scope_model = env["wd.api.core.scope"].sudo()
    scope = scope_model.search([("scope_type", "=", "project"), ("scope_key", "=", project.wd_code)], limit=2)
    if len(scope) > 1:
        raise ValidationError("项目 Scope 有重复记录，停止初始化。")
    scope = scope or scope_model.create({
        "scope_type": "project", "scope_key": project.wd_code, "name": project.name,
    })
    endpoints = env["wd.api.core.endpoint"].sudo().search([
        ("code", "in", ["IN01", "IN02", "IN03", "IN04", "IN05", "IN06", "WEBHOOK_DELIVERY"]),
        ("protocol_available", "=", True), ("active", "=", True),
    ])
    if set(endpoints.mapped("code")) != {"IN01", "IN02", "IN03", "IN04", "IN05", "IN06", "WEBHOOK_DELIVERY"}:
        raise ValidationError("标准 Endpoint Registry 不完整；请先检查 Core 配置同步。")

    group_id = lambda xmlid: env.ref(xmlid).id
    it_groups = [group_id("base.group_user"), group_id("wd_api_integration_core.group_api_core_admin")]
    warehouse_groups = [group_id("wd_order_management.group_wd_order_manager"),
                        group_id("wd_master_data.group_master_data_user"),
                        group_id("project.group_project_user")]
    execution_groups = [group_id("wd_order_management.group_wd_order_manager"),
                        group_id("wd_master_data.group_master_data_manager"),
                        group_id("project.group_project_user")]
    it_user = _ensure_user(
        "hvr.it." + RUN_SLUG, RUN_TAG + " IT Administrator", "hvr-it-" + RUN_SLUG + "@example.invalid",
        it_groups, credentials, "it_admin_password", company,
    )
    warehouse_user = _ensure_user(
        "hvr.operator." + RUN_SLUG, RUN_TAG + " Warehouse Operator", "hvr-operator-" + RUN_SLUG + "@example.invalid",
        warehouse_groups, credentials, "warehouse_operator_password", company,
    )
    execution_user = _ensure_user(
        "hvr.execution." + RUN_SLUG, RUN_TAG + " API Execution User", "hvr-execution-" + RUN_SLUG + "@example.invalid",
        execution_groups, credentials, "execution_user_password", company,
    )

    api_user_model = env["wd.api.core.api.user"].sudo()
    api_users = api_user_model.search([("name", "=", RUN_TAG + " API Client")], limit=2)
    if len(api_users) > 1:
        raise ValidationError("人工 HVR API User 有重复记录，停止初始化。")
    api_user = api_users or api_user_model.create({
        "name": RUN_TAG + " API Client", "execution_user_id": execution_user.id,
        "endpoint_ids": [(6, 0, endpoints.ids)], "scope_ids": [(6, 0, scope.ids)],
    })
    api_user.write({
        "active": True, "execution_user_id": execution_user.id,
        "endpoint_ids": [(6, 0, endpoints.ids)], "scope_ids": [(6, 0, scope.ids)],
    })
    stored_key = credentials.get("api_key")
    stored_secret = credentials.get("api_secret")
    secret_valid = bool(stored_key and stored_secret and api_user.api_key == stored_key and api_user._verify_secret(stored_secret))
    if not secret_valid:
        action = api_user.action_generate_credentials()
        wizard = env["wd.api.core.credential.wizard"].sudo().browse(action["res_id"])
        credentials["api_key"] = wizard.api_key
        credentials["api_secret"] = wizard.api_secret
        wizard.action_close()

    subscription_model = env["wd.api.core.webhook.subscription"].sudo()
    outbound_endpoint = endpoints.filtered(lambda item: item.code == "WEBHOOK_DELIVERY")
    event_types = env["wd.api.core.event.type"].sudo().search([
        ("event_code", "in", ["inbound.received", "inbound.completed", "outbound.prepared",
                               "outbound.shipped", "transfer.completed", "stocktake.completed"]),
        ("active", "=", True), ("protocol_available", "=", True),
    ])
    if len(event_types) != 6:
        raise ValidationError("六个标准 Webhook Event Type 未完整注册。")
    receiver_url = "http://127.0.0.1:18210/receiver/events"
    for event_type in event_types:
        subscription = subscription_model.search([
            ("event_type_id", "=", event_type.id),
            ("endpoint_id", "=", outbound_endpoint.id),
            ("api_user_id", "=", api_user.id),
            ("target_url", "=", receiver_url),
        ], limit=2)
        if len(subscription) > 1:
            raise ValidationError("Webhook %s 的本地订阅重复。" % event_type.event_code)
        values = {
            "name": RUN_TAG + " " + event_type.event_code,
            "event_type_id": event_type.id,
            "endpoint_id": outbound_endpoint.id,
            "api_user_id": api_user.id,
            "scope_ids": [(6, 0, scope.ids)],
            "mode": "automatic",
            "target_url": receiver_url,
            "timeout_seconds": 60,
        }
        if subscription:
            subscription.write(values)
        else:
            subscription_model.create(values)

    credentials["it_admin_login"] = it_user.login
    credentials["warehouse_operator_login"] = warehouse_user.login
    credentials["execution_user_login"] = execution_user.login
    credentials["api_user_name"] = api_user.name
    credentials["run_id"] = RUN_ID
    credentials["data_codes"] = {
        "customer_code": customer.wd_customer_code,
        "owner_code": owner.wd_owner_code,
        "project_code": project.wd_code,
        "warehouse_code": warehouse.code,
        "warehouse_name": warehouse.name,
        "warehouse_stock_location": warehouse.lot_stock_id.complete_name,
        "transfer_location": transfer_location.complete_name,
        "inbound_operation_type": warehouse.in_type_id.name,
        "outbound_operation_type": warehouse.out_type_id.name,
        "product_category": product_category.name,
        "receipt_category_code": inbound_category.code,
        "delivery_category_code": outbound_category.code,
        "products": [{"code": item["code"], "name": item["name"], "tracking": item["tracking"]} for item in products],
    }
    credential_doc = {"run_id": RUN_ID, "database": env.cr.dbname, "credentials": credentials}
    DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = CREDENTIALS_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(credential_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
    temporary.replace(CREDENTIALS_PATH)
    os.chmod(CREDENTIALS_PATH, stat.S_IRUSR | stat.S_IWUSR)

    # 只读检查本次仓库库存与业务单据；本脚本绝不清理或创建这些记录。
    location_ids = env["stock.location"].sudo().search([("id", "child_of", warehouse.view_location_id.id)]).ids
    quant_model = env["stock.quant"].sudo()
    product_ids = [item["template"].product_variant_id.id for item in products]
    stock_quants = quant_model.search([
        ("product_id", "in", product_ids), ("location_id", "in", location_ids), ("quantity", "!=", 0),
    ])
    business_counts = {
        model_name: env[model_name].sudo().search_count([("project_id", "=", project.id)])
        for model_name in ("wd.order.inbound", "wd.order.outbound", "wd.order.transfer", "wd.order.stocktake")
    }
    env.cr.commit()
    print(json.dumps({
        "database": env.cr.dbname,
        "run_id": RUN_ID,
        "warehouse_code": warehouse.code,
        "project_code": project.wd_code,
        "owner_code": owner.wd_owner_code,
        "api_user_name": api_user.name,
        "execution_user": execution_user.login,
        "warehouse_operator": warehouse_user.login,
        "it_admin": it_user.login,
        "active_standard_subscriptions": subscription_model.search_count([
            ("api_user_id", "=", api_user.id), ("active", "=", True), ("scope_ids", "in", scope.id),
        ]),
        "nonzero_quants_for_hvr_products": len(stock_quants),
        "business_order_counts": business_counts,
        "fresh_business_start": not stock_quants and not any(business_counts.values()),
        "credentials_file": str(CREDENTIALS_PATH),
    }, ensure_ascii=False, indent=2))


main(env)
