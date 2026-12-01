# API05 盘点单接口说明

| 项目 | 内容 |
|---|---|
| 接口编号 | API05 |
| 接口名称 | 盘点单 / Stocktake Order |
| 接口对象 | TPL_Stocktake_Order |
| 调用方向 | Ginlong → Odoo |
| 传输方式 | HTTP POST，application/json，UTF-8 |

## 1. 用途与业务规则

API05 接收客户盘点指令，盘点计划与实际库存记录分离。创建、修改或取消盘点指令本身不执行库存调整。实际盘点结果由仓库业务在 Odoo 的实盘结果页面记录，API10 再读取该实盘数据。业务键为 countOrderNo。提交盘点明细时，产品编码按 owner + productCode 识别；SN 管理产品须提供完整 SN，每条数量为 1，且按产品汇总数量与 details 一致。同请求内重复的同产品 SN 拒绝；非 SN 产品使用 productSN=productCode，并以 quantity、palletCode 表达盘点指令行的产品数量及托盘分布。

## 2. 地址与传输

| 项目 | 内容 |
|---|---|
| HTTP Method | POST |
| URL Path | /api/ginlong/TPL_Stocktake_Order |
| Content-Type | application/json |
| 字符编码 | UTF-8 |

完整地址为部署环境的 Odoo 基地址加上述 Path。此为入站接口，Ginlong 调用 Odoo。

## 认证方式

先通过 Token 接口取得访问令牌：

~~~http
POST {ODOO_BASE_URL}/world_depot/api/auth/token
Content-Type: application/json
~~~

~~~json
{"api_key":"<API_KEY>","api_secret":"<API_SECRET>"}
~~~

成功响应中读取 data.access_token；当前有效期为 3600 秒。Token 成功响应结构如下：

~~~json
{
  "success": true,
  "data": {
    "access_token": "<ACCESS_TOKEN>",
    "expires_in": 3600,
    "expires_at": "yyyy-MM-dd HH:mm:ss"
  },
  "code": "200"
}
~~~

业务请求使用 HTTP Header：

~~~http
Authorization: <ACCESS_TOKEN>
~~~

Authorization 值不添加 Bearer 前缀。API Key、API Secret 和 Token 不得写入业务 JSON。

## 3. 请求字段

### 请求表头

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| owner | VARCHAR(40) | 是 | 货主 |
| action | VARCHAR(10) | 是 | 创建/删除 |
| countOrderNo | VARCHAR(40) | 是 | 盘点单号 |
| warehouse | VARCHAR(40) | 是 | 仓库 |
| remark | VARCHAR(40) | 否 | 备注 |

### details 明细

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productCode | VARCHAR(40) | 是 | 产品编码 |
| productName | VARCHAR(100) | 是 | 产品名称 |
| specificationModel | VARCHAR(100) | 是 | 规格型号 |
| quantity | DECIMAL(18,6) | 是 | 数量 |

该数组在以下 Action 必须提供：add。

在以下 Action 中，数组至少包含一条明细：add, edit。

### snList 明细

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productSN | VARCHAR(100) | 是 | 产品 SN |
| quantity | DECIMAL(18,6) | 是 | 数量 |
| palletCode | VARCHAR(40) | 是 | 托盘码 |
| productCode | VARCHAR(40) | 是 | 产品编码 |
| productName | VARCHAR(100) | 是 | 产品名称 |
| specificationModel | VARCHAR(100) | 是 | 规格型号 |


## 4. Action 与业务处理

| Action | 业务规则 |
|---|---|
| Add | 新建客户盘点指令；有效同号订单存在时拒绝，取消后可重新 Add。 |
| Edit | 修改有效盘点指令及计划范围，不执行库存调整。 |
| Del | 取消有效盘点指令；已取消或不存在时返回业务错误。保留历史记录。 |

Action 匹配忽略大小写。

## 5. 数据校验与重复请求

- `countOrderNo` 是业务唯一键。有效订单重复 Add 返回 IDM02；取消后可重新 Add。Edit 修改有效的盘点指令；Del 只取消有效订单，已取消/不存在时返回业务错误。历史记录保留。
- 产品按 owner + productCode 匹配既有产品，不自动创建货主或产品。客户盘点指令和实际盘点结果分别保存。
- Add 的 details 必须至少一行。按现有盘点数据契约，SN 管理产品须提供完整真实 SN、每条 quantity=1，按产品汇总与 details.quantity 一致；同请求内同产品 SN 不得重复。非 SN 产品用 `productSN=productCode`，数量按托盘分配，产品总量须与 details 一致。托盘字段记录计划中的分配信息，不代表已发生的仓库作业。
- API05 的 Add/Edit/Del 只维护盘点指令，不执行库存调整。实盘结果之后由仓库流程单独记录，API10 从已保存实盘结果回传。
- 必填文本缺失、null、空字符串或纯空格会被拒绝；DECIMAL 接受合法数值，0 是合法值。Del 不要求提交完整明细。
- exceptionInfo 不超过 4000 字符；超过上限时保留前 3997 个字符并追加 `...`，格式为 `ErrorCode: ErrorMsg`。字段、业务、幂等错误通常为 HTTP 200 且 `returnStatus=N`；Token 无效/过期为 401，API 访问资格不足为 403，限流为 429（含 Retry-After），系统错误为 500。
- `operationTime` 格式为 `yyyy-MM-dd HH:mm:ss`；协议未定义时区，需接口双方确认。

## 6. 响应字段

### 响应表头

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| returnStatus | VARCHAR(40) | 是 | 返回状态 |
| exceptionInfo | VARCHAR(4000) | 是 | 异常信息 |
| operationTime | DateTime(yyyy-MM-dd HH:mm:ss) | 是 | 操作时间 |


成功时 returnStatus=Y、exceptionInfo=OK。失败时 returnStatus=N、exceptionInfo 为 ErrorCode: ErrorMsg，operationTime 为本次处理时间。

## 7. 请求与响应示例

示例盘点范围对应示例主链在一次出库完成后的剩余量；盘点指令本身不代表实盘结果。

~~~json
{
  "owner": "DEMO-OWNER-01",
  "action": "Add",
  "countOrderNo": "COUNT-20261127-001",
  "warehouse": "KRWH",
  "remark": "示例盘点指令：出库后的剩余库存",
  "details": [
    {"productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001", "quantity": 2},
    {"productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001", "quantity": 2},
    {"productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001", "quantity": 8}
  ],
  "snList": [
    {"productSN": "SN-FG-003", "quantity": 1, "palletCode": "PAL-002", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "SN-FG-004", "quantity": 1, "palletCode": "PAL-003", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "SN-SF-001", "quantity": 1, "palletCode": "PAL-001", "productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001"},
    {"productSN": "SN-SF-002", "quantity": 1, "palletCode": "PAL-003", "productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001"},
    {"productSN": "P-RAW-001", "quantity": 5, "palletCode": "PAL-001", "productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001"},
    {"productSN": "P-RAW-001", "quantity": 3, "palletCode": "PAL-003", "productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001"}
  ]
}
~~~

响应示例：

~~~json
{
  "returnStatus": "Y",
  "exceptionInfo": "OK",
  "operationTime": "2026-11-27 09:30:00"
}
~~~

失败响应示例：

~~~json
{
  "returnStatus": "N",
  "exceptionInfo": "REQ01: 缺失字段: productCode",
  "operationTime": "2026-11-27 09:30:00"
}
~~~

## 8. 错误码

| ErrorCode | 含义 | 调用方处理 |
|---|---|---|
| AUTH01 | Token 缺失、无效或过期 | 重新获取 Token；确认前一次请求是否已处理后再决定是否重试。 |
| AUTH02 | 已认证用户没有有效的 API User 访问资格 | 联系系统管理员检查该调用账户的接口权限。 |
| REQ01 | 缺少必填字段或必填值为空 | 根据 exceptionInfo 中列出的字段修正请求。 |
| REQ02 | JSON 格式或请求结构无效 | 检查 JSON 语法、对象及数组类型。 |
| TYP01 | 字段类型或格式错误 | 检查 DECIMAL、DateTime 等字段的类型和格式。 |
| IDM01 | 同一业务事件正在处理中 | 避免并发重发；等待处理结束并核实业务结果。 |
| IDM02 | Add 的订单号已存在有效单据 | 不要用重复 Add 覆盖原单；先核实业务单据，需要修改时按允许的取消后重建流程处理。 |
| RATE01 | 超过当前接口配置的每秒请求数 | 按 Retry-After 等待后再调用。 |
| RATE02 | 限流存储服务暂不可用 | 稍后联系管理员确认服务恢复。 |
| BUS01 | 业务关联、状态或一致性检查失败 | 按返回的错误摘要检查关联货主、产品、单据和明细。 |
| SYS01 | 未预期系统处理失败 | 先核实业务记录是否已处理，不要盲目重复 Add 或删除。 |
| — | 其他业务规则错误 | exceptionInfo 使用错误码和消息；修正业务条件后再提交。 |

## 9. 联调注意事项

默认限流阈值可由管理员独立配置：API01、API03、API05、API09 为 10 次/秒，API07 为 100 次/秒；超过阈值返回 HTTP 429，并提供 Retry-After。


- 货主和仓库字段都传编码，不传联系人或仓库显示名称。
- 请求发送前检查业务唯一键、Action、产品编码及明细数量；不要因网络超时直接重复发送 Add。
- API01/03 的接收成功只代表业务订单接收。实际库存变化只发生在对应的一张 Done 入库或出库 Picking。
- 盘点指令（API05）不等于盘点实绩；API10 读取保存的实盘结果。
- 任何凭据只放在受控 Header/认证请求中，不写入业务报文或共享文档。
