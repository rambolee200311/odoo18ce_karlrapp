# CC-03：Idempotency、Rate Limiter、Inbound/Outbound Pipeline

## 工作包状态

| 项目 | 内容 |
|---|---|
| 状态 | **Closed** |
| 上游基线 | Project Constitution v1.1 Frozen；Implementation Plan v1.0 Frozen；Standard API & Webhook Contract v1.0 Frozen |
| 依赖 | CC-01 Core 身份、Configuration Loader、Registry；CC-02 Validator、Error、API Log |
| 所属模块 | `wd_api_integration_core` |
| 模块版本 | `18.0.1.0.10` |
| 实施记录 | [IHR-WD-CC-03](../implementation/IHR-WD-CC-03.md) |
| 自动化验收 | [ATR-WD-CC-03](../implementation/ATR-WD-CC-03.md) |
| 不在范围 | CC-04 Webhook/Outbox；业务模块及六个标准业务 API；完整人工 HVR |

## 1. Idempotency 行为契约

- 稳定幂等作用域为 `Endpoint + direction + API User + 已验证授权范围 + stable key`；业务模块可附加已验证的业务范围标识。稳定键在数据库中以摘要保存，原始业务键用于可搜索审计关联。Core 不查询业务模型来推导业务范围。
- 请求指纹使用规范化 JSON：对象键顺序、空白序列化差异及 JSON 数值表示差异不改变指纹；只有静态规则声明为无序的数组路径才排序。原始 Payload 不被修改。
- 入站 `once`：幂等占位、业务 Handler 的 ORM 写入及成功结果在同一 Odoo 业务事务内提交。已成功的同指纹请求按配置复用结果；同键不同指纹拒绝。Handler 失败时业务写入及幂等占位一起回滚，失败 API Log 通过独立事务保留，后续可安全重试。
- 入站 `repeatable`：不以稳定键阻止重复业务执行，但仍经 Pipeline、字段校验、限流和日志。
- 并发入站请求由唯一约束协调；冲突后用新数据库快照读取胜出请求，避免再次运行 Handler。业务事务失败不留下伪成功幂等记录。
- Pipeline 只把 Token 认证后与 API User 授权匹配的 scope 纳入稳定键；不要求 scope 的 Endpoint 忽略上下文中未验证的 scope 值。不同 API User 或业务授权范围的同号业务键相互隔离。
- 出站以稳定业务事件键建立持久化 `processing` 占位，先提交占位，再调用 Sender；保存固定 Payload 快照、指纹、尝试次数与结果。相同成功事件不再次发送；同键不同 Payload 被阻断；确定失败按 JSON 策略允许人工或调用方触发重试。
- 无法判断接收方是否已处理的异常统一归类 `unknown`。UNKNOWN 不自动重发；陈旧的已提交占位由定时任务转为 UNKNOWN。仅 API Core 管理员可以记录核对依据并选择允许重试或确认已处理；已确认处理的事件不会再次发送。
- 未实现客户业务唯一键或生命周期策略；业务模块负责给出正确的 stable key 和业务 Handler。

## 2. Rate Limiter 行为契约

- 配置由 `config/rate_limit_rules.json` 提供，默认每 API User、每 Endpoint 每 1 秒最多 10 次；可按 Endpoint 覆盖，计数窗口默认保留 2 天。
- 计数持久化在 Core 自有 `wd.api.core.rate.counter`。单条数据库原子 Upsert 在独立游标/事务中递增，所有 Odoo Worker 共享窗口，不依赖进程内存。
- 限额拒绝返回统一 `RATE01`；计数存储失败为 `RATE02`；配置非法为 `RATE03`。这些错误不会被混为限流拒绝。
- 入站在字段校验和业务 Handler 前占用计数，拒绝或业务失败不退还已使用名额。出站 Pipeline 在 Sender 前可使用相同身份和 Endpoint 限流；不配置 API User 时不占用身份级窗口。
- 计数是运行控制数据，不是审计记录；定时清理按配置通过 ORM 删除过期窗口。
- UNKNOWN stale-claim 与 Rate Counter cleanup 两个系统 Cron 以 Odoo root 执行；普通管理员没有 Core 抽象服务模型写权限，升级迁移会修正既有 Cron 用户。

## 3. 双向 Pipeline 职责和顺序

### Inbound

`已认证上下文/Endpoint/Scope 再核验 → Rate Limiter → Required/Type Validator → Idempotency → Execution User Handler → 响应 Required/Type Validator → API Log`

Core 负责身份及 Endpoint 授权复核、公共组件编排、错误映射和日志；业务模块负责具体业务对象/授权范围关系、业务键与 Handler。Handler 通过关联 Execution User 的 ORM Environment 执行，Core 不访问 Master Data/WMS 自定义模型。

业务异常退出时，业务与幂等成功状态回滚；失败日志使用独立数据库事务提交，保留请求关联、API User、Execution User、Endpoint、业务键、错误码及诊断。

### Outbound

`已生成业务快照 → Response Required/Type Validator → Rate Limiter（适用时）→ Idempotency 占位 → Sender 实际调用 → 结果分类/持久化 → API Log`

Core 负责稳定事件协调、发送占位、UNKNOWN 安全处理及统一审计；业务模块/后续投递组件提供 Payload 与 Sender。CC-03 验证真实 Pipeline 调用及 Sender 调用次数，不包含 CC-04 的 Webhook/Outbox、订阅、队列、HTTP 投递 UI 或业务触发。

## 4. 错误、管理及审计

- 错误码由 CC-02 `config/errors.json` 统一管理：幂等 `IDM01/IDM02/IDM03`，限流 `RATE01/RATE02/RATE03`，配置/系统/授权错误继续使用既有错误目录。
- Idempotency 与 Rate Counter 管理视图供授权管理员查询；审计记录不可通过 UI/RPC 修改或删除。服务端使用受控私有入口维护执行状态。
- API Log 继续同时支持 API User、Execution User；未识别身份可空。CC-03 将动作、事件、稳定业务键、处理结果和尝试信息写入既有 API Log，不另建日志模型。

## 5. 验收结果摘要

- CC-03 初始新增 15 项行为测试；关闭前补充 3 项幂等身份/授权范围行为测试。补充运行日志 `/tmp/wd_api_core_cc03_scope_run2.log` 以 18 项定向测试 0 failed、0 error 通过，覆盖不同 API User/项目 scope 独立执行、同身份同 scope 防重、未授权 scope 丢弃及既有业务事务回滚/独立错误日志。
- `wd_api_integration_core` 全量自动化与 HTTP 回归共 42 项通过，0 failed、0 error。执行日志和逐项证据见 ATR。
- 本地 Odoo 8099 重启后完成 XML-RPC 即时模块升级；ORM 复核 `odoo18ce_api` 已安装版本、代码版本均为 `18.0.1.0.10`，两个系统 Cron 的执行用户为 `base.user_root`。`worlddepot`、`ginlong_apis` 未安装。
- 自动化夹具由测试类以唯一前缀建立并在 teardown 清理；ORM 复核 `CC03_TEST_` 前缀下的幂等记录、API Log 和 Partner 均为 0。
- 不代表已交付真实业务 HTTP Endpoint、Webhook/Outbox 或业务 Handler；这些由后续工作包实现。

## 6. 关闭记录

项目负责人复核稳定键身份/范围维度及失败事务证据后，批准关闭 CC-03。当前隔离开发数据库在作用域修正前幂等记录为 0，因此本次稳定键摘要变更不需要迁移或改写历史记录。下一工作包为 CC-04 Webhook Service、Outbox、投递及异常管理。
