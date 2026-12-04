# 05 · Webhook 人工验证

本地 Receiver 地址为 `http://127.0.0.1:18210/receiver/events`。六条订阅都限定到本次 Project Scope，默认 `Automatic`，读取超时 60 秒。Mock Receiver 的请求记录显示本地到达时间、脱敏 Header、Payload、响应模式和接收序号。

## Event 与业务节点

| Event Code | 业务触发节点 | 核对业务快照 |
|---|---|---|
| `inbound.received` | 入库单 `Confirm Inspection` | 订单需求产品、数量；未入账的业务事实 |
| `inbound.completed` | Done Incoming Picking 后 `Confirm Putaway` | 实际 Move Lines、Package、Lot/SN、数量 |
| `outbound.prepared` | `Confirm Picking Inspection` | 实际 Outgoing Picking 行、产品/Package/Lot/SN/数量 |
| `outbound.shipped` | `Confirm Actual Departure` | 同一已完成 Picking 的业务快照；不二次扣库存 |
| `transfer.completed` | Done Internal Picking 后 `Confirm Transfer Complete` | 源/目标库位、Package、产品和数量 |
| `stocktake.completed` | `Confirm Actual Count` | Book、Counted、Variance、位置、Lot/Package |

Event/Delivery 在业务操作事务中保存固定快照；Automatic Cron 每分钟投递已提交的 Pending Delivery。订阅不存在时不补发历史 Event。不要手改 Event 或 Delivery Payload。

## 本链 Manual / Automatic 覆盖

1. 在 `API Integration Core → Webhooks → Subscriptions`，仅将 `inbound.received` 的订阅暂时切到 `Manual`，其余五条保持 `Automatic`。
2. 执行入库单 `Confirm Inspection` 后，进入 `API Integration Core → Webhooks → Deliveries`，按本次 Reference 找到新 Delivery。预期状态 `pending`，Receiver 尚无该 Event。
3. 打开 Delivery，点 `Send / Retry`。预期实际 HTTP 200、状态 `succeeded`、attempt count 为 1，Receiver 记录收到 `inbound.received` Payload。
4. 返回 Subscription，恢复 `inbound.received` 为 `Automatic`。其余五个 Event 在主链节点触发后等待下一轮 Cron（最长约 1 分钟），检查 Delivery `succeeded` 和 Receiver 新记录。

若 Automatic Pending 没有投递，先检查 Odoo Scheduled Actions 中 `API Core: dispatch committed Webhook Outbox` 是否 Active；不要用 Shell 直接调用服务代替 UI 验证。必要时在 Delivery 表单使用 `Send / Retry`，并把实际结果记录为人工手动投递。

## Mock 响应模式

在 Receiver 页面切换，`Apply mode` 后才对下一次到达请求生效：

| 模式 | Mock 行为 | Core 预期分类 |
|---|---|---|
| HTTP 200 | `accepted=true` JSON 响应 | `succeeded` |
| HTTP 400 | 返回明确拒绝 JSON | `failed`；保留响应/错误，可人工重试 |
| HTTP 503 | 返回服务端错误 JSON，`accepted=false` | `unknown`；5xx 表示接收方结果不确定，禁止自动重发 |
| Read Timeout | 记录到达后延迟（默认 65 秒，超出 60 秒读取超时） | `unknown`；Receiver 可能已收到请求，须人工核对 |

**503/Timeout 的人工核对：**在 Delivery 点 `Reconcile UNKNOWN`。向导要求记录 `核对依据`，选择 `远端确认未处理，允许人工重试` 后再由用户点击 `Send / Retry`；若确认已经处理，则选择 `远端确认已处理`，Delivery 记为成功且不再发请求。Mock 页面显示的接收记录是本地可核对证据，不得直接把 UNKNOWN 当成失败。

## 每个 Event 必核对

1. 业务按钮确实完成，订单 Operation History 中有相应操作。
2. Odoo 的 Event Code、Business Key、Project Scope、发生时间和不可变 Payload 正确。
3. Delivery 使用本次订阅、目标 URL 和 Snapshot，状态/attempt count/HTTP Status 与 Receiver 一致。
4. Receiver 的次数和 Payload 与实际发送次数一致；认证 Header 被脱敏。
5. API Log 的方向为 outbound、Event Code/业务键可关联，Response Payload 与 Delivery 显示一致。
6. 失败和 UNKNOWN 后没有后台自动再发送；只有明确人工操作才新增一次尝试。

## 清理

在 Receiver 页面点 `清理 Mock 接收记录` 或运行：

```bash
python3 instructions/hvr/mock/mock_server.py clear
```

这只删除本地 Mock JSONL，不会清除 Odoo 的 Event、Delivery、API Log 或业务订单。真实人工 HVR 开始后不建议清理，以保留证据。

本项初始状态：`NOT RUN`。
