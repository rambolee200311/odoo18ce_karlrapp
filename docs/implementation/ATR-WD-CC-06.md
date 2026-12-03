# ATR-WD-CC-06：订单管理及仓储作业

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | 实施验收通过；等待 Human Review |
| 模块 | `wd_order_management` |
| 模块版本 | `18.0.1.0.2` |
| 隔离集成数据库 | `odoo18ce_wdom_cc06_final_20261203` |
| 测试日志 | `/tmp/wd_order_management_cc06_final_v3.log` |
| 基线 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0 |
| 实施契约 | [CC-06 Order Management](../wd_api_platform/CC-06_Order_Management.md) |

## 1. 环境、安装和依赖核验

在新建的隔离数据库中安装 `wd_order_management`，由 Odoo 安装声明依赖并运行其行为测试。最终执行命令：

```text
./odoo-bin -c odoo.conf -d odoo18ce_wdom_cc06_final_20261203 -u wd_order_management --test-enable --test-tags /wd_order_management --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_order_management_cc06_final_v3.log --log-level=info
```

Odoo ORM 在独立新会话中的核验结果：

- `wd_order_management`: installed, `18.0.1.0.2`
- `wd_master_data`: installed, `18.0.1.0.4`
- `wd_api_integration_core`: installed, `18.0.1.0.12`
- 旧定制模块 `worlddepot`、`ginlong_apis`: 未安装
- `wd_order_management` 直接依赖：`wd_master_data`、`wd_api_integration_core`、`mail`、`stock`

测试加载 47 个 Odoo 模块依赖闭包；自定义模块只有上述三个。模块内 Python AST、XML 解析和 ACL CSV 表头/9 条 ACL 均通过；Python 文件没有引用旧客户模块名称或旧业务模型。

## 2. 自动化结果

测试文件：[test_order_operations.py](../../mymodules/wd_order_management/tests/test_order_operations.py)。所有库存变化由新订单业务入口创建的 Odoo 原生 Picking 经 `button_validate()` 产生；测试没有直接写入 `stock.quant`，也没有预置已完成 Picking。

| 行为用例 | 关键动作及业务结果断言 | 结果 |
|---|---|---|
| `test_inbound_inspection_receipt_and_putaway_have_one_inventory_effect` | 创建入库单、确认验货、生成 Incoming Picking；验证前 Quant 为 0，Picking 明细有 2 个 Lot/SN 且共用目标 Package；原生验证后库存为 2；上架节点只留痕，不二次入账；订单只关联 1 张 Picking | PASS |
| `test_outbound_pick_and_check_do_not_reduce_stock_departure_does_not_reduce_twice` | 真实收货 1 个 Serial；创建并分配唯一 Outgoing Picking；未完成拣货下架/查验时直接验证被拒；两个节点完成后库存仍为 1；原生 Picking 完成后为 0；离仓确认不再次扣减 | PASS |
| `test_lot_and_partial_package_picking_preserve_remaining_package_stock` | Lot 产品在一个 Package 中收货 5；出库预留该 Lot/Package 的 2；原生验证后原 Package 留 3；离仓确认不改变数量；订单只关联 1 张 Picking | PASS |
| `test_transfer_moves_owner_stock_between_locations_once` | 从源 Package 取 2 个 Lot 产品移入新目标 Package；验证前源数量 5、目标 0；单张 Internal Picking 验证后源 Package 为 3、目标 Package 为 2；移库完成仅记录操作节点 | PASS |
| `test_stocktake_confirmation_records_count_without_inventory_adjustment` | 真实入库得到账面量 4，录入实盘量 3；确认后差异为 -1，Quant 不变，不创建 Picking | PASS |
| `test_owner_mapping_and_completed_work_prevent_invalid_changes` | 不匹配货主的产品行被拒且未写入；创建时伪造 done 状态、直接写状态和手工创建不符合事实的作业记录均被拒；已有验货记录后取消被拒且无 Picking/库存副作用 | PASS |
| `test_warehouse_user_can_log_work_but_cannot_edit_audit_record` | 普通仓库操作用户执行验货节点；操作记录的 `user_id` 与 `create_uid` 为该用户；修改或删除审计记录被拒 | PASS |

Odoo 日志摘要：7 个 post-test 方法执行完成；测试统计显示 9 tests；`0 failed, 0 error(s)`。完整执行及断言输出见 `/tmp/wd_order_management_cc06_final_v3.log`。

## 3. 界面与权限验证

- 模块干净安装期间成功加载订单列表、搜索和表单 View、菜单、序号、ACL 与公司 Record Rule。
- 菜单提供 Inbound Orders、Outbound Orders、Transfer Orders、Stocktake Orders 和 Warehouse Operation Log。业务状态字段只读，通过订单按钮变更；审计列表不可由界面编辑或删除。
- 通过普通仓库用户 ORM 行为验证其可执行业务操作并以本人身份留痕；审计记录无法修改/删除。
- 浏览器烟雾检查未能确认：本轮标签页停在旧会话账号选择页面，且任务环境对 `http://127.0.0.1:8099/web/login` 的探测返回连接拒绝。没有把该次检查记为 UI PASS；最终浏览器主链 UI 验收仍属 CC-09。
- 未执行完整浏览器人工 HVR。模块 XML 在隔离数据库中成功安装，但当前 ATR 不把 XML 加载等同于完整浏览器 UI 验收；完整业务主链 UI 验收留在 CC-09。

## 4. 中间失败记录

保留中间测试过程的实际失败，不计入 PASS：

- 初轮测试夹具重复创建 Odoo 已生成的空白 Move Line，且初期复用了带有其它演示库存的产品。修正为每个行为用例新建产品，并填写原生 Picking 生成的占位行；没有直接改库存来消除失败。
- 后续一次测试断言误把关系记录集合缓存顺序当作业务时间顺序；改为按实际 `operation_time`、记录 ID 排序后断言。
- Lot/Package 移库首轮断言未给拆出的数量指定实际目标 Package。测试改为在原生 Picking 上指定新目标 Package，验证旧包剩余量和新包到货量。
- 普通用户审计测试最初只捕获 ACL 异常，实际由模型只追加保护抛出 ValidationError；测试改为断言现行实现的异常类型。

这些问题分别属于测试数据/断言与 Odoo 原生库存操作语义，没有发现要求改变已批准业务规则的生产代码缺陷。最终结果以干净隔离数据库 `odoo18ce_wdom_cc06_final_20261203` 的最终运行日志为准。

## 5. 边界及结论

- 未实现标准入站 API、Webhook、客户 Adapter 或 Integration Workbench。
- 未运行完整浏览器 HVR，也未替代 CC-09 的完整连续业务主链验证。
- 未操作生产环境；未提交或推送 Git。

CC-06 的实施和本工作包要求的自动化/组件集成验收结果为 **PASS**。工作包当前状态为 **实施完成，等待 Human Review**；不在本报告中自行标记为正式 Closed。
