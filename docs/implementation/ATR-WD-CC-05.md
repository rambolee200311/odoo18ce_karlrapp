# ATR-WD-CC-05：`wd_master_data` 主数据管理

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed；ATR 评审通过 |
| 模块 | `wd_master_data` |
| 版本 | `18.0.1.0.4` |
| 隔离测试数据库 | `odoo18ce_wdmd_cc05_20261203_v8` |
| 运行集成数据库 | `odoo18ce_api` |
| 本地 Odoo | `http://127.0.0.1:8099` |
| 基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0（Frozen） |

## 1. 测试环境及执行命令

最终代码在全新隔离数据库中安装，仅包含 `wd_master_data` 及 Odoo 原生依赖。测试命令：

```text
venv/bin/python -m py_compile mymodules/wd_master_data/__init__.py mymodules/wd_master_data/models/*.py mymodules/wd_master_data/tests/*.py
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_wdmd_cc05_20261203_v8 -i wd_master_data --test-enable --test-tags /wd_master_data --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_master_data_cc05_final_v6.log --log-level=info
```

另对模块内所有 XML 使用 `lxml.etree.parse` 解析，并读取 `ir.model.access.csv` 校验表头及 4 条 ACL。静态检查通过。

最终 Odoo 日志：`/tmp/wd_master_data_cc05_final_v6.log`。日志摘要：`6 post-tests`，`wd_master_data: 8 tests`（包含 Odoo 测试统计项），最终结果为 `0 failed, 0 error(s) of 6 tests`。

## 2. 测试证据映射

测试文件：`mymodules/wd_master_data/tests/test_master_data.py`。测试通过真实 Odoo ORM 创建、更新、拒绝或查询记录，并断言保存状态与无副作用。

| 测试方法 | 行为及断言 | 结果 |
|---|---|---|
| `test_partner_codes_are_normalized_and_role_checked` | Owner/Customer 代码去除首尾空白；同角色重复代码和未启用角色的代码被拒绝；单记录及批量修改为重复代码被拒绝，原代码保持不变 | PASS |
| `test_owner_product_code_is_scoped_by_owner` | 两个货主可以使用同一外部产品代码并指向不同原生变体；同货主新增或编辑为重复代码被拒绝；非货主不能建立映射 | PASS |
| `test_project_relations_validate_roles_and_company` | 正确的客户、货主、仓库关系保存；客户/货主角色错误、同公司项目代码重复及跨公司仓库关系被拒绝；失败后无关系或代码写入 | PASS |
| `test_document_category_operation_direction` | Inbound 类别可关联 Incoming Operation Type；错误方向、跨公司作业类型、同方向重复代码新增和编辑均被拒绝 | PASS |
| `test_master_data_user_can_read_but_cannot_manage_owner_mapping` | Master Data User 可见主菜单并读取映射、看不到 Companies 菜单，但不能创建映射、写入客户/货主身份字段或项目主数据字段；Manager 可写入货主代码 | PASS |
| `test_standard_demo_data_and_mapping_initializer_are_repeatable` | 读取标准客户、Owner、项目、仓库及追踪等级；仓库实际配置为 one-step receipt/ship-only delivery；重复初始化 Owner Product 映射从 2 条仍为 2 条；WDMD 样例产品无库存、无 WDMD 来源 Picking | PASS |

## 3. 独立安装及数据核验

对隔离数据库 `odoo18ce_wdmd_cc05_20261203_v8` 使用 Odoo ORM 核实：

- 已安装模块 45 个，为 Odoo 原生依赖闭包及 `wd_master_data`。`wd_api_integration_core` 未安装，`wd_order_management` 不存在，`worlddepot`、`ginlong_apis` 未安装。
- `wd_master_data` 直接依赖仅为 `base, contacts, product, project, stock`。
- WDMD demo 数据：2 个客户、2 个货主、2 个项目、2 个仓库、4 个 Owner Product 映射、2 个收发类别；产品包含普通、Lot、Serial tracking。
- 两个示例仓库均为 `reception_steps=one_step`、`delivery_steps=ship_only`，并由 Odoo 原生生成 Incoming、Outgoing、Internal Operation Type、Route 和 Rule。
- 该全新 Odoo 测试库的原生依赖 demo 共带有 34 个 `stock.quant`、12 个 `stock.picking`、4 个 `stock.lot`。它们属于 Odoo 原生依赖 demo，不是 WDMD 初始化数据；WDMD 命名产品关联 quant 为 0、`origin` 为 WDMD 的 Picking 为 0，WDMD XML ID 指向库存执行记录的数量为 0。

本地集成数据库 `odoo18ce_api` 的演示数据由模块打包的同一 XML 数据加载器载入。再次加载前后，模块 XML ID 数量保持 118，Partner/Project/Warehouse/Product/Owner Product/Category 计数均保持不变；Owner Product 为 4 条、Document Category 为 2 条。运行数据库整体 `stock.quant`、`stock.picking`、`stock.lot`、`stock.quant.package` 均为 0。

## 4. 8099 运行服务验证

- 通过运行中的 Odoo 8099 XML-RPC 执行模块更新；最终重启进程以刷新 Python Manifest 缓存后，再执行模块升级。
- 新 ORM 会话确认 `ir.module.module.state=installed`、数据库安装版本 `latest_version=18.0.1.0.4`，与磁盘版本一致；`WD Master Data` 根菜单及仅 Settings 管理员可见的 Companies 菜单 active，4 个 Owner Product 和 2 个 Document Category 可读。
- `odoo18ce_api` 中 Core 继续保持 installed；`wd_order_management` 不存在；旧 `worlddepot`、`ginlong_apis` 均未安装。Master Data 依赖仍仅为原生 Odoo 模块。
- `/web/login` 返回 HTTP 200，8099 监听 PID `44419` 并保持运行。一次性 RPC 升级用户及其无业务引用的临时联系人已通过 ORM 清理，临时凭据文件已移除。
- 最终服务升级日志 `/tmp/wd_master_data_cc05_8099_final.log` 中模块加载成功，没有 ERROR、CRITICAL、Traceback、ParseError 或 AssertionError。

## 5. 执行中的问题及修正

- 首轮实现中，演示数据的 Python 初始化方法假定特定安装上下文；Odoo XML 数据加载没有提供该上下文。已移除该不可靠的上下文门槛，初始化入口只由模块 demo XML 调用。
- 唯一性校验最初仅预检 Create，编辑和批量编辑可能落到数据库约束错误。现已对 Partner、Project、Owner Product、Document Category 的 Create/Write 统一执行写前校验；PostgreSQL 唯一约束仍作为并发兜底。增加编辑重复、批量重复及原值不变断言。
- 最初两次新增跨公司测试使用了 Odoo 测试框架不支持的异常元组断言；随后调整为按 `check_company` 实际抛出的 Odoo `UserError` 断言。
- 有一次 ACL 测试错误地假设 Project User 可修改普通项目字段，失败实际来自 Odoo 原生 Project ACL。测试已改为验证用户可见主数据入口、不能写入受保护扩展字段，并分别验证 Manager 写权限。
- 上述为实现收敛及测试编写问题；最终独立测试库全量结果为 0 failed、0 error。中间失败的测试运行未计入 PASS。

## 6. 范围与遗留事项

- 未执行完整浏览器 HVR；CC-05 以模型行为、权限/菜单 ORM、demo 初始化、独立安装及本地 8099 升级为验证范围。
- 未创建订单、Picking、Lot/SN、Package、库存余额或移动；整托/拆托及实际仓储作业留给 Order Management 对应工作包。
- 未实现 API、Webhook、客户 Adapter 或 Integration Workbench；未访问真实外部系统。
- 测试专用数据库保留供审阅；未删除数据库、提交或推送 Git。

## 7. 结论

CC-05 代码和必要自动化/组件集成验证完成，结果 **PASS（CC 实施验收项）**；CC 状态仍为 **Implemented / Human Review Pending**，须项目负责人评审后关闭。
