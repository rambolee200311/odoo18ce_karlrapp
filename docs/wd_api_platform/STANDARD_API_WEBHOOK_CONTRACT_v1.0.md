# Standard API & Webhook Contract v1.0

## 文档信息

| 项目 | 内容 |
|---|---|
| 版本 | v1.0 |
| 日期 | 2026-12-03 |
| 状态 | Frozen |
| 适用模块 | `wd_master_data`、`wd_api_integration_core`、`wd_order_management` |
| 架构依据 | [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)（Frozen） |
| 实施依据 | [IMPLEMENTATION_PLAN_v1.0.md](./IMPLEMENTATION_PLAN_v1.0.md)（Frozen） |
| 前版 | [Standard API & Webhook Contract v0.2 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.2_Draft.md)（保留历史版本） |
| 设计输入 | [Existing Implementation Review v0.1](./EXISTING_IMPLEMENTATION_REVIEW_v0.1.md)、General API Integration Framework v0.7 原始归档 |

本文在 v0.1 和 v0.2 Draft 基础上冻结跨模块、跨 CC 的公共行为边界，不是完整 SRS/TDD。后续实施以本 v1.0 Frozen 为准；v0.1 与 v0.2 Draft 保留为历史版本。字段名、数据类型、精度、长度、HTTP 路由、状态枚举、模型字段和服务签名由对应 CC 确定。本文不改变已冻结的三模块架构、项目范围、九个实施工作包或业务范围。

## 1. 适用边界与实现原则

1. 新模块为 `wd_master_data`、`wd_api_integration_core` 和 `wd_order_management`。Core 与 Master Data 相互独立；Order Management 依赖两者。不得形成对旧客户模块的运行时依赖。
2. 本期六个标准入站 API 与六个标准 Webhook 是可直接调用的 BeeSmart 标准接口。它们由 Core 与 Order Management 提供，不要求先安装或调用任何客户 Adapter。
3. 客户协议 Adapter 是未来可选扩展，用于协议差异映射；它不得成为本期标准 API/Webhook 的必经层，也不扩大本期范围。
4. Core 提供客户无关的身份、配置/Registry、校验、幂等、限流、错误、日志、Pipeline 和 Webhook 投递能力。业务模块负责业务记录、业务规则、实际库存事实和具体对象授权关联。
5. 默认优先提取和改进 v0.7 与 Existing Implementation Review 中成熟且兼容的行为；旧模块数据模型、代码依赖、客户规则及未经批准的旧设计不自动成为新平台契约。
6. 业务事实、Webhook Event 和对应待投递 Delivery 在同一事务中保存。事务提交后才可发出 HTTP；`UNKNOWN` 不自动重发。

## 2. Configuration 与运行时管理数据

### 2.1 职责划分

| 内容 | 权威来源 | 公共约束 |
|---|---|---|
| JSON 协议与技术规则 | 版本化 JSON 配置 | 唯一权威来源，描述标准 Endpoint/Event 协议、字段规则及通用技术策略；不承载客户业务映射、库存操作或业务状态机 |
| 配置校验与加载结果 | Core Configuration Loader | 解析 JSON，按 Schema 和引用关系校验，形成已验证的运行时配置快照；请求处理期间不得各自绕过 Loader 去读文件 |
| Endpoint/Event Registry | Core Odoo Registry | 协议元数据是 JSON 配置的只读运行时投影；Registry 不得另行定义或覆盖协议。运行管理字段（如启停状态）可按权限维护；不得借 Registry 动态发明未定义的接口代码或执行逻辑 |
| API User、Endpoint 授权与 scope | Core 运行管理数据 | 关联外部身份、已支持 Endpoint 及标准化授权范围；实际数据对象与 scope 的关系由业务模块核验 |
| Webhook Subscription | Core 运行管理数据 | 选择已注册 Event Type、已支持目标 Endpoint、授权范围及 Manual/Automatic 投递方式；不复制 JSON 协议定义 |
| 凭据 | 安全存储或受控凭据引用 | API Secret 以不可逆摘要验证；出站密钥/Token 使用安全引用或受控存储。不得放入普通 JSON、UI 明文列表或日志 |
| 环境覆盖 | 部署环境配置/安全引用 | 可覆盖环境相关的 Endpoint 目标和凭据引用；不可静默改变已持久化 Delivery 的目标或业务快照 |

### 2.2 加载和变更行为

- JSON 是协议及静态技术规则的唯一权威来源。Endpoint/Event 的协议元数据、字段 Required、Type、Nullable、格式/长度限制、幂等策略、Rate Limit、超时/重试分类、Error Mapping、Log Masking 和标准事件 Schema 均由版本化 JSON 定义；Odoo Registry 仅展示已加载定义，不得通过 UI、ORM/RPC 写入或其他运行时管理数据修改、覆盖这些定义。启停、API User 授权、scope 和 Subscription 等运行管理数据仍由 Core 管理。
- 加载器必须校验 JSON 语法、支持的 Schema 版本、字段规则完整性、标识唯一性及 Registry 引用有效性。配置错误不能被隐式默认值掩盖，也不能以部分规则继续启用受影响的 Endpoint。
- Core 运行时仅使用完整且已验证的配置快照。配置重载应原子切换；正在处理的请求继续使用开始时取得的快照，不能在一次请求处理中混用新旧规则。
- 配置变更影响后续请求及新建事件；已经持久化的 Event/Delivery 保留其事实快照和目标身份。变更不能重新构造历史 Payload、改变业务事实或静默改投其他 Endpoint。
- Odoo Registry 保存运行管理关系，不取代 JSON 对协议/字段规则的定义。协议元数据在 Registry 中只读；停用 Endpoint、API User 或 Subscription 应阻止后续适用调用/投递，并按对应 CC 规定处理已有待处理记录；不得静默广播或自动改派。
- 不要求提供可视化 JSON 编辑器。配置状态 UI 可展示来源、版本/指纹、最后加载结果和错误；具体字段、加载触发方式及生效界面由 CC 确定。

## 3. 身份、关联和授权范围术语

| 概念 | 含义 | 不应混同为 |
|---|---|---|
| API User | 外部系统调用方的技术身份、凭据及其 Core 授权关系 | Odoo 后台用户、客户名称或业务货主记录 |
| Execution User | API User 必须关联的 Odoo `res.users` 执行身份；多个 API User 可关联同一个 Execution User | 外部认证凭据身份或业务授权范围 |
| Token/Credential | 证明 API User 身份或向远端认证的凭据 | API User 本身、业务对象身份或业务授权范围 |
| Endpoint | 已注册的标准 API/远端投递目标能力及其协议元数据 | 任意可执行代码或客户业务 Handler |
| Request Correlation ID | 将一次 HTTP 请求及其日志、错误和服务调用串联起来的请求关联标识 | 幂等键或业务单号 |
| Idempotency Key | 识别一次应避免并发重复副作用的操作/事件身份 | 请求追踪 ID、报文指纹或业务对象本身 |
| Business Object Identity | 由业务模块定义的订单、产品、实盘结果等业务记录身份 | Core 幂等记录或 Token |
| Authorization Scope | Core 使用的标准化公司、货主、项目、仓库等范围标识 | 业务模型 Recordset 或单靠传入范围即可证明业务对象归属 |
| Event / Delivery | 一次已确认业务事件及该事件对某个订阅目标的一次投递 | 同一对象的业务状态或库存移动 |

Core 认证 API User、检查 Endpoint 授权并匹配 Core 保存的标准 scope。每个 API User 必须关联一个有效的 Odoo `res.users` Execution User；多个 API User 可以共享同一个 Execution User。API User 负责外部认证、Token、Endpoint 授权和 scope；业务 Handler 必须以关联的 Execution User 身份执行 ORM，让 Odoo 原生 ACL、Record Rule 及 `create_uid`/`write_uid` 生效，不得默认使用超级用户或以 `sudo()` 绕过业务权限。API User 授权与 Execution User 的 Odoo 权限必须同时满足；Execution User 停用时，关联 API User 不得执行授权业务操作。Core 只提供身份关联和执行身份上下文，不替业务模块执行业务 ORM。

Company、Owner、Project、Warehouse 的 scope 标识由调用上下文/业务模块映射为标准化值；Core 不查询 Master Data 或 WMS 自定义模型。业务模块必须检查目标订单、产品、库存或事件事实实际属于已授权的公司/货主/项目/仓库范围，不能仅凭客户端声明的 scope 通过。

请求关联标识用于端到端追踪；幂等键用于并发和重复执行控制；业务键由对应业务能力确定。三者可以通过日志和 Event 关联，但不得相互代替。

## 4. 八大通用组件基本行为

| 组件 | 公共行为契约 |
|---|---|
| API User | 外部认证身份与 Odoo 执行身份分离但必须关联：API User 保存外部凭据及 Core 授权，必填 Execution User 指向 `res.users`。多个 API User 可以映射同一 Execution User。只有 API User 和 Execution User 均有效、启用时才可执行；每个 API User 仅能调用明确授权的 Endpoint 和范围。业务 ORM 以 Execution User 执行，保留原生 ACL、Record Rule 与创建/修改审计，不得默认超级用户或绕过权限。凭据轮换/停用应阻止旧凭据继续取得新的有效授权。API Log 应同时记录外部 API User 与 ORM Execution User。 |
| Token | 负责 Token 签发或出站获取、过期、撤销与状态管理。过期或撤销的 Token 必须拒绝；Token 明文不在后台详情、普通日志或持久化审计记录中显示。需要刷新时，多 Worker 协调不能只依赖进程内锁；具体生命周期/刷新策略由 CC 确定。 |
| Required Validator | 按 JSON 配置逐层检查必填字段，包括对象、数组元素和嵌套路径。缺失或为 `null` 的必填值一律报错，不受 `Nullable` 设置影响；`0` 和 `false` 是有效值，不可视为空。非必填字段缺失可通过；非必填字段的 `null`、空字符串按 `Nullable`/字段规则判定。不得自动补默认值或修改输入。 |
| Type Validator | 与 Required 独立，按配置验证 JSON 类型及规定格式；默认严格类型，不静默把数字字符串转数字、把空值转零或把不合法文本修复为合法值。合法 `0`/`false` 不可误判。字段范围、业务合法性由业务 Handler/服务检查。 |
| Idempotency | 对 Inbound 与 Outbound 使用不同处理阶段，但共享稳定身份、原子并发保护、执行结果和审计关联。并发重复请求不得重复产生业务副作用或同时发送同一事件。Inbound 的幂等占位、业务写入和成功结果必须在同一数据库事务提交，不得将成功幂等记录与业务写入分开提交；并发请求以稳定键原子协调。事务回滚或处理进程中断时，未提交的占位、业务写入和成功结果一并回滚，后续请求按既定策略重新判定，不得伪装成成功。Outbound 必须在 HTTP 发送前持久化并提交基于稳定事件身份的发送占位，避免多 Worker 同时发送；发送后崩溃或无法判定远端是否处理的占位须恢复为 `UNKNOWN` 并等待人工核对，禁止自动重发。是否重放成功结果、拒绝重复操作或允许新的业务生命周期由 Endpoint 策略与业务生命周期共同决定；指纹变化本身不授予业务许可。明确失败仅按已配置策略重试。Core 不硬编码业务模型、状态字段或生命周期，也不承诺远端 exactly-once。 |
| Rate Limiter | 按 API User/Endpoint 等配置范围控制速率，先于业务 Handler 执行。超限请求不得进入业务写入。启用限流时阈值必须为有效正值；限流状态须在多 Worker 间共享/原子协调，不能只使用进程本地计数。阈值及响应映射由配置/CC 决定。 |
| Error | 提供统一结构化错误类别：Authentication、Authorization、Validation、Idempotency、RateLimit、Transport、Business、Internal。Core 负责通用错误对象及技术错误；业务模块提供具体业务原因。错误对外映射不得泄漏堆栈或秘密；明确失败与结果未知必须可区分。协议格式/HTTP 映射由标准 Endpoint 契约配置。 |
| Log | 追加记录真实入站请求、实际外发尝试、结果、耗时、关联标识、Endpoint、方向、API User/执行者、业务对象/事件关联及错误分类。需对 Secret、Token 和敏感头脱敏；日志写入故障不得覆盖原始业务异常。取消、未发送、确认、失败、UNKNOWN 和人工处理等操作要保留可追溯关联。详细字段、保留期及权限由对应 CC 确定。 |

Required、Type、Idempotency、Rate Limiter、Error 和 Log 由统一 Pipeline 调用；Controller 不得按 API 复制一套组件逻辑或绕过公共入口。组件的配置结构和详细实现由对应 CC 确定，遵守本节行为约束。

## 5. Inbound/Outbound Pipeline 与处理责任

### 5.1 Inbound Pipeline

所有标准入站 API 通过同一逻辑 Pipeline。接口 Controller 仅负责 HTTP 接入/响应适配，不重复实现通用处理：

1. 识别已注册 Endpoint 并建立请求关联上下文。
2. 认证 API User/Token，检查 Endpoint 授权和 Core scope。
3. 按 Endpoint 策略执行限流；拒绝时不进入业务 Handler。
4. 解析 JSON 并依次执行 Required、Type 等公共协议校验。
5. 对具有业务副作用的请求进入幂等协调，原子获得本次执行权或返回该策略规定的重复/处理中结果；只读库存查询不创建持久化业务幂等记录。
6. 调用标准业务 Handler/Service；业务模块校验具体业务对象、生命周期、主数据关联和授权范围关系。
7. 将成功或结构化错误映射为标准接口响应，写入关联 API Log；业务写入及其成功幂等结果按同一事务提交，事务失败时不得留下成功幂等结果。

认证、限流、校验、幂等或业务失败均应经过统一错误和日志路径；失败不得留下不完整业务记录或库存副作用。库存查询保持只读：不写业务记录、不改变库存，也不创建持久化业务幂等记录；其认证、限流、请求关联和日志行为仍遵循 Pipeline。入站业务幂等成功结果与业务数据必须原子提交。各组件事务边界、日志独立提交方式和精确响应映射由 CC-02/03/07 决定。

### 5.2 Outbound Pipeline

标准 Webhook 由业务模块在业务事实完成点发布；Pipeline 负责通用投递，而不猜测业务状态：

1. 业务模块完成并持久化事实，显式发布已登记事件及事实快照。
2. Core 依据已启用的 Subscription、Endpoint 和授权范围生成对应 Delivery；按配置确定 Manual 或 Automatic。
3. 调度/授权用户从 Delivery 进入统一 Pipeline；校验固定 Payload、检查幂等/并发占位、加载目标凭据并执行限流。
4. 发送实际 HTTP 请求，保留请求关联；按远端响应及传输结果分类成功、明确失败或 `UNKNOWN`。
5. 追加 API Log 并更新 Delivery/幂等处理视图。失败/未知不得覆盖业务模块已提交的实际业务事实。

Webhooks 使用本期标准事件和默认标准 Payload；不依赖客户 Adapter。以后如需客户特有协议，可在 Pipeline 外提供可选转换扩展，仍复用 Core 处理和审计能力。

### 5.3 三层职责

- **Core**：身份和授权、通用配置/Registry、校验、限流、幂等、错误/日志、HTTP Pipeline、事件订阅/Delivery 机制。
- **Business Handler/Service（Order Management）**：标准业务 API 的可执行实现；业务键与生命周期判断、主数据及业务对象校验、业务事实读写、实际作业边界、事件触发及标准事实快照。
- **Adapter（可选）**：只在未来需要客户协议差异时做字段/响应转换或客户特有映射。本期标准接口不调用也不依赖它。

## 6. 六个标准入站 API 的业务动作

六个能力都应作为本期可实际调用的标准接口直接提供；不需客户 Adapter 才能完成标准请求。

| 标准 API | 支持动作/语义 | 业务边界 |
|---|---|---|
| 入库订单 | 创建、修改、取消 | 接收入库指令并维护订单事实，不因 API 请求本身增加库存；后续实际收货/上架依据原生库存作业 |
| 出库订单 | 创建、修改、取消 | 接收出库指令并维护订单事实，不因 API 请求本身减少库存；后续实际出库作业依原生库存作业 |
| 移库订单 | 创建、修改、取消 | 接收内部移库指令；只有实际完成的内部 Transfer 改变对应库位库存 |
| 盘点订单 | 创建、修改、取消 | 创建/维护盘点任务或范围；指令本身不是实盘结果或库存调整 |
| 产品维护 | Upsert（新增或更新） | 根据对应 CC 定义的标准业务身份创建或更新产品资料；不得创建/调整库存 |
| 库存查询 | 只读查询，无订单动作 | 返回调用方授权范围内的实际物理库存。数量反映已记账库存，不扣除预留量；不创建持久化业务幂等记录。可用量若未来提供须独立定义，不能冒充物理库存 |

### 6.1 订单修改与取消的实际作业约束

四类订单接口支持创建、修改、取消，但不得以接口动作覆盖已经发生的仓储事实：

- 修改或取消前必须由业务 Handler 读取权威订单和实际作业状态，校验当前操作在该生命周期仍被允许。
- 已完成的 Picking、Transfer、实盘确认或其他实际作业事实不可通过更新订单报文删除、覆盖或回滚；已经记账的库存移动不得由取消指令隐式反转。
- 如果业务事实已使原订单不能修改/取消，返回明确业务错误，不产生部分更新或库存副作用。需要纠正已完成业务时，应走对应已批准的独立业务流程，不由本契约推导新规则。
- 各订单类型允许修改/取消的具体状态及作业前置条件由 CC-06/07 按本期流程确定；状态枚举不在本文冻结。

入库、出库、移库、盘点的业务 API 只处理业务订单，不将“收到接口请求”视为实际作业完成，也不因此直接发布完成类 Webhook。

## 7. 六个标准 Webhook 触发和库存事实

下列业务触发点为跨模块公共契约。它们是业务事实节点，不是 Odoo `stock.picking` 的技术状态值；技术状态枚举和模型字段由 CC-06/08 确定。

| Event Code | 业务触发节点 | 权威业务事实 | 与实际库存记账的区分 |
|---|---|---|---|
| `inbound.received` | 验货确认完成 | 入库业务记录及已确认的验货结果 | 事件本身不创建额外库存移动；物理库存只由实际 Incoming 库存作业按 Odoo 原生流程记账 |
| `inbound.completed` | 上架完成 | 与订单关联的实际上架/已完成入库作业事实 | 读取实际作业结果，不从预报重复记库存；本事件不额外创建第二个 Picking 或重复加库存 |
| `outbound.prepared` | 查验拣货完成 | 出库订单及实际拣货、查验完成事实 | 事件本身不扣库存；若对应原生 Outgoing Picking 在该作业阶段被实际完成，库存减少只记在该 Picking 一次 |
| `outbound.shipped` | 实际离仓确认 | 出库订单的实际离仓事实 | 离仓确认只记录业务状态/事件，不创建第二张 Picking、不重复扣减库存 |
| `transfer.completed` | 实际移库完成 | 已完成内部 Transfer 及实际来源/目标作业事实 | Odoo 原生 Transfer 完成时记录一次库位移动；Webhook 不创建额外库存移动 |
| `stocktake.completed` | 实盘结果确认完成 | 已保存并确认的实际盘点结果 | 完成事件不等于盘点调整；实际库存调整仅在明确的原生库存调整业务操作发生时记账 |

所有事件仅由 Order Management 在对应业务事实完成节点显式发布。Core 不监听任意 ORM `write` 或仅凭技术状态字段推断事件。实际库存记账时点以原生 Picking/Transfer 完成及对应已批准业务流程为准；验货、查验、离仓、盘点确认等状态操作不另行制造重复移动。

## 8. Webhook Event、Delivery 与投递模式

### 8.1 对象关系与订阅

- **Event** 表示一个已发生的标准业务事件，有稳定事件身份及不可变的业务事实快照。
- **Delivery** 表示该 Event 发往一个匹配 Subscription/Endpoint 的独立投递任务。一个 Event 可对应零个或多个 Delivery；同一事件不会因为订阅数而重复执行业务操作。
- 订阅范围必须经过授权匹配，不得跨公司、货主、项目或仓库广播。Core 只匹配标准化范围，业务模块负责确认源业务对象归属。
- 没有启用且匹配的 Subscription 时，业务操作及 Event 记录仍按业务/审计要求正常提交，但不创建对外投递，不发 HTTP。新增 Subscription 不自动补发历史 Event。
- Subscription 的变化影响后续 Event；已有 Event/Delivery 及固定目标快照不会被静默改写或重新指向其他客户。

### 8.2 Manual / Automatic

Subscription 支持两种公共投递模式：

- **Automatic**：业务事实、Event 和待投递 Delivery 先在同一事务提交；提交后由调度器执行投递。
- **Manual**：业务事实及 Event/待投递 Delivery 同事务提交，Delivery 等待有权用户明确触发；触发只投递既有事件，不重复确认、修改或执行原业务事实。

模式归属配置及状态枚举由 CC-04 确定。两种模式都使用相同 Outbound Pipeline、凭据、限流、幂等、Error 和 Log 能力。

### 8.3 原子持久化、固定快照和重试

1. 业务事实、Event 和匹配 Subscription 的 Delivery 必须同事务持久化。业务回滚则 Event/Delivery 一并回滚，不能留下可发送任务。
2. 事务提交后方可发送 HTTP。远端失败不回滚已提交业务事实；业务状态与投递状态分别记录。
3. 发出 HTTP 前，Core 必须先基于稳定业务事件身份原子领取 Delivery，并将发送占位写入数据库且单独提交，然后才开始网络 I/O。相同事件在占位有效期间只能由一个 Worker 发送；不同用户、进程或标签页不能绕过该占位并发发送。若无法提交占位，不得发送 HTTP。
4. 事件 Payload 从业务完成时的权威事实构造并固定保存。首次发送或重试都使用同一业务快照/Payload；不能因为当前库存或订单后来变化而重新计算旧事件报文。
5. 明确失败可以依据配置及协议许可由授权流程重试；是否自动重试及次数/间隔由 CC-04 确定。重试不得创建重复业务 Event。
6. 超时、连接中断、发送占位后进程异常退出或其他不能判断对方是否处理的情形为 `UNKNOWN`。它不得被自动重发策略选中；启动恢复或运维扫描发现遗留发送占位时，若无法证明请求在网络发送前失败，必须归为 `UNKNOWN`，不得自动重新发送；应进入受控核对流程，记录证据和处理人，再由授权用户执行允许的动作。能确证 HTTP 尚未发出的失败可按明确失败流程处理。
7. 多 Worker 领取须通过共享持久化机制原子协调，不得依赖进程内锁。发送占位和恢复状态的具体枚举由 CC-03/04 确定，但必须维持“先持久化占位、后网络发送；不确定则 UNKNOWN、禁止自动重发”的顺序与安全约束。
8. 同一成功 Delivery 的再次发送、未知结果确认/解除、人工重试均须符合授权、幂等和审计要求。Core 不承诺单方面实现远端 exactly-once。

## 9. 连续业务主链与事件覆盖

最终集成验证使用同一组连续业务数据，执行：

**主数据准备 → 产品维护 → 期初库存查询 → 入库 → 移库 → 出库 → 盘点 → 最终库存查询**。

| 顺序 | 业务步骤 | 接口/业务入口 | 事件覆盖 | 必须沿用的事实 |
|---|---|---|---|---|
| 1 | 准备公司、客户、货主、项目、仓库、库位、收发类别及库存规则 | Master Data 正式功能 | — | 建立后续订单共用的身份、范围与库位 |
| 2 | 新增/更新产品及追踪属性 | 标准产品 Upsert | — | 后续入库、移库、出库、盘点使用同一产品/变体 |
| 3 | 读取期初实际库存 | 库存查询 API | — | 查询授权范围内已记账的物理库存，不扣预留 |
| 4 | 创建入库订单并完成验货 | 入库订单 API + 实际业务入口 | `inbound.received` | 同货主、仓库、产品、批次/SN、托盘；订单指令不替代实收 |
| 5 | 完成实际入库/上架 | 原生 Incoming 作业 + 实际上架确认 | `inbound.completed` | 只有原生作业按业务流程完成时记入实际库存；作业明细是移库输入 |
| 6 | 创建并完成内部移库 | 移库订单 + 原生内部 Transfer | `transfer.completed` | 使用前序实际库存、托盘、批次/SN和库位事实；只产生实际的一次库位移动 |
| 7 | 创建出库订单，完成拣货及查验 | 出库订单 API + 实际业务入口 | `outbound.prepared` | 使用移库后的实际库存和相同业务身份；缺货/预留遵从业务规则 |
| 8 | 确认实际离仓 | 出库业务确认 | `outbound.shipped` | 只记录离仓事实；不创建第二张 Picking 或再次扣减库存 |
| 9 | 创建盘点指令、录入并确认实盘结果 | 盘点订单 API + 实盘业务入口 | `stocktake.completed` | 盘点对象取自前序作业后的实际剩余库存；事件不自动调整库存 |
| 10 | 读取最终库存 | 库存查询 API | — | 与期初库存、实际入库、移库、出库和盘点结果对应核对 |

同一主链必须保持 Company、Owner、Project、Warehouse、Product、Lot/SN、Package/托盘和业务单据的关联连续；以前序作业产生的真实结果作为后续步骤的输入。不得用互不关联的历史订单、直接写库存余额或事后手工补造记录替代主链事实。库存预期变化按实际完成的 Odoo 原生库存作业逐节点断言，Webhook/API 的调用本身不能产生额外库存变化。

## 10. Core 与业务授权边界

1. Core 验证 API User/Token、Endpoint、API 级授权范围及 Endpoint/Event Subscription 目标；Core 的授权输入只能使用 Core 自有授权数据和标准化范围标识。
2. Order Management 负责核实具体入库/出库/移库/盘点订单、产品和库存记录确实属于调用/事件范围；Master Data 管理相关主数据，不由 Core 查询。
3. Event 发布前由业务模块检查来源记录与事件范围匹配。投递前 Core 再检查 API User、Endpoint、Subscription 是否有效且范围兼容；任何一侧失败均不发送。
4. 未提供范围、范围无法映射或业务对象不匹配时拒绝访问，不降级为全局读写或广播。

## 11. 对应 CC 的局部设计与验收边界

本契约固定公共语义，但不提前冻结具体模型、字段名、字段级 Schema、状态值、Python 服务签名或模块文件布局。

| CC | 本契约明确的公共输入 | CC 内确定的局部内容 |
|---|---|---|
| CC-01 | API User、Token、Endpoint/Event Registry、scope 与配置职责边界 | Registry 数据结构、Token/Endpoint 局部行为、字段、菜单和 ACL |
| CC-02 | Required/Type/Error/Log 行为、字段规则来源和脱敏原则 | JSON 配置 Schema、错误详细格式、日志字段及视图 |
| CC-03 | 统一 Inbound/Outbound Pipeline、Idempotency 与 Rate Limiter 行为 | 业务键接入接口、并发/事务细节、状态记录及限流算法 |
| CC-04 | Event/Delivery、订阅模式、原子 Outbox、固定快照、UNKNOWN 约束 | Delivery 模型/状态、调度、授权 UI、重试策略和最小 Dashboard |
| CC-05 | Master Data 正式业务边界 | 原生模型扩展、主数据关系和独立菜单/权限 |
| CC-06 | 订单实际作业边界、事件事实来源及库存节点原则 | 订单/作业状态枚举、作业 UI、原生库存业务绑定 |
| CC-07 | 六个标准 API 的动作、物理库存口径、真实作业约束 | 每个 API 的请求/响应 Schema、路由、业务键、错误映射和事务验收 |
| CC-08 | 六个标准事件的触发节点及投递公共规则 | 快照字段、事件身份粒度、Payload Schema、触发接入和验证 |
| CC-09 | 连续业务主链、数据责任和完整事件覆盖 | 最终数据集、Mock 细节、端到端步骤和模拟 HVR 判定记录 |

所有标准接口必须通过对应 Pipeline；Controller 或单个业务 API 不得重复实现认证、限流、字段校验、幂等、错误/日志或外发重试机制。

## 12. 已明确的公共契约与本地待定细节

本版本新增并明确的公共行为包括：Configuration 与 Registry 分层及 JSON 唯一权威来源、八大组件基本责任、必填字段 null 拒绝、四类订单的创建/修改/取消、产品 Upsert、物理库存查询口径及无持久化业务幂等记录、实际作业状态约束、六事件触发节点、Manual/Automatic 投递、Event/Delivery 关系、无订阅行为、入站幂等事务一致性、出站持久化发送占位与异常恢复、Outbox 固定快照和 UNKNOWN 处理、统一 Pipeline、授权概念边界、连续业务主链以及标准接口可脱离客户 Adapter 独立调用。

以下仍交由相应 CC 确定：逐字段协议及版本/路由、字段长度和可空细节、业务键的具体组成、状态枚举、模型字段、Token TTL/Header 细节、scope 标准字符串序列化、Webhook Payload 结构/稳定 ID 精确粒度、连接和读取超时数值、失败重试次数/间隔、配置文件路径及具体重载命令、日志保留期。不得据此推导出额外业务规则。

## 13. 参考资料及版本历史

- [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md) 和 [IMPLEMENTATION_PLAN_v1.0.md](./IMPLEMENTATION_PLAN_v1.0.md) 是当前冻结基线。
- [General API Integration Framework v0.7 原始归档](../wd_api_integration_core/General_API_Integration_Framework_v0.7_Draft.txt) 提供八大组件、声明式 JSON、Pipeline 和 Webhook Outbox 的设计输入；其候选字段、旧模块建议和具体技术选择不是自动冻结项。
- [Existing Implementation Review v0.1](./EXISTING_IMPLEMENTATION_REVIEW_v0.1.md) 分类了可参考的成熟能力、需解耦改进部分及新增开发范围；旧测试记录不替代新平台验收。
- [Standard API & Webhook Contract v0.1 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.1_Draft.md) 与 [v0.2 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.2_Draft.md) 保留为历史版本，不被本文件覆盖。

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-03 | Draft | 首版公共边界，定义六个入站能力、六个事件、模块关系、授权边界和测试数据责任。 |
| v0.2 | 2026-12-03 | Draft | 补足 Configuration、八大组件、标准订单动作、Webhook 触发/投递、统一 Pipeline、授权语义、连续主链及标准接口独立可调用要求；字段级和局部设计仍留给 CC。 |
| v1.0 | 2026-12-03 | Frozen | 冻结公共契约；明确必填 null 拒绝、JSON 是唯一协议配置来源且 Registry 协议元数据只读、库存查询不创建持久化业务幂等记录、入站幂等与业务事务一致性、出站持久化发送占位及 UNKNOWN 异常恢复。 |
| v1.0 Addendum | 2026-12-03 | Frozen | CC-01 实施后补充 API User 与 Execution User 的必需关联、共同授权约束、以 Execution User 执行 ORM 及双身份审计要求；未改变其他已冻结公共语义。 |
