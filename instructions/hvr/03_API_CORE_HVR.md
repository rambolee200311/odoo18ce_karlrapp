# 03 · API Core 人工验证

## 目标

核对外部 API User 与 Odoo Execution User 分离、Endpoint/Project Scope 授权、Token 获取、日志身份，以及六个 Webhook Subscription 与本地 Receiver 的配置。

## 操作步骤

1. 以 IT Administrator 登录，打开 `API Integration Core → API Users`。
2. 搜索 `HVR20261203A API Client`。确认 Execution User 为 `hvr.execution.20261203a`，API Key 已生成，Endpoint 授权含 `IN01`–`IN06` 和 `WEBHOOK_DELIVERY`，授权范围仅 `project: HVR20261203A-PROJECT`。
3. 不要点击 `生成/轮换凭据`；轮换会使本地 API Key/Secret 和现有 Token 失效。当前明文凭据在本地 `debug_logs/hvr_manual/HVR20261203A-credentials.json`。
4. 打开 `API Integration Core → Endpoint Registry`，确认六个 IN Endpoint 为入站 POST、Project Scope；`WEBHOOK_DELIVERY` 为出站协议项。协议元数据由 JSON Registry 提供，只读核对，不要改名或改路由。
5. 打开 `API Integration Core → 授权范围`，确认本次项目 Scope 为 `project / HVR20261203A-PROJECT`。
6. 打开 `API Integration Core → Webhooks → Subscriptions`，确认六个 Event 各有一条启用订阅，Target API User 为本次 API User、范围为本次 Project、目标为 `http://127.0.0.1:18210/receiver/events`、模式初始为 `Automatic`。
7. 打开 Mock Client，点 `获取 / 刷新 Token`。预期页面显示 Token 已就绪和到期时间；Token 值不会显示在页面或 Mock Client 记录中。默认 Token TTL 为 3600 秒。
8. 打开 `API Integration Core → API Log`，按 API User 与 Endpoint 查询 Token 请求。确认认证成功后的 API User、Execution User 有记录；不要复制或传播认证凭据。

## Endpoint 和请求规则

| Endpoint | HTTP Route | Method | Idempotency-Key |
|---|---|---|---|
| IN01 | `/wd_api/v1/inbound-orders` | POST | 必须 |
| IN02 | `/wd_api/v1/outbound-orders` | POST | 必须 |
| IN03 | `/wd_api/v1/transfer-orders` | POST | 必须 |
| IN04 | `/wd_api/v1/stocktake-orders` | POST | 必须 |
| IN05 | `/wd_api/v1/products/upsert` | POST | 必须 |
| IN06 | `/wd_api/v1/inventory/query` | POST | 不使用持久化业务幂等；Mock Client 不发送幂等头 |

Mock Client 自动设置 `Authorization: Bearer <token>`。手工重复验证时必须保留相同 JSON 和相同 Idempotency-Key；若测试相同业务编号的不同请求，使用新 Key 并确认订单仍在允许修改/取消的生命周期状态。

## 日志和运维入口

- API 请求日志：`API Integration Core → API Log`。
- Event Type Registry：`API Integration Core → Event Type Registry`。
- 投递状态概览：`API Integration Core → Webhooks → Dashboard`。
- 事件快照：`API Integration Core → Webhooks → Events`。
- 发送状态、HTTP 状态、错误详情及固定 Payload：`API Integration Core → Webhooks → Deliveries`。
- Rate Limit Counters：`API Integration Core → Rate Limit Counters`。

API User 是外部调用身份；`create_uid`/`write_uid` 和 API Log 的 Execution User 是 Odoo ORM 执行身份。认证失败时日志身份可以为空，这是预期。

## 结果

- API User/Execution User 关系与权限：`NOT RUN`
- Bearer Token 真实 HTTP 签发：`NOT RUN`
- 六个 Endpoint 授权与 Project Scope：`NOT RUN`
- 六个本地 Subscription：`NOT RUN`
- API Log 与双身份查询：`NOT RUN`
