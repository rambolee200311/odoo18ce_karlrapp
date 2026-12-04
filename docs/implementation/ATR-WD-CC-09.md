# ATR-WD-CC-09：完整业务主链模拟 HVR 验证记录

| 项目 | 结果 |
|---|---|
| 工作包 | CC-09 — 三模块连续业务主链、标准 API、Webhook、模拟 HVR |
| 执行状态 | 模拟 HVR 已完成；整体 PASS；CC 正式关闭待负责人确认 |
| 日期 | 2026-12-03 |
| 数据库 | odoo18ce_api（本地隔离开发/验证数据库） |
| 模块 | Core 18.0.1.0.15；Master Data 18.0.1.0.4；Order Management 18.0.1.0.5 |
| 身份 | API User CC09 Local HVR API Client；Execution/User CC09 WMS HVR Operator |
| 外部接收端 | 本地 Mock，127.0.0.1:18209；未访问真实客户系统 |

## 实际执行方式

- IN01–IN06 经真实本地 HTTP 路由调用，检查 HTTP 响应、API Log、执行身份及业务记录。
- 入库、移库、出库、盘点通过 Odoo Backend UI 与原生 Stock Picking 操作完成。没有通过 ORM/Shell 创建业务订单、Picking、Move Line、Package、Lot 或库存。
- Webhook 通过 Core Delivery UI 实际发出至本地 Mock，核对接收端实际请求、HTTP 响应、Delivery 与 API Log。
- ORM 仅用于事后只读核对记录、状态、库存和审计关联。

## 验收映射

| 契约验收点 | 实际证据 | 断言结果 |
|---|---|---|
| IN05 产品 Upsert 和 tracking | API Log 1392–1394；三个 owner 产品的 serial、lot、none tracking | 三次 HTTP 200；未重复建档 |
| IN06 期初查询 | Log 1395 | items=[] |
| IN01 入库订单创建 | Log 1396；入库订单 ID78 / IN/2026/000078 | HTTP 200；订单初始 Draft，后续 UI 确认 |
| 入库验货节点 | 操作历史；Event 431；Delivery 353；Log 1400 | 业务状态已确认，数量未入账；Mock HTTP 200 |
| Incoming Picking | Picking ID74 / WDA01/IN/00040 | UI 建立 3 Serial + 1 Lot + 1 无追踪 move，共 12 件；设置 2 个 Package；Validate 后才入账 |
| 上架节点 | Event 430；Delivery 354；Log 1399 | 读取 Done Picking 实际五条作业行；确认不再次移动库存；Mock HTTP 200 |
| IN06 收货后查询 | Log 1398 | 返回 SN-001/002 在 PALLET-A、SN-003 在 PALLET-B、Lot 4 在 A、无追踪 5 在 B；合计 12 |
| IN03 移库创建及完成 | Log 1401；订单 ID20 / TR/2026/000020；Picking ID75 | 2 件从 PALLET-B 的 Stock 移至 Transfer Bin；实际库存总量保持 12 |
| transfer.completed | Event 432；Delivery 355；Log 1402 | 实际 picking 快照及源/目标库位一致；Mock HTTP 200 |
| IN02 出库订单创建 | Log 1403；订单 ID32 / OUT/2026/000032 | HTTP 200；后续 UI 确认 |
| 出库下架与查验 | Event 433；Delivery 356；Log 1404 | 单张 Picking 分配 SN 2、Lot 2、无追踪 4；查验不扣库存；Mock HTTP 200 |
| 单张 Outgoing Picking | Picking ID76 / WDA01/OUT/00024 | UI Validate 一次扣 8 件；离仓确认无第二次库存移动 |
| outbound.shipped | Event 434；Delivery 357；Log 1405 | 来自 Done Picking 实际作业行；Mock HTTP 200 |
| IN06 出库后查询 | Log 1406 | SN-002 1、Lot 2、无追踪 1；合计 4 |
| IN04 实盘创建及完成 | Log 1407；订单 ID20 / ST/2026/000020 | 三个实际库存维度均被盘点；不创建 Picking 或库存调整 |
| stocktake.completed | Event 435；Delivery 358；Log 1408 | 三行账面量=实盘量，variance=0；Mock HTTP 200 |
| IN06 盘点后查询 | Log 1409 | 库存与盘点前一致，合计 4 |
| Webhook 发送次数和结果 | Mock 文件六行；Delivery 353–358 | 六个不同 Event 各一请求；全部 succeeded / HTTP 200 / attempt_count=1 |
| API User 与 Execution User | IN05/IN01/IN02/IN03/IN04/IN06 对应 API Log | 成功入站请求记录双身份 |

## HTTP 调用记录

入站业务成功日志共 11 条：IN05 三条（1392–1394）、IN06 四条成功查询（1395、1398、1406、1409）、IN01（1396）、IN03（1401）、IN02（1403）、IN04（1407）。另有一次 IN06 HTTP 401（Log 1397），因测试请求头漏写 Bearer 前缀；修正后成功，无业务副作用。

Webhook API Log：inbound.completed 1399、inbound.received 1400、transfer.completed 1402、outbound.prepared 1404、outbound.shipped 1405、stocktake.completed 1408。六条均 success / HTTP 200。Mock 接收报文保存在本次运行文件 /tmp/cc09_mock_receiver.jsonl。

## 结果和边界

- 连续业务主链及六个标准入站 API、六个 Webhook 模拟验收：PASS。
- 库存由 Incoming、Internal、Outgoing 三张且各一张已验证 Picking 产生相应变动；下架、查验、上架、离仓和盘点确认没有重复移动库存。
- 期末数量：MD-SERIAL-001 为 1，MD-LOT-001 为 2，MD-SHARED-001 为 1；总计 4，与盘点结果一致。
- 本轮未重跑 CC-08 已通过的 75 项自动化全量套件；该结论不冒充本轮测试。
- 真实客户系统联调和项目负责人真实人工 HVR 均为 NOT RUN。

完整请求/响应、事件摘要及库存断言见[CC-09 最终业务主链模拟 HVR 报告](../wd_api_platform/CC-09_Final_E2E_HVR_Report.md)。
