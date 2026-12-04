# WPI-CC-01：基础模块、身份与 Scope/环境准备

## 工作包状态

| 项目 | 内容 |
|---|---|
| 项目基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md)、[TDD v1.0 Frozen](TDD_Warehouse_Partner_Integration_v1.0_Frozen.md)、[Warehouse Partner API Contract v1.0 Frozen](WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md)、[Implementation Plan v1.0 Frozen](IMPLEMENTATION_PLAN_Warehouse_Partner_Integration_v1.0_Frozen.md) |
| 状态 | **Draft — 待评审** |
| 所属模块 | `wd_warehouse_partner_integration`（新模块，尚未创建） |
| 上游依赖 | `wd_api_integration_core`、`wd_master_data`、`wd_order_management`、Odoo 原生库存模块 |
| 范围 | 模块骨架、API User 业务类型、Endpoint 边界、Core Scope 配置、项目数据检查、集成环境及可重复测试数据准备 |
| 不在本包 | WH01–WH08 业务实现、Order Change Journal、Fact 节点处理、完整 HVR、Portal 发布 |

> 本文是 WPI-CC-01 起草件。本次只冻结总体基线并建立 CC-01 评审草稿，未修改代码、未创建模块、未部署或执行测试。

## 1. 目标

为后续 WPI-CC-02 至 CC-07 提供可安装的独立模块边界、可验证的 API 身份和 Project Scope 基础、以及可重复初始化的组件集成环境。两类 API User 继续复用 Core 身份、Endpoint 授权和 Scope；不新建 WPI 授权关系模型。

## 2. 冻结要求

- 新模块名固定为 `wd_warehouse_partner_integration`，依赖 Core、Master Data、Order Management 及必要 Odoo 原生模块。
- Core API User 增加必填 `business_type`，取值为 `customer` 或 `warehouse_partner`。该字段用于业务身份分类，不替代或复制 Core 的 `endpoint_ids`、`scope_ids`。
- `customer` 类型只能获配 Customer IN01–IN06 Endpoint，且只关联一个有效 `project` Scope；`warehouse_partner` 类型只能获配 WH01–WH08 Endpoint，可关联多个有效 Project Scope。
- 一次业务请求只使用一个 Project Scope。WPI 仍须校验 Project、Owner、Warehouse、订单和库存真实归属；Core 不查询业务对象。
- API 身份授权与关联 Execution User 的 Odoo ACL/Record Rule 同时生效。禁止默认使用超级用户或以 `sudo()` 绕过业务对象权限。
- 不改变现有 Customer 请求、响应、业务功能及 Webhook 对客协议。

## 3. 范围与交付

### 3.1 模块和身份基础

- 创建可安装的独立 addon 骨架及依赖声明；不得将 WPI 业务代码放入 Core 或 Customer Adapter。
- 为 API User 提供业务类型管理字段和可理解的管理界面/校验。
- 注册 WH01–WH08 的 Endpoint 元数据和 WPI 路由占位/统一 Pipeline 接入所需的基础配置，不在本 CC 实现业务查询或 Fact。
- 增加 Endpoint 类型边界校验：Customer 用户不能调用 WH Endpoint，Warehouse Partner 用户不能调用 IN Endpoint；越界使用统一 Core `AUTH02`。
- 使用已有 Core Scope 表达 Project 授权；Partner 多 Project 不新增映射表。

### 3.2 项目数据质量只读检查

盘点 Master Data 与订单现有数据，输出缺失/不一致记录清单：

- Project 是否有唯一有效 Owner 与 Warehouse；
- Project Company 与 Warehouse Company 是否一致；
- 四类订单是否唯一关联一个 Project，并且订单 Warehouse 符合 Project Warehouse；
- 是否存在无效/重复 Project Scope Key。

本 CC 不自动猜测、迁移或修改存在冲突的业务数据。发现影响授权的异常时，在 CC 记录具体对象、字段和影响，请业务负责人决定数据修复方式。

### 3.3 环境及测试数据准备

在 CC-01 内准备独立 WPI 集成数据库/测试环境和可重复初始化资料，包括：

- Core API User：Customer 单 Project、Warehouse Partner 单 Project、Warehouse Partner 多 Project、禁用身份及无权限 Execution User；
- 对应 Core Project Scope、IN01–IN06 与 WH01–WH08 Endpoint 授权组合；
- 有效 Company、Owner、Project、Warehouse、内部 Location、产品及启用的 Lot/Serial 跟踪配置；
- 后续 CC 会用到的 Package、现存库存 Lot/SN、四类订单数据；盘点初始库位/产品范围；
- 本地 HTTP Mock Webhook 接收端，以及连续业务闭环可复用的数据初始化/清理方案。

测试资料不得依赖生产客户数据；样本数据初始化和清理应可重复，并记录数据所有者及其用途。

## 4. 自动化及组件集成验收

CC-01 以自动化测试和组件集成测试验收，不执行完整业务 HVR。每项 PASS 必须有运行命令/入口、请求或数据动作、响应断言及 ORM/授权结果证据。

| 验收主题 | 验收动作 | 预期结果 |
|---|---|---|
| 模块依赖 | 在隔离测试数据库安装 WPI 及依赖模块 | 独立安装成功；不依赖旧 `worlddepot`、`ginlong_apis` 模块 |
| 业务身份类型 | 建立 Customer、Warehouse Partner API User；尝试空值及非法值 | 只能保存两个允许类型，空值/非法类型拒绝 |
| Endpoint 边界 | Customer 请求 WH Endpoint；Partner 请求 IN Endpoint；两者分别请求获授权 Endpoint | 越界返回 `AUTH02` 且无业务副作用；正常类型进入统一 Core Pipeline |
| Scope 基数与复用 | Customer 配置多个 Project Scope；Partner 配置多 Project Scope；撤销 Scope 后再请求 | Customer 多 Scope 被拒；Partner 多 Scope 有效；授权由 Core Scope 控制，撤权立即生效，无 WPI 授权表 |
| Project 业务边界 | 对有效和不一致的 Project/Owner/Warehouse 配置执行校验 | 正确业务映射可通过；缺失/不一致对象被拒并形成清晰数据检查结果 |
| Execution User | 用有限 ACL 的 Execution User 建立 API 调用上下文并检查业务读取边界 | 请求以该 Execution User 执行业务访问；ACL/Record Rule 继续生效，不能由 API User 身份绕过 |
| 环境可重复性 | 初始化、清理、再初始化 WPI 测试资料及 Mock 接收端 | 重复执行结果一致，无依赖手工残留数据 |
| Customer 兼容 | 对现有 Core Token/Customer Endpoint 运行组件集成回归 | Customer Endpoint/Scope 授权行为不变，Webhook 配置不变 |

自动化失败、未执行、被阻断和通过分别记录；静态文件/模型存在检查不能替代行为验证。

## 5. 风险与问题记录

- 现有 Core API User 尚无 `business_type`；这是本项目批准的最小扩展，不创建授权模型。
- `wd_master_data` 的 Project Owner 当前可空，订单保存的 Warehouse 也未统一强制等于 Project 默认 Warehouse。发现实际冲突时记录具体数据并提交业务评审，不在 CC-01 擅自改规则或数据。
- WPI HTTP API 的外部字段、路径、游标和错误均已在 API Contract v1.0 Frozen；本 CC 不得重新议定或留给后续 CC 临时决定。

## 6. 交付清单

1. `wd_warehouse_partner_integration` 可安装模块骨架和 Endpoint 注册基础。
2. API User `business_type` 与 Core Endpoint/Scope 组合校验。
3. Project/Owner/Warehouse/订单关系的只读数据质量盘点结果。
4. 独立集成环境、HTTP Mock、可重复测试资料初始化/清理机制。
5. 自动化及组件集成测试记录、缺陷清单和本 CC 收尾说明。

## 7. 前置及后续关系

前置：冻结 SRS v1.0.0、TDD v1.0、API Contract v1.0、Implementation Plan v1.0。完成 CC-01 后，CC-02、CC-03、CC-04、CC-05 可在其稳定接口和环境基础上推进；CC-06 依赖相关仓储作业服务；CC-07 汇总端到端 HVR、Customer 回归及交付。
