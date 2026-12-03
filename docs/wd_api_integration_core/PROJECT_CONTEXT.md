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
- 本地开发 Odoo 8099 已重启并升级 `wd_api_integration_core`。隔离数据库 `odoo18ce_api` 中 Core 当前代码、安装版本均为 `18.0.1.0.12`；Webhook Dispatch 与 stale Delivery reconcile Cron 均启用。旧模块 `worlddepot`、`ginlong_apis` 未安装，Core 无旧客户模块运行时依赖。
- CC-02 的 Required/Type Validator、Error、API Log 已在 `wd_api_integration_core 18.0.1.0.6` 实施，隔离数据库自动化及 Token HTTP 验证共 27 项通过、0 failed、0 error；项目负责人已批准正式关闭 CC-02。实施和验证记录见 [CC-02 契约](../wd_api_platform/CC-02_Validation_Error_Log.md)、[IHR-WD-CC-02](../implementation/IHR-WD-CC-02.md)、[ATR-WD-CC-02](../implementation/ATR-WD-CC-02.md)。
- CC-03 Idempotency、Rate Limiter 及 Inbound/Outbound Pipeline 已在 Core `18.0.1.0.10` 实施并关闭。最终模块/HTTP 回归 42 项通过，关闭前补充 18 项身份/业务范围隔离及失败事务测试通过。stable key 包含 Endpoint、方向、API User、已验证授权范围、业务范围及业务键；业务异常时业务写入与幂等占位回滚，失败 API Log 独立持久化。细节见 [CC-03 契约](../wd_api_platform/CC-03_Idempotency_Rate_Limiter_Pipeline.md)、[IHR-WD-CC-03](../implementation/IHR-WD-CC-03.md)、[ATR-WD-CC-03](../implementation/ATR-WD-CC-03.md)。
- CC-04 Webhook Service、Subscription、Event、Outbox/Delivery、真实 HTTP Sender、异常处理、UNKNOWN 核对和最小 Dashboard 已在 Core `18.0.1.0.12` 实施并关闭。12 项 CC-04 定向测试和 Core 全量回归 57 项通过，均为 0 failed、0 error；覆盖业务事实/Event/Delivery 同事务、提交后发送、固定 Payload/URL、Manual/Automatic、连接超时/HTTP 5xx/读取超时/陈旧 Processing 分类、UNKNOWN 不自动重发、失败人工重试及并发防重。仅使用本地 Mock HTTP 接收端，没有访问真实外部系统。运行服务升级、Cron 状态和夹具清理见 [IHR-WD-CC-04](../implementation/IHR-WD-CC-04.md) 与 [ATR-WD-CC-04](../implementation/ATR-WD-CC-04.md)。
- CC-05 `wd_master_data` 已完成实施和所需自动化/组件集成验证，代码版本 `18.0.1.0.4` 已安装到本地 8099 对应的 `odoo18ce_api`，并在全新隔离库独立安装通过。标准测试主数据已载入开发库，未创建库存或仓储作业；Companies 菜单沿用 Odoo 原生 Action 并限制 Settings 管理员可见；ATR、IHR 和测试证据见 [CC-05 契约/实施记录](../wd_api_platform/CC-05_Master_Data.md)、[IHR-WD-CC-05](../implementation/IHR-WD-CC-05.md)、[ATR-WD-CC-05](../implementation/ATR-WD-CC-05.md)。ATR/IHR 评审通过，CC-05 已正式 Closed。
- CC-01 至 CC-05 均为 Closed。CC-05 的 ATR/IHR 评审通过并正式关闭；主数据模块 `wd_master_data 18.0.1.0.4` 状态保持不变。
- CC-06 `wd_order_management 18.0.1.0.2` 已完成独立订单和仓储作业模型、Backend 界面、ACL/公司规则及原生 Picking 集成。入库验货/上架、出库拣货下架/查验拣货/离仓各自留痕；移库通过一张 Internal Picking；盘点只记录实盘结果，不调整库存。CC-06 最终隔离集成测试库 `odoo18ce_wdom_cc06_final_20261203` 中三个新模块均已安装，旧 `worlddepot`、`ginlong_apis` 未安装；7 个行为测试方法通过，0 failed、0 error。ATR/IHR 已提交评审，CC-06 状态为“实施完成，等待 Human Review”，尚未标记 Closed。
- CC-06 未实现 CC-07 标准入站 API、CC-08 Webhook，也未执行完整浏览器人工 HVR；完整连续主链验证留给 CC-09。CC-05 已关闭和 CC-06 实施通过均不代表后续标准 API、Webhook 或最终 WMS 主链已完成。
