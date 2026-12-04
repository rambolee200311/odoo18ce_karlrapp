# IHR-WD-CC-07：六个标准入站 API

| 项目 | 内容 |
|---|---|
| 工作包 | CC-07 — Standard Inbound APIs |
| 状态 | Closed |
| 日期 | 2026-12-03 |
| 模块 | `wd_order_management 18.0.1.0.5`、`wd_api_integration_core 18.0.1.0.15` |
| 数据库 | `odoo18ce_api`（本地开发/测试数据库） |
| 冻结依据 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |

## 实施内容

1. 新增六个 POST 路由：IN01 入库订单、IN02 出库订单、IN03 移库订单、IN04 盘点订单、IN05 产品 Upsert、IN06 实际物理库存查询。
2. Controller 仅完成 Bearer Header、HTTP JSON、请求关联和响应适配；认证、Endpoint/Project Scope、限流、Required/Type、幂等（IN06 除外）、Error 和 API Log 均复用 Core Pipeline。
3. 新增无持久化 Abstract Service，将业务请求通过 Execution User Environment 映射到既有 `wd.order.*`、`wd.master.owner.product` 及原生 Odoo Stock ORM。未新建持久化业务模型。
4. IN01–IN04 支持 create/update/cancel；只保存业务订单，不由 API 请求确认订单、创建 Picking 或改变库存。修改/取消由现有订单服务检查状态及已发生作业，不能通过接口覆盖真实作业事实。
5. IN05 以 `(owner_code, product_code)` 对应货主产品映射执行 Upsert；已有映射更新原有产品/映射，不重复建档。产品请求不要求 warehouse_code，使用授权项目关联的仓库上下文；产品模板、变体和映射创建均在 Core 的幂等业务事务内执行。
6. IN06 只读 `stock.quant.quantity`，限定授权 Project 对应的 Company、Owner、Warehouse 内部库位及有效 Owner Product 映射；不减 reservation，不创建持久化幂等记录。
7. 对 create/update 的条件必填 `details` 和创建收发类别在业务 ORM 前转换成 Core `REQ01`；模型/主数据/生命周期拒绝转换为 Core `BUS01`。任何业务写入失败都随当前幂等事务回滚。
8. 将 IN01–IN06 Registry、字段规则及幂等规则配置归属 `wd_order_management/config/api_core/`；IN06 配置为 `repeatable`。Core 仅提供通用 JSON 配置发现、校验、合并和 Registry 同步入口，不包含 IN 业务配置或业务判断。
9. 新增真实 Odoo HTTP 行为测试，覆盖六个 Endpoint、执行用户审计身份、重复请求、订单修改/取消、Upsert 新增/更新、错误输入不留订单、真实 Incoming Picking 后的物理数量查询、存在 reservation 时仍返回物理数量以及 IN06 不写幂等记录。

## 文件

- `mymodules/wd_order_management/controllers/__init__.py`
- `mymodules/wd_order_management/controllers/standard_api.py`
- `mymodules/wd_order_management/models/standard_api_service.py`
- `mymodules/wd_order_management/tests/test_standard_inbound_api.py`
- `mymodules/wd_order_management/tests/__init__.py`
- `mymodules/wd_order_management/__init__.py`
- `mymodules/wd_order_management/__manifest__.py`
- `mymodules/wd_api_integration_core/__manifest__.py`
- `mymodules/wd_api_integration_core/config/registry.json`
- `mymodules/wd_api_integration_core/config/field_rules.json`
- `mymodules/wd_api_integration_core/config/idempotency_rules.json`
- `mymodules/wd_order_management/config/api_core/registry.json`
- `mymodules/wd_order_management/config/api_core/field_rules.json`
- `mymodules/wd_order_management/config/api_core/idempotency_rules.json`
- `mymodules/wd_api_integration_core/models/api_configuration.py`（通用 provider 配置发现/合并）
- `mymodules/wd_api_integration_core/migrations/18.0.1.0.14/`
- `mymodules/wd_api_integration_core/migrations/18.0.1.0.15/`
- `mymodules/wd_order_management/migrations/`
- `docs/wd_api_platform/CC-07_Standard_Inbound_APIs.md`
- `docs/implementation/ATR-WD-CC-07.md`
- `docs/implementation/IHR-WD-CC-07.md`
- `docs/wd_api_integration_core/PROJECT_CONTEXT.md`

## 结果与边界

CC-07 的行为测试、配置归属以及受影响 Core/OM 集成测试通过；IN02、IN03、IN04 的 HTTP create/update/cancel 行为已有逐项断言，详见 [ATR-WD-CC-07](./ATR-WD-CC-07.md)。本地 8099 已升级并加载上述版本。项目负责人已批准 CC-07 关闭。CC-08 已开始实施；完整业务主链和浏览器 HVR 留给 CC-09。未对真实外部系统做联调；字段级标准 JSON 契约不代表客户专属 Adapter。
