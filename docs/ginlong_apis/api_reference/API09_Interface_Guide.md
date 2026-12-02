# API09 库存查询接口说明

| 项目 | 内容 |
|---|---|
| 接口编号 | API09 |
| 接口名称 | 库存查询 / Stock Query |
| 接口对象 | TPL_Stock_Query |
| 调用方向 | Ginlong → Odoo |
| 传输方式 | HTTP POST，application/json，UTF-8 |

## 1. 用途与业务规则

API09 只读查询指定货主和仓库的物理在手库存。owner 是货主编码，warehouse 是仓库编码；库存按 owner、warehouse、原始 productCode 隔离。quantity 为实际在手数量，不扣除已预留数量。查询不创建库存移动、不调整库存。

## 2. 地址与传输

| 项目 | 内容 |
|---|---|
| HTTP Method | POST |
| URL Path | /api/ginlong/TPL_Stock_Query |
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
| warehouse | VARCHAR(40) | 是 | Ginlong 仓库编码；必须已配置到对应仓库 |


## 4. Action 与业务处理

API09 不带 Action，也不创建或修改业务单据。每次调用都查询指定货主和仓库的当前物理库存。

## 5. 数据校验与重复请求

- 请求只有必填的 owner、warehouse 编码，不支持 Action、产品过滤或分页。货主与仓库均按编码匹配；未知 owner 返回成功响应及空 `inventoryList`，不返回其他货主库存。`warehouse` 使用 Ginlong 仓库编码，必须匹配唯一配置仓库；未配置时返回明确业务错误。响应 `warehouse` 回显匹配到的 Ginlong 仓库编码。
- 查询按 owner + warehouse + productCode 隔离，quantity 表示实际在手物理数量，不扣除已预留数量。只返回当前有库存记录的产品，不为无库存产品合成数量为 0 的行；`inventoryList` 始终返回，允许为空。
- 查询只读，不改变库存或订单。每次请求返回当次读取结果。
- owner、warehouse 缺失、null、空字符串或纯空格会被拒绝。响应 quantity 为 DECIMAL(18,6)，合法的 0 是有效数值。exceptionInfo 不超过 4000 字符；超过上限时保留前 3997 个字符并追加 `...`，格式为 `ErrorCode: ErrorMsg`；Token 无效/过期为 401，API 访问资格不足为 403，限流为 429（含 Retry-After），无效字段/仓库为对应协议错误。
- `operationTime` 格式为 `yyyy-MM-dd HH:mm:ss`；协议未定义时区，需接口双方确认。

## 6. 响应字段

### 响应表头

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| returnStatus | VARCHAR(40) | 是 | 返回状态 |
| exceptionInfo | VARCHAR(4000) | 是 | 异常信息 |
| operationTime | DateTime(yyyy-MM-dd HH:mm:ss) | 是 | 操作时间 |
| owner | VARCHAR(40) | 是 | 货主 |
| warehouse | VARCHAR(40) | 是 | 仓库 |

### inventoryList 明细

| 字段 | 类型 / 长度 | 必填 | 业务含义 |
|---|---|---:|---|
| productCode | VARCHAR(40) | 是 | 产品编码 |
| quantity | DECIMAL(18,6) | 是 | 数量 |


成功时 returnStatus=Y、exceptionInfo=OK。响应始终包含 owner、warehouse 和 inventoryList；失败时 returnStatus=N、exceptionInfo 为 ErrorCode: ErrorMsg，operationTime 为本次处理时间。

## 7. 请求与响应示例

示例结果表示示例主链一次实际出库 Picking 后的物理在手数量；调用结果以目标库实际库存为准。

~~~json
{
  "owner": "DEMO-OWNER-01",
  "warehouse": "8013"
}
~~~

响应示例：

~~~json
{
  "returnStatus": "Y",
  "exceptionInfo": "OK",
  "operationTime": "2026-11-27 09:30:00",
  "owner": "DEMO-OWNER-01",
  "warehouse": "8013",
  "inventoryList": [
    {"productCode": "P-FG-001", "quantity": 2},
    {"productCode": "P-SF-001", "quantity": 2},
    {"productCode": "P-RAW-001", "quantity": 8}
  ]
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

未配置的 Ginlong 仓库编码示例：

~~~json
{
  "returnStatus": "N",
  "exceptionInfo": "BUS01: 锦浪仓库编码 8010 未配置",
  "operationTime": "2026-12-02 03:04:05"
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
| RATE01 | 超过当前接口配置的每秒请求数 | 按 Retry-After 等待后再调用。 |
| RATE02 | 限流存储服务暂不可用 | 稍后联系管理员确认服务恢复。 |
| BUS01 | 业务关联、状态或一致性检查失败；包括未配置的 Ginlong 仓库编码 | 按返回的错误摘要检查关联货主、产品、单据和明细；仓库编码问题请确认该编码已配置。 |
| SYS01 | 未预期系统处理失败 | 先核实业务记录是否已处理，不要盲目重复 Add 或删除。 |
| — | 其他业务规则错误 | exceptionInfo 使用错误码和消息；修正业务条件后再提交。 |

## 9. 联调注意事项

默认限流阈值可由管理员独立配置：API01、API03、API05、API09 为 10 次/秒，API07 为 100 次/秒；超过阈值返回 HTTP 429，并提供 Retry-After。

- 货主和仓库字段都传编码，不传联系人或仓库显示名称。
- 仓库请求及响应使用 Ginlong 仓库编码。本项目 `KRWH` 仓库对应编码为 `8013`；未配置的编码返回 `BUS01`，不会回退匹配 Odoo 内部仓库码。
- 请求发送前检查业务唯一键、Action、产品编码及明细数量；不要因网络超时直接重复发送 Add。
- API01/03 的接收成功只代表业务订单接收。实际库存变化只发生在对应的一张 Done 入库或出库 Picking。
- 盘点指令（API05）不等于盘点实绩；API10 读取保存的实盘结果。
- 任何凭据只放在受控 Header/认证请求中，不写入业务报文或共享文档。
