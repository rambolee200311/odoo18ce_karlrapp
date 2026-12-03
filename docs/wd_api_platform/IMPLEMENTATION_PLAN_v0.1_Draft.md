# wd_api_integration_core 与 wd_order_management 实施方案

## 文档状态

| 项目 | 内容 |
|---|---|
| 版本 | v0.1 Draft |
| 日期 | 2026-12-03 |
| 状态 | Review Draft；未冻结 |
| 目标模块 | `wd_api_integration_core`、`wd_order_management` |
| 实施原则 | 新模块独立开发，旧模块保持不变 |
| 架构基线 | [`PROJECT_CONSTITUTION_v1.0.md`](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.0.md)（Frozen） |

## 1. 目标与边界

新建 BeeSmart 通用 API/WMS 平台的两个 Odoo 18 CE 模块。两个模块拥有自己的自定义模型、数据表、XML ID、菜单、安全组、ACL、接口路由和测试。允许依赖 Odoo 原生模型及模块；不读取、继承、调用或迁移任何现有客户定制模块的数据和业务方法。

本计划必须遵守已冻结的项目宪章 v1.0，包括可参考/提取旧代码但不得形成运行时依赖、Webhook Outbox 事务约束及最小标准化范围。本行只声明上位基线，不代表本计划或未完成的 API 契约已冻结。

### 明确禁止

- `wd_api_integration_core`、`wd_order_management` 的 manifest 不得依赖 `worlddepot`、`ginlong_apis` 或其他现有客户定制模块。
- 新代码不得 `_inherit`、`_name` 代理、RPC 调用或通过动态模型/方法名访问旧模块自定义模型。
- 不修改旧模块文件、视图、权限、业务数据或运行配置以兼容新模块。
- 不迁移旧模块历史数据；不以旧模块中的记录作为新模块测试夹具。

### 允许复用

- 允许依赖 Odoo 18 CE 原生 `base`、`web`、`mail`、`contacts`、`product`、`stock`、`project` 等确有需要的模块。
- 允许继承 Odoo 原生模型；新业务数据仍由新模块的独立模型保存。
- 允许借鉴旧实现的通用算法和经验，但移除旧模型名、旧表名、旧 XML ID、旧配置键以及对旧业务流程的隐含依赖。

## 2. 模块依赖与职责

```mermaid
flowchart LR
    Native[Odoo 18 CE 原生模块]
    Core[wd_api_integration_core]
    WMS[wd_order_management]
    Client[后续客户 Adapter]
    Native --> Core
    Native --> WMS
    Core --> WMS
    Core --> Client
    WMS --> Client
```

依赖方向为：`wd_order_management → wd_api_integration_core`。Core 不依赖 WMS；两者均不依赖任何旧客户模块。后续客户 Adapter 可依赖 Core 和 WMS，反向依赖禁止。

### 2.1 `wd_api_integration_core`

作为独立、与客户无关的集成技术底座，负责新建并维护：

- API Client/User、凭据摘要、Token 与访问控制。
- 统一请求上下文、错误码和错误响应。
- Required、Type 校验器及静态规则加载。
- API 请求/响应日志、审计字段及只读管理界面。
- 幂等记录、业务键/事件键、并发占位、失败重试判定。
- 通用限流配置与执行。
- Webhook Event、Subscription、Delivery 记录。
- Outbound HTTP 投递、响应解析、失败/未知结果记录和调度重试。
- 公共 Controller/Service 接口；不包含任何订单、产品或库存模型。

### 2.2 `wd_order_management`

作为独立的新 WMS 业务模块，负责新建并维护：

- Owner、Owner Product 等 WMS 主数据关联模型。
- Inbound、Outbound、Transfer、Stocktake 订单及明细模型。
- 收货、出库、移库、实盘业务操作和操作日志。
- 六个标准入站业务能力：入库订单、出库订单、移库订单、盘点订单、产品维护、库存查询。
- 六个标准 Webhook 事件：
  - `inbound.received`
  - `inbound.completed`
  - `outbound.prepared`
  - `outbound.shipped`
  - `transfer.completed`
  - `stocktake.completed`
- 与 Odoo 原生 `stock.picking`、`stock.move`、`stock.move.line`、`stock.quant`、`product.product`、`stock.warehouse` 的必要关系和作业。
- 对 Core 公共服务的调用：认证上下文、校验、幂等、日志、限流及事件发布。

WMS 仅调用 Core 明确公开的 Service/Model 方法，不继承 Core 业务模型；Core 不调用或查询 WMS 模型。

## 3. 独立模型命名和存储

- 模型统一使用新前缀，如 `wd.api.*`、`wd.webhook.*`、`wd.wms.*`；不得复用 `world.depot.*`。
- 对应 PostgreSQL 表由新模型名独立生成；不映射旧表，不使用 `_table` 指向旧表。
- XML ID 使用 `wd_api_integration_core.*` 或 `wd_order_management.*` 命名空间。
- 菜单、Action、View、ACL、Record Rule、安全组全部由新模块定义。
- 与 Odoo 原生记录的关系使用原生模型 Many2one/Many2many；业务字段仍保存在新模块自有表中。

## 4. 标准 API 与业务契约

六类标准入站 API 的业务边界已确定，但字段、HTTP 路径、Action、错误语义、部分状态转换和库存作业细节仍须形成标准协议基线。实施时采用两层接口：

1. Core 提供与 WMS 无关的 HTTP/API 执行管道。
2. WMS 提供六个稳定、版本化的标准业务操作及规范化请求结构；客户 Adapter 将客户协议转换为这些结构。

不得把 Ginlong、禾迈、隆基等客户字段直接定为通用字段。每类操作的 canonical JSON Schema、HTTP 方法/路径、业务键、Add/Edit/Delete 适用规则、状态转换、库存影响和响应结构，应在标准接口契约中列明后再作为验收依据。未冻结的协议字段不能被描述为最终标准。

六个 Webhook Event 仅表达 WMS 业务事实；事件的触发时机、Payload Schema 版本、Owner/项目订阅隔离、重复投递及失败策略须在标准事件契约中定义。业务操作先持久化事实，再生成/投递事件；Webhook 失败不得回滚已完成的仓储业务。

## 5. 实施阶段

### Phase 0 — 合同与隔离门槛

- 定稿六类入站 API canonical schema 和六类 Webhook 事件 Schema/触发规则。
- 定义业务键、Action、事务边界、错误与 HTTP 状态、Owner/项目隔离、库存移动规则。
- 建立专用测试数据库；安装清单中仅允许两个新模块及 Odoo 原生依赖。
- 验收：契约可生成正常、非法、重复、失败/重试测试；数据库模块清单证明旧定制模块未安装。

### Phase 1 — Integration Core

- 新建 Core 目录、manifest、独立模型、菜单、安全组、ACL、路由/Service、校验器、幂等、限流、日志和 Webhook 投递基础。
- 单元测试覆盖组件；HTTP 集成测试通过真实 Controller 和本地 Mock 接收端。
- 验收：Core 可单独安装，不安装 WMS；不导入任何旧模块；Token、认证、校验、错误映射、日志、幂等、限流和 HTTP 投递行为有数据库断言。

### Phase 2 — Order Management 基础

- 新建 WMS 主数据、六类业务能力及界面模型；只引用 Core 服务和 Odoo 原生模型。
- 实现业务操作与原生库存模型的边界；每次库存变化都由对应原生库存作业产生。
- 验收：WMS 依赖 Core 安装；关键单据保存、状态、权限、库存副作用均通过 ORM/事务行为测试。

### Phase 3 — 六个标准入站 API

- 实现入库订单、出库订单、移库订单、盘点订单、产品维护、库存查询的标准化入口。
- 接入 Core 统一认证、Required/Type 校验、限流、幂等、日志和错误响应。
- 验收：每个 API 的真实 HTTP 正常/非法/重复/失败回滚测试均断言响应、业务记录和库存结果；库存查询保持只读。

### Phase 4 — 六个标准 Webhook

- 在业务事实完成节点生成标准事件，由 Core Subscription/Delivery 管理投递。
- 验收：六类事件分别验证触发一次、范围隔离、Payload、实际 Mock HTTP 请求、成功/失败/未知/重试及审计记录。

### Phase 5 — 独立数据库完整验收

- 从空数据库安装原生依赖、Core、WMS；运行模块升级和完整 API/Webhook 测试。
- 检查依赖图、安装模块清单、模型/表/XML ID 命名空间和运行日志。
- 验收：测试库中不存在旧定制模块，六个入站 API 与六个 Webhook 全部通过真实入口和本地 Mock，库存/权限/幂等/失败重试断言完整。

## 6. 测试数据库与隔离证明

数据库使用独立名称（例如 `wd_api_platform_test`，最终名称由环境配置决定），不得复用开发库 `odooce_karlrapp`。测试执行步骤必须：

1. 使用 Odoo CLI 在该测试库初始化 Odoo 核心。
2. 仅安装新 Core、WMS 及其原生依赖。
3. 通过 Odoo ORM 查询 `ir.module.module`，确认 `worlddepot`、`ginlong_apis` 和其他旧自定义模块未安装。
4. API E2E 使用 `odoo.tests.HttpCase` 或等价真实 HTTP 客户端调用真实 Controller。
5. Webhook 使用本机 Mock HTTP 接收端，并核对请求次数、Header、Payload 和响应。
6. 测试报告保留数据库名、安装模块清单、命令、用例结果、日志及数据断言。

若隔离数据库或 PostgreSQL 未就绪，不得退化为在旧数据库安装两个新模块并声称符合要求；记录为环境阻塞并修复环境后继续。

## 7. 依赖审核表

| 模块 | 允许依赖 | 禁止依赖 |
|---|---|---|
| `wd_api_integration_core` | 必需的 Odoo 原生模块 | `wd_order_management`、`worlddepot`、`ginlong_apis`、其他客户模块 |
| `wd_order_management` | `wd_api_integration_core` + 必需 Odoo 原生模块 | `worlddepot`、`ginlong_apis`、其他客户模块 |

每次构建均对两个 manifest、Python import、XML ID、模型名和测试数据库已安装模块执行静态及 ORM 核验。静态检查只证明隔离边界，不替代业务行为测试。

## 8. 当前检查结果与阻塞

- 当前仓库中尚不存在两个新模块。
- 旧模块保持未修改；本计划不要求迁移其数据或兼容既有记录。
- Odoo 18 CLI 可执行，但当前工作区 `odoo.conf` 指向的 PostgreSQL `127.0.0.1:5555` 未响应，独立测试库尚未创建。
- 六个标准入站 API 的字段级 Schema/HTTP 协议尚无冻结文档；Phase 0 完成前，不得猜测并固定公开报文契约。

## 9. 本计划的纠正记录

本版本明确撤回此前任何“依赖/继承 `worlddepot` 或 `ginlong_apis` 的自定义模型、把新模块当作旧模型 Facade、复用旧表或迁移旧业务记录”的设计。正确架构是独立模型和表，运行时只调用 Odoo 原生模型及两个新模块之间明确的单向公共接口。

## 10. 变更历史

| 版本 | 日期 | 状态 | 变更 |
|---|---|---|---|
| v0.1 | 2026-12-03 | Draft | 明确两个新模块独立开发、依赖方向、模型边界、隔离数据库及验证阶段。 |
