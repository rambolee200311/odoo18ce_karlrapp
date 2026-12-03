# CC-05：wd_master_data 主数据管理

## 工作包信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed；ATR/IHR 评审通过 |
| 冻结基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0（Frozen） |
| 所属模块 | `wd_master_data` |
| 依赖 | Odoo 原生 `base`、`contacts`、`product`、`project`、`stock` |
| 范围 | 原生主数据扩展、货主产品关联、收发类别、主数据菜单/权限、隔离的可重复主数据示例数据 |
| 排除 | API Core、订单、Picking、库存、Package、Lot/SN、客户 Adapter、计费及 Integration Workbench |

本文件同时作为 CC-05 实施契约和执行记录。实施授权按项目负责人的 CC-05 指令执行；ATR/IHR 评审通过后，项目负责人已批准正式关闭 CC-05。

## 1. 设计决定

1. 直接使用 Odoo 原生 `res.company`、`res.partner`、`project.project`、`stock.warehouse`、`stock.location`、`product.category`、`product.template`、`product.product`、`uom.uom`、`stock.picking.type`、`stock.route` 和 `stock.rule`。公司、仓库、库位、产品、变体、单位、作业类型、路线及规则不另建同义表。
2. 在原生 Partner 上标识客户/货主并保存可选外部代码；在原生 Project 上关联客户、货主、仓库及可选项目代码。
3. 新增 `wd.master.owner.product` 仅表达“货主产品代码 → 原生产品变体”的业务关联。唯一键为 Owner + Owner Product Code，不复制产品主档；不同货主可分别使用相同产品代码。
4. 新增 `wd.master.document.category` 维护入库收货类别和出库发货类别；类别可选关联 Odoo 原生 `stock.picking.type`，并验证操作类型方向及公司一致。
5. Warehouse 的路线/规则/作业类型均由 Odoo 原生模型管理。标准主数据示例仓库采用原生单步收货和单步发货配置；内部移动使用原生 Internal Operation Type。该模块只维护配置，不执行库存移动。
6. 标准初始化数据放在 Odoo demo 数据集中，使用稳定 XML ID；可在启用 demo 的隔离库随模块安装，或由开发人员在已有开发库加载同一数据文件。数据不用于生产，只包含主数据，不包含订单、库存余额、Package、Lot/SN 或 Picking。Owner Product 映射初始化可重复；已有映射指向不同产品时明确失败，不静默覆盖。
7. `wd_master_data` 仅声明必要 Odoo 原生依赖，不依赖 `wd_api_integration_core`、`wd_order_management` 或任何旧定制模块。

## 2. 主数据字段与关系

| 原生/新模型 | 本 CC 管理内容 | 主要关联及约束 |
|---|---|---|
| `res.company` | 公司沿用 Odoo 公司档案 | 不新增公司副本 |
| `res.partner` | 客户标识/客户代码、货主标识/货主代码 | 客户代码、货主代码各自唯一；填写代码时必须启用对应角色 |
| `project.project` | 项目代码、客户、货主、默认仓库 | Owner/Customer 必须具有相应主数据角色；仓库公司须与项目公司一致 |
| `stock.warehouse` | 仓库名称、原生短代码、公司、路线配置 | 使用 Odoo 原生唯一性与仓库/库位生成机制 |
| `stock.location` | 原生库位及条码/层级/仓库关系 | 不增加位置类型或库存账 |
| `product.category` | 产品大类 | 使用 Odoo 原生分类层级 |
| `product.template` / `product.product` | 产品、变体、内部编码、单位及追踪方式 | 使用原生产品、变体、UoM 和 `tracking` |
| `wd.master.owner.product` | Owner-specific code 到原生变体的映射 | Owner + Code 唯一；Owner 必须为货主；产品目标必须存在 |
| `uom.uom` | 计量单位及类别/换算 | 完全使用 Odoo 原生单位及换算机制 |
| `wd.master.document.category` | Inbound Receipt / Outbound Delivery 类别 | Company + Direction + Code 唯一；可选的 Operation Type 方向必须匹配 |
| `stock.picking.type` | 收货、发货、内部移动作业类型 | 使用 Odoo 原生类型和仓库关联 |
| `stock.route` / `stock.rule` | 仓库路线和补货/移动规则 | 使用 Odoo 原生仓库配置，不在 Master Data 自创执行规则 |

## 3. 管理界面与权限

- 提供独立顶级菜单 `WD Master Data`，链接公司、客户、货主、项目、仓库、库位、产品大类、产品/变体、货主产品、单位、收发类别、作业类型、路线及规则；公司入口复用 Odoo 原生 Action，仅 Settings 管理员可见。
- 原生记录使用 Odoo 自带 Action/View/模型；自定义字段通过原生表单继承视图展示。
- `Master Data User` 可浏览标准主数据及货主产品/收发类别；`Master Data Manager` 可维护自定义关联并通过 Odoo 原生管理组维护原生主数据。具体 ACL 仍受原生模型权限、多公司规则和 Record Rule 约束。
- 本模块不添加跨公司全局 sudo，不绕过 Odoo 原生 ACL/Record Rule。测试必须验证用户与管理员的实际读写差异。

## 4. 标准主数据测试集

标准主数据以 Odoo demo XML 和稳定 XML ID 提供。全新隔离测试库可在安装模块时启用 demo 加载；已存在的开发库若创建时关闭 demo，则由开发人员通过 Odoo 模块数据加载器载入同一 XML。此数据只用于本地开发/测试，不用于生产：

- 两个客户、两个货主、两个项目和两个原生仓库；项目分别关联自己的客户、货主和默认仓库。
- 两个不同货主均使用相同的 Owner Product Code，但分别指向不同的原生产品变体。
- 产品覆盖普通库存、Lot Tracking、Serial Tracking；Unit 和 Category 均引用 Odoo 原生记录。
- 创建 Inbound/Outbound 两类业务类别；仓库由 Odoo 原生配置生成 Receipt、Delivery、Internal Operation Type、Route 与 Rule。
- 本模块不创建订单、库存余额、Package、Lot、库存移动或 Picking。整托/拆托和实际作业数据留给 CC-06/CC-09。Odoo 原生依赖的 demo 安装可能自带自己的测试库存/作业记录，须与 WDMD 样例分开识别。
- 所有 demo 记录通过稳定 XML ID 维护；映射初始化重复执行时不增加重复记录，也不改写已存在的非本模块数据。

## 5. 行为验收

自动化测试通过真实 Odoo ORM、菜单/权限元数据及原生模型协作验证：

1. 模块在只有 Odoo 原生依赖的隔离数据库中安装，依赖闭包不含 Core、Order Management、WorldDepot 或 Ginlong。
2. 原生 Partner 角色代码可保存并标准化空白；不同 Partner 角色代码不冲突，同一角色重复代码拒绝；角色代码未标记角色时拒绝。
3. Owner Product 可关联有效货主和原生产品变体；不同 Owner 同码映射成功，同一 Owner 同码冲突失败；非货主不可建立映射。
4. Project 的 customer/owner 角色和 warehouse 公司关系得到服务端校验；无效关系整笔保存失败。
5. 收发类别 Company + Direction + Code 唯一；关联 Operation Type 的方向错误或公司不匹配时拒绝。
6. 普通、Lot、Serial 商品的追踪属性来自 Odoo 原生字段；UoM、产品类别、仓库位置和操作类型均为原生对象。
7. Master Data User/Manager 的模型访问和菜单权限符合配置；User 可见主数据入口但不能创建 Owner Product、修改客户/货主身份字段或项目主数据关系；Manager 可维护这些字段及关联数据。
8. 标准 demo 数据齐全且可重复初始化；初始化只增加/更新自有 XMLID 数据，无订单或库存副作用。
9. 静态隔离检查确认 Manifest、imports、视图及模型均不调用旧客户模块。

## 6. 实施边界与结果

本 CC 不安装或修改现有 Core，不构造 WMS 订单及库存，不实现标准 API/Webhook。最终集成阶段将由三模块各自负责的数据集组合连续业务主链。

### 6.1 实施摘要

- 模块 `wd_master_data 18.0.1.0.4`：继承 Odoo 原生 Partner 和 Project；新增 Owner Product 与 Document Category 两个独立模型。仓库、库位、产品/变体、UoM、作业类型、路线与规则均使用原生模型。
- 顶层菜单为 `WD Master Data`，菜单树包含 22 个入口/分组；Companies 使用 Odoo 原生 Action，仅 Settings 管理员可见，未扩张 Master Data Manager 的系统权限。普通主数据用户有查看入口；自定义关联数据 ACL 为只读，主数据角色和项目关系字段由 Manager 写入。
- 标准数据集含 2 客户、2 货主、2 项目、2 仓库、4 产品/变体映射、2 收发类别；样例产品覆盖普通、Lot、Serial tracking。仓库使用原生 one-step receipt 与 ship-only delivery。
- 标准数据重复加载前后 XML ID 为 118，Owner Product 4 条、Document Category 2 条，其他受检模型计数不变。
- 本地 `odoo18ce_api` 已加载标准数据；ORM 核实 WDMD 主数据完整，库存量、Picking、Lot、Package 均为 0。

### 6.2 验证摘要

- 代码版本：`18.0.1.0.4`。
- 全新隔离库：`odoo18ce_wdmd_cc05_20261203_v8`，只安装 `wd_master_data` 及 Odoo 原生依赖；依赖列表为 `base, contacts, product, project, stock`，Core、Order Management、WorldDepot、Ginlong 均未安装/不存在。
- 定向 Odoo 安装及测试：6 个模块测试方法通过，`0 failed, 0 error(s)`。精确测试命令和逐项断言见 [ATR-WD-CC-05](../implementation/ATR-WD-CC-05.md)。
- 本地 8099 由 XML-RPC 完成安装/升级；新 ORM 会话确认数据库安装版本 `18.0.1.0.4`、主菜单和受限 Companies 菜单存在、服务返回 HTTP 200。Core 保持已安装；旧客户模块没有被安装。
- 静态 Python 编译、XML 解析及 ACL CSV 校验通过。8099 升级日志无 ERROR、CRITICAL、Traceback、ParseError 或 AssertionError。

### 6.3 结论与边界

CC-05 实现及自动化/组件集成验证通过，ATR/IHR 评审通过，已正式关闭。未执行完整浏览器 HVR；本 CC 的验收以隔离 Odoo 安装、实际 ORM 行为、ACL/菜单断言和 8099 升级为依据。CC-06 现在进入实施。
