# 入库单 IO202612013159：API02 / API04 执行记录

## 记录范围

- 入库单：Odoo Bill No `IO202612013159`
- Odoo Order ID：`3192`
- Ginlong `inboundOrderNo`（Odoo Reference）：`MI26120100001`
- 本记录只记录该订单的 API02 收货确认、一次实际收货 Picking 及 API04 入库完成回传。
- 时间均抄录自 Odoo ORM 中的 `request_time` / `date_done`，未作时区换算。
- 数据核对方式：使用现有 `odoo shell -c odoo.conf` 通过 ORM 只读检查 `world.depot.inbound.order`、`stock.picking`、`world.depot.api.log` 和 `ginlong.api.idempotency`。没有直接访问 PostgreSQL。

## 执行前后业务状态

| 项目 | ORM 核对结果 |
|---|---|
| 入库订单 | ID `3192`，Bill No `IO202612013159`，Reference `MI26120100001` |
| 货主 | `HVR07-20261119 测试货主 A` |
| 项目 | `HVR07-20261119 API07 HVR Project` |
| 核对时订单生命周期状态 | `confirm` |
| 核对时订单业务状态 | `inbound` |
| 关联实际入库 Picking | 1 张：`KRWH/KRIN/01349`，ID `2220` |
| Picking 状态 / 类型 | `done` / `incoming` |
| Picking `date_done` | `2026-12-01 01:31:58`（ORM 原值） |

## API02：收货确认

API02 Payload 依据订单业务状态生成。下列每个 API Log/Event 分别记录一次实际 HTTP 尝试。请求方法为 `POST`，`Content-Type: application/json`；认证凭据未写入本文件。

### Event 9425 / API Log 11305

- 请求时间（Odoo ORM 原值）：`2026-12-01 01:22:35`
- 请求 URL：`http://10.0.3.182:8003/API/WMS_JSON//TPL_Receipt_Confirmation`
- Event 状态：`unknown`；最后结果分类：`failed`；尝试次数：1
- 请求报文：

```json
{
  "inboundOrderNo": "MI26120100001",
  "action": "UPDATE",
  "receiptConfirmed": "N"
}
```

- 返回报文：**无 HTTP 响应体**。连接超时，无法确认接收方是否处理。
- 传输错误：连接 `10.0.3.182:8003` 超时（connect timeout 15 秒）；请求路径中的 `WMS_JSON` 与 objectid 之间有双斜线。

### Event 9426 / API Log 11306

- 请求时间（Odoo ORM 原值）：`2026-12-01 01:28:24`
- 请求 URL：`http://10.0.3.182:8003/API/WMS_JSON/TPL_Receipt_Confirmation`
- Event 状态：`unknown`；最后结果分类未设置；尝试次数：1
- 请求报文：

```json
{
  "inboundOrderNo": "MI26120100001",
  "action": "UPDATE",
  "receiptConfirmed": "N"
}
```

- 返回报文：**无 HTTP 响应体**。连接超时，无法确认接收方是否处理。
- 传输错误：连接 `10.0.3.182:8003` 超时（connect timeout 15 秒）；此次 URL 路径为单斜线。

### Event 9456 / API Log 11337

- 请求时间（Odoo ORM 原值）：`2026-12-01 01:53:06`
- 请求 URL：`http://43.114.12.229:7003/API/WMS_JSON/TPL_Receipt_Confirmation`
- Event 状态：`unknown`；最后结果分类未设置；尝试次数：1
- 请求报文：

```json
{
  "inboundOrderNo": "MI26120100001",
  "action": "UPDATE",
  "receiptConfirmed": "Y"
}
```

- 对端返回报文：

```json
{
  "returnStatus": "Y",
  "exceptionInfo": "",
  "operationTime": null
}
```

- Odoo 结果：未记成功；响应必填字段 `exceptionInfo` 为空且 `operationTime` 为 `null`，因此按响应不完整记录为结果未知。

### Event 9457 / API Log 11338

- 请求时间（Odoo ORM 原值）：`2026-12-01 01:53:42`
- 请求 URL：`http://43.114.12.229:7003/API/WMS_JSON/TPL_Receipt_Confirmation`
- Event 状态：`failed`；尝试次数：1
- 请求报文：

```json
{
  "inboundOrderNo": "MI26120100001",
  "action": "UPDATE",
  "receiptConfirmed": "Y"
}
```

- 对端返回报文：

```json
{
  "returnStatus": "N",
  "exceptionInfo": "入库单MI26120100001已经是确认收货",
  "operationTime": null
}
```

- Odoo 结果：本次明确失败；`exceptionInfo` 表示对端认为该单已确认收货。该错误响应的 `operationTime` 为空。

**API02 结果：未通过。** 两次连接超时、一次不完整的 `Y` 响应及一次明确的 `N` 响应均有日志；目前没有一条满足完整响应契约且成功的 API02 记录。由于出现过对端 `returnStatus=Y`，不能据此断言对端一定未处理；应将其视为存在不确定性的回传历史。

## 实际收货操作与 API04：入库完成

用户报告本单只执行了一次收货作业，没有分两批。ORM 证实当前仅有一张关联的 Done/Incoming Picking：`KRWH/KRIN/01349`（ID `2220`）。

### Event 9458 / API Log 11339：API04

- 请求时间（Odoo ORM 原值）：`2026-12-01 01:54:02`
- 请求 URL：`http://43.114.12.229:7003/API/WMS_JSON/TPL_Inbound_Completion`
- Event 状态 / 最后结果：`failed` / `failed`；尝试次数：1
- 来源业务记录：`stock.picking(2220)`，`KRWH/KRIN/01349`，Done / Incoming；`date_done=2026-12-01 01:31:58`
- 请求报文（API Log `11339` 原文）：

```json
{
  "owner": "GINLONG",
  "action": "CREATE",
  "inboundOrderNo": "MI26120100001",
  "snList": [
    {
      "productSN": "021007040050",
      "quantity": 3.0,
      "palletCode": "MI26120100001-0001",
      "productCode": "021007040050",
      "operator": "22143226@qq.com",
      "operationTime": "2026-12-01 01:31:58"
    }
  ]
}
```

- 对端返回报文（API Log `11339` 原文）：

```json
{
  "returnStatus": "N",
  "exceptionInfo": "Input string '3.0' is not a valid integer. Path 'snList[0].quantity', line 1, position 122.",
  "operationTime": null
}
```

- Odoo 结果：明确失败。对端拒绝 `snList[0].quantity` 的 JSON 值 `3.0`，并指出其不是有效整数。这里记录本次实际响应，不据此改写 V3.2 字段类型契约。

## 汇总结论

| 接口 / 业务步骤 | 结果 | 证据 |
|---|---|---|
| API02 收货确认 | **未通过 / 存在结果未知历史** | API Log `11305`、`11306`、`11337`、`11338`；Event `9425`、`9426`、`9456`、`9457` |
| 实际入库操作 | **已完成** | ORM：Picking `2220`，`KRWH/KRIN/01349`，Done / Incoming |
| API04 入库完成 | **未通过** | API Log `11339`；Event `9458`；对端返回数量类型错误 |
| API02/API04 整体验收 | **PARTIAL** | 业务收货及 Picking 已有记录，但两个回传均无成功证据 |

本记录不把 `returnStatus=Y` 但响应字段不完整的 API02 尝试标为 PASS，也不把 Picking 已 Done 等同于 API04 回传成功。此文件记录的是本次真实操作和 ORM 日志事实，不是对 Ginlong 协议兼容性的最终判定。
