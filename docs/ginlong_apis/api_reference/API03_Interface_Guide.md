# API03 出库单接口说明

| 项目 | 内容 |
|---|---|
| 接口编号 | API03 |
| 接口名称 | 出库单 / Outbound Order |
| 接口对象 | TPL_Pending_Delivery_Note |
| 调用方向 | Ginlong → Odoo |
| 传输方式 | HTTP POST，application/json，UTF-8 |

## 1. 用途与业务规则

API03 接收客户出库指令。成功只表示订单已被接受，不表示已备货、发货或库存减少。项目按一步出库执行：一张订单只完成一张出库 Picking；只有该 Picking 过账才减少库存。

业务键为 outboundOrderNo，全局范围判断有效单据。owner 和每条 productCode 必须能匹配既有货主/产品组合；API03 不自动创建货主或产品。

## 2. 地址与传输

| 项目 | 内容 |
|---|---|
| HTTP Method | POST |
| URL Path | /api/ginlong/TPL_Pending_Delivery_Note |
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
| outboundOrderNo | VARCHAR(40) | 是 | 出库单号 |
| warehouse | VARCHAR(40) | 是 | 仓库 |
| businessType | VARCHAR(40) | 是 | 业务类型 |
| remark | VARCHAR(100) | 否 | 备注 |
| customer | VARCHAR(40) | 否 | 客户名称 |
| address | VARCHAR(40) | 否 | 送货地址 |
| consignee | VARCHAR(40) | 否 | 收货人 |
| contact | VARCHAR(40) | 否 | 联系电话 |
| contactEmail | VARCHAR(40) | 否 | 联系人邮箱 |
| shippingMethod | VARCHAR(40) | 否 | 发运方式 |

### details 明细

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productCode | VARCHAR(40) | 是 | 产品编码 |
| productName | VARCHAR(100) | 是 | 产品名称 |
| specificationModel | VARCHAR(100) | 是 | 规格型号 |
| quantity | DECIMAL(18,6) | 是 | 数量 |
| order_no | VARCHAR(40) | 否 | 销售订单号 |
| unit | VARCHAR(40) | 否 | 单位 |
| net_wt_machine | DECIMAL(18,6) | 是 | 机器净重（kg） |
| net_wt_total | DECIMAL(18,6) | 是 | 总净重（kg） |
| pack_qty | DECIMAL(18,6) | 是 | 包装台数 |
| pallet_qty | DECIMAL(18,6) | 是 | 出货箱数（托盘数） |
| pallet_len | DECIMAL(18,6) | 是 | 托盘长（mm） |
| pallet_wid | DECIMAL(18,6) | 是 | 托盘宽（mm） |
| pallet_hgt | DECIMAL(18,6) | 是 | 托盘高（mm） |
| unit_vol | DECIMAL(18,6) | 是 | 单位体积（m^3） |
| pack_unit | VARCHAR(40) | 是 | 包装单位 |
| pack_wt | DECIMAL(18,6) | 是 | 包材重量 |
| pallet_total_wt | DECIMAL(18,6) | 是 | 顶板+托盘重量（kg） |
| total_vol | DECIMAL(18,6) | 是 | 总体积（m^3） |
| carton_wt_total | DECIMAL(18,6) | 是 | 总箱重（kg） |
| gross_wt_total | DECIMAL(18,6) | 是 | 总毛重（kg） |
| standard | VARCHAR(40) | 否 | 国家标准 |
| pack_mode | VARCHAR(40) | 否 | 装箱方式 |

在以下 Action 中，数组至少包含一条明细：add, edit。


## 4. Action 与业务处理

| Action | 业务规则 |
|---|---|
| Add | 新建出库订单；同号有效订单存在时拒绝，取消后可重新 Add。 |
| Edit | 更新有效出库订单；相同内容再次提交仍作为修改请求执行。 |
| Del | 取消有效出库订单；已取消或不存在时返回业务错误。保留历史记录。 |

Action 匹配忽略大小写。

## 5. 数据校验与重复请求

- `outboundOrderNo` 是业务唯一键。有效订单重复 Add（相同或不同报文）返回 IDM02；取消后可重新 Add。Edit 仅适用于有效订单，同一内容再次提交仍按修改处理；Del 仅取消有效订单，已取消/不存在时返回业务错误。
- owner 和每条 productCode 必须对应已存在的货主产品组合；API03 不自动创建货主或产品。`customer` 在 V3.2 为可选；若省略，系统使用 API User 关联 WMS Project 的 `owner` 作为默认收货方，并映射至出库单收货方字段。
- Add/Edit 的 details 行按字段表校验；Del 不要求提交完整明细。DECIMAL 必须为合法数值，0 是合法值。可选字段缺失或 null 不触发必填错误；具体写入行为遵循各字段映射。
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

示例假设 API01 的入库及实际入库 Picking 已完成，owner 和两个产品组合已存在；收货方需能匹配当前 WMS 项目中的既有收货方。

~~~json
{
  "owner": "DEMO-OWNER-01",
  "action": "Add",
  "outboundOrderNo": "OUT-20261127-001",
  "warehouse": "KRWH",
  "businessType": "STANDARD",
  "customer": "DEMO-RECIPIENT-01",
  "remark": "示例出库指令",
  "details": [
    {
      "productCode": "P-FG-001", "productName": "示例成品", "specificationModel": "FG-MODEL-001", "quantity": 2,
      "net_wt_machine": 1.25, "net_wt_total": 2.50, "pack_qty": 2, "pallet_qty": 1,
      "pallet_len": 1000, "pallet_wid": 800, "pallet_hgt": 900, "unit_vol": 0.36,
      "pack_unit": "台", "pack_wt": 0.20, "pallet_total_wt": 20, "total_vol": 0.72,
      "carton_wt_total": 2.50, "gross_wt_total": 22.70
    },
    {
      "productCode": "P-RAW-001", "productName": "示例原材料", "specificationModel": "RAW-MODEL-001", "quantity": 4,
      "net_wt_machine": 0.10, "net_wt_total": 0.40, "pack_qty": 4, "pallet_qty": 1,
      "pallet_len": 1000, "pallet_wid": 800, "pallet_hgt": 900, "unit_vol": 0.10,
      "pack_unit": "箱", "pack_wt": 0.10, "pallet_total_wt": 20, "total_vol": 0.40,
      "carton_wt_total": 0.40, "gross_wt_total": 20.50
    }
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
