# wd_api_integration_core 项目宪章

## 文档信息

| 项目 | 内容 |
|---|---|
| 版本 | v1.0 |
| 状态 | Frozen |
| 冻结日期 | 2026-12-03 |
| 适用范围 | `wd_api_integration_core`、`wd_order_management` 及其后续客户 Adapter |
| 适用平台 | Odoo 18 Community Edition |
| 设计参考 | [General API Integration Framework 技术方案 v0.7（原始 Draft 归档）](./General_API_Integration_Framework_v0.7_Draft.txt) |

本宪章冻结项目架构边界和工程原则，不冻结尚未完成的标准 API 字段契约、Webhook Payload Schema、SRS、TDD 或 Implementation Plan。后续这些文档必须遵守本宪章；更改本宪章须经项目负责人批准并发布新版本。

## 1. 项目目标

建设可复用的 API Integration Core 和独立的 3PL WMS 业务模块，为 Odoo 与外部 ERP、WMS、TMS 等系统之间的数据交换提供技术能力和最小标准业务服务。通用技术底座与业务管理保持分层，客户协议差异由独立 Adapter 处理。

## 2. 模块边界与依赖方向

1. 本项目新建 `wd_api_integration_core` 和 `wd_order_management` 两个模块。
2. `wd_api_integration_core` 独立运行，不依赖 `wd_order_management`。
3. `wd_order_management` 依赖 `wd_api_integration_core`，通过其公开服务使用通用 API 能力。
4. 两个模块不得依赖、继承、调用、查询或迁移 `worlddepot`、`ginlong_apis` 或任何其他现有客户定制模块的模型、方法、数据表或 XML ID。
5. 两个模块的自定义模型、表、XML ID、菜单、Action、View、ACL、安全组及 Record Rule 均独立新建。
6. 允许依赖及继承 Odoo 18 CE 原生模型和模块。库存账及库存移动优先使用 Odoo 原生 `stock` 能力；WMS 自身订单和业务事实保存在新建的 `wd.*` 模型。
7. 不迁移旧模块数据，不要求旧系统兼容；本项目不修改旧模块。

## 3. 旧模块代码的参考与复用边界

允许阅读、参考、提取和改进旧模块中已验证成熟的算法、实现模式、测试方法及业务设计，以减少重复探索并吸收经验。允许将确有价值的逻辑重写或提取到新模块。

这种复用仅限源代码/设计层面的参考和提取，不得形成运行时依赖。交付代码必须使用新模块自己的模型、表、XML ID、配置和权限；不得 import 旧模块代码、继承旧模型、调用旧模型方法、通过 RPC 访问旧模块，或要求旧模块安装。独立测试数据库中的运行验证必须证明新模块可在没有旧定制模块的情况下安装和运行。

## 4. 最小标准化与范围控制

本项目不是对整个 WorldDepot 的重写，也不以复制旧 WorldDepot 的全部功能为目标。只建设支撑已确定范围的通用 Core、六类标准入站业务能力和六个标准 Webhook 事件所需的最小业务模型、服务、界面及测试。

- 六类入站能力：入库订单、出库订单、移库订单、盘点订单、产品维护、库存查询。
- 六个标准事件：`inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed`。
- 复用 Odoo 原生库存模型和作业机制，不另建库存台账。
- 只抽取稳定且确有复用价值的共性。客户特有字段、协议、错误码及特殊业务规则留在 Adapter。
- 不顺带重做未纳入范围的旧 WMS 功能，例如无关的计费/定价、报表、仪表盘、客户专属流程或其他管理子系统；若确需纳入，须先由项目负责人明确范围并修订项目基线。
- 不因 API 或 Webhook 需要而虚构库存事实、增加无关作业节点、重复移动库存或要求用户重复录入已有业务数据。

标准 API 的完整字段、路由、Action、业务键、状态转换和库存影响，须由 SRS/TDD 明确。v0.7 中的最小字段表是逻辑建议，不是冻结 Schema。不能从客户协议直接推导通用契约。

## 5. `wd_api_integration_core` 职责

Core 提供客户无关的通用集成能力：

1. API User、凭据、Token 和 Endpoint 授权。
2. 统一 API Log、Error、Required Validator、Type Validator、Idempotency 和 Rate Limiter。
3. Inbound/Outbound 执行管道、HTTP 发送与统一响应处理。
4. Webhook 事件注册、订阅、投递记录、调度、异常处理及管理界面。
5. UNKNOWN 等不确定结果的受控核对和审计。

Core 不依赖 WMS，不定义订单、产品、库存或六个事件的业务规则；业务模块显式发布已确认的事件，Core 不监听任意 ORM 写入来推断业务完成。

## 6. `wd_order_management` 职责

WMS 模块负责其自建的 Owner/Product 关联、订单、订单明细和必要的业务操作记录，并提供六类标准入站业务服务及六个事件的注册/发布。它调用 Core 公开服务完成认证上下文、校验、幂等、日志、限流及 Webhook 投递。

业务指令与实际仓储事实必须区分：订单创建或盘点指令不自动代表实绩；库存变化只能通过明确的 Odoo 原生库存作业产生；库存查询只读；盘点完成事件不能被当作库存调整。具体生命周期和库存作业规则由已批准的业务契约定义。

## 7. Webhook 事务与投递

业务事实、Webhook Event 和对应的待投递记录必须在同一数据库事务中持久化：

1. 业务操作在事务内保存权威业务事实。
2. 同一事务中保存稳定身份的 Event，以及每个匹配订阅对应的待投递记录。
3. 事务回滚时，业务事实、Event 和待投递记录一并回滚，不得残留可发送任务。
4. 只有事务提交后，调度器或提交后任务才可取得待投递记录并执行外部 HTTP。
5. 外部 HTTP 失败不得撤销已提交的业务事实；投递结果记录为明确失败或结果未知，并沿用 Core 的幂等、日志和受控处理机制。
6. UNKNOWN 不自动重发。不得在业务事务提交前调用外部 HTTP。

业务模块决定 Event 的语义、触发时点、稳定业务身份和事实快照；Core 负责通用持久化调度及投递。订阅匹配必须按授权的公司/货主/项目范围执行，缺少范围不得退化为广播。

## 8. 安全、隔离与审计

- API User 是外部系统身份，不等同于 Odoo 后台用户；服务端必须校验认证和 Endpoint 授权。
- Token/凭据不得明文回显或写入日志。
- 日志、幂等及投递记录保留可追溯关系，并通过 ACL、Record Rule 和服务端权限保护。
- 事件及 Payload 按业务授权范围隔离，不能跨客户或货主泄露。
- Core 独立安装和测试时不加载任何 WMS 事件；WMS 必须通过独立新模块依赖 Core。

## 9. 验收要求

1. 使用独立测试数据库；仅安装两个新模块及其 Odoo 原生依赖。
2. ORM 核对已安装模块，证明 `worlddepot`、`ginlong_apis` 及其他旧定制模块未安装。
3. 依赖/解耦扫描验证 manifest、Python import、模型名、表名和 XML ID；静态扫描不能替代行为测试。
4. 入站 API 通过真实 HTTP 路由验证认证、校验、幂等、业务写入、事务回滚及响应。
5. Webhook 从真实业务入口生成，使用本地 Mock HTTP 接收端核对请求次数、Payload、响应和投递状态。
6. 单元、集成、E2E 证据分开记录；不得把计划、静态检查或 Mock 结果宣称为真实客户联调。

## 10. 方案优先级与待完成项

本宪章约束后续设计，但不替代具体契约。发生冲突时：

1. 本宪章约束模块独立性、范围控制、事务性事件持久化和验证隔离。
2. 获批的 SRS 定义业务需求；TDD 定义冻结的技术实现和接口契约；Implementation Plan 定义实施顺序。
3. 若 SRS、TDD 或 Plan 与本宪章冲突，应先修订并评审相应文档，不得以代码实现默默改变宪章。

尚未冻结的六类标准 API Schema、六类 Webhook Payload Schema、完整业务生命周期和详细实施计划仍处于后续设计范围。本次冻结不代表这些契约或实施计划已完成或获批。

## 11. 变更记录

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v1.0 | 2026-12-03 | Frozen | 冻结模块边界与依赖方向、旧代码参考但无运行时依赖、最小标准化范围、事务性 Webhook Outbox 原则及隔离验收要求。 |
