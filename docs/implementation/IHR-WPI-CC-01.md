# IHR-WPI-CC-01：基础模块、身份与 Scope

| 项目 | 内容 |
|---|---|
| 工作包 | WPI-CC-01 — 基础模块、身份与 Scope |
| 状态 | **Closed — 原验收要求全部满足** |
| 日期 | 2026-12-04 |
| 模块 | `wd_warehouse_partner_integration 18.0.1.0.4` |
| 数据库 | `odoo18ce_api`；隔离验收库 `odoo18ce_wpi_cc01_clean_20261204_0844` |
| 冻结依据 | WPI SRS v1.0.0、TDD v1.0、Warehouse Partner API Contract v1.0、Implementation Plan v1.0 |
| 验收记录 | [ATR-WPI-CC-01](./ATR-WPI-CC-01.md) |

## 实施内容

1. 新建独立 addon `wd_warehouse_partner_integration`，依赖 `wd_api_integration_core`、`wd_master_data`、`wd_order_management` 和 Odoo 原生 `stock`；没有把 WPI 业务代码放入 Core 或 Order Management。
2. 通过 `_inherit = "wd.api.core.api.user"` 添加可空 `business_type` Selection：`customer`、`warehouse_partner`。留空保留 API Core 通用用户用途；管理界面通过继承 Core API User 表单显示该字段。
3. Addon 首次安装时通过 `post_init_hook` 调用 Core Registry Provider 同步，确保 WH Endpoint 在安装后立即可用；同时仅将已有 IN01–IN06 Endpoint 的未分类 API User 归类为 Customer。迁移不写入或轮换凭据、不撤销 Token，也不改变 Endpoint、Scope、Execution User 或 Active 配置。
4. 通过继承 `wd.api.core.token.authenticate()` 扩展业务身份边界。Core 仍负责 Token、Endpoint、HTTP 路径/Method 和 Scope 校验；WPI 仅阻止 Customer 调用 WH01–WH08、Warehouse Partner 调用 IN01–IN06，并要求 WH01–WH08 必须为 Warehouse Partner 身份。其他通用 Endpoint 不受 WPI 角色扩展限制。
5. 在 `config/api_core/registry.json` 声明八个 Endpoint：WH01–WH04 为 GET，WH05–WH08 为 POST；均使用 `scope_type="project"`，路径和 Method 与 Frozen API Contract 一致。没有添加 Event Type、Webhook Subscription、合作仓 Webhook 路由或 Delivery。
6. 建立八个认证授权 HTTP 入口。Core 认证和 Scope 检查通过后返回 HTTP 501 `NOT_IMPLEMENTED`，并用 Core API Log 记为 error；认证/授权失败复用 Core `AUTH01` / `AUTH02` 错误结构及 API Log。没有调用业务 Handler、读取业务对象、创建订单/Fact、修改库存或发布 Event。
7. 增加真实 `HttpCase` 验证：覆盖八个路由、Endpoint 路径/Method/Scope 元数据、Token 和身份边界、未授权 Scope、同一 Partner 对多个 Project Scope 的复用、通用 Endpoint 兼容、Customer API User 升级数据保留，以及 501 响应没有业务副作用。

## 变更文件

- `mymodules/wd_warehouse_partner_integration/__manifest__.py`
- `mymodules/wd_warehouse_partner_integration/__init__.py`
- `mymodules/wd_warehouse_partner_integration/hooks.py`
- `mymodules/wd_warehouse_partner_integration/config/api_core/registry.json`
- `mymodules/wd_warehouse_partner_integration/controllers/api.py`
- `mymodules/wd_warehouse_partner_integration/controllers/__init__.py`
- `mymodules/wd_warehouse_partner_integration/models/api_user.py`
- `mymodules/wd_warehouse_partner_integration/models/api_token.py`
- `mymodules/wd_warehouse_partner_integration/models/__init__.py`
- `mymodules/wd_warehouse_partner_integration/views/api_user_views.xml`
- `mymodules/wd_warehouse_partner_integration/tests/test_wpi_foundation.py`
- `mymodules/wd_warehouse_partner_integration/tests/__init__.py`
- `docs/warehouse_partner_integration/WPI-CC-01.md`
- `docs/implementation/ATR-WPI-CC-01.md`
- `docs/wd_api_integration_core/PROJECT_CONTEXT.md`

## 实施与验收结果

- 主体实施的 WPI 模块版本 `18.0.1.0.3` 已安装到现有隔离开发库和专用验收库；关闭补充升级至 `18.0.1.0.4` 并在两个数据库完成升级。Odoo ORM 核实八个 WH Endpoint 均已注册且 `protocol_available=True`。
- WPI 真实 HTTP/身份测试 9 项、Order Management/Customer API 组件回归 18 项、Core 独立回归 67 项通过，均为 0 failed、0 error。最终执行命令与日志见 [ATR-WPI-CC-01](./ATR-WPI-CC-01.md)。
- 现有两个 Customer API User 升级前后的凭据指纹、Token、Endpoint、Scope、Execution User 和 Active 状态完全一致，迁移后业务类型为 `customer`。
- Project Owner/Warehouse/Company、四类订单 Project/Warehouse 关系及 Active Project Scope Key 只读核查未发现异常。
- 8099 上既有服务保持运行；本地 `/web/login` 返回 HTTP 200，未认证 WH01 返回 HTTP 401 `AUTH01`。XML-RPC 应用用户登录不可用；模块通过 CLI 安装/升级，未重置用户凭据。

## 范围边界

- 没有修改 `wd_api_integration_core`、`wd_master_data` 或 `wd_order_management` 源码。
- 没有实现 WH01–WH08 业务查询、Fact、订单同步、库存处理或后续 CC 的数据模型。
- 没有新增合作仓 Webhook；现有 HTTP Mock 仅用于 Customer Webhook 后续闭环验证。
- 没有执行完整业务 HVR，也没有启动 CC-02 至 CC-07。

## CC-01 关闭补充（2026-12-04）

针对验收复核发现的 Customer Scope 基数缺口，WPI addon 现对 `business_type=customer` 的 API User 执行单 Project Scope 配置校验；WPI 认证也拒绝存在遗留多 Project Scope 的 Customer Endpoint 请求。安装迁移通过受限 context 保留原有 Scope 关联，不改变 Core 全局 Scope 语义，也不限制 Warehouse Partner 多 Project Scope 或 API Core 通用用户。模块版本升至 `18.0.1.0.4`。

新增行为测试覆盖 Customer 第二 Project Scope 拒绝、遗留多 Scope Customer 迁移后拒绝访问、Partner Scope 撤销后真实 HTTP 即时拒绝、Execution User 的 Order ACL/Record Rule、Project/Owner/Warehouse 对象映射拒绝，以及测试 Scope/API User 初始化—清理—再初始化。详见 [ATR-WPI-CC-01 §7](./ATR-WPI-CC-01.md#7-补充验证与关闭结论2026-12-04)。

定向执行结果：WPI 12 tests、Core Execution User 单项 1 test、Master Data 重复初始化单项 1 test，均 0 failed、0 error；另在 `odoo18ce_api` 成功升级并 ORM 核实版本 `18.0.1.0.4`。既有 Customer/Order Management 18 项和 Core 67 项回归证据复用，不重复运行。无完整 HVR；HVR 仍由 CC-07 负责。**CC-01 已关闭。**
