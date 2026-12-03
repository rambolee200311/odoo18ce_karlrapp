# wd_master_data、wd_api_integration_core 与 wd_order_management 项目宪章

## 文档信息

| 项目 | 内容 |
|---|---|
| 版本 | v1.1 |
| 状态 | Frozen |
| 日期 | 2026-12-03 |
| 适用范围 | `wd_master_data`、`wd_api_integration_core`、`wd_order_management` 及其后续客户 Adapter |
| 适用平台 | Odoo 18 Community Edition |
| 设计参考 | [General API Integration Framework 技术方案 v0.7（原始 Draft 归档）](./General_API_Integration_Framework_v0.7_Draft.txt) |

本文件是[项目宪章 v1.0（Frozen）](./PROJECT_CONSTITUTION_v1.0.md)的后续冻结版本。v1.0 原文保留且不被覆盖；自 v1.1 冻结起，本文件为当前权威项目架构基线。

## 1. 项目目标

建设三个相互解耦的新模块：统一业务主数据模块、通用 API Integration Core 和独立的 3PL WMS 订单/仓储业务模块，为未来 3PL ERP 和外部 ERP、WMS、TMS 集成提供公共基础。客户协议差异由独立 Adapter 处理。

## 2. 模块边界与依赖方向

1. 本项目新建 `wd_master_data`、`wd_api_integration_core` 和 `wd_order_management` 三个模块。
2. `wd_master_data` 与 `wd_api_integration_core` 各自仅依赖必要的 Odoo 原生模块，相互独立，均可单独安装、运行和测试。
3. `wd_order_management` 依赖 `wd_master_data` 和 `wd_api_integration_core`，分别使用主数据服务与通用集成能力。
4. 三个模块不得依赖、继承、调用、查询、迁移或修改 `worlddepot`、`ginlong_apis` 或任何其他旧定制模块的模型、方法、数据表或 XML ID。
5. 三个模块的自定义模型、表、XML ID、菜单、Action、View、ACL、安全组及 Record Rule 均独立；对于 Odoo 原生主数据优先复用原生模型，不重复创建同义主数据表。
6. 允许依赖及继承 Odoo 18 CE 原生模型和模块。库存账及库存移动优先使用 Odoo 原生 `stock` 能力；WMS 自身订单和业务事实保存在 `wd_order_management` 的独立模型中。
7. 不迁移旧模块数据，不要求旧系统兼容；本项目不修改旧模块。

依赖关系：

```mermaid
flowchart LR
    Native[Odoo 原生模块]
    Master[wd_master_data]
    Core[wd_api_integration_core]
    WMS[wd_order_management]
    Adapter[客户协议 Adapter]
    Native --> Master
    Native --> Core
    Master --> WMS
    Core --> WMS
    WMS --> Adapter
    Core --> Adapter
```

## 3. 旧模块代码的参考与复用边界

允许阅读、参考、提取和改进旧模块中已验证成熟的算法、实现模式、测试方法及业务设计，以减少重复探索并吸收经验。允许将确有价值的逻辑重写或提取到新模块。

这种复用仅限源代码/设计层面的参考和提取，不得形成运行时依赖。交付代码必须使用新模块自己的模型、表、XML ID、配置和权限；不得 import 旧模块代码、继承旧模型、调用旧模型方法、通过 RPC 访问旧模块，或要求旧模块安装。独立测试数据库中的运行验证必须证明新模块可在没有旧定制模块的情况下安装和运行。

## 4. 最小标准化与范围控制

本项目不是对整个 WorldDepot 的重写，也不以复制旧 WorldDepot 的全部功能为目标。建设范围仅包括公共主数据、通用 Core、六类标准入站业务能力和六个标准 Webhook 事件所需的业务模型、服务、界面及测试。

- 六类入站能力：入库订单、出库订单、移库订单、盘点订单、产品维护、库存查询。
- 六个标准事件：`inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed`。
- `wd_master_data` 是未来 3PL ERP 各业务模块共用的正式主数据基础，不包含订单、库存执行、API 集成或计费业务逻辑。
- 主数据范围包括公司、客户、货主、项目、仓库、库位、产品大类、产品、产品变体、货主产品、计量单位、入库收货类别、出库发货类别、库存作业类型、库存路线和库存规则。优先使用 Odoo 原生模型及其界面，只有原生模型不能表达项目业务关系时才增加必要的独立扩展模型。
- 复用 Odoo 原生库存模型和作业机制，不另建库存台账。
- 首版支持一次入库、一次出库和内部移库路线；验货、上架、拣货下架、查验拣货、离仓业务节点按已确认流程独立留痕，节点本身不得产生重复或不必要的库存移动。
- 只抽取稳定且确有复用价值的共性。客户特有字段、协议、错误码及特殊业务规则留在 Adapter。
- 不顺带重做未纳入范围的旧 WMS 功能，例如无关的计费/定价、报表、WMS 业务仪表盘、客户专属流程或其他管理子系统。Core 范围允许提供最小 API/Outbox 运维 Dashboard；不建设复杂监控平台。若需增加其他功能，须先明确范围并修订项目基线。
- 不因 API 或 Webhook 需要而虚构库存事实、增加无关作业节点、重复移动库存或要求用户重复录入已有业务数据。

标准 API 的完整字段、路由、Action、业务键、状态转换和库存影响，须由统一 Standard API & Webhook Contract 明确。v0.7 中的最小字段表是逻辑建议，不是冻结 Schema。不能从客户协议直接推导通用契约。

## 5. `wd_api_integration_core` 职责

Core 提供客户无关的通用集成能力：

1. API User、凭据、Token 和 Endpoint 授权。
2. 统一 API Log、Error、Required Validator、Type Validator、Idempotency 和 Rate Limiter。
3. Inbound/Outbound 执行管道、HTTP 发送与统一响应处理。
4. Webhook 事件注册、订阅、投递记录、调度、异常处理及管理界面。
5. UNKNOWN 等不确定结果的受控核对和审计。

Core 不依赖 WMS，不定义订单、产品、库存或六个事件的业务规则；业务模块显式发布已确认的事件，Core 不监听任意 ORM 写入来推断业务完成。

Core 只依赖 Odoo 原生模块。Core 负责通用身份认证、Endpoint 授权及授权范围匹配；授权范围配置和匹配只使用 Core 自有数据及调用方提供的标准化范围标识。Core 的 API User、Token、Endpoint Registry、Event Type Registry、日志、幂等、限流、Webhook、Outbox 及管理运维视图不访问 Master Data 或 WMS 的自定义模型。业务模块负责校验具体业务对象与已授权范围之间的关联，不把业务对象查找职责交给 Core。

## 6. `wd_master_data` 职责

`wd_master_data` 仅管理统一、可复用的业务主数据及其关系：

1. 公司、客户、货主、项目。
2. 仓库、库位。
3. 产品大类、产品、产品变体、货主产品、计量单位。
4. 入库收货类别、出库发货类别。
5. 库存作业类型、库存路线、库存规则。
6. 统一的主数据菜单、维护界面、业务关联、查询及权限。

优先复用并在必要时扩展 Odoo 原生模型，不为已有原生主数据重复建表。`wd_master_data` 不包含订单、Picking/库存执行、API 认证/投递、Webhook 业务逻辑或计费；不依赖 API Core 或 Order Management。它管理路线和作业类型配置，但不执行仓储作业。

测试数据按模块职责分别初始化：`wd_master_data` 只负责公司、客户、货主、项目、仓库、库位、产品、收发类别、作业类型、路线及规则等主数据；`wd_api_integration_core` 负责 API User、凭据/Token、Endpoint/Event Registry、Subscription 等集成测试数据；`wd_order_management` 负责订单、托盘 Package、Lot/SN、库存及实际仓储作业数据。最终集成测试组合三个模块各自的数据初始化，通过声明的依赖方向建立关联；不得为共享测试数据而增加 Master Data/Core 之间或回指依赖。测试集不能替代正式主数据功能，也不得被生产业务依赖。

## 7. `wd_order_management` 职责

WMS 模块依赖 `wd_master_data` 和 `wd_api_integration_core`。它负责独立的入库、出库、移库、盘点订单及明细、仓储业务节点、操作日志和必要的作业界面；引用 Master Data 提供的公司/客户/货主/项目/仓库/产品等记录，并使用 Core 公开服务完成 API 认证、校验、幂等、日志、限流及 Webhook 发布/投递。

它提供六类标准入站业务能力及六个标准事件的显式注册/发布。业务模块不复制主数据管理，不在 Core 中放入订单或库存业务规则。

业务指令与实际仓储事实必须区分：订单创建或盘点指令不自动代表实绩；库存变化只能通过明确的 Odoo 原生库存作业产生；库存查询只读；盘点完成事件不能被当作库存调整。具体生命周期和库存作业规则由已批准的业务契约定义。

## 8. Webhook 事务与投递

业务事实、Webhook Event 和对应的待投递记录必须在同一数据库事务中持久化：

1. 业务操作在事务内保存权威业务事实。
2. 同一事务中保存稳定身份的 Event，以及每个匹配订阅对应的待投递记录。
3. 事务回滚时，业务事实、Event 和待投递记录一并回滚，不得残留可发送任务。
4. 只有事务提交后，调度器或提交后任务才可取得待投递记录并执行外部 HTTP。
5. 外部 HTTP 失败不得撤销已提交的业务事实；投递结果记录为明确失败或结果未知，并沿用 Core 的幂等、日志和受控处理机制。
6. UNKNOWN 不自动重发。不得在业务事务提交前调用外部 HTTP。

业务模块决定 Event 的语义、触发时点、稳定业务身份和事实快照；Core 负责通用持久化调度及投递。订阅匹配必须按授权的公司/货主/项目范围执行，缺少范围不得退化为广播。

## 9. 安全、隔离与审计

- API User 是外部系统身份，不等同于 Odoo 后台用户。Core 校验身份认证、Endpoint 授权及授权范围匹配；业务模块校验具体业务对象是否关联到该授权范围。
- Token/凭据不得明文回显或写入日志。
- 日志、幂等及投递记录保留可追溯关系，并通过 ACL、Record Rule 和服务端权限保护。
- Core 依据自身授权配置和标准化范围标识隔离 Endpoint/Subscription；业务模块在读写具体业务对象及生成事件时，校验对象与该授权范围的关联。事件及 Payload 不能跨客户或货主泄露。Core 不查询 Master Data 或 WMS 自定义模型来完成对象关联校验。
- Core 独立安装和测试时不加载任何 WMS 事件；WMS 必须通过独立新模块依赖 Core。
- Master Data 和 Core 可以在未安装另一个自定义模块的数据库中单独安装、运行及测试；WMS 仅通过声明的模块依赖连接二者。

## 10. 验收要求

1. 使用独立测试数据库，不以旧数据库代替隔离验证。
2. 分别验证 `wd_master_data` 单独安装运行、`wd_api_integration_core` 单独安装运行、`wd_order_management` 与前两者集成安装升级；三个模块的安装依赖不包含旧定制模块。
3. ORM 核对各测试数据库实际安装模块，证明 `worlddepot`、`ginlong_apis` 及其他旧定制模块未安装。
4. 依赖/解耦扫描验证三个 manifest、Python import、模型名、表名和 XML ID；静态扫描不能替代行为测试。
5. 入站 API 通过真实 HTTP 路由验证认证、校验、幂等、业务写入、事务回滚及响应。
6. Webhook 从真实业务入口生成，使用本地 Mock HTTP 接收端核对请求次数、Payload、响应和投递状态。
7. 单元、集成、E2E 证据分开记录；不得把计划、静态检查或 Mock 结果宣称为真实客户联调。

## 11. 工程路径与文档关系

本项目不单独编制完整 SRS、TV 或 TDD。工程路径为：

**Project Constitution → Existing Implementation Review → Standard API & Webhook Contract → Implementation Plan → CC Implementation → Final E2E/HVR**

已有成熟代码及测试证据优先审查；仅在具体技术机制存在未决风险时进行必要局部 TV，并记录在对应契约或 CC。跨模块、跨 CC 的公共契约提前明确；各 CC 记录所需局部设计和行为验收，不增加审批流程或验证门禁。

## 12. 方案优先级与待完成项

本宪章约束后续设计，但不替代具体契约。发生冲突时：

1. 冻结的项目宪章定义模块独立性、范围控制、事务性事件持久化和验证隔离。
2. 统一 Standard API & Webhook Contract 定义跨 CC 的标准业务及技术接口；Implementation Plan 定义实施顺序；CC 定义局部设计和测试。
3. 若契约、Implementation Plan 或 CC 与冻结宪章冲突，须先修订相应文档并按现有流程处理，不得以代码实现默默改变宪章。

本 v1.1 宪章冻结模块边界、数据责任与授权责任，不冻结具体接口字段。六类标准 API Schema、六类 Webhook Payload Schema 和完整业务生命周期按工程路径形成统一契约。

## 13. 变更记录

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v1.0 | 2026-12-03 | Frozen | 冻结模块边界与依赖方向、旧代码参考但无运行时依赖、最小标准化范围、事务性 Webhook Outbox 原则及隔离验收要求。 |
| v1.1 | 2026-12-03 | Frozen | 新增 `wd_master_data`，冻结三模块职责与依赖、测试数据责任、授权责任边界、工程路径及独立验收要求；保留 v1.0 原文。 |
