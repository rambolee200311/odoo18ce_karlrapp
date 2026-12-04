# IHR-WD-CC-08：六个标准 Webhook

| 项目 | 内容 |
|---|---|
| 工作包 | CC-08 — Standard Webhooks |
| 状态 | Closed：全量回归通过并正式关闭 |
| 日期 | 2026-12-03 |
| 模块 | `wd_order_management 18.0.1.0.5`、`wd_api_integration_core 18.0.1.0.15`、`wd_master_data 18.0.1.0.4` |
| 数据库 | `odoo18ce_api` |
| 验证记录 | [ATR-WD-CC-08](./ATR-WD-CC-08.md)，全量结果 75 项通过、0 失败、0 错误 |

## 实施结果

1. 在 `wd_order_management` 订单作业基类中加入业务事件快照和 Core Webhook Service 调用工具，按真实 Project Code 关联稳定 Project Scope；快照来自订单行或已完成 Picking 的 move line。
2. 将六个 Event Type Registry 元数据放在 `wd_order_management/config/api_core/registry.json`，Core 继续提供通用 JSON 配置发现、校验、合并和 Registry 同步。
3. 在验货完成、上架完成、查验拣货完成、实际离仓确认、实际移库完成和实盘结果确认业务节点发布对应事件。
4. Event 与关联 Delivery 在业务数据库事务中建立；只有业务事务提交后才进入 Core 既有发送流程。事件失败与业务动作共同回滚。没有新增 Webhook 平行模型或 HTTP 发送实现。
5. 不新增库存移动：入库/出库/移库实际数量仅由相应 Odoo 原生 Picking 验证产生；验货、上架确认、出库查验、离仓确认和盘点事件发布本身不额外写库存。
6. 通过六事件行为集成测试验证快照、Scope、指纹、Delivery 及库存边界，并验证事件发布失败时业务状态/操作记录/Event/Delivery 一起回滚。
7. 修复全量回归确认的公共限流并发稳定性：保留原子 UPSERT，对 PostgreSQL 序列化冲突、死锁和锁不可用使用最多五次独立游标重试，耗尽后仍按现有 RATE02 错误路径报告，不改变限流语义。
8. 修正过期幂等状态测试夹具：测试在同一事务内以 Core 服务权限创建旧 `processing` 占位，调用过期处理函数并断言状态、审计日志和不自动发送；不改变生产状态转换逻辑。

## 文件范围

- `mymodules/wd_order_management/config/api_core/registry.json`
- `mymodules/wd_order_management/models/order_base.py`
- `mymodules/wd_order_management/models/inbound_order.py`
- `mymodules/wd_order_management/models/outbound_order.py`
- `mymodules/wd_order_management/models/transfer_order.py`
- `mymodules/wd_order_management/models/stocktake_order.py`
- `mymodules/wd_order_management/tests/test_standard_webhooks.py`
- `mymodules/wd_api_integration_core/models/api_rate_limit.py`
- `mymodules/wd_api_integration_core/tests/test_idempotency_rate_pipeline.py`
- Core 中性配置加载测试隔离与迁移版本；细节见 CC-07/08 ATR。

## 边界

本地三个模块完整自动化回归实际执行 75 项，0 failed、0 error；本地 Mock HTTP Outbox 与六个 WMS 业务事件的协作测试通过。未访问真实外部系统；不含客户 Adapter 和完整 Integration Workbench。CC-09 负责完整连续业务主链、UI 运行态和模拟人工 HVR。
