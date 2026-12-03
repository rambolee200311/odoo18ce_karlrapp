# IHR-WD-CC-06：订单管理及仓储作业

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | 实施完成；等待 Human Review |
| 模块 | `wd_order_management 18.0.1.0.2` |
| ATR | [ATR-WD-CC-06](./ATR-WD-CC-06.md) |
| 实施契约 | [CC-06 Order Management](../wd_api_platform/CC-06_Order_Management.md) |
| 基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |

## 实施内容

新建独立 `wd_order_management` 模块，提供四类订单及其明细：

- `wd.order.inbound` / `wd.order.inbound.line`
- `wd.order.outbound` / `wd.order.outbound.line`
- `wd.order.transfer` / `wd.order.transfer.line`
- `wd.order.stocktake` / `wd.order.stocktake.line`
- `wd.order.operation`：只追加的业务操作留痕，包含操作类型、操作时间、操作用户、公司及可选原生 Picking 关联

Manifest 仅依赖 `wd_master_data`、`wd_api_integration_core` 与 Odoo 原生 `mail`、`stock`。没有对 `worlddepot`、`ginlong_apis` 或其他旧定制模块形成运行时依赖、继承或调用。

### 业务行为

- 入库：订单确认 → 验货留痕 → 创建唯一 Incoming Picking → 由原生 Picking 完成实际收货及 Package/Lot/Serial 记录 → 上架独立留痕。只有 Picking 验证增加库存，上架不再次移动库存。
- 出库：创建并分配唯一 Outgoing Picking → 拣货下架、查验拣货各自确认留痕 → 原生 Picking 完成实际出库 → 离仓独立留痕。原生 Picking 验证前拒绝越过必要的拣货/查验节点；只有验证时扣减库存，离仓确认不重复扣减。
- 移库：一张 Internal Picking 执行真实库位移动，支持原生 Lot、Package 源/目标关联；完成按钮只留痕。
- 盘点：按 Owner、产品、库位及可选 Lot/Package 展示物理账面量、预留量、实盘量和差异。确认仅保存实盘事实，不创建 Picking、不调整 Quant。
- 订单产品行校验对应货主的 Owner Product 映射；订单与库存范围受公司、项目、仓库及 Odoo ACL/Record Rule 约束。
- 状态和作业阶段字段只读。模型拒绝直接创建/写入越级生命周期状态；经前置条件检查的业务按钮负责状态变化。作业记录不可改写/删除，并约束到对应业务事实。

### Backend 界面

交付 WD Order Management 菜单下的入库、出库、移库、盘点和仓库操作记录入口，包含列表、筛选、订单表单、明细、原生 Picking 打开按钮及只读操作历史。作业员通过 Odoo 原生 Picking 界面处理实际数量、源/目标库位、Lot/Serial 和 Package，不使用平行库存台账。

## 验证

在隔离三模块集成数据库 `odoo18ce_wdom_cc06_final_20261203` 安装/升级 `wd_order_management 18.0.1.0.2`。ORM 核验 Core、Master Data、Order Management 均已安装，旧客户模块未安装；依赖边界与冻结架构一致。

最终模块测试包含 7 个行为测试方法，覆盖单张实际 Picking 的物理库存效果、整托 Serial 出库、Lot 拆托/拆包出库、Lot 移库到目标 Package、盘点无库存副作用、Owner 关联、生命周期及作业日志保护、普通仓库用户操作身份。最终结果 0 failed、0 error。详情及中间失败历史见 ATR。

测试通过 Odoo 真实 ORM 入口及 Odoo 原生 `stock.picking.button_validate()` 执行库存移动；没有直接写 Quant，没有预置已完成 Picking。Python AST、XML 加载及 ACL 校验通过。

浏览器运行态烟雾检查未获得有效页面证据：现有标签页显示旧会话账号选择页，且任务环境访问 `127.0.0.1:8099/web/login` 返回连接拒绝。因此只确认隔离安装时 Odoo 成功加载菜单和 Views，不宣称浏览器运行态 UI 已验证；完整 UI 主链留给 CC-09。

## 未覆盖范围

- 未实现 CC-07 六个标准入站 API、CC-08 六个 Webhook、出站投递或客户协议适配。
- 未执行完整浏览器人工 HVR；最终业务连续主链由 CC-09 负责。
- 没有生产部署或 Git 提交/推送。

## 结论

CC-06 实施及本阶段自动化/组件集成验证完成，实施验收 **PASS**。当前交付状态为 **实施完成，等待 Human Review**；待负责人评审后更新项目关闭状态。
