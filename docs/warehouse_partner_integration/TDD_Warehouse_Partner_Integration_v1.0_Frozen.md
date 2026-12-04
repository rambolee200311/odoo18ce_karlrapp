# Warehouse Partner Integration 技术设计说明（TDD）

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | TDD_Warehouse_Partner_Integration_v1.0_Frozen.md |
| 版本 | v1.0 |
| 状态 | **Frozen** |
| 上游需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 接口契约 | [Warehouse Partner API Contract v1.0 Frozen](WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md) |
| 依据 | [Standard API & Webhook Contract v1.0 Frozen](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)、[Project Constitution v1.1 Frozen](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md) |
| 日期 | 2026-12-04 |

> 本文按项目负责人批准的总体技术方案冻结。它与冻结 SRS、接口契约和七个 CC 实施计划共同构成 WPI v1.0 基线；本次只冻结设计并开始起草 WPI-CC-01，不代表已实施代码。

## 1. 设计目标与约束

### 1.1 设计目标

- 按 SRS 实现 WH01–WH08、七个独立作业节点及六个现有标准 Webhook 的业务闭环。
- 复用 API Core 认证、Endpoint 授权、scope、Pipeline、校验、幂等、限流、错误、日志和 Webhook Outbox；复用 Master Data 与 Order Management 的业务模型和正式处理入口。
- 由 BeeSmart 核实授权对象、保留独立 Fact 审计、调用既有仓储业务流程并维护库存和事件事实。
- 将 WPI 专属扩展与现有 Customer Integration 标准契约隔离，保持 IN01–IN06 的请求行为、响应、库存效果和 Webhook 语义不变。
- 保证 WH03 订单变更可增量发现；保证 Fact、适用库存处理、Event 和 Delivery 符合冻结契约的原子性与投递顺序。

### 1.2 冻结约束

1. API User 与 Execution User 分离。业务 ORM 以 Core 关联的 Execution User 执行，保留 ACL、Record Rule 和创建/修改审计；不得以 `sudo()` 绕过业务权限。每个作业记录应区分实际操作人、实际操作时间、API User、Execution User 和系统接收时间。
2. Core 只处理通用身份、规范化 scope 和集成通道，不查询业务对象关系。WPI 业务服务负责验证真实 Project、Owner、Warehouse、订单及库存归属。
3. 一个 Project 对应一个 Warehouse；合作仓 API User 通过授权 Project 集合访问业务。订单按 Project 隔离，库存沿用 Owner + Warehouse 共享口径，不增加 Project 库存维度。
4. 每个订单的每个节点一次完整 Fact；允许实际数量偏离计划，不支持部分累计；不提供外部 Fact 更正/撤销 API。
5. Fact、适用库存处理、Event、匹配 Delivery 同事务提交；事务提交后才发送 Webhook。投递失败/UNKNOWN 不撤销已提交业务事实。
6. 不新增合作仓 Adapter，不改变已冻结的 Customer API/Webhook 对客结构，不把合作仓业务规则塞进 Core 通用组件。`inbound.received` 的 `details` 字段继续使用现有 v1.0 Schema，但数量必须取验货 Fact 实际数量，不得取订单计划数量。
7. 入库允许在正式 Incoming 业务流程中创建事实所需的 Lot/SN 与 Package；出库和移库只允许匹配现有库存身份。盘点事实只保存实盘差异，不自动调整库存。
8. 订单计划数量保留为原始指令；原生 Picking 的实际明细按完整 Fact 数量执行。实际数量与计划量不同时，不自动创建剩余数量 Backorder。

## 2. 现有能力与新增能力

| 能力 | 现状（代码审查） | WPI 设计处理 |
|---|---|---|
| API 身份、Execution User、Endpoint、scope、Pipeline | `wd_api_integration_core` 已实现通用身份、Endpoint、scope、请求处理、日志、幂等、限流及错误能力；一个 API User 可关联多条 Core Scope；当前 Core API User 尚无业务类型字段 | WPI 扩展 Core API User 增加必填 `business_type`（customer / warehouse_partner）；既有 Customer API User 迁移为 `customer` 保持现有功能。复用 `scope_ids` 配置 Project Scope，不增加授权关系模型。Customer 类型只可调用 IN01–IN06，Warehouse Partner 类型只可调用 WH01–WH08；Core Endpoint 授权与业务类型边界必须同时满足 |
| Project、Owner、Warehouse | `wd_master_data` 已有 Project、单一 Owner 及默认 Warehouse 关系；Owner 当前可空。现有订单保存具体 Warehouse，但未统一强制等于 Project 默认 Warehouse | WPI 按 Frozen SRS 校验 Project→Warehouse 业务关系。CC-01 对现有数据做只读盘点并记录需要修复的数据 |
| 四类订单及自营作业节点 | `wd_order_management` 已有入库、出库、移库、盘点模型、生命周期保护、作业动作和操作历史 | 复用其业务处理与原生库存作业。合作仓输入先形成 Fact，再由 BeeSmart 调用同等业务流程；若当前服务不支持传入实际操作时间/操作人，须经兼容性评审为业务入口增加可选上下文或经扩展入口补充审计，不能另写一套库存逻辑 |
| 库存查询 | 当前有 Customer 标准 `POST /wd_api/v1/inventory/query`，查询实际库存 | 新增 WH01/WH02 GET，不复用现有 Customer 路由。内部查询可复用现有只读库存查询服务，前提是验证 Owner + Warehouse 共享语义一致；否则增加 WPI 只读查询服务并共用底层库存查询规则 |
| 订单增量 | 现有 Customer 下单/更新/取消接口不提供 Warehouse Partner 增量 feed | 新增订单变化日志能力，记录四类订单新增、相关修改及取消，供 WH03 增量查询 |
| 六个标准 Webhook / Outbox | Core 有 Event、Subscription、Outbox/Delivery；业务模块显式发布标准事件。`inbound.received` 现有实现把入库计划订单行转换为 details，未读取验货实际数 | 复用六种事件、v1.0 payload 和投递通道；WPI 事实入口使 `inbound.received.details` 使用验货 Fact 实际数量，字段集合保持不变；WPI 不自建客户事件，不由 API Handler 直接发送 HTTP |
| WPI 对外 API、Fact 审计和 Developer Portal 协议 | 当前未实现 | 本项目新增：八个 API、作业来源/操作时间审计、WH03 变更同步、合作仓协议及门户发布；Project 授权数据复用 Core Scope |

本表区分“当前已有通用/业务能力”和“本项目所需新增能力”；已有服务存在不代表 WPI API 或合作仓端到端流程已经实现。

## 3. 总体架构

### 3.1 模块边界

新增独立 Odoo addon：`wd_warehouse_partner_integration`，依赖 `wd_api_integration_core`、`wd_master_data`、`wd_order_management` 与所需 Odoo 原生模块。

```mermaid
flowchart LR
    Partner[合作仓系统] -->|WH01-WH08 HTTP| WPI[WPI Controller / Business Service]
    WPI --> Core[API Core Pipeline]
    WPI --> Scope[Core Project Scope]
    Scope --> Master[Master Data validation]
    WPI --> Orders[Order Management Service]
    Orders --> Stock[Odoo 原生 Stock]
    Orders --> Core
    Core -->|Event / Outbox / Delivery| Customer[Customer Webhook Endpoint]
    Customer -->|现有 IN01-IN06| Core
```

WPI 层只承载合作仓专属 Endpoint 编排、业务类型校验、Project 授权解析、变更 feed 与 Fact 来源审计。订单生命周期、库存移动及六个业务事件仍由正式仓储业务入口决定。WPI 不作为协议映射 Adapter，也不另建库存账。

### 3.2 扩展与兼容边界

- 新 Controller 必须委托统一 Core Pipeline；不得复制认证、校验、限流、幂等、错误或日志逻辑。
- Core 端点和事件协议元数据按现有冻结配置/Registry 机制注册。WPI endpoint 定义归属新 addon 配置；不得通过 UI 或客户级映射覆盖标准协议。
- 现有 Customer Endpoint 的代码路径、协议配置和业务结果保持不变。需要新增共用内部服务入口时，采取向后兼容的可选参数或独立公开方法，并以 Customer 回归验收证明无行为变化。
- 不改变六个 Webhook Event Code、触发节点、订阅匹配、固定 Delivery 快照或 UNKNOWN 处理规则。

## 4. 身份和业务授权设计

### 4.1 复用 Core Scope

优先使用现有 `wd.api.core.scope` 与 `wd.api.core.api.user.scope_ids` 表达 Project 授权。扩展 Core API User 的 `business_type` 为必填身份属性，枚举固定为 `customer`、`warehouse_partner`；既有 Customer API User 在升级时归入 `customer`，保证既有 API 授权和请求行为不变。Customer 仅能获配 IN01–IN06 且只能关联一个有效 Project Scope；Warehouse Partner 仅能获配 WH01–WH08，允许关联多个 Project Scope。WPI Controller/Service 在统一 Core Pipeline 认证后执行类型边界校验；类型与 Endpoint 不匹配时返回 Core `AUTH02`。禁止同一 API User 混用两类 Endpoint。该规则不新增授权关系表、不改变 Core Scope 语义，也不修改现有 Customer 接口调用格式。每个 Project 使用 `scope_type="project"`、`scope_key=project.wd_code`；每次请求只选择一个 Project Scope，跨 Project 逐次请求。

### 4.2 授权解析规则

1. 从已认证上下文取得 API User、Execution User、Endpoint 与 Core 匹配 Scope；不信任请求体中的自报身份。
2. 验证 API User/Execution User 有效，且其 `business_type=warehouse_partner` 并已授权对应 WH Endpoint；Customer Endpoint 仅接受 `business_type=customer`。不匹配时用 Core `AUTH02` 拒绝。
3. 将请求中的 Project Scope Key 与 Core API User 已关联的有效 Scope 求交；空集拒绝。授权变更直接由 Core Scope 关系管理，不复制到 WPI 表。
4. 查询对象必须在有效授权 Project 内。通过 Project 取得 Owner、Warehouse，并核验订单/库存实际 Company、Owner、Warehouse 关系。
5. 订单一单一 Project；Project 对应一个 Warehouse。不得跨 Project 返回订单。
6. 每次请求按一个已授权 Project 解析其 Owner + Warehouse。相同 Owner、Warehouse 下其他 Project 共享同一库存账；不同 Project 的请求不得把同一库存相加或伪装为 Project 库存。
7. 对不存在、越权或归属不匹配的单笔对象，错误响应不得泄露其是否存在及其业务内容，具体 HTTP 映射按接口契约冻结。

### 4.3 Execution User 与实际操作人

业务 ORM 以 Core 提供的 Execution User 执行。实际作业人由请求提供的必填 `operator_code` 标识；它不得自动等于 API User 或 Execution User。`operation_time` 使用带时区 RFC 3339；API User 与 Execution User 从 Core 身份上下文取得，`received_at` 由服务端接收请求时生成。

## 5. 数据结构扩展

以下为已冻结的技术设计基线；对外字段、类型和错误映射以同版本冻结 API Contract 为准，CC 不得更改外部契约。

### 5.1 扩展 `wd.order.operation`，暂不新增 Fact 主模型

现有 `wd.order.operation` 已是追加式作业日志，包含订单类型、唯一节点代码、`operation_time`、Odoo `user_id`、关联 Picking、唯一性约束和不可修改/删除保护；它天然覆盖“一订单一节点一次记录”。因此首选在该模型上增量增加合作仓来源字段与 Fact 明细快照，不新建 `wd.wpi.fact` 主模型。

固定扩展以下最小字段：

- `api_user_id`：关联 Core API User，记录外部调用身份；
- `operator_code`：合作仓实际操作人员的稳定外部标识；
- `received_at`：服务器接收时间，由服务端生成；
- `fact_details`：不可变 JSON 明细快照，记录已验证的产品、数量及适用的 Lot/SN、Package、Location；
- `request_id`：关联 Core API Log 的请求标识。

现有 `operation_time` 表示现场实际操作时间；现有 `user_id` 保留为 Odoo `res.users` 的 Execution User，以避免把外部操作人冒充系统执行身份。作业操作创建只允许通过正式业务方法完成；Fact 快照与节点记录在同一事务内写入。Fact 快照采用 JSON 记录经过业务校验后的完整明细；不新增独立 Fact 主模型或明细模型。

当前 `wd.order.operation` 不保存 API User、外部操作员、接收时间或多行实际明细，故需要上述向后兼容扩展；现有唯一节点约束仍负责阻止同节点重复成功。Secret、Token 不进入快照。

### 5.2 Order Change Journal 的必要性和并发排序

审查四类订单模型后，未发现可满足 WH03 的现成增量字段或变更历史：Odoo 自动 `create_date`/`write_date` 只表示当前记录时间，不保留每次修改的新增/修改/取消事件；取消仍保存在订单当前 `state`，但按状态过滤不能提供取消 tombstone；`write_date` 时间戳加订单 ID 也不能给并发事务的提交顺序提供可靠游标。若一个事务取得较早时间戳、另一个较晚事务先提交且客户端推进游标，前一个事务随后提交就可能落到游标之前；同一订单多次修改也只剩最后快照。因此 WH03 必须新增变化日志。

在 WPI addon 增加专用 Order Change Journal，由四类订单有效 create/write/lifecycle action 在原业务数据库事务内同步写入，覆盖 Customer API、WPI 和后台作业入口。仅订单创建、面向合作仓的业务字段变化及取消写变化记录；排除 chatter、无关技术字段和无业务影响的更新。保存订单类型、订单 ID/业务引用、Project Scope、change type、可读取快照/字段变化及 Project 内单调顺序；取消记录保留为 tombstone，且按当前 Core Scope 再授权后才可读。

为避免并发提交和分页漏读，不使用 PostgreSQL `nextval` 作为唯一顺序保证（序列分配顺序不等于事务提交顺序）。按 Project 维护事务性游标行：在同一订单事务内对该 Project 的 cursor 行执行 `SELECT ... FOR UPDATE`，递增已提交序号、写 journal，并持有行锁直到事务提交。后续该 Project 的变更只能在前一持锁事务提交/回滚后分配更大序号。WH03 以 `(project_scope, sequence)` 稳定排序分页，opaque cursor 绑定 Project、`order_type` 筛选值和 `sync_mode`，并含签发时间及位置；客户端不得编辑或跨 Project/筛选条件复用。每个游标签发后 7 天有效；对应 Order Change Journal 保留 30 天。全量页游标与增量游标使用同一有效期；每次成功增量页返回的新游标重新起算 7 天。并发新增取得更高序号，留给后续页/轮询读取；失败事务的游标递增和日志随业务事务回滚。

全量同步首次请求先对 Project Counter 行加事务锁，读取已提交高水位并建立全量基线 Cursor，再读取首批订单页；请求提交后释放锁。同步期间的变更事务随后取得更大序号，写入 Journal，客户端完成全量页后从基线 Cursor 读取变化。全量页按稳定订单键分页，变更按 Journal 序号分页；重复订单由更新快照收敛。Journal 保留 30 天，高于 7 天 Cursor 有效期；过期 cursor 明确报错并要求重新全量同步，不得静默回到最新位置。

## 6. 八个 API 的处理分层

所有接口使用统一 Core Pipeline。Controller 负责路由、HTTP 编解码和调用对应 WPI Service；Service 完成 WPI 授权和业务校验；写入操作再调用 Order Management 正式业务方法。

| API | 冻结处理职责 | 读写性质 |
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

WPI 复用六个标准 Event Code 和 v1.0 Payload，不改事件触发语义或对客字段。`inbound.received` 按验货确认发布，`details` 仍为现有 `product_code`、`product_name`、`quantity`、`uom_name` 字段，但数据必须来自本次验货 Fact 的实际明细；同产品多批次可按实际 Fact 行输出，禁止从订单计划行取数量。该节点不创建库存移动。`inbound.completed` 及其他 Picking 事件继续从已完成的真实 move lines 生成。

### 6.2 七个 Fact 节点、业务方法和实际明细映射

产品通过 `product_code` 解析到 `product.product`，并校验 Owner Product 映射；出库和移库的 Lot/SN、Package 必须匹配订单范围内已有库存及其 `stock.lot`、`stock.quant.package` 身份。入库 Fact 可在正式 Incoming 收货流程中按产品追踪规则创建缺失的 Lot/SN 和 Package，并将其写入真实 Move Line；不得通过直接写 `stock.quant` 建库存。Location 解析为当前 Warehouse 内有效 `stock.location`。盘点使用现有 Stocktake Order Line。

| Fact 节点 | 现有业务方法 | 原生 Picking / 自动处理 | 实际产品、数量、Lot/SN、Package、Location | Event |
|---|---|---|---|---|
| 入库验货 `inspection` | `wd.order.inbound.action_inspection_complete()` | 不建 Picking、不记库存 | `wd.order.operation.fact_details` 保存已验商品、检验/实收数量、Lot/SN 及适用 Package/检验 Location；`user_id` 为 Execution User，新增字段另记现场人和请求来源 | `inbound.received` |
| 入库上架 `putaway` | 当前 `action_create_receipt()` 按计划量建单并返回 UI；由 WPI 正式业务入口按 Fact 实际行构建唯一 Incoming Picking，保留订单计划行不变，写 Move/Move Line 后调用 `button_validate()`，随后调用 `action_putaway_complete()`；启用不创建 Backorder 的原生校验选项 | BeeSmart 在本次有效 Fact 内自动 Validate；不需操作人员二次 Validate；只按完成的 Receipt 实际数量入库一次 | Fact 的产品/实际数量用于 Move；Move Line 记录 Lot/SN、源与目标 Location、来源/结果 Package。Order line 保留计划量；差异只反映本次实际 Picking | `inbound.completed` |
| 出库拣货下架 `pick_down` | 需要时通过现有 `action_create_delivery()` 建唯一 Outgoing Picking；随后 `action_pick_down_complete()` | 写入 Picking 明细并分配，不 Validate、不扣库存 | Move Line 和 Operation 快照记录实际产品、数量、Lot/SN、Package、拣货源 Location 与暂存目标 Location | 无独立事件 |
| 出库查验拣货 `pick_check` | `action_picking_inspection_complete()` | 校验并记录待出库 Picking；不 Validate、不扣库存 | 独立 Operation 快照留存复核后的产品、数量、Lot/SN、Package、Location；以复核 Fact 更新尚未过账的 Move Line，前次操作快照保留。该节点发布的标准事件使用当前 Picking 实际明细 | `outbound.prepared` |
| 出库离仓 `departure` | 当前 `action_departure_complete()` 要求 Picking 已完成；WPI Service 先对已确认 Picking 调用 `button_validate()`，再调用该业务方法 | 本请求内自动 Validate，原生 Picking 按实际 Move Line 扣减一次；本次只按 Fact 实际数量记账；Odoo 原生校验若返回即时处理/Backorder 界面结果，服务在同一请求按原生流程完成即时处理并明确不创建剩余 Backorder，不停留等待 UI 人工操作 | 使用已复核 Picking 中的产品、实际量、Lot/SN、Package、源/目标 Location；Fact 保存离仓现场人/时间并关联 Picking。数量差异不改订单计划行 | `outbound.shipped` |
| 移库完成 `transfer_complete` | 当前 `action_create_transfer()` 依计划量建 Internal Picking；WPI Service 按实际 Fact 行构建/调整唯一 Picking，Validate 后调用 `action_transfer_complete()` | 同次 Fact 请求中自动完成原生 Internal Picking，源与目标库存移动各一次 | Fact 行含实际产品、数量、Lot/SN、Package、source/destination Location；校验 Owner、来源可用库存、内部位置和 Warehouse 归属。订单计划量保持不变，实际不足不自动创建 Backorder | `transfer.completed` |
| 盘点完成 `stocktake_complete` | 当前 `action_confirm_results()` 需要已确认订单已有 count lines；需提供最小兼容的内部业务入口，在本方法之前写入现有 `wd.order.stocktake.line` | 不创建 Picking，不自动调整库存；确认只保存结果/差异 | 使用现有 line 字段存产品、counted quantity、internal Location、Lot/SN、Package；账面量、差异沿用现有计算/校验，再调用 `action_confirm_results()` | `stocktake.completed` |

七节点通过 WPI 的业务服务一次完成当前 Fact 所代表的动作；不得要求仓库用户在提交成功后人工二次 Validate/Confirm。原生 `button_validate()` 若返回标准 Wizard，应在同一请求按 Odoo 正式 API 完成相应处理，不跳过库存校验或直接写 `stock.quant`。新增 WMS hook 应保持现有 UI 与 Customer API 调用向后兼容，操作记录及库存结果仍由同一业务事务提交。

`wd.order.operation` 现有唯一订单/节点约束承担成功事实去重，Core Idempotency 以冻结 API Contract 规定的 Endpoint/API User/Scope/Key 范围处理请求并发/重复。Operation 扩展应令 `user_id` 继续表示实际 Odoo Execution User，另以 `operator_code` 记录现场操作人、`operation_time` 记录实际操作时间、`api_user_id` 记录外部身份、`received_at` 记录系统接收时间，`fact_details` 留存对应节点快照，`request_id` 关联 API Log。不同身份和时间不可混写。

## 7. 事务与 Webhook 投递

### 7.1 Fact 成功路径

```mermaid
sequenceDiagram
    participant P as Warehouse Partner
    participant C as Core Pipeline
    participant S as WPI Service
    participant O as Order Management
    participant DB as PostgreSQL Transaction
    participant W as Core Webhook Outbox
    participant CUST as Customer System
    P->>C: WH05-WH08 请求
    C->>S: 已认证上下文 + 请求关联信息
    S->>S: 校验 WH Endpoint、Project、订单、节点、操作人及完整 Fact
    S->>O: 调正式作业业务入口并传入已校验 Fact 上下文
    O->>DB: 更新节点/自动完成原生 Picking 和库存业务（若适用）
    O->>DB: 写 wd.order.operation、Fact 快照及身份/时间审计
    O->>W: 显式发布现有标准 Event 与匹配 Delivery
    DB-->>P: 同一业务事务提交后返回 Fact 响应
    W->>CUST: 提交后投递标准 Webhook HTTP
    CUST-->>W: Webhook 接收响应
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

实现采用事务性订单变更日志，不用当前订单状态轮询替代变化历史。

1. 在订单正式新增、影响对外业务内容的修改、取消事务内写入 change journal。
2. 每条 change 绑定订单类型、订单、Project 和授权归属，具备稳定的变化顺序；取消以可读的 tombstone/change 形式保留。
3. WH03 根据授权范围读取变化页；返回的变化类别足以让调用方识别新增、修改和取消。
4. 只有契约定义的成功同步点才推进客户端游标；分页并发写入不得造成漏读或重复执行副作用。允许重读时，合作仓应按稳定变化身份去重，精确语义在契约中定义。
5. 撤权立即影响后续请求；历史游标不能绕过当前授权。过期游标、日志保留和重新全量同步需给出契约行为。

实现以每次有效业务变化的时点快照为首选，避免下一次读取时订单已被后续修改而丢失中间变化语义；取消保存最小 tombstone。WH03 全量/增量返回快照字段、7 天 Cursor 有效期、30 天 Journal 保留期、过滤条件绑定和恢复流程均由 API Contract v1.0 冻结；实现须覆盖全量快照期间新增/更新/取消以及并发分页，不得由 CC 改写契约。

## 9. 非功能、安全及运维设计

- **授权失败默认拒绝：** 缺少有效 WH Endpoint/Project Scope、Owner、Warehouse 映射或对象归属不确定时不提供数据、不写 Fact。
- **执行权限：** 使用 Core 关联 Execution User 执行业务操作，按最小权限配置 ACL/Record Rule；不以超级用户业务写入。
- **秘密保护：** Secret、Token、凭据及敏感头不写入普通日志或 Fact；复用 Core 脱敏和安全配置。
- **可追踪性：** 请求 ID 将 API Log、Fact、订单操作、库存移动、Event、Delivery 关联；分别记录实际操作时间、系统接收时间、API User 和 Execution User。
- **并发控制：** 同一订单节点并发提交时，最多一个完整 Fact 能成功产生业务副作用。所用数据库唯一约束/锁定点在局部设计确认。
- **可恢复性：** 业务事务未提交时可按同一接口幂等策略重试；已经提交而 Webhook UNKNOWN 时按现有 Core 运维流程核对，不重新执行 Fact。
- **数据生命周期：** Order Change Journal 固定保留 30 天；Fact、API Log 和 Delivery 按各自现行审计/运维保留策略管理，不能在实现中静默删除必要审计关联。
- **性能：** 订单变更查询及库存查询的容量阈值、超时、分页上限等在接口契约及非功能设计中确定；本 TDD 不编造指标。

## 10. 部署、升级与回退

拟以 `wd_warehouse_partner_integration` addon 独立安装/升级，不改写现有 Customer Endpoint 配置及其标准契约。安装需具备 Core、Master Data、Order Management 的兼容版本；版本矩阵在实施计划阶段确认。

数据库结构迁移可能扩展 `wd.order.operation` 并新增 Order Change Journal 与 Project cursor 行；不新增授权关系表或独立 Fact 主表。若需对既有 Project 补齐 Warehouse/Owner，不在模块升级时静默猜测；发布前按 CC 结论处理。回退需停用 WPI Endpoint、保留既有作业审计、库存结果和 Delivery，不得因卸载/降级撤销已完成业务。

具体部署拓扑、Worker 数量、调度部署、灰度及回退命令属于标准发布运维配置，不改变本文件冻结的业务和对外协议。

## 11. 关键验证设计

下列为冻结验收设计，不表示测试已经实现或执行。开发按 AGENTS.md 的真实入口、业务断言和正反场景规范提供实际记录。

| 验证层 | 关键验证 | 必须观察的结果 |
|---|---|---|
| 单元/服务 | Project Scope 匹配、Project→Warehouse、Owner+Warehouse 映射、事实节点路由、操作人及时间解析、订单变更分类 | 对象范围正确；禁止空授权/跨 Project；7 个节点互不混淆；时间身份分离 |
| 模型/集成 | 四类订单每种有效变更均在同一事务记 change journal；Fact 与业务动作/库存/事件共同提交 | 提交时均持久化，异常回滚时均回滚；取消不被 active 查询过滤丢失；库存仅按原生流程变化 |
| API E2E（CC-07） | 真实 HTTP 调用 WH01–WH08；跨 Project、错误类型、非法节点/前置条件、越权单笔对象、重复/并发 Fact | 业务响应与 ORM 事实一致；拒绝请求没有 Fact 成功记录或库存副作用；重复不能重复记账 |
| WH03 Delta | 真实创建、更新、取消订单后从同步边界读取 | 三类变化可区分；取消不可漏；无权 Project 变化不可见；分页/重放满足最终冻结契约 |
| Webhook | Mock 外部接收端，成功、明确失败、超时/UNKNOWN 与业务异常回滚 | Event/匹配 Delivery 与业务提交一致；业务回滚无 HTTP；投递失败保留 Fact 和库存；UNKNOWN 不重复执行业务 |
| Customer 回归 | 对 IN01–IN06 及现有六种 Webhook 跑既有回归用例 | 现有客户协议、状态机、库存效果和事件行为无回归 |
| 最终闭环（CC-07 HVR） | 用连续数据完成客户下单→合作仓查询→七节点适用作业→库存处理→Customer System Webhook | Company/Owner/Project/Warehouse/订单/产品关联连续，业务状态与库存变化吻合 |

## 12. CC 实施约束

本节只列实施期间需要落实的内部技术细节，不作为重开 SRS、TDD 或 API Contract 的门槛；不得在 CC 中临时改变业务规则、外部字段、错误码、游标语义、事务边界或 CC 划分。

1. `wd_warehouse_partner_integration` 与冻结三模块之间的内部扩展接口；提供自动 Picking/盘点事实写入所需的向后兼容业务入口。
2. Project→Warehouse 权威字段为 Master Data `project.project.wd_warehouse_id`；订单的 `warehouse_id` 必须与其一致。既有数据缺失或不一致时由 CC-01 盘点并提交修复建议，不自动改写。
3. Core Project Scope 配置治理及 Customer 单 Scope/Partner 多 Scope、`business_type` 与 Endpoint 的配置校验；既有 Customer API User 统一迁移为 `customer`。不复制授权关系。
4. `wd.order.operation` 扩展字段落实身份/时间分离及完整 Fact 快照；`operator_code` 作为现场人员稳定标识。
5. 四类订单主表与订单行变更日志的事务性捕获钩子；严格实现冻结 Contract 的 WH03 快照字段、7 天游标有效期、30 天 Journal 保留和恢复规则。
6. 每个 Fact 节点对现有操作方法、Picking 和库存移动的调用映射；Picking 保留计划量且按实际 Fact 数量处理，不自动创建 Backorder。
7. 合作仓 Endpoint 接入 Core 配置/Registry 的内部实现；不得改变 Customer Endpoint 协议或增加重复授权模型。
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
| v0.2 | 2026-12-04 | Draft — 提交评审 | 复用 Core Project Scope；优先扩展 `wd.order.operation`；论证事务性 Order Change Journal；补齐七节点映射；Webhook 接收方为 Customer System。 |
| v1.0 | 2026-12-04 | **Frozen** | 冻结 API User 业务类型与 Endpoint 边界、正式入库 Lot/SN/Package 创建、实际数量 Picking 与不自动创建 Backorder、WH03 并发游标与保留策略、真实 Fact Webhook 数量及七个 CC 基线。 |
