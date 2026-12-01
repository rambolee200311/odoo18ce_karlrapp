# API01 入库单接口说明

| 项目 | 内容 |
|---|---|
| 接口编号 | API01 |
| 接口名称 | 入库单 / Inbound Order |
| 接口对象 | TPL_Pending_Receipt_Note |
| 调用方向 | Ginlong → Odoo |
| 传输方式 | HTTP POST，application/json，UTF-8 |

## 1. 用途与业务规则

API01 接收客户入库指令及预报明细。成功只表示 Odoo 接收订单，不表示实际收货或库存增加。项目采用一步入库；用户通过现有入库订单操作创建唯一 Incoming Picking 时，系统将订单中已保存的 SN/托盘预报带入待收货作业行。只有该 Picking 完成并 Validate 后，库存才增加。

货主以 owner 编码识别；Add 时未知货主可建立货主档案，但每个 productCode 必须已按该货主维护。业务键为 inboundOrderNo，订单号在全局有效记录范围判重；被取消订单保留历史。

**API01 `snList` 规则：** `businessType` 精确为 `保税_海外收货入库` 时才处理托盘/SN 预报。SN 管理产品须逐件提交真实 `productSN`，每行 quantity 为 1；非 SN 原材料可省略 `snList`，如提交则 `productSN` 使用产品编码，quantity 是该托盘的实际预报数量，可大于 1。产品可以跨托盘，一个托盘可以混装多种产品；已提交分配行的产品数量合计须等于对应 `details.quantity`。其他 `businessType` 的 `snList` 不参与业务处理，也不写入订单明细。

上述数据是客户入库预报，不代表已完成的收货或库存。创建 Receipt 时系统会自动带入订单中已保存的产品、托盘和 SN 预报，无需调用方或仓库人员重复录入；仓库人员仍须按现场实际收货情况确认作业记录。创建 Receipt 不增加库存，只有完成现有入库验证后库存才变化。API04 仍以已完成入库作业的实际数据为准。

创建 Receipt 不代表已收货。业务人员按实际到货情况检查/调整作业行，再 Validate 唯一 Incoming Picking；只有 Validate 记录实际库存。API04 仍只读取已 Done Picking 的实际作业结果，不以 API01 计划值代替。

## 2. 地址与传输

| 项目 | 内容 |
|---|---|
| HTTP Method | POST |
| URL Path | /api/ginlong/TPL_Pending_Receipt_Note |
| Content-Type | application/json |
| 字符编码 | UTF-8 |

完整地址为部署环境的 Odoo 基地址加上述 Path。此为入站接口，Ginlong 调用 Odoo。

当前业务处理使用认证 API 用户所属 WMS 项目配置的实际仓库；请求中的 warehouse 仍按接口接收，但不会用于切换实际仓库。调用方应按该项目配置发送一致的仓库编码。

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
| inboundOrderNo | VARCHAR(40) | 是 | 入库单号 |
| warehouse | VARCHAR(40) | 是 | 仓库 |
| businessType | VARCHAR(40) | 是 | 业务类型 |
| remark | VARCHAR(40) | 否 | 备注 |

### details 明细

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productCode | VARCHAR(40) | 是 | 产品编码 |
| productName | VARCHAR(40) | 是 | 产品名称 |
| specificationModel | VARCHAR(40) | 是 | 规格型号 |
| quantity | DECIMAL(18,6) | 是 | 数量 |

该数组在以下 Action 必须提供：add。

在 Add 时，details 至少包含一条明细。

### snList 预报/托盘分配行

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productSN | VARCHAR(100) | 依业务规则 | 产品 SN |
| quantity | DECIMAL(18,6) | 依业务规则 | 数量 |
| palletCode | VARCHAR(40) | 依业务规则 | 托盘码 |
| productCode | VARCHAR(40) | 依业务规则 | 产品编码 |
| productName | VARCHAR(100) | 否 | 产品名称 |
| specificationModel | VARCHAR(100) | 否 | 规格型号 |

snList 数组本身在 V3.2 字段表中不是无条件必填；API01 的业务类型和产品追踪方式决定是否需要。具体规则见“业务规则”。


## 4. Action 与业务处理

| Action | 业务规则 |
|---|---|
| Add | 新建入库订单及预报数据；存在同号未取消订单时拒绝。Del 取消后保留历史，允许原单号重新 Add。 |
| Del | 仅取消当前项目可访问的有效订单；订单不存在或已取消时返回业务错误。物理记录不删除。 |

正式 Ginlong 入口支持 Add、Del。修改订单采用 Del 后 Add；不支持 Edit。Action 匹配忽略大小写。

## 5. 数据校验与重复请求

- `inboundOrderNo` 是业务唯一键。只要存在未取消订单，重复 Add（相同或不同报文）均返回 IDM02，不修改原单；先 Del 取消后，历史单保留，才可用原单号重新 Add。正式入口只支持 Add、Del。
- Add 时按 owner + productCode 查找已维护产品；未知 owner 可建立货主档案，但不会自动建立缺失产品。
- 只有 `businessType` 精确等于 `保税_海外收货入库` 时处理 `snList`：成品/半成品等 SN 管理产品必须提供完整记录，每条真实 SN 的 quantity=1，同一请求中同产品 SN 不得重复；原材料可不提供，若提供则 `productSN=productCode`，quantity 是该托盘数量，可大于 1，且同一产品可跨托盘。对有分配行的产品，snList 数量合计必须等于 details.quantity；一个托盘可混装多种产品。
- 其他 businessType 下，`snList` 不参与业务处理或订单保存；只使用 `details` 中的订单预报数量。
- Add 要求 details 至少一行；Del 只需定位单据，不提交完整明细。明细行的必填字段见字段表。
- 必填文本缺失、null、空字符串或纯空格会被拒绝；DECIMAL 接受合法数值，0 是合法值。可选字段缺失/null 不触发必填错误；非保税 `snList` 即使结构不符合业务格式也会被忽略。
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

先在 API07 建立示例产品；使用三个托盘混装。此为客户预报，不创建实际 Picking 或库存。非保税单据不得依赖 snList 作为业务明细。

~~~json
{
  "owner": "DEMO-OWNER-01",
  "action": "Add",
  "inboundOrderNo": "IN-20261127-001",
  "warehouse": "KRWH",
  "businessType": "保税_海外收货入库",
  "remark": "示例入库预报",
  "details": [
    {"productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001", "quantity": 4},
    {"productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001", "quantity": 2},
    {"productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001", "quantity": 12}
  ],
  "snList": [
    {"productSN": "SN-FG-001", "quantity": 1, "palletCode": "PAL-001", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "SN-FG-002", "quantity": 1, "palletCode": "PAL-001", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "SN-SF-001", "quantity": 1, "palletCode": "PAL-001", "productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001"},
    {"productSN": "P-RAW-001", "quantity": 5, "palletCode": "PAL-001", "productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001"},
    {"productSN": "SN-FG-003", "quantity": 1, "palletCode": "PAL-002", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "P-RAW-001", "quantity": 4, "palletCode": "PAL-002", "productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001"},
    {"productSN": "SN-FG-004", "quantity": 1, "palletCode": "PAL-003", "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001"},
    {"productSN": "SN-SF-002", "quantity": 1, "palletCode": "PAL-003", "productCode": "P-SF-001", "productName": "示例半成品", "specificationModel": "SF-MODEL-001"},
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
  "exceptionInfo": "REQ01: 缺失字段: owner",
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
