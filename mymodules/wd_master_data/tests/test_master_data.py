from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWdMasterData(TransactionCase):
    """验证主数据角色、关联约束、权限和标准 demo 数据的实际行为。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner_model = cls.env["res.partner"]
        cls.owner_a = cls.partner_model.create(
            {"name": "CC05 Test Owner A", "wd_is_owner": True, "wd_owner_code": " CC05-OA "}
        )
        cls.owner_b = cls.partner_model.create(
            {"name": "CC05 Test Owner B", "wd_is_owner": True, "wd_owner_code": "CC05-OB"}
        )
        cls.customer = cls.partner_model.create(
            {
                "name": "CC05 Test Customer",
                "wd_is_customer": True,
                "wd_customer_code": " CC05-CUST ",
            }
        )
        cls.category = cls.env["product.category"].create({"name": "CC05 Test Category"})
        cls.product_a = cls.env["product.template"].create(
            {
                "name": "CC05 Test Product A",
                "type": "consu",
                "is_storable": True,
                "tracking": "none",
                "categ_id": cls.category.id,
            }
        ).product_variant_id
        cls.product_b = cls.env["product.template"].create(
            {
                "name": "CC05 Test Product B",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "categ_id": cls.category.id,
            }
        ).product_variant_id

    def test_partner_codes_are_normalized_and_role_checked(self):
        """客户/货主代码去空白，重复代码及未启用角色的代码必须拒绝。"""
        self.assertEqual(self.owner_a.wd_owner_code, "CC05-OA")
        self.assertEqual(self.customer.wd_customer_code, "CC05-CUST")
        with self.assertRaises(ValidationError):
            self.partner_model.create(
                {"name": "Duplicate Owner", "wd_is_owner": True, "wd_owner_code": "CC05-OA"}
            )
        with self.assertRaises(ValidationError):
            self.partner_model.create(
                {"name": "Unmarked Owner", "wd_owner_code": "CC05-UNMARKED"}
            )
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self.owner_b.write({"wd_owner_code": "CC05-OA"})
        self.assertEqual(self.owner_b.wd_owner_code, "CC05-OB")
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                (self.owner_a | self.owner_b).write({"wd_owner_code": "CC05-BULK"})
        self.assertEqual(self.owner_a.wd_owner_code, "CC05-OA")
        self.assertEqual(self.owner_b.wd_owner_code, "CC05-OB")

    def test_owner_product_code_is_scoped_by_owner(self):
        """相同货主产品代码可跨货主复用，同一货主内重复映射必须拒绝。"""
        mapping_model = self.env["wd.master.owner.product"]
        map_a = mapping_model.create(
            {
                "owner_id": self.owner_a.id,
                "owner_product_code": "SHARED-SKU",
                "product_id": self.product_a.id,
            }
        )
        map_b = mapping_model.create(
            {
                "owner_id": self.owner_b.id,
                "owner_product_code": "SHARED-SKU",
                "product_id": self.product_b.id,
            }
        )
        self.assertNotEqual(map_a.product_id, map_b.product_id)
        with self.assertRaises(ValidationError):
            mapping_model.create(
                {
                    "owner_id": self.owner_a.id,
                    "owner_product_code": "SHARED-SKU",
                    "product_id": self.product_b.id,
                }
            )
        with self.assertRaises(ValidationError):
            mapping_model.create(
                {
                    "owner_id": self.customer.id,
                    "owner_product_code": "INVALID-OWNER",
                    "product_id": self.product_a.id,
                }
            )
        editable = mapping_model.create(
            {
                "owner_id": self.owner_a.id,
                "owner_product_code": "SECOND-SKU",
                "product_id": self.product_a.id,
            }
        )
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                editable.write({"owner_product_code": "SHARED-SKU"})
        self.assertEqual(editable.owner_product_code, "SECOND-SKU")

    def test_project_relations_validate_roles_and_company(self):
        """项目必须引用已标记的客户/货主，仓库公司必须匹配项目公司。"""
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.company.id)], limit=1
        )
        self.assertTrue(warehouse, "The stock dependency should provide a warehouse.")
        project = self.env["project.project"].create(
            {
                "name": "CC05 Valid Project",
                "company_id": self.company.id,
                "wd_code": "CC05-PROJECT-VALID",
                "wd_customer_id": self.customer.id,
                "wd_owner_id": self.owner_a.id,
                "wd_warehouse_id": warehouse.id,
            }
        )
        self.assertEqual(project.wd_warehouse_id, warehouse)
        with self.assertRaises(ValidationError):
            self.env["project.project"].create(
                {
                    "name": "CC05 Duplicate Project Code",
                    "company_id": self.company.id,
                    "wd_code": "CC05-PROJECT-VALID",
                }
            )
        editable_project = self.env["project.project"].create(
            {"name": "CC05 Editable Project", "wd_code": "CC05-PROJECT-EDIT"}
        )
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                editable_project.write({"wd_code": "CC05-PROJECT-VALID"})
        self.assertEqual(editable_project.wd_code, "CC05-PROJECT-EDIT")
        with self.assertRaises(ValidationError):
            self.env["project.project"].create(
                {
                    "name": "CC05 Invalid Owner Project",
                    "company_id": self.company.id,
                    "wd_customer_id": self.customer.id,
                    "wd_owner_id": self.customer.id,
                }
            )
        other_company = self.env["res.company"].create({"name": "CC05 Other Company"})
        other_warehouse = self.env["stock.warehouse"].create(
            {"name": "CC05 Other Warehouse", "code": "C05WH", "company_id": other_company.id}
        )
        with self.assertRaises(UserError):
            with self.env.cr.savepoint():
                self.env["project.project"].create(
                    {
                        "name": "CC05 Wrong Company Warehouse",
                        "company_id": self.company.id,
                        "wd_warehouse_id": other_warehouse.id,
                    }
                )

    def test_document_category_operation_direction(self):
        """收发类别代码在公司与方向内唯一，错误作业方向不能关联。"""
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.company.id)], limit=1
        )
        category_model = self.env["wd.master.document.category"]
        receipt = category_model.create(
            {
                "name": "CC05 Receipt",
                "code": "CC05-RECEIPT",
                "direction": "inbound",
                "company_id": self.company.id,
                "operation_type_id": warehouse.in_type_id.id,
            }
        )
        self.assertEqual(receipt.operation_type_id.code, "incoming")
        with self.assertRaises(ValidationError):
            category_model.create(
                {
                    "name": "CC05 Wrong Direction",
                    "code": "CC05-WRONG",
                    "direction": "inbound",
                    "company_id": self.company.id,
                    "operation_type_id": warehouse.out_type_id.id,
                }
            )
        other_company = self.env["res.company"].create({"name": "CC05 Category Company"})
        other_warehouse = self.env["stock.warehouse"].create(
            {"name": "CC05 Category Warehouse", "code": "C05CT", "company_id": other_company.id}
        )
        with self.assertRaises(UserError):
            with self.env.cr.savepoint():
                category_model.create(
                    {
                        "name": "CC05 Wrong Company Category",
                        "code": "CC05-COMPANY",
                        "direction": "inbound",
                        "company_id": self.company.id,
                        "operation_type_id": other_warehouse.in_type_id.id,
                    }
                )
        with self.assertRaises(ValidationError):
            category_model.create(
                {
                    "name": "CC05 Duplicate Receipt",
                    "code": "CC05-RECEIPT",
                    "direction": "inbound",
                    "company_id": self.company.id,
                }
            )
        editable = category_model.create(
            {
                "name": "CC05 Editable Receipt",
                "code": "CC05-RECEIPT-EDIT",
                "direction": "inbound",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                editable.write({"code": "CC05-RECEIPT"})
        self.assertEqual(editable.code, "CC05-RECEIPT-EDIT")

    def test_master_data_user_can_read_but_cannot_manage_owner_mapping(self):
        """普通主数据用户可查看映射，但不能绕过只读 ACL 创建或修改。"""
        mapping = self.env["wd.master.owner.product"].create(
            {
                "owner_id": self.owner_a.id,
                "owner_product_code": "CC05-READONLY",
                "product_id": self.product_a.id,
            }
        )
        group = self.env.ref("wd_master_data.group_master_data_user")
        project_user_group = self.env.ref("project.group_project_user")
        user = self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "CC05 Read Only User",
                "login": "cc05-readonly-user",
                "groups_id": [(6, 0, [group.id, project_user_group.id])],
            }
        )
        user_mapping_model = self.env["wd.master.owner.product"].with_user(user)
        self.assertEqual(user_mapping_model.search_count([("id", "=", mapping.id)]), 1)
        root_menu = self.env.ref("wd_master_data.menu_wd_master_root")
        self.assertTrue(
            self.env["ir.ui.menu"].with_user(user).search_count([("id", "=", root_menu.id)])
        )
        company_menu = self.env.ref("wd_master_data.menu_wd_master_companies")
        self.assertFalse(
            self.env["ir.ui.menu"].with_user(user).search_count([("id", "=", company_menu.id)])
        )
        self.assertTrue(self.env["ir.ui.menu"].search_count([("id", "=", company_menu.id)]))
        with self.assertRaises(AccessError):
            user_mapping_model.create(
                {
                    "owner_id": self.owner_a.id,
                    "owner_product_code": "CC05-FORBIDDEN",
                    "product_id": self.product_a.id,
                }
            )
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                user_partner = self.partner_model.with_user(user).browse(self.owner_a.id)
                user_partner.write({"wd_owner_code": "CC05-USER-WRITE"})
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                self.partner_model.with_user(user).create(
                    {
                        "name": "CC05 User Cannot Create Owner",
                        "wd_is_owner": True,
                        "wd_owner_code": "CC05-USER-CREATE",
                    }
                )
        manager_group = self.env.ref("wd_master_data.group_master_data_manager")
        manager = self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "CC05 Manager",
                "login": "cc05-manager-user",
                "groups_id": [(6, 0, [manager_group.id])],
            }
        )
        manager_owner = self.partner_model.with_user(manager).browse(self.owner_a.id)
        manager_owner.write({"wd_owner_code": "CC05-OA-MANAGED"})
        self.assertEqual(manager_owner.wd_owner_code, "CC05-OA-MANAGED")
        project = self.env["project.project"].create({"name": "CC05 Protected Project"})
        user_project = self.env["project.project"].with_user(user).browse(project.id)
        with self.assertRaises(AccessError):
            with self.env.cr.savepoint():
                user_project.write({"wd_code": "CC05-USER-PROJECT-CODE"})

    def test_standard_demo_data_and_mapping_initializer_are_repeatable(self):
        """demo 数据展示原生仓库配置与追踪等级，映射重入不产生重复记录。"""
        owner_a = self.env.ref("wd_master_data.demo_owner_a")
        owner_b = self.env.ref("wd_master_data.demo_owner_b")
        warehouse_a = self.env.ref("wd_master_data.demo_warehouse_a")
        warehouse_b = self.env.ref("wd_master_data.demo_warehouse_b")
        project_a = self.env.ref("wd_master_data.demo_project_a")
        project_b = self.env.ref("wd_master_data.demo_project_b")
        self.assertEqual(project_a.wd_owner_id, owner_a)
        self.assertEqual(project_b.wd_owner_id, owner_b)
        self.assertNotEqual(warehouse_a, warehouse_b)
        for warehouse in (warehouse_a, warehouse_b):
            self.assertEqual(warehouse.reception_steps, "one_step")
            self.assertEqual(warehouse.delivery_steps, "ship_only")
            self.assertEqual(warehouse.in_type_id.code, "incoming")
            self.assertEqual(warehouse.out_type_id.code, "outgoing")
            self.assertEqual(warehouse.int_type_id.code, "internal")
        self.assertEqual(self.env.ref("wd_master_data.demo_product_lot").tracking, "lot")
        self.assertEqual(self.env.ref("wd_master_data.demo_product_serial").tracking, "serial")

        mapping_model = self.env["wd.master.owner.product"]
        before = mapping_model.search_count(
            [("owner_id", "in", [owner_a.id, owner_b.id]), ("owner_product_code", "=", "MD-SHARED-001")]
        )
        mapping_model._initialize_standard_demo_mappings()
        after = mapping_model.search_count(
            [("owner_id", "in", [owner_a.id, owner_b.id]), ("owner_product_code", "=", "MD-SHARED-001")]
        )
        self.assertEqual((before, after), (2, 2))

        demo_products = self.env["product.template"].search(
            [("name", "like", "WDMD %")]
        ).product_variant_id
        self.assertFalse(
            self.env["stock.quant"].search_count([("product_id", "in", demo_products.ids)]),
            "Master data initialization must not create inventory balances.",
        )
        self.assertFalse(
            self.env["stock.picking"].search_count(
                [("origin", "like", "WDMD %")]
            ),
            "Master data initialization must not create warehouse operations.",
        )
