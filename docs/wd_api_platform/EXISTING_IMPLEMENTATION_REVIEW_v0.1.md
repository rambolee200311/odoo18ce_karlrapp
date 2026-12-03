# Existing Implementation Review v0.1

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | Review Complete（静态代码与现有测试资产审查） |
| 日期 | 2026-12-03 |
| 适用基线 | [PROJECT_CONSTITUTION_v1.1.md](../wd_api_integration_core/PROJECT_CONSTITUTION_v1.1.md)（Frozen） |
| 后续输入 | [IMPLEMENTATION_PLAN_v1.0.md](./IMPLEMENTATION_PLAN_v1.0.md)（Frozen）、[Standard API & Webhook Contract v0.1 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.1_Draft.md) |
| 范围 | 旧模块中的 Ginlong API 通用能力、回传机制、WorldDepot 订单/库存及其现有测试资产 |

## 1. 审查结论

旧代码中有可借鉴的认证、校验、错误格式、日志、限流、幂等、回传确认、订单映射及库存分配实践，也有对应的 Odoo 测试用例。当前实现不能直接作为三个新模块的运行时代码：`ginlong_apis` 的 manifest 依赖 `worlddepot`；其 Controller、服务、幂等模型、日志和限流模型多处直接引用 `world.depot.*` 模型；WorldDepot 本身又依赖项目、产品档案及计费等定制模块。

因此，复用策略为：迁移经过确认的算法、字段校验/错误处理思路、测试场景及业务流程经验；按新模块模型、事务边界、授权上下文和标准契约重新实现。不得直接 import 旧模块，亦不得以旧数据库记录或旧模块依赖闭包替代新模块独立安装验证。

本审查是静态源代码与现有测试资产盘点，不是新平台行为验证。本轮未运行自动化测试、模块安装或数据库操作；文中“已有测试”仅指仓库中存在相应测试定义，不代表本轮执行通过。

## 2. 现有实现证据

### 2.1 API 集成组件

| 能力 | 当前实现与证据 | 评估及分类 |
|---|---|---|
| API User / Token | [my_api_user.py](../../mymodules/worlddepot/models/my_api_user.py) 定义 `world.depot.api.user`、`world.depot.api.token`，有 bcrypt secret hash、Token expiry；[validator_token.py](../../mymodules/worlddepot/controllers/validator_token.py) 从 Authorization Header 验证 Token、更新 Odoo 用户环境并查找 API User。 | **解耦改进。** Secret hash、Token 生命周期、外部 API 身份与后台用户分离等模式可参考；模型及查找逻辑须新建，移除旧项目关系，并按宪章定义 Endpoint 权限和 scope。当前鉴权装饰器只证明旧 Ginlong 路径，不证明新 Core 授权契约已完成。 |
| API Log | [api_logs.py](../../mymodules/worlddepot/controllers/api_logs.py) 提供请求包装及独立 Cursor 记录；[api_log.py](../../mymodules/ginlong_apis/models/api_log.py) 继承 `world.depot.api.log` 并增加 Ginlong API、业务键、错误与源单据关联。 | **解耦改进。** 独立审计事务、凭据遮蔽、来源追踪可以作为设计输入；日志模型、装饰器和字段必须归入 Core 自有模型，不依赖旧 API Log。需要在 Standard Contract/CC 明确业务事务失败时审计日志边界。 |
| Error / Required / Type | [errors.py](../../mymodules/ginlong_apis/errors.py)、[required_validator.py](../../mymodules/ginlong_apis/validators/required_validator.py)、[type_validator.py](../../mymodules/ginlong_apis/validators/type_validator.py)、[field_rules.json](../../mymodules/ginlong_apis/data/field_rules.json)、[error_codes.json](../../mymodules/ginlong_apis/data/error_codes.json) 已分离错误目录及字段规则，并提供嵌套路径、字段错误汇总和安全消息处理。 | **可提取后泛化。** 校验遍历、错误对象/目录加载、字段路径诊断可提取；Ginlong API 编号、V3.2 字段、中文客户错误码及响应 4000 长度策略不进入标准 Core 默认契约，应由标准配置/Adapter 提供。 |
| Rate Limiter | [rate_limiter.py](../../mymodules/ginlong_apis/rate_limiter.py) 使用数据库窗口计数、唯一键和独立 Cursor 处理并发；[api_control.py](../../mymodules/ginlong_apis/models/api_control.py) 的计数记录外键指向 `world.depot.api.user`。限额配置按 Ginlong API 编号设置。 | **解耦改进。** 固定窗口、原子计数和并发测试思路可参考；记录模型、用户身份、配置注册及响应格式需标准化。独立事务与提交策略必须按新 Core 事务约定重新设计，不能照搬实现。 |
| Idempotency | [idempotency.py](../../mymodules/ginlong_apis/idempotency.py) 包含规范化 Fingerprint、入站生命周期、出站事件识别、并发协调、结果状态及历史日志兼容；[api_control.py](../../mymodules/ginlong_apis/models/api_control.py) 的记录含 Ginlong 字段，并引用旧 API Log。 | **解耦改进。** Canonical payload、稳定事件身份、成功/失败/UNKNOWN、一次性确认消费和并发验证场景可提取；存储模型、业务键配置与业务生命周期必须改为通用事件契约，不可绑定 Ginlong 或旧日志。新 Core Outbox 的原子性需按冻结宪章新建验证，现有回调幂等不能代替。 |
| Inbound HTTP Pipeline | [ginlong_controller.py](../../mymodules/ginlong_apis/controllers/ginlong_controller.py) 展示真实 HTTP 路由、认证、限流、字段校验、幂等和业务 Handler 的组织方式；其认证及日志装饰器从 `worlddepot` 导入。 | **可提取流程设计，必须重接。** 请求解析、校验顺序、错误映射及真实入口测试思路可借鉴；Controller 基类、认证、日志和 Handler 均需依赖新 Core API。 |
| Outbound Pipeline / Confirmation | [ginlong_callbacks.py](../../mymodules/ginlong_apis/models/ginlong_callbacks.py) 实现 API02/04/06/08/10 的 Payload 构造、HTTP 发送、响应分类、API Log 和重复回传确认；对应按钮通过继承旧订单/盘点/Picking 模型增加。 | **部分提取、协议适配分离。** 通用的 Payload fingerprint、确认/取消、明确失败与 UNKNOWN 分类、重发审计可作 Core Pipeline 设计输入；每个 Ginlong Payload、事件触发规则和订单字段读取留在 Adapter。当前同步回调代码不是符合冻结 Outbox 原子事务约定的通用 Webhook 实现，Outbox/投递调度属于新增开发。 |
| Registry / Webhook | [ginlong_apis/__manifest__.py](../../mymodules/ginlong_apis/__manifest__.py) 只有 Ginlong 设置/回调视图和配置；实现以五个 Ginlong Endpoint 与五类回调为中心。 | **新增开发。** 通用 Endpoint Registry、Event Type Registry、Subscription、scope 配置、标准事件注册、事务性 Outbox、投递管理与 Core Dashboard 尚需按宪章实现；当前 Ginlong 设置不可视为通用 Registry。 |

### 2.2 Master Data 与 WMS 业务

| 能力 | 当前实现与证据 | 评估及分类 |
|---|---|---|
| 主数据扩展 | [my_partner.py](../../mymodules/worlddepot/models/my_partner.py)、[my_location.py](../../mymodules/worlddepot/models/my_location.py)、[wd_product_profile](../../mymodules/wd_product_profile/__manifest__.py)、[wd_project_profile](../../mymodules/wd_project_profile/__manifest__.py) 对 Odoo 原生 Partner、Stock Location、Product 和 Project 增加业务字段/界面。 | **可参考，筛选后重建。** 原生模型扩展是主数据模块的优先方向；仅保留符合宪章的公司/客户/货主/项目/仓库/产品/路线等共性字段。项目专属 CMR、ADR、计费、客户限制及固定仓位生成脚本不自动纳入新 Master Data。两个 `wd_*_profile` 仍是旧模块，不能成为新模块依赖。 |
| 模块依赖闭包 | [worlddepot/__manifest__.py](../../mymodules/worlddepot/__manifest__.py) 依赖 `wd_charge_pricing`、`wd_project_profile`、`wd_product_profile` 等；[ginlong_apis/__manifest__.py](../../mymodules/ginlong_apis/__manifest__.py) 依赖 `worlddepot`。 | **必须解除。** 新三个 manifest 只声明必要 Odoo 原生模块及宪章规定的单向依赖；不能沿用 WorldDepot 依赖闭包。 |
| 入库订单和 Receipt | [inbound_order.py](../../mymodules/worlddepot/models/inbound_order.py) 保存入库订单与托盘层级；[inbound_order_create_piking.py](../../mymodules/worlddepot/models/inbound_order_create_piking.py) 将订单数据转换为原生 Picking、Package、Lot 和 Move Line；Ginlong 测试中的 `test_api01_real_forecast_flows_to_one_receipt_and_api04` 验证预报传递链。 | **重建核心模型并提取规则。** 订单事实和实际收货须在新 WMS 模型中明确区分；Lot/SN、Package 和实际库存继续使用原生 `stock`。旧字段、费用计算、项目定制日期/容器规则按范围筛除。 |
| 出库订单与库存分配 | [outbound_order.py](../../mymodules/worlddepot/models/outbound_order.py) 含多个历史/旧版本 Picking 和可用量方法；[outbound_order_create_picking.py](../../mymodules/worlddepot/models/outbound_order_create_picking.py) 提供预检、指定 Lot/Package、FIFO 候选与 Picking 创建逻辑。 | **选择性提取并收敛。** 预检全部明细、现有预留扣除、指定 Package/Lot 不替代、一个真实 Outgoing Picking 等规则及测试可作设计依据。禁止复制多个 `_old*` 分支；确定新业务流程后仅重建一个清晰入口。 |
| 出库业务节点 | [outbound_order_status.py](../../mymodules/worlddepot/models/outbound_order_status.py) 同时包含普通业务状态、多个客户回传/物流流程及大量状态操作。 | **重建并裁剪。** 保留宪章定义的独立确认和留痕语义；客户同步、计费、CMR、旧 Route 及不属于本期的状态逻辑不直接纳入。明确哪些节点改变库存，避免把按钮或 Webhook 等同于额外 Picking。 |
| 移库、盘点 | [transfer_order.py](../../mymodules/worlddepot/models/transfer_order.py)、[transfer_order_create_picking.py](../../mymodules/worlddepot/models/transfer_order_create_picking.py)、[stocktake.py](../../mymodules/worlddepot/models/stocktake.py) 及 `tests/test_stocktake.py` 提供订单/结果记录和原生库存作业参考；测试明确盘点客户指令与实际结果应独立于库存调整。 | **业务模式可参考，模型需新建。** 移库采用原生内部 Transfer；盘点指令、实盘结果与库存调整必须按标准契约区分。不能因旧模型存在而将旧状态或字段直接提升为标准 API。 |
| 业务 UI 与项目授权 | WorldDepot 的订单 Views、`project_project` 扩展及 ACL/Record Rule 提供后台菜单、操作权限和项目访问控制实践。 | **重建。** 按 Master Data、Core、Order Management 分别建立独立菜单、XML ID、ACL/Record Rule。Core 用标准授权标识做身份/Endpoint/scope 匹配；WMS 在实际业务对象上校验对象与授权范围的关系。 |

## 3. 可作为提取输入的材料

1. **Core 校验与错误处理：** 校验字段遍历、嵌套路径、JSON 配置读取、错误码/消息分离、公开消息与诊断日志分离的实现思路；新平台配置不得包含 Ginlong API 专属字段表或错误策略。
2. **身份与 API 安全：** API User 与 Odoo 后台用户分离、密钥 hash、Token 过期处理、Header 兼容处理及日志脱敏思路；新身份、Token 和 Endpoint ACL 独立实现并补齐宪章 scope 契约。
3. **限流与幂等：** 数据库共享窗口计数、原子唯一键、规范化请求指纹、稳定事件身份、并发等待/占位、失败/UNKNOWN 分类及真实并发测试场景。只提取经新架构验证兼容的算法，不复制旧模型关系和事务细节。
4. **回调 UX 与投递审计：** 重复成功/未知状态的确认、确认/取消审计、每次 HTTP 追加 Log、用户可读摘要。将通用状态/操作纳入 Core；具体按钮与业务事实触发仍由 Order Management/Adapter 决定。
5. **仓储业务：** 三层入库预测数据、从订单创建一个 Incoming Picking、以 Package/Lot/Move Line 表达实际结果、FIFO/预留-aware 出库预检、整托/拆托追溯以及盘点结果分离等规则与测试场景。
6. **行为测试设计：** 真实 HTTP 入口、ORM 持久化、事务回滚、库存前后量、请求次数、Mock 接收端、权限边界及连续业务主链断言。旧测试夹具及记录不可直接作为新数据库事实。

## 4. 新平台需要的解耦改进

- API Core 的模型、表、XML ID、配置键、ACL 与 API 服务全部使用新前缀和独立存储；移除对 `world.depot.api.user`、`world.depot.api.token`、`world.depot.api.log`、WorldDepot 订单及其他客户模型的 import、Many2one 和运行时查询。
- 将 Ginlong专属字段规则、错误码、API 编号、Endpoint、仓库/货主编码映射、业务键和 Payload 生成移出 Core，作为契约配置或客户 Adapter 的职责。
- Core scope 授权仅匹配 Core 自身配置中的标准范围标识；Master Data/WMS 不向 Core 暴露 ORM 模型查询。WMS Handler 需基于实际订单/产品等记录检查对象是否落入该范围。
- Rate Limiter、Idempotency、Log 与业务事务的提交/独立审计策略按新 Core 的事务边界重做，并验证多 Worker、并发和回滚行为；不可直接复制旧提交点。
- Ginlong 同步回调 HTTP 流程需被标准 Webhook Outbox 取代：业务事实、Event、待投递记录同事务持久化，提交后发送；UNKNOWN 不自动重发。保留人工确认/处置时，其动作由授权和审计控制。
- 从 WorldDepot 提取 WMS 业务时，删除计费、CMR、客户专属同步、旧客户报表、硬编码库位生成及历史多实现分支；具体纳入项以六个标准 API、六个标准事件和宪章为边界。
- 将散落在 legacy WMS/Ginlong 的产品、货主、项目、仓库扩展重新归属 Master Data；Order Management 只引用这些主数据并保存订单/执行事实。

## 5. 需要新增的实现

| 模块 | 新增范围 |
|---|---|
| `wd_master_data` | 独立模块骨架、原生 Partner/Project/Product/Stock 模型上的最小共性扩展、仓库/库位/货主/项目/产品关系、收发类别、库存作业类型/Route/Rule 管理 UI、ACL 与可重复主数据测试初始化。 |
| `wd_api_integration_core` | 独立 API User/凭据/Token、Endpoint Registry、Event Type Registry、Subscription、标准化授权范围、Error/Log/Required/Type、Idempotency、Rate Limiter、双向 Pipeline、事务性 Webhook Event/Outbox/Delivery、Unknown 管理和最小 Dashboard。 |
| `wd_order_management` | 独立订单及明细/作业模型、一次入库/一次出库/内部移库业务、作业确认/留痕及 UI、六类入站能力、六事件显式发布及订阅调用；实际库存使用 Odoo 原生 Stock，具体 API Schema 与 Payload 以 Standard Contract 为准。 |
| 集成测试资产 | 分模块的可重复初始化资料和最终组合初始化入口；独立 Master/Core 安装画像、三模块集成测试、真实 HTTP/Mock 和完整业务链行为证据。数据归属不得反向改变模块依赖。 |

## 6. 现有测试资产和限制

现有测试包含 Ginlong真实 HTTP/ORM、字段校验、API01→Receipt→API04、并发幂等、重复回传、多 Picking、API09 隔离、Outbound Picking 预检/FIFO/指定库存及盘点无库存副作用等用例。代表性文件包括：

- [test_ginlong_api.py](../../mymodules/ginlong_apis/tests/test_ginlong_api.py)：Ginlong API Controller、services、幂等、回传及 API09 集成测试；测试环境依赖 `worlddepot` 与现有 Ginlong 字段/夹具。
- [test_outbound_picking_allocation.py](../../mymodules/worlddepot/tests/test_outbound_picking_allocation.py)：FIFO、整托/拆托、预检原子性、既有预留、Lot/Package 指定和重复 SN 分配测试。
- [test_stocktake.py](../../mymodules/worlddepot/tests/test_stocktake.py)：客户盘点指令关联实盘结果且不直接产生库存操作的测试。
- [test_api_log_credentials.py](../../mymodules/worlddepot/tests/test_api_log_credentials.py)：日志凭据遮蔽与异常路径测试。

这些用例可作为新测试设计的需求线索和断言候选，不能原样运行在新模块或作为新平台 PASS 证据。新模块需要在没有任何旧客户定制模块的独立数据库中重新验证。**本次 Review 未执行上述测试。**

## 7. 审查收尾与后续实施输入

本次 Existing Implementation Review 的静态代码和现有测试资产盘点已完成；未遗留必须在进入标准契约前补做的代码审查项。审查未执行旧项目测试，也未将旧测试记录视作新平台通过证据。

1. 旧实现结论已按直接提取、解耦改进、新增开发和不纳入范围分类；在各 CC 中只提取经本项目行为验证兼容的模式，不移植旧模型关系或运行时依赖。
2. [Standard API & Webhook Contract v0.1 Draft](./STANDARD_API_WEBHOOK_CONTRACT_v0.1_Draft.md) 已作为跨模块公共边界输入，列明六个标准入站能力、六个事件、模块授权/事务边界和测试数据责任；字段级 Schema、业务状态及局部模型决策由对应 CC 确定。
3. 已按冻结工程路径直接进入 CC-01，未重复总体实施计划评审。CC-01 的独立模块、API User、Token、Endpoint/Event Registry、scope 和配置 UI 已实现并完成独立数据库行为验收，证据见 [CC-01_Core_Identity_Registry.md](./CC-01_Core_Identity_Registry.md)。
4. 新模块安装和行为必须在独立测试数据库证明；旧模块测试只能作为测试设计线索，不能替代新平台证据。CC-01 通过不代表后续 Core、Webhook 或 WMS 工作包完成。
