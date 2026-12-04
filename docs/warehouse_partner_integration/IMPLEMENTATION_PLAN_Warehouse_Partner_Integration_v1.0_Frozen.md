# Warehouse Partner Integration 实施计划

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v1.0_Frozen.md |
| 版本 | v1.0 |
| 状态 | **Frozen** |
| 需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 技术设计 | [TDD v1.0 Frozen](TDD_Warehouse_Partner_Integration_v1.0_Frozen.md) |
| API 契约 | [Warehouse Partner API Contract v1.0 Frozen](WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md) |
| 日期 | 2026-12-04 |

> 本计划为项目负责人评审通过的 v1.0 Frozen 实施基线，保留七个 CC 的既定划分。当前开始起草 WPI-CC-01；该状态不表示已修改代码或开始实施。

## 1. 计划目标

交付可接入的 Warehouse Partner Integration，包括 WH01–WH08 八个 API、订单新增/修改/取消增量同步、七个仓储作业节点、与自营仓一致的业务及库存处理、现有六个标准 Webhook 闭环、真实 HTTP 验收和 Developer Portal 上线协议。

本计划以独立新项目推进，通过新增 WPI 扩展能力复用 `wd_api_integration_core`、`wd_master_data` 与 `wd_order_management`。既有 Customer Integration 与 Standard API/Webhook Contract v1.0 保持兼容。该计划不扩展现有三模块项目已冻结的 CC 清单。

## 2. 基线与范围

### 2.1 本计划采用的业务基线

- 一个 Customer API User 对应一个 Project；一个 Warehouse Partner API User 可授权多个 Project。
- 一个 Project 对应一个 Warehouse；订单只属于一个 Project。
- 库存沿用 Owner + Warehouse 归属，不增加 Project 库存维度，同一 Owner/Warehouse 的多 Project 共享库存。
- WH01–WH08 的编号、Method、名称和覆盖范围遵守 SRS §5.2。
- 每个订单作业节点一次提交完整 Fact，允许实际量与计划量差异，不累计部分完成；Picking 保留订单计划量、按实际 Fact 数量记账，短量不自动生成 Backorder；外部不提供 Fact 更正/撤销 API。
- Fact 区分实际操作人、实际操作时间、API User、Execution User 和系统接收时间。
- Fact、适用库存处理、Event 和匹配 Delivery 同事务；Webhook 只在提交后投递，失败不撤销业务事实。`inbound.received` 字段保持现有 Customer v1.0 协议，WPI 的数量取验货 Fact 实际值。
- 客户订单修改/取消继续遵循现有生命周期规则；合作仓读请求不改变订单状态，WH03 反映允许生效的变化。

### 2.2 实施范围

- 新增独立 addon `wd_warehouse_partner_integration`；在 Core API User 增加 Customer/Warehouse Partner `business_type`，复用 Core Project Scope 和现有 Endpoint 关系，不新增授权关系模型；提供 WH API、`wd.order.operation` 合作仓作业审计及 WH03 订单变更同步能力。
- 使用 API Core 通用身份、Pipeline、错误、日志、限流、幂等和 Webhook Outbox。
- 连接现有 Master Data Project/Owner/Warehouse 与四类订单业务服务、Odoo 原生库存作业。
- 建立合作仓标准接入协议，覆盖授权、端点、事实语义、增量同步、错误/重复处理、Webhooks 和版本策略。
- 完成 Customer Integration 回归、合作仓真实 HTTP 验收、连续业务闭环验收与 Developer Portal 发布准备。

### 2.3 排除范围

- 重建 API Core 通用组件或新增合作仓专属 Adapter。
- 修改既有 Customer API/Webhook 的外部协议和语义；未经单独批准不修改 Standard Contract v1.0。
- 外部 Fact 更正/撤销、分批/部分完成、Project 级库存账或独立合作仓库存台账。
- 对订单生命周期、标准 Webhook 事件触发点或自营仓库存规则另行造一套合作仓版本。
- 本计划冻结时不等于已实施部署、代码或 Developer Portal 发布；这些工作按七个 CC 及发布授权执行。

## 3. 评审与工作启动

SRS v1.0.0 已冻结；本次评审冻结 TDD、Warehouse Partner API Contract 和本计划 v1.0。七个 CC 按既定顺序实施。外部协议字段和行为不得留给 CC 决定。开发环境、独立测试数据库、Core API User/Scope 配置、测试仓库/Project/产品/追踪资料、HTTP Mock 和连续业务数据准备全部纳入 WPI-CC-01。

## 4. 依赖关系与实施顺序

```mermaid
flowchart TD
    R[需求/TDD/接口契约/计划评审] --> C1[WPI 基础模块/Scope 与环境准备]
    C1 --> C2[只读查询 WH01/02/04]
    C1 --> C3[WH03 增量同步]
    C1 --> C4[入库 Fact WH05]
    C1 --> C5[出库 Fact WH06]
    C4 --> C6[移库/盘点 Fact WH07/08]
    C5 --> C6
    C2 --> C7[完整端到端/Customer 回归]
    C3 --> C7
    C6 --> C7
    C7 --> D[Developer Portal 发布准备]
```

C2、C3、C4、C5 在 C1 完成并具备独立稳定接口后可并行评估；实际并行度由授权、服务接口稳定性、测试环境和负责人安排决定。C6 依赖对应原生作业映射，C7 汇总所有接口并完成全链路验收。

## 5. 七个 CC 工作包

以下七个 CC 工作包沿用已评审划分。WPI-CC-01 当前进入起草，其他 CC 保留后续计划状态。

| 工作包 | 范围与交付 | 主要验收证据 | 前置条件 |
|---|---|---|---|
| WPI-CC-01 基础模块、身份与 Scope/环境 | 独立 addon、Core API User `business_type` 分类；既有 Customer API User 归类为 `customer` 并保持现有 Endpoint/Scope；使用 `scope_ids` 配置 Partner 多 Project Scope、校验 Customer Endpoint 单 Scope 与 Partner Endpoint 多 Scope、Project→Warehouse 映射校验、Endpoint 注册和 ACL/Record Rule；准备开发环境/集成 DB、测试身份、样本业务数据和 HTTP Mock | 自动化身份/Scope/越权及 Scope 基数配置测试；真实 Core Pipeline 组件集成；环境及测试数据可重复初始化；Execution User ACL 生效 | SRS Frozen；TDD 与 API Contract v1.0 Frozen |
| WPI-CC-02 只读库存与订单查询 | WH01/WH02/WH04；四类订单读取；Owner+Warehouse 库存共享；对象归属和错误隔离 | 自动化服务/组件集成测试断言库存结果与原生库存账一致、共享口径不重复计量、跨项目订单不可见、读请求无写入/状态变化 | CC-01；按冻结 TDD 实现并验证查询服务复用 |
| WPI-CC-03 订单增量同步 | 四类订单新增/有效修改/取消的事务性 Order Change Journal 及 WH03 全量/增量查询 | 自动化并发与分页组件/集成测试：Project 锁序列、失败回滚、页间新增、取消 tombstone、授权过滤；不以 `write_date` 作游标 | CC-01；按 API Contract v1.0 实现 |
| WPI-CC-04 入库事实 | WH05 验货、上架两节点；扩展 `wd.order.operation` 审计；按完整实际 Fact 构建并 Validate Incoming Picking；正式收货流程可创建 Lot/SN/Package | 自动化服务和组件集成测试：实际量差异、Lot/SN/Package/Location、库存只入账一次、Fact/Event/Delivery 事务与回滚；无人工二次 Validate | CC-01；按 TDD/API Contract v1.0 实现 |
| WPI-CC-05 出库事实 | WH06 拣货下架、查验拣货、离仓三节点；操作审计和自动 Validate Outgoing Picking | 自动化服务和组件集成测试：实际产品/数量/追踪/位置、出库库存只扣一次、前置条件和事件事务；无人工二次 Validate | CC-01；按 TDD/API Contract v1.0 实现 |
| WPI-CC-06 移库及盘点事实 | WH07 自动完成 Internal Picking；WH08 写现有 Count Lines 并确认；扩展 Operation 审计 | 自动化服务和组件集成测试：实际产品/数量/Lot/SN/Package/Location；移库记账恰一次；盘点不调整 Quant；事件事务与回滚 | CC-01；按 TDD/API Contract v1.0 实现 |
| WPI-CC-07 最终回归与交付 | 真实 HTTP 全链路、完整业务 HVR、Customer 回归、接入协议和 Portal 发布包 | 完整连续业务 HVR：客户下单→Partner 查询/事实→BeeSmart 库存→Customer Webhook；WH01–WH08 E2E、六 Event、IN01–IN06 回归及最终审计证据 | CC-02–06 自动化/组件集成验收通过；协议和发布内容评审通过 |

## 6. 验收与证据策略

### 6.1 分层验证

- **单元层：** 验证 scope→业务对象映射、变化分类、节点选择、操作人/时间映射和错误边界。
- **集成层：** 验证 WPI、Core、Master Data、Order Management、库存作业、Fact/订单变更日志及事务回滚的协作。
- **API E2E 层：** 在 WPI-CC-07 通过真实 HTTP 调用 WH01–WH08；外部 Webhook 可用 Mock 接收端，但必须观察 BeeSmart 实际发送及 Delivery 持久化。CC-01 至 CC-06 使用自动化测试和组件集成测试作为主要验收。
- **最终业务闭环：** 完整业务 HVR 集中在 WPI-CC-07，使用一组连续业务数据证明客户下单、合作仓获取订单、事实提交、BeeSmart 业务及库存处理、六个适用 Webhook 通知连续一致。
- **Customer 回归：** 验证现有 IN01–IN06 标准入口及六个 Webhook 未被破坏；通用 Core 能力与 WPI 契约测试分别统计。

### 6.2 必须包含的负向和故障场景

- 未授权 Project、跨 Company/Owner/Warehouse 对象、失效/撤销授权、Execution User 权限不足。
- 无效生命周期、错误节点/前置条件、同节点重复及并发提交、实际数量差异、缺失操作人/时间。
- 业务提交失败：Fact、库存处理、Event、Delivery 全部回滚且无 Webhook 请求。
- Webhook 明确失败/超时/UNKNOWN：已提交 Fact 与适用库存结果保留，投递失败单独留痕，不重新执行业务事实。
- WH03 游标重读、分页边界、并发变更、取消、失效游标及授权撤销；行为依据冻结契约断言。

PASS 必须有实际执行记录、入口、数据前置、请求动作、响应断言和 ORM/库存/事件副作用证据；未执行、阻塞、失败和通过需分开记录。代码结构检查不作为功能 PASS。

### 6.3 CC 完成标准

WPI-CC-01 至 WPI-CC-06 以自动化测试和组件集成测试作为主要完成标准，覆盖适用的成功、拒绝、重复、并发和事务失败场景；不重复执行完整业务 HVR。WPI-CC-07 承担最终 Customer 回归和完整业务 HVR。PASS 必须引用实际运行记录与业务断言；本计划不声明测试已通过。

## 7. 数据准备、迁移与发布

WPI-CC-01 负责对 Project、Owner、默认 Warehouse、四类订单实际 Warehouse 和 Company 关系做只读质量盘点，并准备独立集成环境/数据库、Core API User/Scope 配置、测试仓库与产品、Lot/SN/Package/Location 数据、HTTP Mock 及连续业务样本。按 BD-01 发现缺失或冲突时，报告影响对象与修复建议，不自动猜测或改写主数据。

实施阶段需要评审新增表结构和访问权限、订单变更历史起始点、迁移前无法回溯的变化窗口、Fact/Log/Delivery 保留周期、备份/回退和模块版本兼容。部署顺序、生产发布窗口和具体操作手册在发布 CC 中核准。

Developer Portal 交付包至少包含获批协议、认证与授权说明、八个 API 规范、增量同步机制、七节点 Fact 规则、六个现有 Webhook 说明、错误/重复请求处理、安全说明、版本策略和接入示例。发布动作仅在文档审批、实现 E2E 通过和生产发布批准后执行。

## 8. 风险与缓解

| 风险 | 影响 | 计划缓解 |
|---|---|---|
| 订单服务没有对外部操作人/时间和完整 Fact 的入口 | 审计缺失或形成重复业务实现 | TDD/CC 先明确统一处理服务；以可选参数/兼容扩展传递事实，回归验证自营与 Customer 流程 |
| 现有 Project 数据缺少 Warehouse 或订单 Warehouse 不一致 | BD-01 授权无法可靠判定 | 先只读盘点；修复方案由业务负责人批准后执行，不在升级时猜测 |
| 订单变更由多种入口执行，遗漏 WH03 变化记录 | 合作仓漏同步修改/取消 | 在正式业务服务/受控模型钩子内同事务写 journal，覆盖 API 与 UI；针对每种入口做集成测试 |
| 增量游标窗口处理错误 | 重复或遗漏变化 | 契约明确稳定排序、游标推进、并发写入、失效游标和重新全量同步，使用边界 E2E |
| 库存归属 Owner/Project 映射与底层 Odoo 库存维度不符 | 泄露、重复库存或错误汇总 | 复核实际库存查询域与已记账维度，Owner+Warehouse 唯一口径作为 SRS 基线验收 |
| 新模块对冻结业务模块形成运行期耦合或通用层塞入业务特例 | Customer 回归/架构边界风险 | addon 依赖方向评审；Core 只提供通用 Pipeline；Customer 契约回归进入 CC-07 |
| Outbox HTTP 触发过早或业务失败遗留 Delivery | 远端收到不完整事实 | 集成测试故障注入，验证同 cursor 原子保存、提交后发送及 UNKNOWN 处理 |
| 测试环境/外部依赖不足 | 无法提供真实入口证据 | 纳入 WPI-CC-01 环境与数据准备，以自动化初始化和组件 smoke 集成检查留证 |

## 9. 资源、里程碑与变更控制

当前不具备已确认负责人、资源工时、发布窗口及 SLA，故不提供虚构的日历日期或持续时间。需求、TDD、接口契约和实施计划评审后，由项目负责人依据七个 CC 的依赖及测试/发布资源制定实际里程碑。

冻结后的 SRS 业务变更走正式需求变更；技术设计调整更新 TDD/CC 并评估兼容性；API 外部行为变更须更新接口契约并重新评审版本兼容。任何改动不得以实现方便为由偏离 BD-01 至 BD-05、七节点、八 API 或六个标准 Webhook。

## 10. 评审结论与启动状态

- **业务基线：** SRS v1.0.0 Frozen，本次未重开。
- **需求基线：** SRS v1.0.0 Frozen，未重开。
- **技术方案：** TDD v1.0 Frozen。
- **接口契约：** Warehouse Partner API Contract v1.0 Frozen。
- **实施计划：** v1.0 Frozen，保留七个 CC。
- **当前状态：** 开始起草 WPI-CC-01；未修改代码、未运行实施测试、未关闭任何 WPI CC。

## 11. 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 提交评审 | 基于 SRS v1.0.0 Frozen 编制评审要求、拟议 CC 顺序、验收策略和发布路径；明确未启动开发。 |
| v0.2 | 2026-12-04 | Draft — 历史版本 | 保留七 CC、环境准备和测试分层安排。 |
| v1.0 | 2026-12-04 | **Frozen** | 冻结通过的技术方案、接口契约和七个 CC；完成业务类型边界、实际 Fact/库存与 WH03 游标规则；启动 WPI-CC-01 文档起草。 |
