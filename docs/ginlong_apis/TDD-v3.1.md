# Ginlong API 技术设计说明书（TDD）v3.1

| 项目 | 内容 |
|---|---|
| 文档编号 | TDD-GINLONG-API-001 |
| 版本 | v3.1：API06 操作人及操作时间取 Picking 已有字段 |
| 状态 | **Implementation Change — Authorized Clarification** |
| 日期 | 2026-12-02 |
| 适用模块 | `ginlong_apis`、按需扩展的 `worlddepot` 现有记录 |
| 当前批准 TDD 基线 | [TDD v3.0](TDD-v3.0.md)；本版本澄清 API06 的操作时间来源 |
| 当前批准上游需求 | [SRS v2.8](../requirement/SRS_ginlong_apis-v2.8.md)（Implementation Change） |
| 当前实施契约 | [CC-GIN-005 v1.1 Frozen](../implementation/CC-GIN-005-v1.1.md)；[CC-GIN-007 v1.0 Frozen](../implementation/CC-GIN-007-v1.0.md)；[CC-GIN-008 v1.0 Frozen](../implementation/CC-GIN-008-v1.0.md)；已关闭 CC-GIN-001–004 按原冻结版本追溯 |
| 用户批准的对象边界 | [PROJECT_COGNITION.md v3.0](../context/cognition/PROJECT_COGNITION.md) |
| 外部资料 | [Ginlong V3.2 参数核对记录](V3.2参数核对记录.md) 与 V3.2 工作簿 |
| 修订依据 | 承接 TDD v3.0；API06 操作人使用 Picking 负责人，操作时间使用实际 Picking 的 `date_done` |
| 模板同步 | BLOCKED：模板源缺失；沿用既有批准例外，不记为通过 |
| CC-GIN-005 OI 处置 | [处置记录 v0.1](../implementation/CC-GIN-005-OI-disposition-v0.1.md)；不覆盖 CC v1.0 |
| productForm 决策 | [TV OI closure v1.1](../context/report/TV_ginlong_product_variants_api07_sn_OI-closure-v1.1.md)；客户已明确枚举及 SN 规则 |

本版本承接 TDD v3.0 与 SRS v2.8。API06 的 `operator` 从关联 Picking 的负责人登录名（`stock.picking.user_id.login`）生成，`operationTime` 从该 Picking 的 Effective Date（`stock.picking.date_done`）生成，不要求逐 move line 手工补录 Ginlong 人员编码或时间。API02 单按钮收货确认、API04 按 Picking 事件、API06/08/10 的业务语义及未知结果确认机制继续有效；历史版本保留。模板同步仍 BLOCKED，沿用既有批准例外，不记为 PASS。

## 1. 系统边界及数据流

> 本版 API02/API04 设计取代 v1.6 §2.2、§3、§4.1 中关于 API02 明细状态和 API04 Picking 手选/逐行补录的旧方案；v1.6 原文件保留为历史基线。

本文件保留 v1.5 及更早版本的设计快照和验证记录。若历史章节中出现 API02 收货明细、API04 手选 Picking 或 API04 未修改等旧状态描述，以本版 §3、§4.1、§13 及冻结的 CC-GIN-009 v1.0 为当前有效设计；历史内容仅用于追溯，不作为现行实施要求。

完整业务闭环：Ginlong 下达订单 → Odoo `worlddepot` 接收/保存业务 Order → Odoo 按既有流程转交 Karl Rapp Gateway → Karl Rapp WMS 执行 → Gateway 将实际结果交回 Odoo → `stock.picking` / `stock.move.line` 记录实际出入库及库存移动 → Odoo 用户手动回传 Ginlong。

| 组件 | 职责 |
|---|---|
| `worlddepot` | 既有业务 Order、API User/Token、客户盘点指令和仓库实盘结果；在本项目授权范围内按需最小扩展 |
| Odoo `stock` | 实际出入库记录、move line 与库存账。API04/06 读取实际 picking/move line |
| `ginlong_apis` | Ginlong HTTP 契约、数据读取/转换、Endpoint 设置、现有 Form 回传入口及调用；不实现 WMS 业务或 KR 文件网关 |
| Ginlong | 业务指令与产品资料来源、库存查询方、仓库执行结果接收方 |
| Karl Rapp / Gateway | 仓库现场执行及 Odoo↔KR 文件/格式通信；与本修订无代码变更 |

API01/03 订单接收不等于仓库执行完成或库存变化。API04/06/08 必须从其规定的实际业务记录构造执行数据；API10 只从 `worlddepot` 实盘结果读取，不用 `stock.quant` 或订单计划替代。

API03 的当前接口方向由后续 Ginlong 接口矩阵确认为 Ginlong → Odoo；早期 A-003 仅是历史开发假设。该方向确认不代表已执行真实接口联调。

## 2. 持久化 Form 设计

### 2.1 用户流程

```text
业务 Order Form
  → 打开「Ginlong 回传数据」Notebook
  → 检查现有业务状态/关联实际作业/实盘结果
  → 在确实缺失且需补充的字段上输入并保存
  → 点击 Order 上「回传锦浪」
  → 按钮从已保存 ORM 记录生成 Payload
  → 同步 POST JSON
  → 追加一条现有 API 日志并显示成功/失败
```

- 业务回传数据继续保存在标准 Form 和持久化模型。仅 CC-GIN-010 批准的重复发送/结果未知确认使用一个通用 `TransientModel` 向导；向导只保存一次性确认所需的来源、摘要、指纹及令牌，不替代或保存业务 Payload。
- Inbound/Outbound Order 的现有 Form 增加 Notebook 页并保留对应 API 按钮。API04 自动发现当前入库订单的 Done/Incoming Picking，并按 Picking 独立发送；不展示 Picking 勾选入口。API06 从当前订单唯一的 Done/Outgoing Picking 与其实际 move line 读取，不要求 Picking 选择，不创建独立备货 Picking。API10 的 Action、结果选择和需要的外部人员编码保存在既有 `world.depot.stocktake.order` / `.result` Form。
- 按钮方法不接受 Payload、前端临时输入或 JSON 编辑文本。Odoo 保存后，后端从 ORM 读取已保存值；若值尚未保存，不能从前端状态发送。
- JSON 只在后台构造。业务页面不显示或编辑 JSON；请求/响应仅进入现有 API 日志，供技术人员/管理员审阅。
- Form 中已有业务事实保持只读展示；只有实际业务记录缺失、V3.2 必填且已确定允许补充的值才提供持久化输入。

### 2.2 最小字段扩展

五个回传仍使用持久化 Form/Notebook；API02/08 按用户明确要求增加实际业务明细子表。其余能力继续扩展现有业务对象，不增加产品映射模型或通用集成层：

| 模型 | Ginlong 字段 | 实际用途 |
|---|---|---|
| `stock.move.line` | `ginlong_operator_code: Char` | 保留历史数据字段；API06 不再读取该字段，API04 从 Picking 级实际确认人读取 |
| `stock.move.line` | `ginlong_operation_time: Datetime` | 保留历史字段兼容；当前 API06 不读取或要求填写，操作时间统一取所属 Picking 的 `date_done` |
| `stock.picking` | `ginlong_callback_selected: Boolean` | 仅供 API06 持久化本次实际作业选择；API04 按当前订单 + Done + Incoming 自动筛选 |
| `world.depot.stocktake.order` | `ginlong_api10_action: Selection(Add, Del)` | 保存 API10 本次操作；发送端允许大小写不一致并规范化为标准值 |
| `world.depot.stocktake.result` | `ginlong_callback_selected: Boolean` | 持久化本次 API10 的实际采集记录范围，支持部分采集/撤回时选择对应实际记录 |
| `world.depot.stocktake.result` | `ginlong_operator_code: Char` | 在 V3.2 要求字符串但现有实盘模型只有实际操作人关系 `operator_id` 时，保存其已确认的 Ginlong 人员编码。保留并展示原有 `operator_id`，不以回传用户替代 |
| `res.partner` | `ginlong_owner_code: Char` | 在现有货主档案保存 Ginlong owner code，供现有 WMS 项目货主消歧；不新增货主映射模型 |
| `ginlong.inbound.receipt.detail` | `order_id`、`move_line_id`、实际产品/SN/数量/托盘关联字段、`receipt_status` | 入库 Order 的持久化实际收货明细；实际事实引用所属 Order 的 stock move line，状态采用契约样例支持的 Y/N |
| `ginlong.outbound.shipment.detail` | `order_id`、`move_line_id`、实际产品/SN/数量/托盘关联字段、`shipment_status` | 出库 Order 的持久化实际发货明细；实际事实引用所属 Order 的 stock move line，状态采用契约样例支持的 Y/N |
| 出库 Order | 托盘数/毛重手工覆盖值及是否启用；自动托盘数、实际净重和有效总重量为 ORM 计算值 | 手工值持久化；关闭覆盖时按已保存实际作业数据计算；毛重默认使用实际净重 |
| `product.template` | 产品名称、Ginlong 共享属性、原生 `uom_id` / `uom_po_id` 与 `tracking` | 同一 Ginlong `productCode` 唯一对应一个模板；其共享属性仅维护一份 |
| `product.product` | `ginlong_owner_code`、原始 Ginlong `productCode` 及内部唯一 `default_code` | 每个 owner 在共享模板下对应一个变体；API01/03/07 按 `(owner, productCode)` 定位；不新增产品映射模型 |

### 2.3 Ginlong 产品模板与货主变体

| Ginlong 属性 | Odoo 权威归属 | 设计 / 当前兼容情况 |
|---|---|---|
| `productCode` | `product.product` 变体存储原始值；同码变体关联同一 `product.template` | 作为 `(owner, productCode)` 复合业务键的一部分；同一个原始码不得形成多个产品模板 |
| `owner` | `product.product.ginlong_owner_code` | 不同 owner 对应同模板下各自变体；不得按 `default_code` 单字段误选跨货主产品 |
| `productName` | `product.template.name` | 模板共享；API07 同码跨 owner 更新不得写入冲突名称 |
| `specificationModel` | `product.template.ginlong_specification_model` | 从现有变体字段迁移/提升为模板权威值 |
| `unit` | `product.template.uom_id`、`uom_po_id` | 通过现有 `uom.uom` 档案解析；Ginlong 单位文本按模板级业务属性处理，不按 owner 分叉 |
| `power` | `product.template.ginlong_power` | 从现有变体字段迁移/提升为模板共享属性 |
| `nationalStandard` | `product.template.ginlong_national_standard` | 从现有变体字段迁移/提升为模板共享属性 |
| `certificationModel` | `product.template.ginlong_certification_model` | 从现有变体字段迁移/提升为模板共享属性 |
| `productForm` | `product.template.ginlong_product_form` | 模板共享；仅接受原材料、半成品、成品；同码冲突先校验并拒绝，不修改已有记录 |
| `weight`、`length`、`width`、`height` | 对应 `product.template.ginlong_*` 字段 | 模板共享；API06 重量按已批准规则使用 `ginlong_weight` |
| Odoo `tracking` | `product.template.tracking` | 原材料映射 `none`；半成品/成品映射 `serial`；全部货主变体继承 |
| 内部编码 | `product.product.default_code` | 由实现生成稳定、无歧义的 owner+productCode 组合码；仅作为 Odoo 内部编码，不对外回传。其字符串格式不构成 Ginlong 契约或项目 Open Item |

`unit`、`power`、`nationalStandard`、`certificationModel` 的模板归属是项目负责人本轮明确决定；不宣称 Ginlong 对 Odoo 字段层级作了要求。上述四项纳入 API07 同码共享属性一致性检查。API07 对任一已确认模板共享字段发现冲突时，应在写入前拒绝请求，并保证现有模板、变体不被部分修改。

现代码在 `product.product` 定义重复的 Ginlong 属性字段，API07 也按每个变体写入共享值。迁移实现应保留模板单一权威值，调整所有受影响的 WMS / Ginlong 读取路径；不新建第二套产品档案或映射模型。既有重复模板审计和数据搬迁属于 CC-GIN-005 的迁移实现及验收工作，不再作为独立业务 Open Item；遇到无法无损迁移的数据时暂停该批迁移并提交项目负责人处理。

字段归属决定记录：项目负责人已确认 `unit`、`power`、`nationalStandard`、`certificationModel` 均属于 `product.template`。此决定关闭 CC-GIN-005 OI-GIN-005-05；字段冲突需在 API07 写入前按共享字段规则处理。该决定是 Odoo 模型设计，不表示 Ginlong 规定了 Odoo 的存储层级。客户已明确 `productForm` 仅接受原材料、半成品、成品，及其 SN 规则；其他值拒绝。TV OI-01 已由补充记录关闭，本地规则不等待 CC-GIN-006。

实际产品、SN、数量、托盘、实盘操作关系和实盘时间优先取现有模型字段。API10 不新建并行实盘模型、不访问 `stock.quant`。API08 发货子表仍按原批准设计引用现有 move line；API02 旧收货明细子表在 v1.7 停止使用，仅保留模型结构和历史行，不再作为回传来源。如果后续证明现有数据已能提供外部操作人员编码，则移除冗余输入字段前先更新 TDD/验收及代码；当前不臆造 `operator_id` 的外部编码规则。

## 3. 固定接口调用契约

| API | 按钮记录 | Action | 对外调用 | 当前本地字段状态 |
|---|---|---|---|---|
| API02 | 入库 Order | `UPDATE` | `POST` / JSON / 配置的 API02 Endpoint | 单按钮先将非取消订单 `status` 设为 `arrive` 并记录业务操作，再发送固定 `receiptConfirmed=Y`；失败后重试只重发。取消订单拒绝。无 Picking、move line、收货明细或库存副作用 |
| API04 | 入库 Order | `CREATE` | `POST` / JSON / 配置的 API04 Endpoint | 自动筛选当前订单关联且 Done/Incoming 的 Picking；每 Picking 作为独立 Event；每行实际数据取其 move line，操作人取 Picking 实际确认人，操作时间取 `date_done` |
| API06 | 出库 Order | `CREATE` | `POST` / JSON / 配置的 API06 Endpoint | 读取该订单唯一 Done/Outgoing Picking 的实际 move line；托盘数按来源 package 去重，重量按产品 `ginlong_weight` × 实际数量计算；每条 `operator` 取 Picking 负责人登录名，`operationTime` 取该 Picking 的 `date_done`；现有允许补充值按持久化字段使用；本按钮不创建 Picking 或变更库存 |
| API08 | 出库 Order | `CREATE` | `POST` / JSON / 配置的 API08 Endpoint | 要求该订单唯一 Done/Outgoing Picking 已完成；订单按钮仅将业务状态设为 `outbound`，发送仅含 `outboundOrderNo`、`action`、`shipmentConfirmed` 的 V3.2 Payload；不维护重复明细、不创建 Picking、不改变库存 |
| API10 | 客户盘点 Order | `Add` / `Del` | `POST` / JSON / 配置的 API10 Endpoint | 只从关联实盘结果中读取已选实际行；Action 匹配不区分大小写，发送规范化值 |

- 管理员配置完整 URL，含 Ginlong objectid；Ginlong 回传接口无需认证/Key 的事实来自用户提供资料。Ginlong→Odoo 入站仍复用 `worlddepot` API User/Token/权限。
- Header 固定 `Content-Type: application/json`，使用 Odoo `requests.post(..., json=payload, ...)`；同步调用，15 秒超时；不加入自动重试、队列、cron 或后台补偿。
- API10 的 `Add`/`Del` 按大小写不敏感比较。回包统一按可解析 JSON 对象中的 `returnStatus` 分类：`Y` 为成功，`N` 为明确失败；HTTP 状态码及 `exceptionInfo`、`operationTime` 的缺失/null/空字符串不改变该分类。缺少或非法 `returnStatus`、非 JSON 对象或无法解析时记为未知。
- 不同接口分别处理 Open Items。已确认的 API04/API10 本地模拟不等待 API02/API06/API08 外部字段映射。

## 4. Payload 数据读取

### 4.1 API04 入库完成（v1.7 设计）

- 用户从入库订单 Form 点击 API04 按钮；后端查询 `inbound_order_id = 当前订单`、`state = done`、`picking_type_id.code = incoming` 的 `stock.picking`。不使用 `ginlong_callback_selected`，不要求用户选择 Picking。
- 每个合格 Picking 单独构造一个 `CREATE` Payload、单独建立现有 `ginlong.api.idempotency` Event，并分别追加 `world.depot.api.log`。Event 身份由 Picking 记录身份及 `date_done` 确定，不包含可变 Payload 指纹；该 Picking 成功后再次点击跳过且不再次发送，失败/未知 Event 由用户再次点击按钮重试。一个 Picking 失败不应重复发送已成功的其他 Picking。
- 每条 `snList` 从该 Picking 的已完成 `stock.move.line` 读取产品、Lot/SN、实际数量和托盘。操作人从 Picking 级实际确认人 `ginlong_actual_inbound_operator_id.login` 读取；同一 Picking 的操作人值重复用于其实际明细行。操作时间取 Picking `date_done`，同样用于该 Picking 的明细行。不从订单确认人、Picking 负责人、回传点击人或 API01 预报推导作业事实。
- Odoo 标准入库完成入口成功将 Picking 置为 `done` 后，最小扩展记录当前实际执行用户至 Picking 级字段；不增加逐 SN 人工字段。历史 Done Picking 若没有可靠确认人，不伪造来源，Payload 校验应给出明确缺失字段并允许按真实来源修正。
- 当前 V3.2 对同一订单部分处理/整单完成的调用说明不一致。项目侧按 Picking 拆分事件供本地 Mock 验收；真实 Ginlong 分批 `CREATE` 契约仍留 CC-GIN-006 确认，不宣称本地 Mock 等于外部确认。
- 无合格 Picking 时不发送；既有业务状态、库存和 Picking 不作修改。旧 API02 收货明细模型及历史行保留但停止用于 API02；Picking/move line 上 API06 仍依赖的字段保留。

### 4.2 API10 盘点完成

- 主单字段来自 `world.depot.stocktake.order`：货主、盘点单号和已保存 Action。
- 明细只从 `order.result_ids` 中 `ginlong_callback_selected=True` 的既有实盘结果读取 SN、数量、托盘、产品编码和实际操作时间。
- 操作人实际关系 `operator_id` 保留为已有数据；Ginlong wire 的人员编码从已保存 `ginlong_operator_code` 读取。该字段为空时提示并阻止本次发送，不默认用登录用户、人员显示名称或计划人员补值。
- 未选实盘行时停止发送；不读取计划 JSON 生成结果，不访问 `stock.quant`，不做库存调整。
- `Add`、`Del` 与本次已选实盘行一起在业务 Form 保存。撤回的具体对象范围遵守 Ginlong 已确认语义；当前仅对用户显式选择的现有实际记录构造本地模拟。

### 4.3 Open Item 接口

- API02：当前规则见 §13.1 与 §20。单按钮先将非取消订单确认收货并记录操作日志，再发送固定 `receiptConfirmed=Y`；明确失败后重试不重复确认。该要求取代 TDD v2.6 的状态映射设计。
- API06：项目采用一步出库。唯一实际 Done/Outgoing Picking 已完成后，API06 从其真实 `stock.move.line` 读取 SN/产品/数量/来源托盘；每条 `operator` 取所属 Picking 的 `user_id.login`，`operationTime` 使用该 Picking 的 `date_done`（Effective Date）。按现有规则计算托盘数及重量后手动发送；该操作只传输事实，不产生库存移动。
- API08：该实际 Picking Done 后，用户点击订单离仓确认按钮。按钮只更新订单 `status=outbound`、记录业务操作日志并发送固定三字段；不使用 API06 作为库存依据，不重复扣库存。
- API07：允许不同货主使用相同 `productCode`，产品业务键为 `owner + productCode`。仅接受原材料、半成品、成品；原材料对应 `tracking='none'`，半成品/成品对应 `tracking='serial'`，其他值拒绝且不改已有产品。现有 Hoymiles/OFoundation WMS 代码查找调用共享 resolver：唯一编码保持原行为；重复编码按项目 owner 的 Ginlong owner code 定位；无法唯一定位时明确报歧义，不任取首条。服务与 resolver 自动化覆盖同码跨 owner 创建、查询、更新和 API01/03 产品定位。

### API07 人工验收与错误处理补充（v1.1 Review Draft）

- **API07 Upsert（本版现行规则）：** 外部请求不要求 `action`。系统依据有效 `(owner, productCode)` 记录自动选择内部 Add/Edit；相同 Payload 重提安全复用现有产品，变更 Payload 更新现有产品。此规则取代历史 Add 重复拒绝及 Edit 目标不存在错误。
- **产品业务错误：** 同一 `productCode` 的模板共享 `productForm` 不一致时拒绝并保留已有数据（`BUS02`）；仅允许“原材料/半成品/成品”，其他值返回 `BUS06`。API07 不再因 Edit 目标不存在而拒绝，因为目标不存在时由 Upsert 创建。不存在的 `unit` 按已批准项目决定加入 Odoo 标准 `Unit` 类别，factor/factor_inv 为 1，不建立单位换算关系。
- **统一错误响应：** Ginlong 入站响应仅包含 `returnStatus`、`exceptionInfo`、`operationTime`；成功为 `Y / OK`。失败的 `exceptionInfo` 使用 `ErrorCode: ErrorMsg`，消息受最新联调确认的 4000 字符长度限制，不暴露堆栈。Required/Type Validator 一次收集同类字段错误；对外摘要只保留完整字段名并在长度边界用 `...` 表示省略，完整错误清单和诊断写入现有 API 日志。该约定不增加 API07 专属错误处理框架。
- **`productName` HVR 判定：** V3.2 将 `productName` 定义为 VARCHAR。HVR07-19 以 JSON number `12345` 发送，现有 VARCHAR 类型校验按配置跳过类型检查，Odoo `Char` 字段保存成文本 `'12345'`。项目负责人于 2026-11-21 确认该名称可接受，故 HVR07-19 判定 PASS。此记录是对该测试输入的项目验收决定，不修改 Ginlong V3.2 字段定义，也不表示所有任意 JSON 类型输入都自动有效。
- **HVR 关闭及证据：** 项目负责人批准 HVR07-01–22 全部 PASS 并关闭 API07 HVR 包。HVR07-22 按负责人判定通过，但实际失败日志为 `Invalid token`，未独立证明有效且无 WMS Project 的 Token 业务路径；保留为验证证据限制，不伪称技术覆盖。详见 [HVR 执行记录](hvr/api07/HVR_API07_Execution_Record.md) 与 [IHR-GIN-005 v0.3](../implementation/IHR-GIN-005.md)。
- API04 的 `operator` / `operationTime` 取 Picking 实际确认人 / `date_done`；API06 的 `operator` / `operationTime` 取 Picking 负责人登录名 / `date_done`；API10 继续使用实盘结果实际操作数据。回传用户和点击时间不替代实际业务记录。

### API01 Add：按 businessType 条件化的入库预报数据（v1.5）

#### 业务分支

本节仅改变 API01 Add 的 snList 处理。API01 Delete 的字段适用范围和现有取消语义不变；API05 完全保留 v1.4 规则；API03 不含 snList，本修订不影响 API03。

当 businessType 精确等于「保税_海外收货入库」时：

- 产品 SN 管理方式依已解析的 Odoo 产品 tracking 判断。tracking=serial 的产品必须提供完整真实 SN 清单；每条 snList.quantity 必须为 1；同一请求内，同一 productCode 不得重复 productSN，托盘不同也不豁免重复。
- 非 SN 管理原材料可以不提供 snList。若提供分配行，每行 productSN 必须等于 productCode；quantity 是该托盘上此原材料的预报数量，可以大于 1。同一产品允许分布在多个托盘，因而可有多条相同 productCode / productSN、不同 palletCode 的预报行。
- 每条提供的 snList 行必须关联 details 中的产品，并有 `palletCode`。相同托盘可包含多个产品；同一产品可分布于多个托盘。`palletCode` 是 Ginlong 预报字段，按行保存；不创建 Odoo 实体托盘或库存 package。
- 对每个在 snList 中出现的产品，汇总 `snList.quantity` 并与该产品的 `details.quantity` 比较，必须相等。每个 SN 管理产品必须完整出现；未提供 snList 的非 SN 原材料不因缺少托盘分配行而失败。此校验只检查订单预报内部一致性，不比较实际收货结果。
- 不同产品允许具有相同 productSN 文本；SN 管理产品仅以本请求内的 (productCode, productSN) 判重。原材料的 productSN 是产品编码占位值，不作为 SN 身份。
- 先做完整报文及业务一致性校验，成功后才写入 Order。失败拒绝整单，不保留部分订单/明细或成功幂等结果。复用现有统一业务错误和 API 日志：对外 exceptionInfo 不超过 4000 字符，必要时以 ... 收尾；完整产品、SN、托盘、字段和数量诊断写入现有 API 日志。
- snList 内其他字段的必填性、类型和长度继续依 V3.2；本修订不把可选字段升级为必填，也不改变固定的三字段 Ginlong 响应。

当 businessType 不等于「保税_海外收货入库」时：

- 不要求 `snList`。即使请求包含 `snList`，也不解析、不校验其内容、不写入任何 API01 订单 SN 预报字段或订单 SN 子记录。
- 此分支仍执行其余字段的通用契约校验；businessType 本身仍按 V3.2 的请求字段规则处理。
- 分支判定使用 businessType 与上述值的精确相等比较；本修订不另行定义 businessType 枚举表。
- 现有 API 日志按既有机制保存收到的原始请求报文。日志保留不表示 `snList` 进入业务校验或 Order 持久化。

#### v1.5 Review Draft 时的数据模型评估（后由本节及 §23 修订）

以下差异记录的是 2026-11-22 v1.5 Review Draft 编写时的源码状态，不代表 v2.9 当前实现：

- 当时 API01 服务将 details 写入普通订单产品行；托盘/SN 预报还使用旧独立 SN 子表及原始 JSON 字段。本次实现已改为使用订单三层模型，旧模型和字段保留但 API01 不再写入。
- `ginlong_business_type` 仍保存业务类型；`ginlong_sn_list_json` 是历史兼容 Text 字段，不是当前 Order 预报数据源。现行预报只从 `world.depot.inbound.order.product.pallet_no` 和 `world.depot.inbound.order.products.pallet.serial_number` 等结构化字段读取。
- 订单中的 `serial_number`（包括原材料的 `productSN=productCode`）仍只是客户预报。创建 Receipt 前它不是 `stock.lot`，不表示实际库存 SN；跨单据身份和库存由 Odoo 原生库存机制管理。
- API01 现在按托盘号填充订单父行 `pallet_no`，每个预报托盘 `pallets=1.0`；这只是三层订单中的预报托盘标识，API01 本身不创建 `stock.quant.package`。Create Receipt 时才按编号创建或复用实际 Package。
- API01 请求处理本身不创建 `stock.lot`、`stock.move`、`stock.move.line`、`stock.picking` 或 `stock.quant`。这些实际收货记录只由现有 Create Receipt / Validate 流程建立和过账。

源码定位：API01 控制器及映射见 `mymodules/ginlong_apis/controllers/ginlong_controller.py`、`mymodules/ginlong_apis/services.py`；三层订单字段见 `mymodules/worlddepot/models/inbound_order.py`；现行 Create Receipt 入口见 `mymodules/worlddepot/models/inbound_order_create_piking.py` 的 `action_create_stock_picking`；API04 从实际 Done Picking / Move Line 读取数据见 `mymodules/ginlong_apis/models/ginlong_callbacks.py` 的 `_api04_payload`。

#### v1.5 草案与当时实现的差异（历史记录）

| 项目 | 当前实现 / v1.4 草案 | v1.5 提议 |
|---|---|---|
| API01 snList 适用范围 | API01 与 API05 共用一套 tracking/数量规则；API01 入口校验整份请求 | API01 Add 仅当 businessType 精确匹配保税业务时处理 snList；API05 保留旧规则 |
| 非保税业务 | 当前服务仍读取、校验并在提供时保存 snList；原材料数量非零但没有行时当前会报错 | snList 缺省或存在均忽略，不校验、不写入订单预报字段或子记录 |
| 预报持久化 | 提供 snList 时同时保存原始 JSON 与结构化 Order 子记录 | 保税预报继续复用现有结构化子记录作为预报业务数据；JSON 若保留仅为原始快照 |
| 物理库存对象 | API01 handler 当前不创建 Picking、Move、Lot、Package 或 Quant，但预报数据与库存身份边界未写清 | 明确预报记录不代表实际 SN/托盘，不得产生物理对象；实际收货另由 Picking / Move Line 表达 |
| API04 | 从所选实际 Picking / Move Line 读取，不依赖 API01 SN JSON | 保持原状，不修改 API04 实现或 Payload |

#### 后续业务需求（不属于本 TDD/CC 的 Open Item）

- API01 预报与实际收货数据的自动比较、差异展示、责任人及差异处置不在本次范围。若后续需要，应另行提出并批准需求；本 CC 不实现或验证该功能，也不据此新增实际收货/API04 门禁。

实际收货及 API04：

- 实际收货由仓库作业结果在 Odoo stock.picking / stock.move.line 记录。实际产品、数量、序列号及托盘分别从实际作业字段读取，不从 API01 预报行创建或补造。
- API04 自动读取关联当前订单且已完成的 Incoming stock.picking 的 move_line_ids，并以实际 lot_id.name、实际 package、product code 及数量组装 Payload。API04 不读取 ginlong_sn_list_json 或预报 SN 子记录。
- 预报字段可以作为未来业务比较的输入，但本 TDD/CC 不实现数据比较、差异展示、差异处理或由差异触发的限制。
- CC-GIN-007 不修改 API04 的 Payload、发送、幂等、回传日志或库存行为。其后 CC-GIN-009 已按本节设计调整 API04：仍只从实际 Picking / Move Line 取数；不比较预报与实绩，也不定义差异处置。

#### 适用范围保留

API05 继续应用 TDD v1.4 规则：按 product.tracking 区分真实 SN 与原材料托盘分配行；完成自身 snList 与盘点指令的数量、产品关联校验；不读写 stock.quant。API01 的 businessType 条件不得套用到 API05。API03 无 snList。

#### API01 设计追踪

| 规则 | 设计落实 | 后续 CC-GIN-007 验证 |
|---|---|---|
| 保税业务 serial 产品完整 SN、单条数量为 1、请求内去重 | API01 Add 在写 Order 前按 owner、productCode、product.tracking 校验 | CC-TEST-059–063、067 |
| 保税业务 raw 原材料可省略 SN；有行时以 productCode 占位并按托盘数量汇总 | 复用现有 Order 预报明细字段，不创建物理托盘 | CC-TEST-064–067 |
| 非保税业务忽略 snList | API01 按 businessType 分支绕过 snList 的 required/type/业务校验和持久化 | CC-TEST-057、058 |
| 预报与实际数据分离 | API01 写 Order 预报；API04 仅读取已保存实际 picking/move line | CC-TEST-068、069 |
| 错误整单原子性、4000 字符响应和完整日志 | 复用现有事务、Error 与 API 日志组件，不新建模型 | CC-TEST-063、066、068 |
## 5. 日志与失败重试

- 复用 `world.depot.api.log`。每次调用按钮都创建独立新日志行，记录 Endpoint（脱敏后）、请求 JSON、HTTP 响应、状态码与错误；代码不得 write/unlink 之前的 API 日志。
- Endpoint 未配置、Payload 缺必填、传输异常、HTTP 非成功或响应无效时，当前 attempt 记失败并返回可理解提示；不触发后台重试。
- 用户编辑并保存 Form 后再次点击，会读取最新 ORM 值，并新增另一条日志；上一日志的请求、响应和结果不改变。
- URL userinfo 及敏感 query 值不得进入日志明文；不对业务 Payload 做整体脱敏。
- 不新增 attempt、回传状态、监控、告警、专用日志或认证模型。

## 6. 自动化测试输入与验证结果

依据 [CC-GIN-003 v1.4](../implementation/CC-GIN-003-v1.4.md) 的自动化条件。ATR-RUN-041 首次失败和 ATR-RUN-042 七项定向通过均保留。ATR-RUN-043 Ginlong 全量 30 个 post-tests、ATR-RUN-044 `worlddepot` 全量 8 个 post-tests 均通过；ATR-RUN-046 针对用户最后确认的混合状态阻止与 JSON string 序列化测试通过；ATR-RUN-047/048 最终全量均为 31 项、0 failed / 0 error，RUN-048 还覆盖六位小数舍入和尾零清理。Odoo Shell ORM 只读确认 API02/08 持久化明细、API06 计算字段、产品 owner/weight 与 move line 字段均已在 registry，且无 Ginlong callback Wizard。测试覆盖同码跨 owner 创建/更新、项目货主查询消歧、API01/03 产品定位、API02/08 已保存明细与状态 Payload、混合状态禁止发送/追加日志、API06 实际托盘计数/重量/覆盖及 string Payload、失败重试和日志追加。重量来源依 V3.2 API07 `weight` 确定为 `product.ginlong_weight`；上述用户确认事项不再是 Open Items。

已完成的 Mock 证据不等于完整 Ginlong 契约通过：

| 接口/场景 | 当前状态 |
|---|---|
| 持久化 Notebook、无回传 Wizard、API04 / API10 Form 数据保存后重读 | 自动化通过 |
| API04 完整可用字段 Mock POST / 成功响应 / 失败修改重试 | 自动化通过；真实 Ginlong 未调用 |
| API10 从选中的实盘结果 Mock POST，Add/Del | 自动化通过；撤销/部分范围外部语义仍 Open |
| API02/08 状态 | 单明细与一致状态的本地 Mock Payload 通过；若明细混合 Y/N，则阻止发送并追加错误日志，专项自动化通过 |
| API06 托盘数 | 选中实际 `package_id` 去重、手工覆盖、净/毛重保存与 Mock 自动化通过 |
| API06 重量 | 使用 V3.2 API07 `weight` 字段落入的 `product.ginlong_weight` 乘实际备货数量；WMS 原生 `product.weight` 不作为本接口重量来源。此来源已由资料与实现确认 |
| API06 数值类型 | 按用户最后确认和 V3.2 JSON 示例发送规范化 JSON 字符串；专项自动化覆盖整数及小数值 |
| API07 | API01/03/05/07 使用货主+产品编码复合键；跨 owner 同码创建、查询及更新自动化覆盖；相关 WMS 单字段搜索改为 owner 消歧或报歧义 |
| 完整浏览器人工操作、真实 Ginlong、生产 | NOT RUN；完整人工 WMS E2E 留最终集成 CC |
| CC-TEST-010/017/019 | 引用既有 ATR-RUN-026/014/016，通过且本次未重做 |
| 完整保留 WMS 回归 CC-TEST-024 | 按既有状态单独跟踪；本次回传测试不代替 |


### TDD v1.5 提议验收（尚未实施 / NOT RUN）

以下仅为拟议的 API01 专项验证要求，不是执行结果，也不替代 CC 验收：

- 使用真实 Ginlong HTTP 路由及 Odoo ORM，覆盖保税 businessType 下 serial 必填、完整单件 SN、重复 SN、产品匹配、raw 原材料省略 snList、raw 多托盘分配、同托盘混装及逐产品数量核对。
- 覆盖非保税 businessType 下 snList 缺省、合法、null、错误类型和错误行内容；只要其余报文合法，snList 均不进入业务验证或持久化。
- 各失败请求须证明无部分 Order、Order 子行、货主新建副作用或成功幂等结果，并核对固定 Ginlong 响应格式及完整错误日志。
- 成功请求须通过 ORM 断言只写入入库 Order 预报数据；前后对比 stock.lot、stock.quant.package、stock.move、stock.picking、stock.quant 无新增或变化。
- API04 回归仅验证它从实际已完成 picking/move line 取数，不读取 API01 预报；本 TDD 不要求改写或重测其既有独立组件功能。
- 完整测试范围、运行顺序和 HVR 操作由新 CC-GIN-007 冻结后执行；本轮没有运行测试或人工 HVR。
## 7. API09 与 Ginlong 管理界面（CC-GIN-004 修订）

### 7.1 API09 数据语义与来源

- Ginlong V3.2 API09 请求必填 `owner`、`warehouse`；响应为完整 `inventoryList`，明细字段为 `productCode` 与 `quantity`，不分页、不增加请求产品过滤或协议外字段。
- `quantity` 定义为 Odoo 当前库存记录所表达的**实际物理在库数量**。查询 `stock.quant.quantity`，不减 `reserved_quantity`，不以可用量代替，不执行任何库存写入或库存移动。
- 结果按 `(ownerCode, warehouseCode, raw productCode)` 区分和汇总；必须通过货主编码及原始 Ginlong 产品编码识别数据，不依赖内部 `default_code` 作外部产品码。
- Karl Rapp WMS 执行现场作业并提供结果；Odoo 接收结果并由既有 `stock.picking` / 原生库存机制记录。此设计只读取 Odoo 已有库存记录；不实现或假定 Karl Rapp 库存同步已完成。

只读源码和 Odoo ORM 检查（数据库 `odooce_karlrapp`，未写入数据，结束时回滚）发现：

| 对象 | 源码/Registry 可用字段 | 当前开发库实际数据 | 结论 |
|---|---|---|---|
| 货主 | `res.partner.ginlong_owner_code`；`stock.quant.owner_id` 关联 `res.partner` | 开发库当前无 Ginlong owner partner、内部 quants 为 0 | API09 先以请求 owner code 精确查找 partner，再以其 ID 过滤 `stock.quant.owner_id`；不存在的 owner 返回空清单，绝不回退到其他货主 |
| 仓库 | `stock.warehouse.code`；内部库位通过 `view_location_id` 界定 | 当前仅 1 个仓库：`KRWH` / `KarlRapp-WH` | API09 按请求 warehouse code 精确匹配现有仓库；未知编码返回校验错误且不回退到其他仓库。当前不建映射模型；未来多仓时按 Ginlong 要求扩展现有仓库字段 |
| 产品 | 当前有 `product.product.default_code`、`ginlong_owner_code`；TV 只读核查未发现独立原始 `ginlong_product_code` 字段 | 8 个产品有 Ginlong owner code，当前均为 `2110`；无跨 owner 同码样本 | 目标设计新增/迁移原始 Ginlong `productCode` 到变体字段；`default_code` 仅用于 Odoo 内部 owner+productCode 组合编码 |
| 库存 | `stock.quant.quantity`、`reserved_quantity`、`location_id`、`owner_id`、`product_id` | 当前内部 `stock.quant` 为 0 | 货主维度由 `stock.quant.owner_id` 与 `res.partner.ginlong_owner_code` 匹配；目标响应产品编码从 `product_id.ginlong_product_code` 读取。模拟夹具验证隔离，未验证真实库存或 KR 同步 |

源码核对还发现，现有 `worlddepot` `/my/stock_report` 只筛内部库位，并可按 Odoo `warehouse_id`、location、product 过滤，直接搜索 `stock.quant`，没有 Ginlong owner 隔离。本设计按项目负责人决定以 `res.partner.ginlong_owner_code` 定位 partner，并用 `stock.quant.owner_id` 限定该货主库存；目标响应产品编码来自 quant 产品的原始 `ginlong_product_code`，不暴露内部组合 `default_code`。API07 产品主数据仍按 `owner + raw productCode` 识别，但 API09 库存所有权以 quant 的 owner 关系为准，不从产品模板/变体 owner 字段推算或跨货主合并。

API09 先精确查找 `res.partner.ginlong_owner_code`，再按 `stock.quant.owner_id` 过滤；对指定 `warehouse` 精确查找一个 `stock.warehouse.code`，不存在或不唯一时拒绝请求，不能回退到唯一仓库。当前数据库字段 `stock.warehouse.code` 为短码；本地测试验证匹配短码及未知值隔离，不声称任意 40 字符 Ginlong 仓库码已联调兼容。响应回显请求中的 owner、warehouse；不以显示名称匹配或跨货主合并。

### 7.2 API09 只读实现约束与组件验证

- 请求以 Ginlong owner code 查找 `res.partner.ginlong_owner_code`，并以 partner ID 过滤 `stock.quant.owner_id`；仓库参数精确匹配现有 `stock.warehouse.code`，未知值拒绝。产品编码从 `stock.quant.product_id.ginlong_product_code` 读取。该原始编码字段属于变体；不得将内部组合 `default_code` 放入响应。不增加映射模型。
- `quantity` 对同一 `(ownerCode, warehouseCode, productCode)` 的物理库存行求和，保留 V3.2 的 DECIMAL(18,6) 响应定义；不得减预留量。
- API09 调用链只做搜索/读取和响应构造，不调用 `stock.quant.create/write/unlink`，不创建或过账 picking/move，不做库存调整。
- 若开发库仍无真实库存记录，组件测试通过 Odoo ORM fixture 建立**明确标记为模拟数据**的库存记录，覆盖两个货主同码隔离、指定仓库过滤、物理数量汇总、不扣预留量及查询前后库存不变。此类测试只能证明 API09 查询逻辑，不证明 Karl Rapp → Odoo 的真实同步。
- 真实库存同步/数据来源验证不在本 CC 伪记通过；由后续本地集成或经授权的联调工作按实际环境核验。

### 7.3 管理界面边界

Ginlong 菜单作为现有 WMS 管理入口的轻量导航，只提供：

1. 已有 API Settings 入口（沿用现有 Endpoint、限流和设置能力，不增加 API01–10 启用开关）；
2. 现有 `world.depot.api.log` 的 Ginlong 过滤查询；
3. 现有入库、出库、盘点和产品记录的查询入口；
4. 失败出站日志到原业务单据的定位，之后由用户在原单据修正并调用现有手动回传按钮。

不创建监控平台、重发中心、平行 API 日志、独立业务流程或 JSON 编辑器。现有 `world.depot.api.log` 增加一个 Ginlong 业务记录 `Reference` 字段，失败回传日志关联原业务单据；尚未创建业务记录的失败日志不伪造链接。由 `stock.group_stock_manager` 取得只读访问，不新建角色；Settings 仍由 Odoo 系统管理员访问。业务查询域分别使用入库/出库单 `ginlong_owner_code`、盘点单 `owner_code`、产品 `ginlong_owner_code`。

### 7.4 API09 测试范围

CC-GIN-004 自动化和组件测试至少覆盖：必填请求字段和响应契约；按 owner+warehouse 过滤；跨 owner 同 productCode 隔离；完整产品列表且无分页；`stock.quant.quantity` 汇总且不减 reservations；模拟库存数据标识；严格只读；无真实 KR 同步证据时明确保持“未验证”。管理 UI 覆盖菜单、现有 Settings 入口、日志过滤、业务记录入口、失败日志源单定位；完整浏览器/WMS 人工 E2E 留 CC-GIN-005，真实 Ginlong HTTP 联调留 CC-GIN-006。

## 8. 版本追踪

| 版本 | 日期 | 变更 | 状态 |
|---|---|---|---|
| v0.4 | 2026-11-18 | 原冻结设计基线，Wizard 业务数据确认界面 | Frozen with Open Items；保留原件 |
| v0.4.1 | 2026-11-18 | 回传 Base URL/无鉴权事实补充 | 历史事实补充；保留原件 |
| v0.5 | 2026-11-18 | 依用户确认改用标准持久化 Form/Notebook；明确最小持久化字段、已保存 ORM 读取、固定 POST/JSON/Action、追加式日志及逐接口 Open Items | 实施修订；待后续技术评审/冻结 |
| v0.6 | 2026-11-18 | 用户最终规则：API07 owner+productCode，API02/08 新增持久化实收/实发明细，API06 基于实际 package_id/数量和产品重量并提供人工覆盖；补充测试和未决项 | 用户授权实施；未冻结 |
| v0.7 | 2026-11-18 | 记录 API07 跨 owner 查询与受影响 WMS resolver 回归、API02/08 持久化明细 Payload、API06 实际数量/托盘/重量及覆盖测试；纳入用户最终确认的混合状态阻止、API06 JSON string 与 Ginlong weight 来源；记录全量自动化及 ORM 核验 | 历史实施验证修订；保留 |
| v0.8 | 2026-11-18 | 补充 API09 实际物理库存语义、产品 owner+productCode 身份及 owner+warehouse+productCode 库存维度；明确单仓库直接查询、失败日志业务关联字段、既有库存管理员只读权限、模拟库存测试与真实 KR 同步验证边界 | Frozen — Human Review APPROVED |
| v0.9 | 2026-11-18 | 按项目负责人后续明确决定，修订 API09 owner 来源为 `res.partner.ginlong_owner_code` → `stock.quant.owner_id`，warehouse 按 `stock.warehouse.code` 精确匹配并隔离未知值；引用 CC-GIN-004 v1.1 关闭补充，v0.8 原件保留 | Frozen — Human Review APPROVED；模板同步仍 BLOCKED |
| v1.0 | 2026-11-19 | 将 Ginlong `productCode` 映射为 template、owner 建 variant；确认共享属性归属、productForm/tracking、本地产品识别和旧数据迁移设计；保留 v0.9 Frozen 原件 | Frozen with Open Items；Human Review APPROVED |
| v1.1 | 2026-11-21 | 补充 API07 HVR 人工结果、Add/重复 Add 与 Edit 行为、业务错误及字段错误摘要；记录 `productName=12345` 的项目负责人验收决定和 HVR07-22 证据限制；保留 v1.0 冻结原件 | Review Draft；等待 Human Review |
| v1.2 | 2026-11-22 | 根据项目负责人确认，补充 API01/API05 基于 `product.tracking` 的 SN 清单、产品匹配、数量汇总、重复 SN、写入前拒绝和明确错误要求；保留 V3.2 示例差异说明、API01/API05 HVR 及 Odoo 自动化证据；不修改 v1.0 冻结原件 | Review Draft；等待 Human Review |
| v1.3 | 2026-11-22 | 明确单条真实 SN quantity=1、请求内 `(productCode, productSN)` 身份键、托盘不参与查重、不同产品/业务单据可复用 SN、API05 可引用未入库 SN；补充多产品多托盘 API01 HVR 和自动化证据 | 历史 Review Draft；保留 |
| v1.4 | 2026-11-23 | 为非 SN 原材料定义 `productSN=productCode` 的托盘数量分配行；允许相同原材料伪 SN 跨托盘重复；要求所有产品按 `snList` 汇总与 details 对账并持久化托盘分布 | Review Draft；等待 Human Review |
| v1.5 | 2026-11-23 | 将 API01 snList 规则限定于 businessType=保税_海外收货入库；其他业务类型不处理、不校验、不保存到 Order，但日志按既有机制留存原始请求；区分 Order 预报与实际 Picking；明确本 CC 不实现预报/实收差异比较；API04 不变 | Frozen with Open Items；Human Review APPROVED |
| v2.7 | 2026-12-01 | API02 收货确认与回传合并为一个按钮；固定发送 Y；失败后只重发；取消订单禁止确认。核实 API08 已采用同类单按钮交互 | Implementation Change；Human Review 待审 |
| v2.8 | 2026-12-01 | API01–API10 的 `exceptionInfo` 上限调整为 4000 字符；公共 Error、静态字段配置、回传原文解析和 Strict Mock 同步；日志保留完整异常及响应 | Implementation Change；本地自动化验证通过，待 Human Review |
| v2.9 | 2026-12-01 | API01 保存的序列号/托盘预报在创建唯一 Incoming Picking 时映射到实际待收货 move line、原始 SN Lot 及原始 palletCode Package；不自动 Validate；API04 仍只读取已 Done 的实际 Picking | Implementation Change；定向自动化通过，真实 HTTP/UI 验证进行中 |

## 9. TDD v1.0 Human Review 与冻结记录（历史）

| 项目 | 记录 |
|---|---|
| Human Review | TDD v1.0 获 APPROVED；项目负责人李建强；2026-11-19（不代表 v1.1 已批准） |
| 冻结决定 | TDD v1.0 Frozen with Open Items；取代 v0.9 为当前设计基线，旧版保留 |
| 实施授权 | 按 CC-GIN-005 v1.1 与 Implementation Plan v1.8 执行本地开发、自动化/ORM 集成及浏览器验证 |
| 外部边界 | 不访问真实 Ginlong、生产或 KR/Gateway 环境；真实 Ginlong 联调留 CC-GIN-006 |
| 模板同步 | BLOCKED；沿用已批准例外，不标记 PASS |

## 10. TDD v1.5 冻结记录（历史批准基线）

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；项目负责人李建强；2026-11-23；有条件评审意见已落实 |
| 冻结决定 | TDD v1.5 Frozen with Open Items；作为当前 TDD 基线；TDD v1.0 与 v1.1–v1.4 历史文件保留 |
| 上游基线 | [SRS v1.2 Frozen with Open Items](../requirement/SRS_ginlong_apis-v1.2.md)；[Implementation Plan v1.9 Frozen](../implementation/IMPLEMENTATION_PLAN_ginlong_apis-v1.9.md) |
| 当前 CC | [CC-GIN-007 v1.0 Frozen](../implementation/CC-GIN-007-v1.0.md)；授权本地实施与自动化/组件集成测试 |
| 本次范围 | API01 预报接收与保存；API04 仅验证实际 Picking 数据来源独立性；不开发预报/实收比较、差异展示或差异处置 |
| 先前草稿 | TDD v1.1–v1.5 Review Draft 保留；本文件为修订后冻结版本 |
| 模板同步 | BLOCKED；沿用既有批准例外，不标 PASS |


## 11. 业务有效性驱动的 Add 生命周期幂等

### 11.1 目标及源码证据

API01/03/05 的 Add 判重依据当前有效订单，不依据历史成功幂等记录；订单取消后可重加。API07 不再执行“有效记录存在即拒绝 Add”：它按当前 `(owner, productCode)` 记录 Upsert，归档变体可按既有规则恢复；历史 Add 幂等记录不得阻止有效产品更新。旧业务对象、幂等记录及 API 日志不覆盖、不删除。

源码核对发现：`mymodules/ginlong_apis/idempotency.py` 的 `has_successful_once_for_business_key` 与 `duplicate_error_for_completed_request` 只检查历史成功幂等行；`execute` 在指纹重放前会拦截历史成功业务键，而移除该拦截后相同指纹仍可能重放旧成功响应。`mymodules/ginlong_apis/models/api_control.py` 当前唯一键 `(api_code,business_key,request_fingerprint)` 不容许相同 Payload 的后续生命周期建立独立历史行。`services.py:ensure_api07_add_is_new` 以 `active_test=False` 搜索任意 owner+productCode 变体，并检查成功幂等历史，故归档产品也永久阻塞。API01/03/05 Delete 搜索所有状态，存在多轮 cancel 历史时可能 `limit=2` 歧义。WorldDepot 入库单现有 `@api.constrains` 通过 ORM 搜索同项目、同 reference、非 cancel 单；该搜索型 constraint 不能单独保证并发原子性。未发现出库单、盘点单相应的数据库有效键唯一保障。

### 11.2 通用组件边界与业务键作用域

通用 Idempotency 不引用 Odoo 业务模型名、状态字段或取消/归档值。业务适配器提供有效性策略：按本对象定义的业务键查找当前有效记录，并提供不透明记录身份；通用层只协调策略结果、请求指纹、事务执行、生命周期事件键和历史审计，不决定业务模型/字段/状态或重复错误语义。

适配器矩阵：API01 全局按 `inboundOrderNo` 查询，API03 全局按 `outboundOrderNo` 查询，API05 全局按 `countOrderNo` 查询，三个键均不含 `project`，`state != cancel` 有效。API07 按 `(owner, productCode)` 查询；active 变体作为 Upsert 更新目标，归档变体按 §11.6 恢复并复用。API01/03/05 的跨 project Add 判重是全局的；新订单归属和 Delete 目标仍遵循当前 API User 的 project 访问机制，冲突响应不得泄露其他 project 单据详情。API07 的 project/API User 认证前置条件保持不变。

### 11.3 API01/03/05 Add 执行顺序提案

本节的重复 Add 拒绝规则只适用于 API01、API03、API05，不适用于 API07。API07 的 actionless Upsert 流程见 §17。

1. 认证、Required/Type 校验、Action 解析及已有契约校验按原顺序完成。
2. 对 Add 调用业务适配器的有效性策略；若有效对象存在，立即返回重复业务错误，不论 Payload 指纹是否相同，不调用创建 Handler，也不重放旧成功响应。
3. 若没有有效对象，使用现有 `ginlong.api.idempotency.event_key` 保存本次业务生命周期的事件身份；Add 创建新周期时生成新的不透明事件键，Delete 事件键关联到适配器返回的当前订单记录身份。无需新增 `lifecycle_id` 字段。当前事件结果可重放；历史生命周期结果不匹配新事件键，因此不阻塞、不回放。
4. 业务创建与该生命周期幂等成功结果在同一 Odoo 事务中提交；业务失败时整体回滚，不留下部分业务记录或成功幂等行。
5. 由业务模型的数据库级有效键唯一性裁决并发 Add。竞争失败事务回滚后，仅将已识别的有效身份唯一冲突映射成重复错误；其他完整性异常按原错误分类处理。
6. API01/03/05 Delete 仅定位有效记录并按原规则置 `cancel`。已取消历史记录不参与 Delete 目标选择；不物理删除历史。API07 使用标准归档，无 Ginlong Delete。

### 11.4 幂等历史与生命周期事件键

现有 `event_key` 字段可表达订单的新业务周期身份。API01/03/05 执行 Add 时，入口适配器先判断有效记录：Add 已存在则返回重复错误；没有有效记录的 Add 生成新事件键；Delete 使用当前订单记录的稳定不透明身份。API07 不沿用“有效记录存在即拒绝 Add”规则：有效产品请求被映射为 repeatable Edit 并执行 Upsert；创建分支的历史成功幂等记录不得阻止后续更新。订单生命周期历史行的 `event_key=False` 旧数据保留原值，成功响应、指纹、状态和日志不改写。业务失败随 Odoo 事务回滚，不留下成功幂等行；无外部 Request ID 时不宣称跨网络 exactly-once。

### 11.5 并发有效键唯一性

ORM search 后 create 不是并发保障。需为四类业务模型分别建立数据库原子唯一性：模型保存一个由其自身有效状态派生的 active identity；有效时携带业务键，订单取消/产品归档时释放该 identity，历史记录仍保留。数据库唯一约束允许无效历史记录并存。API01 现有 Python `@api.constrains` 需增加原子保障；API03、API05 和产品变体也需补齐。实现不得用进程内锁、Worker 本地缓存或串行测试替代数据库唯一约束。

采用存储计算的有效身份字段（有效时写全局业务键，cancel/archive 时写空值）及 ORM `_sql_constraints` 唯一约束。入库、出库和盘点身份只包含各自订单号，不含 `project`；产品身份使用无歧义的 `(owner, productCode)` 编码。ORM 只读预检已在 odooce_karlrapp 中完成：API01/03/05 全局有效订单号及 API07 active owner+productCode 均未发现重复组。若其他环境升级前发现冲突，停止升级并报告，不自动合并、删除或取消任何记录。

### 11.6 API07 归档后的 Upsert

Odoo 18 `product.product` 原生在 `(product_tmpl_id, combination_indices)` 上使用仅对 `active=True` 生效的唯一索引。TV 源码核对及 Odoo Shell 回滚事务验证表明：归档后恢复原变体可以保持原记录 ID 和 owner/productCode 关联，并恢复唯一 active 组合。最小方案是 API07 Upsert 在共享模板及属性校验通过后恢复同一归档变体；不新建第二个变体，不改写历史业务关联，不新增恢复/归档状态机。当前数据库没有归档 Ginlong 产品变体，故现存历史引用统计为零；自动化测试仍需覆盖带引用记录的归档/恢复行为。

### 11.7 Delete 与存量数据

API01/03/05 Add 的存在性查询按全局业务键；Delete、Edit 目标仍按业务键、当前 API User 的 project 和有效状态查询。多条已 cancel 历史不构成歧义；同一 project 若存在有效对象则只允许命中该对象。跨 project 冲突错误不包含源 project 的单据详情。历史单据、幂等行和日志完整保留。

迁移/约束启用前检查四类对象的有效重复业务键。发现已有重复时只输出记录 ID、键和状态供处理，不自行修改业务数据。历史成功幂等记录与请求日志完整保留。

### 11.8 自动化与人工 HVR 追踪

API01/03/05 的生命周期验收矩阵见 [CC-GIN-008 v1.0 Frozen](../implementation/CC-GIN-008-v1.0.md)：覆盖 Add 冲突、Cancel 后重建、历史保留及并发唯一性。API07 不属于该重复 Add 拒绝矩阵；其验收覆盖无 `action` 首次创建、自动创建/复用 owner、相同/变化 Payload Upsert 更新同一变体、Add/Edit 日志、归档变体恢复和校验失败事务回滚。测试走真实 HTTP 入口、Odoo ORM 和实际数据库事务；既有 HVR 结果只证明当时的 Action 契约，本轮 actionless Upsert 尚无新人工 HVR 结果。

### 11.9 冻结决策和剩余 Open Items

| 决策点 | 当前状态 |
|---|---|
| 全局业务键 / project 权限边界 | 已冻结；业务键不含 project，订单归属、Delete/Edit 权限仍按现有 project |
| 幂等生命周期字段 | 已冻结；复用 `event_key`，不新增 `lifecycle_id` |
| Odoo 有效键唯一性 | 已冻结；存储计算有效身份 + ORM 唯一约束；迁移前发现重复即停止 |
| API07 归档 Upsert | 已冻结；恢复既有变体，保留原 ID 与业务关联 |
| 并发事务测试 | CC-GIN-008 自动化门禁；未执行项必须如实记入 ATR，不得在 CC 关闭前留未决强制项 |
| 模板同步 | BLOCKED；沿用已批准例外，不记 PASS |

TV-GIN-008 的实证见 [报告](../context/report/TV-GIN-008-v0.1.md)。

### 11.10 Human Review 补充：Edit/Del 仅作用于有效订单

项目负责人于 2026-11-24 确认，API01/03/05 的业务有效性必须同时约束支持的 Add、Edit、Del 操作：

1. Add 继续按全局业务键检查有效记录；存在有效单据时拒绝，不存在有效单据时允许新生命周期。
2. Edit 只能定位当前 API User 项目内的有效订单；已取消历史不能被 Edit 恢复或修改。API01 V3.2 对外 Action 仍为 Add/Del，本补充不增加 Ginlong API01 Edit。
3. Del 只能定位当前 API User 项目内的有效订单并将其设为 `cancel`。没有有效订单（包括只存在 `cancel` 历史订单）时返回业务错误，不调用取消 Handler。
4. Del 的有效性判断必须在幂等结果查找/重放前执行。无有效记录时不得因历史成功幂等行返回成功，也不得为拒绝请求新增成功幂等记录。这个拒绝不区分相同或不同 Payload；历史订单、既有幂等记录和日志均保留。
5. 重新 Add 创建新的有效订单后，Del 使用新订单记录身份建立新的生命周期事件并可成功取消。

以上为对第 11 节已冻结生命周期设计的补充；不改变业务唯一键、project 权限、历史留存、API 字段或其他幂等规则。

## 12. TDD v1.6 冻结记录

| 版本 | 日期 | 内容 | 状态 |
|---|---|---|---|
| v1.5 | 2026-11-23 | API01 预报规则及实绩边界 | Frozen with Open Items；历史批准基线 |
| v1.6 | 2026-11-24 | 全局有效对象 Add、事件键生命周期幂等、有效键数据库唯一性及 API07 归档恢复 | Frozen with Open Items；Human Review APPROVED |
| v1.6 Human Review 补充 | 2026-11-24 | API01/03/05 Edit/Del 先检查当前有效记录；重复 Del 在订单取消后返回业务错误，不重放旧成功结果 | 已批准；纳入 CC-GIN-008 收尾验证 |

Human Review：APPROVED；项目负责人李建强；2026-11-24；批准冻结文档并进入 CC-GIN-008 实施。模板同步 BLOCKED，沿用已批准例外，不伪记 PASS。


## 13. CC-GIN-009：API02/API04 业务来源对齐（v1.9 当前设计）

本节取代 TDD v1.7 §13 中已实施部分。TDD v1.7 原件保留为历史；其他 API 的既有设计、共享字段和数据模型不因本节改变。

### 13.1 API02：订单状态回传

- 用户在入库 Order 表头点击“收货确认并回传锦浪”。非取消订单若尚未处于 `arrive`/`inbound`，先调用既有 `action_mark_arrived()`，将业务 `status` 设为 `arrive` 并写一条 Chatter 操作日志；不改变订单生命周期 `state`。
- 完成业务确认后构造 API02 Payload，`receiptConfirmed` 固定为 `Y`，并同步 POST 到管理员配置的 Endpoint。不得再构造 planning→N 的业务回传。
- 回传失败或结果未知不撤销已保存的 `status` 和业务日志。用户重试仍走同一个按钮；当状态已为 `arrive`/`inbound` 时跳过 `action_mark_arrived()`，只运行现有重复回传判定/HTTP 发送流程。
- `state=cancel` 时，表单隐藏按钮，服务端方法仍需主动拦截并抛出 `UserError`，确保不改变状态、不写收货日志且不发送 HTTP。
- 保留 `ginlong.api.idempotency`、API Event、`world.depot.api.log`、重复回传确认及事件级并发保护。不因重复回传确认而重复执行收货业务动作；确认后仍真实发送新的 HTTP 请求。
- 不读取 Picking、move line 或旧 `ginlong.inbound.receipt.detail`；不创建 Picking、不移动库存。旧收货明细模型及历史行继续保留但不参与 API02。
- 旧收货明细模型、字段和历史行停止被 API02 读写，移除维护入口；模型和历史数据保留。API06 共用的 Picking/Move Line 字段与入口保持不变。

### 13.2 API04：每张 Picking 独立事件

- 用户在 Inbound Order 的 Ginlong APIs Tab 手动点击回传。服务端查询当前订单的 `stock.picking`，条件为 `inbound_order_id = 当前订单`、`state = done`、`picking_type_id.code = incoming`；不读取手选标记，不要求用户选择 Picking。
- 每张 Picking 单独生成 API04 Payload、`ginlong.api.idempotency` Event 与 `world.depot.api.log` 发送记录。Event 身份使用 Picking 模型/ID、订单业务键和 `date_done`；API04 配置不将可变 Payload 指纹并入 Event 身份。已成功 Event 再次触发时跳过；失败或结果未知仅在用户再次点击时重试，并为实际 HTTP 尝试追加新 API Log。无合格 Picking 时不发送并记录失败日志。
- Payload 的产品、SN、数量和托盘取该 Picking 的完成 move lines；`operator` 使用 Picking 实际确认用户的 login，`operationTime` 从 `date_done` 格式化。标准 `button_validate` 使 Incoming Picking 进入 Done 后，如该 Picking 有所属 Inbound Order 且尚无记录，写入 `ginlong_actual_inbound_operator_id`；不覆盖历史确认人。历史 Done Picking 若该字段为空，不推断或补造身份，本次 Payload 校验失败并提示缺少实际确认人。
- 不增加逐 SN 人工维护，不读 API01 预报数据，不创建批次模型，不改变库存和 Picking 状态。一个 Picking 的操作员/完成时间按现有 Picking 级事实用于该 Picking 的 SN 项。
- 同一订单多张 Picking 分别发送 `CREATE` 是本地项目约定；Ginlong 是否接受该外部调用模式仍留真实联调。Mock 成功不表示外部契约已确认。

### 13.3 UI 与结果记录

- 入库单原有 Ginlong APIs Notebook 只保留 API02/API04 手动回传按钮和只读成功状态、回传时间、错误信息。
- API02 最近结果根据订单来源 API Log 查询；API04 最近结果汇总订单及相关 Picking 来源 API Log。业务状态 Chatter、API Event 和 API Log 保持各自用途，不相互替代。
- 不恢复 Wizard、不增加用户 JSON 编辑器、不要求重复录入收货事实。

### 13.4 实施及验收要求

- CC-GIN-009 v1.0 冻结并已授权实施。自动化和组件集成使用本地 Odoo、Mock HTTP；不访问真实 Ginlong/生产。
- API02 核验状态映射、收货操作不改变 `state`、无 Picking 时仍可回传、旧详情不再作为数据源、业务日志/Event/API Log 独立可查。
- API04 核验当前订单 + Done + Incoming 条件、无合格作业阻止发送且记录 Log、每 Picking 独立 Event/Log、成功跳过、失败人工重试、实际 Move Line 数据和实际确认人/`date_done`、库存无副作用。
- 模板同步继续 BLOCKED，沿用批准的流程例外，不记 PASS。独立人工 HVR 不属于 CC-GIN-009 验收；关闭后回到项目 API02/API04 人工 HVR。

### 13.5 外部待确认

| 事项 | 当前处理 | 阻塞范围 |
|---|---|---|
| Ginlong 是否接受同一 `inboundOrderNo` 下每张 Picking 各自发送 `CREATE` | 本地按 Picking 单独 POST，并以 Mock 验证 | 不阻塞本地开发与 CC-009 自动化；阻塞真实 API04 联调 |
| 模板同步 | 继续沿用批准例外 | 不阻塞本 CC |

### 13.6 版本与冻结

| 版本 | 日期 | 内容 | 状态 |
|---|---|---|---|
| v1.7 | 2026-11-24 | CC-GIN-009 业务来源设计及冻结基线 | Frozen with Open Items；历史保留 |
| v1.8 | 2026-11-24 | 按 Human Review 批准完成 API02 状态操作、API04 Picking/Event/实际确认人设计及 CC-009 测试追踪 | Frozen with Open Items；Human Review APPROVED |
| v1.9 | 2026-11-24 | 冻结 CC-GIN-009 决定：API02 收货操作只写 status；API04 稳定 Picking Event、实际确认人/date_done、成功跳过及失败人工重试；外部分批协议留联调 | Frozen with Open Items；Human Review APPROVED |
| v2.0 | 2026-11-25 | 批准 CC-GIN-010：API02/04/06/08 基于稳定业务事件串行、规范化 Payload 指纹、成功/未知确认、Event/Log/Chatter 追溯及组件集成验收 | Frozen with Open Items；Human Review APPROVED |

Human Review：APPROVED；项目负责人李建强；2026-11-24；批准 CC-GIN-009 文档修订及本地实施。真实 Ginlong、生产和独立人工 HVR 不在本 CC 授权范围。模板同步仍 BLOCKED，沿用批准例外。

### 13.7 CC-GIN-009 冻结实施细化（v1.9）

1. action_mark_arrived() 只写 status='arrive'；必须保持订单生命周期 state 不变，并利用现有跟踪/业务日志记录操作。
2. 标准 stock.picking.button_validate() 将有入库订单关联的 Incoming Picking 转为 done 后，若没有可靠确认人来源，则记录本次实际操作用户到 Picking 级字段；不覆盖已有实际确认人。
3. API04 Event 身份由 Picking 记录身份、订单业务键和 date_done 构成；Payload 指纹不参与事件身份。成功 Event 后续跳过；失败/结果未知只在用户再次点击时重发，并为每次 HTTP 尝试追加 API Log。
4. API Log 的 source_record 关联支持从订单页汇总查看 API04 的 Picking 级日志。无合格 Picking 时不发送并记录失败 Log。
5. 本地逐 Picking Mock 是已批准的项目行为验证。Ginlong 对同一订单多次 CREATE 的接受语义保持 CC-GIN-006 联调 Open Item。


## 14. API02/04/06/08 通用重复回传确认设计（CC-GIN-010）

本节经项目负责人批准并冻结。复用 `ginlong.api.idempotency`、`world.depot.api.log`、来源记录 Chatter 及单一通用 `TransientModel` 确认向导。API10 和既有业务 Payload/事件单位不改变。

### 14.1 规范化指纹与稳定身份

- `stable_event_key` 依据 API、配置的业务来源键、Action 和当前事件粒度生成；不含 `write_date`、用户、标签页、确认令牌及 Event 行 ID。它用于所有并发请求共用一个 ORM 协调记录。
- `request_fingerprint` 计算独立版本指纹：递归按对象键排序；不受空白及 JSON 序列化紧凑度影响；整数值与等值整数浮点归一；保留 JSON 数字与数字字符串的类型差异。API04/API06 的 `snList` 是无顺序业务数组，指纹只对规范化行内容排序，保留重复项；真实出站 `payload` 原样按现有构造器生成。
- API02/04/06/08 配置移除 `write_date`/`date_done` 版本判重。API04 仍按每张 Picking 一个稳定业务事件；API06 保持订单级聚合事件；API02/08 保持订单级状态事件。

### 14.2 幂等表上的事件协调

- 在既有 `ginlong.api.idempotency` 增加稳定事件协调键、事件父子关系、确认令牌/用户/时间、执行代次、执行中及完成时间字段。每个发送尝试以 `stable_event_key + generation` 派生数据库唯一 `execution_slot`；同一稳定事件、同一代次只能创建一个尝试 Event，不受 Payload、用户、标签页或确认令牌差异影响。根 Event 保留协调身份，子 Event 不抢占根键。
- 每次实际发送建立独立 Event；失败可人工重试，结果未知需用户确认后建立新的尝试 Event；对已成功事件的确认重复发送创建新的子 Event，关联原成功 Event。原 Event/API Log 不覆盖。
- 发送前以 Odoo ORM 创建唯一执行槽位并推进协调根的执行代次，槽位唯一约束是并发权威；等待竞争者在约束冲突后用新 ORM 游标读取已提交代次，发现代次已变化即不发送。不同用户/标签页/令牌不能绕开同一业务事件；不依赖仅对单标签页生效的按钮状态。
- 同确认令牌通过既有表的唯一约束消费一次。已消费的向导或并发等待方不发 HTTP；标准 Odoo 按钮的 RPC loading/disabled 状态用于抑制本标签页重复点击，服务端根记录才是并发权威。

### 14.3 向导流程与状态分类

通用向导只保存来源引用、业务对象摘要、历史结果摘要、Payload 指纹、事件范围和一次性令牌，不显示 JSON。确认时重读当前来源 ORM 并重新生成 Payload。单事件成功后显示历史时间/状态/结果，确认后实际发送；取消不发送。API04 多事件提供“仅回传未成功项（默认）/回传全部/取消”；未成功项可发送，成功项仅在“全部”时发送，未知项还要求风险确认。向导确认一次性消费；重复点击、并发确认以及标签页间竞争不得造成同一事件同代次的第二个 POST。

- `succeeded`：通用响应解析器从可解析 JSON 对象识别到 `returnStatus=Y`，不要求其他响应字段完整。
- `failed`：通用响应解析器从可解析 JSON 对象识别到 `returnStatus=N`，或 URL/请求头等本地校验在 HTTP 发送前明确拒绝请求。用户可直接人工重试。
- `unknown`：HTTP 发送后超时、连接重置等传输异常；响应无法解析为 JSON 对象，或 `returnStatus` 缺失、类型/值非法。此类结果不能证明 Ginlong 未处理，必须提示风险并由用户确认后重试。非 2xx 但响应中明确 `returnStatus=Y/N` 时仍分别按成功/明确失败处理。
- `processing`/重叠：同一稳定事件执行中或当前请求开始后竞争事件先完成。不发送，不弹历史成功对话框；只提示当前操作未执行。

用户确认/取消写入来源订单 Chatter；每次真实 HTTP 请求写一条 API Log 并关联对应 Event；没有实际请求不得写成 HTTP 成功。API Event、API Log 和业务操作日志独立。

### 14.4 历史兼容

新事件先按 `stable_event_key + normalized fingerprint` 查找。迁移前成功历史通过旧 API Log 的 Ginlong API 编号、来源记录引用、成功标志及规范化 `request_data` 指纹兼容识别；多条旧成功日志用最早成功日志表示原始成功时间。旧幂等行和日志不重写、不删除。旧日志作为历史锚点，仅在用户确认的后续 Event 中关联，不伪造历史 HTTP 事件。

### 14.5 验收契约

CC-GIN-010 通过现有 Odoo 自动化测试及本地真实按钮/Mock HTTP 组件集成验收：API02/04/06/08 分别验证首次发送、Payload 改变、无关写日期改变、指纹等价、成功重复确认与取消、明确失败重试、未知结果风险确认、向导期间 Payload 改变、API04 混合 Picking 默认/全量/取消、单/多标签令牌竞争、连续点击、重复确认消费、旧日志兼容及 Event/API Log/Chatter 证据。测试断言真实 HTTP 计数。CC 不设人工 HVR；人工业务验收继续在项目级 HVR。模板同步沿用 BLOCKED 批准例外，API10 不变。

### 14.6 冻结记录

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；项目负责人李建强；2026-11-25；批准 CC-GIN-010 v1.0 冻结并实施 |
| 基线 | SRS v1.8、TDD v2.1、Implementation Plan v2.6；历史版本保留 |
| 状态 | v2.0 基线发布时实施与自动化仍由 CC-GIN-010 追踪；当前完成状态见 v2.1 §15 |
| 模板同步 | BLOCKED；沿用批准例外，不记 PASS |

## 15. CC-GIN-010 并发协调实现约束

本节为项目负责人 2026-11-25 补充批准的冻结约束，适用于 API02/04/06/08。API10 不变。

1. **稳定业务事件为并发身份。** 后端协调键只由 API、现有来源业务记录、Action 和既定事件粒度构成，不依赖确认令牌、用户、标签页、Payload 指纹或 Event 行 ID。不同用户、不同标签页、不同令牌对同一稳定事件必须进入同一数据库竞争范围。
2. **HTTP 前原子占位。** 使用既有幂等表的 ORM 唯一 `execution_slot` 及协调记录执行代次作为权威竞争机制。创建槽位和推进/标记协调记录后，必须在调用外部 HTTP 前 flush；数据库唯一冲突或行竞争失败的请求不得发 HTTP。竞争请求须在新 ORM 游标重新读取已提交代次/执行状态，避免旧事务快照将等待中请求误判为可重放。
3. **处理中不弹历史成功确认。** 若同一稳定事件已执行，或请求等待并发事务期间另一请求刚完成，本次请求不得发送，也不得弹出基于旧快照的成功重复确认；仅告知当前操作没有发出。用户之后再次触发时再按最新 Payload 和已提交结果判定。
4. **结果分类。** 明确 Ginlong `returnStatus=N` 或能够确认请求未发送的本地验证拒绝为 failed。HTTP 请求发生后出现连接异常/超时、无明确 `returnStatus=N` 的 HTTP 错误响应、格式无效/不完整/缺少有效返回状态的响应均为 unknown。Unknown 不自动重试；必须显示可能已被接收处理的风险并由用户明确确认。
5. **规范指纹只服务判重。** Payload 对象键排序；忽略空白和序列化紧凑度；等值数值 `1`/`1.0` 统一表示，但数字字符串与 JSON 数值保持不同；API04/06 `snList` 按规范化行内容排序且保留重复行。该规则不改变真实 HTTP Payload。
6. **确认令牌是额外保护。** 一次性令牌防止同一 Wizard 重放，但不能替代稳定事件的数据库并发协调；按钮前端 loading/disabled 仅为交互保护，服务端唯一槽位是最终控制。

### 15.1 冻结记录

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；项目负责人李建强；2026-11-25；批准稳定事件并发控制、结果未知分类、规范化指纹及测试要求 |
| 冻结范围 | API02/04/06/08；API10 不变；不访问真实 Ginlong/生产 |
| 基线 | SRS v1.8、TDD v2.1、Implementation Plan v2.6、CC-GIN-010 v1.0 |
| 模板同步 | BLOCKED；沿用已批准流程例外，不记为 PASS |

### 15.2 版本修订记录

| 版本 | 日期 | 修订 | 状态 |
|---|---|---|---|
| v2.1 | 2026-11-25 | 补充稳定业务事件 ORM 唯一执行槽位的 HTTP 前 flush、并发等待后的已提交状态读取、处理中无重复确认，以及结果 unknown 定义；记录自动化实施完成证据 | Frozen with Open Items；Human Review APPROVED |
| v2.6 | 2026-12-01 | API02/04/06/08/10 共用响应解析器，仅按 returnStatus 判定结果；原始响应进入现有 Event/Log，UI 展示一致摘要；同步 Strict Mock、自动化测试与用户手册，API04 quantity 序列化保持现状 | Frozen with Open Items；依据项目负责人直接指令实施 |
| v3.0 | 2026-12-01 | 增加 API02/04/06/08/10 独立读取超时设置（默认 60 秒、连接超时 15 秒、保存后立即生效、无自动重试）；落实 API03 customer 省略时默认映射至 API User 项目的 owner。Ginlong 模块 105 项自动化回归通过，ORM 核对模块版本 18.0.2.0.65 和五个默认参数 | Implementation Change — Local Verification Passed；不代表真实 Ginlong 联调通过 |


## 16. CC-GIN-011 入站通用处理设计

本节在 TDD v2.1 基础上追加，不覆盖其既有实施记录。实现复用 worlddepot Token/API User/API Log、ginlong_apis Error/Rate Limiter/Required Validator/Type Validator/Idempotency。

### 16.1 接口接入矩阵

| 能力 | API01 | API03 | API05 | API07 | API09 |
|---|---|---|---|---|---|
| API User | validate_token 后必须有有效 API User | 同 API01 | 同 API01 | 同 API01 | 同 API01 |
| Token | worlddepot.validate_token | 同 | 同 | 同 | 同 |
| Log | worlddepot.api_logger | 同 | 同 | 同 | 同 |
| Error | Ginlong 统一错误包装器 | 同 | 同 | 同 | 同 |
| Rate Limiter | ORM 固定一秒共享计数，既有独立值 | 同 | 同 | 同 | 同组件，独立配置，默认 10 次/秒 |
| Required Validator | 请求入口校验 | 请求入口校验 | 请求入口校验 | 请求入口校验 | 请求和生成响应均校验 |
| Type Validator | 请求入口校验 | 请求入口校验 | 请求入口校验 | 请求入口校验 | 请求及响应校验 |
| Idempotency | 现有 API01 策略 | 现有 API03 策略 | 现有 API05 策略 | 现有 API07 策略 | N/A，不持久化 |

### 16.2 HTTP 错误状态映射

控制器统一依据 ErrorCode 选择 HTTP 状态：

- 200：成功，或字段、幂等、业务错误；失败体为 returnStatus=N。
- 401：AUTH01，Token 无效或过期。
- 403：AUTH02，Token 所属 Odoo 用户没有有效 API User 记录。
- 429：RATE01，限流拒绝；保留 Retry-After。
- 500：RATE02 限流共享存储故障，或 SYS01 未预期系统异常。

业务/校验失败仍返回三字段 Ginlong 错误体，不能暴露内部 success、data、数据库 ID 或堆栈。API03/API05 成功响应在 HTTP 边界裁剪为 returnStatus、exceptionInfo、operationTime；内部 Handler/幂等执行结果不改变。API09 错误遵循同一错误体，成功结果保留 V3.2 的库存字段白名单。

HTTP 状态规范是本项目实现决定；Ginlong 是否接受这些状态分类留真实联调确认。该事项不阻塞本地自动化。

### 16.3 API09 专项约束

API09 继续独立只读编排：Token → API User 前置条件 → API09 独立限流 → 请求字段校验 → 只读库存服务 → 响应字段校验 → V3.2 成功响应。不得把 API09 纳入写入幂等器，不得因查询增加库存写入。API09 每个 API User 的每个 UTC 固定一秒窗口独立计数，默认阈值 10 次/秒，Settings 可独立设置，限流状态仍由现有 ORM/PostgreSQL 共享模型管理。

### 16.4 冻结及实施追踪

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；2026-11-25；批准 OI-01 至 OI-06 处理和 CC-GIN-011 实施 |
| 实施边界 | API01/03/05 Handler、业务键及幂等策略保持不变；API07 按 §17 actionless Upsert 增补调整；API09 库存查询口径和所有出站 API 保持不变 |
| 模板同步 | BLOCKED；沿用已批准例外，不记 PASS |
| 测试追溯 | CC-TEST-121～139；实际方法、运行编号、断言和状态映射见 ATR-GIN-011 |

### 16.5 版本记录

| 版本 | 日期 | 修订 | 状态 |
|---|---|---|---|
| v2.2 | 2026-11-25 | 增补 CC-GIN-011 五接口八组件矩阵、统一 HTTP 状态、API09 API User 和独立限流、API03/API05 协议成功体裁剪 | Frozen with Open Items；Human Review APPROVED |
| v2.5 | 2026-11-30 | API07 请求不再要求 `action`；按 `(owner, productCode)` Upsert，自动创建/复用 owner，API Log 记实际 Add/Edit；其余接口不变 | 实施及 Ginlong 模块自动化回归完成；本轮人工 HVR 未执行 |


## 17. 一步入库/一步出库与十个 API 的业务数据源对齐（TDD v2.3）

### 17.1 仓库执行基线

- 一张入库订单通过一张 Incoming `stock.picking` 完成实际收货；一张出库订单通过一张 Outgoing `stock.picking` 完成实际出库。不得为本项目引入 Internal Picking、两步路线、第二次 Validate 或额外库存转移。
- 只有标准 Picking 的 Validate 改变库存：Incoming Done 增加库存；Outgoing Done 扣减库存。API01/02/03/04/05/06/07/08/09/10 除实际 Picking 过账之外均不得改变库存。
- API02 的单一订单按钮先执行收货确认并记操作日志，再发送 `receiptConfirmed=Y`；失败后只重发，取消单被拒绝。不依赖 Picking 明细。API04 自动读取唯一 Done/Incoming Picking 的实绩。
- API06 使用 Done/Outgoing Picking 的实际数据；先完成唯一实际出库作业，再点击 API06 回传，回传前后库存一致。API08 后续只改变 Order 离仓业务状态并发送 `{outboundOrderNo, action, shipmentConfirmed}`。
- API10 使用已保存实盘结果；API05/10 与 `stock.quant` 账本分离。API09读取实际物理数量，且只读。

### 17.2 现有实现审查结论

`ginlong_callbacks.py` 的 API06 查询以当前出库订单关联、Done、Outgoing 为条件并读取其 move lines；API08 要求上述 Picking 已 Done，更新 `status=outbound` 后只构造三字段 Payload。该实现与一步出库规则一致。现有 Odoo Order 的 Picking 创建入口按订单选定的 `pick_type` 创建单据；HVR Readiness Gate 必须确认实际类型为 `Delivery Orders` / `outgoing`，不能另开内部备货 Picking。

### 17.3 数据与验收断言

1. 入库前、订单接收后及 API02/API04 回传前后，产品库存无变化；只有唯一 Incoming Picking Done 时按实际 SN、托盘和数量增加。
2. 出库指令和 Picking 创建/备货准备阶段不视为实际库存扣减；唯一 Outgoing Picking Done 时按实际数量扣减。API06、API08 回传及 API08 状态变化前后库存保持相同。
3. 一个 Picking 可包含多个产品和来源包裹；整托离开后该托盘对应库存为空，拆托时出库行保存来源包裹，留在仓库的库存继续保留当前包裹绑定。无重新组托要求时不强制拣出商品继续绑定原托盘。
4. API08 请求严格只包含 Ginlong V3.2 的三个字段，不含 SN、产品、数量或托盘。API06 实际业务字段必须来自已保存的 Done/Outgoing Picking 行。
5. API05 计划数据不可替代实盘结果，API10 不能读取 `stock.quant` 推算结果。

## 18. CC-GIN-005 最终业务来源与库存影响对齐（2026-11-27）

本节落实 SRS v2.1；取代冻结 CC-GIN-005 v1.1 中遗留的旧 API02/04/06/08 来源描述，但不新增业务规则或扩展接口范围。CC-GIN-005 执行补充见同一 CC 的 [执行对齐补充](../implementation/CC-GIN-005-Execution-Alignment-20261127.md)。

| API | 读取来源 | 触发与页面 | 对库存的预期 |
|---|---|---|---|
| 01 | Ginlong 请求写入 inbound Order；Bonded 的 snList 仅为预报 | 本地 HTTP 入站 | 无 Picking/Lot/Package/quant 副作用 |
| 02 | inbound Order `status` | 标准表头“收货确认并回传锦浪”按钮；先确认并记业务日志，再发送 Y | 不读 move line，不移动库存；失败重试不重复确认 |
| 03 | Ginlong 请求写入 outbound Order，并复用同项目/货主/产品变体 | 本地 HTTP 入站 | 不生成 Picking/Reservation，不移动库存 |
| 04 | 关联当前入库订单的 Done/Incoming Picking 与实际 move lines | 订单 Notebook 按既定自动扫描/回传 | 回传无副作用；库存只在唯一 Incoming Picking Validate 增加 |
| 05 | worlddepot 客户盘点指令 | 本地 HTTP 入站 | 计划独立于实盘和库存账 |
| 06 | 当前出库订单关联的唯一 Done/Outgoing Picking 实际 move lines | 订单 Notebook 手动回传 | 该 Done Picking 已是一步出库的唯一库存扣减；API06 不再移动库存 |
| 07 | Ginlong 产品档案；template 共享字段，product 变体按 owner+productCode | 本地 HTTP 入站 | 产品档案写入不等同库存移动 |
| 08 | 已 Done Outgoing Picking 前置事实 + outbound Order 状态 | Order 上用户操作离仓状态并回传 | 仅状态更新和三字段 HTTP POST；不得新建 Picking 或扣库存 |
| 09 | Odoo 实际 `stock.quant.quantity` | 本地 HTTP 查询 | 只读，按 owner/warehouse/product 隔离，不减 reservations |
| 10 | 已持久化 worlddepot 仓库实盘结果 | 盘点单实盘 Form / 回传按钮 | 不以计划、stock.quant 推算实盘，不改库存 |

### 18.1 一步 Route 与库存验证

KRWH 配置为 `reception_steps=one_step`、`delivery_steps=ship_only`。每张主链入库、出库订单只完成一张实际 Picking，类型分别是 `Receipts` (`incoming`) 和 `Delivery Orders` (`outgoing`)。任何 API 操作、状态按钮、库存查询或实盘回传都不能产生第二张 Picking 或库存移动。出库 Picking 完成即同时构成 API06 的备货实际结果；之后 API08 只是离仓状态操作。整托/拆托按来源追溯与当前 package 绑定分别判定；拆出品离托是允许的正常作业。

API08 Payload 固定为 Ginlong V3.2 三个字段 `outboundOrderNo`、`action`、`shipmentConfirmed`。API04/06 从实际 move lines 生成 SN/托盘/数量；非 SN 产品按已确认约定用 `productCode` 填 `productSN`，quantity 来自实际数量。

### 18.2 验收不变项

自动化全量回归与浏览器主链分层记录。有效自动化证据为 ginlong_apis 18.0.2.0.56 在 `odooce_karlrapp` 的 96 post-tests、100 methods、0 failures / 0 errors（运行日志见本轮 Execution Record）。这不替代本版要求的单一最终版本浏览器模拟主链。模板同步继续沿用批准的 BLOCKED 流程例外。


## API07 Upsert 技术设计增补（v2.5，现行）

1. **入口校验**：Required/Type Validator 按 API07 V3.2 字段规则先行校验；`action` 不属于 API07 请求字段或必填字段。控制器不依赖该值，旧调用方携带时也不以其选择业务操作。
2. **操作分类**：控制器在幂等及业务处理前，以有效 `(owner, productCode)` 变体判断内部操作。有效变体存在时记录 Edit；不存在或只有归档变体时记录 Add。归档目标依既有归档恢复实现复用原变体。
3. **货主处理**：通过 Ginlong owner code 查找 `res.partner`；存在时复用，不存在时在当前业务事务内创建。货主和产品的持久化受同一业务事务约束，失败不得遗留孤立联系人。
4. **产品更新/创建**：沿用 `product.template` 共享属性和 owner 变体属性；业务键存在时更新目标，不存在时创建。共享 productCode 的模板一致性及 `productForm`、tracking、单位、字段映射校验保持不变。
5. **幂等与日志**：幂等组件收到由服务端确定的内部 Add/Edit；新生命周期按现有 Add 规则占位，已有有效产品映射为 repeatable Edit。外部 API Log 保存原始请求，并用只读 `ginlong_operation_type` 记录服务端实际判定的 Add/Edit。成功响应继续裁剪为 Ginlong 三字段。
6. **验收**：真实 HTTP/ORM 测试覆盖无 action 首次创建、owner 自动创建与后续复用、相同及变更 Payload 重提不增建货主/产品、系统自动判定 Add/Edit 日志、产品形态冲突回滚、归档变体恢复及原字段校验。API07 的其他既有自动化和仅受本次变更影响的回归需通过；不执行完整项目 HVR。既有 HVR07-01–22 保留为旧请求契约下的历史记录，不代表 actionless Upsert 已完成人工验证。

### API07 Upsert 自动化执行记录（2026-11-30）

- API07 定向 Odoo 测试：6 项通过，0 失败、0 错误；覆盖服务层创建/更新、产品形态和 tracking、孤立旧幂等行、真实 HTTP 无 action Upsert、错误日志及归档产品恢复。
- `ginlong_apis` 模块回归：96 post-tests、0 失败、0 错误；通过真实 HTTP `HttpCase` 执行各入站/回传接口的既有自动化回归。初次回归发现一条旧测试仍期待 API07 重复请求返回 `IDM07`；更新该断言以符合 Upsert 后重跑全量通过。历史失败未记作通过。
- 测试数据库为 `odooce_karlrapp`；Odoo Shell ORM 确认模块状态 `installed`、版本 `18.0.2.0.57`。执行日志：`/tmp/ginlong_api07_upsert_targeted_verified.log`、`/tmp/ginlong_api07_upsert_module_regression_final.log`。
- 当前 actionless HVR 测试包共 22 个实例，尚未执行；2026-11-21 旧 Action 轮次的记录继续保留为历史证据，不替代新契约 HVR。


## 19. 五个出站回传接口统一响应解析（2026-12-01）

### 19.1 通用解析规则

- API02、API04、API06、API08、API10 共用 `response_parser.parse_callback_response(response_text)`；接口 Handler 不得另写特殊响应分类。
- 响应必须能解析为 JSON 对象。`returnStatus` 是唯一业务结果字段：`Y` → `succeeded`，`N` → `failed`。HTTP 状态码不覆盖明确的 Y/N。
- `exceptionInfo`、`operationTime` 缺失、null、空字符串时仍根据 `returnStatus` 分类。N 且无可用 `exceptionInfo` 时使用统一的本地诊断文字，不伪造 Ginlong 响应字段。
- `returnStatus` 缺失、非文本、空值或非 Y/N 值，JSON 无法解析，或 JSON 根节点不是对象时分类为 `unknown`。
- 解析过程不得改写原始正文。解析结果同时携带原始 `response_text`、结构化 `response_data`、分类状态、错误及统一摘要。

### 19.2 Event、Log 与 UI

- `ginlong.api.idempotency.response_json` 记录实际结果状态、HTTP 状态、原始响应文本及统一摘要；每次发送仍保留独立 Event。
- `world.depot.api.log.response_data` 与 `data` 保存同一原始 HTTP 响应正文；`success/status` 依据统一解析结果，而非仅依据 HTTP 2xx。Log 的结果摘要与 Event/UI 摘要来自同一次解析。
- 确认窗口的历史结果和发送后通知展示相同的状态及响应字段摘要。原始响应只读留存在 Event/Log，不被摘要覆盖；缺失、null、空字符串在 UI 摘要中明确区分。
- 历史 API Log 兼容检查也复用通用解析器。旧 `success` 布尔或 HTTP 状态不能覆盖原始响应中的 Y/N；没有可判定的原始响应时保守分类 unknown。

### 19.3 验收

本地定向测试分别经过 API02/04/06/08/10 的真实 Odoo 回传入口和真实 loopback HTTP Mock。覆盖 Y/N 与可选字段缺失/null/空字符串、status 缺失/非法、无效 JSON/非对象、HTTP 状态和 returnStatus 结论相反、明确失败重试；对实际请求次数、Event state/原文、API Log success/response_data/msg 及 UI 摘要逐项断言。Strict Mock 支持仅为测试注入原样响应，Payload 校验失败时仍固定拒绝。

API04 的 `quantity` 字段类型和序列化方式保持现状，待 Ginlong 回复后另行处理。本修订不调用真实 Ginlong、不重发历史请求、不执行完整项目 HVR。

## 20. API02 单按钮收货确认与回传（2026-12-01）

本节是 API02 当前实施设计，取代本文件及 TDD v2.6 中“独立收货确认后再回传”和 `planning→N` 的旧说明；TDD v2.6 原件保留为历史基线。

### 20.1 操作顺序与失败恢复

1. 入库 Order 标准表单表头只保留“收货确认并回传锦浪”这一入口。Ginlong Notebook 保留只读状态及 API02 最近回传结果字段，不再提供第二个 API02 按钮。
2. 服务端拒绝 `state=cancel`。否则，若当前 `status` 不是 `arrive`/`inbound`，先调用既有 `action_mark_arrived()`，写入 `status=arrive` 和一条业务操作日志。
3. 完成业务确认后构造 API02 Payload，`receiptConfirmed` 固定为 `Y`，调用现有 `send_callback()`。不得发送 `planning→N`。
4. 回传失败或结果未知不撤销已保存的 `status` 和业务日志。用户重试时状态已为 `arrive`/`inbound`，跳过收货状态转换，只执行既有重复回传判定和发送流程。
5. 已成功或结果未知事件仍按现有通用确认向导决定是否重发。取消确认不发送；确认重发实际执行新的 HTTP 请求，但不重复确认收货。
6. 不创建 Picking、不改变库存、不要求用户维护 move line 或收货明细；订单 lifecycle `state` 保持不变。

### 20.2 API08 交互一致性

API08 已由单一“确认离仓并回传锦浪：发货完成”按钮完成业务状态更新与 API08 发送；关联 Done/Outgoing Picking 是其现有前置条件。此次仅确认交互一致性，不修改 API08 状态规则、Payload、Event 粒度、Picking 或库存行为。

### 20.3 自动化验收契约

- 首次点击：状态 `planning→arrive`，只新增一条收货业务操作日志；API02 只发送一次且 `receiptConfirmed=Y`。生命周期 `state`、Picking 和库存不变。
- Ginlong 明确失败：收货状态及日志保留；再次点击发送第二次 HTTP，Payload 仍为 Y，业务确认日志仍只有一条。
- 未知结果及已成功重复回传：沿用现有确认向导；取消时请求数不变，确认后追加 Event/API Log 并真实发送；不重复执行收货确认。
- 取消订单：界面按钮隐藏；直接服务端调用抛出业务错误，不改订单状态、不添加收货日志、不发 HTTP。
- 视图集成：标准表头只有一个合并操作按钮；Ginlong Notebook 没有单独 API02 按钮，状态及回传结果字段只读。
- API08 回归确认其现有单按钮和 Done Picking 前置条件不变，不增加步骤。


## 22. API01–API10 exceptionInfo 4000 字符处理（2026-12-01）

### 22.1 对外响应生成

- 公共 Error 组件从 `data/error_codes.json` 读取 `exception_info_max_length=4000`，统一生成 Ginlong 三字段错误响应；仅 `exceptionInfo` 上限变化，`returnStatus`、`operationTime`、HTTP 状态码、错误码及业务处理均保持原规则。
- `data/field_rules.json` 中 API01–API10 的 response `exceptionInfo` 长度统一配置为 4000；其他字段仍采用各自的 V3.2 长度。响应 validator 使用此配置校验接口响应结构。
- 完整 `exceptionInfo` 超过 4000 字符时，保留前 3997 个字符并追加 `...`，对外值恰为 4000 个字符；前缀中的错误码保留。Error 对象的完整安全消息和诊断不因对外字段限长而丢失。

### 22.2 Ginlong 回传响应解析与日志

- API02/04/06/08/10 继续调用同一个 `response_parser.parse_callback_response()`。解析器按 `returnStatus` 分类，不截断 `exceptionInfo`、结构化响应或原始响应文本。
- API Event、`world.depot.api.log.response_data` 和页面状态读取同一次解析结果；API Log 的 `response_data`、`data`、`exception_details` 为 Text 字段，保存完整原始响应及完整异常诊断，不受 4000 字符协议长度限制。
- Strict Mock Server 对 `exceptionInfo` 接受不超过 4000 字符的字符串；超过 4000 字符的模拟 Ginlong 响应按 Mock 契约拒绝并记录校验问题。该验证不改变生产回传解析器对实际收到原文的保留行为。

### 22.3 自动化验收

- Error 组件覆盖正常错误、刚好 4000 字符和超长错误；超长值对外不超过 4000，API Log 仍保留完整消息及实际响应正文。
- API01–API10 响应字段配置均为 4000，并通过对应 response validator。
- API02/04/06/08/10 共用解析路径分别检查 4000 和 4001 字符 `exceptionInfo`，断言业务分类仍由 `returnStatus` 决定且原文不变。
- 本地 API02、API04 和项目回传 Strict Mock 通过真实 loopback HTTP 验证 4000 字符接受、4001 字符拒绝。测试不得访问真实 Ginlong。

### 22.4 本地验证记录

- Odoo 命令：`./venv/bin/python odoo-bin -c odoo.conf -d odooce_karlrapp -u ginlong_apis --test-enable --test-tags /ginlong_apis --stop-after-init --http-port=0 --gevent-port=0 --log-level=info --log-handler=odoo.tests:INFO --logfile=/private/tmp/ginlong_exception_info_3997_ellipsis.log`；结果为 102 tests、0 failed、0 error。超长响应断言精确验证为格式化原文前 3997 个字符加 `...`。
- Mock 命令：`./venv/bin/python docs/ginlong_apis/hvr/project_flow/test_data/test_mock_callback_contracts.py`；结果为 6 tests、全部通过，覆盖真实本机 HTTP 4000/4001 边界。
- `py_compile`、`error_codes.json`、`field_rules.json` 与回传视图 XML 解析检查通过；Odoo ORM 查询确认 `ginlong_apis` 已安装版本为 `18.0.2.0.62`。
- 重启后 `GET http://127.0.0.1:8099/web/login` 返回 HTTP 200；启动日志 `/private/tmp/ginlong_8099_exception_3997.log` 显示 registry 加载完成。未访问真实 Ginlong 或生产环境。

## 23. API01 预报到待收货 Receipt 的映射（2026-12-01）

### 23.1 权威数据来源

API01 的客户预报保存在 WorldDepot 已有的三层订单模型中，不使用 API Log、原始 JSON 或独立 SN 子表作为业务数据来源：

- `world.depot.inbound.order`：订单和订单级业务字段。
- `world.depot.inbound.order.product`：一个预报托盘一条父行；`pallet_no` 保存 Ginlong `palletCode`，`pallets=1`。
- `world.depot.inbound.order.products.pallet`：托盘产品行；保存 `product_id`、数量及可选 `serial_number`。SN 管理产品一条 SN 一行、数量 1；非 SN 原材料按托盘+产品汇总数量，并保存协议原始 `productSN` 标识。

API01 收到请求只写订单和以上预报行。旧的 `world.depot.inbound.order.product.serial.number` 模型与已有历史行保留，但新 API01 预报不再写入或依赖该模型；不新增、删除平行业务模型，也不把整份 snList JSON 冗余保存到新订单。

### 23.2 API01 映射

1. `businessType=保税_海外收货入库` 时，根据 `palletCode` 分组建立托盘父行；同托盘可包含多个产品，同产品可分布在多个托盘。
2. 对 `tracking='serial'`，每个原始 `productSN` 独立建立一个产品子行，完整字符串不拆分，数量为 1。
3. 对 `tracking='none'`，按托盘和产品汇总 `snList` 数量；产品编码标识写入 `serial_number`，但不代表创建了真实 SN/Lot。
4. 允许保税原材料不提供分托行；这类产品按订单 details 数量保存在无 `pallet_no` 的现有订单父行，Receipt 继续使用原有 WMS 托盘编号规则。
5. 其他 businessType 的 snList 不处理、不校验、不写入订单行；只按 details 使用现有普通入库单映射。
6. 产品数量、托盘数和重量仍由既有订单计算字段按父子行计算。产品描述及 Product Detail 按“托盘+产品”汇总，不能因一个 SN 一行重复商品描述、重复托盘数或误判混托。

### 23.3 Receipt 构造与库存边界

用户通过现有 `action_create_stock_picking()` 创建唯一 Incoming Picking 时，方法直接读取 `inbound_order_product_ids` 及其 `inbound_order_product_pallet_ids`：

- 有 `pallet_no` 时，以该编号查找或创建一个 `stock.quant.package`；同一订单中相同编号的产品行共用该 Package。无编号时沿用原 WMS 的订单号+托盘序号规则。
- `tracking='serial'` 且订单产品行有 `serial_number` 时，按产品+完整序列号查找或创建 `stock.lot`，并创建关联该 Lot、Package 和产品的 `stock.move.line`。无 SN 的既有收货订单仍按原扫描流程。
- 非 SN 产品不创建虚假 Lot；其托盘产品行数量直接生成 move line。
- Stock Move 数量按订单三级明细的产品行合计计算；不得再次从 API details 汇总，避免 details 与 snList 重复加总。
- 创建 Picking、Move、Move Line、Lot/Package 关联时不执行 Validate，不改变 `stock.quant`。一次入库仍只有一张 Incoming Picking；仅按现有业务流程 Validate 后才正式增加库存。

API04 仍只从订单关联、已 Done 的 Incoming Picking / `stock.move.line` 读取实际执行事实，不读取 API01 预报替代实绩。非 SN 产品回传 productCode 标识和 move line 实际数量；SN、托盘均来自已完成 Picking。

### 23.4 验收证据

自动化验收使用真实 API01 HTTP 路由断言订单三层关系、pallet_no、serial_number、订单件数/托盘数、非保税兼容、原材料省略 snList、Product Detail 去重，以及 API01 不创建 Picking/Lot/Package/库存。Receipt 集成测试从已保存三层订单行创建一张待处理 Picking，检查 Package、Lot、Move/Move Line 关系和 Validate 前库存不变；隔离事务内完成 Validate 后，再检查 API04 只根据 Done Picking 实际数据生成 Payload。真实 8099 HTTP 与浏览器验证结果按本次执行记录单独报告，不以测试结构检查代替。

## 24. 回传 HTTP 超时配置（2026-12-01）

### 24.1 设置与读取

- 在现有 `res.config.settings` / Ginlong API Settings 中为 API02、API04、API06、API08、API10 分别维护 Integer `Timeout (Seconds)`，对应 `ir.config_parameter` 键 `ginlong_apis.apiXX_callback_read_timeout`。
- 五个配置初始值均为 60 秒，设置约束要求大于 0；模块升级保留已保存值。
- 公共发送函数每次发送时读取当前 API 的读取超时，并调用 `requests.post(..., timeout=(15, read_timeout))`：连接超时固定 15 秒，读取响应超时采用该接口配置。
- 设置通过 Odoo Settings 保存后，`ir.config_parameter` 的缓存失效机制使后续回传立即采用新值，无需重启 Odoo。读取缺失/损坏的参数时记录配置错误并回退 60 秒。

### 24.2 失败与重试边界

读取响应超时仍由现有传输异常分类器判为 `unknown`，因为接收方可能已处理请求。不得因超时自动重发；继续展示现有结果未知风险确认，用户确认后才实际重试。API Event、API Log、Payload 指纹、稳定事件并发控制与确认令牌均保持现状。

### 24.3 验收

验证五接口的默认值、各自独立读写、0/负值拒绝、连接超时始终为 15 秒、每接口请求使用自己的读取超时，以及配置在同一 Odoo 服务进程内保存后下一次发送立即生效。用 Mock 验证读取超时仍归类 unknown、不会自动重试、确认后才发送；不访问真实 Ginlong，也不重复完整 HVR。

## 25. API03 customer 缺省映射（2026-12-01）

Ginlong V3.2 将 API03 `customer` 标为可选。调用报文省略时，代码从已认证 API User 的关联 WMS Project 读取 `project.owner`，作为现有 `unload_company` 的默认伙伴，并在 `ginlong_customer` 留存其名称。请求显式提供 `customer` 时沿用原有项目收货方解析。本映射不依赖搜索“恰好唯一的 recipient”，也不创建新的联系人。

回归证据应通过 API03 Handler/HTTP 入口发送不含 `customer` 的有效 Payload，并核对 `outbound.order.unload_company == api_user.project.owner`、`ginlong_customer == project.owner.name`；显式提供 customer 的既有映射测试继续保留。

## 26. API06 操作人及时间来源澄清（2026-12-02）

- API06 的每条 `snList[].operationTime` 来自该 `stock.move.line.picking_id.date_done`，即 Odoo Picking 的 Effective Date。同一张 Picking 的作业行使用该 Picking 的同一个实际完成时间。
- Picking 完成后 Effective Date 不可在已确认订单上编辑，因此不要求用户逐行录入 `ginlong_operation_time`。该字段保留以兼容历史数据，但不再作为 API06 Payload 来源。
- 每条 `operator` 从已关联 Picking 的 `user_id.login` 读取，不要求逐行录入 Ginlong 操作人员编码；Picking 负责人或其登录名缺失时阻止发送并指出对应 Picking。
- 验收须通过已完成 Picking 构造 API06 Payload，断言各行 `operator` 等于所属 Picking 负责人登录名、`operationTime` 等于所属 Picking `date_done`，并验证不设置逐行操作人/时间字段也可生成有效 Payload。
