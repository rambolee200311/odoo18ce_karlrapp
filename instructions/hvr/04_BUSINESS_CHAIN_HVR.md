# 04 · 六个标准 API 与完整业务主链

本指南是一条连续的业务主链。业务订单通过 Mock Client 的真实 HTTP 请求创建；验货、Receipt、上架、移库、出库 Picking、离仓和盘点确认均由 Odoo Backend UI 操作。不要使用 ORM/Shell 创建业务记录或库存。

## 测试数据和库存计划

公司、项目、货主、仓库、产品和类别使用 [环境数据表](01_ENVIRONMENT_SETUP.md)。主链数量计划如下。

### 入库：总计 12 件

| Package | 普通 STD | Lot 产品 | Serial 产品 |
|---|---:|---:|---|
| `HVR20261203A-PALLET-A` | 3 | 2，Lot `HVR20261203A-LOT-001` | SN `...-SN-001`、`...-SN-002` 各 1 |
| `HVR20261203A-PALLET-B` | 2 | 2，同一 Lot `...-LOT-001` | SN `...-SN-003` 1 |
| 合计 | 5 | 4 | 3 |

一个 incoming Receipt。每个 Move Line 按实际产品、数量、Lot/SN 与目标 Package 录入；一个 Serial 一条数量为 1 的作业行。只有点击 `Validate` 后库存才从 0 增至 12。

### 移库、出库和期望剩余库存

1. IN03 移库 1 件普通产品，从 PALLET-A 拆出并放入 `HVR20261203A Transfer Bin`。这是一次 Internal Picking；总库存仍为 12，Stock 区 11、Transfer Bin 1。
2. IN02 出库订单需要 STD 3、Lot 3、Serial 2。唯一一张 Outgoing Picking 按实际作业分配：
   - 整托 PALLET-B：STD 2、Lot 2、SN-003 1。
   - 拆 PALLET-A：STD 1、Lot 1、SN-001 1。
3. Validate 该 Picking 后扣减 8 件，剩余总量为 4：PALLET-A 中 STD 1、Lot 1、SN-002 1；Transfer Bin 中 STD 1。出库计划和离仓确认不能再产生第二次库存扣减。

若 Odoo 自动预留没有按上述 Package/SN 分配，在 `Detailed Operations` 中按实际现有 Quant 调整，再核对需求量与分配量；不要创建虚假库存或第二张 Picking。

## 推荐执行顺序

### 1. IN05 · Product Upsert

Mock Client 选择并分别发送：

- `in05_product_ordinary`
- `in05_product_lot`
- `in05_product_serial`

每次 HTTP 成功，`data.operation` 预期为 `updated`，因为本次空库存主数据已通过初始化脚本建好，API 用 Upsert 更新 Product/Owner Product。核对 Product 的 Tracking 为 `none / lot / serial`。每次写入请求使用不同 Idempotency-Key。

### 2. IN06 · 期初物理库存

选择 `in06_inventory_initial`。预期 `items` 是空数组，HTTP 200；这一步记录期初库存查询，不创建订单或幂等业务结果。

### 3. IN01 · 入库订单

选择 `in01_inbound_order`，Reference 为 `HVR20261203A-IN-001`。预期响应 `data.order_type=inbound`、`action=create`、`state=draft`，且只建立一张入库订单，三条产品需求数量分别为 5/4/3。随后进入 `WD Order Management → Inbound Orders` 搜索该 Reference。

在订单上依次点：

1. `Confirm Order`。
2. `Confirm Inspection`（发布 `inbound.received`，不增库存）。
3. `Create Receipt`，打开唯一 Incoming Picking。
4. 在 Receipt 的 `Detailed Operations` 建立 Package、Lot 和 SN 明细，按上方表格录入；Package 名称和 SN/Lot 保持原样。
5. 核对 12 件和 2 个目标 Package 后点击 `Validate`。这时实际物理库存才增加 12。
6. 返回订单点 `Confirm Putaway`（发布 `inbound.completed`；不创建第二次入库库存移动）。

业务操作节点由 `Operation History` 核对；实际入库 Package/Lot/SN 以 Done Picking 的 Move Lines、Packages、Lots 和 Stock Quants 为准。

### 4. IN03 · 内部移库

选择 `in03_transfer_order`。请求指定 1 件 STD，源库位为本次仓库 Stock，目标为 Transfer Bin。进入 `WD Order Management → Transfer Orders`，搜索 `HVR20261203A-TR-001`：

1. `Confirm Order`。
2. `Create Internal Picking`；在作业行选择 PALLET-A 上可用的 1 件 STD，源库位和目标库位与 API 请求一致。
3. 点击原生 Picking 的 `Validate`。
4. 返回订单点 `Confirm Transfer Complete`，发布 `transfer.completed`。

确认库存总量仍为 12，只是 1 件从 PALLET-A 拆出并放到 Transfer Bin。确认按钮不会再次创建库存移动。

### 5. IN02 · 出库订单、单张 Picking、查验及离仓

选择 `in02_outbound_order`，Reference 为 `HVR20261203A-OUT-001`，数量 STD 3、Lot 3、Serial 2。进入 `WD Order Management → Outbound Orders`：

1. `Confirm Order`。
2. `Create Delivery Picking`，只创建一张实际 Outgoing Picking。
3. 在 `Detailed Operations` 核对/调整 Package 和 Lot/SN，目标分配见库存计划；必须保留 PALLET-A 剩余的 SN-002。
4. 点订单 `Confirm Picking Down`，再点 `Confirm Picking Inspection`。第二步发布 `outbound.prepared`，均不额外移动库存。
5. 对同一张 Picking 点击 Odoo 原生 `Validate`。此时库存减少 8 件，产生 `outbound.prepared` 后再完成离仓事实。
6. 返回订单点 `Confirm Actual Departure`，发布 `outbound.shipped`。该按钮只改变订单状态、记操作并发布 Webhook，不做第二次 Picking/库存扣减。

### 6. IN04 · 盘点订单和实盘结果

出库完成后，先按 Odoo 原生 Stock Quants 和现场实物逐维度完成实盘。`IN04` 的 `counted_quantity` 是必填字段；盘点行在点击 `Confirm Count Plan` 后锁定，因此应先在 Mock Client 的 `in04_stocktake_order` 模板中，将数量改成实际盘点结果，再发送请求。模板中的 4 行和数量仅对应本指南预期分配：STD（Stock/PALLET-A）1、STD（Transfer Bin）1、Lot 1、SN-002 1。若实际 Package、库位、Lot/SN 或数量不同，先按实际数据修改请求明细，不得照抄模板掩盖差异。

进入 `WD Order Management → Stocktake Orders`，打开该单：

1. 在草稿状态核对 `Location`、`Package`、`Lot / Serial`、`Counted Quantity` 与实际记录；如需修正，应在此时修正。
2. 对照 `Book Quantity`、`Reserved Quantity` 和实盘数量，确认每条盘点范围正确。
3. 点 `Confirm Count Plan`。确认后盘点行只读。
4. 核对 `Variance`，再点 `Confirm Actual Count`。

盘点只记录实盘结果并发布 `stocktake.completed`，不创建 Picking、不调整库存。

### 7. IN06 · 期末物理库存

选择 `in06_inventory_final`，请求同一 Project/Owner/Warehouse。预期数量合计 4，与原生 Stock Quants 和实盘行一致。查询使用实际物理库存，不扣除已预留数量。

## 关键库存核对点

| 节点 | STD | Lot | Serial | 合计 | 库存动作 |
|---|---:|---:|---:|---:|---|
| IN06 期初 | 0 | 0 | 0 | 0 | 只读查询 |
| Receipt Validate 后 | 5 | 4 | 3 | 12 | 一张 Incoming Picking 入账 |
| Transfer Validate 后 | 5 | 4 | 3 | 12 | 库位/Package 分布改变，总量不变 |
| Outgoing Validate 后 | 2 | 1 | 1 | 4 | 一张 Outgoing Picking 出库 8 |
| 离仓确认后 | 2 | 1 | 1 | 4 | 只改变订单业务状态 |
| 实盘确认后 | 2 | 1 | 1 | 4 | 不调整库存 |

## Webhook 与审计

本链预期实际触发六个 Event：`inbound.received`、`inbound.completed`、`outbound.prepared`、`outbound.shipped`、`transfer.completed`、`stocktake.completed`。在 `API Integration Core → Webhooks → Events/Deliveries` 查看不可变 Payload、投递状态、HTTP 响应和重试次数；在 `API Log` 核对实际入站请求与外发请求。

## 状态

本指南仅为操作准备。所有业务操作、HTTP 请求及 Payload 核对：`NOT RUN`，请在 [结果记录](07_HVR_RESULT_RECORD.md) 填写。
