# IHR-WPI-CC-02：只读库存与订单查询

| 项目 | 内容 |
|---|---|
| 工作包 | WPI-CC-02 — WH01、WH02、WH04 |
| 状态 | **Implemented — 提交验收** |
| 日期 | 2026-12-04 |
| 模块版本 | `wd_warehouse_partner_integration 18.0.1.0.5` |
| 开发库 | `odoo18ce_api` |
| 隔离验收库 | `odoo18ce_wpi_cc01_clean_20261204_0844` |
| 验收记录 | [ATR-WPI-CC-02](./ATR-WPI-CC-02.md) |
| 冻结 CC | [WPI-CC-02](../warehouse_partner_integration/WPI-CC-02.md) |

## 实施交付

1. WH01、WH02、WH04 的 GET 请求现通过 Core Inbound Pipeline 执行 Required/Type 校验、限流、Execution User 环境、Core API Log 和统一 Envelope。没有 Idempotency-Key 要求；三个 Endpoint 使用已有 Core repeatable 查询策略。
2. 新增普通 Python `WarehousePartnerReadService`，不注册 Odoo 模型或数据库表。服务通过现有 `wd.order.api.service._resolve_project_scope()` 和 `_query_physical_inventory()` 复用 Project→Owner/Warehouse 校验及 Owner+Warehouse 实际库存查询。
3. WH01 精确执行 `product_code`、`location`、`lot_name`、`package_code` 过滤；按 Product/Location/Package/Lot 稳定排序；以 HMAC 签名 Keyset Cursor 绑定 API User、Project、过滤项及页大小。静态数据集的多页 HTTP 测试确认无重复和遗漏。
4. WH02 对 Product、Warehouse 内部 Location、Lot、Package 逐维度匹配。请求省略 Lot 或 Package 时只匹配对应 null 维度；无命中返回 `item:null`。
5. WH04 以固定映射查询四类现有订单并同时限制 Project、Owner、Warehouse、Company；不存在与越权对象使用同一 `BUS01` 公开错误。共享 `serialize_order()` 输出订单计划行和既有成功 Operation 摘要，为后续 WH03 复用。
6. HTTP 集成测试覆盖 WH01/02/04 读取无订单、Operation、Quant、Event 写入；缺失 Execution User ACL 被 Core `AUTH02` 拒绝。其他 Endpoint 仍使用明确 501，不返回虚假业务成功。

## 变更文件

- `mymodules/wd_warehouse_partner_integration/__init__.py`
- `mymodules/wd_warehouse_partner_integration/__manifest__.py`
- `mymodules/wd_warehouse_partner_integration/controllers/api.py`
- `mymodules/wd_warehouse_partner_integration/services/__init__.py`
- `mymodules/wd_warehouse_partner_integration/services/read_service.py`
- `mymodules/wd_warehouse_partner_integration/config/api_core/field_rules.json`
- `mymodules/wd_warehouse_partner_integration/config/api_core/idempotency_rules.json`
- `mymodules/wd_warehouse_partner_integration/tests/test_wpi_foundation.py`
- `docs/warehouse_partner_integration/WPI-CC-02.md`
- `docs/implementation/ATR-WPI-CC-02.md`
- `docs/implementation/IHR-WPI-CC-02.md`
- `docs/wd_api_integration_core/PROJECT_CONTEXT.md`

## 继续工作的交接点

- WH03 尚未实现；下一工作包仍按冻结 Implementation Plan 评审与启动，不在本次实现中预做 Handler 或 Change Journal。
- WH04 `serialize_order()` 可由后续 WH03 调用，后续 CC 若新增外部操作员/Operation Fact 字段，可扩展该序列化函数，同时保持现有 Customer 协议不变。
- WH01 Cursor 的保留期和过期恢复未在 Frozen Contract 中规定；本实现不增加业务期限。Odoo `admin_passwd` 更换会使旧签名游标失效。
- 既有 Operation 不含外部 `operator_code`；无可证实的实际详情时分别输出 null/空列表，不映射内部用户或订单计划数据冒充外部作业事实。

## 验收证据

- WPI 实际 HTTP 集成：16 项测试，0 failed、0 error，日志 `/tmp/wpi_cc02_queries_final.log`。
- Customer IN01–IN06 / IN06 库存查询定向回归：1 项测试，0 failed、0 error，日志 `/tmp/wpi_cc02_customer_in06_targeted.log`。
- Odoo CLI 开发库升级日志：`/tmp/wpi_cc02_upgrade_odoo18ce_api.log`；ORM 核实两个目标数据库版本为 `18.0.1.0.5`，八个 WH Endpoint 仍可用。
- 完整 HVR、WH03、WH05–WH08、CC-03–CC-07 和 Developer Portal 发布均未执行。
