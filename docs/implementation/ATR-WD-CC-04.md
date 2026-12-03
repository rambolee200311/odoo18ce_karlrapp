# ATR-WD-CC-04：Webhook Service 与 Outbox

## 1. 执行信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed |
| 数据库 | 隔离开发数据库 `odoo18ce_api` |
| 模块 | `wd_api_integration_core 18.0.1.0.12` |
| 定向测试日志 | `/tmp/wd_api_core_cc04_target_final6.log` |
| Core 全量回归日志 | `/tmp/wd_api_core_cc04_full_final3.log` |
| 8099 升级日志 | `/tmp/wd_api_core_cc04_8099_final.log` |
| 真实外部系统 | 未访问；测试使用本地 `ThreadingHTTPServer` |
| 人工 HVR | N/A；本 CC 不要求独立 HVR |

## 2. 实际执行命令

定向 Webhook/Outbox 行为测试：

```text
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api --test-enable --test-tags /wd_api_integration_core:TestApiCoreWebhookOutbox --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc04_target_final6.log --log-level=info
```

结果：`0 failed, 0 error(s) of 12 tests`。

Core 全量自动化回归：

```text
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api --test-enable --test-tags /wd_api_integration_core --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc04_full_final3.log --log-level=info
```

结果：`0 failed, 0 error(s) of 57 tests`。其中 CC-04 Webhook 测试 12 项；CC-01/02/03 既有测试和 Token HTTP post-test 一并回归通过。

Python、XML、JSON 静态检查：

```text
python3 -m compileall -q mymodules/wd_api_integration_core
find mymodules/wd_api_integration_core -type f -name '*.xml' -print0 | xargs -0 -n1 xmllint --noout
python3 - <<'PY'
import json
from pathlib import Path
for path in Path('mymodules/wd_api_integration_core').rglob('*.json'):
    json.loads(path.read_text())
print('Python, XML, JSON validation passed')
PY
```

实际结果：全部通过。

## 3. CC-04 行为证据映射

测试文件：`mymodules/wd_api_integration_core/tests/test_webhook_outbox.py`。Publisher、Subscription、Delivery、Cron/按钮及 API Log 均由 Odoo ORM 真实入口执行；出站 Sender 使用 `requests.post` 访问测试内本地 HTTP Server。每项断言状态、持久化记录、固定报文或接收端实际请求次数。

| 测试 | 实际断言 | 结果 |
|---|---|---|
| `test_business_fact_event_delivery_commit_together_then_send_after_commit` | 未提交时独立事务看不到业务记录、Event 和 Delivery，且 HTTP 次数为 0；提交后 Cron 才向本地接收端发送固定 Payload，API Log 记录该次发送并不含凭据 | PASS |
| `test_rolled_back_business_fact_rolls_back_event_and_delivery` | 业务 Partner、Event、Delivery 同事务回滚；新事务均查不到，HTTP 次数为 0 | PASS |
| `test_stable_event_key_reuses_same_snapshot_and_rejects_changed_payload` | 相同 Event Key 和 Payload 复用原 Event/Delivery；相同键的不同 Payload 被拒绝，历史快照不被覆盖 | PASS |
| `test_manual_subscription_waits_for_button_and_automatic_subscription_sends` | Manual Delivery 不被 Cron 发送，按钮触发一次 HTTP；Automatic Delivery 由 Cron 发送一次 | PASS |
| `test_fixed_payload_survives_source_change_and_no_subscription_backfill` | 无订阅时只存 Event、不建 Delivery；后加订阅不回补。源业务数据及 Subscription URL 改变后，既有 Delivery 仍发送创建时固定的 Payload 和 URL | PASS |
| `test_http_failure_allows_manual_retry_without_rolling_back_business_fact` | HTTP 400 进入 Failed，Cron 不重试；人工按钮使用原 Payload 重试成功，业务记录仍存在，实际请求数为 2 | PASS |
| `test_connect_timeout_is_a_known_failure_and_can_be_manually_retried` | 连接建立前的 `ConnectTimeout` 进入 Failed；Cron 不自动发送，人工重试后本地接收端收到一次请求；API Log 分别记录失败和成功 | PASS |
| `test_http_5xx_is_unknown_and_never_automatically_resent` | 本地接收端返回 HTTP 503 后进入 UNKNOWN；Cron 及再次点击均不产生第二次 HTTP 请求，API Log 中 503 记录为 Unknown | PASS |
| `test_unknown_result_is_never_automatically_resent_and_needs_resolution` | 本地接收端延迟造成真实读取超时，Delivery 进入 UNKNOWN；Cron/按钮均不重发；管理员记录核对决定后才允许一次人工重试 | PASS |
| `test_stale_processing_delivery_becomes_unknown_without_automatic_send` | 通过真实 reconcile Cron 入口处理已提交的陈旧 Processing 占位；状态转 UNKNOWN，HTTP 次数保持 0 | PASS |
| `test_concurrent_manual_clicks_send_one_http_request` | 两个独立 ORM 事务同时请求同一 Delivery；数据库 compare-and-set 只授予一个发送权，接收端只收到一次 HTTP，attempt_count 为 1 | PASS |
| `test_publisher_authorization_and_dashboard_entry` | 未授权用户无法发布 Event；授权管理员可打开 Dashboard 并读取状态计数 | PASS |

## 4. 运行服务与数据复核

- 在隔离数据库没有自动订阅、没有待自动投递记录的前提下，重启本地 8099 并以 `-u wd_api_integration_core` 升级。`/web/login` 返回 HTTP 200。
- 随后通过 Odoo ORM 核实模块状态为 `installed`，`installed_version=latest_version=18.0.1.0.12`；Webhook dispatch 和 stale Delivery reconcile 两个 Cron 均为 `active=True`。
- 全量回归前临时停用上述两个 Cron，避免测试夹具被 8099 后台任务竞争；测试后在 `finally` 中恢复为 `active=True`。测试期间未配置自动订阅，未触发外部投递。
- ORM 复核 Event、Subscription、Delivery 记录数均为 0，测试管理员记录数为 0，`wd_api_core_test_credential_` 配置参数数为 0。测试类 teardown 清除本 CC 创建的业务 Partner、API Log、幂等记录、Scope、订阅、事件、投递及测试凭据参数。
- 测试输出中有并发唯一键/CAS 冲突和注入式安全异常堆栈；它们分别是竞态测试及既有 Token 安全测试的预期输入。Odoo 最终结果为 0 failed、0 error，不作为未处理失败。

## 5. 实施中发现及修正

- Subscription 的稳定键字段是必填普通字段，初始实现未在 `create` 时写入有效值。已调整为创建时生成临时唯一值，并在同一事务中按 Event/Endpoint/API User/URL/Scope 刷新稳定摘要；相关 12 项行为测试通过。
- 两个事务可能同时读到 Delivery 为 Pending。已将发送占位改为数据库条件更新 compare-and-set；并发测试断言本地接收端只收到一个请求。
- Odoo 测试 HTTP 防护会拦截 `timeout=(connect, read)` 形式的请求参数。测试仅为 `127.0.0.1` 的本地 Mock 增加受限放行，外部目标仍继续阻断。
- 初次回归发现测试 teardown 将专用凭据参数值清空但保留参数行。已改为通过 ORM 删除测试创建的精确参数记录；最终 ORM 复核 CC-04 测试凭据参数为 0。

## 6. 结论与边界

CC-04 所列自动化及组件集成验收通过。已验证业务事实、Event 与 Delivery 同事务提交/回滚，提交后才发送，固定 Payload、无订阅不回补、Manual/Automatic、明确失败重试、UNKNOWN 人工核对、HTTP 并发防重、权限与 Dashboard。

本验证只使用本地 Mock 接收端，不代表真实客户联调或 WMS 业务事件已经接入。没有建设 API Integration Workbench，没有访问真实外部系统，没有新增客户适配器，也没有执行完整人工 HVR。
