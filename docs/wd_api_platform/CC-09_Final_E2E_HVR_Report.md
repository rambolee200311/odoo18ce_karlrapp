# CC-09 最终业务主链模拟 HVR 报告

| 项目 | 结果 |
|---|---|
| 工作包 | CC-09：三模块连续业务主链、标准 API、Webhook 与模拟 HVR |
| 本轮结论 | **模拟 HVR：PASS** |
| 执行日期 | 2026-12-03（Asia/Shanghai） |
| 数据库 | 本地隔离数据库 odoo18ce_api |
| 运行版本 | Core 18.0.1.0.15；Master Data 18.0.1.0.4；Order Management 18.0.1.0.5 |
| 验证身份 | API User：CC09 Local HVR API Client；Execution/User 操作人：CC09 WMS HVR Operator |
| Mock 接收端 | 本机 127.0.0.1:18209，仅用于本地模拟；未访问真实客户系统 |
| 证据 | Odoo ORM 只读核查、真实本地 HTTP API 日志、Backend UI 实际操作、Mock 接收文件 |

本报告中的 PASS 指 Codex 在最终版本上完成的模拟人工 HVR，不代表项目负责人真实人工验收，也不代表真实外部系统联调。仓储作业均通过 Odoo Backend UI 和原生 Picking 完成；ORM 只用于事后核查订单、库存、日志与投递状态，没有用 ORM/Shell 代替业务操作或直接创建库存。

## 1. 连续业务主链

所有业务记录均使用同一公司、项目、货主、仓库和三种产品。外部 Reference、内部单号、Picking 及操作顺序如下。

| 顺序 | 标准接口 / UI 作业 | Reference → 内部记录 | 实际结果 |
|---|---|---|---|
| 1 | IN05 产品 Upsert | WDMD-OWNER-A 下 MD-SERIAL-001、MD-LOT-001、MD-SHARED-001 | 三次真实 HTTP 成功；serial、lot、none 三种 tracking 正确 |
| 2 | IN06 期初库存查询 | 项目 WDMD-PROJECT-A、仓库 WDA01 | 空库存，HTTP 200 |
| 3 | IN01 入库订单 | CC09-CHAIN-IN-20261203-01 → IN/2026/000078（订单 ID 78） | HTTP 创建成功，订单随后在 UI 确认 |
| 4 | UI 验货、Receipt、上架 | Incoming Picking WDA01/IN/00040（Picking ID 74） | 验货与上架分别留痕；只验证这一张 Incoming Picking 后增加库存 |
| 5 | inbound.received、inbound.completed | Event ID 431、430；Delivery ID 353、354 | 两个本地 Mock HTTP 请求成功 |
| 6 | IN03 移库订单 | CC09-CHAIN-TR-20261203-01 → TR/2026/000020（订单 ID 20） | HTTP 创建成功；UI 创建并验证唯一 Internal Picking WDA01/INT/00012（ID 75） |
| 7 | transfer.completed | Event ID 432；Delivery ID 355 | 实际移库完成后发送成功 |
| 8 | IN02 出库订单 | CC09-CHAIN-OUT-20261203-01 → OUT/2026/000032（订单 ID 32） | HTTP 创建成功，UI 确认订单 |
| 9 | UI Picking 下架、查验、一次实际出库 | 唯一 Outgoing Picking WDA01/OUT/00024（Picking ID 76） | 下架和查验不扣库存；只验证这一张 Picking 时扣减库存 |
| 10 | outbound.prepared、outbound.shipped | Event ID 433、434；Delivery ID 356、357 | 查验后及实际离仓确认后分别发送成功；离仓确认不产生第二次库存移动 |
| 11 | IN06 出库后库存查询 | 同一项目、货主、仓库 | HTTP 200，返回实际剩余库存 |
| 12 | IN04 盘点订单及 UI 实盘确认 | CC09-CHAIN-ST-20261203-01 → ST/2026/000020（订单 ID 20） | HTTP 创建成功；三条实盘维度均与实际库存一致，variance=0 |
| 13 | stocktake.completed、最终 IN06 | Event ID 435；Delivery ID 358 | Webhook 成功；最终查询与盘点前库存一致 |

公司为 My Company，项目为 WDMD Demo Project A，货主为 WDMD Demo Owner A，仓库为 WDMD Demo Warehouse A（仓库编码 WDA01）。入库、移库、出库和盘点的订单均由标准 HTTP API 建立。产品主数据来自本地 Master Data 测试数据集，并由 IN05 实际 Upsert；没有预置或伪造库存。

## 2. 标准入站 API 实际 HTTP 证据

所有业务请求使用真实本地 HTTP 路由、Bearer Token 认证及 Core Pipeline；每条成功日志同时记录 API User 与 Execution User。以下响应均为 HTTP 200。

### IN05 — Product Upsert

三次请求均针对项目 WDMD-PROJECT-A、货主 WDMD-OWNER-A。业务键分别为（Owner, Product Code）。产品已存在于标准主数据集，因此实际操作为更新，未重复建档。

~~~json
{"project_code":"WDMD-PROJECT-A","owner_code":"WDMD-OWNER-A","product_code":"MD-SERIAL-001","product_name":"WDMD Serial Tracked Product","uom_name":"Units","tracking":"serial"}
~~~

另两项为 MD-LOT-001 / tracking=lot、MD-SHARED-001 / tracking=none。三次响应均返回对应产品、正确 tracking、operation=updated、replayed=false。API Log：1392–1394。

### IN06 — 实际物理库存查询

请求为 project_code=WDMD-PROJECT-A、owner_code=WDMD-OWNER-A、warehouse_code=WDA01。期初返回 items=[]。收货完成后返回 5 个库存维度：MD-SERIAL-001 的 SN-001、SN-002 位于 PALLET-A，SN-003 位于 PALLET-B，各 1；MD-LOT-001 / CC09-LOT-01 / PALLET-A 为 4；MD-SHARED-001 / PALLET-B 为 5。该结果为实际物理数量。

出库完成及盘点完成后的响应均为以下 3 个维度，库存量合计 4：

~~~json
{
  "items": [
    {"product_code":"MD-LOT-001","location_name":"WDA01/Stock","package_code":"CC09-PALLET-A","lot_name":"CC09-LOT-01","quantity":2.0},
    {"product_code":"MD-SERIAL-001","location_name":"WDA01/Stock","package_code":"CC09-PALLET-A","lot_name":"CC09-SN-002","quantity":1.0},
    {"product_code":"MD-SHARED-001","location_name":"WDA01/Stock/CC09-Transfer-Bin","package_code":null,"lot_name":null,"quantity":1.0}
  ]
}
~~~

对应日志：期初 1395、收货后 1398、出库后 1406、盘点后 1409。另有一次认证失败日志 1397（HTTP 401）：请求头漏了 Bearer 前缀；修正认证后查询成功。该失败没有创建或修改业务数据。

### IN01 — Inbound Order

~~~json
{
  "action":"create",
  "reference":"CC09-CHAIN-IN-20261203-01",
  "project_code":"WDMD-PROJECT-A",
  "owner_code":"WDMD-OWNER-A",
  "warehouse_code":"WDA01",
  "order_date":"2026-12-03",
  "receipt_category_code":"WDMD-RECEIPT",
  "details":[
    {"product_code":"MD-SERIAL-001","quantity":3},
    {"product_code":"MD-LOT-001","quantity":4},
    {"product_code":"MD-SHARED-001","quantity":5}
  ]
}
~~~

HTTP 200 响应创建 IN/2026/000078，初始 state=draft；随后 UI 确认。API Log 1396。

### IN03 — Transfer Order

~~~json
{
  "action":"create",
  "reference":"CC09-CHAIN-TR-20261203-01",
  "project_code":"WDMD-PROJECT-A",
  "owner_code":"WDMD-OWNER-A",
  "warehouse_code":"WDA01",
  "details":[
    {"product_code":"MD-SHARED-001","quantity":2,"source_location":"WDA01/Stock","destination_location":"WDA01/Stock/CC09-Transfer-Bin"}
  ]
}
~~~

HTTP 200 响应创建 TR/2026/000020。UI 生成一张 Internal Picking，将 2 件从 PALLET-B 对应库存移至 Transfer Bin。API Log 1401。

### IN02 — Outbound Order

~~~json
{
  "action":"create",
  "reference":"CC09-CHAIN-OUT-20261203-01",
  "project_code":"WDMD-PROJECT-A",
  "owner_code":"WDMD-OWNER-A",
  "warehouse_code":"WDA01",
  "order_date":"2026-12-03",
  "delivery_category_code":"WDMD-DELIVERY",
  "details":[
    {"product_code":"MD-SERIAL-001","quantity":2},
    {"product_code":"MD-LOT-001","quantity":2},
    {"product_code":"MD-SHARED-001","quantity":4}
  ]
}
~~~

HTTP 200 响应创建 OUT/2026/000032。API Log 1403。

### IN04 — Stocktake Order

~~~json
{
  "action":"create",
  "reference":"CC09-CHAIN-ST-20261203-01",
  "project_code":"WDMD-PROJECT-A",
  "owner_code":"WDMD-OWNER-A",
  "warehouse_code":"WDA01",
  "details":[
    {"product_code":"MD-LOT-001","counted_quantity":2,"location":"WDA01/Stock","lot_name":"CC09-LOT-01","package_code":"CC09-PALLET-A"},
    {"product_code":"MD-SERIAL-001","counted_quantity":1,"location":"WDA01/Stock","lot_name":"CC09-SN-002","package_code":"CC09-PALLET-A"},
    {"product_code":"MD-SHARED-001","counted_quantity":1,"location":"WDA01/Stock/CC09-Transfer-Bin"}
  ]
}
~~~

HTTP 200 响应创建 ST/2026/000020。盘点只记录实盘结果，不生成 Picking 或库存调整。API Log 1407。

## 3. Odoo UI 作业与库存断言

### 入库

1. 在入库订单 UI 确认订单并确认验货；验货只写业务操作记录，库存未增加。
2. 创建唯一 Receipt WDA01/IN/00040。用户在 Picking UI 填写实际作业行：SN-001、SN-002 各 1 件置于 PALLET-A；SN-003 1 件置于 PALLET-B；Lot CC09-LOT-01 的 4 件置于 PALLET-A；无追踪产品 5 件置于 PALLET-B。
3. 只有点击 Validate Receipt 后，实际库存由 0 增至 12。随后在入库订单 UI 确认上架；该确认没有再次移动库存。

收货后业务与库存断言：Serial 3 件、Lot 4 件、非追踪 5 件；5 个序列号/批次库存维度按两个 Package 保存。IN06 的库存快照与原生 Stock Quant 一致。

### 移库

用户在 UI 创建并验证唯一 Internal Picking WDA01/INT/00012，将 MD-SHARED-001 的 2 件从 WDA01/Stock 的 PALLET-B 移到 WDA01/Stock/CC09-Transfer-Bin。移库后总物理数仍为 12。随后订单 UI 确认移库完成，只留痕及发事件。

### 出库

1. 用户在出库订单 UI 确认并创建唯一 Outgoing Picking WDA01/OUT/00024。
2. Picking 的实际分配为：SN-001 1 件来自 PALLET-A，SN-003 1 件来自 PALLET-B；Lot CC09-LOT-01 的 2 件来自 PALLET-A；无追踪产品 3 件来自 PALLET-B、1 件来自 Transfer Bin。
3. 用户先完成拣货下架和查验确认。两项只改变业务状态、操作记录及事件，不扣减库存。
4. 仅 Validate 这一张 Outgoing Picking 扣减 8 件；随后确认实际离仓时库存不再变化。

出库后剩余量：SN-002 1 件留在 PALLET-A；Lot CC09-LOT-01 2 件留在 PALLET-A；无追踪产品 1 件留在 Transfer Bin。总物理库存从 12 降至 4。

### 盘点

盘点订单中的 3 个维度直接依据出库后的 IN06 实际响应录入。UI 确认实盘后，三行 book_quantity 与 counted_quantity 分别为 2、1、1，variance 均为 0。盘点确认前后库存未变，最终 IN06 与盘点前查询完全一致。

## 4. 六个 Webhook 实际 HTTP 投递

所有 Webhook 由 Core Delivery UI 实际发送到本地 Mock Receiver。Mock 接收记录为 /tmp/cc09_mock_receiver.jsonl（6 行）；每个事件仅接收一次，均返回 HTTP 200 和 {"accepted":true,"mock":true}。API Log 与 Delivery 状态一致。

| Event | Event ID | Delivery ID | API Log | 实际 Payload 业务内容 | 结果 |
|---|---:|---:|---:|---|---|
| inbound.received | 431 | 353 | 1400 | 入库验货完成；序列产品 3、批次产品 4、非追踪产品 5；无 Picking、Lot/Package 实际结果字段 | PASS |
| inbound.completed | 430 | 354 | 1399 | 从 Done Incoming Picking 74 取实际 5 条 move line，含 3 个 SN、Lot、两个 Package 和数量 | PASS |
| transfer.completed | 432 | 355 | 1402 | Done Internal Picking 75；非追踪产品 2 件，源 Stock、目标 Transfer Bin，来源 Package PALLET-B | PASS |
| outbound.prepared | 433 | 356 | 1404 | 查验节点；实际 5 条 Picking 行，含两个 SN、Lot 2 件及非追踪产品在 Stock/Transfer Bin 的分配 | PASS |
| outbound.shipped | 434 | 357 | 1405 | 离仓节点；使用同一已 Done Picking 的实际作业快照，状态为 done；不再次扣库存 | PASS |
| stocktake.completed | 435 | 358 | 1408 | 实盘 3 行，book=counted，variance=0 | PASS |

六条 Delivery 最终均为 succeeded、attempt_count=1、last_http_status=200。每次发送均追加对应 API Log；Event、固定 Payload、业务单号和 Project Scope 均可关联。Mock 未被当作真实外部客户。

## 5. 证据索引

| 证据类别 | 可核验记录 |
|---|---|
| 入站 HTTP 请求/响应及双身份 | API Log 1392–1398、1401、1403、1406–1407、1409 |
| Webhook Event/Delivery/响应 | Event 430–435；Delivery 353–358；API Log 1399–1400、1402、1404–1405、1408 |
| 入库 Picking | Incoming WDA01/IN/00040，ID 74，Done |
| 移库 Picking | Internal WDA01/INT/00012，ID 75，Done |
| 出库 Picking | Outgoing WDA01/OUT/00024，ID 76，Done |
| 盘点结果 | ST/2026/000020，ID 20，Done，无 Picking |
| Mock HTTP 接收 | /tmp/cc09_mock_receiver.jsonl，共六条实际请求 |
| 业务及库存核验 | 使用 odoo18ce_api 上的 ORM 只读查询；操作记录和 Quant 与 HTTP/MOCK 数据相互吻合 |

## 6. 验收判定

| 验收项 | 状态 | 说明 |
|---|---|---|
| 六个标准入站 API 真实 HTTP 调用 | PASS | IN01–IN06 均有成功业务请求；IN05 有三条成功 Upsert，IN06 有期初、收货后、出库后及盘点后查询 |
| API User / Execution User 执行身份 | PASS | 成功入站 API Log 同时记录 CC09 API User 与 Backend Execution User |
| 连续订单和仓储业务链 | PASS | 入库、移库、出库、盘点共享同一项目/货主/仓库/产品库存 |
| UI 业务操作及 Picking | PASS | UI 实际完成验货、Receipt、上架、Internal Picking、下架、查验、单张 Outgoing Picking、离仓和实盘确认 |
| 产品、Lot/SN、Package 连续性 | PASS | Picking、Move Line、IN06、盘点记录及事件快照一致 |
| 六个 Webhook 实际 HTTP Mock 投递 | PASS | 每种 Event 一次、HTTP 200、Delivery succeeded |
| 库存记账时点 | PASS | 入/移/出库存仅由已验证 Picking 改变；状态确认与盘点不产生额外库存移动 |
| 三模块安装版本 | PASS | Core 18.0.1.0.15、Master Data 18.0.1.0.4、Order Management 18.0.1.0.5 |
| 实际外部客户联调 | NOT RUN | 本次只向本地 Mock 发送 Webhook |
| 项目负责人真实人工 HVR | NOT RUN | 本报告是 Codex 模拟人工 HVR，不代替负责人验收 |
| CC-09 全量自动化套件 | NOT RUN | 本轮执行的是连续业务 HTTP/UI HVR；CC-08 75 项全量回归已在该版本通过，未在本轮重复运行 |

认证相关记录 1397 是测试请求漏写 Bearer 前缀造成的预期 401，修正认证后成功；没有留下业务副作用。未发现需提交 Human Review 的业务缺陷。模拟 HVR 结论为 **PASS**；CC-09 正式关闭仍应按项目治理由负责人确认。
