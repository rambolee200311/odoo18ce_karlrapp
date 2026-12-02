# Ginlong API 联调报告 v0.1

| 项目 | 内容 |
|---|---|
| 报告状态 | **In Progress** |
| 联调起始日期 | 2026-11-30 |
| 远端联调日志统计截止时间 | 2026-12-01 16:23:29（Asia/Shanghai；API Log 13183 的 Request Time；最新已核实远端 Ginlong Log ID 13183） |
| 本地实现/自动化补充截至 | 2026-12-02；仅追加本地代码、Mock 和测试证据，不代表远端日志统计已更新 |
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
| API09 | 原统计窗口 4 条均为与 GLMOCK 流程关联的本地 Mock。新增 8099 本地 HTTP 验证 Log 15133–15136：重启前旧 Registry 的 15133/15134 失败；重启后 15135 对 8013 成功、15136 对未知 8010 返回 BUS01。均非 Ginlong 远端调用 | 本地 `KRWH → 8013` 编码已配置并通过 8099 HTTP 核验；真实测试 Endpoint 联调仍待执行 |
| API10 | 无日志 | 使用实际盘点结果回传测试 Endpoint，核对独立盘点数据来源 |

## 10. 当前总体判断

- **真实测试环境远端回传：** 本次经核实日志截止时，API02 7003 为 7 次（4Y、3N），API04 7003 为 7 次（4Y、1N、2 未知），合计 14 次（8Y、4N、2 未知）；旧地址另有 2 次超时。API06 于 12-02 的新增证据是本地 Mock 自动化，不计为 Ginlong 远端调用。一次成功不自动等于接口整体验收通过。
- **Ginlong 主动调用 Odoo 的入站：** 18 条可由 HVR/Mock 业务标记确认内部；109 条来源待确认。API User 110 的凭据已提供 Ginlong 获取 Token 使用，但也出现在内部 HVR 请求中，所以普通业务号需项目负责人结合业务号、时间及真实联调记录逐单确认。不得用 API User 名称、所属项目或 127.0.0.1 代替来源证明。
- **内部 Mock / 本地 HTTP：** API07/API01/API02/API04/API09 的 `GLMOCK-IN-A57820A` 连续业务流有本地请求/响应与库存查询日志，详见 §6.3；API09 本次编码识别验证见 §16。均不计入远端 7003 调用。
- **生产联调：** 没有访问 7004 正式环境的记录。
- **未决业务/技术事项：** API09 本地仓库编码已映射为 `KRWH → 8013`，但仍需在 Ginlong 测试 Endpoint 做远端联调；API04 早期 `quantity=3.0` 拒绝与后续成功响应不一致；API04 第一次超时经过本机 7897 代理，但运行时选用该代理的原因/具体延迟环节尚未由 Odoo、代理或锦浪日志共同确认；109 条入站请求来源仍待按实际业务记录确认。
- **总体状态：** **In Progress**。API02/API04 已有 7003 测试环境远端响应；其它接口仍按表中状态处理。不得据本报告宣称十个 API 全部联调通过。

## 11. 更新记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v0.1 | 2026-12-01 | 首版；状态 In Progress。 |
| v0.1 更新 | 2026-12-01 | 修正共享 API User 来源分类；刷新至 Log 13183；补入 exceptionInfo 4000 规则、API02 简化、API01 托盘/SN 订单持久化与混合托盘 Mock；记录 API04 quantity 时间线及 IN26120100012 代理超时、Fingerprint、确认重发和 Picking 对账。保留所有原历史日志、请求/响应及提交记录，不改代码或业务数据。 |
| v0.1 更新 | 2026-12-01 | 追加五个回传 API 可配置读取超时的本地实现、模块版本、全量自动化回归与 8099 启动证据，并记录 API03 customer 缺省使用 API User 项目 owner 的映射；本节不增加真实 Ginlong 调用统计。 |
| v0.1 更新 | 2026-12-01 | 追加 Outbound Order FIFO/指定托盘/SN 的原子预检与库存预留实现、7 项定向 Odoo 自动化结果及 8099 普通用户 UI/ORM 验证；按非真实联调分类，不改变真实 Ginlong 调用统计。 |
| v0.1 更新 | 2026-12-01 | 追加以 API Log 13178 实际入库库存为来源的 API03→UI Picking→API06/API08 本机 Mock 出库链、完整 Payload/响应、库存及 API09 核对；标明本地 WMS 标识查询通过、原始 Ginlong owner/warehouse 编码仍不匹配；不改变真实 Ginlong 调用统计。 |
| v0.1 更新 | 2026-12-02 | 补充 API06 操作人员来源修正：从关联 Picking 的 `user_id.login` 读取 `operator`，时间仍取 `date_done`；移除逐作业行操作人员/时间输入。记录当前 Picking 01049 ORM 数据、模块 18.0.2.0.67、定向 5 项及 Ginlong 全量 105 项 Mock/自动化通过；没有新增真实 Ginlong HTTP 调用，远端统计仍截止于 Log 13183。 |
| v0.1 更新 | 2026-12-02 | 增补 API09 仓库编码字段、`KRWH → 8013` 主数据及 8099 本地 HTTP 结果；逐条保留重启前旧 Registry 的失败 Log 15133/15134 与重启后通过/拒绝结果 Log 15135/15136；10 项定向自动化 0 failed/0 error。此项不计入真实 Ginlong 联调次数。 |

## 12. 2026-12-01 本地实现更新（非真实联调）

本节记录本地代码、Mock 自动化和运行环境状态，不计入 §2 的真实 Ginlong 调用次数，也不改变报告中 API Log 13183 的真实远端调用截止时间。

- 在现有 Ginlong API Settings 为 API02、API04、API06、API08、API10 增加独立的 `Timeout (Seconds)`；默认 60 秒、约束为正整数。连接超时固定 15 秒，读取超时按接口读取，保存后下一次发送立即生效；没有增加自动重试。
- Ginlong 模块版本为 `18.0.2.0.65`。在本地开发库 `odooce_karlrapp` 通过 ORM 核对模块为 installed，五个读取超时参数均为 `60`。
- 执行命令：`./venv/bin/python odoo-bin -c odoo.conf -d odooce_karlrapp -u ginlong_apis --test-tags /ginlong_apis --stop-after-init --log-level=test --http-port=8098 --gevent-port=8078 --logfile=/private/tmp/ginlong_callback_timeout_final_regression_8098.log`。结果：105 post-tests，0 failed，0 error；执行日志 `/private/tmp/ginlong_callback_timeout_final_regression_8098.log`；使用本地 Mock，不访问 Ginlong。
- Odoo 的测试 HTTP 拦截器将合法 Requests 双超时元组当成标量比较；测试层已增加仅放行 loopback Mock 的兼容处理。另将 API01 Receipt 集成测试中 SN/托盘夹具改为唯一值，避免本地历史 lot/package 污染。
- API03 `customer` 省略时改为使用 API User 关联 Project 的 `owner` 作为 `unload_company` 及 Ginlong 客户名称；API03 显式提供 customer 的既有收货方解析行为不变。该项已有 ORM 和真实 HTTP 回归断言，但不构成锦浪远端联调。
- 本地 Odoo 8099 已以当前工作区代码启动，`/web/login` 返回 HTTP 200。没有使用真实 Ginlong Endpoint、没有发送新的远端请求。

## 13. 2026-12-01 出库 Picking 库存分配（本地 WMS 验证，非真实联调）

本节是本地 `worlddepot` 出库库存分配改动及其自动化/UI 验证记录；不属于 Ginlong API 请求，不计入任何真实联调次数，也不改变 §9–§10 的远端接口结论。

- **实现范围：** Outbound Order 的 Create Picking 在创建记录前先对全部明细做库存预检。未指定托盘/SN 时按 `stock.quant.in_date, id` FIFO；指定托盘、SN 或两者时按指定库存精确筛选。预检扣除既有 `reserved_quantity`，并共享扣减本次订单各行的可用量。全行通过后，在 Savepoint 内创建一张 Outgoing Picking，逐 Quant 使用 Odoo ORM 库存预留；并发下实际预留不足会回滚整张 Picking。Create Picking 不扣物理库存，Validate 才过账。
- **定向自动化：** 数据库 `odooce_karlrapp`，命令见 [`outbound_picking_allocation.md`](outbound_picking_allocation.md)。2026-12-01 执行 `TestOutboundPickingAllocation` 共 7 项，7 项通过、0 failure、0 error；日志 `/private/tmp/worlddepot_outbound_allocation_test_final.log`。覆盖 FIFO、托盘/SN 精确选择、整托混装、拆托取 SN、SN/非 SN 混合、现有预留、同单重复分配、全行失败无部分记录、Validate 前后库存量及两个按钮入口。
- **普通用户 UI 验证：** 在 8099 使用专用 HVR 普通业务账号，通过 Outbound Orders 界面确认订单并点击 Create Picking。订单 `OO202612012069`（`UI-OUT-ALLOC-20261201-UIALLOC-02`）生成唯一 Picking `KRWH/KROUT/01043`，状态 Ready/assigned。ORM 核验 move line 为数量 1、Lot/SN `UI-OUT-ALLOC-SN-01-20261201-UIALLOC-02`、Package `UI-OUT-ALLOC-PALLET-20261201-UIALLOC-02`、源货位 `KRWH/KRStock`；同托盘另一 SN 留存。产品现存数量仍为 2、预留数量为 1，未执行 Validate。UI 截图及详细记录见前述技术说明。
- **运行环境：** 本地库中 `worlddepot` 安装版本 `18.0.0.8.3`，`ginlong_apis` 安装版本 `18.0.2.0.65`。测试后 8099 已重启并加载当前代码；应用日志 `/private/tmp/odoo_8099_outbound.log`。
- **初次界面诊断：** 重启 8099 前使用第一张临时单 `OO202612012068` 执行 Create Picking 后，发现 move line 未关联 Lot/SN；该结果未判通过。重启服务后使用新的隔离单完整复验，得到上列正确结果。初次单和 Picking `KRWH/KROUT/01042` 保留在本地开发库，未 Validate，未删除或回写库存；它不替代重启后证据。
- **接口分类：** 本节所有业务操作、测试和截图均在本地 Odoo 开发库完成，没有访问 Ginlong 测试/正式 Endpoint，也没有创建 Ginlong API Event/API Log。因此该结果是 WMS 库存分配的本地验证，不计入 API01–API10 真实远端联调状态。

## 14. 2026-12-01 实际入库库存驱动的 API03→API06→API08 Mock 出库链

**分类：内部测试 + 本机 Mock，不计入真实 Ginlong 联调次数。** API03 和 API09 通过内部 API User 调用本地 Odoo HTTP 入口；API06、API08 由 Odoo 业务按钮实际发送到 `127.0.0.1:18106` Mock。全程未访问 Ginlong 测试/正式地址。

### 14.1 实际入库来源及期初库存

- 来源 API Log：`world.depot.api.log,13178`，入库业务号 `IN26120100012`；对应 `world.depot.inbound.order` ID `3691`、单号 `IO202612013658`。
- 已完成 Incoming Picking：ID `2496`，`KRWH/KRIN/01525`，state=`done`，完成时间 `2026-12-01 08:18:10`。共 36 条 move line：SN 产品 `027602150008` 34 件；非 SN 产品 `2307080002` 400 件、`2351010003` 50 件。
- 期初库存依据 API09 本地 HTTP Log `14411`（早于本次出库）：`027602150008=34`、`2307080002=400`、`2351010003=50`。ORM 核对的库存货主为 `owner_id=742`，库位为 `KRWH/KRStock`。
- 托盘来源：SN 产品来自 `CPTP2611130852` 至 `CPTP2611130858`；非 SN 产品分别在 `IN26120100012-0001`（400 件）和 `IN26120100012-0002`（50 件）。产品追踪方式为 A=`serial`、B/C=`none`。

### 14.2 API03 创建出库订单

内部 API User `hvr_api07_manual`（API User ID `110`）经真实 HTTP 入口发送，`world.depot.api.log` ID `14410`，幂等记录 ID `12142`。业务唯一键 `GLMOCK-13178-OUT-20261201-01`。本请求未包含 API03 协议外的托盘/SN 选择字段；库存指定和 FIFO 选择在后续现有 Odoo 出库订单 Form 中完成。

请求：

```json
{
  "owner": "GINLONG",
  "action": "Add",
  "outboundOrderNo": "GLMOCK-13178-OUT-20261201-01",
  "warehouse": "9010",
  "businessType": "STANDARD",
  "remark": "Internal Mock outbound allocation from completed inbound log 13178",
  "details": [
    {
      "productCode": "027602150008",
      "productName": "Solis第6代混合储能三相50KW高压电池逆变器(21A)M0215EU+WLAN棒USB接口+CT接口+METER接口带外接METER组件+DRM功能+AFCI功能",
      "specificationModel": "S6-EH3P50K-H(21A)-M0215EU+WLUS+CMMT+DRMI+AFCI+Y001",
      "quantity": 6,
      "unit": "台",
      "net_wt_machine": 0,
      "net_wt_total": 0,
      "pack_qty": 6,
      "pallet_qty": 1,
      "pallet_len": 0,
      "pallet_wid": 0,
      "pallet_hgt": 0,
      "unit_vol": 0,
      "pack_unit": "台",
      "pack_wt": 0,
      "pallet_total_wt": 0,
      "total_vol": 0,
      "carton_wt_total": 0,
      "gross_wt_total": 0
    },
    {
      "productCode": "027602150008",
      "productName": "Solis第6代混合储能三相50KW高压电池逆变器(21A)M0215EU+WLAN棒USB接口+CT接口+METER接口带外接METER组件+DRM功能+AFCI功能",
      "specificationModel": "S6-EH3P50K-H(21A)-M0215EU+WLUS+CMMT+DRMI+AFCI+Y001",
      "quantity": 1,
      "unit": "台",
      "net_wt_machine": 0,
      "net_wt_total": 0,
      "pack_qty": 1,
      "pallet_qty": 1,
      "pallet_len": 0,
      "pallet_wid": 0,
      "pallet_hgt": 0,
      "unit_vol": 0,
      "pack_unit": "台",
      "pack_wt": 0,
      "pallet_total_wt": 0,
      "total_vol": 0,
      "carton_wt_total": 0,
      "gross_wt_total": 0
    },
    {
      "productCode": "027602150008",
      "productName": "Solis第6代混合储能三相50KW高压电池逆变器(21A)M0215EU+WLAN棒USB接口+CT接口+METER接口带外接METER组件+DRM功能+AFCI功能",
      "specificationModel": "S6-EH3P50K-H(21A)-M0215EU+WLUS+CMMT+DRMI+AFCI+Y001",
      "quantity": 1,
      "unit": "台",
      "net_wt_machine": 0,
      "net_wt_total": 0,
      "pack_qty": 1,
      "pallet_qty": 1,
      "pallet_len": 0,
      "pallet_wid": 0,
      "pallet_hgt": 0,
      "unit_vol": 0,
      "pack_unit": "台",
      "pack_wt": 0,
      "pallet_total_wt": 0,
      "total_vol": 0,
      "carton_wt_total": 0,
      "gross_wt_total": 0
    },
    {
      "productCode": "2307080002",
      "productName": "东鸿三相导轨式多功能智能仪表(带3个CT)",
      "specificationModel": "SDM630MCT(40mA)-3CT",
      "quantity": 5,
      "unit": "PCS",
      "net_wt_machine": 0,
      "net_wt_total": 0,
      "pack_qty": 5,
      "pallet_qty": 1,
      "pallet_len": 0,
      "pallet_wid": 0,
      "pallet_hgt": 0,
      "unit_vol": 0,
      "pack_unit": "PCS",
      "pack_wt": 0,
      "pallet_total_wt": 0,
      "total_vol": 0,
      "carton_wt_total": 0,
      "gross_wt_total": 0
    },
    {
      "productCode": "2351010003",
      "productName": "逆变器4芯接口转采集器USB接口转接头",
      "specificationModel": "20210301001-A",
      "quantity": 10,
      "unit": "个",
      "net_wt_machine": 0,
      "net_wt_total": 0,
      "pack_qty": 10,
      "pallet_qty": 1,
      "pallet_len": 0,
      "pallet_wid": 0,
      "pallet_hgt": 0,
      "unit_vol": 0,
      "pack_unit": "个",
      "pack_wt": 0,
      "pallet_total_wt": 0,
      "total_vol": 0,
      "carton_wt_total": 0,
      "gross_wt_total": 0
    }
  ]
}
```

响应（本地 Odoo HTTP 200）：

```json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-01 10:47:34"}
```

结果：创建 Outbound Order ID `2100`（`OO202612012077`），关联 WMS owner ID `742`、Ginlong owner 记录 ID `2892`，订单行 ID `2174–2178`，数量依次为 A=`6/1/1`、B=`5`、C=`10`，总出库需求 23 件。创建 API03 订单未改变库存。

### 14.3 通过 Odoo UI 分配库存并完成唯一一张 Picking

使用专用开发测试操作员 `hvr.ginlong.outbound.13178`（Odoo User ID `397`）。在 Outbound Order `OO202612012077` 的 Products 页保存选择，执行 Check Available、Confirm、Create Picking；随后在唯一的 Picking Form 执行 Validate。未用 ORM、Shell 或直接业务方法替代界面操作。

| 出库行 | 产品/数量 | 选择及实际来源 | Done move line 结果 |
|---|---|---|---|
| 2174 | SN 产品 A ×6 | 指定整托 `CPTP2611130858` 及该托 6 个 SN | 6 条 SN move line；来源与结果 package 都为 `CPTP2611130858`，整托库存离开 |
| 2175 | SN 产品 A ×1 | 指定托盘 `CPTP2611130853` 及 SN `105305D26A230177,MFA2610L010,1,027602150008,M0215` | 精确分配该 SN；来源托盘保留在作业记录，拆托后结果 package 为空 |
| 2176 | SN 产品 A ×1 | 未指定托盘/SN | FIFO 分配 SN `105305D26A230197,MFA2610L010,1,027602150008,M0215`，来源托盘 `CPTP2611130857` |
| 2177 | 非 SN 产品 B ×5 | 未指定托盘/SN | FIFO 从 `IN26120100012-0001` 分配 5 件 |
| 2178 | 非 SN 产品 C ×10 | 指定托盘 `IN26120100012-0002`，未指定 SN | 从指定托盘精确分配 10 件 |

Picking ID `2818`，单号 `KRWH/KROUT/01048`，operation type `KarlRapp-WH: Delivery Orders`，state=`done`，完成时间 `2026-12-01 10:57:53`（Odoo 服务器时间）。全单只有这一张 Outgoing Picking、10 条 move line。整托 `0858` 已全部出库；拆托行记录了来源托盘，剩余库存继续留在原托盘，符合本项目拆托业务，不判作托盘追溯断链。

API06 使用的操作人/时间在 Picking 的 Ginlong 回传数据页经 UI 持久化：10 条 move line 均为操作人 `hvr.ginlong.outbound.13178`、操作时间 `2026-12-01 10:55:00`（服务器时间）。保存后通过 ORM 逐行确认均已写入。页面截图：[API06 Picking 回传数据页](evidence/api06_picking_ginlong_fields.png)。

### 14.4 库存变化与 API06 备货完成回传

库存按 `owner_id=742`、`KRWH/KRStock` 汇总。Create Picking 后仅有预留；实际数量只在 Validate 时变化。API06、API08 均未产生库存副作用。

| 产品编码 | Validate 前实际数量 | Picking 预留量 | Validate 后实际数量 | API06 后 / API08 后 |
|---|---:|---:|---:|---:|
| `027602150008`（SN） | 34 | 8 | 26 | 26 / 26 |
| `2307080002`（非 SN） | 400 | 5 | 395 | 395 / 395 |
| `2351010003`（非 SN） | 50 | 10 | 40 | 40 / 40 |

Validate 后未发货托盘库存：SN A：`CPTP2611130852=4`、`0853=3`、`0854=4`、`0855=4`、`0856=6`、`0857=5`；`0858` 已无在库数量。非 SN B：托盘 `IN26120100012-0001=395`；非 SN C：托盘 `IN26120100012-0002=40`。API06 及 API08 后上述数据相同，预留量为 0。

API06 从 Done/outgoing Picking 实际作业行生成 Payload。发出前已将 Endpoint 临时设置为本机严格 Mock，API Log `14412`、API Event `12143` 均成功；Event attempt_count=`1`。Mock 捕获文件 [`outbound_received.jsonl`](hvr/project_flow/test_data/outbound_received.jsonl) 本轮新增第 25 行，请求方法 POST、Content-Type `application/json`、Mock HTTP 200，字段校验通过。

API06 请求 Payload：

```json
{
  "owner": "GINLONG",
  "action": "CREATE",
  "outboundOrderNo": "GLMOCK-13178-OUT-20261201-01",
  "palletQty": "5",
  "totalWeight": "0",
  "snList": [
    {"productSN":"105305D26A230177,MFA2610L010,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130853","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A230197,MFA2610L010,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130857","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"2307080002","quantity":5.0,"palletCode":"IN26120100012-0001","productCode":"2307080002","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"2351010003","quantity":10.0,"palletCode":"IN26120100012-0002","productCode":"2351010003","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A240053,MFA2609L015,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A240033,MFA2609L015,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A240052,MFA2609L015,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A240054,MFA2609L015,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A230153,MFA2610L010,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"},
    {"productSN":"105305D26A230124,MFA2610L010,1,027602150008,M0215","quantity":1.0,"palletCode":"CPTP2611130858","productCode":"027602150008","operator":"hvr.ginlong.outbound.13178","operationTime":"2026-12-01 10:55:00"}
  ]
}
```

Mock 响应及 API Log `14412` 的 `response_data`：

```json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-01 19:06:02"}
```

`palletQty="5"` 对应本次出库 move line 中 5 个不同的来源 Package；`totalWeight="0"` 来自相关产品档案 Ginlong 重量均为 0 的现有数据。非 SN 产品按协议既定方式以 `productCode` 填充 `productSN`，数量为实际出库数量 5、10；序列号保持原始完整字符串。

### 14.5 离仓确认及 API08 发货完成回传

在 Outbound Order `OO202612012077` 的 Ginlong 回传数据页点击“确认离仓并回传锦浪：发货完成”。API Log `14413`、API Event `12144` 成功，Mock 捕获文件本轮新增第 26 行；Mock HTTP 200，字段校验通过。

API08 请求 Payload：

```json
{"outboundOrderNo":"GLMOCK-13178-OUT-20261201-01","action":"CREATE","shipmentConfirmed":"Y"}
```

Mock 响应：

```json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-01 19:06:33"}
```

ORM 复核订单 status=`outbound`、state=`confirm`；关联 Picking 仍只有 ID `2818`，没有创建第二张 Picking。API08 未生成库存移动；物理库存仍为 A=26、B=395、C=40。

### 14.6 API09 出库后库存查询与编码限制

使用内部 API User `110` 生成的短期 Token，经本地 API09 HTTP 路由调用；Token 调用后已通过 ORM 删除，不在报告中保存凭据。

按开发库实际 WMS 库存货主及本地仓库编码查询：

```json
{"owner":"HVR07-20261119-OWNER-A","warehouse":"KRWH"}
```

本地 Odoo HTTP 200 响应及 API Log `14414`：

```json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-01 11:07:42","owner":"HVR07-20261119-OWNER-A","warehouse":"KRWH","inventoryList":[{"productCode":"021007040050","quantity":5.0},{"productCode":"024301110073","quantity":6.0},{"productCode":"027602150008","quantity":26.0},{"productCode":"2307080002","quantity":395.0},{"productCode":"2351010003","quantity":40.0}]}
```

其中本次出库三种产品结果与 ORM 实际物理库存一致。作为编码差异诊断，又按来源 API01 Log `13178` 原始 owner/warehouse 值调用 API09：

```json
{"owner":"GINLONG","warehouse":"9010"}
```

本地 Odoo HTTP 200 响应及 API Log `14415`：

```json
{"returnStatus":"N","exceptionInfo":"BUS01: API09 warehouse code must match exactly one configured Odoo warehouse","operationTime":"2026-12-01 11:10:10"}
```

再以 Ginlong owner code 配本地仓库代码核对：

```json
{"owner":"GINLONG","warehouse":"KRWH"}
```

本地 Odoo HTTP 200 响应及 API Log `14416`：

```json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-01 11:10:10","owner":"GINLONG","warehouse":"KRWH","inventoryList":[]}
```

原因由 ORM 关系核实：来源请求中的 Ginlong owner code `GINLONG` 匹配 `res.partner` ID `2892`；实际库存 Quant 的 `owner_id` 是 WMS partner ID `742`，其编码为 `HVR07-20261119-OWNER-A`。来源请求仓库 code `9010`，而现有 Odoo `stock.warehouse.code` 是 `KRWH`。当前冻结 API09 方案要求 owner、warehouse 按编码精确匹配并隔离未知值，不能用唯一仓库假设或名称回退。因此 API09 用本地 WMS owner/warehouse 标识可正确核对数量，但用来源 Ginlong 标识尚不能贯通；这是现有主数据/编码对应 Open Item，本次不猜测映射、不修改 API09 代码。

### 14.7 结论、证据边界及环境恢复

- **API03 → UI Create Picking/Validate → API06 Mock → API08 Mock：PASS（内部 Mock 业务链）。** 请求/响应、ORM 业务记录、库存变化和 Mock HTTP 次数相互一致；仅创建一张 Outgoing Picking。
- **API09 本地 WMS 标识查询：PASS。** API09 返回物理量 A=26、B=395、C=40；没有扣除预留量，本次验证末尾 reserved quantity 均为 0。
- **API09 用来源 API01 的 Ginlong 编码：BLOCKED。** owner/warehouse 标识不匹配现有 WMS stock owner/warehouse code；不得将本地 WMS 标识查询结果说成 Ginlong 原始编码已联调通过。后续需按既有项目规则确认编码对应，不在本次新增映射逻辑。
- **API Log/Event：** API03 Log `14410`、Event `12142`；API06 Log `14412`、Event `12143`；API08 Log `14413`、Event `12144`；API09 Log `14414–14416`。Mock 在原 24 行基础上只新增 API06、API08 两条请求；未重复发送。
- **Mock Endpoint 恢复：** API06/API08 配置均恢复为测试环境既有地址 `http://43.114.12.229:7003/API/WMS_JSON/TPL_Picking_Completed`、`http://43.114.12.229:7003/API/WMS_JSON/TPL_Shipment_Completed`，ORM 读回与测试前快照一致。回传期间实际请求均只发往 `127.0.0.1:18106`，恢复后未向 7003/7004 发送请求。
- **清理：** 本轮 API09 临时 Token 调用后已删除；此前 API03 的短期测试 Token ID `1069` 已清理。Endpoint 快照及临时密码文件已删除。出库订单、Picking、API Log/Event、Mock 捕获记录和库存均保留。
- **真实联调统计不变：** 本节记录的 API03、API06、API08、API09 均属于内部测试/本地 Mock，不计入真实 Ginlong 统计；此前 §9–§10 的真实调用统计未重算。

## 15. 2026-12-02 API06 操作人员来源调整（本地实现与 Mock 验证）

**分类：本地实现 + Odoo 自动化/本机 Mock，不计入真实 Ginlong 联调次数。** 本次未向 `43.114.12.229:7003` 或 `:7004` 发送请求，未改变 §2 远端调用数及 API06 的真实联调状态。

### 15.1 问题与调整

- 出库订单 `RDN26120100001` 关联 Done/outgoing Picking `KRWH/KROUT/01049`。此前 API06 要求每条 `stock.move.line.ginlong_operator_code` 非空，因此即使实际 Picking 已完成、但逐行字段为空，按钮仍在发送前报“缺少 Ginlong 操作人员编码”；该检查阻止了 HTTP 请求。
- 按项目负责人决定，API06 不再要求业务用户逐行录入 Ginlong 操作人员或操作时间。Payload 的每条 `operator` 改为读取关联 `stock.picking.user_id.login`（Picking 现有负责人登录名）；`operationTime` 继续读取所属 Picking 的 `date_done`。
- 实际 Odoo 字段为 `stock.picking.user_id`（界面标签 Responsible/负责人），不是 `write_uid`，也不是回传按钮用户。ORM 只读检查 Picking `KRWH/KROUT/01049`：`state=done`、`user_id.login=22143226@qq.com`、`date_done=2026-12-02 01:20:26`。因此该单在新的 API06 Payload 中可直接使用已有 Picking 数据，不必编辑每条作业行。
- Ginlong Picking Notebook 已移除 `ginlong_operator_code` 和 `ginlong_operation_time` 两个逐行输入项。既有字段和历史值保留，但当前 API06 不再读取它们；Picking Form 原有负责人字段继续作为取值来源。

### 15.2 验证与交付

| 验证 | 实际结果 | 证据 |
|---|---|---|
| API06 定向 Odoo 用例 | 5 post-tests，0 failed，0 error | `/private/tmp/api06_operator_pick_owner_20261202.log`；覆盖 Payload 负责人来源、空逐行字段仍可回传、真实回传按钮到本机 Mock、重复回传交互及同一 Picking 的 `date_done` |
| Ginlong 模块全量回归 | 105 post-tests，0 failed，0 error | `/private/tmp/api06_operator_pick_owner_20261202_full.log` |
| ORM 页面检查 | Picking 回传页不再含逐行 `ginlong_operator_code`/`ginlong_operation_time` 输入；示例 Picking 负责人、完成状态和完成时间均存在 | 本地 Odoo Shell ORM 输出；只读，没有修改业务记录 |
| 部署检查 | `ginlong_apis` installed/latest 均为 `18.0.2.0.67`；8099 `/web/login` 返回 HTTP 200 | 本地 Odoo ORM 和 HTTP 检查；服务恢复运行 |
| Git 记录 | `91eb632 Use picking responsible for API06 operator` 已推送至 `origin/main` | `main` 与 `origin/main` 同步 |

本次成功仅证明 API06 在本地从现有 Picking 负责人和 `date_done` 生成 Payload、并可通过按钮发送到测试 Mock；不证明 Ginlong 接受 Odoo 登录名作为其 `operator` 编码。当前 Picking 的 `user_id.login` 按已批准的取值决定发送；若锦浪在真实联调中要求独立员工编码，再依据其反馈更新协议映射。真实 API06 联调状态仍为待联调。

## 16. 2026-12-02 API09 Ginlong 仓库编码（本地实现及 HTTP 验证）

**分类：本地实现 + 8099 本机 HTTP/自动化测试，不属于 Ginlong 远端联调。** API User 使用的临时 Token 由 Codex 本地验证脚本通过 ORM 创建并在请求后删除；这两次请求不是 Ginlong 发起。API Log 本身没有保存 API User 字段，不能从 `create_uid=OdooBot` 或请求源 IP推断外部调用者；本节分类依据是本地验证脚本的实际执行记录。未使用真实 Ginlong Endpoint。

### 16.1 编码规则与实现

- 项目负责人确认：现有 Odoo 仓库 `KRWH` 对应 Ginlong 仓库编码 `8013`。该事实已加入项目根目录 `AGENTS.md`。
- `ginlong_apis` 在既有 `stock.warehouse` 上增加可选 `ginlong_warehouse_code`（Char，40）；非空值唯一，输入值去除首尾空白。仓库表单将此字段显示在 Odoo 内部 Warehouse Code 附近；原生 `code` 未改。
- API09 只用 `ginlong_warehouse_code` 匹配请求 `warehouse`，响应回传同一 Ginlong 编码。未知编码返回 `BUS01` 并明确指出未配置的编码；不回退使用 Odoo 内部 `code`。owner 匹配、实际物理库存数量、货主隔离及只读规则保持不变。
- 本地开发库通过 ORM 设置 `stock.warehouse` ID 1：`name=KarlRapp-WH`、Odoo `code=KRWH`、Ginlong `ginlong_warehouse_code=8013`；唯一匹配数为 1。

### 16.2 API09 定向测试

| 验证 | 实际结果 | 证据 |
|---|---|---|
| Odoo 自动化定向测试 | 10 post-tests，0 failed，0 error | `/private/tmp/ginlong_api09_warehouse_targeted_20261202.log`。覆盖物理库存/只读、标准 Picking、未知 owner、owner+warehouse 交叉隔离、字段校验、内部仓库码不得回退、可选/空白规范化/唯一约束、真实路由日志、未知 Ginlong 仓库 HTTP 错误和 API09 限流 |
| Python/XML 检查 | PASS | `wms_extensions.py`、`services.py`、测试文件 `py_compile`；仓库视图 XML 由 lxml 解析；`git diff --check` 通过 |
| 字段与仓库 Form View | PASS | ORM 显示 `ginlong_warehouse_code` 为 Char(40)；合并后的 `stock.warehouse` Form View 包含该字段；KRWH→8013 唯一匹配 |
| 本地模块状态 | PASS | `ginlong_apis` installed/latest 均为 `18.0.2.0.68`；8099 `/web/login` HTTP 200，重启后 Registry 加载当前代码 |

### 16.3 8099 实际 HTTP 请求/响应

请求目标为本地 `POST /api/ginlong/TPL_Stock_Query`，Header 认证凭据不写入报告。调用由本地脚本发起，使用短期临时 Token；Token 已在请求后通过 ORM 删除。每次请求都有独立 API Log：

**Log 15135：已配置编码 `8013`**

请求：

~~~json
{"owner":"GINLONG","warehouse":"8013"}
~~~

响应：

~~~json
{"returnStatus":"Y","exceptionInfo":"OK","operationTime":"2026-12-02 03:04:05","owner":"GINLONG","warehouse":"8013","inventoryList":[]}
~~~

结果：HTTP 200 / `returnStatus=Y`；请求与响应均使用 Ginlong 仓库编码 `8013`。该 owner 在该仓库当前没有可返回库存，因此 `inventoryList=[]`；这只验证编码映射及响应字段，不构成远端真实库存联调。

**Log 15136：不存在的编码 `8010`**

请求：

~~~json
{"owner":"GINLONG","warehouse":"8010"}
~~~

响应：

~~~json
{"returnStatus":"N","exceptionInfo":"BUS01: 锦浪仓库编码 8010 未配置","operationTime":"2026-12-02 03:04:05"}
~~~

结果：HTTP 200 / `returnStatus=N`；未返回 `inventoryList`，也没有匹配其他仓库的库存。

### 16.4 旧 Registry 失败证据与状态边界

- 首次在 8099 请求 `8013`、`8010` 时，在线进程尚未重载新 Registry：Log 15133/15134 均返回旧通用错误 `API09 warehouse code must match exactly one configured Odoo warehouse`。本地 Odoo 自动化测试当时已通过，但实际服务仍加载旧代码；此失败证据保留。
- 按原配置重启 8099 后再次请求，Log 15135/15136 得到上列新行为。没有删除或覆盖前两条失败日志。
- 本地 Odoo 版本与 HTTP 证据只能证明 API09 在当前开发环境执行已确认的编码映射；锦浪测试地址 `:7003` 的真实调用及生产 `:7004` 均未访问。API09 的 Ginlong 远端联调仍待执行；本地 Mock/HTTP 结果不计入真实联调次数。

## 17. 入库、出库 Picking 明细的 owner 完整性核对

**检查方式：** 2026-12-02 使用本地开发库 `odooce_karlrapp` 的 Odoo ORM 只读检查全部关联入库/出库订单的 Picking、订单 `owner` 及 `stock.move.line.owner_id`；未修改数据，也未执行测试。

### 17.1 入库

- 创建 Receipt 的 `world.depot.inbound.order.action_create_stock_picking` 将订单 `record.owner` 写入新建 `stock.picking.owner_id`。
- 该方法创建 `stock.move.line` 时没有逐行直接传 `owner_id`。Odoo 在 Picking 完成入库时，会将 Picking 的 `owner_id` 写到其 move lines，再完成库存移动。因此，已验证的**完成态**入库明细具有 owner；尚未 Validate 的 Receipt 在过账前不应只凭 Picking 表头推断 move line 已经有 owner。
- ORM 全量结果：14 张关联入库 Picking（14 张 Done），共 87 条 move line；Done 行中 owner 缺失 0 条、与订单 owner 不一致 0 条、订单无 owner 0 张。
- 示例：入库单 `IO202612013658` / Picking `KRWH/KRIN/01525`，订单和 Picking owner 均为 ID 742（`HVR07-20261119 测试货主 A`），36 条 move line 的 `owner_id` 全部为 ID 742。`IO202612013657` / `KRWH/KRIN/01524` 的 7 条明细同样全部为订单 owner ID 3081（`2110`）。

### 17.2 出库

- 当前 Create Picking 入口 `action_create_picking_PICK` 使用库存分配方法；分配时以 `stock.quant.owner_id` 调用 Odoo `_update_reserved_quantity`，由实际被预留库存的 owner 传到 move line。出库 Picking 表头本身没有从出库订单设置 `owner_id`；核对样本中的出库 Picking 表头 `owner_id` 为空，但其明细行 owner 均已填写。
- ORM 全量结果：12 张关联出库 Picking、28 条 move line；其中 10 张 Done（26 行）、2 张 `assigned`（2 行）。全部 move line 均有 `owner_id`，且与各自出库订单 owner 一致；缺失 0 条、不匹配 0 条、订单无 owner 0 张。
- 示例：出库单 `OO202612022078` / Picking `KRWH/KROUT/01049` 的订单 owner 为 ID 742；Picking 表头 owner 为空，但 2 条 Done move line 均为 ID 742。`OO202612012077` / Picking `KRWH/KROUT/01048` 的 10 条 Done 明细也全部匹配订单 owner ID 742。
- **代码边界：** 当前候选库存查询按产品、库位、托盘和 Lot/SN 过滤，未显式再按订单 owner 过滤 Quant；move line owner 因而来自所选 Quant。现有 12 张 Picking 的结果都与订单 owner 相同，但实现没有额外断言“候选 Quant 的 owner 必须等于订单 owner”。如果该条件是必须的跨货主保护，需另行确认并补充分配过滤/校验；本次仅记录现状，不修改代码。

### 17.3 结论

- 对当前数据库已生成的出入库作业明细，`stock.move.line.owner_id` 均完整，且与订单 owner 一致。
- 入库通过订单 owner → Picking owner → Done 时 move line owner 传递；出库通过已分配 Quant 的 owner → move line 传递。两条路径的实现方式不同。
- 出库 Picking 表头 owner 为空不等于出库明细 owner 缺失；但若验收要求 Picking 表头也必须填 owner，或要求出库分配逻辑强制限定订单 owner，现有证据不能视为已满足，需另行明确验收要求。
