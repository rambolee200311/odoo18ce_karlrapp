# Warehouse Partner API Contract

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration（合作仓统一 API 平台） |
| 文档 | WAREHOUSE_PARTNER_API_CONTRACT_v0.1_Draft.md |
| 版本 | v0.1 |
| 状态 | Draft — 提交评审 |
| 需求基线 | [SRS v1.0.0 Frozen](../requirement/SRS_Warehouse_Partner_Integration_v1.0.0_Frozen.md) |
| 技术设计依据 | [TDD v0.2 Draft](TDD_Warehouse_Partner_Integration_v0.2_Draft.md) |
| 兼容基线 | [Standard API & Webhook Contract v1.0 Frozen](../wd_api_platform/STANDARD_API_WEBHOOK_CONTRACT_v1.0.md) |
| 日期 | 2026-12-04 |

> 本文件定义合作仓外部 API 的 v0.1 评审草案。它不修改现有 Customer IN01–IN06 或六个 Webhook 契约。端点路径、字段命名、分页行为及下列候选规则需由接口评审确认后才能作为实施契约；当前不表示功能已经实现。

## 1. 范围与术语

本契约覆盖 WH01–WH08。Customer 下达订单仍使用现有 Customer Integration；合作仓通过本契约读取授权订单/库存、提交仓储事实；BeeSmart 按现有标准 Webhook 契约通知订阅 Customer System。

| 名称 | 说明 |
|---|---|
| Project Scope | Core `wd.api.core.scope` 中 `scope_type="project"`、`scope_key=Project.wd_code` 的标准授权范围 |
| Warehouse Partner API User | 复用 Core API User；通过已有 `scope_ids` 关联一个或多个 Project Scope，并由 WH Endpoint 授权。没有 WPI 专属重复授权表 |
| Order Reference | 四类订单的外部 `reference`，同一次查询必须另给 `order_type` 以确定业务模型 |
| Fact | 对已授权订单的一个完整实际作业节点提交；不表示直接写状态/库存的命令 |
| Operator | 请求中 `operator_code` 标识的实际现场操作人；与 API User、Execution User 不同 |
| Change Cursor | WH03 不透明同步位置；客户端只保存和回传，不解析内部值 |

## 2. 通用协议

### 2.1 身份、授权和范围

- 使用现有 API Core Token/Bearer 认证和统一 Inbound Pipeline。请求携带 `Authorization: Bearer <token>`；API User、Execution User、Endpoint 和匹配 scope 由 Core 解析，身份不从请求体读取。
- 每个 API 请求必须指定且只指定一个 `project_code`。它作为 `scope_type=project` 的 scope reference 交给 Core；请求只有在该 API User 已关联并获 WH Endpoint 授权的有效 Scope 下才可执行。多项目 Partner 按 Project 分别调用。
- BeeSmart 用 Project 实际 `wd_code`、Owner、默认 Warehouse、Company 及订单/库存真实关系再次授权。`owner_code` 和 `warehouse_code` 从 Project 解析并在响应中回传；客户端不得指定它们来扩权。
- `project_code` 未授权时返回 Core 授权错误。项目、订单、产品、Lot、Package 或 Location 的归属不匹配时拒绝处理，响应不泄露越权对象详情。
- ORM 使用该 API User 配置的 Execution User。Fact 另行提交现场 `operator_code` 和 `operation_time`。Core `api_user_id`、`execution_user_id` 和系统 `received_at` 由 BeeSmart 记录。

### 2.2 编码、时间、数量和幂等

- 请求和响应为 UTF-8 JSON；查询参数按 URL 编码。时间统一使用 RFC 3339 带时区值，例如 `2026-12-04T13:45:00+08:00`；BeeSmart 规范化存储为 UTC。
- `product_code` 是 Owner Product 的外部产品代码，解析到已有 Odoo `product.product`；数量使用该产品的默认计量单位，响应以 `uom_name` 表示。若需其他 UoM 换算，须另行扩展并经评审，不在本草案隐式换算。
- `lot_name` 对应实际 Odoo Lot/Serial 记录；序列追踪商品按每序列一条明细且数量为 1。`package_code` 对应当前公司已有的 Odoo Package。`location`、`source_location`、`destination_location` 复用现有业务语义：唯一匹配当前 Warehouse 树内的内部 Location `complete_name`。
- 所有 WH05–WH08 写请求必须携带 `Idempotency-Key` Header。Key 的范围、有效期、重复响应复用 Core Endpoint 的幂等配置；相同 Key/同一语义请求不得重复生成操作、库存移动或 Event。相同 Key 的不同内容由 Core 按现有冲突错误拒绝。
- GET 请求只读，不要求 Idempotency-Key，不改变订单状态、库存或操作历史。
- 列表分页建议 `page_size` 默认 100、最大 500；Core/Contract Loader 的字段校验配置需与本 Contract 冻结值一致。Cursor 为不透明字符串，不能被客户端计算或编辑。

### 2.4 公共字段校验建议

| 字段 | 类型/建议约束 | 依据 |
|---|---|---|
| `project_code` | string，1–40 字符 | Master Data `project.project.wd_code` 长度 |
| `reference` | string，1–100 字符 | 现有 Customer 订单 Contract 约束 |
| `operator_code` | string，1–100 字符 | 外部人员稳定标识，实际名册解析待评审 |
| `operation_time` | RFC 3339 datetime，必须有 offset | 现场发生时间；与服务端 `received_at` 区分 |
| `product_code` | string，1–100 字符 | 现有 Owner Product `owner_product_code` |
| `quantity` / `counted_quantity` | decimal，建议 precision 16、scale 4；计数可为 0，其他实际数量必须大于 0 | 复用现有 API 数量精度与 Odoo Product UoM |
| `lot_name` / `package_code` | string；需在目标公司/产品/Project Warehouse 下唯一解析 | 复用现有 Lot/Package 解析语义 |
| `location` 等位置字段 | string，使用 Odoo `stock.location.complete_name` 精确匹配 | 复用现有内部库位解析语义 |
| `details` | array；Fact 节点需要实物/实盘明细时至少 1 行；每行 `product_code` 必填 | 禁止空 Fact 或无产品的库存处理 |

### 2.3 Core 响应和错误

成功响应沿用 Core Inbound Envelope：

```json
{
  "request_id": "<Core-generated request id>",
  "data": {},
  "replayed": false
}
```

`replayed` 由 Core 表示幂等重放；GET 通常为 `false`。错误沿用 Core 公共结构 `{"error":{"code":"...","category":"...","message":"..."}}`，不得包含堆栈、Secret 或内部诊断。代码以已冻结 Core `errors.json` 为准，适用类目如下：

| HTTP | Core 错误 | 用途 |
|---:|---|---|
| 400 | `REQ01`、`TYP01`、`BUS01` | 必填/类型错误或业务规则拒绝 |
| 401 | `AUTH01` | Token 缺失、无效、过期或撤销 |
| 403 | `AUTH02` | Endpoint、Project Scope、Execution User 或业务对象授权拒绝 |
| 409 | `IDM01`、`IDM02`、`IDM03` | 幂等请求处理中/已执行、UNKNOWN 或重复 Key 内容冲突；`IDM02` 仅适用 Core 幂等状态 |
| 429 | `RATE01` | Core 限流拒绝 |
| 500 | `SYS01`、`CFG01` | 安全内部错误或配置错误 |

WH03 过期/无效同步游标在本 Draft 中建议用 `BUS01`，响应不附带新的游标；接口评审需确认是否为 WH03 定义专用错误代码。

## 3. WH01–WH04 只读 API

建议基础路径为 `/wd_api/v1/warehouse-partner`。GET 的 `project_code` 是必填授权参数。所有结果受当前 Project Scope 限制。

| 编号 | Method / Path | 查询参数 | 说明 |
|---|---|---|---|
| WH01 | `GET /inventory` | `project_code` 必填；`product_code`、`location`、`lot_name`、`package_code` 可选；`page_size`（建议默认 100、最大 500）、`cursor` 用于分页 | 返回该 Project 对应 Owner + Warehouse 内的已记账物理库存 |
| WH02 | `GET /inventory/item` | `project_code`、`product_code`、`location` 必填；`lot_name`、`package_code` 可选 | 用产品、内部 Location、Lot、Package 维度定位一个库存明细。省略 Lot/Package 表示未指定该维度，不得扩大到其他 Project/仓库 |
| WH03 | `GET /orders` | `project_code` 必填；`order_type` 可选；`sync_mode`、`cursor`、`page_size`、`page_cursor` 依同步模式使用 | 四类订单全量/增量列表，详情见第 4 节 |
| WH04 | `GET /orders/item` | `project_code`、`order_type`、`reference` 必填 | 返回一个授权订单当前记录和允许公开的作业状态/实际记录摘要 |

### 3.1 WH01 Inventory List 数据

响应 `data` 建议形状：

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

`data.order` 建议包含：`order_type`（`inbound`/`outbound`/`transfer`/`stocktake`）、`reference`、`order_number`、`project_code`、`owner_code`、`warehouse_code`、`order_date`、`state`、适用作业节点状态、`lines`。订单行提供 `product_code`、产品名、计划 `quantity`、`uom_name`；如果现有操作/库存事实已产生，响应可包含实际数量、Lot/SN、Package、Location 的只读摘要。四类模型的专属字段需按 SRS 的公开范围在 API Schema 中确认。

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
      "changed_at": "2026-12-04T05:45:00Z",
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

`next_cursor` 只推进到本页最后一个已返回 change。继续分页或下次轮询时传回该值。Change Journal 按 Project 独立顺序，Scope 撤销后下一次请求拒绝，Cursor 不提供绕过授权的能力。Cursor 过期时明确返回错误并要求重新全量同步，不静默定位到最新变化。Cursor 有效期和 Journal 保留时间需在上线契约评审中明确，保留期必须覆盖有效 Cursor 生命周期。

### 4.3 排序与并发保证

TDD 建议每 Project 使用事务性 Counter 行锁分配序号并写 Journal，行锁持有至订单变更事务提交/回滚；WH03 按该序号稳定分页。数据库 `nextval`、`write_date` 或只查询当前订单不能替代该保证。Change Journal 覆盖四类订单主记录、业务可见订单行的增删改及取消；chatter/无业务影响的系统字段变化不产生 change。失败业务事务不得留下游标或变化记录。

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

API User 和 Execution User 从 Core 认证上下文读取，系统在请求到达时生成 `received_at`。成功 `data` 包含 `order_type`、`reference`、`operation_code`、`operation_id`、最终业务 `state`、`received_at`。不得接受客户端传入的 API User、Execution User、received_at、库存数量余额或订单状态。

### 5.2 节点定义与实际明细

| API / 节点 | `operation_code` | 实际明细约定 | BeeSmart 动作及库存效果 | 标准事件 |
|---|---|---|---|---|
| WH05 Inbound Fact / 验货 | `inspection` | `details[]`: `product_code`, `quantity`, `lot_name`（按追踪要求），`package_code`、`location` 可空 | 保存验货事实并调用 `action_inspection_complete()`；不建 Picking、不记库存 | `inbound.received` |
| WH05 Inbound Fact / 上架 | `putaway` | `details[]`: `product_code`, `quantity`, `destination_location`, `lot_name`（跟踪要求），`package_code`；Incoming Picking source Location 沿用已配置 Operation Type | 构造实际 Incoming Picking/Move Lines，目标位置采用事实明细，调用 Odoo 原生 Validate，再调用 `action_putaway_complete()`；一次入账，不要求人工二次 Validate | `inbound.completed` |
| WH06 Outbound Fact / 拣货下架 | `pick_down` | `details[]`: `product_code`, `quantity`, `source_location`（实际拣货内部位），按需提供 `lot_name`、`package_code`；Destination 沿用已配置 Picking Type Location | 创建/复用订单唯一 Outgoing Picking，写实际 Move Lines 并调用 `action_pick_down_complete()`；仅分配/记录，不扣库存 | 无独立 Event |
| WH06 Outbound Fact / 查验拣货 | `pick_check` | 必须提交 `details[]` 表示本节点确认后的实际产品、数量、库位、Lot/SN、Package | 与拣货 Picking 明细核对并更新尚未 Validate 的实际行，记录操作后调用 `action_picking_inspection_complete()`；不扣库存 | `outbound.prepared` |
| WH06 Outbound Fact / 离仓 | `departure` | 不提交重复商品行；引用同一订单已确认的 Picking 明细 | BeeSmart 自动 Validate 原生 Outgoing Picking 并调用 `action_departure_complete()`；实际数量扣减一次，不要求人工二次 Validate | `outbound.shipped` |
| WH07 Transfer Fact / 移库完成 | `transfer_complete` | `details[]`: `product_code`, `quantity`, `source_location`, `destination_location`, 追踪要求的 `lot_name`、`package_code` | 创建/复用唯一 Internal Picking，以实际行 Validate 后调用 `action_transfer_complete()`；实际来源/目标库存各移动一次 | `transfer.completed` |
| WH08 Stocktake Fact / 盘点完成 | `stocktake_complete` | `details[]`: `product_code`, `counted_quantity`, `location`, 按追踪要求的 `lot_name`、`package_code` | 将完整结果写到现有盘点明细并调用 `action_confirm_results()`；只确认实盘，不自动调整库存 | `stocktake.completed` |

产品必须映射该 Project 的 Owner Product；数量为正值，盘点量可为零但不得为负。Lot/SN 必须属于对应产品；serial 跟踪按一序列一条、数量为 1。Partner 提供的 Location 必须唯一匹配 Warehouse 内部位置；移库 source/destination 必须不同。入库 source Location 和 Picking Type 默认位置由 Warehouse Operation Type 提供，Partner 提交实际上架目标 Location。Package 当前按已有 Odoo Package 名解析；未知 Package、跨公司或不属于当前业务范围时拒绝。新建入库 Package 的自动映射方式为本 Draft 待确认项。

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

建议路径包含 `/wd_api/v1/warehouse-partner/` 并在发布时固定版本。字段新增采用可向后兼容规则；字段移除、节点语义变化、分页/Cursor 不兼容改动须发布新契约版本。该版本规则不影响现有 Customer API/Webhook v1.0。

## 9. 待评审的契约细节

1. 基础路径、Endpoint Code、Project Scope 参数在 GET Query 与 POST JSON 中的承载方式及 Core Endpoint Registry 配置。
2. WH01 游标、每页上限、库存并发变化时的分页一致性；WH02 组合查询无库存时返回 `null` 是否合适。
3. WH03 首次全量快照边界、页 Cursor 与 Change Cursor 格式、保留期、重放和过期错误代码；确认每 Project 事务 Counter 锁策略。
4. Operator `operator_code` 的合作仓名册校验来源、是否必须配姓名显示字段及隐私保留要求。
5. Lot/SN、Package、Location 对外编码来源；入库未知 Package 是否创建，或只允许预先登记 Package。
6. WH05/WH06 的检验数量和数量差异在既有标准 Event 快照中的准确语义；事件 Contract v1.0 是否可直接承载所需事实，而不改现有 Customer 契约。
7. Odoo 原生 `button_validate()` 返回 Immediate/Backorder Wizard 时的自动处理策略，以及短收/超收对 Picking demand 和订单计划明细的留存方式。
8. API Token 获取/轮换说明、错误公开文案、分页最大量和速率限制参数；这些遵循 API Core 的通用规则，不在 WPI 重建。

## 10. 版本历史

| 版本 | 日期 | 状态 | 说明 |
|---|---|---|---|
| v0.1 | 2026-12-04 | Draft — 提交评审 | 首版合作仓 API 契约草案；覆盖八个 API、Core Scope、WH03 增量同步、七类 Fact 及现有 Webhook 关系；字段/游标待评审。 |
