# IHR-WD-CC-05：`wd_master_data` 主数据管理

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed；ATR/IHR 评审通过 |
| 模块 | `wd_master_data` |
| 版本 | `18.0.1.0.4` |
| 隔离测试数据库 | `odoo18ce_wdmd_cc05_20261203_v8` |
| 集成验证数据库 | `odoo18ce_api` |
| ATR | [ATR-WD-CC-05](./ATR-WD-CC-05.md) |
| 实施契约 | [CC-05 Master Data](../wd_api_platform/CC-05_Master_Data.md) |

## 实施摘要

CC-05 新建独立 Odoo 模块 `wd_master_data`，将正式主数据管理放在 Odoo 原生 Partner、Project、Warehouse、Location、Product/Variant、UoM、Operation Type、Route 和 Rule 上。仅新增两个业务关联模型：

- `wd.master.owner.product`：以货主与货主产品代码关联到原生 `product.product`，不复制产品主档；不同 Owner 可以使用相同代码。
- `wd.master.document.category`：维护 Inbound Receipt/Outbound Delivery 类别，可选关联原生 Operation Type，并校验方向及公司。

原生 Partner 增加客户/货主标识和业务代码；原生 Project 增加项目代码、Customer、Owner、默认 Warehouse 关联。业务角色和项目关系字段仅允许 Master Data Manager 维护；Master Data User 可查看菜单和关联数据，但不能写入受保护主数据字段或自定义关联记录。原生 ACL、Record Rule 和公司隔离继续生效。

顶层菜单 `WD Master Data` 通过原生模型窗口提供 22 项导航入口，覆盖公司、客户、货主、项目、仓库、库位、产品大类、产品/变体、Owner Product、单位、收发类别、作业类型、路线和规则。Companies 使用 Odoo 原生 Action，仅 Settings 管理员可见，未扩大 Master Data Manager 权限。

## 架构隔离

- Manifest 直接依赖仅有 `base`、`contacts`、`product`、`project`、`stock`。
- 全新独立安装数据库的 Odoo ORM 核验表明 Core 未安装、Order Management 不存在、`worlddepot` 和 `ginlong_apis` 未安装。
- `odoo18ce_api` 同时安装现有 Core，但 Master Data 的依赖清单仍只包含 Odoo 原生模块；两个自定义模块没有反向关系。
- 不继承、调用、查询或修改任何旧客户定制模块；未迁移历史数据。

## 标准测试数据

随模块 demo XML 提供可重复的两客户、两货主、两项目、两仓库、四种产品/Owner Product 对应及两个收发类别。两个不同货主下的同一 Owner Product Code 分别关联不同原生产品。产品追踪覆盖普通、Lot 和 Serial。两个仓库使用 Odoo 原生单步收货、单步发货和 Internal Operation Type。

模块不创建业务订单、库存余额、Picking、Package、Lot/SN 或库存移动。全新 Odoo 原生依赖 demo 库的库存数据与 WDMD 样例分开标识；WDMD 产品无 quant、无 WDMD Picking。当前集成开发库的 WDMD 数据初始化后，所有受检库存和执行记录仍为 0。

## 验证结论

- 全新独立数据库安装，测试模块闭包不包含旧客户模块或 API Core。
- 6 个 Odoo 行为测试方法全部通过，0 failed、0 error；包括角色码规范化/唯一性、Create/Write/批量唯一性、Owner Product 跨货主隔离、项目关联和公司校验、收发类别方向/公司校验、User/Manager 权限、菜单可见性、初始化重复运行及无库存作业副作用。
- Python 编译、XML 解析、ACL CSV 检查通过。
- 本地 8099 通过 XML-RPC 完成模块安装/升级；实际数据库版本确认 `18.0.1.0.4`，根菜单及受限 Companies 菜单 active，开发服务 `/web/login` 返回 200。
- 完整测试命令、ORM 记录计数、日志及各行为断言映射见 ATR。

## 遗留事项及边界

- CC-05 不交付订单处理、库存作业或业务 API/Webhook；CC-06 及后续工作包尚未开始。
- 没有执行完整人工浏览器 HVR；本 CC 不以完整业务链验收代替后续最终集成 HVR。
- 8099 服务保留运行，测试数据库保留审阅证据；没有提交或推送 Git。
- 中间测试运行出现的失败均为初始化调用条件或测试断言编写问题，已经修正；未将中间失败计为通过。最终结果以 ATR 所列 v8 隔离库为准。

## 结论

CC-05 已完成实现和本工作包要求的自动化/组件集成验证；ATR/IHR 评审通过，项目负责人批准正式关闭。本记录与 CC-05 契约状态同步为 **Closed**。
