# Ginlong APIs 模块开发交接说明

本文面向接手 `ginlong_apis` 的开发人员，说明模块边界、代码入口、接口清单、关键业务约束、配置和验证方法。它是快速导航，不替代已批准的需求与技术设计；遇到冲突时先核对当前代码及文末列出的现行基线，不要沿用历史草案。

## 1. 模块概况

| 项目 | 当前值 |
|---|---|
| Odoo | 18.0 Community Edition |
| 模块技术名 | `ginlong_apis` |
| 当前 manifest 版本 | `18.0.2.0.68` |
| 依赖 | `worlddepot` |
| 模块路径 | `mymodules/ginlong_apis` |
| 主实现 | `services.py`、`controllers/ginlong_controller.py`、`models/`、`validators/` |

此模块只处理 Ginlong V3.2 接口入口、协议字段校验与映射、回传 Endpoint、请求发送、幂等协调及 Ginlong 专属日志视图。客户订单、API User、Token、盘点结果和 WMS 业务记录由 `worlddepot` 提供；真实库存、Lot/SN、Package 和库存移动由 Odoo `stock` 管理。不要在本模块另建订单、库存账、SN 主档或产品映射模型。

```text
Ginlong ──HTTP──> ginlong_apis ──映射──> worlddepot / Odoo stock
Ginlong <─HTTP── ginlong_apis <─读取── worlddepot / Odoo stock
```

## 2. 代码导航

| 路径 | 责任 |
|---|---|
| `controllers/ginlong_controller.py` | API01/03/05/07/09 的 HTTP 路由；Token、错误响应、日志装饰、限流及校验入口编排。 |
| `services.py` | 入站业务映射：API01 入库单、API03 出库单、API05 盘点单、API07 产品 Upsert、API09 库存查询。 |
| `models/ginlong_callbacks.py` | API02/04/06/08/10 的 Payload 生成、Odoo 按钮回传、回传结果与业务状态处理。 |
| `models/api_control.py` | Ginlong 幂等、限流计数和 Settings 配置字段。 |
| `models/api_log.py` | 扩展 WorldDepot API 日志以识别 Ginlong API、业务键及来源单据。 |
| `models/callback_confirmation.py` | 已成功或结果未知时的重复回传确认流程。 |
| `models/wms_extensions.py` | 对现有 Partner、Warehouse、产品及相关 WMS 模型的最小扩展。 |
| `validators/required_validator.py`、`type_validator.py` | 必填与字段类型校验；两类校验保持职责独立。 |
| `validators/payload_validator.py`、`field_config.py` | 从静态配置装载字段规则并协调校验。 |
| `errors.py`、`data/error_codes.json` | 统一错误码、消息和安全的协议错误信息。 |
| `idempotency.py`、`data/idempotency_rules.json` | 入站/出站幂等策略及静态配置。 |
| `rate_limiter.py` | 按 API User、API 编号和时间窗口执行限流。 |
| `response_parser.py` | 解析 Ginlong 回传响应。`returnStatus=Y/N` 分别代表成功/明确失败；无法判定时为结果未知。 |
| `product_identity.py` | 以货主和原始产品编码定位货主产品变体。 |
| `data/field_rules.json` | V3.2 字段必填、类型、长度及嵌套结构配置。 |
| `views/`、`security/` | Ginlong 设置、业务入口、日志/幂等菜单、访问规则及 ACL。 |
| `tests/test_ginlong_api.py` | Odoo 模块自动化测试入口。 |
| `extra_requirements.txt` | Ginlong 部署需要额外安装的 Python 包及版本约束。 |

## 3. 接口与路由

所有入站接口使用 `POST` 和 `Content-Type: application/json`。正式 Ginlong 路由如下；代码还保留 `/ginlong/sim/apiXX` 的本地兼容路由，外部调用应使用表中的正式路径。

| API | 方向 | 正式路由 / Object ID | 主要动作或行为 |
|---|---|---|---|
| API01 入库单 | Ginlong → Odoo | `/api/ginlong/TPL_Pending_Receipt_Note` | `Add`、`Del` |
| API02 收货确认 | Odoo → Ginlong | `/API/WMS_JSON/TPL_Receipt_Confirmation` | `UPDATE` |
| API03 出库单 | Ginlong → Odoo | `/api/ginlong/TPL_Pending_Delivery_Note` | `Add`、`Edit`、`Del` |
| API04 入库完成 | Odoo → Ginlong | `/API/WMS_JSON/TPL_Inbound_Completion` | `CREATE` |
| API05 盘点单 | Ginlong → Odoo | `/api/ginlong/TPL_Stocktake_Order` | `Add`、`Edit`、`Del` |
| API06 备货完成 | Odoo → Ginlong | `/API/WMS_JSON/TPL_Picking_Completed` | `CREATE` |
| API07 物料档案 | Ginlong → Odoo | `/api/ginlong/TPL_Product_Master` | Upsert；请求不需要 `action` |
| API08 发货完成 | Odoo → Ginlong | `/API/WMS_JSON/TPL_Shipment_Completed` | `CREATE` |
| API09 库存查询 | Ginlong → Odoo | `/api/ginlong/TPL_Stock_Query` | 只读查询，无 Action |
| API10 盘点完成 | Odoo → Ginlong | `/API/WMS_JSON/TPL_Stocktaking_Completed` | `Add`、`Del` |

### 认证与 Token

- Ginlong 调用 Odoo 入站路由时，使用 `Authorization: <access_token>`。当前 WorldDepot 校验器也接受 `Authorization: Bearer <access_token>`；对接方按其已确认配置统一使用一种格式。
- Token 通过 `POST /world_depot/api/auth/token` 获取，请求体包含 `api_key`、`api_secret`。另有兼容路由 `/world_depot/api/auth/getToken`。Token 默认有效期 3600 秒；以 Token 响应中的有效期为准。
- Token 本身由 WorldDepot 使用 Python 标准库 `secrets` 生成；不需要额外安装 JWT/token 包。`passlib`/`bcrypt` 用于校验 API User Secret，不是 Token 编码依赖。
- Token 绑定 WorldDepot API User。API User 必须有效且具有当前接口的访问资格；其 Project 范围继续由 WorldDepot 管理。
- API User 的 `api_secret` 使用 WorldDepot 的 passlib/bcrypt 校验。不要记录或提交真实 Key、Secret、Token；日志页面也不得显示凭据。
- Odoo 用户触发回传时不使用 Ginlong 入站 Token，而是使用管理员在 Ginlong API Settings 中配置的完整 Endpoint。

### 入站失败响应

API01/03/05/07 的成功及失败响应按 Ginlong 三字段格式返回：`returnStatus`、`exceptionInfo`、`operationTime`。API09 成功响应还包含 V3.2 库存查询数据；其错误响应仍使用统一错误结构。`exceptionInfo` 上限为 4000 字符，超长时使用前 3997 个字符加 `...`；API Log 保留完整错误和原始报文。

按当前项目技术规范：业务、字段和幂等拒绝使用 HTTP 200 且 `returnStatus=N`；Token 无效/过期为 401；API User 无访问资格为 403；限流拒绝为 429；未预期系统异常为 500。真实 Ginlong 环境兼容性属于联调事项。

## 4. 核心业务边界

### 4.1 Ginlong 项目业务约束：一步入库、一步出库

- 这是本 Ginlong 项目的强制业务流程，不代表所有 Odoo/WMS 项目都使用同一流程：一张入库订单只执行一张 Incoming Picking；一张出库订单只执行一张 Outgoing Picking。
- 只有 Picking 的实际完成/验证动作改变库存。API02、API06、API08 等回传或订单确认按钮不得创建第二张 Picking、额外库存移动或重复扣减。
- API02 的“收货确认并回传锦浪”按钮先将非取消入库订单业务状态设为 `arrive` 并记录业务日志，再发送 `receiptConfirmed=Y`。回传失败不撤销收货确认；重试只重新发送。它不创建 Picking，也不改变库存。
- API08 在唯一关联的 Outgoing Picking 为 Done 后确认订单离仓并发送 `shipmentConfirmed=Y`。此操作仅变更订单业务状态并回传，不再次扣减库存。

### 4.2 API01 预报到实际 Receipt

- API01 把客户预报保存在现有模型：`world.depot.inbound.order` → `world.depot.inbound.order.product`（托盘）→ `world.depot.inbound.order.products.pallet`（托盘产品明细）。
- `pallet_no` 保存客户托盘码，托盘产品行的 `serial_number` 保存完整原始 `productSN`；不拆分或改写 SN 字符串。
- 仅 `businessType == 保税_海外收货入库` 按 `snList` 规则处理。非此类型不处理、不校验、不保存 `snList`，但接口日志仍记录收到的原始请求。
- SN 管理产品：每个 SN 独立一行，数量为 1。非 SN 原材料若提供分托清单，`productSN=productCode`，每行数量可大于 1；同一产品可分布到多个托盘，托盘可混放产品。提供了分托数据的产品，其托盘数量汇总必须与 `details.quantity` 一致。
- API01 本身仅保存预报，不创建 Package、Lot、Picking 或库存。Create Receipt 从订单预报明细生成一张实际 Incoming Picking，并创建/复用对应 Package、Lot/SN 和 Move Line；Validate Receipt 后才增加库存。
- API04 只能读取已完成 Picking 的实际 move line，不得以 API01 预报补造实际入库数据。

### 4.3 产品与货主

- Ginlong 产品业务键是 `(owner, productCode)`，不同货主可以拥有相同 `productCode`。
- 一个 Ginlong `productCode` 对应一个共享 `product.template`；货主分别对应该模板下的 `product.product` 变体。不要通过 `default_code` 单字段在重复编码中任选产品。
- API07 是 Upsert，不要求 `action`：按货主编码查找/创建货主，按 `(owner, productCode)` 创建或更新变体。日志中 Add/Edit 由本次执行前是否存在有效变体决定。
- `productForm` 仅接受 `原材料`、`半成品`、`成品`。原材料对应 Odoo `tracking=none`；半成品/成品对应 `tracking=serial`。同一产品编码的模板共享属性冲突应拒绝且不部分修改。
- API03 要求货主和产品组合已经存在；不会自动创建产品或货主。

### 4.4 API04/06/10 的数据源

- **API04**：自动找到当前入库订单关联的 Done/Incoming Picking；每张 Picking 是独立事件。Payload 从实际 Move Line 读取产品、数量、Package 和 Lot/SN；操作时间来自 `stock.picking.date_done`，操作人来自 `stock.picking.ginlong_actual_inbound_operator_id.login`。
- **API06**：从当前出库订单关联的 Done/Outgoing Picking 及其 Move Line 读取实绩。操作人来自 `stock.picking.user_id.login`（Picking 负责人），操作时间使用 `stock.picking.date_done`。托盘数按实际 package 去重；重量按产品 `ginlong_weight` 和实际数量计算，已保存的手工覆盖按当前表单规则生效。API06 只发送回传，不改变库存。
- **API10**：从已保存并选择的 `world.depot` 实盘结果生成 Payload；不使用计划数据或 `stock.quant` 推算盘点结果，不创建库存移动。
- 非 SN 管理产品在 API04/06/10 等需要 `productSN` 的实际结果行中，按已批准规则使用 `productCode`；实际数量使用对应业务实绩数量，不创建虚假 Lot/SN。

### 4.5 API09 库存查询

- 请求字段是 Ginlong 编码 `owner` 和 `warehouse`。货主通过 `res.partner.ginlong_owner_code` 关联 `stock.quant.owner_id`；仓库通过 `stock.warehouse.ginlong_warehouse_code` 匹配，不能拿 Contact Name 或 Odoo 显示名称替代编码。
- 本项目现有仓库 KRWH 的 Ginlong 仓库编码为 `8013`；每个部署环境仍需检查仓库档案字段。
- `quantity` 表示实际物理库存，不扣预留量；相同 `productCode` 必须按货主隔离。接口只读，不分页、不调整库存、不产生持久化幂等记录。

## 5. 回传行为、重复确认与超时

- 五个回传接口使用 `POST`、JSON。Endpoint 由管理员按 API 分别配置完整 URL；项目提供的对接地址为测试环境 `http://43.114.12.229:7003/API/WMS_JSON/{objectid}`、正式环境 `http://43.114.12.229:7004/API/WMS_JSON/{objectid}`。使用前确认目标环境和 API Settings，不要把生产地址用于内测。
- 连接超时固定为 15 秒；读取响应超时按 API02/04/06/08/10 分别配置，默认 60 秒，修改后保存即生效。没有自动 HTTP 重试。
- 按响应 JSON 的 `returnStatus` 判定：`Y` 成功、`N` 明确失败；`exceptionInfo` 或 `operationTime` 缺失不改变该判定。响应不可解析或 `returnStatus` 缺失/非法时，结果为未知。
- 明确失败可直接再次发送。当前 Payload 已成功发送，或上次结果未知时，系统展示历史结果及风险提示；用户确认后才实际重新发送，取消则不发送。未知结果尤其要先向接收方核实是否已处理，避免重复业务处理。
- 并发控制按稳定业务事件协调，不因多个用户或浏览器标签页同时操作而重复发送。每次实际 HTTP 尝试追加 API Log；不覆盖旧 Event/Log。未发送 HTTP 不应记录为发送成功。

## 6. Settings、菜单与访问权限

- Endpoint、五个回传接口的读取超时、API01/03/05/07/09 的入站限流阈值在 Odoo **Settings → Ginlong APIs** 配置。
- API01/03/05/09 默认限流为 10 次/秒，API07 默认 100 次/秒；每个接口独立设置。配置不得小于 1。
- Ginlong 管理菜单位于 **WorldDepot → Ginlong APIs**，包含 API Settings 入口、Ginlong API 日志、幂等记录，以及入库、出库、盘点和产品记录查询入口。
- API 日志和幂等记录界面仅显示 Ginlong API01–API10；审计记录只读，不能从 UI/RPC 修改、删除或重置。日志可按 API、业务键、状态/错误码、时间查询并定位业务单据。
- 页面和日志不得展示 Token、API Secret 或其他认证凭据。只给需要处理订单/配置的角色相应权限；Settings 管理能力限管理员。

## 7. Python 依赖与快速安装

Ginlong 模块的额外依赖集中在 `mymodules/ginlong_apis/extra_requirements.txt`：

- `requests`：发送 API02/04/06/08/10 回传请求。Python `<3.11` 固定 `2.25.1`；Python `>=3.11` 固定 `2.31.0`，版本分界与仓库根目录 Odoo requirements 一致。
- `passlib==1.7.4`、`bcrypt==4.0.1`：WorldDepot API User Secret 的 bcrypt 校验依赖。版本与 `mymodules/worlddepot/requirements.txt` 对齐；不要单独升级其中一个包。

在与 Odoo 服务相同的 Python 环境安装：

```bash
python -m pip install -r mymodules/ginlong_apis/extra_requirements.txt
```

当前开发虚拟环境为 Python 3.11.9，已验证 `requests==2.31.0`、`passlib==1.7.4`、`bcrypt==4.0.1` 可导入，且 passlib/bcrypt 哈希校验成功。生产仍须使用 Odoo 实际运行的解释器安装；不要用系统 Python 替代 Odoo 虚拟环境。

确认 `mymodules` 位于 Odoo `addons_path`，并先安装/升级模块依赖 `worlddepot`。模块安装、升级、服务重启和回滚步骤见[独立部署手册](DEPLOYMENT.md)。

Python 代码变更需重新加载 Odoo 进程；新增/修改字段、视图、ACL、静态数据或 manifest 加载项时需模块升级。不要在正式环境运行自动化测试或开发数据脚本。

## 8. 自动化测试

当前模块测试文件为 `mymodules/ginlong_apis/tests/test_ginlong_api.py`。使用隔离测试数据库、Mock 外部 HTTP，不调用真实 Ginlong。可按项目运行环境执行：

```bash
<odoo-python> odoo-bin -c <odoo.conf> -d <test-database> -u ginlong_apis --test-enable --stop-after-init --log-level=test
```

确保 `-d` 指向专用测试数据库。新增测试应通过真实 Odoo HTTP route 或业务按钮入口验证行为，断言响应、ORM 持久化、库存副作用、API Event/API Log 及发送次数；不能只检查文件、函数签名或视图结构。测试结果要区分 PASS、FAIL、BLOCKED、NOT RUN。

开发时优先按变更范围运行定向测试，再按需要运行模块回归；业务契约变更必须同步更新当前 SRS/TDD 和相应接口说明/用户手册。不要把内部 Mock 结果写成真实 Ginlong 联调结果。

## 9. 建议的开发流程

1. 阅读本 README、当前批准 SRS/TDD，以及对应 API Guide/User Manual。
2. 确认需求属于 Ginlong 协议适配，还是 `worlddepot` / `stock` 业务事实；优先复用现有权威模型。
3. 先为字段和校验更新 `data/field_rules.json`、错误更新 `data/error_codes.json`、幂等策略更新 `data/idempotency_rules.json`；不要在 Handler 另写重复字段清单。
4. 入站处理放在 route→认证/限流/字段校验/幂等→`services.py` 的既有路径中；出站处理从持久化业务记录生成 Payload，经共享回传方法、响应解析、幂等协调和现有日志处理。
5. 保持 Ginlong 响应裁剪、现有错误码、安全日志、事务边界及项目隔离。不要在业务 Handler 中硬编码通用错误消息或直接拼接 HTTP 发送流程。
6. 运行定向 Odoo 行为测试；验证失败/重试、重复请求、日志和必要副作用；按改动影响运行回归。
7. 检查文档和测试证据；部署前核对 Endpoint、warehouse code、API User/project 权限、依赖版本、模块升级和服务加载版本。

## 10. 当前有效设计文档

- 需求基线：[Ginlong API SRS v2.8](../../docs/requirement/SRS_ginlong_apis-v2.8.md)
- 技术设计：[Ginlong API TDD v3.1](../../docs/ginlong_apis/TDD-v3.1.md)
- 对外接口文档索引：[API Reference README](../../docs/ginlong_apis/api_reference/README.md)
- 业务用户手册索引：[User Manual README](../../docs/ginlong_apis/user_manual/README.md)
- 项目认知：[PROJECT_COGNITION.md](../../docs/context/cognition/PROJECT_COGNITION.md)
- 生产发布、备份、升级及回滚：[DEPLOYMENT.md](DEPLOYMENT.md)

SRS/TDD 内保留早期版本历史。使用文档时以当前版本明确列出的现行设计和已批准变更为准；如代码、协议、文档之间发现差异，先记录具体接口和证据，再确认处理范围，不要自行恢复旧方案。
