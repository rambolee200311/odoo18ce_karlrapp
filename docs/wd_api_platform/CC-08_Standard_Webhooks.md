# CC-08：六个标准业务 Webhook

## 工作包状态

| 项目 | 内容 |
|---|---|
| 状态 | Closed：全量自动化回归 75 项通过，0 failed、0 error |
| 所属模块 | `wd_order_management` 提供业务事件；`wd_api_integration_core` 提供通用 Webhook 基础设施 |
| 依赖 | 已关闭 CC-01 至 CC-07 |
| 冻结基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |
| 范围 | `inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed` |
| 排除 | 客户专属 Adapter、完整 Integration Workbench、CC-09 完整业务主链及浏览器 HVR |

## 配置归属与职责

六个标准 Event Type 的 Registry 协议元数据由 `wd_order_management/config/api_core/registry.json` 提供。Core 负责通用配置发现、JSON 校验与合并、Event Registry 同步、Subscription、Event/Delivery、Outbox、Pipeline 和发送状态管理；Core 不包含 WMS 业务节点、业务模型或产品/库存解释。

业务模型在已确认的操作节点内创建业务操作记录并调用 Core Webhook Service。业务事实、操作留痕、Webhook Event 和匹配到的 Delivery 在当前 Odoo 数据库事务中保存；事务提交后才允许 Core Outbound Pipeline 发送。发送失败不撤销已完成的业务操作或库存过账。Payload 是发布时的业务快照，重试沿用原快照。结果未知不自动重发，须按 Core 既定人工处置机制处理。

事件按业务 Project Scope 匹配有效 Subscription。没有匹配订阅时不发送，也不为后来新建的 Subscription 补投历史事件。Manual Subscription 等待人工投递动作；Automatic Subscription 由 Core Pipeline 按其通用策略提交后投递。业务模块不实现独立 HTTP 客户端或重复的重试/状态框架。

## 六个业务触发节点

| Event Code | 权威业务触发点 | 快照数据来源 | 库存语义 |
|---|---|---|---|
| `inbound.received` | 入库订单验货确认完成 | 当前入库订单产品行、货主产品编码、需求数量及订单范围 | 仅记录验货事实，不创建 Picking、不增加库存 |
| `inbound.completed` | 实际 Incoming Picking 完成后确认上架完成 | 当前入库订单关联的 Done Incoming Picking move line，含实际产品、数量、Lot/SN、Package、来源/目标库位 | 库存已由此前验证 Incoming Picking 记账；发布事件本身不重复移动库存 |
| `outbound.prepared` | 拣货下架后，查验拣货确认完成 | 当前出库订单关联 Picking 的实际 move line、产品、数量、Lot/SN、Package、库位；操作代码为 `pick_check` | 查验只记录业务事实，不过账、不重复扣库存 |
| `outbound.shipped` | 实际离仓确认 | 当前 Done Outgoing Picking 实际 move line 快照 | 离仓确认不创建第二张 Picking、不重复扣库存 |
| `transfer.completed` | 关联 Internal Picking 完成后确认移库完成 | 实际移库 move line，含产品、数量、Lot/SN、Package、源/目标库位 | 库存变化仅来自已验证的 Internal Picking；确认事件不重复移动库存 |
| `stocktake.completed` | 实盘结果确认完成 | 当前盘点订单的产品、库位、Lot/Package（如有）和实盘数量 | 仅发布已确认的实盘事实；不自行创建库存调整或虚构 Quant |

触发方法执行后若不能在 Registry 找到对应有效 Event Type 或无法保存 Event/Delivery，业务操作与事件记录共同回滚，不留下只完成一半的业务事实。不得以只改接口状态或按钮状态代替表中规定的实际节点。

## Payload 与授权范围

标准快照包含 `event_code`、`schema_version`、`occurred_at`、公司、Project Code、Owner Code、Warehouse Code、订单类型、内部订单号、外部 Reference、订单状态及 `details`。与实际作业有关的事件包含 Picking 名称、操作代码及实际行数据；明细带产品货主编码、数量、单位、Lot/SN、Package 及源/目标库位等当前业务对象实际提供的信息。盘点事件的明细使用实盘数量。字段精度及最终协议 Schema 由 Registry/对应配置规定；此处不定义客户专属报文映射。

Project Scope 使用 Master Data Project 的稳定业务代码。Webhook Publisher 在业务模块侧确定业务 Project，并只向该 Project Scope 的订阅产生 Delivery；通用 Core 不查询 WMS 模型来推断业务归属。

## 验收边界

- 通过实际订单操作方法和原生 Stock Picking 入口触发六个 Event，检查 Event Code、快照字段、Scope、Payload Fingerprint 和关联 Delivery。
- 验证验货、查验、离仓、移库确认、盘点确认等非库存节点不会新增库存移动；库存变化仅来自验证过的 Incoming/Outgoing/Internal Picking。
- 验证触发节点不能发布事件时，订单业务状态、操作记录和 Outbox Event/Delivery 原子回滚。
- Core 的真实 Mock HTTP 发送、Manual/Automatic Subscription、失败与 UNKNOWN 规则由 CC-04 已通过的 Outbox/Pipeline 集成测试覆盖；CC-08 业务集成测试验证 WMS 发布出来的 Delivery 接入该既有机制。
- 完整连续业务主链、真实 UI 操作及浏览器 HVR 留给 CC-09。

测试命令、运行结果和限制见 [ATR-WD-CC-08](../implementation/ATR-WD-CC-08.md)，实现记录见 [IHR-WD-CC-08](../implementation/IHR-WD-CC-08.md)。
