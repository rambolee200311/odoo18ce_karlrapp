from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.wd_api_integration_core.errors import ApiCoreError


_ORDER_DEFINITIONS = {
    "IN01": {
        "kind": "inbound", "order_model": "wd.order.inbound", "line_model": "wd.order.inbound.line",
        "lines_field": "inbound_line_ids", "category_field": "receipt_category_id",
        "category_direction": "inbound", "category_code_field": "receipt_category_code",
        "line_values": ("product", "quantity", "remark"),
    },
    "IN02": {
        "kind": "outbound", "order_model": "wd.order.outbound", "line_model": "wd.order.outbound.line",
        "lines_field": "outbound_line_ids", "category_field": "delivery_category_id",
        "category_direction": "outbound", "category_code_field": "delivery_category_code",
        "line_values": ("product", "quantity", "remark"),
    },
    "IN03": {
        "kind": "transfer", "order_model": "wd.order.transfer", "line_model": "wd.order.transfer.line",
        "lines_field": "transfer_line_ids", "category_field": False,
        "category_direction": False, "category_code_field": False,
        "line_values": ("product", "quantity", "source_location", "destination_location"),
    },
    "IN04": {
        "kind": "stocktake", "order_model": "wd.order.stocktake", "line_model": "wd.order.stocktake.line",
        "lines_field": "count_line_ids", "category_field": False,
        "category_direction": False, "category_code_field": False,
        "line_values": ("product", "counted_quantity", "location", "lot", "package"),
    },
}


class WdOrderStandardApiService(models.AbstractModel):
    """以 Execution User 身份适配六个标准入站 API 到订单和原生库存数据。"""

    _name = "wd.order.api.service"
    _description = "WD Standard Inbound API Service"

    @api.model
    def process_endpoint(self, endpoint_code, payload, context):
        """分发 API Handler，并把业务拒绝转换成 Core 统一业务错误。"""
        try:
            if endpoint_code in _ORDER_DEFINITIONS:
                return self._process_order(endpoint_code, payload, context)
            if endpoint_code == "IN05":
                return self._upsert_product(payload, context)
            if endpoint_code == "IN06":
                return self._query_physical_inventory(payload, context)
            raise self._error("CFG01", "No business handler is registered for %s" % endpoint_code)
        except ApiCoreError:
            raise
        except (UserError, ValidationError) as exception:
            raise self._error("BUS01", str(exception)) from exception

    @api.model
    def _resolve_project_scope(self, payload, context, require_warehouse=True):
        """校验 Core 已授权的 Project Scope 对应一个可见、真实的项目和主数据组合。"""
        project_code = (payload.get("project_code") or "").strip()
        owner_code = (payload.get("owner_code") or "").strip()
        warehouse_code = (payload.get("warehouse_code") or "").strip()
        if not context.get("scope_ids"):
            raise self._error("AUTH02", "the request has no matched Core project scope")
        if not project_code or not owner_code or (require_warehouse and not warehouse_code):
            raise UserError(_("project_code and owner_code are required; warehouse_code is required for warehouse operations."))

        project = self.env["project.project"].search([("wd_code", "=", project_code)], limit=2)
        if len(project) != 1:
            raise UserError(_("Project %(code)s was not found in the authorized business scope.") % {"code": project_code})
        owner = self.env["res.partner"].search([
            ("wd_owner_code", "=", owner_code), ("wd_is_owner", "=", True),
        ], limit=2)
        if warehouse_code:
            warehouse = self.env["stock.warehouse"].search([
                ("code", "=", warehouse_code), ("company_id", "=", project.company_id.id),
            ], limit=2)
        else:
            # 产品档案属于 Owner/Project，不依赖一个仓库字段；通过项目主数据取得默认业务仓库。
            warehouse = project.wd_warehouse_id
        if len(owner) != 1 or project.wd_owner_id != owner:
            raise UserError(_("Owner %(owner)s does not match Project %(project)s.") % {
                "owner": owner_code, "project": project_code,
            })
        if not warehouse or (warehouse_code and (len(warehouse) != 1 or project.wd_warehouse_id != warehouse)):
            raise UserError(_("Warehouse %(warehouse)s does not match Project %(project)s.") % {
                "warehouse": warehouse_code, "project": project_code,
            })
        if project.company_id not in self.env.companies:
            raise AccessError(_("The Execution User is not allowed to operate in the project's company."))
        return project, owner, warehouse

    @api.model
    def _resolve_owner_product(self, owner, product_code):
        """通过货主产品映射解析实际原生产品变体。"""
        code = (product_code or "").strip()
        mapping = self.env["wd.master.owner.product"].search([
            ("owner_id", "=", owner.id), ("owner_product_code", "=", code), ("active", "=", True),
        ], limit=2)
        if len(mapping) != 1:
            raise UserError(_("Product %(code)s is not mapped to Owner %(owner)s.") % {
                "code": code, "owner": owner.wd_owner_code,
            })
        return mapping.product_id

    @api.model
    def _resolve_category(self, definition, payload, project, existing=False):
        """解析当前公司和方向下的收发类别；不允许跨公司复用类别。"""
        field_name = definition["category_field"]
        if not field_name:
            return False
        code = payload.get(definition["category_code_field"])
        if not code and existing:
            return existing[field_name]
        if not code:
            raise UserError(_("%(field)s is required when creating this order.") % {
                "field": definition["category_code_field"],
            })
        category = self.env["wd.master.document.category"].search([
            ("code", "=", code), ("company_id", "=", project.company_id.id),
            ("direction", "=", definition["category_direction"]), ("active", "=", True),
        ], limit=2)
        if len(category) != 1:
            raise UserError(_("Document category %(code)s is not configured for this company and direction.") % {
                "code": code,
            })
        return category

    @api.model
    def _prepare_order_lines(self, endpoint_code, payload, owner, warehouse):
        """写订单前解析全部产品、库位、Lot 和 Package，避免部分明细落库。"""
        definition = _ORDER_DEFINITIONS[endpoint_code]
        details = payload.get("details")
        if not isinstance(details, list) or not details:
            raise UserError(_("details must contain at least one valid line for create/update."))
        prepared = []
        for index, detail in enumerate(details):
            if not isinstance(detail, dict):
                raise UserError(_("details[%(index)s] must be an object.") % {"index": index})
            product = self._resolve_owner_product(owner, detail.get("product_code"))
            if definition["kind"] in {"inbound", "outbound"}:
                prepared.append({
                    "product_id": product.id,
                    "quantity": detail.get("quantity"),
                    "remark": detail.get("remark") or False,
                })
            elif definition["kind"] == "transfer":
                source = self._resolve_internal_location(detail.get("source_location"), warehouse)
                destination = self._resolve_internal_location(detail.get("destination_location"), warehouse)
                prepared.append({
                    "product_id": product.id,
                    "quantity": detail.get("quantity"),
                    "source_location_id": source.id,
                    "destination_location_id": destination.id,
                })
            else:
                location = self._resolve_internal_location(detail.get("location"), warehouse)
                lot = self._resolve_lot(detail.get("lot_name"), product, warehouse)
                package = self._resolve_package(detail.get("package_code"), warehouse)
                prepared.append({
                    "product_id": product.id,
                    "location_id": location.id,
                    "lot_id": lot.id if lot else False,
                    "package_id": package.id if package else False,
                    "counted_quantity": detail.get("counted_quantity"),
                    "remark": detail.get("remark") or False,
                })
        return prepared

    @api.model
    def _resolve_internal_location(self, complete_name, warehouse):
        """仅解析当前仓库树下的内部库位，阻止跨仓库移位或盘点。"""
        if not isinstance(complete_name, str) or not complete_name.strip():
            raise UserError(_("A non-empty internal location name is required."))
        locations = self.env["stock.location"].search([
            ("complete_name", "=", complete_name), ("usage", "=", "internal"),
            ("id", "child_of", warehouse.view_location_id.id),
        ], limit=2)
        if len(locations) != 1:
            raise UserError(_("Internal location %(location)s is not unique inside this warehouse.") % {
                "location": complete_name,
            })
        return locations

    @api.model
    def _resolve_lot(self, lot_name, product, warehouse):
        """按实际产品和当前公司解析已存在的 Lot/Serial，不创建库存身份。"""
        if not lot_name:
            return False
        lot = self.env["stock.lot"].search([
            ("name", "=", lot_name), ("product_id", "=", product.id),
            ("company_id", "in", [False, warehouse.company_id.id]),
        ], limit=2)
        if len(lot) != 1:
            raise UserError(_("Lot/Serial %(lot)s was not found for the selected product.") % {"lot": lot_name})
        return lot

    @api.model
    def _resolve_package(self, package_name, warehouse):
        """按原生 Package 名称解析当前公司的托盘记录。"""
        if not package_name:
            return False
        package = self.env["stock.quant.package"].search([
            ("name", "=", package_name), ("company_id", "in", [False, warehouse.company_id.id]),
        ], limit=2)
        if len(package) != 1:
            raise UserError(_("Package %(package)s was not found in this company.") % {"package": package_name})
        return package

    @api.model
    def _process_order(self, endpoint_code, payload, context):
        """在单一 ORM 事务中创建、修改或取消一类标准订单。"""
        definition = _ORDER_DEFINITIONS[endpoint_code]
        action = payload.get("action")
        if action in {"create", "update"}:
            missing = []
            if not isinstance(payload.get("details"), list) or not payload["details"]:
                missing.append("details")
            if definition["category_field"] and action == "create" and not payload.get(
                definition["category_code_field"]
            ):
                missing.append(definition["category_code_field"])
            if missing:
                raise self.env["wd.api.core.error"].sudo().make_error(
                    "REQ01", fields=missing, details="action-specific required fields: %s" % ", ".join(missing),
                )
        project, owner, warehouse = self._resolve_project_scope(payload, context)
        order_model = self.env[definition["order_model"]].with_company(project.company_id)
        domain = [("company_id", "=", project.company_id.id), ("reference", "=", payload.get("reference"))]
        orders = order_model.search(domain, limit=2)
        if len(orders) > 1:
            raise UserError(_("The external reference is not unique in the selected company."))
        order = orders[:1]
        if action == "create":
            if order:
                raise UserError(_("An order with reference %(reference)s already exists.") % {
                    "reference": payload.get("reference"),
                })
            prepared_lines = self._prepare_order_lines(endpoint_code, payload, owner, warehouse)
            category = self._resolve_category(definition, payload, project)
            values = {
                "reference": payload["reference"],
                "company_id": project.company_id.id,
                "project_id": project.id,
                "warehouse_id": warehouse.id,
                "order_date": payload.get("order_date") or fields.Date.context_today(self),
                "remark": payload.get("remark") or False,
            }
            if definition["category_field"]:
                values[definition["category_field"]] = category.id
            order = order_model.create(values)
            self.env[definition["line_model"]].create([
                {"order_id": order.id, **line_values} for line_values in prepared_lines
            ])
        elif action == "update":
            order = self._require_scoped_order(order, project, owner, warehouse, payload)
            if order.state != "draft":
                raise UserError(_("Only draft orders without warehouse work can be updated."))
            prepared_lines = self._prepare_order_lines(endpoint_code, payload, owner, warehouse)
            category = self._resolve_category(definition, payload, project, existing=order)
            values = {
                "order_date": payload.get("order_date") or order.order_date,
                "remark": payload.get("remark") or False,
            }
            if definition["category_field"]:
                values[definition["category_field"]] = category.id
            order.write(values)
            old_lines = order[definition["lines_field"]]
            if old_lines:
                old_lines.unlink()
            self.env[definition["line_model"]].create([
                {"order_id": order.id, **line_values} for line_values in prepared_lines
            ])
        elif action == "cancel":
            order = self._require_scoped_order(order, project, owner, warehouse, payload)
            order.action_cancel()
        else:
            raise UserError(_("action must be create, update or cancel."))

        return {
            "order_type": definition["kind"],
            "action": action,
            "reference": order.reference,
            "order_number": order.name,
            "state": order.state,
        }

    @api.model
    def _require_scoped_order(self, order, project, owner, warehouse, payload):
        """确认已存在订单完整匹配授权项目、货主和仓库。"""
        if not order:
            raise UserError(_("No order with reference %(reference)s exists in this company.") % {
                "reference": payload.get("reference"),
            })
        if order.project_id != project or order.owner_id != owner or order.warehouse_id != warehouse:
            raise AccessError(_("The order does not match the authorized project, owner and warehouse."))
        return order

    @api.model
    def _upsert_product(self, payload, context):
        """按 Owner Product Code 创建或更新原生模板/变体及其货主映射。"""
        project, owner, _warehouse = self._resolve_project_scope(payload, context, require_warehouse=False)
        if project.wd_owner_id != owner:
            raise UserError(_("The product owner must match the authorized project owner."))
        uoms = self.env["uom.uom"].search([
            ("name", "=", payload.get("uom_name")), ("active", "=", True),
        ], limit=2)
        if len(uoms) != 1:
            raise UserError(_("Unit of Measure %(uom)s is not uniquely configured.") % {
                "uom": payload.get("uom_name"),
            })
        mapping_model = self.env["wd.master.owner.product"].with_context(active_test=False)
        mappings = mapping_model.search([
            ("owner_id", "=", owner.id), ("owner_product_code", "=", payload["product_code"]),
        ], limit=2)
        if len(mappings) > 1:
            raise UserError(_("Owner Product Code is not unique."))

        product_values = {
            "name": payload["product_name"],
            "default_code": payload["product_code"],
            "type": "consu",
            "is_storable": True,
            "tracking": payload["tracking"],
            "uom_id": uoms.id,
            "uom_po_id": uoms.id,
            "active": True,
        }
        if mappings:
            mapping = mappings
            template = mapping.product_id.product_tmpl_id
            template.with_company(project.company_id).write(product_values)
            mapping.write({
                "owner_product_name": payload["product_name"],
                "active": True,
            })
            operation = "updated"
        else:
            template = self.env["product.template"].with_company(project.company_id).create(product_values)
            mapping = self.env["wd.master.owner.product"].create({
                "owner_id": owner.id,
                "owner_product_code": payload["product_code"],
                "product_id": template.product_variant_id.id,
                "owner_product_name": payload["product_name"],
                "active": True,
            })
            operation = "created"
        return {
            "owner_code": owner.wd_owner_code,
            "product_code": mapping.owner_product_code,
            "product_name": mapping.owner_product_name,
            "tracking": mapping.product_id.tracking,
            "operation": operation,
        }

    @api.model
    def _query_physical_inventory(self, payload, context):
        """读取实际 Quant 数量并保持预留量原值，不写业务记录或幂等缓存。"""
        project, owner, warehouse = self._resolve_project_scope(payload, context)
        mapping_domain = [("owner_id", "=", owner.id), ("active", "=", True)]
        product_code = payload.get("product_code")
        if product_code:
            mapping_domain.append(("owner_product_code", "=", product_code))
        mappings = self.env["wd.master.owner.product"].search(mapping_domain, order="owner_product_code, id")
        if product_code and not mappings:
            raise UserError(_("Product %(code)s is not mapped to this owner.") % {"code": product_code})
        code_by_product = {}
        for mapping in mappings:
            if mapping.product_id.id in code_by_product and code_by_product[mapping.product_id.id] != mapping.owner_product_code:
                raise UserError(_("Multiple owner product codes map to one Odoo product variant."))
            code_by_product[mapping.product_id.id] = mapping.owner_product_code

        quant_domain = [
            ("company_id", "=", project.company_id.id),
            ("owner_id", "=", owner.id),
            ("location_id", "child_of", warehouse.view_location_id.id),
            ("location_id.usage", "=", "internal"),
            ("product_id", "in", list(code_by_product)),
            ("quantity", "!=", 0),
        ]
        quants = self.env["stock.quant"].search(quant_domain, order="product_id, location_id, package_id, lot_id, id")
        items = []
        grouped = {}
        for quant in quants:
            if quant.product_id.id not in code_by_product:
                raise UserError(_("Physical stock exists for an owner product without an active external code."))
            key = (quant.product_id.id, quant.location_id.id, quant.package_id.id, quant.lot_id.id)
            if key not in grouped:
                grouped[key] = {
                    "product_code": code_by_product[quant.product_id.id],
                    "product_name": quant.product_id.display_name,
                    "uom_name": quant.product_uom_id.name,
                    "location_name": quant.location_id.complete_name,
                    "package_code": quant.package_id.name or None,
                    "lot_name": quant.lot_id.name or None,
                    "quantity": 0.0,
                }
            grouped[key]["quantity"] += quant.quantity
        items = sorted(grouped.values(), key=lambda item: (
            item["product_code"], item["location_name"], item["package_code"] or "", item["lot_name"] or "",
        ))
        return {
            "project_code": project.wd_code,
            "owner_code": owner.wd_owner_code,
            "warehouse_code": warehouse.code,
            "items": items,
        }

    @api.model
    def _error(self, code, details):
        """委托 Core Error Catalog 生成统一公开消息及内部诊断。"""
        return self.env["wd.api.core.error"].sudo().make_error(code, details=details)
