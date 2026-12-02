# 出库订单 Create Picking 库存分配说明

日期：2026-12-01

模块：`worlddepot`  版本：`0.8.3`
数据库：本地开发库 `odooce_karlrapp`

## 业务行为

用户从已确认的 Outbound Order 点击 **Create Picking** 后，系统先为全部订单明细预检库存，再创建一张 Outgoing Picking 并通过 Odoo 库存预留机制分配库存。创建 Picking 只预留、不减少物理库存；只有后续 Validate 才过账库存移动。

分配遵循订单行已填写的约束：

| 订单行选择 | 分配方式 |
|---|---|
| 未指定托盘和 SN | 在 Picking 源货位范围内按 Quant 的 `in_date`、ID 升序 FIFO 分配，并保留实际 Package、Lot/SN、货主和源货位 |
| 仅指定托盘 | 仅从该 `pallet_no` 对应 Package 分配；已有托盘前缀字段继续按现有前缀语义筛选 |
| 仅指定 SN | 用产品及完整 SN 名称定位现有 `stock.lot`，再从其实际库存 Quant 所在托盘、货位分配 |
| 同时指定托盘和 SN | 同时精确匹配两项；库存不足时拒绝，不改用其他 SN 或托盘 |

对受序列号跟踪的产品，需求必须为整数件，指定 SN 数量必须与需求相符；同一 SN 不得在同一订单重复分配。非序列号产品可按库存 Quant 数量拆分到多个 Move Line。

## 整单预检与回滚

预检对每个候选 Quant 使用 `quantity - reserved_quantity`，并在内存中的单次请求计划里持续扣减已分配量。因此它既考虑其他 Picking 的既有预留，也阻止同一订单的重复产品行重复消费同一库存。预检收集缺货行后一次性返回，消息包含产品、托盘、SN、需求量和可用量；此阶段不创建 Picking、Move、Move Line 或新预留。

预检全部通过后，创建及预留在同一数据库 Savepoint 内执行。若分配期间库存被其他事务抢先预留，或 Odoo 实际预留量少于计划量，抛出错误并回滚这张 Picking 的全部记录和预留。不会保留部分 Picking。

实现复用 `stock.quant` 的只读 ORM 查询和 `stock.move._update_reserved_quantity()` / `_action_assign()`；没有直接写 Quant 数量，没有增加库存分配模型，也没有增加业务作业节点。普通项目继续使用其已配置的 Picking Type；Linglong 项目使用相同分配器且必须使用 Outgoing Picking Type。

## 自动化证据

执行命令：

```bash
venv/bin/python odoo-bin -c odoo.conf --database odooce_karlrapp --update worlddepot --test-enable --test-tags '/worlddepot:TestOutboundPickingAllocation' --stop-after-init --http-port=8098 --log-level=info --logfile=/private/tmp/worlddepot_outbound_allocation_test_final.log
```

结果：**7 个定向 Odoo 测试通过，0 failure、0 error**。证据日志：`/private/tmp/worlddepot_outbound_allocation_test_final.log`。

用例覆盖：

- FIFO；精确托盘、SN 及托盘+SN 分配；混合 SN 与非 SN；
- 整托混合产品与同一订单另一托盘拆出单件 SN；
- 已被其他 Picking 预留的库存不重复使用；
- 多行累计缺货时不保留 Picking、Move 或新预留；
- 指定托盘/SN 不足时不替换库存；
- 同一订单重复指定同一 SN 时整单拒绝；
- Validate 前现存量不变、预留增加，Validate 后现存量才减少；
- Linglong 专用入口和标准入口复用同一分配实现。

## 8099 内置浏览器验证

使用专用普通 HVR 业务用户，从 **Outbound → Orders** 打开本地测试单 `UI-OUT-ALLOC-20261201-UIALLOC-02`，在业务页面执行 **Confirm**，随后点击 **Create Picking**。页面实际提示 “Outgoing Picking Created”。

生成结果：

- Outbound Order：`OO202612012069`，ORM ID `2092`；
- Outgoing Picking：`KRWH/KROUT/01043`，ORM ID `2799`，状态 `assigned` / UI `Ready`；
- Stock Move：需求 1、已预留 1；Move Line 数量 1，源货位 `KRWH/KRStock`，Lot/SN `UI-OUT-ALLOC-SN-01-20261201-UIALLOC-02`，Package `UI-OUT-ALLOC-PALLET-20261201-UIALLOC-02`；
- 同一 Package 的另一 SN 仍有 1 件在库；创建 Picking 后该产品物理库存仍为 2 件、预留 1 件。没有点击 Validate。

界面证据：

- [订单确认前](evidence/outbound-allocation-before-20261201-v2.png)
- [Picking Ready 页面](evidence/outbound-picking-ready-ui-20261201.png)
- [Create Picking 成功提示](evidence/outbound-allocation-after-20261201.png)

第一次在 8099 重启前的临时 UI 运行曾观察到 Move Line 的 SN 为空；该轮不作为通过证据。重启 8099 后用新单重新执行界面操作，随后 ORM 核对 SN、Package、位置、预留和物理库存均符合预期。第一次诊断记录保留在开发库测试单 `OO202612012068` / Picking `KRWH/KROUT/01042`，没有 Validate，也没有纳入上述通过结果。

以上属于本地 WMS 自动化及 UI/ORM 集成验证，不是 Ginlong HTTP 回传或真实锦浪联调。
