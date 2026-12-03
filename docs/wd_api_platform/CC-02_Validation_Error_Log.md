# CC-02：Required/Type Validator、Error 与 API Log 实施契约

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed（项目负责人 Human Review 批准，2026-12-03） |
| 上游基线 | Project Constitution v1.1 Frozen；Implementation Plan v1.0 Frozen；Standard API & Webhook Contract v1.0 Frozen |
| 依赖 | CC-01 `wd_api_integration_core 18.0.1.0.5` |
| 所属模块 | `wd_api_integration_core` |
| 范围 | Required Validator、Type Validator、Error、API Log 及必要管理视图/ACL |
| 不在范围 | Rate Limiter、Idempotency、双向业务 Pipeline、Webhook/Outbox、WMS 订单或业务接口 |

## 1. Required / Type Validator

- 静态 JSON 是字段协议规则的唯一来源；使用 CC-01 Configuration Loader 的统一读取入口，不由 Validator 各自读文件。
- 每个 Endpoint 的 `request` 和 `response` 可声明 object、嵌套 properties 与 array items。配置在使用前校验版本、结构、类型和规则值；非法配置失败关闭。
- Required 独立遍历并一次收集所有缺失/null/规则规定为空的必填路径。必填 `null` 无论 `nullable` 如何都失败；合法 `0`、`false`、空数组/对象按字段规则处理，不用 truthiness 判断。
- 非必填字段缺失不报 Required 错误。`null`、空字符串按 `nullable`、`allow_empty` 字段规则处理；配置允许的空值不进入 Type 校验。
- Type 独立严格验证 JSON 类型及配置格式；不转换、不补默认值、不修改输入；数字类型排除 bool，十进制需有限且符合 precision/scale，DateTime 使用配置的严格格式。
- 支持完整嵌套错误路径，一次收集同轮可发现的错误。Pipeline 顺序为 Required 通过后再 Type；组件可独立调用。

## 2. Error

- 错误码、类别、默认安全消息及默认 HTTP 状态由 Core `config/errors.json` 唯一管理。
- 统一错误对象携带 code/category/public message/HTTP status/内部 diagnostic；客户端响应不包含堆栈、Secret、Token 或内部诊断。
- Required/Type 错误保留字段路径清单；业务模块可传入安全业务原因，Core 不引入客户专属业务规则。
- JSON 错误配置非法或缺少引用错误码时，明确失败；不得退回静默的散落硬编码文本。

## 3. API Log

- 建立 Core 自有、只读审计模型，记录 direction、Endpoint snapshot、请求关联 ID、HTTP method/path/status、处理结果、耗时、请求/响应 Payload、错误码/安全消息/完整诊断、业务键及可选业务对象身份。
- `api_user_id` 与 `execution_user_id` 同时记录且均允许为空。有效认证后记录对应两种身份；Token/认证失败或无法识别调用方时允许为空，不伪造用户身份。
- 日志服务只允许受控服务上下文创建记录；管理员只读查询，不能经 UI/RPC 修改或删除审计日志。
- 请求/响应记录必须递归遮蔽 Secret、Token、Password、Authorization 等敏感字段；不记录认证 Header 明文。日志内容不因接口消息长度规则被截断。
- Token 获取入口接入真实 API Log 路径，验证成功、无效凭据、非法请求及系统异常均有对应日志；认证失败的双身份字段为空。

## 4. 验收测试契约

1. Required：缺失/null/空字符串、合法 0/false、嵌套 object/array、多错误全收集、完整路径、输入不变。
2. Type：string/integer/decimal/boolean/DateTime/object/array；bool 不得冒充数值；非法日期/数字拒绝；nullable 与 allow_empty 遵照配置；输入不变。
3. 配置：唯一 JSON Loader 读取并校验 Validator/Error 配置；非法 JSON/schema/未知类型/重复标识明确失败且不产生部分运行配置。
4. Error：错误码/类别/状态来自静态 JSON；公开响应不含诊断或堆栈；日志保留完整安全诊断。
5. API Log：真实 Token HTTP 成功及认证失败均记录；认证成功记录 API User 与 Execution User；未识别身份字段为空；保存请求/响应、错误与耗时；敏感值被遮蔽；管理员只读。
6. 隔离：使用 `odoo18ce_api` 和事务内测试对象，不安装或调用旧客户模块，不产生持久测试业务数据。

不要求完整人工 HVR；不实施后续 CC 功能。

## 5. 实施结果

- `config/field_rules.json` 与 `config/errors.json` 是字段协议和错误语义的静态来源，均由 CC-01 Configuration Loader 统一读取及校验；Field Rule Schema 支持嵌套 object/array、字符串长度、日期格式、枚举、decimal precision/scale 和数组最小项数。
- Required 与 Type 为独立调用入口；Required 收集缺失、null、空串及必填空白文本的完整路径，Type 严格校验 JSON 类型/格式，二者均不转换或修改 Payload。嵌套数组可递归检查。
- 错误目录驱动 `ApiCoreError` 的 code/category/public message/HTTP status；诊断信息独立保留，Validator 配置异常映射 `CFG01`，未知运行异常由 HTTP Token 入口映射 `SYS01`。
- API Log 模型 `wd.api.core.api.log` 同时保存可空 `api_user_id` 和 `execution_user_id`；Token 成功请求写入两者，未认证、未识别、必填拒绝及系统错误请求允许两者为空。Payload 与诊断不按接口消息长度截断，敏感凭据递归遮蔽。写入入口为服务端私有 `_record_exchange`；界面/API ACL 只读。
- Token 获取 HTTP 路由接入 Required/Type、统一 Error 和 API Log；覆盖成功、认证拒绝、必填错误和未预期异常。
- 实施文件：`mymodules/wd_api_integration_core/config/field_rules.json`、`config/errors.json`、`validators.py`、`errors.py`、`models/api_configuration.py`、`models/api_error.py`、`models/api_log.py`、`controllers/token.py`、相关视图/ACL、测试及 Manifest 版本 `18.0.1.0.6`。
- 验证记录：[ATR-WD-CC-02](../implementation/ATR-WD-CC-02.md)；实施记录：[IHR-WD-CC-02](../implementation/IHR-WD-CC-02.md)。

项目负责人已审阅 ATR/IHR 并批准正式关闭 CC-02。关闭仅确认本工作包交付完成，不改变原测试结果或范围：CC-01/02 保持 Closed；Idempotency、Rate Limiter、双向 Pipeline 由 CC-03 实施，Webhook/Outbox 留给 CC-04，WMS 业务功能留给后续工作包。
