# CC-06：`wd_order_management` 订单与仓储作业

## 工作包信息

| 项目 | 内容 |
|---|---|
| 状态 | 实施完成，ATR/IHR 已提交评审 |
| 模块 | `wd_order_management` |
| 冻结基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |
| 依赖 | `wd_master_data`、`wd_api_integration_core`、Odoo 原生 `stock`、`mail` |
| 范围 | 入库、出库、移库、盘点订单；实际仓储作业；独立业务节点留痕；管理和作业界面 |
| 排除 | CC-07 标准入站 API、CC-08 Webhook 发布/投递、客户 Adapter、计费、Portal、复杂工作台 |

本文件记录 CC-06 的局部实施契约、实现和行为验证。遵循已冻结契约：不创建旧模块依赖；主数据引用 `wd_master_data`，库存事实使用原生 Stock；不在本 CC 实现标准 API 或 Webhook。

## 1. 模型与数据来源

- 使用独立模型 `wd.order.inbound`、`wd.order.outbound`、`wd.order.transfer`、`wd.order.stocktake` 及各自明细模型保存订单事实。
- 订单引用原生公司、项目、货主、仓库、产品、单位和收发类别。产品归属通过 `wd.master.owner.product` 校验，不复制产品主档。
- `wd.order.operation` 保存验货、上架、拣货下架、查验拣货、离仓、实际移库、盘点确认及取消等操作记录，记录操作用户、时间和关联原生 Picking。
- 一个入库单、出库单或移库单至多关联一张对应的原生 Incoming / Outgoing / Internal `stock.picking`；不创建额外备货、查验或虚拟库存移动。
- 托盘、Lot/SN、来源/目标位置和已记账库存以原生 `stock.quant.package`、`stock.lot`、`stock.move.line`、`stock.quant` 为准。不得以测试初始化或订单指令预置库存/已完成 Picking。
- 盘点订单记录盘点范围及实盘结果；盘点确认本身不执行库存调整。库存调整如未来需要，必须走 Odoo 原生库存调整流程。

## 2. 本 CC 的操作状态与库存时点

### 入库

1. 草稿订单确认后，操作员在订单上确认验货；系统保存 `inspection` 操作记录，不创建库存移动。
2. 验货完成后可创建唯一 Incoming Picking，明细以产品/单位/订单数量创建。操作员在原生 Picking 明细处理托盘 Package、Lot/SN 和实际数量。
3. 操作员通过 Odoo 原生 Picking 验证实际收货。只有该 Picking 完成时原生库存增加。
4. 在已完成 Picking 上确认上架完成，独立写入 `putaway` 操作记录并结束订单；不创建第二张 Picking 或重复入账。

### 出库

1. 确认订单后创建唯一 Outgoing Picking，并调用原生库存分配；预留不扣减物理库存。
2. 拣货下架与查验拣货分别确认、分别写操作记录，不另建 Picking，也不直接修改库存。
3. 操作员在同一 Picking 中处理实际托盘/Package、Lot/SN、源库位和数量，并使用 Odoo 原生 Picking 验证完成实际出库。此时库存只扣减一次。
4. 在已完成 Picking 上确认实际离仓，独立留痕；不再创建 Picking、不产生第二次库存扣减。

### 移库

移库订单行指定源库位、目标库位、产品和数量；作业员在唯一 Internal Picking 中处理 Lot/SN 与 Package，并通过原生 Picking 验证。验证时只发生一次真实库位移动，订单完成动作只留痕。

### 盘点

盘点订单包含产品/库位及可选 Lot、Package 范围。实盘数量独立录入并确认；系统显示可核对的账面物理量，但确认不修改 `stock.quant`、不创建 Picking 或库存调整。

## 3. 生命周期、权限及界面

- 新订单可编辑；确认后订单业务字段只读。仅当没有已经记录的仓储业务操作且关联 Picking 未完成时，允许取消；已完成实际 Picking 的订单不可取消。
- 所有业务按钮服务端检查当前订单状态、主数据关系和关联 Picking 状态；不依赖 View 的 readonly/invisible 作为唯一保护。
- `WD Order User` 可处理授权公司内订单及原生作业；`WD Order Manager` 管理业务配置和订单。访问同时受 Odoo ACL、Record Rule、Stock ACL 与多公司规则约束，不使用全局 `sudo()`。
- `WD Order Management` 菜单分别提供入库、出库、移库、盘点和只读操作记录列表/表单/搜索入口。表单显示业务状态、关联 Picking、订单明细和独立操作历史。
- Picking 使用 Odoo 原生库存界面确认托盘、Lot/SN、库位和实际数量；Order Management 不另造平行库存/托盘/SN 操作表。

## 4. 自动化与集成验收

验收通过实际 ORM 业务入口、原生 Picking 方法及新模块权限验证：

1. 三模块在隔离数据库安装，`wd_order_management` 只依赖 `wd_master_data`、`wd_api_integration_core` 与 Odoo 原生模块；未安装或引用旧定制模块。
2. 订单公司、项目、货主、仓库、产品 Owner Product 映射及收发类别关系正确；跨 Owner 产品不匹配被拒绝。
3. 入库验货前后不改变库存；创建未完成 Receipt 不改变库存；Lot/SN、Package move line 经真实 Incoming Picking 验证后进入对应 Owner/Location/Package/Lot quant；上架确认不产生第二次库存移动。
4. 出库预留和拣货/查验确认不减少物理库存；一个 Outgoing Picking 完成时扣减一次；离仓确认不二次扣减；Lot/SN、Package 和源库位可从实际作业行追溯。
5. Internal Picking 完成只改变源/目标库位的相应产品、Owner、Lot/SN 和 Package 数量；操作记录与 Picking 关联。
6. 盘点结果保存和确认不产生 Picking 或库存调整；读回 Quant 验证库存不变。
7. 订单取消、已完成 Picking、重复业务节点、权限拒绝和事务失败路径均验证无部分订单/库存副作用。
8. 隔离安装日志和 ORM 验证菜单、列表、表单、操作按钮及关联 Picking 定义已被 Odoo 加载；浏览器运行态烟雾检查本轮未获有效页面证据，未记为 PASS。本 CC 不执行完整模拟人工 HVR。

实际测试数据库、执行命令、ORM 前后值、Odoo 测试结果、模块升级和边界扫描记录在 [ATR-WD-CC-06](../implementation/ATR-WD-CC-06.md)；实现和未决项记录在 [IHR-WD-CC-06](../implementation/IHR-WD-CC-06.md)。

## 5. 明确留给后续工作包

- 本 CC 不实现入站 HTTP 路由、字段配置、API 业务键或标准 API Handler（CC-07）。
- 本 CC 不创建 Standard Event、Webhook Event/Delivery，不触发外部 HTTP（CC-08）。作业事实与操作记录提供后续事件所需的权威来源。
- 本 CC 不创建用户可绕过原生 Stock 的库存数量接口，不初始化虚假库存，不实现旧 WorldDepot 的费用、CMR、客户专属按钮或历史兼容逻辑。

## 6. 实施与验证结果

- 模块 `wd_order_management 18.0.1.0.2` 已在全新隔离数据库安装并运行定向回归。测试环境只安装三个本项目自定义模块及 Odoo 原生依赖；旧模块 `worlddepot`、`ginlong_apis` 未安装。ORM 核实的直接依赖为 `wd_master_data`、`wd_api_integration_core`、`mail`、`stock`。
- 7 个行为测试方法通过，覆盖 Incoming 实际入账、Outgoing 实际扣减、Internal 移库、Lot/Serial、Package 整托/拆托、盘点无库存副作用、货主产品映射、生命周期状态保护及普通作业用户审计记录权限。最终 Odoo 日志为 0 failed、0 error。
- 测试和实现细节、完整命令及证据映射见 [ATR-WD-CC-06](../implementation/ATR-WD-CC-06.md) 和 [IHR-WD-CC-06](../implementation/IHR-WD-CC-06.md)。未执行完整浏览器 HVR；最终业务主链验证仍属于 CC-09。
