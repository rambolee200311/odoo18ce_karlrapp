# 07 · 项目负责人人工 HVR 执行记录

本表由项目负责人实际操作后填写。初始状态全部是 `NOT RUN`；Codex 的 CC-09 模拟 HVR 通过不自动转换本表结果。

## 环境起始记录

| 项目 | 记录 |
|---|---|
| HVR Run ID | `20261203A` |
| 数据库 | `odoo18ce_api` |
| Odoo URL | `http://127.0.0.1:8099/odoo` |
| Mock Client / Receiver | `http://127.0.0.1:18210/client` / `/receiver` |
| 执行人 |  |
| 开始时间 |  |
| 起始期初库存 | 预期空仓，实际： |
| 使用账号角色 |  |

## 验收项

允许状态：`PASS`、`FAIL`、`BLOCKED`、`NOT RUN`。每个 PASS/FAIL 填写实际请求/响应、Odoo 订单或 Picking、Event/Delivery/API Log 证据位置。

| # | 验收项 | 状态 | 证据 / 记录 |
|---:|---|---|---|
| 1 | 环境启动、账号登录和零库存起点 | NOT RUN |  |
| 2 | Master Data 关联、单位、类别、空仓库和三种 Tracking | NOT RUN |  |
| 3 | API User / Execution User / Endpoint / Project Scope 权限 | NOT RUN |  |
| 4 | Token 获取及 API Log 双身份记录 | NOT RUN |  |
| 5 | IN05 三类产品 Upsert | NOT RUN |  |
| 6 | IN06 期初物理库存为空 | NOT RUN |  |
| 7 | IN01 HTTP 入库订单和订单状态/明细 | NOT RUN |  |
| 8 | 验货确认、`inbound.received` Event/Delivery | NOT RUN |  |
| 9 | Receipt 产品、SN/Lot/Package、Validate 前后库存 | NOT RUN |  |
| 10 | 上架确认、`inbound.completed` 实际 Picking Payload | NOT RUN |  |
| 11 | IN03 移库单和 Internal Picking；总库存不变 | NOT RUN |  |
| 12 | `transfer.completed` Event/Delivery/Receiver Payload | NOT RUN |  |
| 13 | IN02 出库订单、唯一 Outgoing Picking 和整托/拆托分配 | NOT RUN |  |
| 14 | 拣货下架与查验；`outbound.prepared` | NOT RUN |  |
| 15 | 一次实际出库 Validate 后的产品/Lot/SN/Package 库存 | NOT RUN |  |
| 16 | 离仓确认、`outbound.shipped`，库存无二次扣减 | NOT RUN |  |
| 17 | IN04 盘点订单来自出库后实际库存 | NOT RUN |  |
| 18 | 实盘确认、`stocktake.completed`，库存不被调整 | NOT RUN |  |
| 19 | IN06 最终物理库存和四个剩余维度 | NOT RUN |  |
| 20 | 六个 Webhook 接收、HTTP 响应、Event/Delivery/API Log 一致 | NOT RUN |  |
| 21 | Manual/Automatic 模式 | NOT RUN |  |
| 22 | 认证/字段/幂等/限流/失败重试/UNKNOWN（按实际执行项分别记录） | NOT RUN |  |
| 23 | 管理与运维可发现性、操作体验建议 | NOT RUN |  |

## 连续库存汇总

| 节点 | STD | Lot | Serial | 合计 | 实际核对证据 |
|---|---:|---:|---:|---:|---|
| 期初 | 0 | 0 | 0 | 0 |  |
| Receipt Validate 后 | 5 | 4 | 3 | 12 |  |
| 移库 Validate 后 | 5 | 4 | 3 | 12 |  |
| Outgoing Validate 后 | 2 | 1 | 1 | 4 |  |
| 离仓确认后 | 2 | 1 | 1 | 4 |  |
| 实盘确认后 | 2 | 1 | 1 | 4 |  |

若实际 Picking 分配不同，记录真实 Package/SN/Location 分布和数量差异，再据此修改后续 IN04 盘点输入；不要为符合预期而修改实际库存。

## 问题与操作体验

| 时间 | 页面/Endpoint/Delivery | 操作、预期和实际 | 级别 | 证据位置 | 状态 |
|---|---|---|---|---|---|
|  |  |  |  |  | NOT RUN |

## 最终结论（由负责人填写）

- 整体：`NOT RUN`
- 未通过项与复测：
- API Integration Workbench 后续需求：
- 项目负责人签名 / 日期：
