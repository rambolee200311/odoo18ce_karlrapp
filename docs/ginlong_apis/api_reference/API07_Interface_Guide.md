# API07 物料档案接口说明

| 项目 | 内容 |
|---|---|
| 接口编号 | API07 |
| 接口名称 | 物料档案 / Product Master |
| 接口对象 | TPL_Product_Master |
| 调用方向 | Ginlong → Odoo |
| 传输方式 | HTTP POST，application/json，UTF-8 |

## 1. 用途与业务规则

API07 维护货主产品档案，按 `(owner, productCode)` 执行 Upsert。同一个 productCode 对应一套共享产品属性，包括名称、规格、单位、productForm、功率、标准、认证型号、重量和尺寸；不同 owner 分别关联该 productCode。相同编码跨货主时共享属性必须一致。

productForm 目前支持：原材料（不按 SN 管理）、半成品和成品（按 SN 管理）。其他值拒绝。首次创建共享产品时确定追踪方式；同码新货主使用相同 productForm。单位不存在时会自动建立为无换算单位（换算因子为 1），不推断其他单位之间的换算关系。

## 2. 地址与传输

| 项目 | 内容 |
|---|---|
| HTTP Method | POST |
| URL Path | /api/ginlong/TPL_Product_Master |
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
| productCode | VARCHAR(40) | 是 | 产品编码 |
| productName | VARCHAR(100) | 是 | 产品名称 |
| specificationModel | VARCHAR(100) | 是 | 规格型号 |
| unit | VARCHAR(40) | 是 | 单位 |
| power | VARCHAR(40) | 否 | 功率 |
| nationalStandard | VARCHAR(100) | 否 | 国家标准 |
| certificationModel | VARCHAR(100) | 否 | 认证型号 |
| productForm | VARCHAR(40) | 是 | 产品形态 |
| weight | DECIMAL(18,6) | 否 | 重量 |
| length | DECIMAL(18,6) | 否 | 长 |
| width | DECIMAL(18,6) | 否 | 宽 |
| height | DECIMAL(18,6) | 否 | 高 |


**重量与尺寸单位：** V3.2 字段表未说明 `weight`、`length`、`width`、`height` 的计量单位。双方应在接口联调时确认单位；发送方应保持同一产品资料的一致口径，系统不进行单位换算。

## 4. Upsert 与业务处理

请求报文不需要 `action` 字段。系统根据 `(owner, productCode)` 的当前有效记录自动确定内部操作：

| 当前记录 | 系统操作 | 业务规则 |
|---|---|---|
| 不存在 | Add | 创建货主档案（如尚不存在）及产品模板/货主变体。 |
| 已存在且有效 | Edit | 更新该货主产品；不新建重复货主、模板或变体。 |
| 仅存在已归档产品 | Add | 按现有规则恢复并复用原产品变体。 |

货主按 `owner` 编码查找：已存在时复用，不存在时自动创建。若请求仍携带旧版 `action`，该字段不参与操作选择；以业务键匹配结果为准。API07 不提供删除操作。系统内部将本次实际处理类型记为 Add 或 Edit，并写入 API Log。

## 5. 数据校验与重复请求

- 产品业务唯一键为 `(owner, productCode)`。同一 productCode 的货主变体共享名称、规格、单位、产品形态、功率、标准、认证型号、重量和尺寸等产品属性。
- productForm 仅支持原材料、半成品、成品；原材料不按 SN 管理，半成品/成品按 SN 管理。相同 productCode 在不同 owner 下必须保持共享属性一致；不一致时返回 BUS02，不覆盖现有属性。
- 同一 `(owner, productCode)` 重复提交会命中同一产品：相同报文安全复用现有记录；不同报文更新现有记录，不因重复提交而拒绝或创建重复产品。归档组合重新 Upsert 会恢复原产品记录。
- 可选文本字段省略或为 null 时不更新；空字符串作为提供的文本值处理。可选数值字段省略/null 不更新，合法数值 0 会更新；空字符串或非数值内容会被拒绝。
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



#### 示例 1：成品

~~~json
{
  "owner": "DEMO-OWNER-01",
  "productCode": "P-FG-001",
  "productName": "示例成品",
  "specificationModel": "FG-MODEL-001",
  "unit": "台",
  "productForm": "成品",
  "power": "5kW",
  "nationalStandard": "GB/T-DEMO",
  "certificationModel": "CERT-FG-001",
  "weight": 1.25,
  "length": 100,
  "width": 50,
  "height": 40
}
~~~

#### 示例 2：半成品

~~~json
{
  "owner": "DEMO-OWNER-01",
  "productCode": "P-SF-001",
  "productName": "示例半成品",
  "specificationModel": "SF-MODEL-001",
  "unit": "台",
  "productForm": "半成品",
  "weight": 0.5
}
~~~

#### 示例 3：原材料

~~~json
{
  "owner": "DEMO-OWNER-01",
  "productCode": "P-RAW-001",
  "productName": "示例原材料",
  "specificationModel": "RAW-MODEL-001",
  "unit": "箱",
  "productForm": "原材料",
  "weight": 0.1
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
| RATE01 | 超过当前接口配置的每秒请求数 | 按 Retry-After 等待后再调用。 |
| RATE02 | 限流存储服务暂不可用 | 稍后联系管理员确认服务恢复。 |
| BUS01 | 业务关联、状态或一致性检查失败 | 按返回的错误摘要检查关联货主、产品、单据和明细。 |
| BUS02 | 同 productCode 的共享 productForm 不一致 | 检查同码产品在各货主下的共享产品形态，修正来源数据后重发。 |
| BUS05 | 单位名称匹配到多个单位档案 | 联系管理员处理重复单位档案。 |
| BUS06 | productForm 仅支持原材料、半成品、成品 | 使用支持的产品形态值。 |
| SYS01 | 未预期系统处理失败 | 核对同一业务键对应的产品后，可使用原业务键重试 Upsert。 |
| — | 其他业务规则错误 | exceptionInfo 使用错误码和消息；修正业务条件后再提交。 |

## 9. 联调注意事项

默认限流阈值可由管理员独立配置：API01、API03、API05、API09 为 10 次/秒，API07 为 100 次/秒；超过阈值返回 HTTP 429，并提供 Retry-After。


- 货主和仓库字段都传编码，不传联系人或仓库显示名称。
- 请求发送前检查 owner、productCode 和产品字段。网络超时后可按同一业务键重试；系统会复用或更新该产品，不会重复创建货主或产品。
- API01/03 的接收成功只代表业务订单接收。实际库存变化只发生在对应的一张 Done 入库或出库 Picking。
- 盘点指令（API05）不等于盘点实绩；API10 读取保存的实盘结果。
- 任何凭据只放在受控 Header/认证请求中，不写入业务报文或共享文档。
