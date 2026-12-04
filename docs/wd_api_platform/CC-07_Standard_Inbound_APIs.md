# CC-07：六个标准入站 API

## 工作包状态

| 项目 | 内容 |
|---|---|
| 状态 | Closed |
| 模块 | `wd_order_management` |
| 依赖 | 已关闭的 CC-01 至 CC-06 |
| 冻结基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |
| 范围 | IN01 入库单、IN02 出库单、IN03 移库单、IN04 盘点单、IN05 产品 Upsert、IN06 实际库存查询 |
| 排除 | Webhook 发布与投递（CC-08）、完整模拟人工 HVR（CC-09） |

本文件定义 CC-07 的局部请求契约、业务适配和行为验收。全部接口通过 Core Token、Endpoint/Scope 授权、Rate Limiter、Required/Type Validator、Idempotency（IN06 除外）、Error、API Log 及统一 Inbound Pipeline。Controller 只做 HTTP 接入和响应适配。

## 配置归属

IN01–IN06 的协议配置由 `wd_order_management` 提供，文件位于 `mymodules/wd_order_management/config/api_core/`：`registry.json`、`field_rules.json`、`idempotency_rules.json`。Core 继续提供与业务无关的配置加载、合并、校验及 Registry 同步能力；Core 自身 JSON 只保留 Core Token、Webhook Delivery 和通用幂等默认值，不包含 IN01–IN06 的业务定义。运行时 Registry 是协议配置的只读投影，运行管理字段仍按 Core 既有规则维护。

## 1. 通用 HTTP 契约

- JSON UTF-8，`POST`，`Content-Type: application/json`。
- 六个路由：
  - `IN01`：`/wd_api/v1/inbound-orders`
  - `IN02`：`/wd_api/v1/outbound-orders`
  - `IN03`：`/wd_api/v1/transfer-orders`
  - `IN04`：`/wd_api/v1/stocktake-orders`
  - `IN05`：`/wd_api/v1/products/upsert`
  - `IN06`：`/wd_api/v1/inventory/query`
- 身份认证使用 `Authorization: Bearer <access_token>`。写入接口还要求 `Idempotency-Key`；相同身份、Endpoint、范围及 Key 与相同报文重放时由 Core 返回原成功结果。IN06 为只读、repeatable，不要求该 Header，也不创建持久化幂等记录。
- Core Token 服务将请求的 `project_code` 与 API User 已授权 Project Scope 匹配；业务 Handler 再校验实际 Project、Owner、Warehouse、订单和产品归属。
- 成功 HTTP 200，响应形状为 `{"request_id":"...","data":{...},"replayed":false}`。错误使用 Core 统一 `error.code/category/message` 结构与对应 HTTP 状态；API Log 保存业务关联、双身份和完整诊断。不得依靠 HTTP 成功状态代替响应体业务结果。
- ORM 以 API User 绑定的 Execution User 执行，遵守 Odoo ACL、Record Rule 和多公司权限。Core 的通用认证身份不能替代业务对象范围检查。

## 2. 订单写入公共字段与动作

IN01–IN04 请求共同字段：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---:|---|
| `action` | string | 是 | `create`、`update` 或 `cancel` |
| `reference` | string | 是 | 调用方业务单号；在订单所属公司内唯一 |
| `project_code` | string | 是 | 必须是 API User 获准的项目 |
| `owner_code` | string | 是 | 必须与项目货主一致 |
| `warehouse_code` | string | 是 | 必须与项目仓库一致 |
| `order_date` | `YYYY-MM-DD` | 否 | 省略时使用 Odoo 当前业务日期 |
| `remark` | string/null | 否 | 订单备注 |
| `details` | array | create/update 时是 | create/update 至少一行；cancel 可省略 |

写入型 Payload 必须传新的 `Idempotency-Key` 表示一次新业务动作；同一 Key 仅用于原请求的安全重试。API 创建订单只保存业务指令，不确认订单、不创建 Picking、不记库存。update 和 cancel 由实际订单服务检查生命周期及已发生作业；已不允许修改/取消的订单会被拒绝并回滚。

### IN01 — Inbound Order

额外表头 `receipt_category_code`：入库类别代码；create 必填，update 可省略并保留原类别。

`details[]`：`product_code`（必填，须属于 Owner）、`quantity`（必填正数 decimal）、`remark`（可选）。

### IN02 — Outbound Order

额外表头 `delivery_category_code`：出库类别代码；create 必填，update 可省略并保留原类别。

`details[]` 与 IN01 相同。接口不创建 Picking、不预留库存、不扣库存；后续实际作业通过 Odoo 仓储业务流程执行。

### IN03 — Transfer Order

`details[]` 包含 `product_code`、正数 `quantity`、`source_location` 和 `destination_location`。两个库位都须是所选仓库内的内部库位，且不能相同。接口只创建移库指令，不移动库存。

### IN04 — Stocktake Order

`details[]` 包含 `product_code`、`location`、`counted_quantity`（decimal，可为 0）、可选 `lot_name`、`package_code` 及 `remark`。库位须在所选仓库范围内；Lot 必须属于该产品。接口只保存实盘指令/数据，不创建库存调整。

## 3. IN05 — Product Upsert

请求字段：`project_code`、`owner_code`、`product_code`、`product_name`、`uom_name`、`tracking` 均必填。`tracking` 取 Odoo 原生 `none`、`lot` 或 `serial`。产品业务键为 `(owner_code, product_code)`。新键创建产品模板/变体和货主产品映射；已有键更新原有映射关联产品名称、单位及 tracking，不重复创建映射。IN05 不需要仓库字段，不创建库存。

成功 `data` 返回 `owner_code`、`product_code`、`product_name`、`tracking` 和 `operation`（`created` 或 `updated`）。产品更新受 Execution User 的产品及 Owner Product ACL 约束。

## 4. IN06 — Physical Inventory Query

请求必填 `project_code`、`owner_code`、`warehouse_code`；`product_code` 可选。响应 `data` 返回同范围下 `project_code`、`owner_code`、`warehouse_code` 和 `items[]`。每项含 `product_code`、`product_name`、`uom_name`、`location_name`、可空 `package_code`、可空 `lot_name` 及 `quantity`。

数量是 Odoo `stock.quant.quantity` 汇总的已记账物理数量，包括已预留的部分；不使用可用量字段，不从物理数量扣减 reservation。仅查询当前公司、货主、项目仓库内部库位中具有有效货主产品映射的产品。查询不写业务记录、不改变库存、不持久化幂等响应。

## 5. 错误和事务

- `AUTH01/AUTH02`：Token/Endpoint/Scope 认证授权失败。
- `REQ01/TYP01`：静态必填或类型检查失败；具有 action 条件的明细必填在 Handler 写入前检查。
- `IDM01/IDM02/IDM03`：Core 幂等处理中/结果未知/Key 与 Payload 不一致。
- `RATE01`：超限；`BUS01`：业务规则拒绝；`CFG01/SYS01`：配置或系统故障。
- Required/Type 失败、业务对象不匹配、重复业务键、产品或类别不存在、库存查询范围冲突均不得产生部分业务写入或库存副作用。
- 订单写入及成功幂等记录随同一事务提交；Handler 失败时该事务回滚，失败 API Log 由 Core 的独立错误日志路径保存。

## 6. 行为验收

每个 API 必须通过真实本地 HTTP 路由调用，并检查响应、Execution User 的 `create_uid/write_uid`、API Log、业务 ORM 持久化和错误副作用。订单 API 还断言创建时不产生 Picking/库存变化；IN06 通过已完成的原生 Picking 产生物理库存，使用相同查询重复读取并确认无持久化幂等记录。覆盖非法 Token/Scope、缺失/错误类型、重复幂等请求、订单 create/update/cancel 状态限制、IN05 新增/更新和 IN06 reservation 不减少物理 quantity。

IN02、IN03、IN04 的 HTTP 行为测试均覆盖 create、update、cancel 顺序，并断言更新后的业务明细、最终 `cancelled` 状态和操作记录；对应证据见 [ATR-WD-CC-07](../implementation/ATR-WD-CC-07.md)。Core 配置加载器不包含订单 API 业务知识，且 Core 独立安装/测试基线继续有效。

实际执行数据库、命令、HTTP 断言、结果和边界见 [ATR-WD-CC-07](../implementation/ATR-WD-CC-07.md)；实施摘要见 [IHR-WD-CC-07](../implementation/IHR-WD-CC-07.md)。
