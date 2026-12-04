# ATR-WPI-CC-02：只读库存与订单查询

| 项目 | 内容 |
|---|---|
| 工作包 | WPI-CC-02 — WH01、WH02、WH04 |
| 状态 | **Implemented — 提交验收** |
| 日期 | 2026-12-04 |
| 模块 | `wd_warehouse_partner_integration 18.0.1.0.5` |
| 验收数据库 | `odoo18ce_wpi_cc01_clean_20261204_0844` |
| 开发数据库 | `odoo18ce_api` |
| 冻结依据 | WPI SRS v1.0.0、TDD v1.0、Warehouse Partner API Contract v1.0、Implementation Plan v1.0、[WPI-CC-02 Frozen](../warehouse_partner_integration/WPI-CC-02.md) |
| 实施交接 | [IHR-WPI-CC-02](./IHR-WPI-CC-02.md) |

## 1. 结果摘要

在独立 WPI addon 中完成 WH01 Inventory List、WH02 Single Inventory、WH04 Single Order 的 Core Pipeline 只读处理。全部业务 ORM 使用 API User 配置的 Execution User 环境；没有增加持久模型、通用组件或重复授权关系，没有修改冻结 SRS/TDD/API Contract/Implementation Plan，也没有触碰 WH03、WH05–WH08。

WH01/WH02 复用 `wd.order.api.service._query_physical_inventory()`，继续以实际 `stock.quant.quantity` 和 Owner + Warehouse 口径读取。WH01 增加固定过滤项、契约排序和签名 Keyset Cursor；WH02 将省略的 Lot/Package 按精确 null 维度匹配。WH04 按四类订单模型读取，并由 WPI 普通 Python 序列化服务输出订单快照；同一 `serialize_order()` 可供后续 WH03 复用。

## 2. 自动化及组件集成测试

### 2.1 WPI 自动化与真实 HTTP 集成

命令：

```sh
./venv/bin/python odoo-bin -c odoo.conf \
  -d odoo18ce_wpi_cc01_clean_20261204_0844 \
  -u wd_warehouse_partner_integration \
  --test-enable --test-tags /wd_warehouse_partner_integration \
  --stop-after-init --http-port=0 --gevent-port=0 --workers=0 \
  --logfile=/tmp/wpi_cc02_queries_final.log \
  --log-level=info --log-handler=odoo.tests:INFO
```

**结果：16 项测试，0 failed，0 error。** Odoo 日志汇总为 `0 failed, 0 error(s) of 16 tests`；WPI suite stats 为 18 tests。实际 HTTP 覆盖：

- WH01 对三条固定 Lot 库存以 `page_size=1` 连续读完三页，断言返回排序、键不重复、无遗漏及总量正确；另以原生出库单建立预留，确认响应保留物理 `quantity`、不扣 `reserved_quantity`。同时验证产品/库位/Lot/Package 过滤、游标被篡改拒绝及查询条件绑定。
- WH02 对真实原生入库后的多 Lot/Package Quant 逐一精确匹配，验证省略维度只匹配 null，其他组合返回成功 `item:null`。
- WH04 分别读取 inbound、outbound、transfer、stocktake；验证 Project/Owner/Warehouse、订单计划行、已有 Operation、原生 Move Line 实际详情及跨 Project 对象隐藏。
- 查询前后核对订单、Operation、Quant、Stock Move、Move Line、Webhook Event 与 Delivery 数量未变化；Execution User 缺少 Order ACL 时真实 WH04 请求返回 Core `AUTH02`。
- Customer/Partner 身份边界、Scope 撤销即时生效、Customer 多 Project Scope 拒绝及其余未实现 Endpoint 明确错误响应的既有 WPI 验证仍通过。

日志：`/tmp/wpi_cc02_queries_final.log`。

### 2.2 Customer 兼容性定向回归

命令：

```sh
./venv/bin/python odoo-bin -c odoo.conf \
  -d odoo18ce_wpi_cc01_clean_20261204_0844 \
  -u wd_warehouse_partner_integration,wd_order_management \
  --test-enable \
  --test-tags /wd_order_management:TestStandardInboundApis.test_six_standard_endpoints_execute_through_http_and_execution_user \
  --stop-after-init --http-port=0 --gevent-port=0 --workers=0 \
  --logfile=/tmp/wpi_cc02_customer_in06_targeted.log \
  --log-level=info --log-handler=odoo.tests:INFO
```

**结果：1 项定向测试，0 failed，0 error。** 该测试经真实 HTTP 调用 Customer IN01–IN06，并实际核验 IN06 复用库存查询服务时的库存数量、重复读取及预留量口径。未重跑完整 Order Management、Core 或 94 项历史测试。

### 2.3 静态与配置检查

- `py_compile`：WPI Controller、只读 Service 和测试模块通过。
- WPI Provider `field_rules.json` 与 `idempotency_rules.json` 均可解析；规则由现有 Core Loader 校验。
- `git diff --check` 通过。

## 3. 安装升级与运行状态

- 隔离验收库运行上述 `-u wd_warehouse_partner_integration` 测试命令，完成 addon 升级和真实路由验证。
- `odoo18ce_api` 通过 Odoo CLI 升级；日志为 `/tmp/wpi_cc02_upgrade_odoo18ce_api.log`。没有重置用户凭据。
- Odoo ORM 核实两个配置来源均可读取 WH01、WH02、WH04 的字段规则和 `repeatable` Inbound 幂等规则。`odoo18ce_api` 上八个 WH Endpoint 均 `protocol_available=True`，模块 `installed_version=18.0.1.0.5`。
- 本地 8099 原有服务保持运行；`GET /web/login` 返回 HTTP 200。
- 已尝试运行中 8099 的 XML-RPC `button_immediate_upgrade`；当前本地应用用户认证失败，未发生升级调用。随后使用 Odoo CLI 完成升级，并通过 CLI 日志和 Odoo ORM 复核版本。

## 4. 数据语义及限制

- WH04 不把 `wd.order.operation.user_id` 映射成外部 `operator_code`；现有 Operation 没有外部人员编码时响应 `operator_code: null`。有原生 Picking 的节点从 Move Line 读取实际商品、数量、Lot、Package 与 Location；现有节点没有保存实际明细的，返回空 `details`，不拿订单计划行补造实际值。
- 现有 Stocktake Line 保存实盘量，没有独立计划数量；WH04 的盘点计划行将 `planned_quantity` 置为 `null`，实盘值只在完成盘点 Operation 的实际详情中表达。
- WH01 游标由 Core 查询身份、Project、过滤条件、页大小及末条稳定排序键签名；没有新增数据库存储。用户若更换 Odoo `admin_passwd`，此前游标签名会失效，客户端重新请求第一页即可。Frozen Contract 未为 WH01 定义游标保留期或恢复流程，本次不新增期限规则。

## 5. 未执行范围

- 未实现 WH03 Order List/增量同步；WH03 仍走明确 `NOT_IMPLEMENTED` 响应。
- 未实现 WH05–WH08 Fact、订单状态写入、Picking、库存变更、Event 或 Delivery。
- 未执行完整 HVR，不启动 WPI-CC-03 至 CC-07，不发布 Developer Portal。
- 此报告提交验收后，CC-02 仍待业务评审确认并关闭。
