# 02 · 主数据人工验证

所有以下记录都带 `HVR20261203A` 标识，与 CC-09 的 WDMD 示例数据分开。人工 HVR 结果在 `07_HVR_RESULT_RECORD.md` 填写。

## 目标及步骤

1. 登录 `http://127.0.0.1:8099/odoo`，使用本地凭据文件中的 IT Administrator 或 Warehouse Operator 登录。
2. 打开 `WD Master Data → Companies`，确认 Company 为 `My Company`。
3. 打开 `WD Master Data → Customers`，搜索并打开 `HVR20261203A Customer`；核对 `3PL Customer` 已启用、Customer Code 为 `HVR20261203A-CUSTOMER`。
4. 打开 `WD Master Data → Inventory Owners`，核对 `HVR20261203A Inventory Owner` 与 Owner Code `HVR20261203A-OWNER`。
5. 打开 `WD Master Data → Projects`，核对 Project Code、Customer、Inventory Owner、Default Warehouse 分别是本次 Run 的项目、客户、货主和仓库。
6. 打开 `WD Master Data → Warehouses and Locations → Warehouses`，核对 Warehouse Code `H1203`、Company、一步收货及一次出库配置。该仓库是人工 HVR 专用空仓库，不含 CC-09 Picking。
7. 打开 `WD Master Data → Warehouses and Locations → Locations`，搜索 `HVR20261203A Transfer Bin`，确认它是 `H1203/Stock` 下的 Internal Location。
8. 打开 `WD Master Data → Products → Product Categories`，确认 `HVR20261203A Products` 已存在。
9. 打开 `WD Master Data → Products → Products` 与 `Owner Products`，核对下面三个产品均映射到本次货主、UoM 为 `Units`，Tracking 分别为 `none`、`lot`、`serial`。
10. 打开 `WD Master Data → Inbound Receipt Categories` 和 `Outbound Delivery Categories`，核对类别方向及 Operation Type 指向本仓库 Incoming/Outgoing。

## 产品覆盖

| Owner Product Code | Tracking | 用途 |
|---|---|---|
| `HVR20261203A-STD` | `none` | 普通产品，覆盖整托及拆托数量操作 |
| `HVR20261203A-LOT` | `lot` | Lot 追踪及按 Lot/Package 盘点 |
| `HVR20261203A-SERIAL` | `serial` | 单件 SN、整托和拆托出库 |

这些产品和 Owner Product 映射由准备脚本创建，但没有库存数量。主链第一步仍通过真实 HTTP IN05 执行 Product Upsert，并核对三个产品更新成功；IN05 协议没有产品大类字段，故类别由已准备的 Master Data/UI 维护。

## 零库存与无 Picking 起点

在开始业务主链前，打开 `WD Order Management → Inbound Orders`、`Outbound Orders`、`Transfer Orders`、`Stocktake Orders`，筛选本次项目，均应无业务订单。打开 `Inventory → Reporting → Stock`（菜单标签如本地翻译不同，以 Odoo 原生库存报告为准），按本次仓库/产品检查数量为 0。

若 `prepare_manual_hvr.py` 的 `fresh_business_start` 为 `false`，不要清数据或继续假设空库存；按 README 指引准备一个新的 Run ID。

## 验收记录

- 主数据关联与权限：`NOT RUN`
- 产品 Track/Lot/Serial 设置：`NOT RUN`
- 仓库零库存、无订单/已完成 Picking：`NOT RUN`
- PASS / FAIL / 操作体验记录：由项目负责人填写。
