# Ginlong API 联调报告 v0.1

| 项目 | 内容 |
|---|---|
| 报告状态 | **In Progress** |
| 联调起始日期 | 2026-11-30 |
| 统计截止时间 | 2026-12-01 16:23:29（Asia/Shanghai；API Log 13183 的 Request Time；最新 Ginlong Log ID 13183） |
| 数据库 | 本地开发库 `odooce_karlrapp` |
| 证据来源 | `world.depot.api.log` 的 ORM 只读查询、API User/Token 所属关系、当前 Ginlong Endpoint 配置、Git 变更记录及项目负责人提供的环境地址 |
| 结论范围 | 当前日志窗口的真实远端调用识别及进展；不是最终项目验收 |

> 本报告持续更新同一文件。保留历史失败和未知结果；后续状态更新不得覆盖旧记录。正式生产联调完成后另发布 v1.0。

## 1. 分类口径与身份核对

### 1.1 入站 API01/03/05/07/09

入站身份核对采用 API Log → API User/Odoo 用户的 ORM 关联，但**账户名、所属项目和 `request_source=127.0.0.1` 均不作为内部调用证据**。

- 项目负责人提供的 Token 获取报文所用 API Key 经 ORM 匹配到 **API User 110**（Odoo 登录 `hvr_api07_manual`）。项目负责人确认该组凭据是提供给 Ginlong 获取 Token 使用的。因此，API User 110 是 Ginlong 可使用的凭据；其 HVR 名称/项目不能据此把请求判为内部。
- API User 110 同时出现在带明确 HVR 业务键的本地验收请求中，说明凭据可能被双方共用。对这类共享凭据的普通业务单号，单凭 API User、创建用户或 loopback 来源无法判断实际发起者；只有业务号/报文有明确 HVR 或 Mock 标记，或能与已记录的外部联调事件形成可核实链路时，才分类；剩余记录标记为**来源待确认**。
- 另一有效身份为 Odoo 用户 `hvr.ginlong.api01.receipt`（API User 520/521）。名称和项目仍只是账户元数据；本报告仅将明确关联 `GLMOCK-IN-A57820A` 的 API07/API01/API09 请求及带 `7307FE0A` 测试标识的请求认作内部 Mock/HVR。
- ORM 查询窗口内入站 API01/03/05/07/09 共 127 条：18 条有明确 HVR/Mock 业务证据，可确认内部；109 条无法只凭日志证据确定实际发起方，列入待确认，其中 66 条有有效 Token 身份、43 条没有可解析身份。**本窗口没有足够证据把其余任何一条单独确认成 Ginlong 发起，也不能把它们直接算成内部测试。**
- 45 条 `AUTH01` 记录没有有效 Token 身份；其中 2 条 API07 请求的业务键明确带 HVR 测试标记，归入内部 HVR 失败尝试；其余 43 条身份和发起方均待确认。来源 IP 不参与该判定。报告不记录 API Key、Secret 或 Token。

### 1.2 出站回传 API02/04/06/08/10

- 项目负责人确认：测试地址为 `http://43.114.12.229:7003/API/WMS_JSON/{objectid}`，正式地址为 `http://43.114.12.229:7004/API/WMS_JSON/{objectid}`；使用 POST 和 `application/json`。此地址更新已登记到[项目认知 v3.1](../context/cognition/PROJECT_COGNITION.md)。
- 本窗口远端回传操作用户为 `22143226@qq.com`（Administrator；由用户确认，且 API Log 的 Request Source 与 ORM `create_uid` 相符）。向当前确认测试地址 7003 的请求计入**真实测试环境远端联调**。
- 7004 正式地址本窗口没有调用记录；本报告不访问正式环境。
- 两条发往 `127.0.0.1:18102` 的记录，通过 Endpoint、`GLMOCK-IN-A57820A` 业务键以及同一时间段的 API07/API01/API09 Mock 数据链确认是本地 Mock，单独统计，不计入真实联调。这里以明确 Mock Endpoint 和业务链为证据，不以用户名称或 loopback 地址单独判定。
- 早期两次发往此前配置的 `10.0.3.182:8003` 均连接超时。该地址与项目负责人本次确认的当前地址不同，作为历史远端失败保留，但不算当前 7003 测试地址的成功联调。

## 2. 当前接口统计

接口成功/失败按对端 `returnStatus` 解释：`Y` 成功、`N` 失败；缺失或不可解析为未知。对于旧版本本地日志把 `returnStatus=Y` 记为 error 的记录，保留原日志状态，同时按现已批准的响应规则给出协议语义统计。`BLOCKED` 且没有实际 HTTP 请求的记录不计入调用次数。

| API | 方向 | 本窗口日志数 | 7003 测试端点实际 HTTP 调用 | 对端 Y / N / 未知 | 已确认内部 / 来源待确认 | 最近有效记录 | 当前状态 |
|---|---|---:|---:|---:|---|---|---|
| API01 | Ginlong → Odoo | 90 | 0 条可单独确认来源 | — | 4 条有明确 HVR/Mock 标记；54 条有效身份调用及 32 条无有效身份调用来源待确认 | 12-01 16:18:13，`IN26120100011`，BUS01 | 入站调用来源需按共享凭据逐单确认 |
| API02 | Odoo → Ginlong | 10 | 7 | 4 / 3 / 0 | 1 条本地 Mock；另有旧地址 2 次超时 | 12-01 16:17:52，`IN26120100012`，Y | 7003 已有成功与状态拒绝响应；旧地址超时保留 |
| API03 | Ginlong → Odoo | 0 | 0 | — | 无窗口记录 | 无 | 待联调 |
| API04 | Odoo → Ginlong | 9 | 7 | 4 / 1 / 2 | 1 条本地 Mock；另有 1 条发送前无 Done Picking | 12-01 16:23:29，`IN26120100012`，Y（重试） | 有真实测试端点成功；早期数量拒绝与最新读取超时均保留 |
| API05 | Ginlong → Odoo | 0 | 0 | — | 无窗口记录 | 无 | 待联调 |
| API06 | Odoo → Ginlong | 0 | 0 | — | 无窗口记录 | 无 | 待联调 |
| API07 | Ginlong → Odoo | 33 | 0 条可单独确认来源 | — | 10 条有明确 HVR/Mock 标记；12 条有效身份调用及 11 条无有效身份调用来源待确认 | 12-01 16:16:29，`["GINLONG","2351010003"]`，成功；来源待确认 | 入站调用来源需按共享凭据逐单确认 |
| API08 | Odoo → Ginlong | 0 | 0 | — | 用户此前批准 API08 业务验收通过；本窗口没有真实回传日志 | 无 | 真实联调待补；此前业务验收不计入本报告远端调用数 |
| API09 | Ginlong → Odoo | 4 | 0 条可单独确认来源 | — | 4 条与 `GLMOCK-IN-A57820A` 的明确本地 Mock 链匹配（2 成功、2 错误） | 12-01 16:03:13，`owner=2110, warehouse=8010`，BUS01 | 当前仅证实 Mock；仓库编码问题仍未解决 |
| API10 | Odoo → Ginlong | 0 | 0 | — | 无窗口记录 | 无 | 待联调 |
| **合计** |  | **146** | **14** | **8 / 4 / 2** | **18 条有明确 HVR/Mock 证据的入站记录；109 条入站来源待确认；2 条本地 Mock 回传；1 条 API04 发送前阻断；另 2 次旧地址超时** |  | **In Progress** |

补充：146 条是 ORM 按 Ginlong API01–10 路径识别的全部窗口日志，不含其它客户 API。入站 127 条中，明确内部 HVR/Mock 为 18 条；其余 109 条按有效身份/无有效身份拆分为 66/43，均待逐单确认来源。当前确认测试端点 7003 的 14 次真实 HTTP 回传结果为 8Y、4N、2 未知；另有 2 次旧地址超时。API03/05 没有日志，不能由其它接口推定通过。

## 3. 真实测试环境回传记录（按时间）

以下均由 `22143226@qq.com` 在 Odoo 中触发，发送至项目负责人确认的测试地址 7003。记录请求与对端原始响应；未列出 Authorization 或其它凭据。

### 3.1 旧配置地址的历史连接超时

**2026-12-01 09:22:35，Log 11305，API02，订单 `MI26120100001`**

- 目标：旧配置 `http://10.0.3.182:8003/API/WMS_JSON//TPL_Receipt_Confirmation`（路径有双斜线）。
- 请求：

```json
{"inboundOrderNo":"MI26120100001","action":"UPDATE","receiptConfirmed":"N"}
```

- 响应：无；连接 10.0.3.182:8003 超时（connect timeout 15 秒）。
- 结果：失败/无响应；无法据此确认对端是否处理。保留日志，不计入当前确认测试地址成功数。

**2026-12-01 09:28:24，Log 11306，API02，同一订单**

- 目标：旧配置单斜线地址 `http://10.0.3.182:8003/API/WMS_JSON/TPL_Receipt_Confirmation`。
- 请求：与 Log 11305 相同，`receiptConfirmed=N`。
- 响应：无；连接超时（15 秒）。
- 结果：失败/结果未知。随后用户确认的当前测试地址为 43.114.12.229:7003；本记录仍保留为旧地址历史问题。

### 3.2 当前确认测试地址 7003 的远端交互

**2026-12-01 09:53:06，Log 11337，API02，订单 `MI26120100001`**

- 请求：`{"inboundOrderNo":"MI26120100001","action":"UPDATE","receiptConfirmed":"Y"}`
- 对端响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：按协议 `returnStatus=Y` 为成功。历史 API Log 因当时旧解析器要求 `exceptionInfo`、`operationTime` 非空而存为 `error`；不得覆盖这一历史状态。09:53:42 的重试收到“已经是确认收货”，与对端已处理首次请求相符。

**2026-12-01 09:53:42，Log 11338，API02，同一订单**

- 请求：同上，`receiptConfirmed=Y`。
- 响应：`{"returnStatus":"N","exceptionInfo":"入库单MI26120100001已经是确认收货","operationTime":null}`
- 结果：对端业务拒绝重复确认；该 N 是真实响应，不是传输失败。

**2026-12-01 09:54:02，Log 11339，API04，订单 `MI26120100001`，Picking 2220**

- 请求：

```json
{"owner":"GINLONG","action":"CREATE","inboundOrderNo":"MI26120100001","snList":[{"productSN":"021007040050","quantity":3.0,"palletCode":"MI26120100001-0001","productCode":"021007040050","operator":"22143226@qq.com","operationTime":"2026-12-01 01:31:58"}]}
```

- 响应：`{"returnStatus":"N","exceptionInfo":"Input string '3.0' is not a valid integer. Path 'snList[0].quantity', line 1, position 122.","operationTime":null}`
- 结果：对端拒绝 `quantity=3.0`，提示期望整数。类型/序列化兼容问题未解决，不在本报告中擅自把 DECIMAL 改成整数。

**2026-12-01 10:30:00，Log 11976，API04，同一订单/Picking**

- 请求：与 Log 11339 相同，`quantity=3.0`。
- 对端原始响应：`找不到方法:“Int32 IWMS.Rule.NBJL.Base.TplJsonInboundCompletionSnItem.get_Quantity()”。\r\n`
- 结果：不是可解析的 JSON，按现行统一响应规则为结果未知。说明对端处理/程序错误信息与前一响应不同；问题留待锦浪确认。

**2026-12-01 11:09:43，Log 12019，API02，订单 `MI26120100004`**

- 请求：`{"inboundOrderNo":"MI26120100004","action":"UPDATE","receiptConfirmed":"N"}`
- 响应：`{"returnStatus":"N","exceptionInfo":"入库单MI26120100004已经是未确认收货","operationTime":null}`
- 结果：对端返回订单已经处于未确认状态；请求没有改变对端状态。

**2026-12-01 11:09:49，Log 12020，API04，订单 `MI26120100004`**

- 生成的 HTTP 请求/响应：无，日志 Request Data 与 Response Data 为空。
- 本地原因：`API04 当前入库单没有已完成的 incoming Picking。`
- 结果：发送前被本地业务前置条件阻止；不是 Ginlong 失败，也不计入远端 API04 调用次数。

**2026-12-01 11:10:39，Log 12022，API04，订单 `MI26120100004`，Picking 2322**

- 请求：

```json
{"owner":"GINLONG","action":"CREATE","inboundOrderNo":"MI26120100004","snList":[{"productSN":"021007040050","quantity":2.0,"palletCode":"MI26120100004-0001","productCode":"021007040050","operator":"22143226@qq.com","operationTime":"2026-12-01 03:10:25"}]}
```

- 响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：协议语义成功；虽同为 JSON number，小数值 `2.0` 被接受，而先前 `3.0` 被拒绝。差异表明仍需确认对端 `quantity` 具体类型/转换规则，不能据单条成功关闭类型问题。

**2026-12-01 11:14:40，Log 12024，API02，订单 `MI26120100004`**

- 请求：`{"inboundOrderNo":"MI26120100004","action":"UPDATE","receiptConfirmed":"Y"}`
- 响应：`{"returnStatus":"N","exceptionInfo":"入库单MI26120100004已经是确认收货","operationTime":null}`
- 结果：对端状态已是确认收货，重复确认被拒绝。

**2026-12-01 14:30:01，Log 12886，API02，订单 `IN26120100008`**

- 请求：`{"inboundOrderNo":"IN26120100008","action":"UPDATE","receiptConfirmed":"Y"}`
- 响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：成功。空 `exceptionInfo` 与空 `operationTime` 不改变 `returnStatus=Y` 的成功判定。

**2026-12-01 14:31:40，Log 12887，API04，订单 `IN26120100008`，Picking 2449**

- 请求：

```json
{"owner":"2110","action":"CREATE","inboundOrderNo":"IN26120100008","snList":[{"productSN":"sn123412","quantity":1.0,"palletCode":"IN26120100008-0001","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 06:31:30"},{"productSN":"sn323424","quantity":1.0,"palletCode":"IN26120100008-0001","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 06:31:30"},{"productSN":"sn423422","quantity":1.0,"palletCode":"IN26120100008-0001","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 06:31:30"}]}
```

- 响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：成功；对端接受三条单件 SN。

**2026-12-01 15:30:52，Log 13134，API02，订单 `IN26120100009`**

- 请求：`{"inboundOrderNo":"IN26120100009","action":"UPDATE","receiptConfirmed":"Y"}`
- 响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：成功。

**2026-12-01 15:31:23，Log 13135，API04，订单 `IN26120100009`，Picking 2494**

- 请求：

```json
{"owner":"2110","action":"CREATE","inboundOrderNo":"IN26120100009","snList":[{"productSN":"10052B026B140008,MFA2611166,2,024301110073,M02-10","quantity":1.0,"palletCode":"CPTP2611250552_1","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 07:31:09"},{"productSN":"10052B026B140005,MFA2611166,2,024301110073,M02-10","quantity":1.0,"palletCode":"CPTP2611250552_1","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 07:31:09"},{"productSN":"10052B026B140003,MFA2611166,2,024301110073,M02-10","quantity":1.0,"palletCode":"CPTP2611250552_1","productCode":"024301110073","operator":"22143226@qq.com","operationTime":"2026-12-01 07:31:09"}]}
```

- 响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：成功。完整逗号分隔 SN 与托盘码均由本地日志证明已发送，并收到 Y。

**2026-12-01 16:17:52，Log 13180，API02，订单 `IN26120100012`**

- 操作用户：`22143226@qq.com`；目标为当前测试端点 `http://43.114.12.229:7003/API/WMS_JSON/TPL_Receipt_Confirmation`。
- 请求：`{"inboundOrderNo":"IN26120100012","action":"UPDATE","receiptConfirmed":"Y"}`
- 原始响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`
- 结果：按已批准的响应解析规则判定成功。

**2026-12-01 16:18:31，Log 13182，API04，订单 `IN26120100012`，Picking 2496**

- 操作用户：`22143226@qq.com`；目标为同一 7003 测试端点。API Log 的 `create_date` 为 16:18:16.781，`request_time` 为 16:18:31；请求实际等待到配置的 15 秒读超时。该次具体 HTTP 起止时间未单独持久化，时长只能据日志字段和异常中的 `read timeout=15` 估算。
- 来源 Picking：`KRWH/KRIN/01525`，`state=done`、类型 `incoming`，关联入库单 `IO202612013658`。记录中的 Ginlong 业务单号为 `IN26120100012`。
- 完整 `request_data` 长 7,898 字符，已保存在 API Log 13182；同一原始请求在 13183 再次发送，字节内容完全相同。报文头为 `owner=GINLONG`、`action=CREATE`、`inboundOrderNo=IN26120100012`，含 36 条 `snList`：
  - SN 产品 `027602150008`：34 个不同真实 SN，每条 `quantity=1`，分布在 `CPTP2611130852`～`CPTP2611130858` 七个托盘，托盘行数依次为 4、4、4、4、6、6、6。
  - 非 SN 产品 `2307080002`：`productSN=productCode`，数量 400，托盘 `IN26120100012-0001`。
  - 非 SN 产品 `2351010003`：`productSN=productCode`，数量 50，托盘 `IN26120100012-0002`。
  - 总实物数量 484，涉及 9 个托盘。ORM 核对其来源 Done Incoming Picking 的 move line 汇总后，三种产品的数量、34 条序列号及托盘归属均与请求一致。
- 响应正文为空。API Log `status=error`、`exception_details` 为 `HTTPConnectionPool(host='127.0.0.1', port=7897): Read timed out. (read timeout=15)`，`code=BLOCKED`。关联 API Event 10983 为 `unknown`，响应正文为空。
- Ginlong 后续确认其系统已处理该请求。因此，对 Odoo 客户端而言当时仍是“未收到响应、结果未知”；外部处理事实由锦浪确认补充，不会改写原日志。

**2026-12-01 16:23:29，Log 13183，API04，订单 `IN26120100012`，Picking 2496**

- 用户确认后实际重新发送 HTTP POST；完整请求与 Log 13182 字节完全一致，Payload 指纹也一致：`15e824da578a7cc34023b39f1c2c6cf536c04359355f6987070cd31db5575668`。
- API Event 10984 为独立的成功尝试，父事件为 10983；`confirmed_by_id=22143226@qq.com`，确认时间 16:23:28.219。Event 10984 从 16:23:28.219 到 16:23:29.002，耗时约 0.782 秒。
- 原始响应：`{"returnStatus":"Y","exceptionInfo":"","operationTime":null}`；API Log 状态 success、HTTP code 200。该证据表明重复回传确认后确实重新发送，而非复用历史成功响应。

**超时链路核对（只读）**

- 共同发送函数 `mymodules/ginlong_apis/models/ginlong_callbacks.py::_send_callback_candidate` 通过 `requests.post(..., timeout=_HTTP_TIMEOUT)` 发出请求，模块常量 `_HTTP_TIMEOUT = 15`。API02/04/06/08/10 都走该函数；当前没有单独的用户配置项。
- Requests 的单个数值 timeout 同时作为连接等待和读取等待上限，因此 connect 与 read 均为 15 秒；Log 13182 明确是 `Read timed out`，不是 connect timeout。请求已运行到接收响应阶段，且 Ginlong 确认其系统已处理。
- API Log 的 `BLOCKED` 不是本次请求未发送的证据：`_write_api_log` 在没有 HTTP status code 时统一将 `code` 写成 `BLOCKED`。读超时也没有 status code，故被错误复用了这个标签；API Event 的 `unknown` 才是本次超时的正确状态分类。
- 日志显示 urllib3 连接池目标为本机 `127.0.0.1:7897`；本机该端口由进程 `verge-mih` 监听。检查当前 Odoo 进程环境、当前 Requests 代理解析、`scutil --proxy` 及 Ginlong 模块/`odoo.conf` 后，没有找到能解释该次请求为何选中 7897 的持久配置。上述检查是当前状态，不足以还原 16:18 当时的运行时配置；也没有代理转发日志。
- 可确认的环节是 Odoo 请求通过指向本机 7897 的 HTTPConnectionPool 等待响应并在 15 秒 read timeout 后结束；无法仅凭 Odoo Log 断定延迟发生在 Verge 转发、Ginlong 应用响应还是返回链路。Ginlong 已确认首请求处理成功，但具体哪个上游环节延迟仍待结合锦浪/代理侧记录核实。
- ORM 确认两条请求内容和指纹一致；当前证据也确认第二次由用户重复回传确认触发了新 HTTP 请求。没有发现 Payload 或来源 Picking 与回传数据不一致。

### 3.3 本地 Mock 记录（不计真实联调）

| 时间 / Log ID | API / 业务单 | 操作用户与 Endpoint | 请求摘要 | 响应 | 分类 |
|---|---|---|---|---|---|
| 12-01 15:53:50 / 13147 | API02 / `GLMOCK-IN-A57820A` | `hvr.ginlong.api01.receipt` → `127.0.0.1:18102` | `UPDATE`, `receiptConfirmed=Y` | `returnStatus=Y`, `exceptionInfo=OK` | 内部 Mock |
| 12-01 16:00:52 / 13148 | API04 / `GLMOCK-IN-A57820A` | 同一 HVR 用户 → `127.0.0.1:18102` | CREATE；同一订单两托盘，包含 SN 产品以及 `productSN=productCode` 的非 SN 产品 | `returnStatus=Y`, `exceptionInfo=OK` | 内部 Mock |

两条 Mock 记录证明请求由 Odoo 按钮发送至本地接收端并可记录，不证明 Ginlong 远端处理通过。API04 Mock Payload 含 7 条托盘/产品行；该结果不计入真实 API04 测试端点的 4 次成功。

## 4. 入站日志身份与来源分类明细

用户身份用于审计关联，但不替代实际调用方识别。分类依据是明确的 HVR/Mock 业务标记、关联请求时间和已核实业务链；没有足够证据的请求保留为待确认。

| API Log 身份 | 日志数与业务证据 | 分类 |
|---|---|---|
| API User 110 / `hvr_api07_manual` | API01 56 条，其中 `HVR08-20261124-API01-001` 2 条明确为 HVR，其余 54 条业务单号未带明确 HVR/Mock 标记；API07 17 条，其中 HVR07 业务键 5 条明确为 HVR，其余 12 条来源不明 | 7 条明确内部 HVR；66 条（API01 54 + API07 12）来源待确认。该 Key 已提供 Ginlong 使用，不能按用户名或项目把剩余请求算作内部 |
| API User 520/521 / `hvr.ginlong.api01.receipt` | API01 的 `GLMOCK-IN-A57820A` 与 `IN26120100009-3TIER-7307FE0A` 有明确 Mock/HVR 标识；API07 的三个 `GLM1201*-A57820A` 与同一 Mock 入库单关联；API09 的四次请求在同一 Mock 流程中按 owner/warehouse 和库存时序核实 | 11 条明确内部（API01 2、API07 3、API09 4；注：该合计为 9？详见下方更正） |
| 无可解析 Token 身份 | API01 32 条 `AUTH01`；API07 13 条 `AUTH01`，其中 2 条请求业务键明确含 `HVR07-...-NO-API-USER`，其余 11 条无可确认来源 | 2 条明确内部 HVR；43 条（API01 32 + API07 11）来源待确认 |

**计数更正：** API User 520/521 的明确内部记录为 API01 2 条、API07 3 条、API09 4 条，合计 **9 条**；表格上一行括号中的初始合计标注应以此更正为准。因此，窗口入站 127 条中明确内部为 API User 110 的 7 条 + API User 520/521 的 9 条 + 无 Token 的 2 条 = **18 条**；其余 **109 条来源待确认**。`request_source=127.0.0.1` 不作为上述任何分类依据。

API09 的四条 Mock 序列为：15:46 `warehouse=8010` 被拒；15:47 `KRWH` 返回空库存；16:01 `KRWH` 返回 A=5、B=5、C=10；16:03 再次以 `8010` 请求被拒。它们与 `GLMOCK-IN-A57820A` 前后产品、订单及完成入库记录关联，故归为内部 Mock；这不解决真实 Ginlong 仓库编码 `8010` 的映射问题。

## 5. 按业务单串联的远端记录

### `MI26120100001`

API02 在旧地址两次超时；之后发往当前 7003 测试地址的 `receiptConfirmed=Y` 收到 Y。旧解析器将 Log 11337 记为 error，但返回正文是 Y；重试返回“已经是确认收货”。其后的 API04 数量 3.0 收到整数格式拒绝，再次发送收到对端非 JSON 的 `get_Quantity()` 方法错误。当前证据表明 API02 远端确认已执行，API04 字段类型/对端错误仍未解决。

### `MI26120100004`

API02 的 N 请求得到“已经是未确认收货”；API04 初次点击时本地没有 Done Incoming Picking，故没有发出 HTTP。完成相应收货作业后 API04 收到 Y。随后 API02 的 Y 请求得到“已经是确认收货”。这组记录同时包含本地前置条件拦截与真实远端回执，两者不能混记。

### `IN26120100008` 与 `IN26120100009`

两单均先由 API02 回传 `receiptConfirmed=Y` 并收到 Y，再由 API04 回传已完成 Picking 的 SN 数据并收到 Y。`IN26120100009` 的三条完整 SN、托盘和操作信息均记录在 Log 13135。两单构成窗口内已观察到的 API02→API04 连续远端回传成功记录；它们不代表 API01 入站由 Ginlong 调用，也不覆盖其它六个未联调接口。

### `IN26120100012`

API01 Log 13178 Add 成功，来源 API User 110；其实际发起方因凭据可能共用仍列为待确认。随后 API02 Log 13180 的 `receiptConfirmed=Y` 收到远端 Y；API04 Log 13182 的 Picking 2496 回传经过 15 秒读取超时，Ginlong 确认其已处理；用户确认重发后 Log 13183 收到 Y。请求 Payload、Fingerprint、Picking 实际 SN/托盘/数量一致性及重发过程见 §3.2。该业务链证明 API02/API04 与远端测试系统发生了真实交互，但不能单独证明 API01 那一跳的发起人。

## 6. 独立记录的业务调整与混合托盘 Mock 内测

### 6.1 API02 收货确认操作简化

`e95ec25` 将原有“先改变收货状态、再单独回传 API02”的两步用户操作合并为“收货确认并回传锦浪”。一次按钮操作完成业务状态更新及操作日志记录，然后发送 `receiptConfirmed=Y`；如果 HTTP 回传失败，已完成的收货确认不回滚，重试只重发 API，不重复执行业务确认，也不创建 Picking/库存移动。远端记录 13180 的 Y 响应证明新订单 `IN26120100012` 的 API02 回传成功；两条本地 Mock API02 记录另行统计。

### 6.2 API01 托盘与 SN 预报数据模型调整

`750ae23` 复用现有入库订单三层模型，将 API01 预报托盘号写入 `world.depot.inbound.order.product.pallet_no`，将 SN 写入 `world.depot.inbound.order.products.pallet.serial_number`。API01 仍只保存客户预报；Create Receipt 从订单数据生成 Package、Lot 和 Move Line，Validate Receipt 才改变库存。没有通过 API Log 或原始 JSON 回读预报。项目负责人已报告手工检查订单、Receipt 和 API04；本窗口 API04 的实际 Picking 2496 又验证了来源业务行、实际 SN/托盘与回传 Payload 对应。此前失败响应及历史数据保留。

### 6.3 两托盘、多产品、SN/非 SN 混合 Mock

本地 Mock 流程由 Log 13139–13152 组成，不计真实 Ginlong 调用：

| 步骤 | 记录 | 结果 |
|---|---|---|
| API07 | 13139–13141 | 创建 3 个测试产品：A 为 SN 成品，B/C 为非 SN 原材料 |
| API01 | 13142 | 创建 `GLMOCK-IN-A57820A`：A=5、B=5、C=10，总计 20；托盘 A 与 B；A 的 5 个真实测试 SN 分布在两托盘，B 与 A 同托盘，C 与 A 同托盘 |
| API02 | 13147 | `receiptConfirmed=Y`，本地 Mock 返回 Y |
| API04 | 13148 | 7 条回传行：A 的 5 条 SN、B 的 5 件、C 的 10 件，保留两托盘分布；本地 Mock 返回 Y |
| API09 | 13144/13146/13150/13152 | `8010` 被拒；`KRWH` 在收货前为空、收货后返回 A=5/B=5/C=10；`8010` 再次被拒 |

这组内测验证了共享的产品、订单、托盘/SN 数据和库存查询结果；不证明 Ginlong 真实端点、实际远端仓库编码或生产环境通过。

### 6.4 `exceptionInfo` 协议长度调整

2026-12-01 联调确认将 API01–API10 的 `exceptionInfo` 从 V3.2 原 40 字符扩展为最多 4000 字符，覆盖范围仅为此字段。错误文本总长不超过 4000 时原样返回；超过时取前 3997 字符并追加 `...`。API Log 的 `exception_details` 保留完整诊断，收到的远端原始响应不截断；出站 `response_data` 记录完整响应正文。入站 `response_data` 保存实际发出的响应，所以其 `exceptionInfo` 依协议限制为最多 4000 字符。此项由 `d8572e4` 更新配置、错误处理及测试。

## 7. 发现的问题、处理及复测

| 问题 | 证据及直接原因 | 已做措施/复测 | 当前状态 / 归属 |
|---|---|---|---|
| 入站调用来源仅凭用户/IP误分类 | API User 110 绑定凭据被提供给 Ginlong 获取 Token，同时该凭据也出现在明确 HVR 请求；来源 IP 为 loopback，但不能证明内部 | 本报告只按明确 HVR/Mock 业务标记确认 18 条内部；109 条待确认，不强行认定 Ginlong 或内部 | 需项目负责人结合 109 条业务号、时间和双方调用记录逐单确认；API User/项目/IP 本身不构成结论 |
| 旧回传地址连接超时 | Log 11305/11306：10.0.3.182:8003 超时；首次还包含双斜线路径 | 项目负责人提供最新测试/正式地址并已写入项目认知；7003 后续收到远端响应 | 旧地址问题保留历史；当前 Endpoint 7003 可达并有响应 |
| API02 回传 Y 被旧解析器标错 | Log 11337 对端明确返回 Y、空 exceptionInfo、空 operationTime；旧校验要求后二字段非空 | `28c505a` 统一响应解析后，Log 12886/13134 的 Y 均作为成功；未改写 11337 历史记录 | 已按 `returnStatus` 口径修正；回归及真实回传证据见后两条记录 |
| API02 状态已确认后再次回传返回 N | Log 11338、12024：对端返回“已经是确认收货”；Log 12019 的 N 请求返回“已经是未确认收货” | `e95ec25` 将收货确认与回传按钮整合；后续新订单 12886、13134 回传 Y | 对端按当前业务状态拒绝重复/不适用状态是业务响应，不是 HTTP 传输故障；具体业务是否允许重发应按确认交互流程处理 |
| API04 quantity 响应不一致 | 09:54 Log 11339 的 `3.0` 收到“不是有效整数”N；10:30 Log 11976 同样 `3.0` 收到非 JSON `get_Quantity()` 错误。11:10 的 `2.0` 收到 Y；14:31、15:31 的单件 `1.0` 收到 Y | 15:39 API01 Receipt 数据源调整后，16:18 的 API04 请求含非 SN 数量 `50.0`、`400.0` 和 34 条 SN `1.0`；首次读取超时但 Ginlong 确认处理，16:23 相同 Payload 重发收到 Y | 最新完整混合 Payload 已成功；较早 3.0 拒绝和服务端错误保留。没有统一修改 quantity JSON 类型的代码证据；此前与后续结果差异仍待锦浪解释，不能把一次成功说成协议问题已整体解决 |
| API04 读取超时及 `BLOCKED` 日志标签 | Log 13182 exception 为连接池 `127.0.0.1:7897` 的 `Read timed out (15)`；Event10983=unknown；Ginlong确认收到并处理 | 用户确认后 Log13183 实际重发相同 body/hash，Event10984 succeeded、远端 Y | 业务结果经重发确认成功；首次日志的 `code=BLOCKED` 与实际已发送不符，是缺少 HTTP status 时的默认日志标签。超时经过本地代理，具体延迟环节无代理/对端链路日志，待进一步核实；本轮未改代码/配置 |
| API04 没有实际入库 Picking | Log 12020：按钮触发前订单无已完成 incoming Picking，因此本地不发 HTTP | 后续 12022 使用完成 Picking 并收到 Y | 本地前置条件符合 API04 数据来源，已通过后续远端回传复测 |
| API09 仓库编码不匹配 | `owner=2110, warehouse=8010` 两次 BUS01；同一 Mock 流程以 `KRWH` 查询成功 | Mock 用 `KRWH` 核对期初/收货后库存；保留 `8010` 两次拒绝记录 | `8010` 是对方实际使用的 warehouse code，本地仅按当前精确 Odoo 仓库编码匹配；没有确认映射/配置。作为待解决事项保留，不因 Mock 的 KRWH 成功而关闭 |
| API07 Add 行为近期转为 Upsert | `ef70d86` 实施 API07 Upsert；日志中旧契约请求仍有缺 `action` 的 REQ01，发生于历史实现/测试窗口 | 新契约与 HVR 请求文档已同步；本报告中的相应请求都来自本地 API User | 代码和文档已有变更；真实 Ginlong API07 入站行为仍待测 |
| API01 托盘与 SN 预报入单模型的保存 | `750ae23` 将 `palletCode`、`productSN` 持久化到既有订单托盘三层模型，并从订单生成 Receipt 作业数据 | 用户报告已通过页面验证；混合 Mock 13142/13148 验证两托盘多产品，API04 13182/13183 验证真实 Done Picking 的实际托盘/SN/数量 payload | 本地数据链及 API04 外发有证据；普通 API01 入站请求的来源仍依 §1/§4 标记，不按用户/IP臆断 |

## 8. 代码与配置变更时间线

以下为 Git 中 2026-11-30 起可见的相关提交；提交说明不代替接口请求/响应证据。

| 时间（Asia/Shanghai） | Commit | 相关变化 | 联调关联 |
|---|---|---|---|
| 11-30 19:06:59 | `ef70d86` | API07 Upsert、TDD/SRS/HVR/接口说明和测试更新 | API User 110 凭据已提供 Ginlong 使用；后续逐条按业务号/时间/Mock标记分类，不以账户名、项目或 loopback 直接判内部 |
| 12-01 09:50:44 | `e95ec25` | 简化回传重复确认交互及回调流程 | 后续 API02/04 按钮调用实际测试 endpoint；Mock 记录独立 |
| 12-01 10:28:13 | `28c505a` | 统一五个回传 API 的响应解析 | 后续 API02 Y 且额外字段空、API04 Y 且额外字段空均判成功 |
| 12-01 14:02:08 | `d8572e4` | 将 API01–API10 `exceptionInfo` 上限由 40 改为 4000；超长前 3997 字符加 `...`；同步错误目录、类型规则及测试 | `exception_details` 保存完整内部诊断，原始远端响应不截断；新上限不改变其它协议字段 |
| 12-01 15:39:46 | `750ae23` | 持久化 API01 托盘/SN 预报并从订单传至 Receipt | 后续 API04 13182/13183 使用实际 Done Picking 的 36 行数据；API01 入站具体调用者仍依业务证据分类 |

## 9. 十个 API 当前结论与后续安排

| API | 当前结论 | 后续联调安排 |
|---|---|---|
| API01 | 有 90 条日志，其中 4 条可由 HVR/Mock 业务标记确认内部；其它请求不能仅凭账号/地址判定来源 | 项目负责人按共享 API User 下的普通业务单号、时间及双方记录确认来源；再补充未覆盖 Action 的真实 Ginlong 调用证据 |
| API02 | 7003 有 7 次实际 HTTP 调用，4 Y、3 N；另有 2 次旧地址超时和 1 次本地 Mock | 保留首次/重复状态回执及一键收货确认行为；待继续验证其余真实业务场景，旧超时不覆盖后续 Y |
| API03 | 无日志 | Ginlong 使用有效身份真实调用，覆盖已批准订单创建及业务键规则 |
| API04 | 7003 有 7 次实际 HTTP 调用，4 Y、1 N、2 未知；Log 13182 首次超时由 Ginlong确认处理，13183 同指纹重发 Y。早期 `3.0` 被拒，后续不同实绩数量成功 | 保留 3.0 失败与后续 50.0/400.0、单件 SN 成功的时间线；具体 quantity 类型一致性仍待锦浪说明，不访问正式地址 |
| API05 | 无日志 | Ginlong 真实发起盘点单请求，核对客户指令与实盘模型独立性 |
| API06 | 无日志 | 以真实备货事件回传测试环境，核对 payload 与备货事件边界 |
| API07 | 33 条日志；10 条具有 HVR/Mock 明确证据，其它调用来源待确认 | 按共享凭据下普通业务记录与实际调用时间核实 Ginlong Add/Upsert；不得用 HVR 帐号名推定内部 |
| API08 | 本窗口无远端调用；此前用户已批准业务验收通过 | 使用当前测试 Endpoint 执行一次发货状态回传；不因此前批准省略真实远端记录 |
| API09 | 当前 4 条均为与 GLMOCK 流程关联的本地 Mock，2 成功、2 编码错误；测试端点真实调用未确认 | `warehouse=8010` 与本地 `KRWH` 不一致仍未解决；按最新契约继续确认真实仓库编码，不把 Mock 结果算真实联调 |
| API10 | 无日志 | 使用实际盘点结果回传测试 Endpoint，核对独立盘点数据来源 |

## 10. 当前总体判断

- **真实测试环境远端回传：** API02 7003 为 7 次（4Y、3N），API04 7003 为 7 次（4Y、1N、2 未知），合计 14 次（8Y、4N、2 未知）；旧地址另有 2 次超时。一次成功不自动等于接口整体验收通过。
- **Ginlong 主动调用 Odoo 的入站：** 18 条可由 HVR/Mock 业务标记确认内部；109 条来源待确认。API User 110 的凭据已提供 Ginlong 获取 Token 使用，但也出现在内部 HVR 请求中，所以普通业务号需项目负责人结合业务号、时间及真实联调记录逐单确认。不得用 API User 名称、所属项目或 127.0.0.1 代替来源证明。
- **内部 Mock：** API07/API01/API02/API04/API09 的 `GLMOCK-IN-A57820A` 连续业务流有本地请求/响应与库存查询日志，详见 §6.3；不计入远端 7003 调用。
- **生产联调：** 没有访问 7004 正式环境的记录。
- **未决业务/技术事项：** API09 `warehouse=8010` 与本地 `KRWH` 不一致；API04 早期 `quantity=3.0` 拒绝与后续成功响应不一致；API04 第一次超时经过本机 7897 代理，但运行时选用该代理的原因/具体延迟环节尚未由 Odoo、代理或锦浪日志共同确认；109 条入站请求来源仍待按实际业务记录确认。
- **总体状态：** **In Progress**。API02/API04 已有 7003 测试环境远端响应；其它接口仍按表中状态处理。不得据本报告宣称十个 API 全部联调通过。

## 11. 更新记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v0.1 | 2026-12-01 | 首版；状态 In Progress。 |
| v0.1 更新 | 2026-12-01 | 修正共享 API User 来源分类；刷新至 Log 13183；补入 exceptionInfo 4000 规则、API02 简化、API01 托盘/SN 订单持久化与混合托盘 Mock；记录 API04 quantity 时间线及 IN26120100012 代理超时、Fingerprint、确认重发和 Picking 对账。保留所有原历史日志、请求/响应及提交记录，不改代码或业务数据。 |
| v0.1 更新 | 2026-12-01 | 追加五个回传 API 可配置读取超时的本地实现、模块版本、全量自动化回归与 8099 启动证据，并记录 API03 customer 缺省使用 API User 项目 owner 的映射；本节不增加真实 Ginlong 调用统计。 |

## 12. 2026-12-01 本地实现更新（非真实联调）

本节记录本地代码、Mock 自动化和运行环境状态，不计入 §2 的真实 Ginlong 调用次数，也不改变报告中 API Log 13183 的真实远端调用截止时间。

- 在现有 Ginlong API Settings 为 API02、API04、API06、API08、API10 增加独立的 `Timeout (Seconds)`；默认 60 秒、约束为正整数。连接超时固定 15 秒，读取超时按接口读取，保存后下一次发送立即生效；没有增加自动重试。
- Ginlong 模块版本为 `18.0.2.0.65`。在本地开发库 `odooce_karlrapp` 通过 ORM 核对模块为 installed，五个读取超时参数均为 `60`。
- 执行命令：`./venv/bin/python odoo-bin -c odoo.conf -d odooce_karlrapp -u ginlong_apis --test-tags /ginlong_apis --stop-after-init --log-level=test --http-port=8098 --gevent-port=8078 --logfile=/private/tmp/ginlong_callback_timeout_final_regression_8098.log`。结果：105 post-tests，0 failed，0 error；执行日志 `/private/tmp/ginlong_callback_timeout_final_regression_8098.log`；使用本地 Mock，不访问 Ginlong。
- Odoo 的测试 HTTP 拦截器将合法 Requests 双超时元组当成标量比较；测试层已增加仅放行 loopback Mock 的兼容处理。另将 API01 Receipt 集成测试中 SN/托盘夹具改为唯一值，避免本地历史 lot/package 污染。
- API03 `customer` 省略时改为使用 API User 关联 Project 的 `owner` 作为 `unload_company` 及 Ginlong 客户名称；API03 显式提供 customer 的既有收货方解析行为不变。该项已有 ORM 和真实 HTTP 回归断言，但不构成锦浪远端联调。
- 本地 Odoo 8099 已以当前工作区代码启动，`/web/login` 返回 HTTP 200。没有使用真实 Ginlong Endpoint、没有发送新的远端请求。
