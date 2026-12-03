# CC-04：Webhook Service、Outbox、Delivery 与最小 Dashboard

## 工作包信息

| 项目 | 内容 |
|---|---|
| 状态 | **Closed** |
| 冻结基线 | Project Constitution v1.1 Frozen；Implementation Plan v1.0 Frozen；Standard API & Webhook Contract v1.0 Frozen |
| 所属模块 | `wd_api_integration_core` |
| 依赖 | CC-01 Configuration/Identity/Registry；CC-02 Validator/Error/Log；CC-03 Idempotency/Rate Limiter/Pipeline |
| 范围 | Event Type、Subscription、Event、Delivery/Outbox、HTTP Sender、异常分类、UNKNOWN 核对、最小 Dashboard |
| 明确排除 | 完整 API Integration Workbench、WMS 业务事件触发、客户 Payload Adapter、业务模块模型及真实客户联调 |

## 1. 公共行为

- 六个协议 Event Type 由 `config/registry.json` 唯一声明并同步为只读 Registry：`inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed`。
- 业务模块在其业务操作当前 ORM 事务中调用 Core Publisher。业务事实、不可变 Event 和匹配到的 Delivery 在同一事务写入；Publisher 不提交事务、不发送 HTTP。事务提交后，后台 Delivery Cron 才能通过独立数据库事务看到并投递记录。
- Event 保存发生时的业务身份、授权范围、Event Type、稳定 Event Key、业务关联与规范化 Payload 快照。Delivery 对每个匹配订阅单独生成，固定 Endpoint、API User/Execution User、scope、模式、URL、认证参数引用、超时及 Payload；后续订阅修改不会改写历史 Delivery，不会补投已发布的历史 Event。
- 没有匹配的 Subscription 时只保存 Event，不产生 Delivery，也不发送网络请求。Core 不读取 Master Data/WMS 自定义模型；事件业务对象及其 Scope 关系由发布业务模块先行验证。
- Subscription Scope 必须是事件已确认 Scope 的子集；有范围的 Event 不匹配无 Scope 的全局 Subscription，避免意外跨范围广播。无范围 Event 仅匹配无范围 Subscription。
- Automatic 仅自动发送首次 Pending Delivery。HTTP 明确失败可人工重试；Cron 不重试 Failed。UNKNOWN、Processing 和 Succeeded 均不得自动发送。UNKNOWN 必须先由管理员记录外部核对理由并选择“已确认处理”或“远端确认未处理、允许人工重试”。
- 真实 HTTP 请求统一经 CC-03 Outbound Pipeline，保留 Validator、限流、稳定事件占位、API Log 和并发防重。每次实际 HTTP 发送形成独立 API Log；请求 Header 凭据从受保护的 `ir.config_parameter` 读取，值不写入 Event、Delivery 或日志。

## 2. 异常分类

| 结果 | 例子 | Delivery | 自动处理 |
|---|---|---|---|
| 成功 | HTTP 2xx | `succeeded` | 终止，不重复发送 |
| 明确失败 | HTTP 3xx/4xx、连接建立阶段 ConnectTimeout | `failed` | 不自动重试；管理员可人工重试 |
| 结果未知 | HTTP 5xx、读取超时、连接建立后通用网络异常、进程中断 | `unknown` | 禁止自动重发，管理员先核对 |
| 未发送/配置拒绝 | Endpoint、API User、Execution User 停用或未授权；限流/校验拒绝 | `blocked` | 修正配置后人工重试 |

稳定 Outbound 幂等占位提交后才调用真实 HTTP；Delivery 发送占位也在独立事务提交。陈旧发送占位仅被归为 UNKNOWN 或按已提交幂等结果恢复，不自动再次发送。

## 3. 管理界面

在 `API Integration Core → Webhooks` 下提供 Dashboard、Subscriptions、Events、Deliveries。
管理员可以维护未来订阅并只读查看事件、固定报文、投递状态和完整诊断；Event/Delivery 不允许普通 UI/RPC 修改、删除。Delivery 上只有 Pending/Failed/Blocked 提供 Send/Retry；UNKNOWN 仅提供核对向导。
Dashboard 只统计 Pending、Processing、Succeeded、Failed、Unknown、Blocked 数量，不建设监控/编排工作台。

## 4. 验收契约

自动化和组件集成测试须通过真实 ORM Publisher/Subscription/Delivery 入口及本地 HTTP Server，至少断言：

- 业务记录、Event 和 Delivery 在一事务提交或回滚；未提交 Outbox 不得触发 HTTP。
- 六个 Event Type 进入 Registry；无订阅不发送、不回补；Scope 过滤有效。
- Automatic/Manual 模式正确；Payload/URL 配置变更不重写已创建 Delivery 快照。
- 2xx 成功；4xx 明确失败且只有人工触发重试；ConnectTimeout 明确失败；读取超时/5xx UNKNOWN 且不自动重发。
- 相同稳定 Event Key 不产生第二个 Event/Delivery；不同 Payload 不覆盖快照。
- 并发点击/Worker 对同一稳定 Delivery 只发一次 HTTP；UNKNOWN 决定一次性记录并控制后续重试。
- API Log 请求数、Payload、HTTP 状态、API User/Execution User 与 Delivery 最终状态相符，且不泄露 Header 凭据。
- 测试后清除本 CC 前缀的 API Log、幂等、Event、Delivery、Subscription、用户、Scope、Partner 和配置，不触碰其他模块数据。

## 5. 实施与验收结果

- `tests/test_webhook_outbox.py` 的 12 个行为测试全部通过，覆盖同事务提交/回滚、真实本地 HTTP 投递、固定 Payload/URL、Manual/Automatic、明确失败重试、连接超时、HTTP 5xx、读取超时与陈旧 Processing 的 UNKNOWN、并发防重、授权及 Dashboard。
- Core 全量回归 57 项通过，0 failed、0 error；日志见 `/tmp/wd_api_core_cc04_full_final3.log`。定向日志见 `/tmp/wd_api_core_cc04_target_final6.log`。
- 模块 `18.0.1.0.12` 已在本地 8099 升级并通过 ORM 复核；运行服务 `/web/login` 返回 HTTP 200。
- 详细断言映射、实际命令、日志位置和运行边界见 [ATR-WD-CC-04](../implementation/ATR-WD-CC-04.md) 及 [IHR-WD-CC-04](../implementation/IHR-WD-CC-04.md)。未访问真实外部系统，不代表业务模块已接入事件发布。

## 6. 变更边界

本 CC 只交付 API Core 通用投递能力；业务事实由未来业务模块产生，客户协议 Handler/Payload 由对应集成模块订阅。无真实客户订阅时，标准 Event Registry 可独立运行与验证，不要求安装其他自定义模块。
