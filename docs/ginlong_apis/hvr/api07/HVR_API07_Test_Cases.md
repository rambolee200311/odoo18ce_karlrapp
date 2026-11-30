# API07 产品档案 HVR 测试实例

> 本文件中的 22 个实例使用 2026-11-30 actionless Upsert 报文。对应 JSON/curl 位于 `test_data/payloads/` 和 `test_data/curl/`。新轮次尚未执行；历史执行记录保留在独立文件，不得把旧 Action 测试结果记作本轮结果。

## 通用操作

1. 按 [测试计划](HVR_API07_Test_Plan.md) 在本地 `odooce_karlrapp` 准备测试数据。由项目负责人或授权测试人员通过 HTTP 执行 curl，不调用真实 Ginlong。
2. 每次请求均应检查 HTTP 状态和完整 JSON。成功响应只含 `returnStatus`、`exceptionInfo`、`operationTime` 且为 `Y/OK`；错误须为符合各例预期的 V3.2 三字段响应。
3. 在 **WorldDepot → Ginlong APIs → 产品** 按 `owner + productCode` 查看产品；在 **WorldDepot → Ginlong APIs → API 日志** 核对请求、响应及系统记录的 Add/Edit。必要的幂等/货主计数通过 `verify_api07_hvr.py` 的 ORM 只读结果检查。
4. 所有请求体均不含 `action`。HVR07-02 中“重复”表示再次提交同一 Upsert 报文，不代表旧 Action=Add 重复拒绝。

## 案例

### HVR07-01：首次 Upsert 自动创建货主和产品

- 前置：`OWNER-AUTO` 不存在；执行 `payloads/hvr07_01.json` / `curl/hvr07_01.sh`。
- 预期：HTTP 200，三字段响应 `Y/OK`；创建一个货主档案、一个模板、一个货主变体，模板 `tracking=none`；API Log 类型为 Add。
- 证据：产品页按 `owner + productCode` 查到唯一结果；联系人和产品计数各为 1。

### HVR07-02：相同与变化报文再次 Upsert

- 前置：01 成功。先将 `hvr07_02.sh` 执行两次（与 01 相同），再执行 `hvr07_02_changed.sh`。
- 预期：三次均 HTTP 200、`Y/OK`；不新增货主、模板或变体；最后一次将名称和重量更新到变化报文值。日志类型按请求顺序为 Add、Edit、Edit，日志各自保留本次时间。

### HVR07-03：第二货主使用同一产品编码

- 前置：01 成功，Owner B 已由准备脚本建档；执行 `hvr07_03.json`。
- 预期：HTTP 200、`Y/OK`；为 Owner B 创建独立变体并复用同一模板，日志 Add；Owner A 的变体不变。

### HVR07-04：跨货主共享字段冲突

- 前置：03 成功；执行 `hvr07_04.json`，其 `productForm` 与已存在模板冲突。
- 预期：HTTP 200、`returnStatus=N`，错误码 BUS02；模板、两个货主变体及其原字段均不变，不新增产品。

### HVR07-05/06：产品形态及追踪方式

- 分别执行 `hvr07_05.json`、`hvr07_06.json`。
- 预期均为 HTTP 200、`Y/OK`、日志 Add；半成品/成品模板的 `tracking=serial`，分别只有一个模板及货主变体。

### HVR07-07/08：已有产品 Upsert 更新

- 准备脚本会通过业务服务建立 EDIT-NAME 基准产品。
- 执行 07 后，原模板/变体 ID 不变，名称和规格按报文更新，日志 Edit。
- 再执行 08，原 ID 不变，单位及可选属性按报文更新，日志 Edit。两次请求均不需要 `action`。

### HVR07-09：相同 Payload 重复 Upsert

- 对预置 EDIT-REPEAT 产品执行 `hvr07_09.sh` 两次。
- 预期两次均 `Y/OK`；产品 ID 和数量不变；两次 API Log 均为 Edit。不存在“Edit 目标缺失时拒绝”，若实际目标缺失，Upsert 应创建。

### HVR07-10/11：新单位及同键更新

- 先执行 10：未知 UoM 应自动加到标准 Unit 类别（因子为 1），新产品创建，日志 Add。
- 再执行 11：相同业务键变更名称/重量，HTTP 200、`Y/OK`，更新原模板/变体，日志 Edit；不得重复创建 UoM 之外的货主或产品档案。

### HVR07-12：非法 productForm

- 执行 `hvr07_12.json`。预期错误码 BUS06；没有产品模板/变体或成功幂等记录。

### HVR07-13–18：字段校验

| HVR | 报文 | 预期 |
|---|---|---|
| 13 | `hvr07_13.json` | 缺少 owner，REQ01 指出 owner |
| 14 | `hvr07_14.json` | owner 为 null，REQ01 指出 owner |
| 15 | `hvr07_15.json` | productCode 为空字符串，REQ01 指出 productCode |
| 16 | `hvr07_16.json` | productName 纯空格，REQ01 指出 productName |
| 17 | `hvr07_17.json` | productForm 为 null，REQ01 指出 productForm |
| 18 | `hvr07_18.json` | weight=`abc`，TYP01 指出 weight |

所有请求均不得新增产品；校验错误详情应可在 API Log 中查看。

### HVR07-19/20：VARCHAR 值与枚举类型

- 19：执行 `hvr07_19.json`。根据项目负责人已确认的处理，数字型 `productName=12345` 可接受并以文本 `12345` 保存，响应 `Y/OK`，日志 Add。
- 20：执行 `hvr07_20.json`。数字型 productForm 不属于合法枚举，返回 BUS06，且不新增产品。

### HVR07-21/22：访问控制

- 21：用脚本配置的无效 Token 执行 `hvr07_21.sh`；预期 HTTP 401、AUTH01，业务数据不变。
- 22：用有效但无有效 API User 项目资格的 Token 执行 `hvr07_22.sh`；预期按当前认证错误契约拒绝（AUTH02 / HTTP 403），业务数据不变。若真实响应与此不符，记录为差异，不自行改判。

## 人工记录

| HVR | 执行人/时间 | 实际 HTTP 响应 | ORM/UI 证据 | PASS/FAIL/BLOCKED |
|---|---|---|---|---|
| 01–22 | 填入 [执行记录](HVR_API07_Execution_Record.md) |  |  | NOT RUN |
