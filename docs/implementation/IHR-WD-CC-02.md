# IHR-WD-CC-02：Required/Type Validator、Error 与 API Log

## 文档信息

| 项目 | 内容 |
|---|---|
| CC | CC-02：Required Validator、Type Validator、Error、API Log |
| 日期 | 2026-12-03 |
| 状态 | Closed（项目负责人 Human Review 批准，2026-12-03） |
| 模块/版本 | `wd_api_integration_core` / `18.0.1.0.6` |
| 数据库 | 隔离开发数据库 `odoo18ce_api` |
| 上游基线 | Project Constitution v1.1 Frozen、Implementation Plan v1.0 Frozen、Standard API & Webhook Contract v1.0 Frozen |
| 验证报告 | [ATR-WD-CC-02](./ATR-WD-CC-02.md) |

## 1. 实施范围与结果

本次仅实施 CC-02 授权的字段校验、统一错误及 API 审计日志；不重开 CC-01，不实现幂等、限流、业务 Pipeline、Webhook/Outbox 或 WMS 订单功能。

### Required / Type Validator

- 新增 `config/field_rules.json`，作为当前已配置 Endpoint 的字段结构规则；统一由 CC-01 的 Configuration Loader 读取和校验，不由各校验组件自行解析文件。
- 实现独立 Required 与 Type 服务入口。Required 一次收集缺失、null、空字符串及必填空白文本；合法 `0`、`false` 不视为缺失。Type 根据 JSON Schema 规则严格校验值，不做转换、补默认值或改写 Payload。
- 支持嵌套对象、数组及多层数组中的字段路径；支持字符串长度、日期/时间格式、decimal precision/scale、枚举和数组最小项数等配置约束。
- JSON 配置结构错误失败关闭；字段规则配置异常映射统一 `CFG01`。Required/Type 错误保留完整字段路径及诊断信息。

### Error

- 新增 `config/errors.json`，集中维护 code、category、安全消息模板和 HTTP 状态。
- 新增统一 Error 服务与 `ApiCoreError`。公开结构只输出错误码、类别和安全消息，不包含内部诊断或异常堆栈；完整安全化诊断留给 API Log。
- Validator 配置问题使用 `CFG01`；未预期运行异常使用 `SYS01`。不在 Controller 复制校验错误消息模板。

### API Log

- 新增 Core 自有只读审计模型 `wd.api.core.api.log`，可记录请求关联、方向、Endpoint、业务关联、HTTP 信息、结果、耗时、请求/响应 Payload、错误码/消息/诊断。
- 日志同时记录 `api_user_id` 与 `execution_user_id`；两者字段均可为空。Token 成功后记录已识别的 API User 和对应 Execution User；认证失败、未识别身份、请求字段拒绝或系统异常时不通过未验证凭据推测身份。
- 请求/响应 JSON 递归遮蔽 API Key、Secret、Token、Password、Authorization 等敏感字段；日志不截断 Payload 或完整诊断。管理员通过列表、搜索和详情只读查看；记录不可编辑或删除。
- 将日志创建入口设为服务端私有 `_record_exchange`，避免普通 Odoo RPC 用户调用公开写入方法伪造审计记录。
- Token 获取真实 HTTP 路由接入 Required/Type、Error 和 API Log，覆盖成功、认证失败、必填字段失败、Execution User 不可用及未预期异常。

## 2. 变更文件

- 新增 `mymodules/wd_api_integration_core/config/field_rules.json`、`config/errors.json`。
- 新增 `mymodules/wd_api_integration_core/validators.py`、`errors.py`、`models/api_error.py`、`models/api_log.py`。
- 修改 Configuration Loader、Token Controller、模型导入、API Log 只读 ACL/菜单/列表/搜索/详情视图及模块 Manifest。
- 新增 `tests/fixtures/field_rules.json`、`tests/test_validation_error_log.py`，并扩展 `tests/test_api_core_http.py`。
- Manifest 版本为 `18.0.1.0.6`。CC-01 用户、Token、Endpoint/Event Registry 业务规则未重开；其既有回归测试在本次模块全量测试中继续执行。

## 3. 数据及模块边界

- 所有 Odoo ORM/HTTP 测试在 `odoo18ce_api` 隔离库内运行；未访问生产或锦浪服务。
- 通过 ORM 核对 `wd_api_integration_core` 安装状态为 `installed`，安装版本与代码版本均为 `18.0.1.0.6`。
- 隔离库中的 `worlddepot`、`ginlong_apis` 状态均为 `uninstalled`；Core 仍仅依赖 Odoo 原生 `base`、`web`。
- 为执行运行服务上的原生 XML-RPC 模块升级，临时创建的一次性管理员用户已通过 ORM 删除，临时凭据文件已删除；未修改既有用户密码。

## 4. 偏差与遗留

- 无 CC-02 范围内未实现项。
- 本次只对 Token 获取入口进行真实 HTTP 集成验证；其他标准 API 将在后续业务工作包接入同一 Validator/Error/Log 服务时验证。
- 未开展完整人工 HVR，符合本 CC 范围。
- CC-01 与 CC-02 均保持 Closed。项目负责人已审阅 CC-02 的 ATR/IHR 并批准正式关闭；本次状态更新不改变实际测试记录。
- 后续 CC-03 负责 Idempotency、Rate Limiter 及双向 Pipeline，本报告不预先声称这些能力已实现。
