# Warehouse Partner Integration 实施计划

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v0.1_Draft.md |
| 版本 | v0.1 |
| 状态 | Draft — 提交评审 |
| 需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 技术设计 | [TDD v0.1 Draft](TDD_Warehouse_Partner_Integration_v0.1_Draft.md) |
| 日期 | 2026-12-04 |

> 本计划用于评审范围、依赖、工作包和验收门禁。它不是开始实施的批准。本计划、TDD 和合作仓接口契约获批并冻结，DDD 适用性完成判断且首个 CC 准入条件满足之前，不创建 CC、不修改代码、不启动开发。

## 1. 计划目标

交付可接入的 Warehouse Partner Integration，包括 WH01–WH08 八个 API、订单新增/修改/取消增量同步、七个仓储作业节点、与自营仓一致的业务及库存处理、现有六个标准 Webhook 闭环、真实 HTTP 验收和 Developer Portal 上线协议。

本计划以独立新项目推进，通过新增 WPI 扩展能力复用 `wd_api_integration_core`、`wd_master_data` 与 `wd_order_management`。既有 Customer Integration 与 Standard API/Webhook Contract v1.0 保持兼容。该计划不扩展现有三模块项目已冻结的 CC 清单。

## 2. 基线与范围

### 2.1 本计划采用的业务基线

- 一个 Customer API User 对应一个 Project；一个 Warehouse Partner API User 可授权多个 Project。
- 一个 Project 对应一个 Warehouse；订单只属于一个 Project。
- 库存沿用 Owner + Warehouse 归属，不增加 Project 库存维度，同一 Owner/Warehouse 的多 Project 共享库存。
- WH01–WH08 的编号、Method、名称和覆盖范围遵守 SRS §5.2。
- 每个订单作业节点一次提交完整 Fact，允许实际量与计划量差异，不累计部分完成；外部不提供 Fact 更正/撤销 API。
- Fact 区分实际操作人、实际操作时间、API User、Execution User 和系统接收时间。
- Fact、适用库存处理、Event 和匹配 Delivery 同事务；Webhook 只在提交后投递，失败不撤销业务事实。
- 客户订单修改/取消继续遵循现有生命周期规则；合作仓读请求不改变订单状态，WH03 反映允许生效的变化。

### 2.2 实施范围

- 新增独立 WPI addon 及其授权、服务、WH API、Fact 审计与 WH03 订单变更同步能力（最终模块边界以冻结 TDD 为准）。
- 使用 API Core 通用身份、Pipeline、错误、日志、限流、幂等和 Webhook Outbox。
- 连接现有 Master Data Project/Owner/Warehouse 与四类订单业务服务、Odoo 原生库存作业。
- 建立合作仓标准接入协议，覆盖授权、端点、事实语义、增量同步、错误/重复处理、Webhooks 和版本策略。
- 完成 Customer Integration 回归、合作仓真实 HTTP 验收、连续业务闭环验收与 Developer Portal 发布准备。

### 2.3 排除范围

- 重建 API Core 通用组件或新增合作仓专属 Adapter。
- 修改既有 Customer API/Webhook 的外部协议和语义；未经单独批准不修改 Standard Contract v1.0。
- 外部 Fact 更正/撤销、分批/部分完成、Project 级库存账或独立合作仓库存台账。
- 对订单生命周期、标准 Webhook 事件触发点或自营仓库存规则另行造一套合作仓版本。
- 在本计划 Draft 阶段执行部署、启动 CC、开始编码或实际发布 Developer Portal。

## 3. 项目门禁与前置依赖

| 门禁 | 要求 | 当前状态 |
|---|---|---|
| G0：业务基线 | SRS 冻结且 BD-01 至 BD-05 均纳入基线 | **满足**：SRS v1.0.0 Frozen |
| G1：技术设计 | TDD 评审通过并冻结；确认 addon 边界、授权模型、Fact 与业务服务的原子调用、订单变更日志设计 | **未满足**：TDD v0.1 Draft |
| G2：合作仓接口契约 | WH01–WH08 字段、URL、请求/响应、分页、增量游标、错误映射、幂等键、版本及安全要求评审并冻结 | **未满足**：本轮未编制该契约 |
| G3：DDD 判断 | 记录 DDD 是否适用；若不适用，留存判断理由及替代决策追踪方式 | **待确认** |
| G4：实施计划批准 | 本计划获批；里程碑和负责人由评审确认 | **未满足**：本文件 Draft |
| G5：首个 CC 准入 | 完成开发环境/集成 DB、依赖版本、既有数据质量盘点、权限用户和验收数据准备；CC 目标与测试边界批准 | **未满足** |

只有 G0–G5 全部通过后，才创建第一份 CC。评审前不得用本计划中的拟议 CC 编号作为实施指令。

### 3.1 不重开 SRS 的接口/技术准备

接口契约负责冻结外部可见格式和交互语义；TDD/CC 负责局部模型、字段类型、服务签名、索引、部署和迁移方式。契约及 TDD 应在首次开发前完成，不要求将这些技术细节倒填为 SRS 冻结的前置条件。

## 4. 依赖关系与实施顺序

```mermaid
flowchart TD
    G[G0-G5 评审与准入] --> C1[WPI 基础模块/身份授权]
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

## 5. 拟议 CC 工作包

编号仅用于评审讨论。通过 G0–G5 后，应按本组织 CC 模板重新建立正式工作项；编号需与仓库全局序列核对，禁止与现有项目 CC 混淆。

| 拟议工作包 | 范围与交付 | 主要验收证据 | 前置条件 |
|---|---|---|---|
| WPI-CC-01 基础模块与授权 | 独立 addon、API User Partner 分类/授权关联、Project→Warehouse 映射校验、Core Pipeline Endpoint 注册、权限 ACL/Record Rule | 真实 API 身份配置；单 Project/多 Project 授权；越权/撤权拒绝且无业务副作用；Execution User ACL 生效 | G0–G5；已冻结 TDD/接口契约 |
| WPI-CC-02 只读库存与订单查询 | WH01/WH02/WH04；四类订单读取；Owner+Warehouse 库存去重/共享；对象归属和错误隔离 | 真实 HTTP 查询；库存结果与原生库存账一致；共享库存不重复；跨项目订单不可见；读请求无写入/状态变化 | CC-01；确认库存查询服务复用方案 |
| WPI-CC-03 订单增量同步 | 四类订单新增/有效修改/取消的事务性变化日志及 WH03 全量/增量查询 | 真实创建、修改、取消和分页读取；变化类型可识别；取消不丢失；撤权即时生效；回滚无变化日志残留 | CC-01；契约明确游标、重放、保留和过期语义 |
| WPI-CC-04 入库事实 | WH05 验货、上架两节点；Fact 审计；入库业务方法、必要原生库存及事件映射 | HTTP 事实提交；节点独立记录；实际/计划量差异；前置条件、重复/并发及失败回滚；入库 Webhook/库存断言 | CC-01；订单方法及库存作用映射已评审 |
| WPI-CC-05 出库事实 | WH06 拣货下架、查验拣货、离仓三节点；Fact 审计和出库服务映射 | HTTP 事实提交；三节点独立留痕；出库实际 Picking 仅按业务流程记账一次；非法顺序无副作用；事件断言 | CC-01；相关 Picking 和生命周期映射已评审 |
| WPI-CC-06 移库及盘点事实 | WH07 移库完成、WH08 盘点完成；关联现有 Transfer/盘点服务 | Transfer 实际库位移动恰好一次；盘点保存实际结果但不自动调整库存；事件映射、失败事务回滚 | CC-01；业务前置、库存移动和盘点基线已评审 |
| WPI-CC-07 最终回归与交付 | 汇总安全/性能边界、Customer 回归、故障注入、完整连续数据主链、接入协议与门户发布包 | WPI API E2E、Core/Event/Delivery 事务证据、Webhook 失败不撤销业务、IN01–IN06 回归、六 Event 检查、发布审批记录 | CC-02–06；协议文档获批；发布环境就绪 |

## 6. 验收与证据策略

### 6.1 分层验证

- **单元层：** 验证 scope→业务对象映射、变化分类、节点选择、操作人/时间映射和错误边界。
- **集成层：** 验证 WPI、Core、Master Data、Order Management、库存作业、Fact/订单变更日志及事务回滚的协作。
- **API E2E 层：** 通过真实 HTTP 调用 WH01–WH08；外部 Webhook 可用 Mock 接收端，但必须观察 BeeSmart 实际 HTTP 发送和 Delivery 持久化。
- **最终业务闭环：** 使用一组连续业务数据，证明客户下单、合作仓获取订单、事实提交、BeeSmart 业务及库存处理、六个适用 Webhook 通知连续一致。
- **Customer 回归：** 验证现有 IN01–IN06 标准入口及六个 Webhook 未被破坏；通用 Core 能力与 WPI 契约测试分别统计。

### 6.2 必须包含的负向和故障场景

- 未授权 Project、跨 Company/Owner/Warehouse 对象、失效/撤销授权、Execution User 权限不足。
- 无效生命周期、错误节点/前置条件、同节点重复及并发提交、实际数量差异、缺失操作人/时间。
- 业务提交失败：Fact、库存处理、Event、Delivery 全部回滚且无 Webhook 请求。
- Webhook 明确失败/超时/UNKNOWN：已提交 Fact 与适用库存结果保留，投递失败单独留痕，不重新执行业务事实。
- WH03 游标重读、分页边界、并发变更、取消、失效游标及授权撤销；行为依据冻结契约断言。

PASS 必须有实际执行记录、入口、数据前置、请求动作、响应断言和 ORM/库存/事件副作用证据；未执行、阻塞、失败和通过需分开记录。代码结构检查不作为功能 PASS。

### 6.3 本轮状态

本轮只冻结 SRS 并起草 TDD 与计划，没有编写代码、创建测试、运行测试或执行部署。此处没有任何 WPI 功能测试通过声明。

## 7. 数据准备、迁移与发布

实施前对现有 Project、Owner、默认 Warehouse、四类订单实际 Warehouse 和 Company 关系做只读质量盘点。按 BD-01 发现缺失或冲突时，报告影响对象数和明确的业务修复方案；不得自动把 Warehouse 填入/改写后直接发布。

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
| 测试环境/外部依赖不足 | 无法提供真实入口证据 | 在 G5 准入前准备独立集成数据库、配置、HTTP Mock 和可审计测试数据 |

## 9. 资源、里程碑与变更控制

当前不具备已确认负责人、资源工时、发布窗口及 SLA，故不提供虚构的日历日期或持续时间。评审后由项目负责人依据 G0–G5 状态、CC 依赖及测试/发布资源制定实际里程碑。

冻结后的 SRS 业务变更走正式需求变更；技术设计调整更新 TDD/CC 并评估兼容性；API 外部行为变更须更新接口契约并重新评审版本兼容。任何改动不得以实现方便为由偏离 BD-01 至 BD-05、七节点、八 API 或六个标准 Webhook。

## 10. 评审结论与启动状态

- **业务基线：** SRS v1.0.0 Frozen，满足 G0。
- **技术方案：** TDD v0.1 Draft，待评审。
- **接口契约：** 尚未起草/冻结。
- **DDD 适用性：** 待判断并留存理由。
- **实施计划：** v0.1 Draft，待评审批准。
- **CC/开发状态：** 尚未创建 CC，未开始开发。

不得把拟议 WPI-CC-01 至 WPI-CC-07 当作授权。下一项工作是评审 TDD 的技术边界、完成合作仓接口契约和 DDD 判断，并审批本计划；这些文档审阅属于本项目规划，不代表实施启动。

## 11. 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 提交评审 | 基于 SRS v1.0.0 Frozen 编制准入门禁、拟议 CC 顺序、验收策略和发布路径；明确未启动开发。 |
