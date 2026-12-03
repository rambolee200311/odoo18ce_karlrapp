# IHR-WD-CC-03：Idempotency、Rate Limiter 与双向 Pipeline

## 文档信息

| 项目 | 内容 |
|---|---|
| CC | CC-03：Idempotency、Rate Limiter、Inbound/Outbound Pipeline |
| 日期 | 2026-12-03 |
| 状态 | Closed；直接进入 CC-04 |
| 模块/版本 | `wd_api_integration_core` / `18.0.1.0.10` |
| 数据库 | 隔离开发数据库 `odoo18ce_api` |
| 上游基线 | Project Constitution v1.1 Frozen、Implementation Plan v1.0 Frozen、Standard API & Webhook Contract v1.0 Frozen |
| ATR | [ATR-WD-CC-03](./ATR-WD-CC-03.md) |

## 1. 实施摘要

本 CC 复用 CC-01 Configuration、API User/Execution User、Endpoint/Scope 授权，及 CC-02 Validator、Error 和只读 API Log；实现 Core 自有幂等记录、Rate Counter、双向 Pipeline。没有依赖、继承、查询或调用 `worlddepot`、`ginlong_apis` 或其他旧客户模块；manifest 仍仅依赖 Odoo 原生 `base`、`web`。

### Idempotency

- 增加 JSON 静态配置 `config/idempotency_rules.json`，定义入站 `once/repeatable`、重复结果策略、出站固定事件策略、失败重试及 UNKNOWN 人工处理规则。配置由 CC-01 Loader 读取。
- Core 自有 `wd.api.core.idempotency.record` 以 `Endpoint + direction + stable key digest` 保证唯一；记录业务键、动作、身份、指纹、固定请求快照、结果、尝试次数、执行状态及 UNKNOWN 人工核对信息。审计记录只读；服务通过私有上下文维护状态。
- 入站占位、Handler ORM 副作用和成功结果处于同一业务事务。失败时全部回滚，Pipeline 在独立事务追加失败日志；并发唯一键冲突读取提交胜者，不重复运行 Handler。
- 出站先提交稳定事件占位，再调用 Sender，并写回状态。确定失败可按静态策略重试；未知异常保守进入 UNKNOWN，定时任务不自动重发；管理员可记录依据并选择一次人工重试或确认已处理。
- Payload 指纹使用稳定规范化 JSON，不改变原始 Payload；配置指定的无序数组路径不受数组排列影响。

### Rate Limiter

- 增加 Core 自有 `wd.api.core.rate.counter`、`config/rate_limit_rules.json`、计数维护 ACL 及过期窗口 Cron。
- 默认每 API User/Endpoint 每秒 10 次；允许 JSON 按 Endpoint 覆盖阈值和窗口，默认计数保留 2 天。
- 通过 PostgreSQL 原子 Upsert 在独立事务共享窗口计数，避免各 Odoo Worker 的进程内计数不一致；限流计数不随业务 Handler 失败回滚。
- 对外错误区分 `RATE01` 超限、`RATE02` 存储故障及 `RATE03` 配置错误。

### Inbound / Outbound Pipeline

- Inbound 顺序：认证上下文/Endpoint/Scope 复核 → 限流 → Required/Type → 幂等 → Execution User Handler → 响应校验 → API Log。
- Outbound 顺序：固定业务快照 → Response Required/Type → 适用的限流 → 持久化发送占位 → Sender → 结果写回 → API Log。
- Core 负责通用处理顺序和审计；业务模块未来提供业务授权关系校验、stable key、Payload 和 Handler/Sender。Core 不接触 Master Data/WMS 自定义模型。
- 失败日志在业务/幂等事务回滚后通过独立事务持久化。两向均复用 CC-02 API Log 的 API User 和 Execution User 字段。

## 2. 主要变更文件

- 修改 `mymodules/wd_api_integration_core/__manifest__.py`：版本 `18.0.1.0.10`，注册幂等/限流定时任务。
- 新增 `models/api_idempotency.py`、`models/api_rate_limit.py`、`models/api_pipeline.py`、`models/api_utils.py`；修改 `models/api_log.py`、`models/api_configuration.py` 和模型导入。
- 新增 `config/idempotency_rules.json`、`config/rate_limit_rules.json`、`data/rate_limit_cron.xml`。
- 更新 Core 菜单、列表/详情/搜索视图及 `security/ir.model.access.csv`，提供受控的幂等记录和 Rate Counter 查看能力。
- 新增 `tests/test_idempotency_rate_pipeline.py` 及 CC-03 隔离配置夹具，原 CC-01/02 测试保留。
- 新增 `migrations/18.0.1.0.10/post-migrate.py`，通过 ORM 将现存 UNKNOWN 清理与 Rate Counter 清理 Cron 的执行用户更新为 `base.user_root`，避免普通管理员因没有 Core 服务模型写权限而导致定时任务失败。
- 新增工作包契约 [CC-03_Idempotency_Rate_Limiter_Pipeline.md](../wd_api_platform/CC-03_Idempotency_Rate_Limiter_Pipeline.md) 和 [ATR-WD-CC-03](./ATR-WD-CC-03.md)。

## 3. 验证及测试数据

- 所有 CC-03 自动化测试在 `odoo18ce_api` 运行，最终模块与 HTTP 回归共 42 项，0 failed、0 error；CC-03 本身 15 项通过。
- 隔离验证了请求事务、独立审计事务、两个事务并发幂等、跨独立数据库连接共享限流、Outbound Sender 次数、UNKNOWN 不自动重发及人工处理结果。
- `py_compile` 全模块 Python 成功；全部模块 XML 通过解析；全部模块 JSON 配置通过解析。
- 测试夹具使用动态前缀，`tearDownClass` 清理本次创建的 API User、Endpoint、Partner、幂等记录和日志。测试后用 ORM 核实 `CC03_TEST_` 前缀幂等记录/API Log/Partner 均为 0。
- 本地 8099 重启后通过 XML-RPC 执行 `button_immediate_upgrade`。ORM 复核隔离库中 Core 状态为 `installed`，安装版本和最新版本均为 `18.0.1.0.10`；两个技术 Cron 的执行用户为 `base.user_root`；旧模块 `worlddepot` 和 `ginlong_apis` 未安装。在线升级用的一次性管理员及凭据文件已删除。
- 初次在线升级因旧进程仍持有旧 Python Registry，拒绝引用新增 API Log `action` 字段的视图；重启后升级成功。随后运行日志发现普通管理员执行抽象服务 Cron 时遭 ACL 拒绝；新增 `.10` ORM 迁移并通过真实 Cron 入口测试修正。首轮自动化还发现出站阻断结果缺少 `sent` 字段及测试业务键前缀错误；均已修复并重跑全套通过。详见 ATR。

## 4. 约束及遗留边界

- CC-03 没有实现 CC-04 Webhook Service、Outbox、Subscription 驱动、投递队列或异常管理界面。
- 本 CC 的 Outbound Pipeline 调用可观察 Sender 并验证发送次数/状态；真实 HTTP 客户端及 Webhook HTTP 交付留给 CC-04 及业务工作包。
- 限流并发测试使用独立数据库连接/事务；未启动多个独立 Odoo HTTP Worker 进程，报告按此边界描述，不声称已完成多进程 HTTP E2E。
- 本 CC 未定义客户专属订单键、业务对象生命周期或 WMS Handler；这些由依赖它的业务工作包提供。
- 未访问真实外部系统，未执行完整人工 HVR。

## 5. 当前进度

- CC-01、CC-02：按项目负责人批准正式 Closed。
- CC-03：经补充稳定键作用域证据后正式 Closed。
- CC-04：Webhook Service、Outbox、Delivery 与最小 Dashboard 已完成并关闭；详见 [IHR-WD-CC-04](./IHR-WD-CC-04.md)。
- 下一工作包为 CC-05：`wd_master_data` 主数据管理。

## 6. 关闭前复核与关闭决定

复核发现旧 stable key 未包含 API User 和 scope。已最小修正为 Endpoint、方向、API User、已验证授权范围、调用方业务范围及稳定键的规范化摘要，并以定向行为测试验证身份与范围隔离。隔离开发库在修正前没有幂等记录，无历史摘要迁移需要。

同次定向运行中，`test_inbound_business_exception_rolls_back_record_and_persists_independent_log` 通过：业务 ORM 记录及幂等占位随业务 savepoint 回滚，失败 API Log 在独立游标提交，使用相同稳定键再次调用可执行并成功。入站路径不向外发送网络请求，因此没有需要持久化的 UNKNOWN 网络结果；未提交事务进程中断由数据库回滚，已提交成功则按幂等策略处理后续重试。出站 UNKNOWN 与确定失败/人工重试仍由 CC-03 原测试覆盖。

附加测试日志 `/tmp/wd_api_core_cc03_scope_run2.log`：18 项幂等/限流/Pipeline 定向测试，`0 failed, 0 error(s)`。项目负责人批准关闭 CC-03，Core 进入 CC-04。

关闭复核再次确认 stable key 以 Endpoint、方向、API User、已验证业务范围和稳定业务键作为隔离维度；业务异常时幂等占位随业务事务回滚，独立 API Log 保留失败详情。新增身份/范围断言及事务失败重试断言均通过，未发现需要进一步修改 CC-03 的问题。
