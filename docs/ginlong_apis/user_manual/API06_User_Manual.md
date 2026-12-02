# API06 备货完成操作手册

适用对象：Odoo 仓库/订单操作人员。此手册描述真实业务页面操作；用户不需要查看或编辑原始 JSON。

## 1. 用途与操作时机

根据出库订单对应的实际出库作业回传备货完成数据。项目采用一步出库：一张订单只完成一张出库 Picking。API06 发送该已完成作业的数据，不另建 Picking，也不重复扣减库存。

## 2. 操作前置条件

管理员在 Settings → Ginlong APIs 为对应 API 配置完整接收 URL，路径使用 V3.2 对应 Object ID。回传通过 HTTP POST、application/json 发送。操作人员不需要手工组装 JSON，也不应直接调用回传 URL。

- API03 已创建出库订单；该订单关联的唯一一张出库 Picking 已完成并为 Done；API06 Endpoint 已配置。

## 3. 菜单与页面

业务菜单路径：WorldDepot → Outbound → Orders。

打开单据后进入“Ginlong 回传数据” Notebook。页面显示只读回传状态、最近回传时间和最近错误；实际数据仍来自现有订单、Picking 或实盘结果。

## 4. 操作步骤

1. 进入 WorldDepot → Outbound → Orders，搜索并打开出库订单。
2. 按现有一步出库流程点击 Create Picking，完成这张关联的出库 Picking，并点击 Validate。实际库存只在这张 Picking 过账时减少。
3. 打开 Ginlong 回传数据页，系统自动读取当前出库订单关联且已完成的出库 Picking。
4. 在关联 Picking 上确认负责人已正确设置。API06 自动使用该 Picking 负责人的登录名作为 `operator`，并使用已完成 Picking 的 Effective Date 作为 `operationTime`；无需在作业行逐条录入 Ginlong 人员编码或时间。产品、SN、数量、托盘不在此重复录入。
5. 核对实际托盘数和重量汇总。托盘数自动按实际 package 去重；重量按产品 Ginlong 重量乘实际备货量计算。只有确需修正时才启用人工托盘数/毛重覆盖，并保存。
6. 返回出库订单 Ginlong 回传数据页，点击“回传锦浪：备货完成”。

## 5. 业务结果与库存影响

接收端确认后界面显示本次回传结果；物理库存保持在 Picking 完成后的数量，API06 不产生额外库存移动。

## 6. 回传内容核对

业务用户无需打开 JSON 编辑器。管理员/接口人员可在 Ginlong APIs → API 日志核对本次发送的数据和结果。

核对当前出库订单号、实际托盘数、总重量及实际备货明细。明细从该订单 Done Picking 的实际作业行读取；非 SN 产品以产品编码标识，并回传实际数量。托盘数/重量字段按当前接口映射发送。

## 7. 成功、失败与重复回传

- 成功时页面显示本次回传结果；订单/作业记录上的只读“最近成功、时间、错误”区域可查看最近状态。必要时刷新并重新打开单据读取最新值。
- 每次实际 HTTP 请求均追加一条 API 日志；查看路径为 Ginlong APIs → API 日志，按 API 编号、业务单号或状态搜索。历史日志保留。
- 失败时先看页面错误和 API 日志详情，再修正 Endpoint 或源业务记录；保存后重新执行对应回传按钮。若提示缺少负责人登录名，在 Picking 上补齐负责人后重试；操作时间来自 Picking Effective Date。
- 当前 Payload 已成功回传时再次点击会显示历史成功信息及重复处理提示；结果未知时会提示接收方可能已处理。点击“确定重复回传”才会对所选范围实际 POST；点击“不重复回传”不发送。多 Picking 时默认“仅回传未成功项”，也可选择“回传全部”。明确失败无需确认即可重试。修正 Endpoint、Picking 负责人或业务数据并保存后，再点击按钮。每次实际发送均追加 API Event 和 API Log。

- Ginlong `exceptionInfo` 可包含最多 4000 个字符；超过上限时保留前 3997 个字符并追加 `...`；完整错误详情和完整原始响应保存在 API 日志中，管理员可在日志详情中查看。

- **回传结果判定：** `returnStatus=Y` 表示成功，`returnStatus=N` 表示失败；`exceptionInfo`、`operationTime` 缺失、null 或空字符串不改变结果。`returnStatus` 缺失/非法、响应无法解析或不是 JSON 对象时显示“结果未知”，按页面提示确认后再重试。页面、API Event 与 API Log 使用同一结果分类；API Log 保留原始响应正文供管理员查看。

## 8. 操作页面截图

![出库订单的 API06 汇总字段与回传入口。](screenshots/api06_outbound_callback.png)

> 截图来自实际 Odoo 业务页面。订单号、货主、产品、托盘及其他测试标识已遮盖；界面字段和按钮保持可见。
## 管理员 Endpoint 与响应超时设置

管理员可在 **WorldDepot → Ginlong APIs → API 设置** 分别配置本接口的 `Timeout (Seconds)`。默认 60 秒，必须为正整数；保存后后续回传立即生效，无需重启服务。HTTP 连接超时固定为 15 秒，页面配置仅控制连接建立后等待 Ginlong 响应的读取时间。

超时不会自动重发。若系统提示“结果未知”，接收方可能已经处理请求；请先核对 Ginlong 侧结果，再按确认窗口选择是否实际重复回传。明确失败可按现有流程重试。
