# Ginlong API 对接软件需求规格说明书（SRS）v2.8

| 项目 | 内容 |
| --- | --- |
| 文档编号 | SRS-GINLONG-API |
| 范围 | `ginlong_apis`、入库订单到 Receipt 的既有 WMS 流程 |
| 版本 | 2.8 |
| 状态 | **Implementation Change — Authorized Clarification** |
| 日期 | 2026-12-02 |
| 修订依据 | 承接 SRS v2.7；明确 API06 operationTime 使用所属已完成 Picking 的 Effective Date |
| 批准基线 | [SRS v2.7](SRS_ginlong_apis-v2.7.md)；本版本只澄清 API06 操作时间来源 |
| CC-GIN-005 决策追踪 | [Open Item 处置记录 v0.1](../implementation/CC-GIN-005-OI-disposition-v0.1.md) |

### 修订记录

| 版本 | 状态 | 修订内容 |
| --- | --- | --- |
| 0.1 | Draft | 初始需求草案，列出 10 类接口、工作假设和待决事项 |
| 0.2 | Review Draft | 明确集成模块边界；区分接收、业务处理、回传状态；规定 02/04/06/08/10 由用户手动触发；允许已确认契约先做本地模拟；将协议细节交由 TV/TDD |
| 1.0 | Frozen | 依据用户批准冻结 01–10 接口范围、既有 WMS 与 worlddepot 能力复用原则及 5 个手动回传按钮；将接口 03 明确为开发假设；将未决事项分类并标注冻结影响；额外回传业务检查改由需求变更追加 |
| 1.1 | Frozen with Open Items | 纳入项目负责人确认的 API03 方向、Ginlong 产品模板/货主变体身份及字段归属、productForm/tracking 规则和 API09 实际物理库存口径；Human Review APPROVED；保留 v1.0 原件 |
| 1.2 | Frozen with Open Items | API01 预报 snList 条件处理及预报/实绩边界；保留 v1.1 原件 |
| 1.3 | Frozen with Open Items | API01/03/05 使用不含 project 的全局订单号；API07 使用 owner+productCode；取消/归档后允许新生命周期；保留历史并要求并发唯一 |
| 1.3 Human Review 补充 | 2026-11-24 | API01/03/05 的 Edit/Del 只能作用于当前有效记录；没有有效记录时返回业务错误，不重放历史 Del 成功响应；不改接口字段及业务键 |
| 1.4 | 2026-11-24 | 冻结 CC-GIN-009：API02 使用 status 映射 planning→N、arrive/inbound→Y，并提供最小收货确认操作；API04 自动扫描当前订单 Done/Incoming Picking，按 Picking 独立回传，成功跳过、失败可人工重试；统一业务事实与 API 传输职责原则 |
| 1.5 | 2026-11-24 | 按已批准 CC-GIN-009 实施决定明确收货确认操作只写 status=arrive、Picking 级实际确认人和 date_done 来源、每 Picking Event；本地逐 Picking Mock 通过，外部 Ginlong 分批语义继续待联调 |
| 1.6 | 2026-11-24 | 冻结 CC-GIN-009：status 操作日志与 lifecycle state 分离；实际完成时记录 Picking 确认人；API04 Event 按 Picking + date_done，成功跳过、失败人工重试；外部逐 Picking 语义留联调 | Frozen with Open Items；Human Review APPROVED |
| 1.7 | 2026-11-25 | 批准 API02/04/06/08 的重复回传确认、规范化 Payload 指纹、结果未知确认及稳定业务事件串行执行；API10 不变 | Frozen with Open Items；Human Review APPROVED |
| 1.8 | 2026-11-25 | 补明稳定事件并发判定独立于确认令牌；处理中不得重复发送或展示成功确认；不确定响应归为 unknown 并要求人工风险确认；字段顺序、序列化格式及无序明细排列不影响指纹 | Frozen with Open Items；Human Review APPROVED；CC-GIN-010 实施依据 |
| 2.0 | 2026-11-27 | 统一一步入库、一步出库；明确一张 Done Picking 才改变物理库存；API06 读取该 Picking 实绩并回传；API08 只改变订单离仓状态并回传三字段，不创建 Picking 或二次扣库存 | 项目负责人已授权连续对齐及本地模拟 HVR |
| 2.1 | 2026-11-27 | 增加 API01–10 权威来源、触发点和库存影响统一矩阵，作为 CC-GIN-005 最终 Run 的当前执行解释；保留 v2.0 | 项目负责人已授权连续对齐 |
| 2.2 | 2026-11-30 | API07 改为不要求 action 的 Upsert；owner 自动创建或复用；按 (owner, productCode) 自动创建或更新，并以实际操作写 API Log | 项目负责人直接授权实现 |
| 2.3 | 2026-12-01 | API02/04/06/08/10 统一以可解析响应中的 returnStatus 判定业务结果；不要求 exceptionInfo、operationTime 存在或非空；原始响应须在 Event、Log 和 UI 结果中保持可追踪 | 项目负责人直接批准并授权实现；不修改 API04 quantity 契约 |
| 2.4 | 2026-12-01 | API02 合并收货确认与 Ginlong 回传；首次点击先记 `status=arrive` 和业务日志，再发送 `receiptConfirmed=Y`；失败不撤销确认，重试只重新发送；取消订单禁止操作。API08 已采用相同的单按钮交互，不改业务语义 | Implementation Change；Human Review 待审 |
| 2.5 | 2026-12-01 | 锦浪联调确认 API01–API10 响应 `exceptionInfo` 最大长度为 4000 字符；完整错误与响应原文保留在 API Log，不改变其他字段和业务规则 | Implementation Change；本地自动化验证通过，待 Human Review |
| 2.8 | 2026-12-02 | API06 的 `operator` 使用关联 Picking 负责人登录名，`operationTime` 使用 Done Picking 的 Effective Date（`date_done`）；不要求逐行补录 | 项目负责人已确认 |
| 2.6 | 2026-12-01 | 创建唯一 Incoming Picking 时，将 API01 已保存的完整 `productSN`、`palletCode` 与数量预报承接为 move line、Lot 和 Package；创建 Receipt 不过账库存，只有 Validate 改变库存 | Implementation Change；定向自动化通过，真实 HTTP/UI 验证进行中 |
| 2.7 | 2026-12-01 | API02/04/06/08/10 在现有 API Settings 中分别配置 HTTP 读取响应超时，默认 60 秒且必须大于 0；连接超时固定 15 秒；保存后后续发送立即使用新值，不增加自动重试。API03 customer 省略时使用 API User 项目的 owner 作为默认收货方 | 本地实现与自动化回归通过；不访问真实 Ginlong |

本文件承接 SRS v2.3 的冻结基线；除 API02 单按钮收货确认与回传变更外，其余已批准要求保持不变。API02 当前变更以 §21 为准，待 Human Review；SRS v2.3 原件保留为历史基线。模板同步仍为 BLOCKED，沿用已批准例外，不伪记为 PASS。

## 1. 目的

本文定义 BeeSmart Odoo 与锦浪（Ginlong）Solis WMS 之间的数据交换及 Odoo 业务服务集成需求，作为后续需求评审、技术验证、技术设计、实施计划和接口联调的输入。

现有接口资料提供了 10 类业务接口、字段清单及项目负责人提供的 Ginlong V3.2 对照矩阵。已确认的接口契约可以先开发并通过本地模拟测试；缺少的 Ginlong 外部资料只阻塞依赖该资料的具体实现和真实环境联调。本文将已知需求、项目负责人决定和待决问题分开记录，不补造尚未提供的协议事实。

## 2. 资料依据

1. [海外 WMS 与第三方系统集成 V3.1](../ginlong_apis/海外WMS与第三方系统集成V3.1.xlsx)
2. 项目负责人提供的 [海外 WMS 与第三方系统集成 V3.2](../ginlong_apis/海外WMS与第三方系统集成V3.2.xlsx) 及 Ginlong objectid/URL/Action 对照矩阵。
3. [锦浪海外仓接口流程图](../ginlong_apis/锦浪海外仓接口.drawio)
4. [Ginlong API 资料补充清单](../ginlong_apis/Ginlong_API资料补充清单.md)
5. [BeeSmart 锦浪与 Karl Rapp 数据对接技术方案说明](../design/BeeSmart_Karl_Rapp_Solis_Data_Integration_Technical_Proposal_v1.1.md)

Excel 中的“与海航（英国）联调进度”工作表是否适用于本项目尚未确认，本 SRS 不将其视为 Ginlong 项目进度或验收证据。

## 3. 术语

| 术语 | 含义 |
| --- | --- |
| Solis WMS | 锦浪海外 WMS |
| Odoo | BeeSmart Odoo 业务系统及本范围内的 `ginlong_apis` 集成能力 |
| 第三方 WMS | V3.1 接口资料中的称呼；在本项目范围内按已确认的 A-001 对应 BeeSmart Odoo |
| 入库完成 | 仓库实际入库/上架完成事件；与收货确认分别处理 |
| 备货完成 | 本项目按一步出库处理：实际出库 Picking 完成后形成备货实绩，API06 回传该实绩；不另建内部备货 Picking |
| 实际离仓确认 | 出库 Picking 已完成后的订单业务确认操作；只改出库 Order 状态并触发 API08，不再移动库存 |
| SN | 产品序列号 |

## 4. 系统范围与边界

### 4.1 系统上下文

本范围关注 Solis WMS 与 Odoo 之间的 Ginlong API 业务边界：按各接口方向接收 Solis 请求，或由 Odoo 按已确认契约回传/提供仓库事件及库存信息。项目负责人提供的 Ginlong 接口矩阵将 API03 列为 Ginlong → Odoo；该方向作为当前本地开发契约，实际网络联调仍需在 CC-GIN-006 验证。

V3.1 资料把对端称为“第三方 WMS”；本项目按 A-001 将该角色映射为 BeeSmart Odoo。该映射沿用 SRS v1.0 已冻结的系统边界，不表示 Ginlong 已对其他接口细节作出确认。

### 4.2 本范围内

- 接收和发送 Ginlong API 数据，并将 API 数据与 Odoo 现有业务服务及业务记录集成。
- 接收入库单、待出库单、盘点单和物料档案等 Solis 数据，调用现有 Odoo 业务服务完成处理。
- 接收库存查询请求，并调用现有 Odoo 库存服务构造查询响应。
- 通过 Odoo 业务单据上的操作，记录收货确认、实际入库、实际出库、订单离仓确认及实盘结果；用户手动回传 API02/04/06/08/10。实际库存只由一张入库 Picking 和一张出库 Picking 的标准过账改变。
- 记录请求接收、业务处理及结果回传的独立状态和可追踪结果。
- 记录每次手动回传操作，支持按已确认接口契约进行失败重试。
- 对已确认的接口字段、Payload 规则和数据映射进行开发及本地模拟测试；仅将依赖尚未取得的 Ginlong 外部资料的部分列为待办。

### 4.3 本范围外

- 重复实现 Odoo 现有 WMS 的入库、出库、盘点、库存、拣选、发货及主数据业务逻辑；本模块集成并调用现有 Odoo 业务服务。
- Karl Rapp 的 XML 文件解析/生成、VPN、FTP 和 KR Gateway 的部署与接口实现；这些工作属于后续 `karlrapp_gateway` 范围。
- Karl Rapp WMS 的内部作业处理和其可提供的作业事件能力。
- Solis WMS 内部的 SAP 过账实现。
- 未经双方确认的额外业务接口、字段和状态。

## 5. 角色与工作假设

### 5.1 外部和内部角色

| 角色 | 目标/职责 |
| --- | --- |
| Solis WMS | 下发业务指令和物料变更；接收仓库作业结果；查询第三方仓库库存 |
| Odoo / `ginlong_apis` | 接收 Solis 请求，执行业务校验和数据准备，回传仓库结果并响应库存查询 |
| 仓库作业来源 | 提供收货、上架、拣选、发货及盘点等实际事件。具体由 Karl Rapp/Gateway 提供的事件粒度待联调确认 |
| Odoo 业务/配置管理员 | 维护所需业务映射和接口配置，处理异常记录并按授权重新处理 |

### 5.2 工作假设

| 编号 | 工作假设 | 状态/影响 |
| --- | --- | --- |
| A-001 | V3.1 中“第三方 WMS”在 Ginlong API 边界对应 BeeSmart Odoo | 已批准并冻结为本项目系统边界 |
| A-002 | 本项目对接边界为 Solis WMS ↔ BeeSmart Odoo；由 Solis 发起的请求由 Odoo 接收，仓库作业结果由 Odoo 回传 Solis | 总体边界已批准；各接口方向依 FR-GIN-001–010 |
| A-003 | API03 待出库单方向 | 项目负责人提供的 Ginlong 接口矩阵列明 Ginlong/Solis 发起、Odoo 接收；此方向作为当前项目资料基线，真实环境行为留 CC-GIN-006 验证 |
| A-004 | 本期目标覆盖接口 01–10 全部接口 | 已批准并冻结为范围；具体外部协议及未确认业务语义按第 11 节处置 |

## 6. 业务需求

### 6.1 业务规则

1. 收货确认和入库完成是两个不同业务节点，系统不得将一个节点自动解释为另一个节点。
2. 本项目采用一步入库、一步出库。每张业务订单只通过一张对应的实际 Picking 完成库存移动；不创建内部备货 Picking 或第二张出库 Picking。API06 读取已完成的实际出库 Picking 作业行并回传，API08 是 Picking 完成后的订单离仓状态确认，不再改变库存。
3. **请求接收、Odoo 业务处理和结果回传是三个不同状态。** 收到请求只表示 Odoo 已接收，不代表业务处理完成；业务处理完成也不代表 Ginlong 已接收回传结果。
4. V3.1 指出待入库单、待出库单和盘点单的修改采用删除后新增的处理方式。`ginlong_apis` 应调用现有 Odoo 业务服务处理相应操作，不在集成层重复实现 WMS 业务状态和库存规则。
5. 02、04、06、08、10 接口的每次回传（包括失败后的重试）均由用户在对应 Odoo 业务单据上手动点击按钮触发。不得因单据状态变化、定时任务、后台重试或其他自动化流程自动发起回传。
6. 对 02/04/06/08/10 回传，本期仅执行权限、安全、数据完整性和格式校验，不执行未在本条列明的业务状态拦截或其他额外业务检查。新增业务检查条件必须通过需求变更追加并批准；不属于本 SRS 已冻结或本次拟更新的基线，也不阻塞本次评审。
7. 每次手动回传都应单独记录操作及结果。失败应支持用户再次点击按钮发起重试；重复回传及结果未知时的处理按已确认契约执行，未确认的规则列为待决事项。
8. API02/04/06/08 当前 Payload 已成功回传时，用户再次触发应先确认；用户确认后必须重新发送。明确收到 Ginlong `returnStatus=N` 的请求允许直接人工重试；若传输或响应异常无法确定 Ginlong 是否已处理，必须分类为结果未知，提示风险并经用户确认后重试。
9. 同一稳定业务事件在多个用户、浏览器标签页或确认令牌下同时操作时，最多允许一个 HTTP 请求执行；不得仅依赖确认令牌或新建 Event 行识别并发。
8. 对重复请求、部分处理、删除/撤销及失败情况保留可核对结果；不得由集成层假设未确认的业务键、批次完成语义或库存处理规则。
9. Ginlong 产品按 `productCode` 建立产品模板；不同 `owner` 使用该模板下各自的产品变体。产品主数据的共享属性由模板统一维护，同一 `productCode` 的共享属性必须一致，不同货主不得形成相互冲突的模板值。
10. API07 的模板共享属性包括产品名称、规格型号、单位、功率、国家标准、认证型号、产品形态、重量及尺寸；货主和 owner 维度的产品识别属于变体。API07 收到共享字段冲突时应拒绝该请求且不得修改既有产品。
11. API07 只接受客户确认的 `原材料`、`半成品`、`成品` 三种 `productForm`；原材料不要求 SN，半成品和成品要求 SN；其他值拒绝且不修改既有产品。依据见 [TV productForm OI 关闭补充 v1.1](../context/report/TV_ginlong_product_variants_api07_sn_OI-closure-v1.1.md)。V3.2 工作簿未列出该枚举；本项目规则由客户明确确认，不将其误述为 V3.2 文档原文。
12. API01 若货主编码在现有 `res.partner.ginlong_owner_code` 中不存在，应创建货主档案并关联入库单；已存在则复用。API03 不自动创建货主或产品，须按订单货主和每条 `productCode` 的组合找到已有产品，否则拒绝整单。
13. API09 的 `quantity` 表示 Odoo 当前库存记录中的实际物理在库数量，不扣除预留量。库存按货主、仓库和产品编码区分；查询不得导致库存移动或调整。
14. API01 Add 的客户预报 SN 规则仅适用于 `businessType` 精确等于「保税_海外收货入库」的请求。此类型下，SN 管理产品必须提供完整 `snList`，每条真实 SN 的 `quantity=1`，同一请求内同一产品不得重复 SN；非 SN 管理原材料可省略 `snList`，若提供则 `productSN=productCode`，数量表示托盘上的预报数量，同一原材料可在不同托盘行重复出现。同一产品可分布在多个托盘，同一托盘可包含多个产品；对提供分配行的产品，其 `snList.quantity` 按产品汇总必须等于 `details.quantity`。校验须在写入业务 Order 前完成；任一行失败时拒绝整单，不得留下部分 Order 或成功幂等结果。非该 `businessType` 时，API01 Add 业务处理忽略 `snList`，不校验也不保存到 Order。此规则不改变 API 日志记录原始请求的既有行为。
15. API01 保存的 `snList` 和 `palletCode` 是客户预报，不代表实际 SN、托盘或库存；API01 不创建 Lot、package、Picking、stock move 或库存。实际收货事实独立保存在实际 `stock.picking` / `stock.move.line`；API04 只依据实际收货记录生成回传数据，不以 API01 预报替代。本次不实现预报与实收的自动比较、差异展示或差异处置。


16. **API01/03/05 Add 有效性规则（项目负责人 2026-11-24 确认）**：API01 的全局业务键为 `inboundOrderNo`，API03 为 `outboundOrderNo`，API05 为 `countOrderNo`，均不含 `project`；三个模型中 `state != cancel` 的记录有效，`state=cancel` 无效。全局判重不改变现有 project 归属和访问权限；新订单仍属于 API User 对应的 project，Delete 仍按原权限范围定位单据。三个接口的历史成功幂等记录不得阻断取消后的新 Add，也不得作为新请求成功结果重放。取消仅使旧记录失效，不物理删除历史业务数据或幂等审计；并发 Add 必须保证同一有效键至多一条有效记录。此规则取代 IHR-GIN-005 IHR-009 中 API01 删除后仍禁止同单号重加的旧决定；旧 IHR/ATR/HVR 保留为历史证据。
17. **API07 Upsert（项目负责人 2026-11-30 确认）**：请求不要求 `action`。货主按 `owner` 编码查找，不存在时自动创建，存在时复用。按全局业务键 `(owner, productCode)` 查找产品：没有有效变体时创建；存在有效变体时更新；仅有归档变体时按既有规则恢复并复用该变体。相同 Payload 重提为安全 Upsert；不同 Payload 按现有字段及共享属性校验更新原产品。系统根据本次处理前的有效变体状态确定 API Log 的 Add/Edit 类型。API07 不新增 Delete；产品模板/变体归属、字段校验、`productForm`/SN 规则、权限、事务及历史记录保留规则不变。
17. **API01/03/05 操作有效性（项目负责人 Human Review 补充，2026-11-24）**：Add 按第 16 条判定有效业务键；实现支持的 Edit 和 Del 必须先定位当前有效业务记录。Edit/Del 的记录范围继续遵循当前 API User 的 project 权限。Del 仅取消有效记录；如果不存在有效记录（包括仅有 `state=cancel` 的历史记录），返回业务错误，不得重放历史成功 Del 响应。该错误判断不依赖请求 Payload 是否与历史请求相同或不同。已取消的记录、历史幂等行和 API 日志完整保留。API01 的 Ginlong Action 契约仍只按 V3.2 支持 Add/Del，本补充不增加 API01 对外 Edit Action。

### 6.2 功能需求

**主动回传职责原则（适用于 API02/04/06/08/10）：** 业务模块负责产生和记录业务事实，API 模块负责读取、转换、传输业务事实并记录回传结果。不得为了 API 回传要求用户重复维护已有业务数据。业务操作日志、Ginlong API Event 与 API Log 各自记录业务动作、事件幂等和 HTTP 尝试/结果，不互相替代。

方向基于 V3.1 与项目负责人提供的 Ginlong 接口矩阵；API03 方向按 Ginlong → Odoo 处理。详细字段见来源工作簿的接口逻辑和“对接字段”工作表；矩阵方向确认不表示已完成真实网络联调。

| ID | 接口 | 方向（草案） | 需求 |
| --- | --- | --- | --- |
| FR-GIN-001 | 01 待入库单 | Solis → Odoo | 接收入库单 Add/Delete 并调用现有 WMS 服务。Add 以全局 `inboundOrderNo` 定位有效业务记录（不含 project）：存在 `state != cancel` 时，不论 Payload 是否相同均拒绝；不存在有效记录时进入原有校验与创建。Delete 按既有权限范围将有效记录设为 `cancel` 并保留历史。取消后允许同订单号重新 Add；历史成功幂等记录不得阻断或重放旧结果。新订单仍归属当前 API User 的 project。货主及预报 `snList` 规则继续遵循 BR 6.1。|
| FR-GIN-002 | 02 收货确认 | 用户手动触发，Odoo → Solis | 入库订单提供单一“收货确认并回传锦浪”按钮。对非取消订单，首次点击将既有 `inbound.order.status` 更新为 `arrive`，记录业务操作日志且不改变订单生命周期 `state`，随后发送 `receiptConfirmed=Y`。请求失败不撤销已完成的状态变更；用户重试时只重新发送，不重复执行收货确认。已取消订单不得确认或发送。继续复用 API Event、API Log、重复回传确认及并发控制；不读取 Picking、move line 或额外收货明细，不创建 Picking 或改变库存。 |
| FR-GIN-003 | 03 待出库单 | Ginlong/Solis → Odoo | 接收 API03 Add/Delete/Edit 并复用现有 WMS 服务。Add 以全局 `outboundOrderNo` 判定有效记录（不含 project）：存在 `state != cancel` 时，无论 Payload 是否相同均拒绝；不存在时进入正常校验与创建。Delete 在既有权限范围内将有效记录设为 `cancel` 并保留历史；取消后可用原单号重新 Add，历史成功幂等结果不得阻断或重放。新订单仍归属当前 API User 的 project。产品继续按 `owner + productCode` 匹配，不自动创建货主或产品。真实外部行为留 CC-GIN-006 验证。|
| FR-GIN-004 | 04 入库完成 | 用户手动触发，Odoo → Solis | 用户在入库订单上手动点击 API04 回传按钮。系统自动扫描 `inbound_order_id` 为当前订单、`state=done`、`picking_type_id.code=incoming` 的 Picking，逐 Picking 从实际 `stock.picking` / `stock.move.line` 生成 Payload 并记录 API Event/API Log。已成功回传的 Picking 跳过，失败的 Picking 可由用户再次点击按钮重试；不得以 API01 预报代替实际收货数据，不自动回传或后台重试。操作人取 Picking 实际确认人，操作时间取 `date_done`；不要求逐 SN 人工维护。项目本地按 Picking 独立回传；Ginlong 对同订单分批 `CREATE` 的接受语义留真实联调确认。 |
| FR-GIN-005 | 05 盘点单 | Solis → Odoo | 接收 API05 Add/Delete 并保存客户盘点指令。Add 以全局 `countOrderNo` 判定有效记录（不含 project）：存在 `state != cancel` 时，不论 Payload 是否相同均拒绝；不存在有效记录时进入正常校验与创建。Delete 在既有权限范围内将有效盘点订单设为 `cancel` 并保留历史；取消后可用同单号重新 Add，历史成功幂等记录不得阻断。新订单仍归属当前 API User 的 project。盘点结果仍独立于库存记账。|
| FR-GIN-006 | 06 备货完成 | 用户手动触发，Odoo → Solis | 从当前出库 Order 关联的唯一 Done/Outgoing `stock.picking` 与 `stock.move.line` 读取实际出库作业、SN、托盘和数量；`operator` 取 Picking 负责人登录名，`operationTime` 使用所属 Picking 的 Effective Date（`date_done`），不要求逐行补录。项目一步出库中，此 Picking 既是备货实际结果也是唯一库存扣减依据。API06 只发 HTTP 并写 API Event/Log，不创建 Picking、不改变库存。其他缺失的 API 必填实绩仍按实际数据来源处理，不以计划值冒充。 |
| FR-GIN-007 | 07 物料档案 | Solis → Odoo | 按 `(owner, productCode)` Upsert：不存在时创建；存在有效变体时更新；仅有归档变体时按既有规则恢复并复用。货主按编码自动创建或复用。请求无需 `action`；API Log 按实际操作记录 Add/Edit。模板共享属性、字段校验及 `productForm`/SN 规则不变，API07 无 Ginlong Delete。 |
| FR-GIN-008 | 08 发货完成 | 用户手动触发，Odoo → Solis | 当前订单关联的唯一实际 Outgoing Picking 必须已为 Done。用户点击订单离仓确认按钮后，只将订单业务状态更新为 `outbound`，记录现有业务操作日志，并发送 Ginlong V3.2 三字段 Payload（`outboundOrderNo`、`action=CREATE`、`shipmentConfirmed=Y`）。不建立 Picking、move line 或重复发货明细，不再次移动库存。 |
| FR-GIN-009 | 09 库存查询 | Solis → Odoo | Odoo 应依据 V3.2 接收必填 `owner`、`warehouse`，返回该货主和仓库下完整的产品库存清单。每项按原始 `productCode` 返回 `quantity`（DECIMAL(18,6)），数量表示 Odoo 现有库存记录的实际物理在库量，不扣预留量；不分页、不增加产品过滤参数或协议外库存数量字段。查询只读，不得造成库存移动或调整。 |
| FR-GIN-010 | 10 盘点完成 | 用户手动触发，Odoo → Solis | 用户可在对应 Odoo 业务单据上点击回传按钮。按钮应调用本接口，依据现有 Odoo 业务服务及确认的字段规则生成 Payload，并记录操作人、操作时间、Payload/关联信息及回传结果。该操作不得自动触发。仅执行 BR 6.1.6 规定的校验。部分采集、差异口径、最终完成和撤销规则待确认；盘点业务及库存调整由现有 Odoo 业务服务负责。 |

### 6.3 异常与人工恢复需求

1. 系统应分别记录请求接收结果、Odoo 业务处理结果，以及适用时的 Ginlong 回传/确认结果。前一阶段成功不得自动视为后一阶段成功；状态名称、转换及对外响应表达由 TV/TDD 根据最终契约定义。
2. 请求缺少必需数据、数据格式不符合已确认字段契约、请求未通过安全或权限校验时，系统应拒绝处理或回传，并记录可追踪原因。其他业务校验由现有 Odoo 业务服务和已确认业务规则负责；本 SRS 不新增业务状态拦截条件。
3. 失败或结果未知的请求/回传应保留与接口编号、业务单号或事件标识、操作人（适用时）及处理时间的关联，供授权人员查看和恢复。
4. 对 02/04/06/08/10，每次手动回传应记录一次操作、Payload/关联信息及结果；失败应支持用户再次点击对应按钮重试，后台不得自动重试。重复回传、幂等键、未知结果的核实与重试策略按已确认契约执行；未定义部分列为待决事项，不由本 SRS 预设。
5. 请求接收、业务处理及回传采用同步还是异步模式待决；无论最终模式如何，均应能区分并追踪上述阶段的结果。
6. V3.1 提到接口异常时部分流程可采用 Excel 导入/导出。本能力不属于本 SRS 范围；如业务方后续要求纳入，须通过需求变更评审其范围、模板和人工审核流程。

## 7. 数据需求

### 7.1 已出现的主要业务字段

| 数据类别 | 字段示例 |
| --- | --- |
| 货主/仓库 | `owner`, `warehouse` |
| 业务单据 | `inboundOrderNo`, `outboundOrderNo`, `countOrderNo`, `action`, `businessType`, `remark` |
| 产品 | `productCode`, `productName`, `specificationModel`, `unit`, `power`, `nationalStandard`, `certificationModel`, `productForm` |
| 数量/包装 | `quantity`, `productSN`, `palletCode`, `palletQty`, `totalWeight` 及出库包装尺寸/重量字段 |
| 收货/发运 | `customer`, `address`, `consignee`, `contact`, `contactEmail`, `shippingMethod` |
| 作业结果 | `operator`, `operationTime`, `receiptConfirmed`, `shipmentConfirmed`, `returnStatus`, `exceptionInfo` |

本节是字段类别摘要，不替代 V3.1 工作簿中的逐接口字段表。字段契约以已提供的 Ginlong 资料为准；未提供的必填性、类型、长度、枚举、单位和兼容规则保留为外部确认事项。

API07 产品字段按本项目负责人决定分层：`productName`、`specificationModel`、`unit`、`power`、`nationalStandard`、`certificationModel`、`productForm`、`weight`、`length`、`width`、`height` 属于 `product.template`；`owner`、owner 维度内部组合编码和原始 `productCode` 属于 `product.product` 变体。该归属是 Odoo 主数据设计决定，不表示 Ginlong 对 Odoo 模型层级作出规定。

### 7.2 数据保留与审计

- 每个请求/回传结果应能追溯至来源系统、接口编号、业务单号或事件标识及处理时间。
- 复用现有 `worlddepot` API 日志能力记录 Ginlong 接收请求及其处理结果；02/04/06/08/10 的每次用户触发、重试和回传结果也须记录，并能关联接口编号、业务单据和操作人。若现有日志字段不足，应在现有日志能力上扩展，不另建平行日志体系。
- API Secret、Access Token、Authorization Token、签名密钥等认证凭据不得写入 API/应用日志。业务 Payload 不作整体脱敏；仅对经数据保护要求认定须保护的个人或敏感字段按批准规则遮蔽或限制访问，并保留排障、审计所需的业务数据。
- API01 在非保税业务类型下即使忽略 `snList` 的业务处理，现有 API 日志仍保留收到的原始请求报文；日志留存不表示该字段已进入 Order 或被业务校验接受。
- 原始报文、处理结果和错误信息的保存范围及期限待双方数据治理要求确认。

## 8. 非功能需求

| ID | 需求 | 待确认内容 |
| --- | --- | --- |
| NFR-GIN-SEC-001 | Ginlong 请求进入 Odoo 时应复用 `worlddepot` 现有 API 用户、凭证及 Token 验证能力，避免另建平行认证机制；但须在 TV/TDD 中核实其与 Ginlong 已确认鉴权契约的兼容性。出站回传应遵循 Ginlong 确认的鉴权契约，不得假定 Odoo 入站认证方式同样适用。 | Ginlong 鉴权契约及与现有 API 认证能力的兼容性；TLS/mTLS、证书轮换、IP 白名单 |
| NFR-GIN-SEC-002 | 访问权限应按集成方及业务范围限制；未授权请求不得访问或改变业务数据。 | 货主/仓库授权粒度 |
| NFR-GIN-REL-001 | API01/03/05 的 Add 按当前有效业务对象拒绝重复创建；失效后可开启新生命周期并保留历史。API07 按 `(owner, productCode)` 执行 Upsert：首次创建时记录 Add，后续命中时更新并记录 Edit；不得因历史 Add 幂等记录阻止更新。API07 并发首次创建不得形成重复货主或产品。出站回传仍依已确认契约。 | API01/03/05 的生命周期策略和唯一性按既有 TDD/CC；API07 Upsert 由本版实现及 API07 定向测试验证 |
| NFR-GIN-REL-002 | 短时网络失败应能按批准策略重试，并可识别成功、失败和结果未知状态。 | 超时、次数、退避、人工重放策略 |
| NFR-GIN-AUD-001 | 复用 `worlddepot` 现有 API 日志模型及检索能力记录请求/响应、处理状态和异常；同时记录每次手动回传及重试的接口、关联业务单据、操作人、操作时间、Payload/关联信息和结果，并可按关联标识检索。若现有模型不满足字段要求，应扩展现有日志能力。认证凭据不得记入日志；业务 Payload 不整体脱敏，受保护字段按批准的数据保护要求处理。 | 日志保留期、可见角色、受保护字段范围及处理方式 |
| NFR-GIN-PERF-001 | 接口应满足双方确认的响应时间、吞吐量和并发要求。 | 目标值 TBD |
| NFR-GIN-AVL-001 | 接口可用性和维护窗口应满足双方业务约定。 | SLA、维护通知和故障联系人 TBD |

## 9. 接口与外部依赖

本 SRS 只定义业务接口行为、边界和验收目标。具体协议和技术实现细节（包括 URL、HTTP 方法、请求头、编码、鉴权、响应/错误码、分页、限流、超时、重试机制、同步/异步交互模式及环境地址）由后续 TV/TDD 根据 Ginlong 正式资料和双方确认结果定义。本 SRS 不对尚未确认的协议细节作决定。已确认的字段与业务契约可先开发并在本地模拟验收；仅依赖缺失资料的实现和真实环境联调受阻。

## 10. 验收范围

验收分为本地模拟验收和真实环境联调验收。已确认的接口契约可先按本地模拟场景开发和验收；缺失外部资料只阻塞依赖该资料的部分。具体协议断言和 Ginlong 侧预期结果须在正式接口文档确认后补全。

**本地模拟验收（不依赖 Ginlong 实际环境）：**

1. 覆盖 01–10 已确认的字段来源、字段映射和数据准备；对尚未确认的字段规则使用模拟契约，不将其作为最终外部契约。
2. 验证 01/03/05/07/09 请求由集成入口接收，并调用 Odoo 现有业务服务或库存服务；业务和库存作业规则不在集成层另行实现。
3. 验证 02/04/06/08/10 的每次回传（含重试）只能由用户点击对应 Odoo 业务单据按钮触发；按钮调用对应接口、生成 Payload 并记录操作及结果；状态变化、定时任务、后台重试或其他自动化不得触发回传。
4. 验证权限、安全、数据完整性和格式校验，并验证回传操作可追溯、失败可重试；重复回传和结果未知场景按已确认契约覆盖，未确认行为保持为待决，不作为本地验收的预设规则。
5. 分别验证请求接收、业务处理及结果回传状态，确保一个阶段成功不会被显示为其他阶段成功；同步/异步交互模式留待 TV/TDD 确认。

**真实环境联调验收（依赖 Ginlong 资料及测试环境）：**

6. 逐接口验证经批准的 URL、鉴权、请求/响应格式、错误码、超时和重试契约，以及 Ginlong 实际处理与确认结果。
7. 验证部分作业、重复回传、结果未知、取消/撤销等场景；仅按双方已确认的业务规则和契约判定通过条件。
8. 验证物料新增/修改和库存查询的关联字段、查询条件及数量口径符合双方确认结果。
9. 双方联调记录请求关联标识、预期结果和实际结果；正式验收由授权业务负责人签署。

## 11. Open Items 分类与处置

本 Open Items 表继承自 SRS v1.2，表中原有项目状态按历史冻结记录理解。本版本按项目负责人决定将 API07 更新为 Upsert；其他历史项目状态不因本版本自动改变。标为“外部确认”“TV/TDD”或“需求变更”的事项不属于 Ginlong 已批准外部契约，不得由代码默默补造。

| ID | 事项 | v1.1 拟议处置及影响 | 后续责任/关闭条件 |
| --- | --- | --- | --- |
| OPEN-GIN-001 | “第三方 WMS”在本项目的系统边界 | **已冻结：** 对应 BeeSmart Odoo。此为本项目基线决定，不宣称 Ginlong 已确认其他接口细节。 | 已处置 |
| OPEN-GIN-002 | 接口 03 方向 | **已关闭（项目资料基线）：** 项目负责人提供的 Ginlong 接口矩阵列明 Ginlong/Solis → Odoo；本地开发按该方向进行。该记录不表示已完成真实环境联调。 | 已处置；实际 HTTP 行为在 CC-GIN-006 验证 |
| OPEN-GIN-003 | 首期接口范围 | **已冻结：** 01–10 全部纳入本 SRS 范围；协议细节与逐字段契约按下列事项处理。 | 已处置 |
| OPEN-GIN-004 | Ginlong 剩余响应/错误语义 | **部分有资料：** 项目负责人提供的矩阵确认各接口 Object ID、路径、统一 POST/JSON、回传 Action；回传接口不使用鉴权/Key。仍未给出的逐字段响应、错误码及部分撤销/批次语义，不由本稿补造；只阻塞依赖字段的真实联调。 | 按接口向 Ginlong 获取正式响应/错误样例；已明确字段先做本地 Mock |
| OPEN-GIN-005 | 当前货主/仓库/产品身份及环境地址 | **当前范围已关闭：** 产品按 `(owner, productCode)` 区分；API09 使用唯一现有 `KRWH`，当前不另建仓库映射；测试/正式 Base URL 由项目负责人提供并由管理员配置。未来增加仓库时按 Ginlong 要求扩展现有仓库模型，另行评估。 | 当前 CC-005 按单仓 `KRWH` 验收；未来多仓按需求变更处理 |
| OPEN-GIN-006 | 部分作业、批次完成及撤销语义 | **业务/外部规则待确认：** 本 SRS 不定义批次键、完成或撤销规则。依赖这些语义的行为不得实施为已批准规则；后续新增业务要求须走需求变更。 | Ginlong、BeeSmart 业务方及仓库方书面确认；必要时发起 SRS 变更 |
| OPEN-GIN-007 | 幂等键、重复请求/回传及结果未知处理 | **部分关闭：** API01/03/05 Add 有效性及失效后可新建规则已确认；API07 已改为按业务键 Upsert，不使用历史 Add 判重规则。出站回传和结果未知等其他语义继续按已确认契约处理，不补造规则。 | 生命周期规则由 TDD v1.6 与 CC-GIN-008 落实；其他语义待外部契约 |
| OPEN-GIN-008 | API09 查询字段与数量口径 | **已关闭（V3.2 + 项目负责人决定）：** 请求必填 `owner`、`warehouse`；响应为完整产品清单；`quantity` 是实际物理在库量，不扣预留；不分页，不增加可用量/预留量字段或产品过滤参数。 | 已处置；组件行为按本地 API09 验收，真实接口仍由 CC-GIN-006 验证 |
| OPEN-GIN-009 | Excel 异常导入/导出 | **不在本 SRS 范围：** 不因 V3.1 的描述自动纳入 Odoo 功能；如需加入，走需求变更。 | BeeSmart 业务负责人提出并批准需求变更 |
| OPEN-GIN-010 | “与海航（英国）联调进度”工作表的适用性 | **不作为本项目基线或验收证据：** Ginlong 项目使用本 SRS 及后续经确认资料。 | 已处置；若未来证明该表适用，须另行评审其证据效力 |
| OPEN-GIN-011 | 性能、可用性、日志保留及数据保护指标 | **范围内的定性要求已冻结；数值目标未设定：** 本 SRS 不虚构 SLA、保留期限或数据政策。需要数值目标时由双方确认并通过需求变更纳入基线；技术可行性可由 TV/TDD 评估。 | BeeSmart + Ginlong 确认具体目标和责任边界 |
| OPEN-GIN-012 | 同步或异步处理 | **TV/TDD 决策：** SRS 只冻结各阶段结果可区分和可追踪，不规定交互模式；不影响本 SRS 冻结。 | TV 评估技术影响；TDD 在取得必要契约后确定模式和响应语义 |
| OPEN-GIN-013 | 02/04/06/08/10 回传前业务检查条件 | **本期决定已冻结：** 只执行 BR 6.1.6 所列权限、安全、数据完整性和格式校验。任何额外业务检查均不属于当前基线，须由需求变更追加。 | 已处置；额外条件按需求变更评审 |

后续确认若改变业务含义、接口范围、方向、字段或验收条件，必须按需求变更流程更新并批准 SRS；仍未提供的协议细节与技术选择按本节归属交由外部确认、TV/TDD 或联调完成，不得将其写成已确认事实。

## 12. SRS v1.2 历史 Human Review 与冻结记录（继承自批准基线）

| 项目 | 记录 |
|---|---|
| Human Review（SRS v1.2 历史记录） | APPROVED；项目负责人李建强；2026-11-23 |
| v1.2 历史冻结决定 | SRS v1.2 Frozen with Open Items；v1.1、v1.0 历史保留 |
| 实施依据 | CC-GIN-005 v1.1 与 CC-GIN-007 v1.0；本地实现限各 CC 授权，真实 Ginlong/KR 联调仍按各自范围与授权执行 |
| 模板同步 | BLOCKED；沿用已批准的模板同步例外，不标记 PASS |


## 13. v1.3 冻结记录

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；项目负责人李建强；2026-11-24；批准冻结并进入 CC-GIN-008 实施 |
| 当前基线 | SRS v1.3 Frozen with Open Items |
| 历史决定 | 2026-11-22 IHR-GIN-005 IHR-009 的永久拒绝重加决定由 2026-11-24 最新决定取代；历史 IHR/ATR/HVR 不改写 |
| 模板同步 | BLOCKED；沿用已批准模板同步例外，不记 PASS |

## 13. SRS v1.4 冻结记录（历史）

| 项目 | 记录 |
|---|---|
| Human Review | APPROVED；项目负责人李建强；2026-11-24；批准 CC-GIN-009 v0.2 修订、冻结及实施 |
| 冻结基线 | SRS v1.4 Frozen with Open Items；保留 v1.3 及更早版本 |
| 外部 Open Item | Ginlong 对同一 `inboundOrderNo` 的多次分 Picking `CREATE` 请求是否接受，留待真实联调；不阻塞本地 Mock 开发与测试 |
| 模板同步 | BLOCKED；沿用已批准的模板同步例外，不伪记 PASS |


## 14. SRS v1.5 冻结记录

| 项目 | 记录 |
|---|---|
| Human Review | **APPROVED**；项目负责人李建强；2026-11-24；批准 CC-GIN-009 v0.2 冻结授权及本次上游版本修订 |
| 冻结基线 | **SRS v1.5 Frozen with Open Items**；保留 v1.4 及更早版本 |
| API02 | `planning→N`、`arrive/inbound→Y`；收货确认操作只改业务 `status`，不改订单生命周期 `state` |
| API04 | 自动查当前订单 Done/Incoming Picking；每 Picking 本地独立 Event；成功跳过、失败人工重试；实际确认人取 Picking 实际确认记录，时间取 `date_done` |
| 外部待联调 | Ginlong 是否接受同一订单号多个 Picking 分别发送 `CREATE`；不阻塞本地 Mock，不标记为已确认 |
| 模板同步 | BLOCKED；沿用已批准例外，不记为 PASS |


## 15. SRS v1.6 冻结记录

| 项目 | 记录 |
|---|---|
| Human Review | **APPROVED**；项目负责人李建强；2026-11-24；批准 CC-GIN-009 v0.2 决定并冻结上游修订 |
| 冻结基线 | **SRS v1.6 Frozen with Open Items**；保留 v1.5 及更早版本 |
| API02 | 收货确认操作只将业务 status 设为 arrive 并保留操作记录；不改变订单生命周期 state。planning→N，arrive/inbound→Y |
| API04 | 仅扫描当前订单 Done/Incoming Picking；每 Picking 独立 Event/Log；成功跳过、失败人工重试；实际确认人取 Picking 记录，时间取 date_done |
| 外部待联调 | Ginlong 是否接受同一订单号多张 Picking 分别发送 CREATE；本地 Mock 不作为外部确认 |
| 模板同步 | BLOCKED；沿用已批准例外，不记 PASS |

### CC-GIN-009 已批准实施细化

本节落实项目负责人批准的 CC-GIN-009 v0.2 决策，不改变 API02/API04 的 Ginlong 字段或 Action。

- API02 的收货确认业务操作只将 inbound.order.status 更新为 arrive，通过现有字段跟踪/业务操作记录操作者、时间及状态变化；不改变生命周期 state。回传映射为 planning→N、arrive/inbound→Y。
- API04 在订单回传按钮触发时自动扫描当前订单下 state=done 且 picking_type_id.code=incoming 的 Picking；每张 Picking 独立生成本地 Event、HTTP 请求及 API Log。已成功事件跳过，失败/结果未知仅允许用户再次点击重试。
- API04 operator 优先读取可靠的实际入库确认记录；现有 WMS 无可靠来源时，在标准 Picking 实际完成时记录 Picking 级实际确认人。operationTime 使用 date_done，不要求逐 SN 录入。
- Ginlong 是否接受同一订单号的多张 Picking 分别发送 CREATE，留真实联调确认；本地 Mock 不等于外部协议确认。
- 模板同步保持 BLOCKED，沿用已批准流程例外，不记为 PASS。


## 16. CC-GIN-010 重复回传确认冻结要求

本节为项目负责人批准的 API02/04/06/08 重复回传确认规则，优先于本文件早期关于成功事件静默跳过、直接重试结果未知事件的历史表述。业务来源、Payload 结构及事件粒度不变。API10 不适用本节。

### 16.1 判重与指纹

- 每次先从已保存 ORM 业务记录构造当前 Payload，再按该接口已定义的事件粒度检查历史事件。稳定业务事件身份由 API、来源业务记录、Action 和既有事件粒度确定；不包含确认令牌、用户、浏览器标签页、`write_date` 或新建 Event 行 ID。API04 来源为单张 Picking；API02/06/08 仍按各自订单级事件。
- Payload 指纹单独标记同一稳定事件的业务内容版本。字段顺序、JSON 空白/紧凑序列化差异不影响指纹；数值 `1` 与 `1.0` 视为同值，数字字符串仍与数字不同。API04/06 中协议无业务顺序要求的 `snList` 仅在指纹计算时按规范化明细排序，保留重复明细；实际发送 Payload 不排序、不转换、不修改。
- 当前 Payload 与成功历史匹配时需用户确认重复发送；Payload 已改变且没有该指纹的成功记录时可直接发送。不得用单据 `write_date` 推断业务事实是否变化。

### 16.2 结果分类与用户确认

| 结果 | 判定依据 | 再次点击行为 |
|---|---|---|
| 成功 | 收到可解析 JSON 对象且 `returnStatus=Y`；`exceptionInfo`、`operationTime` 可缺失、null 或空字符串 | 弹窗展示上次时间、状态及结果；用户确认后实际 POST |
| 明确失败 | 收到可解析 JSON 对象且 `returnStatus=N`，不受 HTTP 状态码及可选响应字段影响；或可确定请求未送达/被拒绝 | 允许直接人工重试 |
| 结果未知 | 响应无法解析为 JSON 对象，或 `returnStatus` 缺失/非法；以及发送后网络异常无法证明接收方未处理 | 先显示可能已处理的风险；只有用户确认风险后才 POST 重试 |
| 正在处理/并发重叠 | 同一稳定事件已有执行，或本次调用等待期间另一请求刚完成 | 不发送、不显示历史成功确认；提示本次未发送。之后用户再次点击按已提交结果重新判定 |

API04 一次扫描多张 Picking 且成功/未成功项混合时，向用户提供“仅回传未成功项（默认）”“回传全部”“取消”。处理中项总是跳过；未知项只有用户明确确认风险后才发送。API06 仍是一个订单级聚合事件，不按 Picking 拆分。单事件成功/未知确认使用同一通用向导。

### 16.3 确认、Event、Log 和并发

- 用户打开向导后，后台仅暂存来源引用、指纹、事件范围和一次性确认令牌，不展示或保存可编辑 JSON。确认时重新读取 ORM 并重新计算 Payload/指纹；数据已变化时按新内容重新判定，不发送旧快照。
- 同一稳定业务事件在任一时刻最多有一个 HTTP 执行。防重以现有幂等记录和数据库 ORM 唯一/记录更新竞争为基础，不依赖确认令牌、用户或单进程锁。不同用户、不同标签页和不同确认令牌使用相同事件协调身份。确认令牌只消费一次。
- 明确确认重复成功事件或风险未知事件后，实际再次 POST；在现有 `ginlong.api.idempotency` 追加独立 Event，并关联原事件、确认人和确认时间。旧 Event 不覆盖。每次实际 HTTP 请求追加一条 `world.depot.api.log` 并关联该 Event；未发 HTTP 的取消/命中提示不得记录为 HTTP 成功。用户确认/取消决定通过来源业务单据 Chatter 记录。
- 单据业务事实日志、幂等 Event、API Log 分别保留，不互相替代。前端按钮在 RPC 期间显示加载/禁用；此 UI 状态不替代服务端并发防护。

### 16.4 测试及范围

自动化与组件集成必须覆盖 API02/04/06/08：首次发送、Payload 变化、字段/明细顺序规范化、成功重复确认/取消、明确失败直接重试、结果未知风险确认、向导期间 Payload 变化、同令牌重放、不同标签页/令牌并发、API04 混合 Picking 选项、历史旧日志兼容及实际 HTTP/Event/Log/Chatter 关联。断言真实 HTTP 请求次数。CC-GIN-010 不举行独立人工 HVR；关闭后回到原项目业务 HVR。无真实 Ginlong/生产访问。

| 冻结记录 | 内容 |
|---|---|
| 基线 | SRS v1.7 Frozen with Open Items；保留 v1.6 及更早版本 |
| Human Review | APPROVED；项目负责人李建强；2026-11-25；批准 API02/04/06/08 统一重复回传确认及实施 |
| 模板同步 | BLOCKED；沿用批准例外，不记 PASS |

## 17. CC-GIN-010 并发与指纹补充要求

以下要求补充并细化 §16，适用于 API02/04/06/08，不改变其业务来源、Payload、Action 和事件粒度；API10 保持现状。

1. 后端并发保护必须以稳定业务事件身份为准。稳定身份不得包含用户、浏览器标签页或确认令牌；不同用户、标签页及令牌并发触发同一事件时，最多一个请求可以进入 HTTP 发送。
2. 同一业务事件正在处理或当前点击等待期间由另一请求完成时，不得发送、不弹出历史成功确认；须提示本次没有发出。前端按钮 loading/disabled 不能替代服务端并发保护。
3. 所有五个出站回传接口统一按可解析 JSON 对象中的 `returnStatus` 分类：`Y` 为成功，`N` 为明确失败，均不受 HTTP 状态码影响；`exceptionInfo`、`operationTime` 缺失、null 或空字符串不改变分类。响应无法解析、非对象、`returnStatus` 缺失或非法时为结果未知；传输异常按现有结果未知规则处理。未知结果不得自动重试，须提示接收方可能已处理并由用户确认风险。
4. Payload 指纹必须规范化对象键顺序与 JSON 序列化空白；无业务顺序语义的 API04/06 明细数组排列不得改变指纹。规范化仅用于识别业务内容，不修改实际发送的 JSON。

本节的稳定身份、数据库竞争和指纹实现及其验证追踪见 [TDD v2.1](../ginlong_apis/TDD-v2.1.md) 与 [CC-GIN-010 v1.0](../implementation/CC-GIN-010-v1.0.md)。


## 18. CC-GIN-011 入站通用组件和响应规范

本节为项目负责人 2026-11-25 批准的增量要求，适用于 Ginlong 入站 API01、API03、API05、API07、API09。保留本文件此前章节及 SRS v1.8 历史基线。

### 18.1 通用组件适用矩阵

| 组件 | API01 | API03 | API05 | API07 | API09 |
|---|---|---|---|---|---|
| API User | 必须有关联的有效 API User | 同 API01 | 同 API01 | 同 API01 | 必须有关联的有效 API User；不增加额外业务权限 |
| Token | 复用 worlddepot Token 认证 | 同 API01 | 同 API01 | 同 API01 | 同 API01 |
| Log | 复用 worlddepot API Log | 同 API01 | 同 API01 | 同 API01 | 同 API01 |
| Error | 复用 ginlong_apis 统一错误目录和协议响应 | 同 API01 | 同 API01 | 同 API01 | 同 API01 |
| Rate Limiter | 现有独立阈值保持 | 现有独立阈值保持 | 现有独立阈值保持 | 现有独立阈值保持 | 接入现有组件，默认 10 次/秒，可独立配置 |
| Required Validator | 校验 API01 请求契约 | 校验 API03 请求契约 | 校验 API05 请求契约 | 校验 API07 请求契约 | 校验请求及协议响应 |
| Type Validator | 按静态字段规则校验 | 按静态字段规则校验 | 按静态字段规则校验 | 按静态字段规则校验 | 按静态字段规则校验请求及响应 |
| Idempotency | 按 API01 既有规则执行 | 按 API03 既有规则执行 | 按 API05 既有规则执行 | 内部 Add once / Edit repeatable；有效产品按业务键 Upsert，历史 Add 不拦截更新 | N/A；只读查询不建立持久化幂等记录 |

API09 保持独立的只读查询编排，不为统一处理而强制并入写入接口的幂等分派。五个接口均复用既有认证、日志、错误、校验基础能力。

### 18.2 HTTP 与协议响应

以下映射是本项目技术规范，不表示 Ginlong 已确认传输层兼容性；真实联调时另行确认。

| 结果类别 | HTTP | Ginlong 响应 |
|---|---:|---|
| 业务成功 | 200 | returnStatus=Y |
| 字段校验、幂等拒绝、业务规则错误 | 200 | returnStatus=N |
| Token 无效或过期 | 401 | Ginlong 错误结构 |
| API User 不存在或无访问资格 | 403 | Ginlong 错误结构 |
| 限流拒绝 | 429 | Ginlong 错误结构，并提供 Retry-After |
| 未预期系统异常或限流存储故障 | 500 | Ginlong 错误结构 |

所有错误 JSON 仅包含 returnStatus、exceptionInfo、operationTime。错误码与安全消息由统一 Error 组件提供，日志保留完整诊断。不得把内部异常堆栈或通用内部字段返回给 Ginlong。

API01、API03、API05、API07 成功响应严格仅含三个 Ginlong 协议字段。API09 成功响应保留 V3.2 规定的库存响应字段；API09 错误仍仅含三个错误协议字段。API09 查询保持只读，不扣预留量，按既定 owner/warehouse/productCode 范围返回。

### 18.3 冻结记录

| 项目 | 内容 |
|---|---|
| Human Review | APPROVED；项目负责人 2026-11-25 批准 OI-01 至 OI-06 决策及实施授权 |
| 实施范围 | 仅五个入站接口的通用接入适配；不改变业务 Handler、业务键、字段映射、库存查询口径或出站接口 |
| Ginlong 兼容性 | HTTP 状态分类需在真实 Ginlong 联调阶段确认；当前不访问真实接口 |
| 模板同步 | BLOCKED；沿用已批准例外，不标记 PASS |

### 18.4 版本修订记录

| 版本 | 日期 | 修订 | 状态 |
|---|---|---|---|
| v1.9 | 2026-11-25 | 纳入 CC-GIN-011 批准的五个入站 API 通用组件矩阵、统一 HTTP 状态规范、API09 API User/独立限流及 API03/API05 成功响应字段裁剪；历史版本保留 | Frozen with Open Items；Human Review APPROVED |


## 19. 项目级一步入库/一步出库现行基线（2026-11-27）

本节是已批准业务规则的明确化，不新增业务规则，并优先于本文件及历史版本中与之冲突的两步拣选、内部备货 Picking、分次库存移动或 API08 重复发货明细描述。

1. 一张入库 Order 只执行一张实际 Incoming Picking；一张出库 Order 只执行一张实际 Outgoing Picking。通过 Odoo 标准 Picking 操作/Validate 记录现场结果。
2. 入库 Picking Done 才增加物理库存；API01 订单接收、API02 收货确认及 API04 HTTP 回传均不改变库存。
3. 出库 Order 只创建/完成一次实际 Outgoing Picking。此 Picking 同时记录拣选/备货实际数据并完成唯一的库存扣减；API06 在该 Picking 完成后读取实绩回传，回传不产生库存移动。
4. API08 在同一已完成 Outgoing Picking 之后执行，只变更出库 Order 的业务状态（`status=outbound`）并按 V3.2 三字段发送 API08。不得创建第二张 Picking、重复发货子表或再次扣减库存。
5. API05 是客户盘点指令；API10 从对应已保存的真实实盘结果读取数据，不读取 `stock.quant` 推算实盘，也不做库存调整。
6. API09 只读 Odoo 已有的物理库存数量；API07/订单 API/任何回传按钮均不得绕过标准 Picking 产生库存变化。
7. 拆托出库时分别核对来源托盘追溯与当前包裹绑定。拣出产品可以离开原包裹；来源 Picking 行记录可追溯来源，剩余库存保留其实际包裹关系；无重新组托要求时不要求拣出产品继续绑定原托盘。

本节追溯：项目负责人 2026-11-26/27 确认“一步入库、一步出库，其他按钮只改变订单状态”；已授权按中期纠正方向对齐当前实现、测试和 HVR。

## 20. CC-GIN-005 最终流程执行对齐（2026-11-27）

本节是负责人已批准的现行解释，历史章节及历史 CC 快照仅作追溯；与本节不一致的旧描述不得作为当前执行依据。该增补不新增接口或业务规则。

| API | 业务事实权威来源与触发点 | 用户/接口动作 | 库存影响与验收重点 |
|---|---|---|---|
| 01 入库订单 | Ginlong 请求；保存 `inbound.order` 预报 | HTTP Add/Del；订单号为 `inboundOrderNo` | 接收预报不创建 Picking/Lot/Package，不改库存 |
| 02 收货确认 | `inbound.order.status`；用户操作后为 arrive/inbound，对外固定 `receiptConfirmed=Y` | 用户点击“收货确认并回传锦浪”；先记录业务确认，再 POST | 只改业务状态并记录操作日志，不依赖 Picking、不改库存；回传失败不撤销确认，重试不重复确认 |
| 03 出库订单 | Ginlong 请求；保存 `outbound.order` | HTTP Add/Edit/Del；全局业务键 `outboundOrderNo` | 不创建内部 Picking、不预留、不改库存 |
| 04 入库完成 | 当前订单关联的 Done/Incoming `stock.picking` 与 move lines | 订单回传按钮自动扫描合格 Picking，按批准的 Picking 事件单位回传 | 读取实际入库，不改库存；实际库存仅由唯一 Incoming Picking Validate 增加 |
| 05 盘点指令 | Ginlong 请求；`worlddepot` 客户盘点订单 | HTTP Add/Edit/Del | 指令不等同实盘，不读写库存账 |
| 06 备货完成 | 当前出库订单关联的唯一 Done/Outgoing `stock.picking` 与 move lines | 订单回传按钮读取该 Picking 的已保存实绩 | 一步出库中同一 Picking 同时形成备货实绩；API06 只是回传，不再扣库存、不建第二张 Picking |
| 07 产品档案 | Ginlong 请求；`product.template` 共享属性及 owner 专属 `product.product` 变体 | HTTP Upsert；系统按 `(owner, productCode)` 将本次操作记为 Add 或 Edit | 建档/更新不形成库存移动；`productForm` 决定模板 tracking 的既定规则 |
| 08 发货完成 | 已 Done 的唯一 Outgoing Picking 为前置事实，出库订单业务状态为回传依据 | 用户点击订单离仓操作及 API08 回传按钮 | 仅改变业务状态并发送 V3.2 三字段；不创建 Picking、不再次移动库存 |
| 09 库存查询 | Odoo `stock.quant.quantity` 按 owner、warehouse、productCode 隔离 | Ginlong HTTP 查询 | 返回实际物理数量，不扣预留，只读 |
| 10 盘点完成 | `worlddepot` 已保存的仓库实盘结果 | 用户选择/保存实盘记录并点击回传按钮 | 不从 `stock.quant` 推算，不修改库存 |

**唯一库存不变量：** 只有标准 Odoo Picking 的 Validate 可以改变本轮库存：唯一 Incoming Done 增加库存，唯一 Outgoing Done 扣减库存。订单接收、收货确认、全部 API 回传、API09 查询及盘点指令/实盘回传前后均不得产生额外库存变化。每张入库/出库订单各只有一张实际 Picking；本项目 Route 为一步入库 `one_step`、一步出库 `ship_only`。

 API08 成功请求仅含 `outboundOrderNo`、`action`、`shipmentConfirmed`；不得添加 SN、产品、数量、托盘或 Picking 字段。拆托通过实际来源作业记录追溯；拆出的产品不需要继续绑定原托盘，剩余产品保持原托盘绑定。

## 23. API01 预报数据承接到 Receipt（2026-12-01）

API01 仍只接收并保存客户预报；接收 API01 请求本身不创建实际 Picking、Lot、Package 或库存。预报必须完整保存在既有三层订单模型：`world.depot.inbound.order` 保存订单，`world.depot.inbound.order.product` 的 `pallet_no` 保存托盘编号，`world.depot.inbound.order.products.pallet` 保存产品、数量及可选原始 `serial_number`。不得把 API Log、原始请求 JSON 或旧的独立 SN 子表作为订单预报的数据来源。用户通过现有入库订单流程创建唯一 Incoming Picking 时，系统必须直接从上述订单明细承接预报为待收货作业行，避免用户重复录入锦浪已提供的数据。

- 对 `product.tracking='serial'` 的产品，按订单预报创建或复用与该产品关联的 `stock.lot`，`stock.lot.name` 必须与 Ginlong `productSN` 原始完整字符串完全一致，不拆分字符串；每个 SN 对应数量为 1 的待收货 move line。
- 对 `product.tracking='none'` 的非 SN 管理原材料，Ginlong 预报中的 `productSN=productCode` 是协议标识，不创建 `stock.lot`；预报数量和 `palletCode` 用于生成待收货作业行。
- 相同 `palletCode` 在该 Receipt 中必须映射为同一个 `stock.quant.package`，包括同托盘上的不同产品；相同产品可按多个托盘拆分作业行。Package 使用 Ginlong 原始 `palletCode`，不得生成替代号覆盖该标识。
- 产品、数量、SN、托盘映射均从 API01 已保存预报读取。预报与现场实收不同的，仓库用户仍须在实际 Receipt 上记录实收事实；不得把计划值当成已入库库存。
- 创建/保存 Receipt 仅建立待处理 move/move line、Lot 和 Package 关联，不等于收货完成，不修改 `stock.quant`。一次入库仍只有一张 Incoming Picking；仅用户按现有流程 Validate 后，Odoo 才登记实际库存变化。
- API04 继续只从订单关联且已 Done 的 Incoming Picking / `stock.move.line` 生成回传数据，以实际已验证的 SN、托盘和数量为准，不直接读取 API01 预报替代实绩。

验收应覆盖真实 API01 HTTP 入站、Order 预报持久化、通过现有“Create Receipt”业务入口生成唯一待收货 Picking、SN 字符串原样保留、跨托盘及混托、创建前后库存不变，以及 Done 后 API04 从该 Picking 读取实际数据。历史订单不得为满足新逻辑而被静默改写。


## API07 Upsert 当前实现契约（v2.2）

- 外部 JSON 不需要 `action`；字段规则不把该字段列为必填。
- 系统先以 `(owner, productCode)` 查找有效 `product.product`。无有效目标则按现有模板/变体设计创建；目标已存在则更新同一产品。
- `owner` 使用 Ginlong 货主编码；缺少对应档案时自动创建，后续请求复用同一货主。
- API Log 新增只读操作类型字段，依据处理前的业务键状态记录 Add 或 Edit。成功、失败响应仍遵循现有 V3.2 响应结构及错误处理。
- 原有必填/类型校验、共享模板属性冲突、`productForm` 和 SN tracking、权限及事务原子性要求继续生效；本次不改变其他 API。

## 24. Ginlong 回传 HTTP 超时配置（2026-12-01）

API02、API04、API06、API08、API10 在现有 Ginlong API Settings 中分别提供整数型 `Timeout (Seconds)` 配置，默认值为 60 秒，必须大于 0。该配置是对应回传的响应读取超时；HTTP 连接超时固定为 15 秒。管理员保存配置后，后续回传立即读取新值，无需重启 Odoo。缺失或损坏的配置按 60 秒默认值处理。

五个回传接口继续使用既有 API Event、API Log、未知结果分类、重复回传确认及并发控制。超时不触发自动重试；连接/读取异常若无法确定对端是否已处理，继续按结果未知向用户提示并由用户决定是否重发。该需求只控制请求等待时间，不改变 Endpoint、Payload、业务状态及外部协议。

## 25. API03 可选 customer 的默认映射（2026-12-01）

Ginlong V3.2 中 API03 的 `customer` 为可选字段。请求省略该字段时，使用 API User 所关联 WMS Project 的 `owner` 作为出库订单默认收货方，并将其映射至现有 `unload_company` 及 Ginlong 客户记录字段；不得要求调用方重复传递该项目已关联的 owner。请求明确提供 `customer` 时，继续按既有项目收货方解析规则处理。本项不改变订单货主识别及产品匹配规则。


## 20. 出站回传响应统一判定（2026-12-01）

适用于 API02、API04、API06、API08、API10 的统一响应处理：

1. 通用响应解析器解析 Ginlong HTTP 原始响应。可解析为 JSON 对象且 `returnStatus` 精确为 `Y` 时业务结果为成功；精确为 `N` 时业务结果为明确失败。结果判定不依赖 HTTP 状态码。
2. `exceptionInfo`、`operationTime` 是响应信息字段；其缺失、null 或空字符串不影响业务结果。`returnStatus` 缺失、类型/值非法、响应非 JSON 对象或无法解析时结果为未知。
3. 完整响应正文原样保留于现有 API Event 和 API Log；UI 结果摘要使用同一解析结果，不把摘要替代原文。单据上的最近结果及历史确认信息必须与 Event/Log 的分类一致。
4. 本修订不改变请求 Payload、各接口数据源、Action、事件粒度、重试确认方式或 API04 数量的类型/序列化；API04 quantity 继续等待 Ginlong 确认。
5. 自动化测试通过本地 Mock 覆盖五接口的 Y/N、辅助字段缺失/null/空字符串、无效/缺失 returnStatus、无效 JSON、非对象及 HTTP 状态与业务结果不同的组合，并核对实际 HTTP、Event、Log、UI 摘要及原始响应保留。

本增量依据项目负责人 2026-12-01 的明确变更指令；历史版本不覆盖。模板同步仍沿用已批准例外。

## 21. API02 单按钮收货确认与回传（2026-12-01）

本节是 API02 当前变更要求，取代本文件沿袭的 SRS v2.3 中“先单独收货确认、再从 Ginlong 页签回传”以及 `planning→N` 的既有说明；SRS v2.3 原件保留为历史基线。

1. 入库订单只提供一个用户操作：“收货确认并回传锦浪”。首次点击先调用现有收货确认操作，将 `status` 设为 `arrive` 并记录业务操作日志，再使用当前订单号发送 API02，`receiptConfirmed` 固定为 `Y`。
2. 收货状态和业务操作日志在回传前完成。回传失败或结果未知不撤销已确认状态；后续重试只运行现有回传流程，不再次写入收货状态或重复记录收货确认。
3. `state=cancel` 时禁止该业务操作和任何 API02 HTTP 发送。页面隐藏按钮，服务端同时拒绝调用。
4. 保留现有重复回传确认、稳定业务事件并发控制、API Event、API Log 和响应判定机制。确认重复发送时只重发 HTTP，不重复执行收货业务动作。
5. 不创建 Picking、不读写库存、不要求用户维护 move line 或收货明细。订单生命周期 `state` 不因收货确认改变。
6. API08 已使用单一“确认离仓并回传锦浪”按钮：在 Done/Outgoing Picking 前置条件满足时，按钮更新订单业务状态并回传。该项仅作为交互一致性检查，不改变 API08 业务规则、Payload、Picking 或库存行为。
7. 自动化验收需覆盖首次点击、明确失败后重试、结果未知确认重试、已成功重复回传确认、取消订单拦截、单条收货业务日志、API Event/API Log 追加，以及 API02/API08 无额外库存移动。


## 22. API01–API10 exceptionInfo 长度更新（2026-12-01）

根据锦浪最新联调确认，全部十个 API 的响应字段 `exceptionInfo` 长度上限为 **4000 个字符**。该长度要求适用于 API01–API10 的成功/失败响应结构中该字段；本次不改变其他请求或响应字段的长度、类型、必填规则、HTTP 状态映射、错误码、业务规则或响应结构。

系统生成的异常信息最多输出 4000 个字符。完整 `exceptionInfo` 超过上限时，取前 3997 个字符并追加 `...`，形成 4000 个字符的响应值；API Log 必须保留完整异常诊断和完整响应报文，不受 `exceptionInfo` 字段上限影响。回传响应解析不得裁剪 Ginlong 返回的 `exceptionInfo` 或原始响应正文；业务结果仍只由 `returnStatus` 决定。

验收覆盖普通异常、恰好 4000 字符及超长异常信息，并覆盖 API01–API10 的响应字段配置和统一解析路径。此项为既有接口规范的长度修订，不新增 CC。
