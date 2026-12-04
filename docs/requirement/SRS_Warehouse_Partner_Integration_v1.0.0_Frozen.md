# Warehouse Partner Integration 软件需求规格说明书（SRS）

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目名称 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md |
| 版本 | v1.0.0 |
| 状态 | Frozen |
| 前版 | [SRS v0.3 Draft](SRS_Warehouse_Partner_Integration_v0.3_Draft.md)（保留，不覆盖） |
| 编制日期 | 2026-12-04 |
| 业务负责人 / 批准记录 | 用户于 2026-12-04 在本对话明确指示“冻结SRS”；依据该指示冻结本业务基线 |
| 技术负责人 | 待指定；不影响本 SRS 的业务冻结 |
| 上游业务基线 | 无独立批准的合作仓业务规范；本草案基于本任务要求及现有代码/契约审查 |
| 现有参考基线 | Standard API & Webhook Contract v1.0（Frozen）；Project Constitution v1.1（Frozen）；Implementation Plan v1.0（Frozen，适用于现有三模块项目） |
| 下游设计文档 | TDD 与 Implementation Plan v0.1 Draft（并行起草中，不作为本 SRS 冻结条件） |
| 目标发布位置 | [BeeSmart Developer Portal](https://apidev.beesmartlogistics.com/)（本次未访问或发布） |

> 本文为新项目的需求草案，不修改现有三模块项目的冻结契约。本文件中的「现有」指截至编制日对当前仓库代码、已提交的标准契约和相关验收报告所作的静态审查结论；它不表示本次重新运行了自动化测试或重新执行了 HVR。

---

## 0 文档说明

### 0.1 目的与边界

本文定义 Warehouse Partner Integration 项目的业务目标、角色、功能需求、业务规则、授权原则、与现有 Customer Integration 的关系、验收标准及已确认决策。它回答业务上「必须提供什么行为」，不规定数据库模型、字段类型、索引、路由实现、鉴权算法、并发锁、任务调度、模块依赖或 UI 技术方案。

八个 API 的业务编号、HTTP Method 与名称，以及本文件明确的已确认业务规则构成本 SRS 的业务基线。具体 URL、字段、报文、状态枚举、分页/增量游标表达、错误码、幂等键和版本策略由接口契约定义；模型设计、部署架构及实现约束由后续技术设计定义。这些契约/技术细节不是本 SRS 冻结的前置条件，也不重新打开 API Core 通用规则或已确认的仓储业务规范。

### 0.2 规范措辞

「必须 / 不得」为强制要求；「应 / 不应」为原则要求；「可」表示允许。带有 `FR`、`BR`、`ROLE`、`NFR` 或 `AC` 编号的条目均须在评审后保留或正式变更，并应可验证。

### 0.3 追溯和单一事实来源

角色与权限以第 4 章为准，业务规则以第 6 章为准，订单作业节点及现有 Webhook 映射以第 7 章为准，验收判定以第 11 章为准。其他章节通过编号引用，避免重复定义。

---

## 1 业务背景与目标

### 1.1 业务背景

BeeSmart 当前仓储业务已通过标准 Customer API 接收客户订单与产品资料、查询实物库存，并在 BeeSmart 内完成仓储作业、记账和标准 Webhook 通知。现有业务订单覆盖入库、出库、移库和盘点；自营仓作业通过 BeeSmart 的业务操作及库存流程记录事实。

合作仓需要依据客户下达的订单执行仓储作业，并将实际作业结果交回 BeeSmart。若合作仓只在自身系统中更新进度，BeeSmart 无法以统一业务记录处理事实、维护库存和发布客户事件；若为合作仓另建一套专用业务协议或旁路状态/库存写入，又会形成与自营仓不同的业务口径。

本项目在现有 API Core 和仓储业务能力基础上建立合作仓标准接入能力：合作仓按授权查询库存和四类订单，逐项提交实际作业事实，由 BeeSmart 执行与自营仓相同的业务处理、库存记账和事件发布。项目应形成独立、可供合作仓接入的标准协议，并在完成评审和发布准备后交付至现有 BeeSmart Developer Portal。

### 1.2 业务目标

- 为合作仓提供一致的标准 API，用于库存查询、订单查询和实际作业事实提交。
- 使合作仓与自营仓的订单作业、库存口径、操作记录及客户 Webhook 事件具有相同业务含义。
- 基于 Project 等已授权业务范围隔离合作仓数据，阻止跨项目读取和写入。
- 复用 API Core 和现有仓储业务服务，避免重复建设认证、校验、幂等、限流、日志、事件和投递等通用能力。
- 不破坏现有 Customer Integration 的协议与业务行为。

本草案没有可用的现状基线数据，因此不承诺响应时间、吞吐量、可用率或效率提升百分比；可量化的非功能指标须经评审补充。

### 1.3 顶层产品约束

1. **事实来源统一：** 合作仓提交的是实际作业事实；BeeSmart 是业务处理、订单作业结果、库存账及对客事件的权威记录方。
2. **禁止旁路写状态/库存：** 合作仓不得直接覆盖订单状态或库存数量。Facts 必须由 BeeSmart 校验并交给相应业务处理流程。
3. **统一业务口径：** 同一业务节点无论由合作仓还是自营仓执行，均应产生相同语义的订单状态、业务记录、库存结果和标准 Webhook。
4. **按授权范围隔离：** 每个请求均受 API User 授权项目及适用仓库范围约束；未授权、无法确定或与业务对象不匹配时拒绝访问，不扩大为全局访问。
5. **共用通用平台：** 两类 API User 使用统一 API Core；不新建合作仓专属 Adapter，也不复制 API Core 通用组件。
6. **契约先于实现：** 本 SRS 固定已确认的业务规则，包括第 12 章五项决策；字段和分页由接口契约定义，模型与部署架构由技术设计定义，不以这些细节阻止本 SRS 评审/冻结。

---

## 2 产品定位与系统上下文

### 2.1 能力类型

本项目是面向合作仓的业务域 API 接入能力，建立在 BeeSmart 通用 API Core 与仓储业务服务之上。API Core 仍为 Customer API User 与 Warehouse Partner API User 提供共用的身份、校验、日志和集成基础能力。

### 2.2 参与方

- **Customer API User：** 代表客户系统发起现有 Customer Integration 请求；每个此类 API User 对应一个 Project。
- **Warehouse Partner API User：** 代表合作仓系统查询授权业务数据、提交作业事实；一个此类 API User 可对应多个 Project。
- **合作仓操作人员：** 在仓库现场实际执行作业；每条成功提交的 Fact 必须记录实际操作人员及实际操作时间，并与调用/执行身份和系统接收时间区分。
- **BeeSmart 仓储业务：** 验证请求范围，处理订单事实和库存业务，记录作业操作，并按现有规则发布客户 Webhook。
- **BeeSmart 管理/支持人员：** 管理 API 身份、授权范围和接入状态，并在授权职责内审计处理结果。
- **Customer 系统：** 通过现有标准 Webhook 接收相关仓储事件。

### 2.3 上下游关系

| 方向 | 对象 | 业务关系 |
|---|---|---|
| 上游 | Customer Integration API | 客户下达订单；维持既有 API 契约与业务行为 |
| 上游 | Warehouse Partner API | 合作仓读取已授权库存/订单，并提交实际仓储作业事实 |
| 业务处理 | BeeSmart 仓储业务 | 校验事实，推进业务处理及适用的库存记账，形成操作记录 |
| 下游 | 现有标准 Webhook | 将符合现有事件触发条件的仓储结果通知订阅客户 |
| 文档发布 | BeeSmart Developer Portal | 发布经批准的合作仓接入协议及必要的版本说明 |

---

## 3 项目范围

### 3.1 本期范围

1. 定义 Customer API User 与 Warehouse Partner API User 的业务身份分类及 Project 授权关系。
2. 提供 WH01–WH08 八个标准合作仓 API，覆盖库存列表、单库存查询、四类订单列表/单笔查询、四类实际作业事实提交。
3. 为合作仓查询和提交行为实施 Project 及适用仓库的业务授权校验。
4. 将合作仓 Facts 接入与自营仓作业一致的业务处理、操作留痕、库存记账及现有标准 Webhook 发布流程。
5. 保持 Customer Integration 协议与业务功能兼容，不将 Warehouse Partner 专属业务要求混入现有客户接口。
6. 形成合作仓标准接入协议，按正式发布流程发布到现有 BeeSmart Developer Portal。

### 3.2 明确排除

- 重建认证、Token、API User、字段校验、错误、日志、限流、幂等、Pipeline、Webhook Subscription 或 Outbox 等通用能力；由现有 API Core 提供并按其契约使用。
- 修改或替换现有 Customer Integration API、标准 API/Webhook 契约或既有客户业务流程；任何确有必要的兼容性变更须另行评审和变更。
- 建立合作仓专属 Adapter、客户逐一专属协议映射或绕过统一业务服务的专用库存账。
- 让外部合作仓直接写入订单生命周期状态、库存数量或直接发布客户 Webhook；本期不提供外部 Fact 更正/撤销 API。
- 在本 SRS 阶段决定技术模型、数据库字段、Endpoint URL、请求/响应 Schema、状态代码、幂等键构成或实现架构。
- 本次任务中的代码开发、TDD、Implementation Plan、部署实施及 Developer Portal 实际发布。

### 3.3 业务规则基线

第 12 章记录的五项业务规则已纳入本版基线，不再列为待决项。具体接口字段、分页/增量游标和幂等键由接口契约定义；模型和部署架构由技术设计定义，不构成本 SRS 业务评审/冻结的前置条件。

---

## 4 角色与业务权限

### 4.1 角色定义

| 角色编码 | 角色名称 | 职责 |
|---|---|---|
| ROLE-WPI-01 | Customer API User | 调用既有 Customer Integration 能力；恰好关联一个 Project，遵循原有 Customer API 授权边界 |
| ROLE-WPI-02 | Warehouse Partner API User | 调用 WH01–WH08；可获授权关联一个或多个 Project，仅访问其授权范围内的业务对象 |
| ROLE-WPI-03 | Warehouse Partner Operator | 实际执行对应仓储作业的现场人员；每条成功 Fact 必须记录该人员身份 |
| ROLE-WPI-04 | BeeSmart API/业务管理员 | 按职责维护 API 身份及授权关系，并查询接入审计信息 |
| ROLE-WPI-05 | BeeSmart 仓储操作人员 | 通过现有自营仓业务入口执行同一仓储作业并产生相同业务口径的事实 |

### 4.2 权限矩阵

| 角色 | 查询订单 | 查询库存 | 提交作业 Facts | 配置 Project 授权 | 查看接入审计 |
|---|:---:|:---:|:---:|:---:|:---:|
| ROLE-WPI-01 Customer API User | 仅既有客户接口范围 | 仅既有客户接口范围 | 否（除既有协议明示能力外） | 否 | 仅既有授权 |
| ROLE-WPI-02 Warehouse Partner API User | 授权 Project 内 | 授权业务范围内 | 授权 Project 内 | 否 | 按既有 API Core 授权 |
| ROLE-WPI-03 Warehouse Partner Operator | 由所属合作仓权限决定 | 由所属合作仓权限决定 | 通过 ROLE-WPI-02 身份提交本人作业事实 | 否 | 按既有 API Core 授权 |
| ROLE-WPI-04 BeeSmart API/业务管理员 | 按管理职责 | 按管理职责 | 不代替仓库伪造事实 | 是 | 是 |
| ROLE-WPI-05 BeeSmart 仓储操作人员 | 按现有业务权限 | 按现有业务权限 | 通过现有业务入口 | 否 | 按现有授权 |

### 4.3 数据隔离

- Warehouse Partner API User 通过其授权的一个或多个 Project 获得业务访问范围；每个 Project 对应一个 Warehouse。订单查询/Fact 处理受订单 Project 范围约束。
- Customer API User 必须且只能绑定一个 Project；不得借 Warehouse Partner 的多 Project 能力扩大客户身份权限。
- 合作仓不得仅凭请求中自报的 Project、Owner、Warehouse 或 Order 标识取得权限。BeeSmart 必须核验 API User 授权与目标记录真实业务归属一致。
- 订单记录按授权 Project 隔离。库存按 Owner + Warehouse 管理，不按 Project 隔离；获授权 Project 所对应的 Owner + Warehouse 库存按该口径共享，具体业务规则见 BR-WPI-16。

---

## 5 功能需求

### 5.1 身份与 Project 授权

#### FR-WPI-01 API User 业务类型

**触发条件：** BeeSmart 管理员创建、维护或启停外部 API User。  
**业务行为：** 系统必须区分 Customer API User 与 Warehouse Partner API User，并让两者复用统一 API Core 的身份认证和通用请求处理能力。  
**业务结果：** 调用方类型对应适用的 Project 基数、API 能力和业务范围；既有 Customer API User 行为继续遵循其原协议。  
**异常 / 边界：** 未分类、停用或无有效授权的身份不得访问相应业务 API；不得默认赋予全局范围。

#### FR-WPI-02 Customer API User 单 Project 关系

**触发条件：** 管理员配置 Customer API User 授权。  
**业务行为：** 一个 Customer API User 必须对应且仅对应一个 Project。  
**业务结果：** 该身份能使用既有客户集成授权访问该 Project 范围。  
**异常 / 边界：** 未绑定 Project 或绑定多个 Project 时，授权配置不得生效；不得因本项目改变既有 Customer API 协议。

#### FR-WPI-03 Warehouse Partner API User 多 Project 关系

**触发条件：** 管理员配置合作仓 API User 授权。  
**业务行为：** 一个 Warehouse Partner API User 必须能够对应一个或多个经批准的 Project。  
**业务结果：** WH01–WH08 请求仅在该身份获授权的 Project 集合内执行。  
**异常 / 边界：** 未绑定任何 Project、Project 已停用或请求 Project 不在授权集合时，拒绝访问且不产生业务副作用。

#### FR-WPI-04 业务对象归属校验

**触发条件：** 任一查询或 Fact 请求定位 Project、订单、库存或作业范围。  
**业务行为：** 系统必须同时校验调用身份授权与目标业务对象的实际 Company、Project、Owner 及适用 Warehouse 关系；订单 Warehouse 必须符合其 Project 对应的 Warehouse 业务关系。  
**业务结果：** 只返回或处理与授权范围匹配的对象。  
**异常 / 边界：** 对象不存在、对象不属于请求范围、归属冲突或无法确定实际归属时，拒绝处理；不得根据客户端声明覆盖业务对象的真实归属。

### 5.2 标准查询 API

下列编号、Method 和业务名称为本项目的接口清单基线。实际 URL、字段、分页、排序、增量游标/标记、查询过滤项及错误响应由后续合作仓协议确定。

| 编号 | Method | API | 业务覆盖 |
|---|---|---|---|
| WH01 | GET | Inventory List | 授权范围内库存列表 |
| WH02 | GET | Single Inventory | 单一库存记录/明细 |
| WH03 | GET | Order List | 入库、出库、移库、盘点订单列表及订单新增/修改/取消增量同步 |
| WH04 | GET | Single Order | 入库、出库、移库、盘点单笔订单 |
| WH05 | POST | Inbound Fact | 入库验货、上架实际事实 |
| WH06 | POST | Outbound Fact | 出库拣货下架、查验拣货、离仓实际事实 |
| WH07 | POST | Transfer Fact | 移库完成实际事实 |
| WH08 | POST | Stocktake Fact | 盘点完成实际事实 |

#### FR-WPI-05 WH01 Inventory List

**触发条件：** 已认证且获授权的 Warehouse Partner API User 请求库存列表。  
**业务行为：** 系统必须依据 Warehouse Partner API User 已授权 Project 对应的 Owner + Warehouse 范围，返回符合查询条件的实物库存记录。  
**业务结果：** 查询结果反映 BeeSmart 权威库存事实；库存按 Owner + Warehouse 管理，不增加 Project 库存维度，同一 Owner、Warehouse 下关联多个 Project 时共享同一库存口径。  
**异常 / 边界：** 查询范围缺失、越权或无法解析时拒绝；不得泄露未授权 Owner/Warehouse 的库存；同一 Owner、Warehouse 下库存按 BR-WPI-16 在关联 Project 间共享，也不得更改库存或订单。

#### FR-WPI-06 WH02 Single Inventory

**触发条件：** 已认证且获授权的 Warehouse Partner API User 请求单一库存对象或库存明细。  
**业务行为：** 系统必须依据已授权 Project 对应的 Owner + Warehouse 范围校验目标库存，并返回其库存信息。  
**业务结果：** 返回结果与 WH01 的 Owner + Warehouse 共享库存口径一致，不因 Project 不同而拆分同一 Owner、Warehouse 的库存。  
**异常 / 边界：** 对象不存在或不属于授权范围时不得返回其敏感业务内容；外部响应格式遵循获批接口契约。

#### FR-WPI-07 WH03 Order List（含增量同步）

**触发条件：** 已认证且获授权的 Warehouse Partner API User 请求订单列表。  
**业务行为：** 系统必须支持查询入库、出库、移库和盘点四类订单，并限制在授权 Project 及获批 Warehouse 范围；必须支持增量同步，使合作仓能够识别自上次成功同步点之后的订单新增、修改及取消。  
**业务结果：** 返回记录可识别其订单类型及 BeeSmart 中当前有效业务状态；增量同步必须将新增、修改及取消作为可识别的业务变化提供给合作仓，不得因订单已取消或当前状态筛选而使该变化静默消失；状态定义沿用业务权威状态，不接受合作仓覆盖。  
**异常 / 边界：** 越权查询必须拒绝或按已批准策略返回不暴露数据的结果；不得跨 Project 混合汇总。增量标记、游标和字段表达由接口契约定义。

#### FR-WPI-08 WH04 Single Order

**触发条件：** 已认证且获授权的 Warehouse Partner API User 请求单笔订单。  
**业务行为：** 系统必须支持读取四类订单的单笔业务信息，并校验其 Project、Owner 及适用 Warehouse 归属。  
**业务结果：** 返回订单当前 BeeSmart 记录以及协议批准可公开的作业状态/历史。  
**异常 / 边界：** 不存在或越权订单不得泄露订单内容；不得因读取而产生状态变化或重复事件。

### 5.3 标准仓储事实提交 API

WH05–WH08 是合作仓提交实际作业事实的业务入口。Facts 表示实际执行结果，不是状态更新命令。提交后的事实处理、库存记账及事件发布必须遵循第 6、7 章。

#### FR-WPI-09 WH05 Inbound Fact

**触发条件：** 合作仓在已授权入库订单上完成一项入库作业并提交其实际事实。  
**业务行为：** 系统必须分别支持「验货」与「上架」两个可独立确认、独立记录的业务节点；每个订单的每个节点通过一次完整 Fact 提交完成，并校验订单类型、Project 授权及该节点的既有前置条件。实际数量可以与计划数量不同，数量差异本身不得作为拒绝 Fact 的唯一理由。  
**业务结果：** BeeSmart 通过与自营仓一致的业务处理流程记录对应入库作业；需要记账的实际入库作业按统一库存口径处理；满足现有事件触发条件时发布 `inbound.received` 或 `inbound.completed`。  
**异常 / 边界：** 同一节点重复提交不得重复执行库存副作用；订单状态不允许、事实归属不匹配或其他既有业务校验不通过时不得产生部分业务结果。本期不支持分批累计完成；Fact 更正/撤销通过 BeeSmart 内部业务流程处理。

#### FR-WPI-10 WH06 Outbound Fact

**触发条件：** 合作仓在已授权出库订单上完成一项出库作业并提交其实际事实。  
**业务行为：** 系统必须分别支持「拣货下架」「查验拣货」和「离仓」三个可独立确认、独立记录的节点；每个订单的每个节点通过一次完整 Fact 提交完成，并校验既有前置条件。实际数量可以与计划数量不同，数量差异本身不得作为拒绝 Fact 的唯一理由。  
**业务结果：** BeeSmart 通过与自营仓一致的业务处理流程记录节点；实际出库记账只发生于对应真实库存作业；满足现有事件触发条件时发布 `outbound.prepared` 或 `outbound.shipped`。  
**异常 / 边界：** 不得因重复事实重复扣减库存、跳过必要节点或先于实际出库作业确认离仓；本期不支持分批累计完成；Fact 更正/撤销通过 BeeSmart 内部业务流程处理。

#### FR-WPI-11 WH07 Transfer Fact

**触发条件：** 合作仓完成已授权移库订单的实际移库并提交结果。  
**业务行为：** 系统必须校验订单 Project、其对应 Warehouse、来源/目标业务范围，并把实际移库事实交由与自营仓一致的仓储处理流程；每个订单的移库完成节点通过一次完整 Fact 提交，实际数量可以与计划数量不同。  
**业务结果：** BeeSmart 记录独立的移库完成操作，按同一库存口径反映实际位置变化，并在成功完成后发布 `transfer.completed`。  
**异常 / 边界：** 来源、目标、产品、货主或授权范围不匹配时不得记账或发事件；重复提交不得重复移动库存；本期不支持分批累计完成，Fact 更正/撤销通过 BeeSmart 内部业务流程处理。

#### FR-WPI-12 WH08 Stocktake Fact

**触发条件：** 合作仓完成授权盘点订单并提交实盘结果。  
**业务行为：** 系统必须校验盘点订单范围及实盘结果，并通过一次完整 Fact 记录该订单的盘点完成业务事实；实盘数量可以与账面量不同。  
**业务结果：** BeeSmart 保留盘点结果及与账面库存的业务核对信息，并在确认后发布 `stocktake.completed`。  
**异常 / 边界：** 盘点事实不得被默认为库存调整；未批准的差异处置不得自动改写库存；本期不支持分批累计完成，Fact 更正/撤销通过 BeeSmart 内部业务流程处理。

### 5.4 统一业务处理与事件发布

#### FR-WPI-13 复用仓储业务处理

**触发条件：** 任一 WH05–WH08 Fact 通过身份、授权及业务校验。  
**业务行为：** 系统必须调用与自营仓相同业务语义的仓储处理能力，校验相同前置条件、记录同类业务事实，并采用相同库存业务规则。合作仓请求不得直接赋值订单生命周期状态或库存数量。  
**业务结果：** 合作仓和自营仓对同一节点产生一致的订单状态含义、操作记录类别、库存结果和事件触发语义。  
**异常 / 边界：** 处理失败时不得产生部分业务终态、虚假操作成功记录或不一致的客户事件；回滚/错误业务语义应符合 Core 和仓储业务的批准契约。

#### FR-WPI-14 独立操作留痕

**触发条件：** BeeSmart 接受一个有效作业节点事实。  
**业务行为：** 系统必须为每个业务节点独立记录实际操作人员（Operator）、实际操作时间（Operation Time）、调用 API User、用于业务执行的 Execution User、BeeSmart 系统接收时间（Received Time）、来源订单、事实类型及对应 API 请求。  
**业务结果：** 可区分同一订单上各节点的确认情况和先后关系；Operator/Operation Time 表示现场真实作业主体与时间，API User 表示外部调用身份，Execution User 表示 BeeSmart 业务执行身份，Received Time 由 BeeSmart 在收到请求时记录；四者不得混用，Received Time 不得以请求中提供的 Operation Time 替代，审计信息必须可追溯且不得被后续普通状态修改覆盖。  
**异常 / 边界：** 被拒绝事实不得作为已完成作业展示；成功处理的 Fact 缺少实际操作人员或实际操作时间时不得被接受。各信息在接口中的字段表达由接口契约定义。

#### FR-WPI-15 兼容现有标准 Webhook

**触发条件：** 合作仓事实经 BeeSmart 处理后达到现有标准事件的触发条件。  
**业务行为：** 系统必须使用既有 Event/Subscription/Outbox 业务通道及事件契约向已订阅客户发出相同标准事件，不得由合作仓直接调用客户 Webhook；业务 Fact、适用库存处理结果、对应 Event 及匹配订阅产生的 Delivery 必须按现有标准事务规则一致持久化，且只在业务事务提交后投递 HTTP。  
**业务结果：** 对客事件与自营仓同类作业事件语义一致；Event 和 Delivery 来源于已接受并处理的业务事实，事件事实与库存业务结果保持一致。  
**异常 / 边界：** 没有匹配订阅时不向未授权目标广播；Webhook 投递失败或结果未知不得撤销已提交的业务事实或库存处理，投递状态按现有 Webhook 契约独立处理，不得由 WPI 另行重发或改写语义。

#### FR-WPI-16 Customer Integration 向后兼容

**触发条件：** WPI 能力被设计、配置、升级或运行。  
**业务行为：** WPI 必须与现有 Customer Integration 使用相同 API Core，但保持 Customer API 的既有 endpoint、协议、业务语义和授权边界。  
**业务结果：** 启用 WPI 不得改变既有 Customer API 的请求/响应、订单业务效果、库存口径或 Webhook 行为。  
**异常 / 边界：** 如发现无法避免的兼容性影响，必须先记录影响并经客户接口契约评审批准；不得在 WPI 实现中静默改变现有行为。

#### FR-WPI-17 标准接入协议发布

**触发条件：** 合作仓协议完成业务及接口评审并取得发布批准。  
**业务行为：** 项目必须交付合作仓标准接入协议，覆盖 WH01–WH08、认证/授权边界、事实语义、错误/重复处理、Webhooks 关联和兼容/版本规则，并按门户发布流程提交至 BeeSmart Developer Portal。  
**业务结果：** 合作仓可从目标 Developer Portal 获得当前批准版本协议，且其内容与批准的接口契约一致。  
**异常 / 边界：** 未获批准、发布失败或门户内容无法核对时不得标记为已发布；本 SRS 起草不构成门户发布授权或发布完成证据。

#### FR-WPI-18 Fact 更正与撤销边界

**触发条件：** Warehouse Partner 发现已提交 Fact 有误或需撤销。  
**业务行为：** 本期 WH05–WH08 不提供外部 Fact 更正或撤销 API；合作仓不得通过重写已接受事实、直接改订单状态或调整库存来更正。异常转由 BeeSmart 内部既有业务流程处理。  
**业务结果：** 外部接入协议内的 Fact 作为已接收作业事实保留审计；内部处理按 BeeSmart 业务权限和流程处置。  
**异常 / 边界：** 内部异常处置不得伪装成新的合作仓 Fact；具体内部纠错操作遵循现有业务规范。

---

## 6 业务规则

| 编号 | 规则 |
|---|---|
| BR-WPI-01 | Customer API User 恰好关联一个 Project；Warehouse Partner API User 可关联多个经批准的 Project。二者是不同业务身份类别，但复用统一 API Core。 |
| BR-WPI-02 | 每个 Project 只能归属一个 Owner；Project 与 Owner 的关系必须在任何订单、库存查询或 Fact 被接受前可验证。未配置 Owner 的 Project 不得形成可处理仓储订单。 |
| BR-WPI-03 | 每个入库、出库、移库或盘点 Order 必须且只能归属一个 Project；订单 Owner 由该 Project 的唯一 Owner 业务关系确定。 |
| BR-WPI-04 | 一个 Warehouse Partner API User 只有在其明确获授权的 Project 集合中，才可查询或提交相应业务数据；传入 Project 编码本身不构成授权。 |
| BR-WPI-05 | 每个 Project 对应一个 Warehouse；Warehouse Partner API User 通过授权一个或多个 Project 获得业务授权。订单按 Project 授权，库存授权范围遵循 BR-WPI-16。 |
| BR-WPI-06 | Fact 是实际仓储作业事实，不是客户端指定的 Order 状态、库存余额、库存调整或 Webhook 命令。订单生命周期和库存账只能由 BeeSmart 相应业务处理流程产生。 |
| BR-WPI-07 | 同一订单内的验货、上架、拣货下架、查验拣货、离仓、移库完成、盘点完成分别确认、分别留痕。不得以一个汇总状态替代多个独立作业节点。 |
| BR-WPI-08 | 作业节点必须满足现有仓储业务前置条件：验货后方可完成上架、拣货下架后方可查验、实际出库完成后方可离仓、实际库存作业后方可确认移库。合作仓单次完整 Fact 不得绕过这些条件。 |
| BR-WPI-09 | 库存数量只由 BeeSmart 完成的对应实际库存业务改变。只记录确认/查验/盘点结果的节点不得产生额外库存移动；盘点差异本身不是已批准的库存调整指令。 |
| BR-WPI-10 | 适用事件沿用现有触发事实：`inbound.received`（验货确认）、`inbound.completed`（入库/上架完成）、`outbound.prepared`（查验拣货完成）、`outbound.shipped`（离仓确认）、`transfer.completed`（移库完成）、`stocktake.completed`（盘点结果确认）。 |
| BR-WPI-11 | 事件由 BeeSmart 在相关业务处理达到触发条件时按现有标准 Webhook 流程发布；合作仓只能提交事实，不得指定任意 Event Code、订阅目标或替换事件快照。 |
| BR-WPI-12 | WH01/WH02 查询的库存口径、WH03/WH04 返回的状态语义及 Facts 的业务后果必须与 BeeSmart 对同类自营仓业务使用的定义一致；客户/合作仓协议不得各自创造相互矛盾的内部业务含义。 |
| BR-WPI-13 | Fact 请求遵循已冻结的 API Core 通用处理规则及接口契约；WPI 不另建或改变通用规则。外部 Fact 更正/撤销按 BR-WPI-18 处理。 |
| BR-WPI-14 | 同一作业 Fact 引起的业务记录、适用库存处理结果、标准 Event 与所有匹配订阅产生的 Delivery 必须在同一业务事务中一致提交或回滚；无匹配订阅时不创建 Delivery。业务事务未提交不得投递。Webhook HTTP 投递在业务提交后发生，投递失败或 UNKNOWN 不撤销已经提交的业务事实及库存处理，Delivery 后续处置与业务事实状态分离并遵循既有 Webhook 契约。 |
| BR-WPI-15 | WH03 增量同步必须让合作仓识别同步范围内订单的新增、修改和取消；取消变化不得因订单不再属于一般活动订单查询结果而消失。增量游标/标记和传输格式由接口契约定义。 |
| BR-WPI-16 | 库存沿用 Owner + Warehouse 管理口径，不增加 Project 库存维度。同一 Owner、Warehouse 下关联多个 Project 时，这些 Project 共享同一库存；WH01/WH02 查询须按该口径呈现。 |
| BR-WPI-17 | 每个订单的每个作业节点一次提交完整 Fact，不支持分批累计或以多次部分 Fact 达成节点完成。实际数量可与计划数量不同，BeeSmart 按实际作业事实及现有仓储业务规则处理；数量差异本身不构成拒绝理由。 |
| BR-WPI-18 | 本期不提供外部 Fact 更正或撤销 API。已接收事实发生异常时，由 BeeSmart 内部业务流程处理并保留审计；合作仓不得直接覆盖事实、订单状态或库存。 |
| BR-WPI-19 | 合作仓订单读取为只读，不改变订单生命周期状态。订单修改与取消沿用现有订单生命周期规则及状态约束；WH03 增量同步反映按现有规则成功生效的新增、修改和取消。 |

---

## 7 作业节点与现有 Webhook 对照

### 7.1 合作仓提交的业务事实

| 订单类型 | 独立事实节点 | 现有自营仓业务入口/完成条件（代码审查结果） | 当前标准事件对应 |
|---|---|---|---|
| 入库 | 验货 | 确认验货；当前不单独产生库存移动 | `inbound.received` |
| 入库 | 上架 | 当前要求相关入库 Picking 已完成；确认节点后订单完成 | `inbound.completed` |
| 出库 | 拣货下架 | 当前要求订单已确认且已有出库 Picking；留痕，不扣库存 | 无独立标准事件 |
| 出库 | 查验拣货 | 当前要求先完成拣货下架；留痕，不改库存 | `outbound.prepared` |
| 出库 | 离仓 | 当前要求相关出库 Picking 已完成；完成订单，不重复扣库存 | `outbound.shipped` |
| 移库 | 移库完成 | 当前要求相关内部 Picking 已完成；记录完成操作 | `transfer.completed` |
| 盘点 | 盘点完成 | 当前确认实盘结果；记录差异但不自动调整库存 | `stocktake.completed` |

WH05/WH06/WH07/WH08 分别承载上述对应类型的事实提交。每个订单的每个作业节点通过一次完整 Fact 提交完成；本期不支持以多个部分 Fact 累计完成节点，也不提供外部 Fact 更正/撤销 API，分别遵循 BR-WPI-17、BR-WPI-18。

### 7.2 现有订单状态的业务含义

当前代码的四类订单均具有草稿、已确认、完成、取消等生命周期概念；入库另有验货/上架状态，出库另有拣货下架/查验/离仓状态。状态字段受业务入口保护，不应被外部直接写入。移库完成依赖库存作业完成，盘点完成只确认盘点结果，不自动改库存。具体枚举和外部呈现格式属于后续接口契约/设计，不能仅根据当前内部状态名称推定外部 API 状态值。

---

## 8 现有能力与新增需求审查结果

### 8.1 当前代码中可复用的能力（现状）

| 能力 | 当前仓库证据 | 对 WPI 的意义与限制 |
|---|---|---|
| 通用 API 身份与认证 | `mymodules/wd_api_integration_core/models/api_user.py`、`api_token.py`、`controllers/token.py` | 已有 API User、凭据摘要、Token 和 Execution User 关联能力；当前没有 Customer/Partner 两类业务身份和各自 Project 基数规则。 |
| 标准授权 scope | `models/api_scope.py`、API User 的 `scope_ids`、`api_pipeline.py` | Core 可保存并校验标准化 scope；业务模块仍须核验对象真实归属。当前标准业务 Controller 以 Project scope 为主要入站范围，尚无合作仓角色授权模型。 |
| 通用请求 Pipeline | Core 的 `api_pipeline.py`、validators/errors/log/rate_limit/idempotency 模型与配置 | 已有统一认证/校验/限流/幂等/错误/日志处理能力；WPI 应复用这些能力，而非复制实现。具体 Endpoint 配置与 WPI 请求语义尚未定义。 |
| 四类订单与 Project/Owner 关系 | `mymodules/wd_order_management/models/order_base.py` 及 inbound/outbound/transfer/stocktake 模型 | 四类订单均有必需 Project；Owner 由 Project 关系派生；订单约束校验 Project/Owner/Warehouse 公司关系。当前 Project 上 Owner 关系字段是单值，但可为空；尚无 WPI API User 与其 Project 集合的配置行为。 |
| 业务作业状态保护及操作历史 | `models/order_operation.py`、四类订单业务方法和 `views/order_views.xml` | 自营仓有业务动作、前置校验和逐节点操作记录；生命周期字段阻止普通直接写入。操作记录现有模型针对内部业务用户，不能据此认定外部 Fact 写入/审计链路已完成。 |
| 原生库存作业 | `models/stock_picking.py`、订单类型业务方法 | 入库、出库、移库的实际库存由相关库存作业处理；确认/查验等节点不应重复产生库存移动。WPI 尚无将合作仓实际作业事实导入同等库存业务流程的入口。 |
| 库存查询 | `models/standard_api_service.py`、`controllers/standard_api.py` | 已有标准物理库存查询入口 `POST /wd_api/v1/inventory/query`，接受业务查询条件并按 Project/Owner/Warehouse 检索实际库存；不是本需求的 WH01 GET/WH02 GET，也不等同于合作仓多项目授权语义。 |
| 现有 Customer 标准入站 API | `controllers/standard_api.py`、`standard_api_service.py` 及 `wd_order_management/config/api_core/` | 当前标准入口包括四类订单操作、产品 Upsert 和库存查询（契约标识 IN01–IN06）；与 WH01–WH08 的目标、Method 和用途不同。必须保持兼容。 |
| 标准 Webhook 与 Outbox | `wd_api_integration_core/models/api_webhook.py`、`api_webhook_service.py`；订单模型的事件发布入口 | 已有六种标准事件及事务性 Outbox/Delivery 处理，可作为 WPI 完成业务后的下游通知通道；合作仓不应自建对客事件通道。 |
| 隔离与集成验收资产 | 三个模块的 tests、`docs/wd_api_platform/CC-09_Final_E2E_HVR_Report.md` | 仓库存在独立模块及连续主链验收材料。本次仅审查文档/代码，不重新运行测试；这些材料不是 WPI API 已通过验收的证据。 |

### 8.2 尚不存在、属于本项目新增的业务能力

1. Customer API User 与 Warehouse Partner API User 的业务身份分类及不同 Project 授权基数。
2. Warehouse Partner API User 的多 Project 管理、授权生效/撤销和 Project 范围校验行为。
3. WH01–WH08 八个合作仓 API，包括四类订单事实提交 API；现有接口不能因名称相似或内部服务可用而视为已具备这些对外契约。
4. 合作仓查询的多 Project 过滤、单笔记录越权防护及库存/订单查询契约。
5. 合作仓提交的作业事实进入现有订单业务处理、库存记账与事件发布的闭环。
6. 事实来源 API User、Execution User、实际操作人员/时间、系统接收时间与业务操作记录之间的审计关联。
7. WH01–WH08 的合作仓接入协议及 Developer Portal 发布内容。
8. WH03 增量订单同步能力；现有 Customer 标准 API 的订单创建/更新/取消能力不等同于合作仓订单查询增量 feed。
9. Fact 的 Operator、Operation Time、API User、Execution User、Received Time 分离审计及 Fact 到现有业务/库存流程的接入行为。

### 8.3 代码审查发现的现有业务约束

- Project 有 Customer、Owner 和默认 Warehouse 关系；当前 `wd_owner_id` 是单一关联，但不是必填。订单必须带一个 Project，Owner 来自该 Project，且需通过订单范围校验。
- 订单同时保存具体 Warehouse；代码检查 Warehouse 与 Company 的关系，但当前业务代码没有统一强制订单 Warehouse 等于 Project 默认 Warehouse。v0.3 的 Project 对应一个 Warehouse 及合作仓授权规则属于本项目基线，需由后续设计实现。
- 当前作业方法按订单级一次完成流程实现，例如一个关联的实际 Picking；没有在代码中形成完整的多批次合作仓 Fact 语义。
- 订单 lifecycle 受业务入口控制；盘点确认只记录实盘和差异，不自动调整库存。
- 当前 `api_scope` 是 Core 的规范化标识，不关联业务模型；Core 不能仅凭 scope 自身确认订单或库存的真实 Owner/Project/Warehouse 归属。

---

## 9 业务流程

### 9.1 主业务闭环

```mermaid
sequenceDiagram
    participant C as Customer System
    participant B as BeeSmart
    participant W as Warehouse Partner
    participant H as Customer Webhook
    C->>B: 通过既有 Customer API 下达订单
    B-->>W: WH03/WH04 查询授权 Project 内订单
    W->>W: 执行入库/出库/移库/盘点作业
    W->>B: WH05/WH06/WH07/WH08 提交实际 Fact
    B->>B: 校验身份、Project、订单和作业条件
    B->>B: 记录作业事实并处理业务/适用库存记账
    B->>H: 达到现有触发条件后发布标准 Webhook
```

图示为业务链路，不定义 HTTP 报文、同步/异步实现、响应状态或各节点的网络往返次数。

### 9.2 查询与事实处理

1. 合作仓系统以 Warehouse Partner API User 身份访问 WH01–WH04；BeeSmart 校验有效身份、Endpoint 权限、Project 授权及业务对象归属。
2. 合作仓读取订单后在自身仓储现场执行对应操作。BeeSmart 查询 API 只读，不会确认订单或预占/移动库存；订单修改与取消沿用 BR-WPI-19 的既有生命周期规则。
3. 合作仓将每个已完成作业节点的实际事实通过相应 WH05–WH08 API 提交。
4. BeeSmart 验证事实与订单类型、授权 Project、Owner、Warehouse 及作业前置条件相符，再由统一业务处理流程执行；拒绝的事实不得产生成功的业务状态/库存/事件副作用。
5. BeeSmart 记录独立操作审计；当处理结果达到现有标准事件触发点时，沿用现有标准 Webhook 通知已订阅客户。

---

## 10 非功能需求

| 编号 | 需求 |
|---|---|
| NFR-WPI-01 | WH01–WH08 必须遵循现有 API Core 冻结基线的公共规则；WPI 不得复制、绕过或另行定义 Core 通用行为。 |
| NFR-WPI-02 | Fact 的实际操作人员、实际操作时间、API User、Execution User 和 BeeSmart Received Time 必须能分别审计，满足 FR-WPI-14。 |
| NFR-WPI-03 | 查询和 Fact 处理必须满足第 4 章业务授权隔离；拒绝的请求不得泄露越权业务数据或形成作业副作用。 |
| NFR-WPI-04 | Fact、适用库存处理、Event 和 Delivery 必须满足 BR-WPI-14；Webhook 投递失败不得撤销已提交的业务事实或库存结果。 |
| NFR-WPI-05 | 合作仓能力上线不得改变现有 Customer Integration 协议及业务功能，满足 FR-WPI-16。 |
| NFR-WPI-06 | 性能、容量、保留期、可用性和响应时限等量化指标目前缺少业务基线，应在接口契约或技术设计阶段依据业务输入确定；不得在本草案中虚构数值。 |

---

## 11 验收标准

以下为本项目业务验收标准草案。评审确认后，测试应通过真实 HTTP API 和真实仓储业务服务执行；出站 Webhook 可使用本地 Mock 接收端，但必须验证 BeeSmart 实际发送及持久化业务结果。静态代码检查、Endpoint 存在或模型字段存在不能单独作为功能通过证据。

| 编号 | 前置条件、动作及预期结果 |
|---|---|
| AC-01 | 配置一个 Customer API User、一个 Warehouse Partner API User、两个 Project 和相应业务记录；证明 Customer 身份只可绑定一个 Project，而 Warehouse Partner 可绑定并访问两个已授权 Project。尝试访问第三个未授权 Project，验证拒绝且无数据泄露/副作用。 |
| AC-02 | 在每个授权 Project 中准备四类订单；通过 WH03 查询并通过 WH04 分别读取单笔记录，断言四类订单覆盖完整且无未授权订单返回。 |
| AC-03 | 准备相同 Owner、Warehouse 下关联两个 Project 的库存及其他 Owner/Warehouse 库存；分别经 WH01/WH02 查询，断言前者使用同一共享库存口径、不会按 Project 重复或拆分，未授权 Owner/Warehouse 不可见。 |
| AC-04 | 对入库订单分别一次性提交验货和上架完整事实，断言两节点独立留痕、实际数量不同于计划数量时不会仅因差异被拒绝，业务前置条件生效，库存按实际入库处理，并触发对应的 `inbound.received` 与 `inbound.completed`。再次以部分 Fact 累计同一节点应不被接受为第二次完成。 |
| AC-05 | 对出库订单分别一次性提交拣货下架、查验拣货和离仓完整事实，断言节点独立留痕、数量差异本身不导致拒绝、既有顺序约束生效，库存只在实际出库作业中减少一次，并触发 `outbound.prepared` 与 `outbound.shipped`。 |
| AC-06 | 对移库订单一次性提交移库完成事实，断言来源/目标及实际库存位置变化一致、实际数量与计划不同不单独构成拒绝条件、无重复移动，并发布 `transfer.completed`。 |
| AC-07 | 对盘点订单一次性提交完整盘点事实，断言实盘数与账面数不同时仍记录核对结果，库存没有因确认盘点而自动变化，并发布 `stocktake.completed`；分批累计不得形成第二次节点完成。 |
| AC-08 | 对四类订单分别尝试未授权订单、错误 Project/Owner/Warehouse、订单状态不允许、缺少前置节点及不合法 Fact；断言请求拒绝，不产生误记账、订单错误完成、操作成功记录或 Webhook。 |
| AC-09 | 对 Fact 请求执行重复、并发、超时后重送和失败场景，按现有 API Core 基线及批准的接口契约断言业务副作用、审计记录与请求结果符合规则；另验证外部接口不提供 Fact 更正/撤销，异常由 BeeSmart 内部流程接管。 |
| AC-10 | 使用一组连续业务数据完成 Customer API 下单、Warehouse Partner 查询/作业/Fact 提交、BeeSmart 业务及库存处理、标准 Webhook 通知闭环；证明对象、Project、Owner、Warehouse 和库存前后关系连续。 |
| AC-11 | 在启用 WPI 前后使用已批准的 Customer Integration 回归场景，比较接口契约和业务结果，证明既有协议及功能未发生未批准变化。 |
| AC-12 | 在 BeeSmart Developer Portal 发布已批准的合作仓协议，逐项核对页面/文档的 WH01–WH08、版本和批准内容；记录实际可访问位置与发布证据。起草 SRS 本身不满足本验收项。 |
| AC-13 | 对成功提交的每一类 Fact，断言保存了实际操作人员、实际操作时间、API User、Execution User 与系统接收时间，且五项身份/时间含义互不替代；缺少 Operator 或 Operation Time 的提交被拒绝。 |
| AC-14 | 通过真实 Fact API 制造业务处理失败，断言业务事实、适用库存结果、Event 和 Delivery 同事务回滚且未发出 Webhook；另使 Mock Webhook 接收端失败，断言已提交的业务事实和库存结果保留、Delivery 失败状态独立记录，不因投递失败而撤销业务。 |
| AC-15 | 通过 WH03 建立初始同步后，分别创建、修改并取消授权 Project 内订单，再执行增量同步；断言合作仓能识别三类变化，取消记录不会静默消失，且未授权 Project 的变化不可见。 |
| AC-16 | 通过 WH03/WH04 读取订单前后核对订单生命周期状态未变化；对订单修改/取消通过现有 Customer Integration 入口执行，断言仍受现有订单状态约束，WPI 查询不增加或放宽状态转换。 |

---

## 12 已确定业务决策

以下五项依据本轮评审结果纳入 v0.3 业务基线，并已反映在第 4–11 章及对应 BR/FR/AC 中。本版没有未决业务规则。接口字段、分页/增量游标、幂等键由接口契约确定；模型和部署架构由技术设计确定，不是本 SRS 业务评审或冻结的前置条件。

| 编号 | 业务规则 | 本版采用的规则 | 对应基线 |
|---|---|---|---|
| BD-01 | 仓库授权 | 一个 Project 对应一个 Warehouse；Warehouse Partner API User 通过关联多个已授权 Project 获得业务授权。 | BR-WPI-05、FR-WPI-03/04 |
| BD-02 | 库存归属 | 沿用 Owner + Warehouse 库存管理口径，不新增 Project 库存维度；同一 Owner、Warehouse 下的多个 Project 共享库存。 | BR-WPI-16、FR-WPI-05/06 |
| BD-03 | 分批 Fact | 本期每个订单的每个作业节点一次提交完整 Fact；允许实际数量与计划数量不同，不支持分批累计完成。 | BR-WPI-17、FR-WPI-09–12 |
| BD-04 | Fact 更正 | 本期不提供外部 Fact 更正和撤销 API；异常通过 BeeSmart 内部业务流程处理。 | BR-WPI-18、FR-WPI-18 |
| BD-05 | 订单修改及取消 | 沿用现有订单生命周期规则；合作仓读取订单不改变状态，订单修改和取消继续受现有业务状态约束，WH03 增量同步反映按规则生效的变化。 | BR-WPI-19、FR-WPI-07/08、AC-15/16 |

---

## 13 参考材料与代码审查范围

### 13.1 主要业务与协议参考

- [Standard API & Webhook Contract v1.0（Frozen）](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)
- [Project Constitution v1.1（Frozen）](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)
- [Implementation Plan v1.0（Frozen）](../wd_api_platform/IMPLEMENTATION_PLAN_v1.0.md)
- [CC-09 Final E2E/HVR Report](../wd_api_platform/CC-09_Final_E2E_HVR_Report.md)（仅作现有项目证据参考，不等于本次重跑）

### 13.2 本次静态审查文件

- API Core：`mymodules/wd_api_integration_core/models/api_user.py`、`api_scope.py`、`api_pipeline.py`、`api_webhook.py`、`api_webhook_service.py`、`api_idempotency.py`、`api_rate_limit.py`、`api_log.py` 及 `config/`、`tests/`。
- Master Data：`mymodules/wd_master_data/models/project_project.py`、`res_partner.py`、`owner_product.py`、`document_category.py` 及其测试和视图。
- Order Management：`mymodules/wd_order_management/controllers/standard_api.py`、`models/standard_api_service.py`、`order_base.py`、`inbound_order.py`、`outbound_order.py`、`transfer_order.py`、`stocktake_order.py`、`order_operation.py`、`stock_picking.py`、`tests/` 及标准 API/Webhook 配置。

### 13.3 审查限制

本次以源代码和现有文档静态审查为依据，没有运行 Odoo 测试、数据库查询或外部联调。代码中存在可复用能力不代表本项目的新 Endpoint、授权规则或合作仓闭环已经实现或验收。工作区已有用户修改，本任务仅新增本 SRS 文件。

---

## 14 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 提交评审 | 初版，保留原文件。 |
| v0.2 | 2026-12-04 | Draft — 提交评审 | 增加 WH03 订单增量同步、Fact 操作人/身份/时间审计、业务库存与 Event/Delivery 事务一致性；按评审将业务待决项收敛为五项，接口与技术细节转归后续契约/设计。 |
| v0.3 | 2026-12-04 | Draft — 提交评审 | 依据评审确认 BD-01 至 BD-05：一 Project 一 Warehouse、Owner + Warehouse 共享库存、每节点单次完整 Fact、无外部更正/撤销 API、订单生命周期沿用现有规则；五项业务决策纳入基线。 |
| v1.0.0 | 2026-12-04 | Frozen | 用户明确指示冻结 SRS；冻结 WH01–WH08、七个作业节点、六个标准 Webhook、BD-01 至 BD-05 业务规则及验收基线。冻结批准记录见文档信息表。 |
