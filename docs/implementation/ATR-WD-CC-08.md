# ATR-WD-CC-08：六个标准 Webhook 验证记录

| 项目 | 记录 |
|---|---|
| 日期 | 2026-12-03 |
| 状态 | Closed：全量自动化回归通过 |
| 数据库 | `odoo18ce_api`（本地开发/测试） |
| 安装模块 | Core `18.0.1.0.15`、Master Data `18.0.1.0.4`、Order Management `18.0.1.0.5` |
| 最终测试日志 | `debug_logs/cc08_full_suite_final2.log` |

## 执行方法与结果

```bash
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api \
  -u wd_api_integration_core,wd_master_data,wd_order_management --test-enable \
  --stop-after-init --http-port=8113 --log-level=test \
  --logfile=debug_logs/cc08_full_suite_final2.log
```

Odoo 全局 Runner 实际摘要为 `0 failed, 0 error(s) of 75 tests`。该次运行升级并验证 Core、Master Data、Order Management 三个模块的全部已注册自动化测试；覆盖配置/身份、八大 Core 组件、真实入站 HTTP、订单和库存作业、六个业务 Webhook 及本地 Mock HTTP Outbox。早先 37 项 CC-08 定向结果仍保留于历史日志，不替代本次完整回归。

## CC-08 行为证据映射

| 验收点 | 前置状态与操作 | 实际断言 | 结果 |
|---|---|---|---|
| `inbound.received` | 建立入库订单及产品行，确认订单并调用验货完成业务动作 | 恰有一条事件；Owner 产品编码和订单数量正确；事件前 Quant 数量不变 | PASS |
| `inbound.completed` | 通过 Incoming Picking 业务流程并调用原生 `button_validate`，再确认上架 | Event 从已完成 Picking 行取数，Picking 名称和产品/数量正确；确认上架不再次改变 Quant | PASS |
| `transfer.completed` | 建立移库订单、创建 Internal Picking 并以原生验证入口完成 | Event 记录实际目标库位及产品数据；事件发布前后 Quant 无额外改变 | PASS |
| `outbound.prepared` | 建立出库单，创建唯一 Outgoing Picking，记录拣货/查验节点 | `operation_code=pick_check`，快照来自实际作业行；查验节点不扣减 Quant | PASS |
| `outbound.shipped` | 验证 Outgoing Picking 后确认离仓 | Event 记录实际 Picking；库存仅在 Picking 验证时减少一次，离仓确认后 Quant 不再变化 | PASS |
| `stocktake.completed` | 建立盘点单并通过实盘结果确认动作 | Event 使用实盘数量及货主产品编码；发布盘点事件不调整 Quant | PASS |
| Delivery 与 Scope | 六种事件各有本测试 Project Scope 的 Manual Subscription | 生成六条 Event 和六条关联 Pending Delivery；Scope、Payload Fingerprint、投递模式及目标 URL 对应 | PASS |
| 原子回滚 | 禁用所需 Event Type 后尝试完成验货并发布事件 | 业务方法抛出 ValidationError；Inspection 状态、操作记录、Event 和 Delivery 均未留下 | PASS |
| Core HTTP 投递集成 | Core Outbox 测试使用本地 Mock 接收端 | 真实 HTTP 请求次数/响应、提交后发送、Manual/Automatic、失败/UNKNOWN 与重试约束由 CC-04 测试实际断言 | PASS（Core 既有机制复用） |

## CC-07 变更回归

- IN01–IN06 的 Registry、Field Rules、Idempotency JSON 已移至 `wd_order_management/config/api_core/`。Core JSON 不声明 IN 业务定义。
- IN02、IN03、IN04 的真实 HTTP 行为测试覆盖 create→update→cancel，断言更新后数量/明细、最终取消状态及操作记录；没有发现需补充的缺失断言。
- 最终受影响范围回归包含上述 HTTP 测试，结果计入 37 项通过。

## 未执行和限制

- 本轮没有运行 CC-09 连续全业务主链、浏览器模拟 HVR 或真实客户系统联调；这些现已进入 CC-09。
- WMS 业务集成测试创建并检查 Event 与 Outbox Delivery，但将六条 Subscription 设为 Manual，未从这些 CC-08 业务夹具调用实际远端服务；真实本地 Mock HTTP Sender 已由 Core Outbox 集成测试覆盖。
- 历史失败记录保留：较早全量回归曾出现 Core-only Registry fixture 与 OM Provider 配置重复加载、限流并发序列化冲突，以及过期状态测试夹具问题。Core 身份测试隔离已纳入全套运行；限流计数器对 PostgreSQL 可重试并发冲突采用最多 5 次新游标重试，仍使用原子 UPSERT；陈旧幂等测试改为 ORM 建立稳定过期状态夹具并清空 ORM 缓存后断言。陈旧 Delivery 行为断言未删除，最终套件中该测试通过。全量回归最终为 75 项通过、0 失败、0 错误。
