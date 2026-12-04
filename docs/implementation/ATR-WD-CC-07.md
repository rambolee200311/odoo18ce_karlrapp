# ATR-WD-CC-07：六个标准入站 API 验证记录

| 项目 | 记录 |
|---|---|
| 日期 | 2026-12-03 |
| 状态 | Closed；定向行为验收通过 |
| 环境 | Odoo 18 CE；数据库 `odoo18ce_api`；模块 Core `18.0.1.0.15`、Master Data `18.0.1.0.4`、Order Management `18.0.1.0.5` |
| 运行日志 | `debug_logs/cc07_cc08_targeted.log`（本轮最终受影响范围回归） |

## 验证执行

CC-07 原 HTTP 行为测试直接使用六个 IN Endpoint 的真实路由。IN02、IN03、IN04 的 create/update/cancel 均在 `TestStandardInboundApis.test_six_standard_endpoints_execute_through_http_and_execution_user` 内按顺序发送，并断言明细更新、最终 `cancelled` 状态、执行用户操作记录及库存无副作用。没有缺少这些动作的测试，因此本轮补充证据，不另加重复场景。

本轮连同配置归属调整及 CC-08 受影响集成测试执行：

```bash
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api \
  -u wd_api_integration_core,wd_order_management --test-enable \
  --test-tags '/wd_api_integration_core:TestApiCoreIdentity,/wd_api_integration_core:TestApiCoreWebhookOutbox,/wd_order_management:TestWdOrderOperations,/wd_order_management:TestStandardInboundApis,/wd_order_management:TestStandardWebhookBusinessEvents' \
  --stop-after-init --http-port=8100 --log-level=test \
  --logfile=debug_logs/cc07_cc08_targeted.log
```

最终 Odoo Runner 摘要：`0 failed, 0 error(s) of 37 tests`。覆盖 Core Identity、Core Outbox 真实 Mock HTTP、WMS 订单作业、六个标准 API HTTP 流程和六个标准 Webhook 业务事件。日志另列各 addon 的模块级统计；最终判定以 Runner 的 37 tests 汇总为准。

另有两次未筛选的 Core + Order Management 全量测试尝试，分别以 `1 failed/7 errors` 和 `1 failed/9 errors` 结束，不记作通过。早期运行还暴露了 Core 配置单测与业务模块 Provider 配置的重复加载/套件顺序问题，最终受影响测试通过前已修复隔离。未筛选运行仍包含 Core CC-03 多事务限流序列化和陈旧 Delivery 状态断言失败；本轮未改动已关闭的 CC-03，也没有把未筛选运行标为 PASS。

## 行为证据映射

| 场景 | 实际入口及断言 | 结果 |
|---|---|---|
| IN01 入库单 | HTTP POST create，检查 `wd.order.inbound`、行、draft 状态、Execution User 的 `create_uid`；同 Key 同 Payload 重放返回 `replayed=true` 且仅一张订单；新 Key update 后取消 | PASS |
| IN02 出库单 | HTTP create→update→cancel；检查订单行更新、`cancelled` 状态、Execution User 操作记录；不创建 Picking | PASS |
| IN03 移库单 | HTTP create→update→cancel；检查产品、数量、源/目标库位更新、`cancelled` 状态及操作记录；不创建 Picking | PASS |
| IN04 盘点单 | HTTP create→update→cancel；检查 `counted_quantity` 更新、`cancelled` 状态及操作记录；不产生库存调整或 Picking | PASS |
| 配置提供方隔离 | ORM 检查 OM JSON 提供 IN01–IN06 的 Registry、字段规则及幂等规则；Core Loader 合并配置，Core JSON 无 IN 业务定义 | PASS |
| IN05 产品 Upsert | HTTP POST 首次创建 tracking=serial 产品模板/变体和 Owner Product 映射；再次以新幂等 Key 修改名称，检查 operation=updated、唯一映射数量仍为 1、`create_uid` | PASS |
| IN06 物理库存 | 通过 IN01 创建订单并用 Execution User 实际确认订单、验货、创建 Incoming Picking、完成原生库存验证和上架；HTTP 查询返回实际 Quant 数量 | PASS |
| reservation 口径 | 通过 IN02 创建并确认另一个订单、创建真实 Outgoing Picking 并预留部分库存；检查 Quant 的物理数量和 reserved_quantity，再由 IN06 HTTP 查询，响应仍等于物理 quantity 而非可用量 | PASS |
| IN06 幂等边界 | 相同查询连续两次 HTTP 请求；响应重新读取实际库存，`wd.api.core.idempotency.record` IN06 数量不增加 | PASS |
| 范围、类型和原子性 | Project 允许但 Warehouse 与 Project 不一致的请求返回 BUS01；明细 DECIMAL 文本返回 TYP01；缺少 action 条件必填明细返回 REQ01；逐项检查没有创建订单 | PASS |
| 双身份日志 | HTTP 行为日志逐条断言 API User 和 Execution User，业务记录 `create_uid` 为 Execution User | PASS |

## 持久服务 HTTP 检查

升级/回归结束后，Odoo 以 `odoo.conf` 在 8099 运行，`GET http://127.0.0.1:8099/web/login` 返回 200。通过 ORM 核实安装版本 `Core 18.0.1.0.15 / Master Data 18.0.1.0.4 / Order Management 18.0.1.0.5`；Registry 含六个启用 IN Endpoint 和六个 Webhook Event Type。持续服务六条路由的无 Authorization 请求均返回 HTTP 401 `AUTH01`，仅作为路由/认证烟雾检查，不计作业务成功调用。业务成功路径由真实 `HttpCase.url_open` 请求覆盖。临时升级用户在升级后已通过 ORM 删除。

## 未执行 / 边界

- 未访问真实外部客户系统；未执行完整 CC-09 主链或浏览器 HVR。
- CC-06 浏览器运行态验证按批准决定留给 CC-09。
- 本地 Endpoint 字段 Schema 是标准 API 工作包契约，不作为任何客户接口兼容性证据。
