# WPI-CC-01：基础模块、身份与 Scope/环境准备

## 工作包状态

| 项目 | 内容 |
|---|---|
| 项目基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md)、[TDD v1.0 Frozen](TDD_Warehouse_Partner_Integration_v1.0_Frozen.md)、[Warehouse Partner API Contract v1.0 Frozen](WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md)、[Implementation Plan v1.0 Frozen](IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v1.0_Frozen.md) |
| 状态 | **Closed — 验收通过** |
| 实施状态 | **已实施并关闭** |
| 所属模块 | `wd_warehouse_partner_integration 18.0.1.0.4` |
| 上游依赖 | `wd_api_integration_core`、`wd_master_data`、`wd_order_management`、Odoo 原生库存模块 |
| 范围 | 模块骨架、API User 业务类型、Endpoint 边界、Core Scope 配置、项目数据检查、集成环境及可重复测试数据准备 |
| 不在本包 | WH01–WH08 业务实现、Order Change Journal、Fact 节点处理、完整 HVR、Portal 发布 |

> 本文已按评审结论冻结。CC-01 只注册 WH01–WH08 并验证认证/授权基础，不实现业务接口。未实现的业务请求明确返回 HTTP 501，不返回模拟业务成功。

## 1. 目标

为后续 WPI-CC-02 至 CC-07 提供可安装的独立模块边界、可验证的 API 身份和 Project Scope 基础、以及可重复初始化的组件集成环境。两类 API User 继续复用 Core 身份、Endpoint 授权和 Scope；不新建 WPI 授权关系模型。

## 2. 冻结要求

- 新模块名固定为 `wd_warehouse_partner_integration`，依赖 Core、Master Data、Order Management 及必要 Odoo 原生模块。
- WPI addon 继承扩展 Core API User，增加可空 `business_type`，允许 `customer`、`warehouse_partner` 或空值（Core 通用 API User）。安装时只将已配置 IN01–IN06 的既有未分类 Customer 用户归类为 `customer`；不改写凭据、Token、Endpoint、Scope 或 Execution User。通用 Core 用户不受 WPI 身份限制。
- `customer` 类型不得调用 WH01–WH08，`warehouse_partner` 类型不得调用 IN01–IN06；未分类 Core API User 的既有通用行为保持不变，其他通用 Endpoint 不受 WPI 角色限制。WH01–WH08 仅接受 `warehouse_partner` 身份。授权仍以 Core `endpoint_ids` 和 `scope_ids` 为准；Customer 单 Project 与 Partner 多 Project 使用既有 Scope 配置表达，不新建授权关系或全局 Core 约束。
- 一次业务请求只使用一个 Project Scope。WPI 仍须校验 Project、Owner、Warehouse、订单和库存真实归属；Core 不查询业务对象。
- API 身份授权与关联 Execution User 的 Odoo ACL/Record Rule 同时生效。禁止默认使用超级用户或以 `sudo()` 绕过业务对象权限。
- 不改变现有 Customer 请求、响应、业务功能及 Webhook 对客协议。

## 3. 范围与交付

### 3.1 模块和身份基础

- 创建可安装的独立 addon 骨架及依赖声明；不得将 WPI 业务代码放入 Core 或 Customer Adapter。
- 为 API User 提供业务类型管理字段和可理解的管理界面/校验。
- 在 WPI addon 的 Core Registry 配置中注册 WH01–WH08 Endpoint 元数据，并提供认证/授权适配入口；认证授权通过后返回明确 HTTP 501 `NOT_IMPLEMENTED`。不调用业务 Pipeline Handler，不实现查询或 Fact，不返回虚假成功。
- 增加 Endpoint 类型边界校验：Customer 用户不能调用 WH Endpoint，Warehouse Partner 用户不能调用 IN Endpoint；越界使用统一 Core `AUTH02`。
- 使用已有 Core Scope 表达 Project 授权；Partner 多 Project 不新增映射表。
- WPI Registry 不声明新 Event Type、不新增 Webhook Subscription/Delivery 或合作仓 Webhook 路由。HTTP Mock Webhook 接收端仅供后续 Customer Webhook 闭环测试使用。

### 3.2 项目数据质量只读检查

盘点 Master Data 与订单现有数据，输出缺失/不一致记录清单：

- Project 是否有唯一有效 Owner 与 Warehouse；
- Project Company 与 Warehouse Company 是否一致；
- 四类订单是否唯一关联一个 Project，并且订单 Warehouse 符合 Project Warehouse；
- 是否存在无效/重复 Project Scope Key。

本 CC 不自动猜测、迁移或修改存在冲突的业务数据。发现影响授权的异常时，在 CC 记录具体对象、字段和影响，请业务负责人决定数据修复方式。

### 3.3 环境及测试数据准备

在 CC-01 内准备独立 WPI 集成数据库/测试环境和可重复初始化资料，包括：

- Core API User：Customer 单 Project、Warehouse Partner 单 Project、Warehouse Partner 多 Project、禁用身份及无权限 Execution User；
- 对应 Core Project Scope、IN01–IN06 与 WH01–WH08 Endpoint 授权组合；
- 有效 Company、Owner、Project、Warehouse、内部 Location、产品及启用的 Lot/Serial 跟踪配置；
- 后续 CC 会用到的 Package、现存库存 Lot/SN、四类订单数据；盘点初始库位/产品范围；
- 本地 HTTP Mock Webhook 接收端，以及连续业务闭环可复用的数据初始化/清理方案。

测试资料不得依赖生产客户数据；样本数据初始化和清理应可重复，并记录数据所有者及其用途。

## 4. 自动化及组件集成验收

CC-01 以自动化测试和组件集成测试验收，不执行完整业务 HVR。每项 PASS 必须有运行命令/入口、请求或数据动作、响应断言及 ORM/授权结果证据。

| 验收主题 | 验收动作 | 预期结果 |
|---|---|---|
| 模块依赖 | 在隔离测试数据库安装 WPI 及依赖模块 | 独立安装成功；不依赖旧 `worlddepot`、`ginlong_apis` 模块 |
| 业务身份类型 | 建立 Customer、Warehouse Partner、未分类通用 API User；尝试非法值 | 两类 WPI 身份可保存；通用身份可保持空值；非法身份值拒绝 |
| Endpoint 边界 | 对 WH01–WH08 逐一检查 Registry；Partner 请求获授权 Endpoint；未分类/Customer 请求 WH；Partner 请求 IN | 端点方法、路径及 Project Scope 元数据准确；获授权 Partner 得到明确 501；身份越界返回 `AUTH02`；无业务数据副作用 |
| Scope 复用 | Customer 单 Project Scope、Partner 多 Project Scope；未授权/撤销 Scope 后请求 | Core Scope 匹配控制请求；Partner 可使用多个既有 Project Scope；不新增授权关系；不改写现有 Scope |
| 身份升级兼容 | 对已配置 Customer Endpoint 的既有 API User 执行 addon 安装迁移前后快照比较 | 用户归类为 Customer；API Key/Secret 摘要、Token、Endpoint、Scope、Execution User 及有效状态保持不变；未分类通用用户保持未分类 |
| 环境可重复性 | 初始化、清理、再初始化 WPI 测试资料 | 重复执行结果一致，无依赖手工残留数据；HTTP Mock Webhook 只在后续 Customer Webhook 验证中使用 |
| Customer 兼容 | 对现有 Core Token/Customer Endpoint 及 IN01–IN06 执行组件集成回归 | Customer 请求、凭据、Token、Endpoint、Scope、Execution User 和 Webhook 协议保持兼容 |

自动化失败、未执行、被阻断和通过分别记录；静态文件/模型存在检查不能替代行为验证。

## 5. 风险与问题记录

- 现有 Core API User 尚无 `business_type`；WPI 仅增加可空扩展字段，并在 addon 安装迁移中识别既有 Customer 用户，不修改 Core 通用规则。
- `wd_master_data` 的 Project Owner 当前可空，订单保存的 Warehouse 也未统一强制等于 Project 默认 Warehouse。发现实际冲突时记录具体数据并提交业务评审，不在 CC-01 擅自改规则或数据。
- WPI HTTP API 的外部字段、路径、游标和错误均已在 API Contract v1.0 Frozen；本 CC 不得重新议定或留给后续 CC 临时决定。

## 6. 交付清单

1. `wd_warehouse_partner_integration` 可安装模块及 WH01–WH08 Endpoint 注册。
2. 可空 API User `business_type` 扩展、Customer 升级兼容迁移和 Core Endpoint/Scope 认证授权边界。
3. Project/Owner/Warehouse/订单关系的只读数据质量盘点结果。
4. 独立集成环境及可重复测试资料初始化/清理机制；后续 Customer Webhook 验收使用的 HTTP Mock 接收端不面向合作仓开放。
5. 自动化及组件集成测试记录、缺陷清单和本 CC 收尾说明。

## 7. 前置及后续关系

前置：冻结 SRS v1.0.0、TDD v1.0、API Contract v1.0、Implementation Plan v1.0。完成 CC-01 后，CC-02、CC-03、CC-04、CC-05 可在其稳定接口和环境基础上推进；CC-06 依赖相关仓储作业服务；CC-07 汇总端到端 HVR、Customer 回归及交付。

## 8. 实施与验收记录

- 最终模块版本：`wd_warehouse_partner_integration 18.0.1.0.4`；已安装到 `odoo18ce_api` 和隔离验收库 `odoo18ce_wpi_cc01_clean_20261204_0844`。主体实施为 v1.0.3，关闭前按 §9 补齐 Scope 与 Record Rule 证据并升级至 v1.0.4。
- WH01–WH08 均已在 Core Registry 注册并标记 `protocol_available=True`。获授权的 Partner HTTP 请求返回 501 `NOT_IMPLEMENTED`；未授权身份/Scope 按 Core `AUTH01`/`AUTH02` 拒绝。
- 本地已有 Odoo 8099 服务未被重启；真实 HTTP `/web/login` 返回 200，未认证 WH01 请求返回 `AUTH01` / HTTP 401。XML-RPC 应用用户认证不可用，详细说明见验收报告。
- 主体阶段 WPI 自动化及真实 HTTP 测试 9 项、Order Management/Customer API 回归 18 项、Core 回归 67 项通过；关闭补充测试见 §9。
- 现有两个 Customer API User 的凭据、Token、Endpoint、Scope、Execution User 和启用状态升级前后核对一致；业务身份归类为 `customer`。Project/Owner/Warehouse、四类订单归属和 Active Project Scope 只读检查未发现异常。
- 未运行完整 HVR；没有实现后续 CC 的业务接口、Fact、库存处理或 WPI Webhook。
- 详细执行命令、日志和结果见 [ATR-WPI-CC-01](../implementation/ATR-WPI-CC-01.md)。

## 9. 验收补充与关闭记录（2026-12-04）

- Customer API User 的 addon 配置校验拒绝两个及以上 Project Scope；升级迁移保留历史 Scope 关系，若遗留 Customer 有多个 Project Scope，Customer Endpoint 认证会拒绝访问。Partner 多 Project Scope 继续可用。该校验属于 WPI addon，不修改 API Core 通用 Scope 规则。
- 真实 HTTP 组件测试在撤销 Partner Project Scope 后立即观察到 HTTP 403 / `AUTH02`；恢复 Scope 后获授权请求仍按 CC-01 返回 HTTP 501 `NOT_IMPLEMENTED`。
- Execution User 测试检查 `wd.order.inbound` 的模型 ACL 与 Order Management 公司 Record Rule：受限用户具有 read ACL，只能搜索允许公司订单；Core helper 返回 `env.su=False` 的 Execution User 环境。
- 共享 Order Management Service 定向验证拒绝 Project 与 Owner 不匹配、Project 与 Warehouse 不匹配，以及现存订单与请求 Project/Owner/Warehouse 不匹配；CC-01 WPI Endpoint 本身仍无业务 Handler。
- 测试 Scope/API User 资料完成初始化、显式清理、再次初始化和再次清理；两次创建的业务配置一致且无测试残留。另单独运行现有 Master Data 映射初始化器重复运行测试。
- WPI v1.0.4 已升级到 `odoo18ce_api` 与隔离验收库。WPI 12 项定向测试、Core Execution User 单项测试、Master Data initializer 单项测试均通过；顾客 API 的既有 18 项组件回归、Core 67 项和首次客户配置快照继续引用先前验收证据，未重新运行整套 94 项。
- 原 CC-01 安装、Endpoint/身份边界、Customer 兼容性回归、数据质量检查和 HTTP Mock 约束均满足。完整 HVR 未执行并继续留在 CC-07。

验收细节与日志索引见 [ATR-WPI-CC-01 §7](../implementation/ATR-WPI-CC-01.md#7-补充验证与关闭结论2026-12-04)。
