# 06 · 异常及恢复人工验证

异常测试必须使用本次 Run 下独立 Reference，不要污染 `IN-001` 主链订单。每次 HTTP 输入由 Mock Client 发到真实本地 Odoo 路由；不得通过 Shell 伪造 API Log/Event/Delivery。

## 认证

1. 在 Mock Client 获取有效 Token，发送有效 IN06 查询，确认 HTTP 200。
2. 使用无效 Bearer Token 发送同一只读请求，预期 HTTP 401 / `AUTH01`，无业务副作用；不要把 Token 写进验证记录。
3. 用有效 Token，但在测试 API User 中暂时移除 IN06 Endpoint 或 Project Scope，预期 HTTP 403 / `AUTH02`。测试后恢复授权并重新获取 Token。

## Required / Type Validator

复制一个单独的 IN01 JSON 模板，使用新 Reference：

- 删除 `owner_code`：预期 HTTP 400 / `REQ01`，订单数不增加。
- 在独立请求里令 `details[0].quantity="bad"`：预期 HTTP 400 / `TYP01`，订单数不增加。
- 再恢复字段并使用相同的新 Reference、新 Idempotency-Key，预期成功创建 Draft。
- 只允许执行 `cancel`，不要确认/收货该异常订单；取消后保留审计记录。

## Idempotency 与生命周期

- 对同一 IN01 JSON 和相同 Idempotency-Key 原样发送两次：第二次应标记重放/返回上一次业务结果，不增加第二张订单。
- 同一业务 Reference 用不同 Key 再 `create`：业务唯一键应拒绝；不得修改原单。
- 新建一张未确认订单后用 `action=update`、同 Reference 和新 Key 更新 remark/details；只在 Draft 修改。
- 用 `action=cancel` 取消该独立订单；已开始仓储作业的订单不得按本测试强行取消。
- 对 IN06 同样请求两次，确认每次都读取当前实际 Quant，而不是业务缓存。

## Rate Limiter

Core 默认限制为每 API User/Endpoint 每 1 秒 10 次。不要用循环或压测方式验证。人工单击短时间发送 11 个只读 IN06 请求可能触发 HTTP 429 / `RATE01`；如触发，等待窗口自然恢复，再发一次确认服务恢复。不要更改生产式的静态规则 JSON。

## Webhook 失败、503 和读取超时

使用额外的独立 IN01 Reference，创建并确认订单、点击 `Confirm Inspection` 来产生一条真实 Event/Delivery；该订单不创建 Receipt，因此不产生库存。

### 明确失败及人工重试

1. 在 Mock Receiver 设 `HTTP 400`。
2. 将该事件 Subscription 设为 `Manual`，然后通过 Odoo UI 的 `Confirm Inspection` 产生 Delivery。
3. 在 `API Integration Core → Webhooks → Deliveries` 点 `Send / Retry`。预期 Delivery=`failed`、HTTP 400；Receiver 计数增加一次。
4. 改 Receiver 为 HTTP 200，再点 `Send / Retry`。预期 succeeded、attempt count=2；业务事件仍为原始固定 Snapshot。

### UNKNOWN 不自动发送

1. 将新建的事件 Subscription 设为 `Manual`，Mock Receiver 改为 `HTTP 503` 后发送。
2. 预期 Delivery=`unknown`，HTTP 503，Receiver 只增加一次；等待 Cron 后确认次数不变。
3. Mock 记录明确显示 `accepted=false` 时，可在 Odoo 点 `Reconcile UNKNOWN`，写入依据，选“远端确认未处理，允许人工重试”。向导只解锁一次人工重试，不会自动发送。
4. 把 Receiver 改回 200，点 `Send / Retry`，核对第二次真实请求及成功记录。
5. 如做 Read Timeout，设模式为 `Read Timeout`，延迟默认 65 秒；等待 Odoo 60 秒超时。Delivery 应为 UNKNOWN，Receiver 能证明请求到达，但不能证明远端是否处理。必须写明实际核对依据并选择决定；不可直接重发。

测试结束将受影响 Subscription 恢复为 `Automatic`，Mock Receiver 恢复 HTTP 200。异常订单留作审计记录，不删除。

## 结果

各异常独立记录 `PASS / FAIL / NOT RUN`。没有执行的状态保持 `NOT RUN`；不以 CC-09 自动化测试替代人工操作。
