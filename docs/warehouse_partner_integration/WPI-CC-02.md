# WPI-CC-02：只读库存与单订单查询

## 工作包状态

| 项目 | 内容 |
|---|---|
| 项目基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md)、[TDD v1.0 Frozen](TDD_Warehouse_Partner_Integration_v1.0_Frozen.md)、[Warehouse Partner API Contract v1.0 Frozen](WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md)、[Implementation Plan v1.0 Frozen](IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v1.0_Frozen.md) |
| 状态 | **Frozen — 实施完成，提交验收** |
| 前置工作包 | [WPI-CC-01 — Closed](WPI-CC-01.md) |
| 前置模块版本 | `wd_warehouse_partner_integration 18.0.1.0.4` |
| 目标模块 | `wd_warehouse_partner_integration` |
| 范围 | WH01 Inventory List、WH02 Single Inventory、WH04 Single Order 的只读业务处理 |
| 不在本包 | WH03 增量同步、WH05–WH08 Fact、Webhook/HVR 业务闭环及 Developer Portal 发布 |

> 本文件按 2026-12-04 评审通过结论冻结为 CC-02 执行基线；实现和验收证据记录于本文件、ATR 与 IHR。不重开业务基线或改变外部协议。

## 1. 目标

在既有 WPI 独立 addon 中实现三项 GET 查询：按 Project 查询实际库存列表、读取一项实际库存、读取一个授权订单。查询结果必须按冻结业务归属及 API Contract v1.0 返回，并在整个请求中执行 Core Endpoint/Scope 授权和关联 Execution User 的 Odoo ACL/Record Rule。

工作包验收以自动化和组件集成测试为主，不执行完整业务 HVR。WH03 的全量/增量订单列表属于 WPI-CC-03。

## 2. 冻结业务及协议基线

1. 每次请求使用一个已授权 Project Scope；通过 Project 主数据取得 Owner、默认 Warehouse 和 Company。未授权 Project、跨 Project 订单或 Owner/Warehouse 归属不一致不得返回对象数据。
2. 库存归属沿用 Owner + Warehouse；不增加 Project 库存维度。同一 Owner、Warehouse 下多个 Project 共享同一实际库存口径，查询必须去重，调用方不得把相同库存按 Project 查询结果重复累加。
3. WH01/WH02 返回 Odoo 已记账物理库存，不扣除 reserved quantity。相同产品、Location、Package、Lot 维度的 Quant 按冻结契约合并；库存读取不得创建或改变库存记录。
4. WH02 的产品和内部 Location 必填，Lot/Package 依冻结契约作为精确维度处理；没有匹配库存时返回契约规定的成功空项，不进行模糊扩大查询，也不创建 Quant。
5. WH04 按 `order_type` 路由入库、出库、移库、盘点四类订单；返回冻结契约允许公开的订单快照和实际作业摘要。查询不得改变订单、作业状态、库存或事件。
6. 请求、响应字段、必填规则、分页、错误码和示例完全遵守 API Contract v1.0 Frozen；本 CC 不新增字段或重新定义错误映射。

## 3. 技术实施边界

- 代码只进入 `wd_warehouse_partner_integration`。保留独立模块边界，不新增合作仓 Adapter、重复授权表、库存归属模型或通用 Core 组件。
- WPI Controller 通过现有 Core 认证、Endpoint/Scope 授权和标准请求处理能力，将已认证调用交给 WPI 只读服务；业务 ORM 在 API User 配置的 Execution User 身份下执行，不使用 `sudo()` 绕过 ACL/Record Rule。
- WH01/WH02 优先复用或扩展现有标准库存查询服务；只有确认现有查询无法表达 Owner + Warehouse 共享、维度合并和 WPI 授权过滤时，才在 WPI addon 建立所需只读服务。实现须复核 `wd.order.api.service` 现有物理库存查询与 `stock.quant` 字段语义。
- WH04 复用现有四类订单及 `wd.order.operation`；按冻结订单模型分别查询，不新增订单副本、事实模型或状态映射。只公开 Contract 列明的业务字段。
- 认证、类型、Scope、业务映射或 Odoo 权限拒绝时使用冻结 Core 错误契约；不得通过错误消息暴露未授权对象的属性。
- GET 不要求持久 Idempotency-Key；不写库存、订单、Operation、Event、Delivery 或 Webhook 请求。

## 4. 验收场景

每项测试说明输入、HTTP/服务结果及 ORM 断言。测试通过现有 Controller/Core 认证入口及共享业务服务运行；不以静态结构检查替代业务行为验证。

| 场景 | 输入/动作 | 预期响应与业务断言 |
|---|---|---|
| WH01 有库存 | 请求已授权 Project，可指定 Contract 支持的过滤项 | 返回项目 Owner/Warehouse 的已记账物理库存；每项字段符合冻结 Schema；reserved quantity 不从物理 quantity 中扣除 |
| WH01 库存维度合并 | 同一产品/Location/Package/Lot 的库存跨多个 Quant 记录 | 按契约维度汇总；不同追踪或位置维度不合并；结果稳定排序 |
| Owner+Warehouse 共享库存 | 对同一 Owner/Warehouse 下两个已授权 Project 查询相同实物 | 每次结果基于同一 Owner+Warehouse 账面口径且无重复计量；不创建 Project 库存归属 |
| WH01 空结果 | 查询无符合条件的库存 | 按契约返回空列表及分页信息；Quant 数量不变 |
| WH02 有匹配项 | 提供 Project、产品、内部 Location 及适用 Lot/Package | 仅返回精确匹配的单项库存；实际 owner、warehouse、location 均在授权业务范围 |
| WH02 无匹配项 | 查询不存在的库存维度组合 | 成功返回 Contract 规定的 `item: null`；不扩大过滤条件，不创建库存 |
| WH04 入库单 | 传入授权 Project、`inbound` 和有效 reference | 返回对应入库单允许公开的订单快照及已有 Operation 摘要；状态、计划行、库存不变 |
| WH04 其他订单类型 | 分别查询出库、移库、盘点订单 | 每类路由到正确模型，返回对应允许公开内容；不跨模型误取对象 |
| 不存在/越权单笔对象 | 查询不存在的 reference，或传入其他 Project、Owner、Warehouse 归属对象 | 依冻结错误契约拒绝或按规定返回空对象；不泄露越权记录详情 |
| Scope 与类型边界 | 未授权 Project、无 Scope、错误 API User 类型或 Endpoint 未授权 | Core `AUTH01`/`AUTH02` 行为保持有效，业务数据不可见 |
| Execution User ACL / Record Rule | Execution User 无相关读取权限或不在目标 Company | 请求被拒绝或看不到受规则过滤的记录；不得通过超级用户读取 |
| 只读副作用 | 对 WH01、WH02、WH04 成功、空结果及失败请求前后比较业务数据 | Order/Operation/Quant/Stock Move/Event/Delivery 数量、关键状态及库存保持一致；只保留 Core API 请求日志 |

### 4.1 组件集成验收

- 测试真实 WPI HTTP 路由、Core Token/Endpoint/Scope、Execution User ORM 环境、Master Data 映射和现有订单/库存模型协作。
- 使用隔离集成数据库和专用测试数据；分别覆盖正常、空数据、越权、映射错误及权限限制。
- 对查询前后的业务记录与库存快照作断言；保存运行命令、测试数、失败/错误计数及日志路径到 ATR。
- Customer IN01–IN06 和六个标准 Webhook 沿用既有回归证据；若共享查询服务改动触及既有 Customer 行为，只运行与改动直接相关的 Customer 定向回归，不重复完整历史套件。

### 4.2 本次实施验收结果

| 验收范围 | 执行证据 | 结果 |
|---|---|---|
| WH01 HTTP 列表、过滤与游标 | 固定三条 Lot 库存记录、`page_size=1` 连续读取三页；断言排序、键唯一、三条均被读取、数量一致；另验证过滤、游标签名及页大小条件绑定 | **PASS** |
| WH02 精确维度 | 真实 HTTP 覆盖 Lot/Package 精确命中，以及省略维度仅匹配 null、错误组合返回 `item:null` | **PASS** |
| WH04 四类订单 | 真实 HTTP 分别查询入库、出库、移库、盘点；验证计划行和已有 Operation 摘要、越权 Project 不泄露 | **PASS** |
| Execution User / 只读 | 缺少订单读取 ACL 时返回 `AUTH02`；读取前后比较订单、Operation、Quant 与 Event 数量 | **PASS** |
| Customer 兼容 | 定向运行现有 Customer IN01–IN06 HTTP 行为测试，覆盖 IN06 重复读取及库存查询结果 | **PASS** |
| 后续范围 | WH03、WH05–WH08 仍返回明确未实现响应；未创建通用模型或额外授权表 | **PASS** |

WH04 的现有 `wd.order.operation` 没有外部 `operator_code` 字段；服务只在记录提供该值时输出，否则为 `null`，不将内部 Odoo `user_id` 冒充合作仓操作员。对于没有保存实际明细快照的非 Picking 节点，`details` 为空，不从计划行推造事实。现有盘点明细只保存实盘数量，没有独立计划量，`planned_quantity` 保持 `null`，不把实盘值改称计划量。上述序列化遵循现有可证实数据，不扩展订单模型。

## 5. 排除范围

- WH03 订单列表、Change Journal、Cursor、并发及过期恢复由 WPI-CC-03 实施。
- WH05–WH08 七个 Fact 节点、Picking、库存写入、Event 和 Delivery 由 WPI-CC-04 至 CC-06 实施。
- 真实连续业务 HVR、全套 Customer 回归、Developer Portal 接入协议发布准备由 WPI-CC-07 负责。
- 不新增数据库模型、通用工程门禁、DDD/TV 流程或与本查询范围无关的组件。
- 不修改冻结 SRS、TDD、API Contract 或 Implementation Plan；如实现发现真实不可解决的基线冲突，提交具体证据供评审，不擅自改变业务规则。

## 6. 交付与关闭条件

1. WH01、WH02、WH04 在 WPI addon 中提供符合 Frozen API Contract 的只读处理。
2. 全部适用自动化/组件集成场景通过，库存结果与原生库存账一致，Owner+Warehouse 共享口径无重复计量，跨 Project/Owner/Warehouse 隔离有效，查询没有业务副作用。
3. Execution User ACL 与 Record Rule 在真实 ORM 请求上下文中生效；Customer IN01–IN06 与标准 Webhook 兼容证据完整。
4. 更新 CC-02 实施记录、ATR、IHR、PROJECT_CONTEXT.md，并提交评审；未完成项须分别标记，不得以文件存在或未运行结果记 PASS。

本次提交：WPI addon `18.0.1.0.5` 已在隔离验收库和 `odoo18ce_api` 完成 CLI 升级；WPI HTTP 集成测试 16 项与 Customer IN06 相关 HTTP 回归 1 项均为 **0 failed、0 error**。日志、命令、升级检查和限制见 [ATR-WPI-CC-02](../implementation/ATR-WPI-CC-02.md) 及 [IHR-WPI-CC-02](../implementation/IHR-WPI-CC-02.md)。当前为提交验收状态，等待评审后关闭。

## 7. 评审状态

| 评审项 | 状态 |
|---|---|
| SRS/TDD/API Contract/Implementation Plan 一致性 | **已评审通过；保持冻结** |
| CC-02 范围与验收标准 | **已评审通过；保持冻结** |
| 开始实施授权 | **已授权并完成实施** |
| 完整业务 HVR | 不属于本 CC；安排在 CC-07 |

## 8. 版本记录

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | **Draft — 提交评审** | 按冻结七 CC 计划起草 WH01/WH02/WH04 只读业务查询范围及行为验收；不修改代码，不启动实施或 HVR。 |
| v1.0 | 2026-12-04 | **Frozen — 实施完成，提交验收** | 按评审通过结论冻结执行范围；完成 WH01/WH02/WH04 和定向测试，未实现 WH03、Fact、完整 HVR 或后续 CC。 |
