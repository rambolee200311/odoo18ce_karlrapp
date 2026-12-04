# ATR-WPI-CC-01：基础模块、身份与 Scope

## 文档信息

| 项目 | 内容 |
|---|---|
| 项目 | Warehouse Partner Integration |
| CC | WPI-CC-01 |
| 基线 | SRS v1.0.0、TDD v1.0、Warehouse Partner API Contract v1.0、Implementation Plan v1.0（均 Frozen） |
| CC 状态 | **Closed — 原验收要求满足** |
| 模块 | `wd_warehouse_partner_integration 18.0.1.0.4` |
| 验收日期 | 2026-12-04 |
| 完整 HVR | 未执行 |
| 实施交接 | [IHR-WPI-CC-01](./IHR-WPI-CC-01.md) |

## 1. 实施范围与结果

CC-01 已建立独立 WPI addon，依赖 `wd_api_integration_core`、`wd_master_data`、`wd_order_management` 和 `stock`。没有修改 Core、Master Data 或 Order Management 代码，也未实现 WH01–WH08 的业务查询、订单处理、Fact、库存记账、Event 或 Webhook Delivery。

WPI 继承扩展 `wd.api.core.api.user`，增加可空 `business_type`：`customer`、`warehouse_partner` 或空值。空值保留 API Core 通用用途。Addon 首次安装时，只将已分配 IN01–IN06 的既有未分类用户归类为 Customer；迁移不改写 API Key、Secret 摘要、Token、Endpoint、Scope、Execution User 或启用状态。安装迁移已在现有 `odoo18ce_api` 数据库运行。

WPI 通过 Core Token Service 增加身份边界：WH01–WH08 只接受 `warehouse_partner`；`warehouse_partner` 不能调用 IN01–IN06；`customer` 不能调用 WH01–WH08。未分类通用用户的既有 Customer Endpoint 行为保持可用；不属于 IN/WH 的通用 Endpoint 不受 WPI 角色检查限制。Endpoint 授权和 Project Scope 仍由 Core `endpoint_ids` 与 `scope_ids` 控制，没有新增授权关系模型。

WPI 在 addon 自有 `config/api_core/registry.json` 注册了八个冻结路径、HTTP Method 和 `project` Scope Endpoint。成功通过身份、Endpoint 与 Scope 授权后，八个路由均明确返回 HTTP 501 `NOT_IMPLEMENTED`，并记为 Core API Log error；不会返回伪造成功、订单/库存数据或写业务记录。WPI Registry 不增加 Event Type，不新增合作仓 Webhook 路由、Subscription 或 Delivery。已有 HTTP Mock 接收端由后续 Customer Webhook 闭环测试使用，本 CC 不新增合作仓 Webhook。

## 2. 安装及模块版本核验

| 数据库 | 安装结果 | 核验 |
|---|---|---|
| `odoo18ce_api` | 当前 WPI `18.0.1.0.4` 已安装（主体验收时为 `.3`）；Core `18.0.1.0.15`、Master Data `18.0.1.0.4`、Order Management `18.0.1.0.5` 保持原版本 | Odoo ORM 确认 8 个 WH Endpoint 均存在且 `protocol_available=True`；WPI Event Type 数为 0 |
| `odoo18ce_wpi_cc01_clean_20261204_0844` | 当前 WPI `18.0.1.0.4` 已安装（主体验收时为 `.3`） | 隔离验收库用于 WPI/Core/Customer 定向测试；没有运行完整 HVR |
| 本地 Odoo 8099 | 用户服务已占用端口；`/web/login` 返回 HTTP 200，未认证的 WH01 请求返回 HTTP 401 / `AUTH01` | 确认正在运行的服务加载了 WPI 路由；未停止或重启既有服务 |

现有开发库此前存在订单和库存历史数据。首轮在该库运行依赖全量 Customer 测试时，两个既有 Order Management 测试的全库数量断言分别受到历史库存/Delivery 记录影响（实测 5 对期望 4、12 对期望 6）；未修改这些业务模块。随后在干净隔离库完成 Customer 回归并通过。WPI 测试夹具发现的问题已修正后纳入最终通过结果。

## 3. 自动化与组件集成测试

### 3.1 WPI 与 Customer/Order Management

最终执行命令：

```sh
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wpi_cc01_clean_20261204_0844 \
  -u wd_warehouse_partner_integration,wd_order_management \
  --test-enable \
  --test-tags /wd_warehouse_partner_integration,/wd_order_management \
  --stop-after-init --http-port=0 --gevent-port=0 --workers=0 \
  --logfile=/tmp/wpi_cc01_final_v103_acceptance.log \
  --log-level=info --log-handler=odoo.tests:INFO
```

| 套件 | 测试数 | 结果 | 证据 |
|---|---:|---|---|
| WPI 基础与真实 HTTP Endpoint | 9 | **PASS；0 failed，0 error** | `/tmp/wpi_cc01_final_v103_acceptance.log` |
| Order Management / Customer API / 标准 Webhook 组件回归 | 18 | **PASS；0 failed，0 error** | 同上 |

WPI HTTP 测试真实调用 WH01–WH08：获授权 Partner 均收到 HTTP 501；缺失 Token 返回 `AUTH01`；Customer 调用 WH 和 Partner 调用 IN 返回 `AUTH02`；未授权 Project Scope 返回 `AUTH02`。同一个 Partner API User/Token 可以通过 Core Scope 调用第二个 Project。测试断言八个 Endpoint 的路径、Method、Scope 元数据，授权成功响应不含 `data`，并且订单、Picking、Quant 和 Webhook Event 数量未变化。测试还验证 Customer IN Endpoint 授权、通用 `WEBHOOK_DELIVERY` Endpoint 行为、空业务类型、非法类型拒绝，以及旧 Customer 迁移前后的认证授权字段一致。

### 3.2 API Core 回归

执行命令：

```sh
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wpi_cc01_clean_20261204_0844 \
  -u wd_api_integration_core --test-enable \
  --test-tags /wd_api_integration_core \
  --stop-after-init --http-port=0 --gevent-port=0 --workers=0 \
  --logfile=/tmp/wpi_cc01_core_regression.log \
  --log-level=info --log-handler=odoo.tests:INFO
```

Core 模块统计 **67 项测试，0 failed、0 error**；Odoo 测试结果为 `0 failed, 0 error(s)`。Core Webhook 测试的本地 HTTP Mock 继续用于 Customer Webhook 能力验证；未连接真实外部系统。

### 3.3 Customer API User 升级兼容性

升级前通过 Odoo ORM 对两个现存 Customer API User 保存不含凭据明文的指纹/配置快照；升级后逐项对比，结果 **PASS**。两个用户均归类为 `customer`，API Key 和 Secret 摘要指纹、Token ID/摘要指纹、Endpoint ID/Code、Scope ID、Execution User ID 和 Active 状态全部一致。

## 4. Project 与订单数据只读检查

通过现有 `odoo18ce_api` 的 Odoo ORM 只读盘点，未修改业务数据：

| 检查项 | 记录数 | 异常 |
|---|---:|---:|
| Project | 3 | Owner 缺失 0；Warehouse 缺失 0；Project/Warehouse Company 不一致 0 |
| Inbound / Outbound / Transfer / Stocktake Order | 各 1 | 缺 Project 0；Project Warehouse 缺失 0；订单 Warehouse 与 Project Warehouse 不一致 0 |
| Active Project Scope | 2 | 无效 Project Key 0；重复 Key 0 |

## 5. 首轮测试失败记录及处置

- 共享开发库中的两项订单/Webhook 全库数量断言受既有业务数据影响；验收切换至隔离数据库后，完整 Order Management/Customer 测试通过，未改动其业务代码。
- WPI 首轮测试中修正了测试夹具断言、Event 模型名和 Odoo Selection 非法值的异常断言。最终 WPI 9 项测试通过。
- 全新依赖安装过程中 Core 的既有 Webhook 测试先于 WPI 安装后 Registry 同步运行，单次混合启动无法取得 Core Endpoint。WPI 首装后显式同步其 Provider Registry；之后单独运行 Core 回归，在持久 Registry 上 67 项通过。此执行顺序未要求修改 Core。
- 8099 已有服务监听，未另起或停止该进程。对本地 WPI 路由的真实 HTTP 验证通过（无 Token 返回 `AUTH01`）。尝试用 `odoo.conf` 中的配置密码登录 XML-RPC 应用用户失败；没有重置任何 Odoo 用户凭据。模块安装/升级由 Odoo CLI 完成，并以真实 `HttpCase`、ORM 快照和数据检查验证；`button_immediate_upgrade` XML-RPC 步骤未执行。

## 6. 未执行范围

- 未实现 WH01–WH08 业务查询/Fact 处理，授权成功仅返回 501。
- 未创建 WPI Fact/Journal/业务 Service、库存处理或 WPI Event。
- 未新增合作仓 Webhook 或面向合作仓的 Webhook Subscription/Delivery。
- 未执行完整业务 HVR，未启动 CC-02 至 CC-07，未发布 Developer Portal。

以上事项按冻结 CC 划分留待后续工作包。

## 7. 补充验证与关闭结论（2026-12-04）

本次按五项指定验收点复核既有证据，并只补跑缺口所需测试。没有重跑完整 94 项，没有执行 HVR。

| 验收点 | 现有/补充证据 | 结果 |
|---|---|---|
| Customer 多 Project Scope 配置拒绝 | WPI `test_customer_project_scope_is_single_but_partner_can_have_multiple` 尝试给 Customer 增加第二个 Project Scope，断言事务回滚且原单 Scope 不变；同一测试建立迁移前未分类的多 Scope Customer，确认迁移保留 Scope 关系但 IN01 认证以 `AUTH02` 拒绝。Partner 两个 Scope 仍可用 | **PASS** |
| Partner Scope 撤销后立即拒绝 | WPI `test_revoked_partner_project_scope_is_rejected_immediately` 真实调用 WH01；Scope active 变为 false 后紧接 HTTP 请求返回 403 / `AUTH02`；恢复后得到 CC-01 的 501 占位响应 | **PASS** |
| Execution User ACL / Record Rule | Core `test_required_execution_user_and_execution_identity_audit` 单项重跑：Execution User 身份、`env.su=False`、审计用户及无 ACL 时 AccessError；WPI `test_execution_user_acl_and_company_record_rule_are_applied`：Order User 具有读取 ACL，Order Management 公司 Record Rule 隐藏另一公司的 Inbound Order | **PASS** |
| Project / Owner / Warehouse 不一致拒绝 | WPI `test_project_owner_warehouse_mismatch_is_rejected_by_shared_order_service` 对共享服务传入 Owner 错配、Warehouse 错配和跨 Project 订单对象，分别断言拒绝。WPI CC-01 路由仍无业务 Handler，故此证据验证现有复用业务服务，不声称 WH API 已完成处理 | **PASS（复用服务）** |
| 测试数据初始化、清理、再初始化 | WPI `test_test_scope_data_can_be_initialized_cleaned_and_reinitialized` 实际创建 Scope/API User，删除并确认无残留，再初始化相同配置并再次清理；Master Data `test_standard_demo_data_and_mapping_initializer_are_repeatable` 单项重跑并检查标准产品映射重复初始化后数量不变 | **PASS** |

### 7.1 定向执行记录

| 环境/执行 | 命令范围 | 结果 | 日志 |
|---|---|---|---|
| 隔离库 `odoo18ce_wpi_cc01_clean_20261204_0844` | WPI addon 升级并运行 `/wd_warehouse_partner_integration` | 12 tests，0 failed、0 error；包含真实 HTTP Scope 撤销请求和全部新增断言 | `/tmp/wpi_cc01_targeted_recheck_final.log` |
| 同一隔离库 | 仅运行 Core `TestApiCoreIdentity.test_required_execution_user_and_execution_identity_audit` | 1 test，0 failed、0 error | `/tmp/wpi_cc01_core_acl_targeted.log` |
| 同一隔离库 | 仅运行 Master Data `TestWdMasterData.test_standard_demo_data_and_mapping_initializer_are_repeatable` | 1 test，0 failed、0 error | `/tmp/wpi_cc01_master_data_repeatability_targeted.log` |
| `odoo18ce_api` | CLI 升级 WPI addon 并用 Odoo ORM 读取 `latest_version` | 模块升级成功，ORM 返回 `18.0.1.0.4`；升级日志无 ERROR/CRITICAL/Traceback | `/tmp/wpi_cc01_api_upgrade_v104.log` |

复现命令（只选择以下 WPI/Core/Master Data 定向测试）：

```sh
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wpi_cc01_clean_20261204_0844 -u wd_warehouse_partner_integration --test-enable --test-tags /wd_warehouse_partner_integration --stop-after-init --http-port=0 --gevent-port=0 --workers=0 --logfile=/tmp/wpi_cc01_targeted_recheck_final.log --log-level=info --log-handler=odoo.tests:INFO
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wpi_cc01_clean_20261204_0844 -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core:TestApiCoreIdentity.test_required_execution_user_and_execution_identity_audit --stop-after-init --http-port=0 --gevent-port=0 --workers=0 --logfile=/tmp/wpi_cc01_core_acl_targeted.log --log-level=info --log-handler=odoo.tests:INFO
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wpi_cc01_clean_20261204_0844 -u wd_master_data --test-enable --test-tags /wd_master_data:TestWdMasterData.test_standard_demo_data_and_mapping_initializer_are_repeatable --stop-after-init --http-port=0 --gevent-port=0 --workers=0 --logfile=/tmp/wpi_cc01_master_data_repeatability_targeted.log --log-level=info --log-handler=odoo.tests:INFO
./venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_warehouse_partner_integration --stop-after-init --http-port=0 --gevent-port=0 --workers=0 --logfile=/tmp/wpi_cc01_api_upgrade_v104.log --log-level=info
```

既有证据继续有效：CC-01 前序验收的 Customer/Order Management 18 项组件回归和 Core 67 项回归均通过；两个既有 Customer API User 的凭据摘要、Token、Endpoint、Scope、Execution User 及 Active 快照一致。以上既有证据未重跑。测试 Odoo 进程以随机 HTTP 端口运行并正常关闭；用户现有 8099 服务仍返回 `/web/login` HTTP 200，未停止或重启。XML-RPC 应用用户登录仍不可用，因此模块升级通过 CLI 执行，未重置凭据。

### 7.2 关闭结论

五项指定检查均 PASS，原 CC-01 冻结范围内安装、身份/Endpoint/Scope、升级兼容、测试数据可重复、ACL/Record Rule、组件集成与 Customer 兼容要求均有行为证据。没有待处理的 CC-01 验收缺口。完整 HVR 仍为 NOT RUN，并按冻结计划留给 WPI-CC-07；这不阻止 CC-01 关闭。

**WPI-CC-01：Closed。**
