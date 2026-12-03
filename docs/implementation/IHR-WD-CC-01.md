# IHR-WD-CC-01 — 实施历史记录

| 项目 | 内容 |
|---|---|
| CC | [CC-01 Core 骨架、身份与 Registry](../wd_api_platform/CC-01_Core_Identity_Registry.md) |
| 模块 | `wd_api_integration_core` |
| 数据库 | `odoo18ce_api`（隔离开发库） |
| 完成日期 | 2026-12-03 |
| 模块版本 | `18.0.1.0.5` |
| 实施状态 | Implementation Complete；CC-01 已关闭 |
| 自动化证据 | [ATR-WD-CC-01](./ATR-WD-CC-01.md) |
| HVR | N/A；CC-01 不要求完整人工 HVR |

## 1. 实施摘要

CC-01 收尾按冻结的 Project Constitution v1.1、Implementation Plan v1.0 和 Standard API & Webhook Contract v1.0 执行。模块保持独立，只依赖 Odoo 原生 `base`、`web`，隔离数据库中未安装 `worlddepot` 或 `ginlong_apis`。

## 2. 实施历史条目

### IHR-001 — API User 执行身份关联

- 阶段：Implementation
- Action：为 API User 增加必填 `execution_user_id`，关联 Odoo `res.users`；保留多个 API User 共享同一执行用户的能力。Token 签发和认证检查 API User 与 Execution User 均有效；认证上下文返回两种身份。增加以执行用户身份取得 ORM 模型记录集的入口，不使用超级用户身份绕过业务 ACL。
- Files：`models/api_user.py`、`models/api_token.py`、`views/api_core_views.xml`、Token HTTP Controller、身份测试。
- Result：Completed；ORM 断言确认 `create_uid`/`write_uid` 为 Execution User，受限用户受原生 ACL 拒绝。

### IHR-002 — JSON Configuration Loader 与 Registry 同步

- 阶段：Implementation
- Action：增加统一 JSON 配置读取、基础结构/类型/唯一性校验、稳定指纹和运行时配置读取入口；在 Settings 提供重载状态与操作。Endpoint/Event Registry 协议字段受控为 JSON 的只读投影，保留独立的启停及授权数据，移除的定义标记不可用而不删除历史行。
- Files：`config/registry.json`、`models/api_configuration.py`、`models/api_endpoint.py`、`models/api_event_type.py`、`models/res_config_settings.py`、Settings/Registry Views。
- Result：Completed；合法配置同步、运行管理字段保留、非法配置无部分更新均有行为测试。

### IHR-003 — 收尾复核缺陷与回归修正

- 阶段：Fix
- Action：修复 `api_event_type.py` 中重复定义的 `create()` 遮蔽前置协议字段保护的问题；合并为单一受控创建入口。增加未经 JSON 同步不得创建 Event Type 协议项、以及多个 API User 可共享 Execution User 的断言。
- Reason：收尾复核发现模型方法遮蔽使 Event Type 创建保护不可靠。
- Files：`models/api_event_type.py`、`tests/test_api_core_identity.py`。
- Result：Completed；修复后完整模块测试通过。

## 3. 实际变更清单

- 模块版本更新为 `18.0.1.0.5`，模块初始化纳入 Configuration Loader。
- 增加 Registry JSON 配置及测试 fixture。
- API User 增加 Execution User 关系、必填校验及停用检查。
- Token 认证返回双身份上下文并检查执行用户状态。
- Endpoint/Event Registry 协议字段只读保护；管理员运行数据单独维护。
- Settings 与 Registry 管理界面展示 Execution User/配置加载状态。
- 新增和扩展 ORM、权限、Registry 与真实 Token HTTP 测试。
- 更新 CC-01 记录、项目上下文和公共契约增补。

## 4. 偏离及遗留

- 未偏离已批准的 CC-01 范围。
- 早期测试发现 Odoo `public` 用户无预期 XML ID、测试执行用户缺少相应管理组、空 Execution User 到达数据库 NOT NULL 约束，以及同步未覆盖 inactive Registry 行导致唯一键冲突。夹具和实现已修正，失败记录见 ATR，不计入通过结果。
- API Log 同时保存 API User 与 Execution User 的持久化字段由 CC-02 实现，不是 CC-01 遗留阻断项。
- 未安装、调用或修改任何旧定制模块；未修改订单或 WMS 业务数据。

## 5. 交接

CC-01 实施证据见 ATR-WD-CC-01。CC-01 已关闭，项目后续工作包为 CC-02（Required/Type Validator、Error、Log）。本记录不代表 CC-02 至 CC-09 或完整业务主链已完成。
