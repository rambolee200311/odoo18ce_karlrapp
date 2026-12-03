# CC-01：Core 骨架、身份与 Registry

## 工作包状态

| 项目 | 内容 |
|---|---|
| 基线 | Project Constitution v1.1 Frozen；Implementation Plan v1.0 Frozen；[Standard API & Webhook Contract v1.0 Frozen](./STANDARD_API_WEBHOOK_CONTRACT_v1.0.md)（含本次批准的 Execution User 增补） |
| 状态 | **已完成并关闭** |
| 实施记录 | [IHR-WD-CC-01](../implementation/IHR-WD-CC-01.md) |
| 自动化验收 | [ATR-WD-CC-01](../implementation/ATR-WD-CC-01.md) |
| 所属模块 | `wd_api_integration_core` |
| 模块版本 | `18.0.1.0.5` |
| 模块依赖 | Odoo 原生 `base`、`web`；不依赖旧定制模块或其他新自定义模块 |
| 范围 | Core 骨架、API User、凭据/Token、Execution User、Endpoint/Event Registry、scope、配置加载器及管理 UI |
| 不在本包 | Required/Type/Error/Log、Rate Limiter、通用幂等、Webhook/Outbox、WMS 订单或业务对象 |

## 1. 最终行为

### 1.1 API User 与 Execution User

API User 是独立外部认证身份，但必须关联一个必填的 Odoo `res.users` Execution User；多个 API User 可以关联同一 Execution User。API User 负责凭据、Token、Endpoint 授权及 scope。后续业务 Handler 必须以关联 Execution User 身份执行 ORM，使 Odoo 原生 ACL、Record Rule 和 `create_uid`/`write_uid` 生效。API User 授权与 Execution User 权限同时有效；Execution User 停用时拒绝签发 Token，并拒绝已签发 Token 的授权。不得默认使用超级用户或 `sudo()` 绕过业务权限。

API Key 用作身份标识，API Secret 仅保存带随机盐的 PBKDF2-SHA256 摘要；Token 仅保存 SHA-256 摘要，原始 Token 仅在签发响应中返回。管理员通过一次性凭据向导生成并查看新 Secret。

`wd.api.core.token.authenticate()` 返回 `api_user_id`、`execution_user_id`、Endpoint 和匹配 scope 上下文。CC-01 提供身份关联与上下文，不提前实现业务 Handler。API Log 持久化同时记录 API User 与 Execution User 的字段由 CC-02 实现。

### 1.2 Configuration 与 Registry

- `mymodules/wd_api_integration_core/config/registry.json` 是本 CC Endpoint/Event 协议注册元数据的唯一权威来源；当前部署文件为空列表，业务 Endpoint/Event 定义留给后续工作包。
- `wd.api.core.configuration` 提供 JSON 读取、基础结构和合法性校验、稳定指纹、统一运行时配置读取入口及 Registry 同步。该校验仅覆盖 CC-01 所需的 JSON 顶层结构、Endpoint/Event 基础字段、类型、路由/方法/方向与唯一性，不提前定义 Required、Type、Idempotency 等后续 Schema。
- Endpoint/Event Registry 是 JSON 的只读投影。协议字段只能由受控同步更新；UI/RPC 不可创建、修改或删除协议元数据。Endpoint 启停、API User 授权和 scope 等运行管理数据保持独立。
- JSON 重载在校验完整成功后同步。配置错误显示明确状态并阻止同步，不以部分更新继续服务。JSON 移除的历史定义标记为 `protocol_available=False`，保留 Registry 历史行；认证只允许启用且有有效协议定义的 Endpoint。
- 系统管理员可在 Settings 查看加载状态、时间和错误并触发重载；Token 授权前同步当前 JSON，保证当前协议定义参与认证。

### 1.3 凭据入口

Token 获取入口为 `POST /wd_api/v1/auth/token`，JSON 输入 `api_key`、`api_secret`；成功响应返回 `access_token`、`token_type`、`expires_at`，客户端认证 Header 为 `Authorization: Bearer <access_token>`。Token 有效期通过 Core 设置配置，默认 3600 秒，必须为正整数。Token 过期、撤销、API User 停用或 Execution User 停用均拒绝授权。

Core 自有 scope 以 `scope_type + scope_key` 标识；Core 只进行授权值匹配，不查询 Master Data/WMS 自定义模型。业务对象与授权范围的实际关联由业务模块负责验证。

## 2. 主要数据对象

| Odoo 模型 | 用途 |
|---|---|
| `wd.api.core.api.user` | 外部 API 身份、必填 Execution User、API Key/Secret 摘要、启停状态、Endpoint 授权与 scope |
| `wd.api.core.token` | Token 摘要、签发时间、过期时间、撤销时间及所属 API User |
| `wd.api.core.endpoint` | Endpoint 协议元数据只读投影、运行启停和 API User 授权关系 |
| `wd.api.core.scope` | Core 自有的标准化 scope 标识，不与业务主数据建模关联 |
| `wd.api.core.event.type` | Event Code、契约版本、Schema Version 等元数据只读投影 |
| `wd.api.core.credential.wizard` | 管理员一次性查看新生成 API Key/Secret 的临时向导 |
| `wd.api.core.configuration` | AbstractModel：读取/校验静态 JSON、提供运行时读取并同步 Registry |

模块仅依赖 Odoo 原生 `base`、`web`，在隔离数据库 `odoo18ce_api` 独立安装；数据库未安装 `worlddepot`、`ginlong_apis`。

## 3. 验收范围与结果

| 验收项 | 实际结果 | 证据 |
|---|---|---|
| Python 编译、XML 解析 | 通过 | `py_compile` 检查 Core Python；`lxml` 解析 Core XML |
| Odoo 行为及 HTTP 自动化 | **15 个测试通过，0 failed、0 error** | `/tmp/wd_api_core_cc01_20261203_final_test.log`；执行 `venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core --stop-after-init --http-port=8098 --workers=0` |
| Execution User 必填与共享映射 | 通过：未提供时明确拒绝；多个 API User 可关联同一 `res.users` | `TestApiCoreIdentity.test_required_execution_user_and_execution_identity_audit` |
| ORM 审计与 ACL | 通过：使用关联用户创建/修改隔离 `res.partner` 测试记录，`create_uid`/`write_uid` 为 Execution User；受限用户读 Core 模型时被 ACL 拒绝 | 同上；测试事务回滚，不保留测试业务数据 |
| Execution User 停用 | 通过：已签发 Token 的认证被拒绝；HTTP Token 入口返回 401 | `test_inactive_execution_user_blocks_existing_token`、`TestApiCoreTokenHttp.test_inactive_execution_user_cannot_obtain_token_over_http` |
| JSON 配置合法性与同步 | 通过：合法配置同步 Registry 并计算指纹；保留 active/API User 授权；无效 JSON 返回配置错误且无部分更新 | `test_registry_sync_updates_protocol_fields_and_preserves_runtime_fields`、`test_invalid_json_is_reported_without_partial_registry_update`、`test_settings_reload_reports_invalid_configuration` |
| Registry 协议字段保护 | 通过：UI/RPC 修改、手工创建和删除协议元数据被拒绝；配置同步可更新协议投影 | `test_registry_protocol_metadata_is_read_only_but_runtime_fields_are_writable` |
| HTTP Token 入口 | 通过：有效凭据真实 HTTP 返回 200；错误凭据与停用 Execution User 返回 401 | 同一最终测试日志中的 `/wd_api/v1/auth/token` 请求记录 |
| 模块独立安装与依赖 | 通过：仅安装 Core 与 Odoo 原生依赖，旧客户模块未安装 | 最终数据库状态及 manifest 的 `base`、`web` 依赖 |

自动化测试使用测试 Registry fixture，不把 fixture 中的端点带入正式 `registry.json`。测试重点验证真实 ORM、ACL、审计身份、Token HTTP 入口和 Registry 同步行为；未覆盖后续业务 Handler、API Log 双身份落库和 WMS 业务对象，因为这些属于后续 CC。

## 4. 缺陷修复与历史记录

收尾复核发现 `api_event_type.py` 中重复定义 `create()`，后一个方法会遮蔽前一个协议元数据保护。已合并为单一受控创建入口，并增加手工创建 Event Type 必须拒绝的行为测试。另补充多个 API User 共用 Execution User 的断言。早期测试中测试夹具曾遇到隔离库可选 `mail` 字段及 `public` 用户 XML ID 不匹配；夹具已修正，历史失败未计入最终通过结果。

配置和执行身份修订后重新执行模块升级及完整 Core 自动化测试，最终 15 项通过。开发服务器 8099 已按 CC 收尾要求重启并核对模块版本：ORM 查询确认数据库 `odoo18ce_api` 中安装版本和代码版本均为 `18.0.1.0.5`，`worlddepot`、`ginlong_apis` 未安装；HTTP `POST /wd_api/v1/auth/token` 的无效凭据请求实际返回 401，服务健康页返回 200。服务日志位于 `/tmp/wd_api_core_cc01_8099.log`。未修改订单、WMS 或其他业务模块。

CC-01 正式关闭，下一工作包为 CC-02。此关闭不表示后续 API Core 组件、Webhook、六个标准业务 API 或完整 WMS 业务链完成。代码和文档未由本指令提交或推送 Git。
