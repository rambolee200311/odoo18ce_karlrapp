# Warehouse Partner API Contract

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | WAREHOUSE_PARTNER_API_CONTRACT_v1.0_Frozen.md |
| 版本 | v1.0 |
| 状态 | **Frozen** |
| 需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 技术设计依据 | [TDD v1.0 Frozen](TDD_Warehouse_Partner_Integration_v1.0_Frozen.md) |
| 兼容基线 | [Standard API & Webhook Contract v1.0 Frozen](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md) |
| 日期 | 2026-12-04 |

> 本文件冻结 Warehouse Partner 外部协议 v1.0，供接入方实现及 Developer Portal 发布。它不修改现有 Customer IN01–IN06 或六个 Webhook 对客契约。

## 1. 范围与术语

本契约覆盖 WH01–WH08。Customer 下达订单仍使用现有 Customer Integration；Customer 类型 API User 只调用 IN01–IN06，Warehouse Partner 类型 API User 只调用 WH01–WH08。既有 Customer API User 在 WPI 扩展升级时归类为 `customer`，保留原有 Endpoint/Scope 和请求行为。合作仓读取授权订单/库存、提交仓储事实；BeeSmart 按现有标准 Webhook 契约通知订阅 Customer System。

| 名称 | 说明 |
|---|---|
| Project Scope | Core `wd.api.core.scope` 中 `scope_type="project"`、`scope_key=Project.wd_code` 的标准授权范围 |
| Warehouse Partner API User | Core API User 扩展 `business_type=warehouse_partner`；通过已有 `scope_ids` 关联一个或多个 Project Scope，并授权 WH01–WH08。没有 WPI 专属重复授权表 |
| Order Reference | 四类订单的外部 `reference`，同一次查询必须另给 `order_type` 以确定业务模型 |
| Fact | 对已授权订单的一个完整实际作业节点提交；不表示直接写状态/库存的命令 |
| Operator | 请求中 `operator_code` 标识的实际现场操作人；与 API User、Execution User 不同 |
| Change Cursor | WH03 不透明同步位置；客户端只保存和回传，不解析内部值 |

## 2. 通用协议

### 2.1 身份、授权和范围

- 使用现有 API Core Token/Bearer 认证和统一 Inbound Pipeline。WPI 在 Core API User 上增加必填 `business_type`：`customer` 或 `warehouse_partner`。Customer 类型只能授权 IN01–IN06，Warehouse Partner 类型只能授权 WH01–WH08；类型与 Endpoint 不匹配返回 `AUTH02`。两类 API User 继续使用同一套 Core API User、Endpoint、`scope_ids` 与 `endpoint_ids`，不新增授权关系模型。请求携带 `Authorization: Bearer <token>`；API User、Execution User、Endpoint 和匹配 scope 由 Core 解析，身份不从请求体读取。
- 每个 API 请求必须指定且只指定一个 `project_code`。它作为 `scope_type=project` 的 scope reference 交给 Core；请求只有在该 API User 已关联并获 WH Endpoint 授权的有效 Scope 下才可执行。多项目 Partner 按 Project 分别调用。
- BeeSmart 用 Project 实际 `wd_code`、Owner、默认 Warehouse、Company 及订单/库存真实关系再次授权。`owner_code` 和 `warehouse_code` 从 Project 解析并在响应中回传；客户端不得指定它们来扩权。
- `project_code` 未授权时返回 Core 授权错误。项目、订单、产品、Lot、Package 或 Location 的归属不匹配时拒绝处理，响应不泄露越权对象详情。
- ORM 使用该 API User 配置的 Execution User。Fact 另行提交现场 `operator_code` 和 `operation_time`。Core `api_user_id`、`execution_user_id` 和系统 `received_at` 由 BeeSmart 记录。

### 2.2 编码、时间、数量和幂等

- 请求和响应为 UTF-8 JSON；查询参数按 URL 编码。时间统一使用 RFC 3339 带时区值，例如 `2026-12-04T13:45:00+08:00`；BeeSmart 规范化存储为 UTC。
- `product_code` 是 Owner Product 的外部产品代码，解析到已有 Odoo `product.product`；数量使用该产品的默认计量单位，响应以 `uom_name` 表示。v1.0 不执行请求级 UoM 换算。
- `lot_name` 对应实际 Odoo Lot/Serial 记录；序列追踪商品按每序列一条明细且数量为 1。入库 putaway 可在正式 Incoming 流程创建所需 Odoo Lot/Serial 和 Package；出库/移库的 Lot/Serial、Package 必须匹配目标范围内已有库存身份。`location`、`source_location`、`destination_location` 复用现有业务语义：唯一匹配当前 Warehouse 树内的内部 Location `complete_name`。
- 所有 WH05–WH08 写请求必须携带 1–128 个可见 ASCII 字符的 `Idempotency-Key` Header。Core 按 Endpoint、方向、API User、授权 Scope 和该 Key 建立幂等身份；相同 Key/同一语义请求返回已保存结果，不重复生成操作、库存移动或 Event；同一范围同 Key 的不同内容返回 `IDM03`。当前 Core 入站幂等记录无自动 TTL，v1.0 不承诺 Key 自动过期；不得把 Key 当作 Fact 更正/撤销手段。
- GET 请求只读，不要求 Idempotency-Key，不改变订单状态、库存或操作历史。
- 所有列表分页的 `page_size` 默认 100、范围 1–500；Cursor 为不透明字符串，不能被客户端计算或编辑。

### 2.3 公共字段校验规则

| 字段 | 固定类型与约束 | 依据 |
|---|---|---|
| `project_code` | string，1–40 字符 | Master Data `project.project.wd_code` 长度 |
| `reference` | string，1–100 字符 | 现有 Customer 订单 Contract 约束 |
| `operator_code` | string，1–100 字符，必填；标识一名现场自然人 | 合作仓人员稳定标识 |
| `operation_time` | RFC 3339 datetime，必须有 offset | 现场发生时间；与服务端 `received_at` 区分 |
| `product_code` | string，1–100 字符 | 现有 Owner Product `owner_product_code` |
| `quantity` / `counted_quantity` | decimal，precision 16、scale 4；计数可为 0，其他实际数量必须大于 0 | 复用现有 API 数量精度与 Odoo Product UoM |
| `lot_name` / `package_code` | string；入库 putaway 可创建缺失对象，出库/移库/盘点须按目标公司、产品、Project Warehouse 匹配现有对象 | 复用 Odoo Lot/Package 业务身份 |
| `location` 等位置字段 | string，使用 Odoo `stock.location.complete_name` 精确匹配 | 复用现有内部库位解析语义 |
| `details` | array；Fact 节点需要实物/实盘明细时至少 1 行；每行 `product_code` 必填 | 禁止空 Fact 或无产品的库存处理 |

### 2.4 Core 响应和错误

所有成功请求返回 HTTP 200。成功响应沿用 Core Inbound Envelope：

```json
{
  "request_id": "<Core-generated request id>",
  "data": {},
  "replayed": false
}
```

`replayed` 由 Core 表示幂等重放；GET 通常为 `false`。错误沿用 Core 公共结构 `{"error":{"code":"...","category":"...","message":"..."}}`，不得包含堆栈、Secret 或内部诊断。代码以已冻结 Core `errors.json` 为准，适用类目如下：

| HTTP | Core Code | Core category | Core message（英文公开模板） | WPI 用途 |
|---:|---|---|---|---|
| 400 | `REQ01` | `validation` | `Required fields are invalid: {fields}` | 缺少必填字段 |
| 400 | `TYP01` | `validation` | `Field types are invalid: {fields}` | 类型、格式或范围错误 |
| 400 | `BUS01` | `business` | `The business operation was rejected.` | 生命周期、库存、业务对象、Fact 或 WH03 游标业务拒绝 |
| 401 | `AUTH01` | `authentication` | `Authentication failed.` | Token 无效/缺失/过期/撤销 |
| 403 | `AUTH02` | `authorization` | `The API identity is not authorized for this endpoint or scope.` | Endpoint、身份类型、Project Scope、Execution User 或对象授权拒绝 |
| 409 | `IDM01` | `idempotency` | `The request is already being processed or has already been applied.` | 幂等请求处理中或 Core 配置要求拒绝重复 |
| 409 | `IDM02` | `idempotency` | `The remote result is unknown; manual reconciliation is required.` | Core 将幂等状态标记为 UNKNOWN 时 |
| 409 | `IDM03` | `idempotency` | `The payload changed for an existing stable event.` | 同一幂等 Key 的请求内容变化；沿用 Core 当前标准文案 |
| 429 | `RATE01` | `rate_limit` | `The request rate limit has been exceeded.` | Core 限流 |
| 500 | `RATE02` | `internal` | `The rate limit service is unavailable.` | Core 限流服务不可用 |
| 500 | `RATE03` | `configuration` | `The rate limit configuration is invalid.` | Core 限流配置错误 |
| 500 | `SYS01` | `internal` | `The service could not complete the request.` | 安全内部执行错误 |
| 500 | `CFG01` | `configuration` | `A required API configuration is invalid.` | 必要 API 配置错误 |

WH03 过期/无效/查询条件不匹配游标固定返回 `BUS01`，响应不附带新游标；客户端必须按第 9.3 节重新执行全量同步。

## 3. WH01–WH04 只读 API

基础路径固定为 `/wd_api/v1/warehouse-partner`。GET 的 `project_code` 是必填授权参数。所有结果受当前 Project Scope 限制。

| 编号 | Method / Path | 查询参数 | 说明 |
|---|---|---|---|
| WH01 | `GET /inventory` | `project_code` 必填；`product_code`、`location`、`lot_name`、`package_code` 可选；`page_size`（默认 100、最大 500）、`cursor` 用于分页 | 返回该 Project 对应 Owner + Warehouse 内的已记账物理库存 |
| WH02 | `GET /inventory/item` | `project_code`、`product_code`、`location` 必填；`lot_name`、`package_code` 可选 | 用产品、内部 Location、Lot、Package 维度定位一个库存明细。省略 Lot/Package 表示未指定该维度，不得扩大到其他 Project/仓库 |
| WH03 | `GET /orders` | `project_code` 必填；`order_type` 可选；`sync_mode`、`cursor`、`page_size`、`page_cursor` 依同步模式使用 | 四类订单全量/增量列表，详情见第 4 节 |
| WH04 | `GET /orders/item` | `project_code`、`order_type`、`reference` 必填 | 返回一个授权订单当前记录和允许公开的作业状态/实际记录摘要 |

### 3.1 WH01 Inventory List 数据

响应 `data` 固定结构：

```json
{
  "project_code": "PRJ-001",
  "owner_code": "OWN-001",
  "warehouse_code": "WH-A",
  "items": [
    {
      "product_code": "SKU-001",
      "product_name": "Example Product",
      "uom_name": "Units",
      "location_name": "WH-A/Stock/A-01",
      "lot_name": null,
      "package_code": "PALLET-01",
      "quantity": 12.0
    }
  ],
  "next_cursor": null
}
```

库存是 Odoo `stock.quant` 上已记账的物理数量，不扣除 reserved quantity。`items` 按产品、Location、Package、Lot 稳定排序；数量相同维度的 Quants 合并为一条。Core scope 每请求只选一个 Project；若同一 Owner/Warehouse 关联其他 Project，同一实物库存会按共享的 Owner + Warehouse 口径返回，合作仓不得把重复读取结果累加。

### 3.2 WH02 Single Inventory

`data.item` 返回和 WH01 相同的库存字段。若该组合无库存，返回成功且 `item: null`；不因查询不存在的库存创建记录。查询匹配仅限请求 Project 解析出的 Owner、Warehouse 与 Warehouse 内部 Location。省略 `lot_name`/`package_code` 表示仅匹配无 Lot/无 Package 维度，不作为模糊条件。

### 3.3 WH04 Single Order

`data.order` 固定包含第 9.2 节定义的 `order_type`、`reference`、`order_number`、`project_code`、`owner_code`、`warehouse_code`、`order_date`、`state`、`remark`、`planned_lines[]` 和 `operations[]`。订单快照字段及四类共用的订单行字段见第 9 节。

订单读取不得改变 `state`、作业状态、库存或 Event；修改/取消仍由现有生命周期约束决定。

## 4. WH03 Order List / 增量同步

### 4.1 全量初始化

调用 `GET /orders?project_code=...&sync_mode=full&page_size=...` 启动初始同步。响应包含稳定排序的当前订单页、`page_cursor` 和 `change_cursor`。全量分页以订单类型和稳定业务记录顺序继续；最后一页 `page_cursor` 为 `null`。客户端完成全部全量页后，以 `change_cursor` 开始增量同步。

首次全量请求在 Project 事务性 Change Counter 上建立高水位基线。全量遍历期间提交的新增、修改或取消都取得高于该水位的 Journal Sequence，因此即使部分记录也出现在全量页，后续增量仍会补齐其变更，不会静默丢失。全量页允许和后续增量有重复订单；客户端按 `change_id`/订单当前快照幂等覆盖。

### 4.2 增量查询

调用 `GET /orders?project_code=...&sync_mode=delta&cursor=...&page_size=...`。响应：

```json
{
  "project_code": "PRJ-001",
  "changes": [
    {
      "change_id": "opaque-or-stable-id",
      "change_type": "created",
      "change_time": "2026-12-04T05:45:00Z",
      "order_type": "inbound",
      "reference": "IN-10001",
      "order": {}
    }
  ],
  "next_cursor": "opaque-cursor",
  "has_more": false
}
```

`change_type` 为 `created`、`updated` 或 `cancelled`。新增/修改事件携带对应时点的订单可见快照；取消返回保留身份的 tombstone（至少含 Project、订单类型、reference、order_number、当前取消状态和变更身份），不得因当前订单状态筛选而消失。每条变化保留稳定唯一 `change_id`，客户端按 Cursor 顺序应用；重复读取同一 Cursor 可返回相同记录，不得因重试跳过未确认页。

`next_cursor` 只推进到本页最后一个已返回 change。继续分页或下次轮询时传回该值。Change Journal 按 Project 独立顺序，Scope 撤销后下一次请求拒绝，Cursor 不提供绕过授权的能力。Cursor 过期时明确返回错误并要求重新全量同步，不静默定位到最新变化。游标自签发起 7 天有效；Order Change Journal 保留 30 天，覆盖游标有效期。游标过期或对应数据因保留清理不可用时返回 `BUS01`，客户端按第 9.3 节恢复。

### 4.3 排序与并发保证

TDD 冻结每 Project 使用事务性 Counter 行锁分配序号并写 Journal，行锁持有至订单变更事务提交/回滚；WH03 按该序号稳定分页。数据库 `nextval`、`write_date` 或只查询当前订单不能替代该保证。Change Journal 覆盖四类订单主记录、业务可见订单行的增删改及取消；chatter/无业务影响的系统字段变化不产生 change。失败业务事务不得留下游标或变化记录。

## 5. WH05–WH08 Fact API

### 5.1 共用 JSON

以下字段适用于所有 Fact 请求，另加节点所需 `details`：

| 字段 | 必填 | 语义 |
|---|:---:|---|
| `project_code` | 是 | 唯一 Project Scope Key；必须匹配 Core 已授权 Scope |
| `reference` | 是 | 外部订单引用；与 Endpoint 对应订单类型组合定位 |
| `operation_code` | 是 | 该 API 允许的作业节点代码；不接受任意状态值 |
| `operator_code` | 是 | 合作仓内可回查到实际自然人的稳定人员标识；不得等于 API User 技术身份作为替代 |
| `operation_time` | 是 | 实际节点发生时间，RFC 3339 带偏移 |
| `details` | 按节点 | 实际产品/数量/追踪/库位等；仅允许一次完整节点事实 |

API User 和 Execution User 从 Core 认证上下文读取，系统在请求到达时生成 `received_at`。成功 `data` 完整字段为 `order_type`、`reference`、`order_number`、`operation_code`、`operation_ref`、`operator_code`、`operation_time`、`received_at`、`state`、`picking_name`。不得接受客户端传入 API User、Execution User、`received_at`、库存数量余额或订单状态。

### 5.2 节点定义与实际明细

| API / 节点 | `operation_code` | 实际明细约定 | BeeSmart 动作及库存效果 | 标准事件 |
|---|---|---|---|---|
| WH05 Inbound Fact / 验货 | `inspection` | `details[]`: `product_code`, `quantity`；按追踪要求提供 `lot_name`，`package_code` 可空 | 保存验货事实并调用 `action_inspection_complete()`；不建 Picking、不记库存 | `inbound.received` |
| WH05 Inbound Fact / 上架 | `putaway` | `details[]`: `product_code`, `quantity`, `destination_location`, `lot_name`（跟踪要求），`package_code`；Incoming Picking source Location 沿用已配置 Operation Type | 构造实际 Incoming Picking/Move Lines，目标位置采用事实明细，调用 Odoo 原生 Validate，再调用 `action_putaway_complete()`；一次入账，不要求人工二次 Validate | `inbound.completed` |
| WH06 Outbound Fact / 拣货下架 | `pick_down` | `details[]`: `product_code`, `quantity`, `source_location`（实际拣货内部位），按需提供 `lot_name`、`package_code`；Destination 沿用已配置 Picking Type Location | 创建/复用订单唯一 Outgoing Picking，写实际 Move Lines 并调用 `action_pick_down_complete()`；仅分配/记录，不扣库存 | 无独立 Event |
| WH06 Outbound Fact / 查验拣货 | `pick_check` | 必须提交 `details[]` 表示本节点确认后的实际产品、数量、库位、Lot/SN、Package | 与拣货 Picking 明细核对并更新尚未 Validate 的实际行，记录操作后调用 `action_picking_inspection_complete()`；不扣库存 | `outbound.prepared` |
| WH06 Outbound Fact / 离仓 | `departure` | 不提交重复商品行；引用同一订单已确认的 Picking 明细 | BeeSmart 自动 Validate 原生 Outgoing Picking 并调用 `action_departure_complete()`；实际数量扣减一次，不要求人工二次 Validate | `outbound.shipped` |
| WH07 Transfer Fact / 移库完成 | `transfer_complete` | `details[]`: `product_code`, `quantity`, `source_location`, `destination_location`, 追踪要求的 `lot_name`、`package_code` | 创建/复用唯一 Internal Picking，以实际行 Validate 后调用 `action_transfer_complete()`；实际来源/目标库存各移动一次 | `transfer.completed` |
| WH08 Stocktake Fact / 盘点完成 | `stocktake_complete` | `details[]`: `product_code`, `counted_quantity`, `location`, 按追踪要求的 `lot_name`、`package_code` | 将完整结果写到现有盘点明细并调用 `action_confirm_results()`；只确认实盘，不自动调整库存 | `stocktake.completed` |

产品必须映射该 Project 的 Owner Product；数量为正值，盘点量可为零但不得为负。Lot/SN 必须属于对应产品；serial 跟踪按一序列一条、数量为 1。Partner 提供的 Location 必须唯一匹配 Warehouse 内部位置；移库 source/destination 必须不同。入库 source Location 和 Picking Type 默认位置由 Warehouse Operation Type 提供，Partner 提交实际上架目标 Location。出库和移库的 Package 必须匹配目标库存中已有 Package；入库 putaway Fact 可在正式 Incoming 收货流程中创建不存在的 Lot/SN 与 Package，并在同一事务内把实际身份写入 Picking 行。跨公司或不属于该业务范围的既有 Package 拒绝。

非库存作业节点的 details 作为 Operation Fact 快照保留；有 Picking 的节点以 Odoo Move Line 保存最终可执行实物明细，并在 `wd.order.operation` 保存本次提交快照。盘点使用现有 `wd.order.stocktake.line`。有效 Fact、操作审计、必要库存处理、Event 和匹配 Delivery 同一业务事务提交。Business Service 完成全部验证/操作；HTTP 成功不要求用户再去 UI Validate/Confirm。

### 5.3 路径与响应

| 编号 | Method / Path | 可用节点 |
|---|---|---|
| WH05 | `POST /wd_api/v1/warehouse-partner/inbound-facts` | `inspection`、`putaway` |
| WH06 | `POST /wd_api/v1/warehouse-partner/outbound-facts` | `pick_down`、`pick_check`、`departure` |
| WH07 | `POST /wd_api/v1/warehouse-partner/transfer-facts` | `transfer_complete` |
| WH08 | `POST /wd_api/v1/warehouse-partner/stocktake-facts` | `stocktake_complete` |

成功返回 Core Envelope，`data` 表示本次已完成的操作节点。重复同一 Idempotency-Key 返回 Core 定义的幂等响应，不得再次更新 Picking、库存、operation 或 Event。节点顺序、订单当前生命周期或对象授权不满足时按 `BUS01`/`AUTH02` 拒绝并保证无部分业务提交。

## 6. 标准 Webhook 与闭环

Warehouse Partner API 只接收 WH01–WH08 HTTP 请求和 Fact 响应，不是 Webhook 接收方。业务达到既有触发点后，由 BeeSmart 通过 Core Event/Outbox/Delivery 向已匹配订阅的 Customer System 发送现有 Webhook：

| Event Code | 业务事实 |
|---|---|
| `inbound.received` | 入库验货完成 |
| `inbound.completed` | 入库上架完成 |
| `outbound.prepared` | 查验拣货完成 |
| `outbound.shipped` | 实际离仓确认 |
| `transfer.completed` | 实际移库完成 |
| `stocktake.completed` | 实盘结果确认完成 |

Webhook Payload、Subscription、投递结果、未知状态和重试仍遵循 Standard API/Webhook Contract v1.0。业务事务回滚时不得发送；事务提交后的投递失败不撤销 Fact、Picking 或库存处理。

## 7. 技术错误与业务拒绝

- 非法 JSON、Required/Type 错误由 Core Validator 返回 `REQ01`/`TYP01`。
- 订单/节点状态不允许、产品未映射、错误 Lot/Package/Location、库存不足或原生 Picking 验证失败返回 `BUS01`，不留下部分事实/库存/Event。
- Project Scope、订单归属、Execution User ACL、Owner/Warehouse 对象范围不通过返回 `AUTH02`。
- 订单查询越权与单笔对象越权响应须避免暴露对象数据；HTTP 映射一致遵循 Core 错误配置。
- 过期 WH03 cursor 必须区分为客户端可恢复的同步错误；本版暂映射 `BUS01`，专用错误码待接口评审。

## 8. 版本及兼容

路径固定使用 `/wd_api/v1/warehouse-partner/` 并在发布时固定版本。字段新增采用可向后兼容规则；字段移除、节点语义变化、分页/Cursor 不兼容改动须发布新契约版本。该版本规则不影响现有 Customer API/Webhook v1.0。

## 9. 冻结协议字段、响应与示例

以下为 WH01–WH08 的完整外部字段、必填规则、固定响应和示例。Core 统一 Envelope、错误码和本节字段共同构成 v1.0 协议；不得将字段或业务语义留给 CC 临时决定。

### 9.1 公共数据类型及字段规则

| 字段 | 类型/规则 |
|---|---|
| `project_code` | string，1–40 字符；必填，映射已授权 Core `project` Scope。每次调用只允许一个 Project |
| `order_type` | enum：`inbound`、`outbound`、`transfer`、`stocktake` |
| `reference` | string，1–100 字符；在 Project 与 `order_type` 范围内定位订单 |
| `state` | enum：`draft`、`confirmed`、`done`、`cancelled`（当前订单业务状态） |
| `product_code` | string，1–100 字符；解析至 Project Owner 的启用产品映射 |
| `operator_code` | string，1–100 字符；Fact 必填，标识现场实际操作人员 |
| `operation_time` | RFC 3339 datetime，必须携带 UTC offset；Fact 必填，服务端规范化为 UTC |
| `quantity` / `counted_quantity` | decimal，precision 16、scale 4；除盘点量允许为 0 外必须大于 0，不得为负 |
| `lot_name` | string，1–100 字符或 null；Lot-tracked/Serial-tracked 产品按产品追踪规则必填。Serial 每个序列单独一行且 quantity=1 |
| `package_code` | string，1–100 字符或 null |
| Location 字段 | string，1–255 字符；使用目标 Warehouse 内唯一匹配的 `stock.location.complete_name` |
| `page_size` | integer，默认 100，范围 1–500 |

JSON number 数量不可使用千位分隔符。产品数量以该产品默认 UoM 表示；v1.0 不支持请求时换算 UoM。Fact `details` 每项都必须含该节点要求的产品及实际数量字段。只允许规定字段；客户端不得提交 `api_user`、`execution_user`、`received_at`、库存余额、订单状态或 Picking 状态。

### 9.2 WH01–WH04 请求与响应 Schema

所有成功响应均使用 Core Envelope：`request_id:string`、`data:object`、`replayed:boolean`。下列字段列出 `data` 完整业务结构。

| API | Request 字段及必填规则 | Response `data` 字段 |
|---|---|---|
| WH01 `GET /inventory` | Query 必填 `project_code`；可选 `product_code`、`location`、`lot_name`、`package_code`；可选 `page_size`、`cursor` | `project_code`、`owner_code`、`warehouse_code`、`items[]`、`next_cursor`。每个 item 含 `product_code`、`product_name`、`uom_name`、`location_name`、`lot_name`、`package_code`、`quantity` |
| WH02 `GET /inventory/item` | Query 必填 `project_code`、`product_code`、`location`；可选 `lot_name`、`package_code` | `project_code`、`owner_code`、`warehouse_code`、`item`（WH01 同结构 object 或 null） |
| WH03 `GET /orders` | Query 必填 `project_code`、`sync_mode`（`full`/`delta`）；可选 `order_type`、`page_size`；`full` 首次不带 Cursor，后续只带 `page_cursor`；`delta` 必须带 `cursor` 且不得带 `page_cursor` | full：`project_code`、`orders[]`、`page_cursor`、`change_cursor`；delta：`project_code`、`changes[]`、`next_cursor`、`has_more` |
| WH04 `GET /orders/item` | Query 必填 `project_code`、`order_type`、`reference` | `order` object，字段见本节下方订单 Schema |

订单 Schema 固定为：

```json
{
  "order_type": "inbound",
  "reference": "IN-10001",
  "order_number": "IN/2026/000078",
  "project_code": "PRJ-001",
  "owner_code": "OWN-001",
  "warehouse_code": "WH-A",
  "order_date": "2026-12-04",
  "state": "confirmed",
  "remark": null,
  "planned_lines": [
    {"product_code": "SKU-001", "product_name": "Example Product", "planned_quantity": 10.0, "uom_name": "Units"}
  ],
  "operations": [
    {"operation_code": "inspection", "operation_time": "2026-12-04T05:45:00Z", "operator_code": "OP-17", "details": [
      {"product_code": "SKU-001", "quantity": 9.0, "uom_name": "Units", "lot_name": "LOT-26-01", "package_code": "PALLET-01", "source_location": null, "destination_location": null}
    ]}
  ]
}
```

`planned_lines` 始终保留订单计划量；`operations` 仅包含已成功提交的实际节点记录。`operations[].details` 中字段完整集合为 `product_code`、`quantity`、`uom_name`、`lot_name`、`package_code`、`source_location`、`destination_location`、`counted_quantity`、`location`；不适用于该节点的字段为 null 或省略。取消变化的订单快照为 tombstone，含 `order_type`、`reference`、`order_number`、`project_code`、`owner_code`、`warehouse_code`、`state:"cancelled"`、`change_id`、`change_time`，不附带无关明细。

WH01 示例：

```http
GET /wd_api/v1/warehouse-partner/inventory?project_code=PRJ-001&product_code=SKU-001&page_size=100
Authorization: Bearer <access_token>
```

```json
{"request_id":"req-1001","data":{"project_code":"PRJ-001","owner_code":"OWN-001","warehouse_code":"WH-A","items":[{"product_code":"SKU-001","product_name":"Example Product","uom_name":"Units","location_name":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01","quantity":9.0}],"next_cursor":null},"replayed":false}
```

WH02 示例：

```http
GET /wd_api/v1/warehouse-partner/inventory/item?project_code=PRJ-001&product_code=SKU-001&location=WH-A%2FStock%2FA-01&lot_name=LOT-26-01
Authorization: Bearer <access_token>
```

```json
{"request_id":"req-1002","data":{"project_code":"PRJ-001","owner_code":"OWN-001","warehouse_code":"WH-A","item":{"product_code":"SKU-001","product_name":"Example Product","uom_name":"Units","location_name":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01","quantity":9.0}},"replayed":false}
```

WH04 示例：

```http
GET /wd_api/v1/warehouse-partner/orders/item?project_code=PRJ-001&order_type=inbound&reference=IN-10001
Authorization: Bearer <access_token>
```

```json
{"request_id":"req-1004","data":{"order":{"order_type":"inbound","reference":"IN-10001","order_number":"IN/2026/000078","project_code":"PRJ-001","owner_code":"OWN-001","warehouse_code":"WH-A","order_date":"2026-12-04","state":"confirmed","remark":null,"planned_lines":[{"product_code":"SKU-001","product_name":"Example Product","planned_quantity":10.0,"uom_name":"Units"}],"operations":[]}},"replayed":false}
```

### 9.3 WH03 全量/增量游标、示例与恢复

WH03 全量首请求在线性化基线时读取 Project Counter 高水位 `H`，返回该 Project 当前全部订单状态（包括 `cancelled`）的订单页及绑定 `H` 的 `change_cursor`。订单页稳定按 `order_type`、订单号排序，后续用 `page_cursor` 继续。全量期间发生的任何订单新增、业务修改或取消，其 Journal 序号均大于 H，客户端完成全量页后从 H 开始增量；全量和增量出现相同订单时按最新 `change_id`/快照幂等覆盖。

```http
GET /wd_api/v1/warehouse-partner/orders?project_code=PRJ-001&sync_mode=full&order_type=inbound&page_size=100
Authorization: Bearer <access_token>
```

```json
{"request_id":"req-1003","data":{"project_code":"PRJ-001","orders":[{"order_type":"inbound","reference":"IN-10001","order_number":"IN/2026/000078","project_code":"PRJ-001","owner_code":"OWN-001","warehouse_code":"WH-A","order_date":"2026-12-04","state":"confirmed","remark":null,"planned_lines":[{"product_code":"SKU-001","product_name":"Example Product","planned_quantity":10.0,"uom_name":"Units"}],"operations":[]}],"page_cursor":null,"change_cursor":"<opaque-full-baseline>"},"replayed":false}
```

后续 full 页请求传回 `page_cursor`，不可再带 `cursor`。完成全量后调用 delta：

```http
GET /wd_api/v1/warehouse-partner/orders?project_code=PRJ-001&sync_mode=delta&order_type=inbound&page_size=100&cursor=<opaque-full-baseline>
Authorization: Bearer <access_token>
```

```json
{"request_id":"req-1005","data":{"project_code":"PRJ-001","changes":[{"change_id":"PRJ-001:204","change_type":"updated","change_time":"2026-12-04T06:00:00Z","order":{"order_type":"inbound","reference":"IN-10001","order_number":"IN/2026/000078","project_code":"PRJ-001","owner_code":"OWN-001","warehouse_code":"WH-A","order_date":"2026-12-04","state":"confirmed","remark":null,"planned_lines":[{"product_code":"SKU-001","product_name":"Example Product","planned_quantity":10.0,"uom_name":"Units"}],"operations":[]}}],"next_cursor":"<opaque-after-204>","has_more":false},"replayed":false}
```

`change_type` 仅为 `created`、`updated`、`cancelled`。每个 change 有不可重复的 `change_id`、UTC `change_time` 和完整可读取订单快照；取消保留 tombstone。Cursor 绑定 API User 当前有效 Project Scope、`project_code`、`sync_mode`、`order_type`（含“全部”的空值）及 `page_size`。条件不一致、格式非法、被篡改或授权撤销均返回 `BUS01` 或 `AUTH02`，不返回部分数据。

所有 full `page_cursor`、full `change_cursor` 和 delta `next_cursor` 自签发起 7 天有效。每次成功 delta 响应发出的新 `next_cursor` 重新起算 7 天；已签发 Cursor 不续期。Order Change Journal 数据保留 30 天。因而客户端至少每 7 天完成一次有效 delta 拉取；任何 Cursor 过期、Journal 已清理或 full 扫描超过 7 天，客户端必须废弃旧游标并从 full 首请求重新同步，不得把旧游标改成最新位置。新 full 的高水位保证同步期间变更仍可从后续 delta 取得。Cursor 错误返回 Core `BUS01`，响应不附带恢复 Cursor。

### 9.4 WH05–WH08 Fact 请求/响应与七节点字段

所有 Fact 使用 Core `POST` Pipeline，Header 必须含 `Authorization: Bearer <access_token>`、`Content-Type: application/json`、`Idempotency-Key: <1–128 visible ASCII characters>`。Core 入站幂等记录按其现行 Key Scope 持久保存，无自动 TTL。该 Key 只标识一次逻辑提交；同一 Key 与相同请求重放返回原成功结果和 `replayed:true`，同 Key 不同内容返回 `IDM03`。每个业务节点每订单只能成功一次；新 Key 重复提交已完成节点返回 `BUS01`，不产生副作用。

通用请求字段必填：`project_code`、`reference`、`operation_code`、`operator_code`、`operation_time`。只有表中要求 details 的节点可以/必须携带 `details`；不允许携带其他未定义字段。`project_code` 必须是此 API User 已授权 Scope。响应 `data` 固定包含 `order_type`、`reference`、`order_number`、`operation_code`、`operation_ref`、`operator_code`、`operation_time`、`received_at`、`state`（`draft`、`confirmed`、`done`、`cancelled`）、`picking_name`（适用时为 string，否则 null）。`operation_ref` 是 `{order_number}:{operation_code}` 的稳定外部标识。服务端生成 `received_at`；不回显任何客户端伪造的系统身份/状态。

| API / `operation_code` | `details` 规则 |
|---|---|
| WH05 `inspection` | 必填非空数组；每行必填 `product_code`、`quantity`；可选 `lot_name`、`package_code`；追踪产品须提交 lot/serial 标识。实际验货数量用于 `inbound.received.details` |
| WH05 `putaway` | 必填非空数组；每行必填 `product_code`、`quantity`、`destination_location`；Lot/SN 按追踪要求必填；`package_code` 可空。入库收货业务在此正式创建所需且尚不存在的实际 Lot/SN、Package；现存匹配项复用 |
| WH06 `pick_down` | 必填非空数组；每行必填 `product_code`、`quantity`、`source_location`；可选 `lot_name`、`package_code`，追踪商品必填；必须匹配现有库存 |
| WH06 `pick_check` | 必填非空数组；字段同 `pick_down`；为此完整订单节点确认的实际出库行，BeeSmart 按这些实际行更新待过账 Picking 并发布 `outbound.prepared` |
| WH06 `departure` | 不得带 `details`；依据已确认 `pick_check` 的实际 Picking 行离仓并过账 |
| WH07 `transfer_complete` | 必填非空数组；每行必填 `product_code`、`quantity`、`source_location`、`destination_location`；可选 `lot_name`、`package_code`，追踪商品必填；只能匹配现有库存，source 与 destination 必须不同 |
| WH08 `stocktake_complete` | 必填非空数组；每行必填 `product_code`、`counted_quantity`、`location`；可选 `lot_name`、`package_code`，追踪商品须按追踪规则提供。保存/确认实盘，不自动调整库存 |

Location 必须是当前 Project Warehouse 下有效内部库位；出库/移库明细必须属于目标 Owner + Warehouse 的可用现存库存。入库以已确认 Lot/SN/Package 进入 Odoo 原生 Incoming Picking 行；任何产品、追踪身份、库位、数量或生命周期校验失败，整笔 Fact 回滚。

WH05 示例（入库验货；计划 10、实收 9）：

```http
POST /wd_api/v1/warehouse-partner/inbound-facts
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: wpi-insp-0001
```

```json
{"project_code":"PRJ-001","reference":"IN-10001","operation_code":"inspection","operator_code":"OP-17","operation_time":"2026-12-04T13:45:00+08:00","details":[{"product_code":"SKU-001","quantity":9.0,"lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

```json
{"request_id":"req-1105","data":{"order_type":"inbound","reference":"IN-10001","order_number":"IN/2026/000078","operation_code":"inspection","operation_ref":"IN/2026/000078:inspection","operator_code":"OP-17","operation_time":"2026-12-04T05:45:00Z","received_at":"2026-12-04T05:45:02Z","state":"confirmed","picking_name":null},"replayed":false}
```

WH05 上架使用相同路径，`operation_code:"putaway"` 和 putaway 明细；成功后 BeeSmart 自动验证 Incoming Picking，按 Fact 实际数量过账且不创建剩余 Backorder。

WH05 上架示例（正式收货时创建缺失 Lot/Package；订单计划仍保留 10）：

```json
{"project_code":"PRJ-001","reference":"IN-10001","operation_code":"putaway","operator_code":"OP-19","operation_time":"2026-12-04T14:10:00+08:00","details":[{"product_code":"SKU-001","quantity":9.0,"destination_location":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

```json
{"request_id":"req-1106","data":{"order_type":"inbound","reference":"IN-10001","order_number":"IN/2026/000078","operation_code":"putaway","operation_ref":"IN/2026/000078:putaway","operator_code":"OP-19","operation_time":"2026-12-04T06:10:00Z","received_at":"2026-12-04T06:10:02Z","state":"done","picking_name":"WH/IN/000078"},"replayed":false}
```

WH06 示例：

```http
POST /wd_api/v1/warehouse-partner/outbound-facts
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: wpi-out-check-0001
```

```json
{"project_code":"PRJ-001","reference":"OUT-10001","operation_code":"pick_check","operator_code":"OP-24","operation_time":"2026-12-04T14:00:00+08:00","details":[{"product_code":"SKU-001","quantity":8.0,"source_location":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

WH06 `pick_down` 使用该明细结构；`departure` 不传 `details`，服务按确认的实际 Picking 行自动 Validate。订单计划量不被覆盖，实际短量/超量由 Fact 行处理，完成后不自动创建剩余 Backorder。

WH06 `pick_down` 示例：

```http
POST /wd_api/v1/warehouse-partner/outbound-facts
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: wpi-out-pickdown-0001
```

```json
{"project_code":"PRJ-001","reference":"OUT-10001","operation_code":"pick_down","operator_code":"OP-24","operation_time":"2026-12-04T13:55:00+08:00","details":[{"product_code":"SKU-001","quantity":8.0,"source_location":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

WH06 `pick_down` 使用与 `pick_check` 相同的必填明细结构，事件字段不触发 Webhook。其成功响应 `data` 使用共用 Fact Schema，状态保持 `confirmed`，并返回该订单的 `picking_name`。WH06 离仓示例：

```json
{"project_code":"PRJ-001","reference":"OUT-10001","operation_code":"departure","operator_code":"OP-25","operation_time":"2026-12-04T14:15:00+08:00"}
```

```json
{"request_id":"req-1107","data":{"order_type":"outbound","reference":"OUT-10001","order_number":"OUT/2026/000031","operation_code":"departure","operation_ref":"OUT/2026/000031:departure","operator_code":"OP-25","operation_time":"2026-12-04T06:15:00Z","received_at":"2026-12-04T06:15:02Z","state":"done","picking_name":"WH/OUT/000031"},"replayed":false}
```

WH07 请求示例：

```json
{"project_code":"PRJ-001","reference":"TR-10001","operation_code":"transfer_complete","operator_code":"OP-31","operation_time":"2026-12-04T14:20:00+08:00","details":[{"product_code":"SKU-001","quantity":3.0,"source_location":"WH-A/Stock/A-01","destination_location":"WH-A/Stock/B-01","lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

WH07 完整调用及响应：

```http
POST /wd_api/v1/warehouse-partner/transfer-facts
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: wpi-transfer-0001
```

```json
{"request_id":"req-1109","data":{"order_type":"transfer","reference":"TR-10001","order_number":"TR/2026/000014","operation_code":"transfer_complete","operation_ref":"TR/2026/000014:transfer_complete","operator_code":"OP-31","operation_time":"2026-12-04T06:20:00Z","received_at":"2026-12-04T06:20:02Z","state":"done","picking_name":"WH/INT/000014"},"replayed":false}
```

WH08 请求示例：

```http
POST /wd_api/v1/warehouse-partner/stocktake-facts
Authorization: Bearer <access_token>
Content-Type: application/json
Idempotency-Key: wpi-stocktake-0001
```

```json
{"project_code":"PRJ-001","reference":"ST-10001","operation_code":"stocktake_complete","operator_code":"OP-43","operation_time":"2026-12-04T14:30:00+08:00","details":[{"product_code":"SKU-001","counted_quantity":8.0,"location":"WH-A/Stock/A-01","lot_name":"LOT-26-01","package_code":"PALLET-01"}]}
```

WH06 拣货下架/查验成功响应也使用同一 Fact `data` 结构；例如 `operation_code:"pick_check"`、`operation_ref:"OUT/2026/000031:pick_check"`、`state:"confirmed"`、`picking_name:"WH/OUT/000031"`。WH07 的响应示例如上。WH08 的成功响应如下；其 `picking_name` 为 null：

```json
{"request_id":"req-1108","data":{"order_type":"stocktake","reference":"ST-10001","order_number":"ST/2026/000020","operation_code":"stocktake_complete","operation_ref":"ST/2026/000020:stocktake_complete","operator_code":"OP-43","operation_time":"2026-12-04T06:30:00Z","received_at":"2026-12-04T06:30:02Z","state":"done","picking_name":null},"replayed":false}
```

`received_at`、事件、库存结果和 Fact 在同一业务事务中提交。

### 9.5 标准错误处理

错误响应结构沿用 Core：`{"error":{"code":"...","category":"...","message":"..."}}`。消息不含堆栈、Token、Secret、内部记录 ID 或越权对象详情。

| HTTP | Code | 适用情况 | 客户端动作 |
|---:|---|---|---|
| 400 | `REQ01` | 缺失必填字段/非法枚举 | 修正请求后重试；不得自动改业务值 |
| 400 | `TYP01` | 字段类型、格式、精度或范围错误 | 按契约修正请求 |
| 400 | `BUS01` | 订单/节点状态不符、对象/库存/数量校验失败、已完成节点重复、WH03 游标错误/过期 | Fact 不成功且无部分库存副作用；游标错误按 9.3 全量恢复 |
| 401 | `AUTH01` | Token 缺失、无效、过期或撤销 | 重新认证 |
| 403 | `AUTH02` | Endpoint/业务类型/Project Scope/Execution User 权限不符 | 停止请求并由 BeeSmart 管理员修复授权 |
| 409 | `IDM01` | 幂等请求正在处理或已应用 | 用原 Key/原内容重试并读取原响应 |
| 409 | `IDM02` | Core 已明确标记的远端 UNKNOWN 状态（仅 Core 适用路径） | 按 Core 核对流程处理；不得重新执行业务 |
| 409 | `IDM03` | 已有幂等身份对应不同 Payload | 使用正确原请求或新逻辑提交 Key |
| 429 | `RATE01` | Core 限流 | 按 Core 响应策略退避后重试 |
| 500 | `RATE02` / `RATE03` / `SYS01` / `CFG01` | Core 服务或配置错误 | 记录 `request_id` 并联系 BeeSmart 运维；不得据此判定 Fact 已成功 |

业务事务异常时 Fact、对应业务动作、库存更新、Event/Delivery 同回滚。已提交 Fact 的 Webhook Delivery 后续失败不撤销 Fact 或库存处理。

## 10. 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 历史版本 | 首版合作仓 API 契约草案。 |
| v1.0 | 2026-12-04 | **Frozen** | 冻结八个 API 字段与错误处理、身份/Endpoint 边界、WH03 Cursor/Journal 策略、七个 Fact 节点、实际数量与库存处理、现有 Webhook 兼容规则。 |
