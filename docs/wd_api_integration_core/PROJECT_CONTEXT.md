# `wd_master_data` / `wd_api_integration_core` / `wd_order_management` 项目认知入口

## 当前权威基线

当前冻结架构基线为[项目宪章 v1.1（Frozen）](./PROJECT_CONSTITUTION_v1.1.md)，当前实施基线为[Implementation Plan v1.0（Frozen）](../wd_api_platform/IMPLEMENTATION_PLAN_v1.0.md)。[项目宪章 v1.0（Frozen）](./PROJECT_CONSTITUTION_v1.0.md)及 Implementation Plan v0.1、v0.2、v0.3 均作为历史版本完整保留，不覆盖。v1.1 宪章冻结三模块职责与依赖、测试数据责任及授权责任边界；Plan v1.0 冻结项目范围、工程路径、九个正式工作包和验收原则。

## 设计来源与实施文档

- [General API Integration Framework 技术方案 v0.7 原始归档](./General_API_Integration_Framework_v0.7_Draft.txt)：保留用户提供的原始 Draft；其中旧模块名称和依赖建议仅作历史设计记录，以当前冻结宪章为准。
- [现有成熟实现审查 v0.1](../wd_api_platform/EXISTING_IMPLEMENTATION_REVIEW_v0.1.md)：记录旧模块可提取的能力、解耦改进项、新增开发范围及静态审查边界。
- [实施方案 v1.0 Frozen](../wd_api_platform/IMPLEMENTATION_PLAN_v1.0.md)：当前高层实施基线；九个正式工作包、依赖和验收原则已冻结，局部技术设计及详细验收条款由对应 CC 确定。
- [实施方案 v0.3 Draft](../wd_api_platform/IMPLEMENTATION_PLAN_v0.3_Draft.md)：历史版本，保留原样供追溯。
- [实施方案 v0.2 Draft](../wd_api_platform/IMPLEMENTATION_PLAN_v0.2_Draft.md)：历史版本，保留用于追溯。
- [实施方案 v0.1 Draft](../wd_api_platform/IMPLEMENTATION_PLAN_v0.1_Draft.md)：早期历史版本，保留用于追溯。
- [Standard API & Webhook Contract v1.0 Frozen](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)：当前跨模块公共契约，约束 JSON 协议配置、八大组件、六个标准入站 API、六个标准 Webhook、事务/幂等、授权边界及连续业务主链。
- [Standard API & Webhook Contract v0.2 Draft](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v0.2_Draft.md) 与 [v0.1 Draft](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v0.1_Draft.md)：历史版本，保留原样；实施以 v1.0 Frozen 为准。

## 三模块方向

- `wd_master_data`：统一业务主数据管理；仅依赖必要 Odoo 原生模块，不包含订单、库存执行、API 集成及计费逻辑。只初始化主数据测试资料。
- `wd_api_integration_core`：独立通用集成技术底座；仅依赖必要 Odoo 原生模块，与 Master Data 独立。负责 API User、Token、Endpoint/事件 Registry、Subscription 等 Core 测试数据，以及通用认证、Endpoint 授权和授权范围匹配。
- `wd_order_management`：订单管理、仓储作业、六个标准入站 API 和六个标准 Webhook；依赖 Master Data 与 API Core。负责订单、托盘、Lot/SN、库存和实际仓储作业测试数据。
- 最终集成测试组合三个模块各自的数据，不通过反向依赖连接它们。Core 不访问 Master Data/WMS 自定义模型；业务模块负责校验具体业务对象与授权范围的关联。
- 三模块不得依赖、继承、调用、查询、迁移或修改 `worlddepot`、`ginlong_apis` 或其他旧客户定制模块。旧代码仅作为源代码/设计参考，不形成运行时依赖。

## 当前工程状态

- Project Constitution v1.1、Implementation Plan v1.0 和 Standard API & Webhook Contract v1.0 均已冻结；未冻结具体接口字段、业务状态、模型结构和 CC 局部设计。
- Existing Implementation Review v0.1 静态审查已收尾；未执行自动化测试，审查结论不代表旧实现符合新平台契约。
- CC-01 已按 Standard API & Webhook Contract v1.0 Frozen（含 2026-12-03 Execution User 增补）完成并关闭。`wd_api_integration_core 18.0.1.0.5` 包含 JSON Configuration Loader、只读 Endpoint/Event Registry 投影及 API User→必填 Execution User 身份映射；最终 Core 自动化/HTTP 测试 15 项通过，详见 [CC-01 实施记录](../wd_api_platform/CC-01_Core_Identity_Registry.md)、[IHR](../implementation/IHR-WD-CC-01.md) 和 [ATR](../implementation/ATR-WD-CC-01.md)。
- Execution User 负责后续 Handler 的 ORM 身份、Odoo ACL/Record Rule 与 `create_uid`/`write_uid`；API User 保留外部认证与 Endpoint/scope 授权。两边权限同时生效。CC-02 负责在 API Log 记录 API User 和 Execution User 双身份。
- 本地开发 Odoo 8099 已升级。隔离数据库 `odoo18ce_api` 当前安装版本为 Core `18.0.1.0.15`、Master Data `18.0.1.0.4`、Order Management `18.0.1.0.5`；Webhook Dispatch 与 stale Delivery reconcile Cron 均启用。旧模块 `worlddepot`、`ginlong_apis` 未安装，Core 无旧客户模块运行时依赖。
- CC-02 的 Required/Type Validator、Error、API Log 已在 `wd_api_integration_core 18.0.1.0.6` 实施，隔离数据库自动化及 Token HTTP 验证共 27 项通过、0 failed、0 error；项目负责人已批准正式关闭 CC-02。实施和验证记录见 [CC-02 契约](../wd_api_platform/CC-02_Validation_Error_Log.md)、[IHR-WD-CC-02](../implementation/IHR-WD-CC-02.md)、[ATR-WD-CC-02](../implementation/ATR-WD-CC-02.md)。
- CC-03 Idempotency、Rate Limiter 及 Inbound/Outbound Pipeline 已在 Core `18.0.1.0.10` 实施并关闭。最终模块/HTTP 回归 42 项通过，关闭前补充 18 项身份/业务范围隔离及失败事务测试通过。stable key 包含 Endpoint、方向、API User、已验证授权范围、业务范围及业务键；业务异常时业务写入与幂等占位回滚，失败 API Log 独立持久化。细节见 [CC-03 契约](../wd_api_platform/CC-03_Idempotency_Rate_Limiter_Pipeline.md)、[IHR-WD-CC-03](../implementation/IHR-WD-CC-03.md)、[ATR-WD-CC-03](../implementation/ATR-WD-CC-03.md)。
- CC-04 Webhook Service、Subscription、Event、Outbox/Delivery、真实 HTTP Sender、异常处理、UNKNOWN 核对和最小 Dashboard 已在 Core `18.0.1.0.12` 实施并关闭。12 项 CC-04 定向测试和 Core 全量回归 57 项通过，均为 0 failed、0 error；覆盖业务事实/Event/Delivery 同事务、提交后发送、固定 Payload/URL、Manual/Automatic、连接超时/HTTP 5xx/读取超时/陈旧 Processing 分类、UNKNOWN 不自动重发、失败人工重试及并发防重。仅使用本地 Mock HTTP 接收端，没有访问真实外部系统。运行服务升级、Cron 状态和夹具清理见 [IHR-WD-CC-04](../implementation/IHR-WD-CC-04.md) 与 [ATR-WD-CC-04](../implementation/ATR-WD-CC-04.md)。
- CC-05 `wd_master_data` 已完成实施和所需自动化/组件集成验证，代码版本 `18.0.1.0.4` 已安装到本地 8099 对应的 `odoo18ce_api`，并在全新隔离库独立安装通过。标准测试主数据已载入开发库，未创建库存或仓储作业；Companies 菜单沿用 Odoo 原生 Action 并限制 Settings 管理员可见；ATR、IHR 和测试证据见 [CC-05 契约/实施记录](../wd_api_platform/CC-05_Master_Data.md)、[IHR-WD-CC-05](../implementation/IHR-WD-CC-05.md)、[ATR-WD-CC-05](../implementation/ATR-WD-CC-05.md)。ATR/IHR 评审通过，CC-05 已正式 Closed。
- CC-01 至 CC-08 均为 Closed。CC-05 主数据模块 `wd_master_data 18.0.1.0.4` 保持不变；CC-06、CC-07、CC-08 均已按评审结论正式关闭。
- CC-06 `wd_order_management 18.0.1.0.3` 已完成独立订单和仓储作业模型、Backend 界面、ACL/公司规则及原生 Picking 集成。入库验货/上架、出库拣货下架/查验拣货/离仓各自留痕；移库通过一张 Internal Picking；盘点只记录实盘结果，不调整库存。CC-06 最终隔离集成测试库 `odoo18ce_wdom_cc06_final_20261203` 中三个新模块均已安装，旧 `worlddepot`、`ginlong_apis` 未安装；7 个行为测试方法通过，0 failed、0 error。项目负责人已批准 CC-06 ATR/IHR 并正式关闭；浏览器运行态验证留给 CC-09。
- CC-07 六个标准入站 API（IN01–IN06）已正式 Closed。IN01–IN06 的 Registry、Field Rules 和 Idempotency 配置归属 `wd_order_management/config/api_core/`；Core 提供通用配置发现、校验、合并和同步能力，保持业务无关及独立安装。真实 HTTP 测试覆盖六个路由、Execution User 身份、IN02/03/04 create/update/cancel、产品 Upsert、实际库存查询和 reservation 不扣减。详见 [CC-07](../wd_api_platform/CC-07_Standard_Inbound_APIs.md)、[IHR-WD-CC-07](../implementation/IHR-WD-CC-07.md) 和 [ATR-WD-CC-07](../implementation/ATR-WD-CC-07.md)。
- CC-08 六个标准 Webhook 已正式 Closed。`wd_order_management` 在验货、上架、查验拣货、实际离仓、实际移库及盘点结果确认节点发布六种标准 Event；WMS 业务事件与 Delivery 使用 Core Outbox/发送管道，实际 Picking 才产生库存移动。关闭前全量升级及回归三个模块共 75 项，0 failed、0 error。已处理 Registry fixture 隔离、限流并发冲突重试和陈旧状态测试夹具/缓存问题；历史失败日志保留在 `debug_logs/cc08_full_suite_current.log` 等文件，最终证据见 [ATR-WD-CC-08](../implementation/ATR-WD-CC-08.md)。
- CC-09 连续业务主链与 Codex 模拟 HVR 已于 2026-12-03 完成，结果 PASS。使用三个冻结版本（Core 18.0.1.0.15、Master Data 18.0.1.0.4、Order Management 18.0.1.0.5），由 IN05–IN06、IN01、IN03、IN02、IN04 真实本地 HTTP 请求和 Backend UI 实际入库/移库/出库/盘点操作组成同一条连续链。每类只执行一张对应 Picking；六个 Webhook 均由 Core Delivery UI 实际发送到本地 Mock，六条 Delivery 全部 succeeded/HTTP 200。期末三种产品实物总数为 4，盘点 variance 均为 0。认证格式错误一次（API Log 1397，HTTP 401）已修正，不产生业务副作用。详细证据见 [CC-09 最终模拟 HVR 报告](../wd_api_platform/CC-09_Final_E2E_HVR_Report.md)、[ATR-WD-CC-09](../implementation/ATR-WD-CC-09.md) 和 [IHR-WD-CC-09](../implementation/IHR-WD-CC-09.md)。此为 Codex 模拟 HVR，不代表负责人真实人工验收或真实客户联调；CC-09 正式关闭待负责人确认。


## Warehouse Partner Integration 项目基线

- WPI 为独立新项目，冻结 SRS 为 [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md)；TDD、[Warehouse Partner API Contract](../warehouse_partner_integration/WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md) 和 [Implementation Plan](../warehouse_partner_integration/IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v1.0_Frozen.md) 均已冻结为 v1.0。七个 CC 划分保持不变，不重开 SRS。
- 独立模块 `wd_warehouse_partner_integration 18.0.1.0.5` 已安装到 `odoo18ce_api` 和隔离验收库 `odoo18ce_wpi_cc01_clean_20261204_0844`，复用 Core、Master Data、Order Management 和 Odoo 原生库存流程；没有新增合作仓 Adapter 或授权关系模型。
- WPI 通过 addon 继承扩展 Core API User 的可空 `business_type`。`customer` 不可调用 WH01–WH08，且只可配置一个 Project Scope；`warehouse_partner` 不可调用 IN01–IN06，可配置多个 Project Scope。遗留 Customer 多 Scope 配置在迁移时保留关联，但其 Customer Endpoint 请求被拒绝；Core 通用 Scope 规则未修改。未分类 API Core 用户的既有 Customer Endpoint 行为和其他通用 Endpoint 行为保持可用。首装迁移不改写凭据、Token、Endpoint、Scope、Execution User 或 Active 状态；现有两个 Customer 用户升级前后快照比对通过。授权仍由 Core `endpoint_ids` / `scope_ids` 执行。
- WH01–WH08 Endpoint 已在 Core Registry 注册并核实 `protocol_available=True`。CC-01 只完成认证授权基础：有效 Partner 请求得到明确 HTTP 501 `NOT_IMPLEMENTED`，无 Token 返回 `AUTH01`，错误身份/Scope 返回 `AUTH02`；未实现接口不返回模拟成功或业务数据。WPI 没有声明 Event Type、创建合作仓 Webhook 路由/Subscription/Delivery。HTTP Mock 供后续 Customer Webhook 闭环使用。
- 冻结业务口径：入库正式业务流程允许创建 Lot/SN/Package；出库/移库匹配现存库存；盘点只记实盘、不自动调整 Quant；订单计划数量保留，Picking 按完整 Fact 实际量执行，剩余计划不自动创建 Backorder。七个 Fact 区分现场操作人、实际操作时间、API User、Execution User 和系统接收时间；Fact/适用库存处理/Event/Delivery 同事务，Webhook 失败不撤销业务事实。
- WH03 使用事务性 Order Change Journal 与 Project Counter，防止并发和分页漏同步。Cursor 绑定 Project、同步模式、订单类型筛选和页大小，签发后 7 天有效；Journal 保留 30 天；游标过期后重新全量同步。具体字段和示例见冻结 API Contract。
- 现有代码审查确认 Core 有 API User、`endpoint_ids`、`scope_ids` 和统一 Pipeline，但没有业务类型字段；`wd.order.operation` 是追加式节点日志，可优先扩展，不另建 Fact 主模型；订单 `write_date` 不足以满足安全增量同步。现有 `inbound.received` 从计划订单明细取数量，WPI 必须改用验货 Fact 实际数量并保持既有 Webhook 字段兼容。此为可通过 WPI 业务事实扩展解决的实现差异；未发现冻结业务规则不可实现的冲突。
- CC-01 补充验收：WPI 12 项定向测试（Customer 单 Scope/遗留多 Scope 拒绝、Partner Scope 撤销即时拒绝、Execution User ACL 与 Order Record Rule、Project/Owner/Warehouse 错配拒绝、测试数据清理及重建）通过，Core Execution User 单项 1 项和 Master Data 初始化重复性单项 1 项通过；另有既有 Customer/Order Management 18 项及 Core 67 项回归通过证据未重跑。模块版本 `18.0.1.0.4` 已升级到 `odoo18ce_api` 与隔离验收库。8099 服务保持运行；全量 HVR 未执行。
- WPI-CC-01 已按原验收要求正式 Closed，证据见 [WPI-CC-01](../warehouse_partner_integration/WPI-CC-01.md)、[IHR-WPI-CC-01](../implementation/IHR-WPI-CC-01.md) 和 [ATR-WPI-CC-01](../implementation/ATR-WPI-CC-01.md)。WPI-CC-02 已评审通过并冻结，WH01/WH02/WH04 只读 Handler 已实施：WH01 复用现有库存查询并增加准确过滤、稳定排序和签名 Keyset Cursor；WH02 严格按 Product/Location/Lot/Package 精确匹配；WH04 查询四类订单并提供可供 WH03 复用的 `serialize_order()`。业务读操作均经 Core Inbound Pipeline 和 Execution User，不新增持久模型/通用组件。
- WPI-CC-02 验收证据：WPI 真实 HTTP 自动化 16 项通过、0 failed、0 error；Customer IN01–IN06 的共享库存查询定向回归 1 项通过、0 failed、0 error。两个数据库均已升级至 WPI `18.0.1.0.5`，Odoo ORM 核实 WH01–WH08 Endpoint 仍可用；8099 返回 HTTP 200。ATR/IHR 已提交评审，CC-02 等待验收结论，尚未关闭。完整 HVR 未执行；WH03 与 WH05–WH08、CC-03 至 CC-07 均未启动；Developer Portal 未发布。详见 [WPI-CC-02](../warehouse_partner_integration/WPI-CC-02.md)、[IHR-WPI-CC-02](../implementation/IHR-WPI-CC-02.md) 和 [ATR-WPI-CC-02](../implementation/ATR-WPI-CC-02.md)。
