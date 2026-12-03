# Standard API & Webhook Contract v0.1

## 文档信息

| 项目 | 内容 |
|---|---|
| 版本 | v0.1 Draft |
| 日期 | 2026-12-03 |
| 状态 | 跨模块契约基线；未冻结字段级 Schema、路由或业务状态 |
| 适用模块 | `wd_master_data`、`wd_api_integration_core`、`wd_order_management` |
| 架构依据 | [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)（Frozen） |
| 实施依据 | [IMPLEMENTATION_PLAN_v1.0.md](./IMPLEMENTATION_PLAN_v1.0.md)（Frozen） |
| 设计输入 | [EXISTING_IMPLEMENTATION_REVIEW_v0.1.md](./EXISTING_IMPLEMENTATION_REVIEW_v0.1.md)；General API Integration Framework v0.7 原始归档 |

本文定义跨模块的标准能力边界、六个入站业务能力、六个标准 Webhook 事件及其事务原则。精确请求/响应字段、类型、长度、HTTP 路由、业务键、状态值和模型结构未由项目宪章冻结，本文不虚构这些细节；对应局部设计和验收条款由各 CC 确定。本文作为 CC-01 起步所需的公共边界输入，不构成新增审批门槛。

## 1. 冻结约束与共通原则

1. 新建三个独立模块：`wd_master_data`、`wd_api_integration_core`、`wd_order_management`。Master Data 与 Core 仅依赖需要的 Odoo 原生模块，彼此独立；Order Management 依赖两者。
2. 不得依赖、继承、调用、查询、迁移或修改旧客户定制模块。旧代码只可作为提取和改进的源代码/设计材料。
3. Master Data 管理正式主数据；Core 管理通用身份、Endpoint/Registry、校验、审计、幂等、限流、执行管道及投递；Order Management 管理订单、实际仓储作业和业务事实。
4. Core 负责通用身份认证、Endpoint 授权及授权范围匹配，只操作 Core 自有记录和标准化范围标识。Order Management 验证具体业务对象与授权范围的关系。Core 不访问 Master Data/WMS 自定义模型。
5. 仓库操作使用 Odoo 原生库存机制。首版为一次入库、一次出库及内部移库；入库验货/上架、出库拣货下架/查验拣货/离仓是独立业务节点并独立留痕。状态确认本身不产生不必要的 Picking 或库存移动。
6. 业务事实、Webhook Event 和待投递 Outbox 记录须在同一事务中持久化。事务提交后才执行外部 HTTP。事务回滚时三者同时回滚；发送失败不回滚已提交业务事实；结果为 `UNKNOWN` 时不得自动重发。
7. 测试遵循行为优先、真实入口、业务结果断言、正反场景、分层验证、契约驱动和真实证据原则。Mock/本地自动化结果不代表真实客户联调。

## 2. 标准入站 API

六项是 Order Management 对外提供的标准业务能力。外部协议 Adapter 将客户报文转换为标准服务调用；具体路由、传输字段和错误格式按对应 CC 的局部契约确定。标准服务不得因客户特有字段或状态而改变 Core 的通用职责。

| 标准能力 | 业务对象/动作目的 | 权威处理归属 | 库存约束 |
|---|---|---|---|
| 入库订单 | 接收外部入库业务指令并创建/维护入库订单事实 | `wd_order_management` | 接收指令本身不增加库存；只有完成的原生 Incoming Picking 改变库存 |
| 出库订单 | 接收外部出库业务指令并创建/维护出库订单事实 | `wd_order_management` | 接收指令本身不减少库存；只有完成的原生 Outgoing Picking 改变库存 |
| 移库订单 | 接收外部内部移库指令并维护移库业务事实 | `wd_order_management` | 指令本身不移动库存；实际完成的原生内部 Transfer 才改变库位库存 |
| 盘点订单 | 接收盘点范围/任务及相关业务指令 | `wd_order_management` | 盘点指令或盘点结果记录不自动等价为库存调整 |
| 产品维护 | 创建或更新标准产品/货主产品业务资料 | `wd_order_management` 通过 `wd_master_data` 正式服务维护产品事实 | 不得创建或调整库存 |
| 库存查询 | 读取授权范围内的库存信息 | `wd_order_management` 查询 Odoo 原生库存事实 | 只读，不创建幂等业务记录，不改变库存 |

每项标准 API 的逐字段 request/response Schema、必填规则、Action、业务唯一键、有效性/生命周期、错误映射、事务与幂等要求，必须在其实施 CC 中以已确认规则说明。若字段归属或业务含义未确认，应明确标记，不可从旧客户协议或测试夹具推导为平台标准。

### 2.1 入站处理边界

- 请求先由 Core 识别 API User/Token、Endpoint 授权及请求授权范围，再交由业务 Adapter/服务处理；Core 提供统一验证能力，业务模块负责校验具体业务关联。
- 请求校验、幂等判定与业务事务的次序以及审计日志提交策略，由相应 CC 定义并验证；不得让 Core 直接查询 WMS 记录来决定业务结果。
- 入站业务处理必须保证拒绝/异常请求不留下部分订单、产品或库存副作用。具体事务边界及是否允许业务日志独立提交，由 CC 明确。
- 库存查询必须执行授权范围隔离并保持只读；返回数量口径、默认过滤和字段形状尚未冻结。

## 3. 标准 Webhook 事件

以下 Event Code 由项目宪章冻结。事件应由 Order Management 在权威业务事实达成约定完成点时显式发布；Core 不监听任意 ORM 写入来推断事件。

| Event Code | 标准业务含义 | 权威事实来源 | 触发与库存语义 |
|---|---|---|---|
| `inbound.received` | 入库验货/收货业务事实 | Order Management 入库业务记录；如涉及实物数量，以原生收货作业数据为准 | 具体完成状态由对应 CC 定义；不能仅因 API/订单创建而发布，不重复增加库存移动 |
| `inbound.completed` | 入库上架完成事实 | 与订单关联的已完成 Incoming Picking 及其业务关联 | 仅实际完成的 Incoming Picking 产生库存增加；事件应读取完成后的权威数据 |
| `outbound.prepared` | 出库拣货下架及查验拣货完成事实 | Order Management 出库业务记录及关联的实际作业记录 | 不得将此事件本身当作额外库存移动；若原生 Outgoing Picking 已完成，数量变化归属该 Picking |
| `outbound.shipped` | 实际离仓确认事实 | Order Management 出库业务记录及已完成的出库作业事实 | 业务状态/通知不得创建第二张 Picking 或重复扣减库存 |
| `transfer.completed` | 内部移库完成事实 | 已完成的原生内部 Transfer 及关联业务记录 | 只反映实际完成的库位移动，不新增平行库存账 |
| `stocktake.completed` | 实盘结果确认事实 | Order Management 盘点业务记录和已确认的实盘结果 | 盘点完成通知不自动等价为库存调整；调整行为若需支持，应由明确业务规则和单独事实定义 |

事件触发状态的准确枚举、是否需分批发出、Event identity 粒度、快照字段以及各事件是否由人工按钮或自动触发，尚由相应 CC 局部契约确定。不得把候选状态名或 v0.7 示例当作已冻结状态值。

### 3.1 Webhook 生命周期与投递

- 业务模块先在同一事务中持久化业务事实、Event 及按有效订阅生成的 Outbox/Delivery 记录。
- 只有提交后才可发送外部 HTTP。Endpoint、Subscription 和授权范围匹配不得退化为广播。
- Core 记录请求、响应、时间、状态、关联 Event/Delivery 和诊断信息；敏感凭据不得明文显示或写入日志。
- 明确成功、明确失败与结果未知须能区分。`UNKNOWN` 不自动重发；人工核对和后续动作必须按 CC 定义权限、审计及一次性控制。
- 重复事件/重新投递是否需要用户确认、何种失败可直接重试、响应如何判定，按通用投递 CC 及各事件契约定义；不在本文臆造统一 HTTP 状态码或业务响应字段。

## 4. Core 与业务模块的调用协议

### 4.1 入站授权上下文

Core 向业务模块传递经认证的调用身份、已授权 Endpoint、调用范围标识、请求关联标识及规范化调用元数据。它们是服务边界概念，具体 Python 类型、字段名和数据库关系由 CC-01/CC-07 决定。Core 不把业务对象 ORM Recordset 或 Master Data 关系作为通用授权输入。

### 4.2 事件发布信封

Order Management 显式请求 Core 接收事件，至少需提供：稳定 Event Code、契约版本、业务对象身份、业务发生时间/来源信息、经业务范围验证的标准化作用域以及事件数据快照。以上为概念字段，不在本文冻结模型字段名或序列化布局。Core 根据已启用 Subscription 选择投递目标，并持久化 Event/Outbox。

### 4.3 统一错误、日志与幂等

- 错误采用结构化内部对象，使调用方能区分认证/授权、字段校验、业务拒绝、重复、传输和系统错误；对外错误格式由 Adapter 或对应 API Contract 决定。
- Core 的日志应支持关联 API 调用、业务键/对象身份、Endpoint/Event、请求方向、操作者或 API User、响应/错误分类及时间。具体保留期、可检索字段和敏感字段遮蔽在 CC-02 确定。
- Core 幂等和事件并发保护不得硬编码订单模型、字段或业务状态。业务对象有效性规则由业务服务提供或在业务层判定。

## 5. 测试与数据责任契约

测试数据按归属模块初始化，集成测试再组合：

| 模块 | 负责数据 |
|---|---|
| `wd_master_data` | 公司、客户、货主、项目、仓库、库位、产品/变体、计量单位、收发类别、作业类型、路线和规则等主数据。不得初始化订单、Package/托盘作业、Lot/SN 流转、库存执行记录或整托/拆托作业事实 |
| `wd_api_integration_core` | API User、凭据/Token、Endpoint Registry、Event Type Registry、Subscription、Core 日志/投递相关测试记录 |
| `wd_order_management` | 入库/出库/移库/盘点订单、订单明细、Package/托盘、Lot/SN、库存和实际仓储作业数据，包括整托/拆托场景 |
| 最终集成测试 | 通过三个模块各自的数据入口按单向依赖组合一条连续业务主链；不建立 Master Data/Core 对 Order Management 的反向依赖 |

主数据 CRUD/关系属于正式功能，必须经业务界面或服务行为验收，不能只以 fixture 通过代替。模拟作业数据须通过真实业务入口或明确隔离的测试 fixture 建立；不得直接写库存余额来绕过订单和库存业务流程。

Mock Server 契约需在 CC-04/CC-09 明确可配置监听地址、实际接收路径、认证/Header 核验、原始请求/响应保存、请求计数、可注入响应/延迟/连接失败/读取超时及隔离重置方式。Mock 行为不能标记为真实客户联调。

## 6. 已确定与待确定内容

### 6.1 本契约基线已确定

- 三模块职责、依赖方向及旧模块隔离边界以宪章 v1.1 为准。
- 六个标准入站能力和六个 Event Code 如本文所列。
- 首版路线、业务节点与实际库存变化区分方式以宪章及实施计划为准。
- Outbox 原子持久化、事务提交后 HTTP、UNKNOWN 禁止自动重发。
- Core 授权边界与测试数据的模块归属如本文所列。
- 九个实施工作包及其依赖和验收原则以 IMPLEMENTATION_PLAN_v1.0 为准。

### 6.2 留给对应 CC 确定的局部契约

1. API User/Token 凭据格式、Token 获取/刷新/过期、HTTP Header、Endpoint path/method 与权限配置字段。
2. Endpoint/Event Registry/Subscription 的模型和字段结构、唯一性约束、权限视图及安装/升级行为。
3. 六个入站 API 的 JSON request/response 字段、类型、必填/可空/长度、Action、业务唯一键及错误/HTTP 状态映射。
4. 订单、产品维护、移库、盘点和库存查询的具体生命周期状态、授权范围的序列化形式、主数据身份映射及库存查询数量口径。
5. 六个事件的精确触发条件、触发操作、事件粒度/稳定 ID、Payload Schema 版本、拆批策略和响应成功判定。
6. Delivery 的超时/连接错误分类、人工处置权限、确认/取消机制、操作审计及禁止自动重发的执行方式。
7. 字段规则配置、事务边界、独立审计策略、性能阈值和数据保留期。
8. 各模块的局部技术选择、自动化/集成用例及具体关闭条件。

上述项目不妨碍在其依赖已明确的范围内启动 CC-01；实施时不得把尚未确定的业务含义伪装成既定契约。

## 7. 工作包衔接

| 工作包 | 本契约提供的输入 | 局部决定位置 |
|---|---|---|
| CC-01 Core 骨架与身份/Registry | Core 独立边界、API User/Endpoint/Event Type/Subscription 的职责概念、scope 授权边界 | CC-01 确定模型字段、Token 接口细节、菜单/ACL 和行为验收 |
| CC-02 校验/Error/Log | 通用错误与日志职责、协议 Adapter 边界 | CC-02 确定配置结构、诊断/公开错误映射和日志字段 |
| CC-03 幂等/限流/Pipeline | 业务无关的幂等/限流边界及入站/出站分层 | CC-03 确定并发/事务/状态细节与行为测试 |
| CC-04 Webhook/Outbox | 六个 Event Code、事务原则、UNKNOWN 约束、最小 Dashboard 范围 | CC-04 确定 Event/Delivery 模型、调度和 Mock 细节 |
| CC-05 Master Data | 主数据职责及测试数据归属 | CC-05 确定原生模型扩展和主数据 UI 局部实现 |
| CC-06 Order Management | 业务范围、路线和事实/库存边界 | CC-06 确定订单模型与操作界面的局部实现 |
| CC-07/08 | 六个 API/事件清单及模块边界 | 各 CC 确定逐接口 schema、映射与验收用例 |
| CC-09 | 测试数据责任、完整链路及隔离原则 | CC-09 确定统一数据集、Mock 运行方式和最终 HVR 步骤 |

## 8. 参考资料边界

General API Integration Framework v0.7 是用户提供的历史 Draft。其六项入站能力、六个事件代码可作为本契约的设计来源；其中候选字段、URL、状态、模型关系、工作包或 `wd_wms_integration` 模块安排不自动成为本项目决定。当前模块架构只采用已冻结的三个新模块。
