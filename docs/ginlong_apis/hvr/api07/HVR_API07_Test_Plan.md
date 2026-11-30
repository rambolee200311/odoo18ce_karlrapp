# API07 物料档案 HVR 测试计划

> **当前契约：** 2026-11-30 起 API07 采用 actionless Upsert。本文件与本轮生成的 Payload 使用新契约。执行记录中 2026-11-21 完成的 22 项是旧 Action 契约的历史结果，不作为本轮 Upsert HVR 证据。本轮 22 项状态均为 **NOT RUN**。

## 1. 范围与环境

- 只验收 Ginlong API07，不覆盖其他 API，也不重跑完整项目 HVR。
- 请求不含 `action`。服务按 `(owner, productCode)` 创建或更新产品；货主按 `owner` 编码自动创建或复用。
- 接口：本地 Odoo 基地址 + `POST /api/ginlong/TPL_Product_Master`；`Content-Type: application/json`；`Authorization: <access_token>`，不加 `Bearer`。
- 本地环境使用项目已有 `odoo.conf`、`venv` 和 `odooce_karlrapp`。人工请求地址及 Token 只能从本机 `.api07_hvr_upsert.env` 读取；禁止把凭据复制到记录或截图。
- 本轮数据前缀为 `HVR07-20261130-UPSERT`。旧轮次 `HVR07-20261119` 的产品、幂等和日志是历史数据；新准备/清理脚本只操作新前缀。
- `prepare_api07_hvr.py` 通过 ORM 创建专用测试用户、API User、货主 A/B、项目、单位及 Edit 基准产品；特意不预建 `OWNER-AUTO`，由 HVR07-01 验证 API07 自动创建货主。不得在准备前运行新轮次 reset，除非已确认并归档本轮证据。

## 2. 当前业务断言

1. `(owner, productCode)` 不存在时创建产品；存在有效产品时更新原模板/变体。相同报文再次提交也成功处理，不重复创建货主、模板或变体。
2. API Log 按实际业务分支记录 `Add` 或 `Edit`。一轮 HVR07-01 后连续执行 HVR07-02 的三次请求，预期日志依次为 `Add`、`Edit`、`Edit`。
3. 同 `productCode` 的货主变体共享一个模板，模板共享属性冲突仍按 `BUS02` 拒绝；`productForm` 及原有字段规则不变。
4. 已归档业务键按既有规则恢复并复用原变体；API07 失败响应仍只含 `returnStatus`、`exceptionInfo`、`operationTime`。
5. 自动化测试 PASS 不代表人工 HVR PASS。执行者在 [HVR_API07_Execution_Record.md](HVR_API07_Execution_Record.md) 为新轮次单独记结果；旧记录不覆盖。

## 3. 执行顺序与用例矩阵

先在项目根目录从现有虚拟环境执行准备脚本，再从 01 按序使用对应 JSON/curl。遇到失败先记录请求、响应和日志，不跳过依赖项，也不清理旧证据。

| 顺序 | HVR | 请求文件 | 主要预期 |
|---:|---|---|---|
| 1 | HVR07-01 | `hvr07_01.json` | 自动建货主并创建原材料产品；Add |
| 2 | HVR07-02 | `hvr07_02.json` 两次；再执行 `hvr07_02_changed.json` | 三次成功；只保留一个货主/模板/变体；Edit 更新原产品；日志 Add/Edit/Edit |
| 3 | HVR07-03 | `hvr07_03.json` | 第二货主新增同码变体；复用共享模板；Add |
| 4 | HVR07-04 | `hvr07_04.json` | 共享 `productForm` 冲突返回 BUS02；已有数据不变 |
| 5 | HVR07-05 | `hvr07_05.json` | 半成品创建，`tracking=serial`；Add |
| 6 | HVR07-06 | `hvr07_06.json` | 成品创建，`tracking=serial`；Add |
| 7 | HVR07-07 | `hvr07_07.json` | 更新预置 EDIT-NAME 产品；保持记录 ID；Edit |
| 8 | HVR07-08 | `hvr07_08.json` | 再更新单位、可选属性；保持记录 ID；Edit |
| 9 | HVR07-09 | `hvr07_09.json` 两次 | 同一预置产品两次均成功，记录不重复；Edit |
| 10 | HVR07-10 | `hvr07_10.json` | 新单位加入标准 Unit 类别并创建产品；Add |
| 11 | HVR07-11 | `hvr07_11.json` | 同键变更报文更新 HVR07-10 产品；Edit |
| 12 | HVR07-12 | `hvr07_12.json` | 非法 `productForm` 返回 BUS06，不创建产品 |
| 13–18 | HVR07-13–18 | 同编号 JSON | 缺失/null/空白必填项或 DECIMAL 非法值被拒绝，业务数据不变 |
| 19 | HVR07-19 | `hvr07_19.json` | `productName` 为 JSON number；按已确认决定保存为文本 `12345` |
| 20 | HVR07-20 | `hvr07_20.json` | 非法类型 `productForm` 返回 BUS06，不创建产品 |
| 21 | HVR07-21 | `hvr07_21.json` | 无效 Token 返回 HTTP 401；不产生货主/产品 |
| 22 | HVR07-22 | `hvr07_22.json` | Token 对应 API User 无项目资格，按认证契约拒绝；不产生货主/产品 |

每条请求预期成功时 HTTP 200，V3.2 响应仅有三字段。业务错误按 API07 错误契约返回 `returnStatus=N`；具体代码/消息在用例中核对。产品结果通过 Odoo 后台和 ORM 只读核对；API Log 应逐请求追加，实际 Add/Edit 类型应与业务记录变化一致。

## 4. 当前轮次状态

HVR07-01–22 均为 **NOT RUN**。准备数据、生成 Payload、自动化测试、历史旧 Action 轮次的人工 PASS 均不能替代本轮人工执行。
