# ATR-WD-CC-03：Idempotency、Rate Limiter 与双向 Pipeline

## 1. 执行信息

| 项目 | 内容 |
|---|---|
| 日期 | 2026-12-03 |
| 数据库 | `odoo18ce_api`（隔离开发数据库） |
| 模块 | `wd_api_integration_core 18.0.1.0.10` |
| 最终自动化日志 | `/tmp/wd_api_core_cc03_run6.log` |
| 8099 重启/在线升级日志 | `/tmp/wd_api_core_cc03_8099_final.log` |
| 最终结果 | **42 tests，0 failed，0 error** |
| CC-03 新增行为测试 | **15 tests，全部通过** |
| 关闭前定向复核 | stable key 身份/业务范围覆盖及失败事务证据通过；CC-03 Closed |
| 人工 HVR | N/A；未执行完整业务 HVR |
| 真实外部 API | 未调用；Outbound 使用断言 Sender，Webhook/Outbox 留待 CC-04 |

## 2. 实际验证命令

全模块 Python、XML、JSON 静态验证：

```text
venv/bin/python - <<'PY'
import json, py_compile
from pathlib import Path
from lxml import etree
root = Path('mymodules/wd_api_integration_core')
for path in root.rglob('*.py'):
    if '__pycache__' not in path.parts:
        py_compile.compile(str(path), doraise=True)
for path in root.rglob('*.xml'):
    etree.parse(str(path))
for path in root.rglob('*.json'):
    json.loads(path.read_text(encoding='utf-8'))
PY
```

隔离数据库模块升级及全量 Core 回归：

```text
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc03_run6.log --log-level=info
```

最终日志包含：`0 failed, 0 error(s) of 42 tests when loading database 'odoo18ce_api'`。其中模块加载阶段 38 项（CC-01 13、CC-02 10、CC-03 15），post-test HTTP 阶段 4 项。Odoo 测试统计器报告 50 次调用计数，包含测试阶段重复统计；以最终结果行 42 项为验收总数。

## 3. CC-03 测试契约与证据

| 测试 | 实际行为及业务断言 | 结果 |
|---|---|---|
| `test_configuration_loader_validates_component_rules_and_fingerprint_normalization` | 使用 CC-01 Loader 读幂等/限流配置；对象键和数值序列化稳定；只对配置声明的无序数组排序；比较前后原 Payload 未改 | PASS |
| `test_inbound_pipeline_executes_once_replays_result_and_uses_execution_user` | 通过 Inbound Pipeline 执行 ORM Handler；同键重试不重复建 Partner；响应复用且 `create_uid`/日志执行身份为关联 Execution User | PASS |
| `test_inbound_business_exception_rolls_back_record_and_persists_independent_log` | Handler 先建 Partner 再抛业务错误；断言 Partner 和幂等占位均回滚、失败 API Log 独立提交；同键修正重试成功且仅有一条业务记录 | PASS |
| `test_required_and_type_errors_stop_handler_and_commit_audit_log` | Required/Type 错误在 Handler 前阻断；无业务记录，错误码和完整诊断进入独立提交日志 | PASS |
| `test_repeatable_inbound_executes_identical_payload_each_time` | 配置为 repeatable 时相同键/相同 Payload 两次实际执行 Handler 两次，不由 Core 重复拦截 | PASS |
| `test_inbound_concurrent_requests_create_one_partner_and_one_idempotency_result` | 两个独立数据库事务并发使用同一稳定键；验证只有一个 Handler 副作用、一个成功幂等结果，另一请求读取胜出结果 | PASS |
| `test_shared_rate_limit_is_atomic_across_worker_transactions` | 多个线程各自使用独立 PostgreSQL 连接/事务并发争抢共享计数；只有配置限额内调用放行，计数无丢失更新 | PASS |
| `test_pipeline_limit_rejects_before_handler_and_business_write` | 通过真实 Pipeline 顺序发送超限请求；断言超限返回 429/RATE01、Handler 未运行且 Partner 未创建；Rate Counter 仍保留请求计数 | PASS |
| `test_rate_counter_retention_cleanup_uses_static_configuration` | 通过真实 `ir.cron.method_direct_trigger()` 调用 Rate Counter 清理 Cron；按静态 `retention_days` 清除过期计数，不清除审计记录，Cron 以 root 运行 | PASS |
| `test_outbound_pipeline_claims_before_send_and_skips_duplicate_success` | Pipeline 通过稳定事件占位调用 Sender；相同规范化 Payload 重复触发不再发送，字段顺序变化不影响指纹，Payload 变化被阻断；核对发送次数、幂等状态与 API Log | PASS |
| `test_outbound_known_failure_retries_but_unknown_waits_for_manual_resolution` | 确定远端失败可重试；UNKNOWN 自动阻断；管理员记录核对依据后显式允许一次重试；核对状态、尝试次数及审计事件 | PASS |
| `test_stale_outbound_claim_becomes_unknown_without_automatic_send` | 通过真实 `ir.cron.method_direct_trigger()` 调用 stale-claim Cron；过期发送占位转为 UNKNOWN 并追加 API Log，不调用 Sender，Cron 以 root 运行 | PASS |
| `test_unknown_confirmed_by_operator_never_sends_again` | 管理员核对并确认接收方已处理后，相同事件不再调用 Sender；保存确认人、时间和理由日志 | PASS |
| `test_outbound_concurrent_workers_send_same_event_once` | 两个独立事务同时抢占同一出站事件；断言 Sender 实际调用一次、单条成功协调记录、一次尝试 | PASS |
| `test_audit_and_idempotency_records_are_read_only_to_administrators` | 管理员可读，普通 UI/RPC 写改或删除幂等/审计记录被 ACL/服务保护拒绝 | PASS |

## 4. 既有组件回归

- CC-01 身份、Token、Endpoint/Scope 和 Registry 的 13 项测试通过。
- CC-02 Required/Type、Error、API Log 的 10 项测试通过。
- 原有 Token HTTP post-test 4 项继续通过，真实调用本地 `/wd_api/v1/auth/token` 路由，覆盖有效/无效凭据、停用 Execution User、必填失败及系统异常安全响应。
- CC-03 不增加新的对外业务 HTTP 路由；出站 HTTP transport、Webhook 与 Outbox 不在本 CC。

## 5. 运行服务及 ORM 复核

- 本地 Odoo 8099 的 `/web/login` 返回 HTTP 200。
- 通过短期管理员在运行服务上调用 XML-RPC `button_immediate_upgrade` 成功，返回 `ir.actions.act_url`；随后用 Odoo ORM 复核模块状态 `installed`，`installed_version=latest_version=18.0.1.0.10`。
- 在线升级曾先后遇到旧 Python Registry 未载入 API Log `action` 字段，以及旧 Cron `noupdate` 执行用户不变导致的 ACL 错误。重启并应用 `.10` ORM 迁移后升级成功；ORM 确认两个 Cron 均由 `base.user_root` 执行。服务日志 `/tmp/wd_api_core_cc03_8099_final.log` 显示模块升级正常；随后真实 Cron 入口测试通过。
- 一次性升级管理员及临时凭据文件在验证后删除。
- ORM 复核旧模块 `worlddepot`、`ginlong_apis` 均未安装；`CC03_TEST_` 前缀下幂等记录、API Log、Partner 均为 0。

## 6. 执行中的预期日志

- 入站并发测试中，两个事务竞争唯一键时 PostgreSQL 唯一约束记录一次冲突；服务捕获并读取胜出记录。测试断言无重复 Handler/业务副作用，Odoo 最终测试状态为 0 failed/0 error。
- Token 安全异常测试故意注入 `RuntimeError("private diagnostic")`，所以日志出现预期诊断堆栈；真实 HTTP 断言为安全 SYS01，不向客户端泄露异常文本。该行为测试通过。
- 首轮回归暴露出站重复结果缺少统一 `sent` 键、一处测试夹具的 business key 前缀重复；后续真实 Cron 入口核对又发现普通管理员没有目标抽象服务模型的权限。已修复结果 envelope、测试输入及 Cron 升级迁移，run6 全量通过；先前失败均未计入 PASS。

## 7. 结论和验证边界

**CC-03 自动化与组件集成验收通过。** 已验证事务型入站幂等、独立失败审计、数据库并发协调、共享持久限流、出站占位/异常分类/UNKNOWN 人工核对及并发防重。

限流共享测试使用独立数据库连接和事务并发验证 PostgreSQL 原子 Upsert，没有启动多个独立 Odoo HTTP Worker 进程；其证据验证共享存储的竞态行为，不应描述为多进程 HTTP Worker E2E。真实业务 Handler、HTTP Sender、Webhook/Outbox 会在后续工作包实现和验证。CC-03 未执行完整人工 HVR，亦未访问真实外部系统。

## 8. 关闭前定向复核补充

项目负责人要求复核 stable key 身份/业务范围组成，以及入站事务回滚与独立失败日志。静态检查发现 `.10` 的 `_key_digest` 仅包含 Endpoint、方向和传入稳定键，未隔离 API User 和授权范围，存在不同调用身份或独立范围下相同业务编号误防重的风险；当时 `odoo18ce_api` 中幂等记录、API Log 均为 0。

最小修正：stable key 摘要现在规范化包含 Endpoint、方向、API User ID、Core 已验证的授权 scope 和调用方提供的业务 scope。入站 Pipeline 只将 API User 允许且 Token 已匹配的 scope 纳入键；不要求 scope 的 Endpoint 丢弃未验证 scope。出站 Pipeline 可接收订阅/业务范围身份；API User 也参与摘要。数据库唯一约束保持不变。

实际定向运行：

```text
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core:TestApiCoreIdempotencyRatePipeline --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc03_scope_run2.log --log-level=info
```

结果：`0 failed, 0 error(s) of 18 tests`。新增测试实际调用 Pipeline/Idempotency 并断言：不同 API User 使用同一 Endpoint/业务键分别执行；同一 API User 的不同已授权项目 scope 分别执行、同 scope 重复请求 replay；未授权上下文 scope 不进入全局 Endpoint 稳定键；出站同一事件在两个订阅 scope 各发送一次、同 scope 重复不发送。已有 `test_inbound_business_exception_rolls_back_record_and_persists_independent_log` 同次运行再次通过：Handler 写入后抛业务异常，业务记录与入站幂等占位回滚，独立事务错误日志可查询，使用同一业务键修正重试成功。

CC-03 已按复核决定关闭；该追加运行只执行本 CC 定向行为测试，没有重复全套 Core 回归。范围限制仍有效：没有启动多个 HTTP Worker 进程，也没有调用外部真实服务；Webhook Outbox 和真实 HTTP Sender 属 CC-04。CC-04 后续实施未修改这套幂等及失败日志处理，因此 CC-03 关闭状态不变。
