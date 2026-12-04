# Warehouse Partner Integration 技术设计说明（TDD）

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | TDD_Warehouse_Partner_Integration_v0.1_Draft.md |
| 版本 | v0.1 |
| 状态 | Draft — 提交评审 |
| 上游需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 依据 | [Standard API & Webhook Contract v1.0 Frozen](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)、[Project Constitution v1.1 Frozen](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md) |
| 日期 | 2026-12-04 |

> 本文是拟议技术设计，不是开发授权或接口契约。WH01–WH08 的 URL、字段、分页、游标、幂等键、错误映射和版本策略须另行形成并冻结合作仓接口契约。本文中的模块边界、模型草案和处理流程供技术评审；本文件及 Implementation Plan 获批、接口契约就绪且 DDD 适用性完成确认前，不创建 CC、不启动代码实现。

## 1. 设计目标与约束

### 1.1 设计目标

- 按 SRS 实现 WH01–WH08、七个独立作业节点及六个现有标准 Webhook 的业务闭环。
- 复用 API Core 认证、Endpoint 授权、scope、Pipeline、校验、幂等、限流、错误、日志和 Webhook Outbox；复用 Master Data 与 Order Management 的业务模型和正式处理入口。
- 由 BeeSmart 核实授权对象、保留独立 Fact 审计、调用既有仓储业务流程并维护库存和事件事实。
- 将 WPI 专属扩展与现有 Customer Integration 标准契约隔离，保持 IN01–IN06 的请求行为、响应、库存效果和 Webhook 语义不变。
- 保证 WH03 订单变更可增量发现；保证 Fact、适用库存处理、Event 和 Delivery 符合冻结契约的原子性与投递顺序。

### 1.2 冻结约束

1. API User 与 Execution User 分离。业务 ORM 以 Core 关联的 Execution User 执行，保留 ACL、Record Rule 和创建/修改审计；不得以 `sudo()` 绕过业务权限。Fact 的现场操作人、操作时间、API User、Execution User 和系统接收时间是不同的审计维度。
2. Core 只处理通用身份、规范化 scope 和集成通道，不查询业务对象关系。WPI 业务服务负责验证真实 Project、Owner、Warehouse、订单及库存归属。
3. 一个 Project 对应一个 Warehouse；合作仓 API User 通过授权 Project 集合访问业务。订单按 Project 隔离，库存沿用 Owner + Warehouse 共享口径，不增加 Project 库存维度。
4. 每个订单的每个节点一次完整 Fact；允许实际数量偏离计划，不支持部分累计；不提供外部 Fact 更正/撤销 API。
5. Fact、适用库存处理、Event、匹配 Delivery 同事务提交；事务提交后才发送 Webhook。投递失败/UNKNOWN 不撤销已提交业务事实。
6. 不新增合作仓 Adapter，不改变已冻结的 Customer API/Webhook 协议，不把合作仓业务规则塞进 Core 通用组件。

## 2. 现有能力与新增能力

| 能力 | 现状（代码审查） | WPI 设计处理 |
|---|---|---|
| API 身份、Execution User、Endpoint、scope、Pipeline | `wd_api_integration_core` 已实现通用身份、scope、请求处理、日志、幂等、限流及错误能力 | 调用已有 Pipeline；由 WPI 增加合作仓业务授权关联和 WH Endpoint 定义。除发现契约缺口并经单独评审，不扩展 Core 通用规则 |
| Project、Owner、Warehouse | `wd_master_data` 已有 Project、单一 Owner 及默认 Warehouse 关系；Owner 当前可空。现有订单保存具体 Warehouse，但未统一强制等于 Project 默认 Warehouse | WPI 管理和校验 Project→Warehouse 的业务关系。上线前检查现有数据完整性；具体历史数据处理方法进入 DDD/部署评审 |
| 四类订单及自营作业节点 | `wd_order_management` 已有入库、出库、移库、盘点模型、生命周期保护、作业动作和操作历史 | 复用其业务处理与原生库存作业。合作仓输入先形成 Fact，再由 BeeSmart 调用同等业务流程；若当前服务不支持传入实际操作时间/操作人，须经兼容性评审为业务入口增加可选上下文或经扩展入口补充审计，不能另写一套库存逻辑 |
| 库存查询 | 当前有 Customer 标准 `POST /wd_api/v1/inventory/query`，查询实际库存 | 新增 WH01/WH02 GET，不复用现有 Customer 路由。内部查询可复用现有只读库存查询服务，前提是验证 Owner + Warehouse 共享语义一致；否则增加 WPI 只读查询服务并共用底层库存查询规则 |
| 订单增量 | 现有 Customer 下单/更新/取消接口不提供 Warehouse Partner 增量 feed | 新增订单变化日志能力，记录四类订单新增、相关修改及取消，供 WH03 增量查询 |
| 六个标准 Webhook / Outbox | Core 有 Event、Subscription、Outbox/Delivery；业务模块显式发布标准事件 | 复用现有六种事件和投递通道；WPI 不自建客户事件，不由 API Handler 直接发送 HTTP |
| WPI 对外 API、Fact 审计和 Developer Portal 协议 | 当前未实现 | 本项目新增：八个 API、事实来源/操作时间审计、授权 Project 管理、增量同步、合作仓协议及门户发布 |

本表区分“当前已有通用/业务能力”和“本项目所需新增能力”；已有服务存在不代表 WPI API、合作仓授权或端到端流程已经实现。

## 3. 总体架构

### 3.1 拟议模块边界

建议新增独立 Odoo addon：`wd_warehouse_partner_integration`，依赖 `wd_api_integration_core`、`wd_master_data`、`wd_order_management` 与所需 Odoo 原生模块。模块名和 manifest 依赖在评审时确认。

```mermaid
flowchart LR
    Partner[合作仓系统] -->|WH01-WH08 HTTP| WPI[WPI Controller / Business Service]
    WPI --> Core[API Core Pipeline]
    WPI --> Auth[WPI Project Authorization]
    Auth --> Master[Master Data]
    WPI --> Orders[Order Management Service]
    Orders --> Stock[Odoo 原生 Stock]
    Orders --> Core
    Core -->|Event / Outbox / Delivery| Customer[Customer Webhook Endpoint]
    Customer -->|现有 IN01-IN06| Core
```

WPI 层只承载合作仓专属 Endpoint 编排、Project 授权解析、变更 feed 与 Fact 来源审计。订单生命周期、库存移动及六个业务事件仍由正式仓储业务入口决定。WPI 不作为协议映射 Adapter，也不另建库存账。

### 3.2 扩展与兼容边界

- 新 Controller 必须委托统一 Core Pipeline；不得复制认证、校验、限流、幂等、错误或日志逻辑。
- Core 端点和事件协议元数据按现有冻结配置/Registry 机制注册。WPI endpoint 定义归属新 addon 配置；不得通过 UI 或客户级映射覆盖标准协议。
- 现有 Customer Endpoint 的代码路径、协议配置和业务结果保持不变。需要新增共用内部服务入口时，采取向后兼容的可选参数或独立公开方法，并以 Customer 回归验收证明无行为变化。
- 不改变六个 Webhook Event Code、触发节点、订阅匹配、固定 Delivery 快照或 UNKNOWN 处理规则。

## 4. 身份和业务授权设计

### 4.1 身份映射

拟新增 WPI 专属 API 身份关联记录，引用 Core API User 并维护其 Warehouse Partner 角色及获批 Project 集合。是否扩展 Core API User 模型增加只读角色字段，或由独立关联模型表达，属于实现决策；优先避免在 Core 引入业务角色/Project 模型依赖。

Customer API User 的单 Project 既有行为继续由当前业务授权路径保障。Warehouse Partner API User 通过一条或多条 WPI Project 授权关联获得访问权。API User Endpoint scope 仍经 Core 通用检查；WPI 服务再逐对象核验 Project 和 Warehouse，任何一层失败均拒绝请求。

### 4.2 授权解析规则

1. 从已认证上下文取得 API User、Execution User、endpoint 与 Core 授权 scope；不信任请求体中的自报身份。
2. 验证 API User 为启用的 Warehouse Partner 身份，且 WH Endpoint 已授权。
3. 将 Core 的规范化 Project scope 与 WPI 为该 API User 配置的 Project 集合求交；空集拒绝。
4. 查询对象必须在有效授权 Project 内。通过 Project 取得 Owner、Warehouse，并核验订单/库存实际 Company、Owner、Warehouse 关系。
5. 订单一单一 Project；Project 对应一个 Warehouse。不得跨 Project 返回订单。
6. 库存查询将所有有效 Project 映射为 Owner + Warehouse 范围并去重。相同 Owner、Warehouse 下多个 Project 共享库存；不能将每 Project 重复计量或将其伪装为 Project 库存。
7. 对不存在、越权或归属不匹配的单笔对象，错误响应不得泄露其是否存在及其业务内容，具体 HTTP 映射按接口契约冻结。

### 4.3 Execution User 与实际操作人

业务 ORM 以 Core 提供的 Execution User 执行。实际作业人是由请求按接口契约提供并经 WPI 校验/解析的业务身份；它不得自动等于 API User 或 Execution User。系统接收时间由服务端在请求入口记录；业务操作时间来自现场事实并按契约做有效性校验。确切身份标识、时区与字段编码由合作仓接口契约确定。

## 5. 拟议数据结构

以下为技术设计草案，不是对外字段契约。技术评审需确认是否需要专属 Fact 模型，以及与现有 `wd.order.operation` 的关系。

### 5.1 WPI Project Authorization

建议独立授权关联实体连接 Core API User 与 `project.project`，并保存启停状态、审计元数据。应通过唯一性/有效性约束阻止重复有效授权；查询时永远以数据库中的关联为准，而非只依赖客户端传来的 Project 标识。

### 5.2 Warehouse Fact

建议追加式 `wd.wpi.fact` 审计记录，至少能表达：

- 被引用订单、订单类型、作业节点与一次提交身份；
- 经验证的实际操作人员及其外部身份引用；
- 实际操作时间、服务器接收时间；
- Core API User、Execution User、Request Correlation ID；
- 已批准契约要求的实际结果摘要及处理结果；
- 对应现有订单操作记录、库存作业/移动、Webhook Event 的可追踪关联。

Fact 成功完成后不可通过外部 API 原位覆盖或删除。存储原始请求的必要性、脱敏、访问控制及保留期需在接口/安全设计中评审；不得把凭据或秘密写入 Fact。

当前 `wd.order.operation` 面向内部作业操作，是否扩展其来源关联或由 WPI Fact 单独承载、二者如何关联，应在具体 CC 前确定。无论选择何种模型，必须保留 SRS 的五种身份/时间维度和一节点一条完成事实的可审计结果。

### 5.3 Order Change Journal

建议追加式 WPI 订单变更记录（概念实体 `wd.wpi.order.change`），由四类订单的业务写入路径在同一事务内写入。记录变化类型（新增/修改/取消）、订单身份/类型、Project、可供同步的授权归属快照或可安全重查的关联、变更顺序及必要版本信息。若授权关系变化会影响历史 feed 的访问，需明确按当前授权过滤并确保撤权后不再暴露数据。

只记录影响 WH03 可见业务内容或 lifecycle 的变化；系统技术字段、无关 chatter 更新不得制造业务变化记录。取消须保留可识别记录，不能因当前订单列表的 active 状态过滤而丢失。建议用递增提交顺序/数据库序列支持稳定分页，不仅依赖 `write_date`；精确游标、分页边界、重放策略、保留期和过期后的重新全量同步方式由接口契约与 CC 共同冻结。

变更记录写入应覆盖既有 Customer API、WPI 内部作业服务和 UI 产生的有效订单变更；通过四类订单的明确服务钩子或受控模型扩展实现。必须避免提交后异步补写日志导致增量遗漏。

## 6. 八个 API 的处理分层

所有接口使用统一 Core Pipeline。Controller 负责路由、HTTP 编解码和调用对应 WPI Service；Service 完成 WPI 授权和业务校验；写入操作再调用 Order Management 正式业务方法。

| API | 拟议处理职责 | 读写性质 |
|---|---|---|
| WH01 GET Inventory List | 授权 Project 集映射 Owner + Warehouse 后执行只读库存查询；共享范围去重 | 只读 |
| WH02 GET Single Inventory | 按对象真实 Owner、Warehouse 和授权 Project 关系校验后返回库存明细 | 只读 |
| WH03 GET Order List | 支持按契约的全量/增量读取，返回四类订单；变化日志表达新增、修改、取消 | 只读 |
| WH04 GET Single Order | 订单类型路由到正确模型/服务，校验 Project/Owner/Warehouse 后返回允许公开内容 | 只读 |
| WH05 POST Inbound Fact | 分别处理验货和上架完整 Fact，满足现有前置条件后调用入库业务服务 | 写事实/业务 |
| WH06 POST Outbound Fact | 分别处理拣货下架、查验拣货、离仓完整 Fact，调用既有出库处理 | 写事实/业务 |
| WH07 POST Transfer Fact | 校验真实内部 Transfer 已能按业务前置条件完成，再调用移库完成处理 | 写事实/业务 |
| WH08 POST Stocktake Fact | 保存实际盘点结果并走既有确认流程；不把盘点确认等同于库存调整 | 写事实/业务 |

七个节点按 SRS §7.1 独立处理和留痕。不得从某一节点自动推断或伪造相邻节点事实；不得直接写生命周期字段或库存余额。

### 6.1 作业节点与标准 Webhook 映射

以下复用 SRS §7.1 和现有 Standard API/Webhook Contract v1.0 的事件含义；WPI 不增加或改名 Event Code。实际库存移动只由相应原生库存作业及其已批准业务流程产生。

| 作业类型 | 节点 | 现有事件 | 库存处理边界 |
|---|---|---|---|
| 入库 | 验货 | `inbound.received` | 验货确认不额外创建库存移动 |
| 入库 | 上架/入库完成 | `inbound.completed` | 复用实际上架业务结果，不重复入账 |
| 出库 | 拣货下架 | 无独立标准事件 | 不因节点重复创建 Picking 或扣库存 |
| 出库 | 查验拣货 | `outbound.prepared` | 事件反映实际拣货/查验事实；库存变化仅计入原生 Picking 一次 |
| 出库 | 离仓 | `outbound.shipped` | 记录离仓，不创建第二次扣减 |
| 移库 | 移库完成 | `transfer.completed` | 仅关联已完成的原生内部 Transfer |
| 盘点 | 盘点完成 | `stocktake.completed` | 保存实盘结果；事件本身不调整库存 |

### 6.2 数量和业务入口

每个节点只允许一次完整提交。契约允许的实操数量可与计划数量不同；Business Service 必须调用与自营仓一致的业务校验、库存作业及操作记录流程。具体哪些数量字段影响哪项现存库存作业由接口契约和节点级 CC 逐项定义。不能通过额外 Picking、重复确认或直接改 `stock.quant` 解决差异。

### 6.3 实际操作人/时间入账

在事务内保存 Fact 后，调用仓储业务入口完成节点。若现存方法使用当前 `env.user` 和服务器 `now()` 记录操作，需采用经过设计评审的可选 operation context 或明确的内部 WPI service 参数，将已验证的实际操作人/时间写入独立审计；不要伪造 `create_uid`、`write_uid`，也不要篡改 API Log 的 Execution User 或请求接收时间。若既有操作历史不能无损表达外部人员，应以 Fact 为权威审计，并关联而非覆盖内部操作历史。

## 7. 事务与 Webhook 投递

### 7.1 Fact 成功路径

```mermaid
sequenceDiagram
    participant P as Partner
    participant C as Core Pipeline
    participant S as WPI Service
    participant O as Order Management
    participant DB as PostgreSQL Transaction
    participant W as Core Webhook Outbox
    P->>C: WH05-WH08 请求
    C->>S: 已认证上下文 + 请求关联信息
    S->>S: 校验角色、Project、订单、节点、操作人及完整 Fact
    S->>DB: 建 Fact/幂等执行上下文
    S->>O: 调正式作业业务入口
    O->>DB: 写操作/库存业务（若适用）
    O->>W: 显式发布现有标准 Event 与匹配 Delivery
    DB-->>P: 同一业务事务提交后返回成功
    W-->>P: 事务提交后独立发送 HTTP Webhook
```

成功提交边界包括 Fact、业务操作记录、适用库存处理、Event、匹配 Delivery 和与 Endpoint 策略一致的成功幂等结果。任何业务校验或数据库处理失败，以上业务持久化一并回滚，不向外发送 Webhook。

### 7.2 投递失败

Webhook 发送只可在成功业务事务提交后发生。HTTP 失败、超时或 UNKNOWN 由现有 Core Delivery 状态和人工/重试策略处理，不能反向取消 Fact、库存处理或订单作业。Delivery 不得由 WPI 另行创建第二份，不得另做绕过 Core 的发送任务。

### 7.3 事务实现约束

- Handler、业务服务及 Fact 写入使用一个 Odoo 请求事务；不得自行提前 `commit()`。
- 调用原业务方法必须确保其未创建独立提交边界，也未吞掉业务异常后继续保存 Fact。
- Core 幂等策略和业务唯一性应共同防止重复节点产生重复库存副作用；契约中的幂等键由接口契约定义，数据库约束应覆盖并发重放风险。
- Webhook Event/Delivery 必须复用现有发布 API 并运行在同一 cursor/transaction 中；发送任务只能由标准提交后投递路径执行。
- 实际 Odoo 环境的事务钩子、Outbox 调度触发和异常回滚行为需在集成测试验证，不能仅由静态结构推断。

## 8. WH03 增量同步

拟议实现采用事务性订单变更日志，不用当前订单状态轮询替代变化历史。

1. 在订单正式新增、影响对外业务内容的修改、取消事务内写入 change journal。
2. 每条 change 绑定订单类型、订单、Project 和授权归属，具备稳定的变化顺序；取消以可读的 tombstone/change 形式保留。
3. WH03 根据授权范围读取变化页；返回的变化类别足以让调用方识别新增、修改和取消。
4. 只有契约定义的成功同步点才推进客户端游标；分页并发写入不得造成漏读或重复执行副作用。允许重读时，合作仓应按稳定变化身份去重，精确语义在契约中定义。
5. 撤权立即影响后续请求；历史游标不能绕过当前授权。过期游标、日志保留和重新全量同步需给出契约行为。

需技术评审决定：记录全量变更快照还是读取时重查当前订单；同一订单多次更新是否保留每个变化或合并；取消后的最小披露数据；变化日志保留期与清理策略；分页期间新增变化的边界。若选择合并，应仍能证明每个上次同步点后存在的取消不会静默消失。

## 9. 非功能、安全及运维设计

- **授权失败默认拒绝：** 缺少角色、Project、Owner、Warehouse 映射或对象归属不确定时不提供数据、不写 Fact。
- **执行权限：** 使用 Core 关联 Execution User 执行业务操作，按最小权限配置 ACL/Record Rule；不以超级用户业务写入。
- **秘密保护：** Secret、Token、凭据及敏感头不写入普通日志或 Fact；复用 Core 脱敏和安全配置。
- **可追踪性：** 请求 ID 将 API Log、Fact、订单操作、库存移动、Event、Delivery 关联；分别记录实际操作时间、系统接收时间、API User 和 Execution User。
- **并发控制：** 同一订单节点并发提交时，最多一个完整 Fact 能成功产生业务副作用。所用数据库唯一约束/锁定点在局部设计确认。
- **可恢复性：** 业务事务未提交时可按同一接口幂等策略重试；已经提交而 Webhook UNKNOWN 时按现有 Core 运维流程核对，不重新执行 Fact。
- **数据生命周期：** Fact、变更日志、API Log 和 Delivery 保留期及归档/清理责任由安全/运维评审确定，不能在实现中静默删除审计关联。
- **性能：** 订单变更查询及库存查询的容量阈值、超时、分页上限等在接口契约及非功能设计中确定；本 TDD 不编造指标。

## 10. 部署、升级与回退

拟以新 addon 独立安装/升级，不改写现有 Customer Endpoint 配置及其标准契约。安装需具备 Core、Master Data、Order Management 的兼容版本；版本矩阵在实施计划阶段确认。

数据库结构迁移可能新增 WPI 授权、Fact、变更日志和 Endpoint/Event 运行注册关系。若需对既有 Project 补齐 Warehouse/Owner 或回填变更历史，不应在常规模块升级中静默猜测；先进行只读盘点，提出可审阅的数据修复/回填方案并在上线门禁审批。回退需停止 WPI Endpoint、保留已提交业务事实/审计及既有 Delivery，不得因卸载/降级丢失审计或撤销已完成库存业务。

具体部署拓扑、Worker 数量、调度部署、灰度及回退命令不在本文件确定，待技术设计和发布方案评审。

## 11. 关键验证设计

下列为拟议验收设计，不表示测试已经实现或执行。开发按 AGENTS.md 的真实入口、业务断言和正反场景规范提供实际记录。

| 验证层 | 关键验证 | 必须观察的结果 |
|---|---|---|
| 单元/服务 | Project→Warehouse、Owner+Warehouse 映射、Project 集合交集、事实节点路由、操作人及时间解析、订单变更分类 | 对象范围正确；禁止空授权/交叉 Project；7 个节点互不混淆；时间身份分离 |
| 模型/集成 | 四类订单每种有效变更均在同一事务记 change journal；Fact 与业务动作/库存/事件共同提交 | 提交时均持久化，异常回滚时均回滚；取消不被 active 查询过滤丢失；库存仅按原生流程变化 |
| API E2E | 真实 HTTP 调用 WH01–WH08；跨 Project、错误类型、非法节点/前置条件、越权单笔对象、重复/并发 Fact | 业务响应与 ORM 事实一致；拒绝请求没有 Fact 成功记录或库存副作用；重复不能重复记账 |
| WH03 Delta | 真实创建、更新、取消订单后从同步边界读取 | 三类变化可区分；取消不可漏；无权 Project 变化不可见；分页/重放满足最终冻结契约 |
| Webhook | Mock 外部接收端，成功、明确失败、超时/UNKNOWN 与业务异常回滚 | Event/匹配 Delivery 与业务提交一致；业务回滚无 HTTP；投递失败保留 Fact 和库存；UNKNOWN 不重复执行业务 |
| Customer 回归 | 对 IN01–IN06 及现有六种 Webhook 跑既有回归用例 | 现有客户协议、状态机、库存效果和事件行为无回归 |
| 最终闭环 | 用连续数据完成客户下单→合作仓查询→七节点适用作业→库存处理→客户 Webhook | Company/Owner/Project/Warehouse/订单/产品关联连续，业务状态与库存变化吻合 |

## 12. 评审待确认技术项

这些项目不重开 SRS 已确定的 BD-01 至 BD-05；它们是接口契约或实现设计事项。

1. 独立 addon 的名称、依赖版本及与冻结三模块的内部扩展接口；是否需对既有业务方法作向后兼容的可选扩展。
2. Project→Warehouse 唯一映射的实际存储权威；既有 Project/订单数据缺失或不一致时的上线盘点与处理策略。
3. WPI API User—Project 授权模型、Core scope 映射及授权启停审计方式。
4. Fact 与 `wd.order.operation` 的关系、现场操作人员主数据/身份映射、审计保留和访问控制。
5. 四类订单变更日志的捕获钩子及 WH03 快照/重查、保留、排序和游标过期策略。
6. 每个 Fact 节点对现有操作方法、Picking 和库存移动的确切调用映射；实际数量差异如何传到现有处理而不改变 BD-03 一次完整 Fact 规则。
7. 如何让合作仓增量 Endpoint 接入 Core 配置/Registry，而不修改 Customer Endpoint 协议；是否需 Core 扩展须另行证明通用性并单独评审。
8. 回滚、历史数据检查、运行注册和 Developer Portal 发布/版本管理的发布责任。

## 13. 参考

- [SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md)
- [STANDARD_API_WEBHOOK_CONTRACT_v1.0.md](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)
- [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)
- [Project Implementation Plan v1.0](../wd_api_platform/IMPLEMENTATION_PLAN_v1.0.md)（只作现有三模块项目边界参考；不直接扩展其 CC 范围）
- SRS §13.2 所列 API Core、Master Data 与 Order Management 源码审查路径。

## 14. 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 提交评审 | 基于冻结 SRS 起草模块边界、授权、Fact/订单增量模型、事务和验证设计；尚待技术评审，不授权开发。 |
