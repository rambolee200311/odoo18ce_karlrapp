# IHR-WD-CC-09：完整业务主链与模拟 HVR

| 项目 | 内容 |
|---|---|
| 工作包 | CC-09 — 完整业务主链、E2E、HVR 及最终验收 |
| 实施状态 | 业务主链模拟 HVR 已执行；结果 PASS；正式关闭待负责人确认 |
| 日期 | 2026-12-03 |
| 数据库 | odoo18ce_api（本地开发隔离环境） |
| 模块版本 | wd_api_integration_core 18.0.1.0.15；wd_master_data 18.0.1.0.4；wd_order_management 18.0.1.0.5 |
| 结果记录 | [ATR-WD-CC-09](./ATR-WD-CC-09.md) |

## 执行摘要

在同一项目 WDMD-PROJECT-A、货主 WDMD-OWNER-A、仓库 WDA01 和同一批产品上，以本地标准 API HTTP 请求及 Backend UI 仓储作业完整执行：

产品 Upsert → 期初物理库存查询 → 入库订单 → 验货确认 → 一个 Incoming Picking → 上架确认 → 移库订单及一个 Internal Picking → 出库订单 → 一个 Outgoing Picking → 拣货下架/查验/实际离仓 → 盘点订单及实盘确认 → 最终物理库存查询。

三个模块版本与 CC-08 最终版本一致。API Core、Master Data、Order Management 之间没有新增依赖关系；旧定制模块未参与本次链路。

## 业务结果

- 入库订单：IN/2026/000078；唯一 Receipt：WDA01/IN/00040，Done。入库后总实物 12 件，serial、lot、无追踪产品均按实际行、Lot 和 Package 记录。
- 移库订单：TR/2026/000020；唯一 Internal Picking：WDA01/INT/00012，Done。2 件无追踪产品从 Stock 内的 PALLET-B 移入 Transfer Bin，总量仍为 12。
- 出库订单：OUT/2026/000032；唯一 Outgoing Picking：WDA01/OUT/00024，Done。SN 2 件、Lot 2 件、无追踪产品 4 件实际出库，物理库存减少 8 件。
- 盘点订单：ST/2026/000020，Done，不生成 Picking、不改变库存。实盘三行数量与库存一致，variance 全为 0。
- 最终库存：MD-SERIAL-001 1 件（SN-002 / PALLET-A）；MD-LOT-001 2 件（CC09-LOT-01 / PALLET-A）；MD-SHARED-001 1 件（Transfer Bin）；总计 4。

各状态按钮只记录业务阶段和操作记录；库存账记仅由已验证的原生 Picking 产生。确认上架、下架、查验、实际离仓、移库完成、实盘结果等节点未导致第二次移动。

## API 和 Webhook

六个标准入站 Endpoint IN01–IN06 均有真实本地 HTTP 业务调用并检查 API Log、响应和 ORM 结果；IN05 三次 Upsert，IN06 四次成功库存查询。单次 IN06 认证头格式错误导致 Log 1397 HTTP 401，随后修正并成功；该错误无业务数据影响。

六种业务 Event 均由实际业务操作发布，Core Delivery UI 向本地 Mock 实际发送一次。六条 Delivery 全部 succeeded，attempt_count=1，HTTP 200。对应 Event、Delivery、API Log、业务订单、Picking 和库存快照可互相追溯。

## 改动边界

本轮未修改业务代码、仓库配置或 API 契约；未访问真实客户系统；未通过 ORM/Shell 代替用户界面操作；未使用 ORM 创建订单、Picking 或库存。ORM 仅用于只读证据核验。

本轮没有重新运行 CC-08 已通过的 75 项全量自动化回归。项目负责人真实人工 HVR 未执行。本次 Codex 模拟 HVR PASS 不等同于真实人工验收或客户联调。

完整执行记录见[ATR-WD-CC-09](./ATR-WD-CC-09.md)及[CC-09 最终业务主链模拟 HVR 报告](../wd_api_platform/CC-09_Final_E2E_HVR_Report.md)。
