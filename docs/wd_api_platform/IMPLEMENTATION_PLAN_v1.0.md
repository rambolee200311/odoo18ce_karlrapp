# wd_master_data、wd_api_integration_core 与 wd_order_management 实施方案

## 文档信息

| 项目 | 内容 |
|---|---|
| 版本 | v1.0 |
| 日期 | 2026-12-03 |
| 状态 | Frozen |
| 目标模块 | `wd_master_data`、`wd_api_integration_core`、`wd_order_management` |
| 架构基线 | [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)（Frozen） |
| 前版 | [IMPLEMENTATION_PLAN_v0.3_Draft.md](./IMPLEMENTATION_PLAN_v0.3_Draft.md)（保留为历史版本） |
| 配套契约 | [Standard API & Webhook Contract v0.1 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.1_Draft.md) |

本文件是依据 Project Constitution v1.1 Frozen 编制并冻结的实施范围、工程路径、九个正式实施工作包及验收原则。项目不另行编制完整 SRS、TV 或 TDD；跨模块公共接口在 Standard API & Webhook Contract 中明确，各工作包的局部技术设计和详细验收条款在对应 CC 中确定。Standard Contract 完成后直接进入 CC-01，不重复总体实施计划评审，也不增加审批流程。

## 1. 目标与冻结边界

建设三个全新 Odoo 18 CE 模块：主数据模块 `wd_master_data`、通用集成底座 `wd_api_integration_core`、以及订单/仓储/API 模块 `wd_order_management`。Master Data 和 Core 仅依赖必要的 Odoo 原生模块，相互独立且可单独运行；Order Management 依赖 Master Data 和 Core。三个模块不依赖任何旧客户定制模块。

本计划遵循 Project Constitution v1.1 Frozen；v1.0 Frozen 原文作为历史版本保留：

- 不修改 `worlddepot`、`ginlong_apis` 或其他现有模块，不继承、调用、查询或迁移其自定义模型与数据。
- `wd_master_data` 和 `wd_api_integration_core` 仅依赖需要的 Odoo 原生模块，相互独立；`wd_order_management` 依赖二者。
- 三个新模块的自有模型、表、XML ID、菜单、安全组、ACL 和权限体系相互独立；原生主数据优先复用 Odoo 原生模型，不建重复表。
- 允许检查、参考、提取并改进旧模块的成熟源代码、测试方法和业务设计，但提取后的代码必须迁入新模块并解除旧模型、旧配置、旧流程依赖；运行时不得 import 或访问旧模块。
- 只建设宪章限定的六类标准入站能力、六个标准业务事件及支撑它们所需的最小 Core/WMS 能力；不重写整个 WorldDepot，不顺带复制无关业务子系统。
- Webhook 的业务事实、Event 与待投递 Outbox 记录在同一数据库事务中持久化；事务提交后才执行外部 HTTP。回滚时三者一同回滚，HTTP 失败不回滚已提交业务事实；`UNKNOWN` 不自动重发。
- 使用独立测试数据库，分别验证 Master Data/Core 单独安装及三模块集成安装；不得用旧数据库替代隔离验收。

### 1.1 模块依赖与职责

```mermaid
flowchart LR
    Native[Odoo 原生模块]
    Master[wd_master_data]
    Core[wd_api_integration_core]
    WMS[wd_order_management]
    Adapter[客户协议 Adapter]
    Native --> Master
    Native --> Core
    Native --> WMS
    Master --> WMS
    Core --> WMS
    Core --> Adapter
    WMS --> Adapter
```

**Master Data** 统一管理公司、客户、货主、项目、仓库、库位、产品大类、产品及变体、货主产品、计量单位、收发类别、作业类型、路线和规则。它优先复用 Odoo 原生模型，只增加必要业务关联/扩展；不包含订单、库存执行、API 集成或计费逻辑。

**Core** 提供客户无关的 API 身份与令牌、Endpoint Registry、事件类型注册与订阅、校验、错误、限流、幂等、日志、HTTP 执行管道、Webhook Outbox/Delivery 及管理运维界面。Core 独立运行，不查询 Master Data 或 WMS 自定义模型，也不定义订单、产品、库存或 WMS 事件业务语义。

**Order Management** 通过 Master Data 使用统一业务主数据，通过 Core 使用集成能力；它负责订单、仓储操作和业务事实，提供六类标准入站能力及六个标准 Webhook。库存事实和移动使用 Odoo 原生 `product`、`stock` 能力；不复制整套 WorldDepot，不建设平行库存账。

六个标准事件为：`inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed`。事件触发点、Schema、稳定身份及订阅隔离由统一 Standard API & Webhook Contract 明确；不另建 SRS/TDD 文档。

## 2. 现有成熟实现审查与提取

在实现新模块前，完成有边界的 Existing Implementation Review。审查结论直接用于统一契约及本计划；此阶段只读旧实现，任何复用均以新模块独立实现为交付，不在旧模块中增加适配代码。

### 2.1 审查范围

1. **八大 API 通用组件**：API User、Token、API Log、Error、Rate Limiter、Required Validator、Type Validator、Idempotency。分别检查认证边界、错误映射、并发、事务、配置、测试覆盖和已知限制；入站/出站执行管道及 Webhook 投递作为额外的 Core 能力单独审查。
2. **Ginlong 回传机制**：API Event/Log、规范化 Payload 指纹、重复回传确认、失败与未知分类、人工重试、并发保护、Mock 接收端及 UI 操作反馈。
3. **WorldDepot 业务实现**：入库、出库、移库、盘点、产品、库存查询的权威数据来源、原生库存作业、订单状态、操作日志、托盘/SN 关联及业务界面。
4. **现有自动化与 HVR 证据**：区分真实行为证据、历史失败、测试夹具假设和未验证设计，不把旧项目结论直接当作新平台契约。

Existing Implementation Review 的静态审查证据和初步提取分类见[审查记录](./EXISTING_IMPLEMENTATION_REVIEW_v0.1.md)；该记录不代表新平台测试通过。

### 2.2 审查与提取规则

- 形成“现有行为 / 有证据的成熟能力 / 遗留缺陷 / 新平台决策待定”清单，并逐项注明来源文件或测试证据。
- 仅提取稳定且符合宪章的算法、模式、测试思路和 UI 经验；按新模型和新服务边界改写。旧代码中的模型名、表名、XML ID、配置键和客户特有规则不得进入新平台运行路径。
- 不因源代码存在而推定设计已批准；协议与业务歧义进入统一契约的 Open Items。
- 代码审查阶段不更改旧模块、不迁移旧数据、不从旧数据库导入测试数据。

## 3. 工程实施路径

工程实施顺序为：

**Project Constitution → Existing Implementation Review → Standard API & Webhook Contract → CC-01 至 CC-09 → Final E2E/HVR**

本 Implementation Plan v1.0 已作为高层实施基线冻结；它不替代 Standard API & Webhook Contract，也不要求在契约完成后重新评审总体计划。跨模块公共接口由统一契约明确，各工作包的局部技术设计、实现决策和详细验收条款在对应 CC 中确定。本项目不单独编制完整 SRS、TV、TDD。仅在审查和契约无法消除具体技术不确定性时，针对该机制做必要的局部验证，并将证据归入对应 CC。不得因字段、业务状态、模型结构或局部设计尚未冻结而在本计划中预设答案；也不得由实现人员自行编造未确认的业务规则。

| 阶段 | 主要工作 | 交付/完成条件 |
|---|---|---|
| 1. Existing Implementation Review | 审查八大 API 组件、Ginlong 回传和 WorldDepot 业务/测试证据 | 完成“直接提取、解耦改进、新增开发、暂不采用”分类，并保留来源证据 |
| 2. Standard API & Webhook Contract | 定义六个标准入站 API、六个 Webhook、Core/WMS 公共边界及完整主链测试约定 | 跨 CC 契约可实现、可测试；未知业务规则明确标为待确认 |
| 3. Implementation Plan v1.0（本文件） | 冻结高层范围、工程路径、九个工作包和验收原则 | 当前基线；不再重复总体计划评审 |
| 4. CC-01 至 CC-08 | 在对应 CC 内完成局部技术设计、实现和自动化/集成测试 | 中间 CC 以必要单元/集成验收为主，保存实际行为证据 |
| 5. CC-09 Final E2E/HVR | 干净隔离库安装三个新模块，执行一条连续业务主链及模拟人工界面验收 | 同一最终候选版本的完整主链通过；不得用跨版本或独立单据证据替代 |

## 4. Standard API & Webhook Contract

统一契约是跨 CC 的单一业务/协议基线，避免在不同 CC 中重复定义或出现不一致。契约覆盖范围如下。

### 4.1 六个标准入站 API

逐一明确入库订单、出库订单、移库订单、盘点订单、产品维护和库存查询的 canonical request/response schema、HTTP Method/路径、字段类型与必填性、业务键、适用动作、认证/授权、校验、幂等、错误语义、事务边界及库存副作用。库存查询必须定义查询隔离范围和只读约束。客户专属字段与规则由 Adapter 承担，不能直接提升为标准字段。

### 4.2 六个标准 Webhook

逐一明确六个事件的业务定义、唯一 Event Code、触发时机、权威数据来源、稳定身份、版本化 payload schema、客户/公司/货主/项目订阅隔离、投递状态、响应判定、确定失败与 UNKNOWN 分类、审计字段及允许的人工处理动作。业务事实、Event 与待投递 Outbox 在同一事务持久化，事务提交后发送；UNKNOWN 不自动重发。

### 4.3 跨 CC 公共契约

- 定义 Core 与 WMS 的公开调用边界、认证上下文、错误对象、事务约定、日志关联标识及事件发布接口；定义 WMS 对 Master Data 的主数据引用服务。
- 定义 Owner、Company、Project、Warehouse、Product/Owner Product 的标准身份和授权范围，避免各 API/事件自行解释主数据关系。Core 负责通用身份认证、Endpoint 授权及授权范围匹配，只使用 Core 自有授权配置和标准化范围标识；业务模块负责校验具体业务对象与授权范围的关联。Core 不访问 Master Data 或 WMS 自定义模型，不建立 ORM 关系或运行时调用。
- 明确 API User、Endpoint Registry、Event Type Registry、Subscription、API Log、Idempotency、Webhook Event/Outbox 的公共语义和关键关联。
- 统一描述字段配置、错误分类、成功/失败/未知结果、并发互斥和外发请求追踪约定。

### 4.4 契约治理

契约中需区分“已确认要求”和“待业务确认”。字段、业务键、状态或库存影响不明确时不得编造。契约无需重复宪章、部署说明或既有项目认知文档已明确的内容，只引用其权威条款。

## 5. 完整业务闭环与最终验收基线

完整主链及其测试数据、Mock 协议和业务断言在统一契约与本计划中预先定义，作为各 CC 自动化集成测试和最终 HVR 的共同基线。不得在实现后临时拼接互不相关的订单与库存证据。

### 5.1 主链覆盖

主链至少连接主数据准备、产品维护、期初库存查询、入库指令与实际收货、入库完成、移库指令与实际作业、出库指令与备货/实际发货、盘点指令与实盘结果、最终库存查询，以及本范围内对应的六种事件。首版采用 Odoo 原生一次入库、一次出库及内部移库路线。入库业务包含“验货”和“上架”两个独立确认及留痕节点；出库业务包含“拣货下架”“查验拣货”“离仓”三个独立确认及留痕节点。业务节点的拆分不代表每次确认都创建 Picking 或执行库存移动；契约应明确哪些节点记录业务事实、哪些节点实际调用原生库存作业，避免不必要的库存移动。每项接口/事件的确切业务次序、触发语义和有无库存影响，由已确认契约定义。

测试中的 owner、warehouse、product/variant、Lot/SN、Package、订单和业务日期应连续一致。前一节点产生的权威业务事实作为下一节点输入。不得通过直接写 `stock.quant`、跳过真实订单入口或手工伪造前序业务结果来补齐主链。

### 5.2 每个关键节点的断言

- 请求/按钮入口、认证身份、HTTP 响应或 UI 提示。
- ORM 中的订单/作业/业务状态和操作日志。
- 业务事实、标准 Event、Outbox/Delivery 的事务一致性。
- 物理库存的前后变化；只允许实际完成的库存作业产生相应移动。
- Lot/SN、Package、源/目标位置、货主和数量的关联连续性。
- 实际 Mock HTTP 调用次数、Headers、Payload、响应以及 Delivery/Event 状态。
- 失败、事务回滚、重试、UNKNOWN、并发及无副作用路径。

### 5.3 测试数据责任与 Mock 协议

标准测试资料按模块职责初始化，并由最终集成测试组合：

- `wd_master_data` 只负责公司、客户、货主、项目、仓库、库位、产品、收发类别、作业类型、路线及规则等正式主数据和其测试主数据。
- `wd_api_integration_core` 负责 API User、凭据/Token、Endpoint Registry、Event Type Registry、Webhook Subscription 等集成测试数据。
- `wd_order_management` 负责订单、订单明细、Package/托盘、Lot/SN、库存及实际仓储作业数据。
- 最终集成初始化器按声明的依赖顺序组合三方资料；不得让 Master Data/Core 产生相互依赖，也不得形成 Core 或 Master Data 对 Order Management 的反向依赖。

集成测试矩阵覆盖多个客户、货主、项目、仓库、产品大类、普通/Lot/SN 产品、不同货主下相同产品编码、整托/拆托作业、收发类别、路线、API User 和 Subscription；但数据归属按模块分开：CC-05 的可重复初始化仅创建 Master Data 主数据；整托/拆托作业、订单、初始库存及实际仓储作业记录由 `wd_order_management` 相关 CC 建立，API User、Endpoint、Event Registry 和 Subscription 由 Core 建立。最终集成测试组合三方数据，并定义业务关联、单号、场景隔离及清理规则。主数据管理是正式业务功能，不能以 fixture 或初始化脚本替代业务界面/服务验收。初始化必须可重复且只作用于隔离测试实例，不覆盖或清理其他实例数据。订单及库存事实须通过被测业务入口建立，或使用明确隔离的测试 fixture。

统一契约同时明确 Mock Server 约定：监听地址配置方式、接收路径、鉴权/Header 断言、请求保存格式、按事件设置响应/延迟/超时/连接失败的方法、请求计数查询方式及数据重置方法。Mock 结果只证明本地集成行为，不代表真实外部系统联调。

## 6. 三个新模块的最小标准化交付范围

### 6.1 Core 管理与运维 UI

各 Core 组件 CC 实施时确定本组件所需的视图和权限，但公共字段语义、Registry 关联及角色边界在统一契约中保持一致。计划范围至少包含：

- **配置管理**：API User/凭据状态、限流/超时等公共设置、Endpoint Registry；敏感凭据不得在界面明文显示。
- **事件目录**：Event Type Registry，显示稳定 Event Code、版本、用途、Schema 版本和启用状态；事件定义不得由任意 ORM 写入推断。
- **订阅管理**：客户/API User、允许的 Event Type、Endpoint、授权范围及启停配置；不得跨公司/货主/项目广播。
- **审计查询**：入站/出站 API Log、幂等记录、Webhook Event/Delivery、错误与 UNKNOWN 记录；提供 API、业务键、状态、时间和事件类型等检索。
- **运维动作**：提供契约允许的安全查看、人工确认/重试或关闭动作；UNKNOWN 不自动重发，人工动作须有权限和审计痕迹。
- **公共基础**：菜单、Action、View、搜索视图、ACL、Record Rule、敏感字段遮蔽及管理员/运维角色分离。
- **最小 Dashboard（CC-04 交付）**：随 CC-04 一并交付，显示 Core 运行概况所需的少量计数，例如近期入站/出站请求、待投递、失败和 UNKNOWN 数；支持跳转到相应日志/投递记录。它是 Core 运维定位视图，不是宪章排除的 WMS 业务仪表盘；不建设复杂监控平台、趋势分析套件或独立告警系统。

不建设独立监控平台、通用工作流或超出范围的客户自助门户。

### 6.2 `wd_master_data` 正式业务范围

`wd_master_data` 提供统一、可维护的正式业务主数据，不能由测试 fixture 或初始化脚本替代：

- 公司、客户、货主、项目。
- 仓库、库位。
- 产品大类、产品、产品变体、货主产品、计量单位。
- 入库收货类别、出库发货类别。
- 库存作业类型、库存路线、库存规则。
- 统一主数据菜单、维护界面、业务关联、查询和权限管理。

优先复用及必要扩展 Odoo 原生模型，不重复创建原生主数据表。Master Data 不包含订单、库存执行、API 集成及计费业务逻辑；它管理库存作业配置，但不执行仓储作业，也不依赖 API Core。

### 6.3 按模块归属的标准测试数据

CC-05 在 `wd_master_data` 中仅交付可重复、隔离的主数据初始化资料，覆盖多客户、货主、项目、仓库、产品大类、普通/Lot/SN 产品、同码跨货主、收发类别、作业类型、路线和规则。整托/拆托作业数据、订单、Package/托盘、Lot/SN、库存和实际仓储操作资料属于 `wd_order_management`，由 Order Management 对应工作包按场景生成。API User、凭据/Token、Endpoint/Event Registry 与 Subscription 等集成资料由 API Core 相应 CC 初始化。

最终集成测试初始化器按三模块职责组合数据，通过单向依赖建立引用关系，不改变数据归属，不新增反向模块依赖。重复初始化不得覆盖或清理其他测试实例；主数据 CRUD/关系必须通过正式业务界面或真实服务验收，不能用测试 fixture 替代。

### 6.4 `wd_order_management` 正式业务范围与首版路线

- 通过 Master Data 记录管理订单中的客户、货主、项目、仓库、产品等引用；不复制主数据维护功能。
- 提供独立的订单及明细数据模型、仓储作业业务节点、必要操作日志和授权界面。
- 提供六类标准入站能力：入库订单、出库订单、移库订单、盘点订单、产品维护、库存查询。
- 在已定义业务事实完成点发布六个标准 Webhook 事件。
- 使用 Odoo 原生一次入库、一次出库及内部移库路线。入库包含验货、上架两个独立确认和留痕节点；出库包含拣货下架、查验拣货、离仓三个独立确认和留痕节点。
- 每个业务节点独立记录操作事实；除实际应发生库存变化的仓储作业外，状态确认不应产生额外 Picking 或库存移动。对应 CC 必须断言各节点的库存前后值。
- 不复制旧 WorldDepot 的计费、文件管理、客户专属规则、全量报表、历史数据兼容或其他无关功能，不建设平行库存账。

## 7. 正式九个 CC 实施工作包

以下九个工作包构成本项目正式实施划分，工作包的范围边界、依赖关系和验收原则在本计划冻结；每个 CC 仍须在其自身文档中确定局部技术设计、具体行为断言和详细验收条款。此处不提前冻结接口字段、业务状态或模型结构，也不增加总体计划评审。

| 顺序 | 正式实施工作包 | 主要验收层级 | 依赖 |
|---|---|---|---|
| CC-01 | Core 骨架、Configuration、API User、Token、Endpoint Registry、Event Type Registry；对应基础管理界面随组件交付 | 单元 + 安装集成 | 统一契约、隔离 DB |
| CC-02 | Required Validator、Type Validator、Error、API Log；对应日志查询/详情界面随组件交付 | 单元 + 真实 HTTP 组件集成 | CC-01 |
| CC-03 | Idempotency、Rate Limiter、入站/出站双向 Pipeline；相应配置及诊断界面随组件交付 | 单元 + DB/HTTP 集成 | CC-01～02 |
| CC-04 | Webhook Service、Subscription、事务性 Outbox、投递与异常/UNKNOWN 管理、最小 Core 运维 Dashboard | 事务集成 + Mock HTTP | CC-01～03 |
| CC-05 | `wd_master_data` 完整主数据管理、收发类别、库存路线/规则及可重复主数据初始化；不包含订单、Package/Lot/SN、库存或整托/拆托作业数据 | 主数据行为 + 权限/独立安装集成 | Odoo 原生模块；与 CC-01～04 无依赖 |
| CC-06 | `wd_order_management` 订单管理、仓储作业节点及业务界面，使用一次入库、一次出库和内部移库路线 | 业务集成 + UI | CC-01、CC-05 |
| CC-07 | 六个标准入站 API | 真实 HTTP + ORM/事务集成 | CC-01～03、CC-05～06 |
| CC-08 | 六个标准出站 Webhook | 业务事务 + Mock HTTP 集成 | CC-01～04、CC-05～06 |
| CC-09 | 完整业务主链、三模块隔离/集成安装、E2E、模拟人工 HVR 及最终验收 | 完整 E2E/HVR | CC-01～08 |

Core 管理界面随对应组件交付，最小 Dashboard 随 CC-04 交付，不单列 UI 工作包。除 CC-09 外，中间 CC 主要通过单元测试及组件/业务集成测试验收；不重复执行完整业务 HVR。每个 CC 应给出局部技术设计、行为断言和实际执行证据，静态结构检查只用于补充隔离边界证明。

## 8. 测试与隔离环境计划

### 8.1 必要的局部技术验证与证据复用

Existing Implementation Review 阶段先梳理旧模块相关实现和测试证据，尤其检查：

- 独立事务：业务事实与 Event/Outbox 的原子提交、回滚和提交后 HTTP。
- 并发幂等：同一稳定业务事件在并发事务下只允许一个发送占位，失败/UNKNOWN 状态不被成功缓存误覆盖。
- Token 并发刷新：过期边界下并行请求不会产生不一致身份或无效 Token。
- 多 Worker Rate Limiter：限流计数在多进程/多 Worker 下共享且阈值一致。
- 出站状态：成功、明确失败、发送中和 UNKNOWN 的判定、审计及人工处置；UNKNOWN 不自动重发。

上述条目不是独立 TV 阶段的必做清单。每项先标记“现有证据充分/部分充分/缺失/新方案不同”；已有充分实现和测试证据的机制不重复验证。只有发现具体技术不确定性时，才为该机制安排局部验证，并将方法、证据和结论记录在相应 CC；若新 Core 采用不同存储、事务、锁或 Worker 模型，只验证差异部分，不能把旧实现结果直接当作新实现通过。

### 8.2 测试层级

1. **单元测试**：验证校验、指纹规范化、错误映射、事件选择、主数据约束和纯业务计算。
2. **组件集成测试**：使用 Odoo 测试事务/数据库验证 ORM、权限、事务回滚、并发竞争、主数据关联及模型协作。
3. **真实入口集成/E2E**：入站通过真实 HTTP Controller；出站从真实业务按钮/业务服务触发，由本地 Mock 接收真实 HTTP；验证 ORM 结果及副作用。
4. **最终模拟 HVR**：由测试操作员通过 Odoo UI 执行一条新鲜、连续的完整业务主链；不得代填人工验收结果，不得用跨版本的独立测试结果冒充整链通过。

### 8.3 隔离库门槛

- 使用隔离测试数据库；`odoo18ce_api` 已在先前环境准备过程中创建并配置，正式实施/测试开始时必须再次核对数据库连接、配置指向及服务状态。
- 当前环境已准备 Odoo 原生依赖 `contacts`、`project`、`stock` 及所需库存功能开关；安装三个新模块前，应以 ORM/模块清单重新确认。
- 验证至少包含三种安装画像：Master Data 独立库（仅原生依赖 + `wd_master_data`）、API Core 独立库（仅原生依赖 + `wd_api_integration_core`）、完整集成库（原生依赖 + 三个新模块）。每种画像都须验证安装、升级和实际行为；不能用完整集成安装结果代替两个单模块独立安装证明。
- 完整最终验证从干净的专用集成测试数据库安装 Odoo 原生依赖、Master Data、Core 和 WMS；不得把现有 `odooce_karlrapp` 用作替代验收库。
- 各新模块安装清单必须通过 ORM 确认不含 `worlddepot`、`ginlong_apis` 或其他旧客户模块。若发现依赖闭包包含旧模块，停止该轮安装并修正依赖。
- 测试用户、凭据、Mock Endpoint 和数据均限定开发环境；不能把测试密码、Token 或生产 Endpoint 写入文档、日志或 Git。
- 环境失效时修复隔离环境再继续，不通过旧数据库、直接 ORM 模拟入口或手工修改库存来绕过。

v0.1 所记录的“PostgreSQL `127.0.0.1:5555` 未响应、隔离库尚未创建”是先前环境状态；该问题已由后续环境准备处理，不再作为本版的当前阻塞。上列门槛要求实施时重新核验，并不宣称本轮执行了数据库测试。

## 9. 关键风险与未决契约

以下内容不由本计划冻结，按契约或对应 CC 的职责确定；本计划不预设未确认的业务答案：

- 六类标准入站 API 的 canonical JSON Schema、HTTP Method/路径、字段/Action、业务键、错误体和状态转换。
- owner/company/project/warehouse 的标准身份和授权范围，以及各类产品、变体、Lot/SN 和 Package 的必要业务关系。
- 各订单状态与实际原生库存作业的准确对应、允许的操作顺序及库存影响。
- 六个事件的唯一身份、版本化 Payload Schema、触发事务、订阅匹配范围及手动/自动投递策略。
- Delivery 的确定失败、明确成功和 UNKNOWN 分类；UNKNOWN 的核对、人工确认及可执行动作。宪章已明确 UNKNOWN 禁止自动重发。
- 幂等键生命周期、有效业务记录定义、并发锁定和失败重试语义。
- Core 运维角色、记录保留期限、敏感数据遮蔽与访问审计要求。

若统一契约尚未解决的业务决策影响模型或数据损失风险，不在对应 CC 中自行补造；沿用现有项目沟通方式确认最小决策，不增加审批流程。

## 10. 版本与本轮变更

本 v1.0 冻结三模块范围与依赖、工程路径、九个正式实施工作包及验收原则；Standard API & Webhook Contract 和各 CC 继续确定未冻结的接口字段、业务状态、模型结构、局部技术设计与详细验收条款。PROJECT_CONSTITUTION_v1.1.md 为当前 Frozen 架构基线；v0.1、v0.2、v0.3 均保留原样作为历史版本。

本次完成实施计划冻结修订，并收尾 Existing Implementation Review；没有修改业务代码、模块或数据库，也没有执行自动化测试或最终 HVR。Standard API & Webhook Contract 是下一项工作；契约明确跨模块公共边界后直接进入 CC-01，不重复总体计划评审。

| 版本 | 日期 | 状态 | 变更 |
|---|---|---|---|
| v0.1 | 2026-12-03 | Draft | 初步说明模块职责、依赖、接口能力及隔离测试方向。 |
| v0.2 | 2026-12-03 | Draft | 增加成熟代码审查/提取、工程路径、完整链路 TDD 契约、事务性 Outbox、管理 UI/Registries、最小 WMS 范围及暂定八个 CC；更新隔离环境事实并要求实施前复核。 |
| v0.3 | 2026-12-03 | Draft | 在保留九个 CC 和简化工程路径的基础上，新增 `wd_master_data`，明确三模块依赖、正式主数据边界、独立安装验证及跨模块测试数据集；按 Project Constitution v1.1 Frozen 补充测试数据与授权责任边界，并链接 Existing Implementation Review。 |
| v1.0 | 2026-12-03 | Frozen | 正式冻结实施范围、工程路径、九个工作包和验收原则；明确 CC-05 仅交付 Master Data 初始化数据、整托/拆托作业数据归属 Order Management，最小 Core Dashboard 由 CC-04 交付；详细局部设计及验收条款留给对应 CC。 |
