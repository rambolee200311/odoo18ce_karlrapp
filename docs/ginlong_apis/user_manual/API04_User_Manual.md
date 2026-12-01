# API04 入库完成操作手册

适用对象：Odoo 仓库/订单操作人员。此手册描述真实业务页面操作；用户不需要查看或编辑原始 JSON。

## 1. 用途与操作时机

将已完成的实际入库 Picking 数据回传给 Ginlong。项目采用一步入库：每张订单完成一张入库 Picking。只有 Picking 验证为 Done 时库存才增加；API04 只读取已完成作业并发送，不再次改库存。

## 2. 操作前置条件

管理员在 Settings → Ginlong APIs 为对应 API 配置完整接收 URL，路径使用 V3.2 对应 Object ID。回传通过 HTTP POST、application/json 发送。操作人员不需要手工组装 JSON，也不应直接调用回传 URL。

- 入库订单已确认；API04 Endpoint 已配置；当前订单关联一张实际入库 Picking，且 Picking 已验证为 Done。

## 3. 菜单与页面

业务菜单路径：WorldDepot → Inbound → Orders。

打开单据后进入“Ginlong 回传数据” Notebook。页面显示只读回传状态、最近回传时间和最近错误；实际数据仍来自现有订单、Picking 或实盘结果。

## 4. 操作步骤

1. 进入 WorldDepot → Inbound → Orders，打开入库订单。
2. 在订单 Products 页签核对托盘行的 Pallet No 和产品汇总数量。打开托盘行，在 Products of A Pallet 中核对产品、数量及 Serial Number；一个 SN 管理产品可能显示多行，每行对应一件产品。
3. 点击订单上的 Create Receipt 建立其关联的唯一入库 Picking；不要手工新建无关联单据，也不创建第二次入库 Picking。Receipt 从订单托盘号、产品行、数量和 Serial Number 自动准备作业行，不依赖 API Log 或原始请求内容。
4. 先逐项对照实际到货；若实收与预报不同，只按现场实际结果修正 Picking Operations。创建 Receipt 后库存不增加；保存后仅点击一次 Validate，完成这一张入库 Picking。对于 API01 未提供托盘/SN 预报的订单，继续使用现有 WMS 实际作业录入流程。
5. 回到入库订单的 Ginlong 回传数据页。API04 会自动查找与当前订单关联且状态为 Done、作业类型为入库的 Picking，不需要手工选择。
6. Picking 完成时系统自动记录实际确认人和完成时间；不需要逐条补录 SN 操作人或时间。
7. 核对作业单列表状态为 Done、实际确认人及完成时间已记录；点击“回传锦浪：入库完成”。

## 5. 业务结果与库存影响

Ginlong 收到本次 Done Picking 的实际收货行。API01 预报用于建立 Receipt 初始作业行，但 API04 Payload 仍从已完成 Picking 读取；若作业时有修正，以最终实际入库记录中的托盘、SN 和数量为准。API04 不创建 Picking，不改变已过账库存。

## 6. 回传内容核对

业务用户无需打开 JSON 编辑器。管理员/接口人员可在 Ginlong APIs → API 日志核对本次发送的数据和结果。

示例结构：owner、action=CREATE、inboundOrderNo、snList。snList 从实际 Picking 作业行生成，包含 productSN、quantity、palletCode、productCode、operator、operationTime。非 SN 产品使用 productCode 作为 productSN，quantity 是实际数量。

## 7. 成功、失败与重复回传

- 成功时页面显示本次回传结果；订单/作业记录上的只读“最近成功、时间、错误”区域可查看最近状态。必要时刷新并重新打开单据读取最新值。
- 每次实际 HTTP 请求均追加一条 API 日志；查看路径为 Ginlong APIs → API 日志，按 API 编号、业务单号或状态搜索。历史日志保留。
- 失败时先看页面错误和 API 日志详情，再修正 Endpoint 或源业务记录；保存后重新执行对应回传按钮。
- 相同 Picking/报文已成功回传时点击按钮会显示历史成功信息及重复处理提示；结果未知时会显示对端可能已处理的风险提示。点击“确定重复回传”会对所选范围实际 POST，点击“不重复回传”不发送。多 Picking 时默认范围为“仅回传未成功项”，可选“回传全部”；明确失败无需确认即可重试。每次实际发送都追加 API Event 和 API Log，历史记录不覆盖。一步入库订单通常只有一个 Picking 事件。

- Ginlong `exceptionInfo` 可包含最多 4000 个字符；超过上限时保留前 3997 个字符并追加 `...`；完整错误详情和完整原始响应保存在 API 日志中，管理员可在日志详情中查看。

- **回传结果判定：** `returnStatus=Y` 表示成功，`returnStatus=N` 表示失败；`exceptionInfo`、`operationTime` 缺失、null 或空字符串不改变结果。`returnStatus` 缺失/非法、响应无法解析或不是 JSON 对象时显示“结果未知”，按页面提示确认后再重试。页面、API Event 与 API Log 使用同一结果分类；API Log 保留原始响应正文供管理员查看。

## 8. 操作页面截图

![同一入库订单的 API04 区域及关联实际 Picking 状态。](screenshots/api04_inbound_callback.png)

> 截图来自实际 Odoo 业务页面。订单号、货主、产品、托盘及其他测试标识已遮盖；界面字段和按钮保持可见。
## 管理员 Endpoint 与响应超时设置

管理员可在 **WorldDepot → Ginlong APIs → API 设置** 分别配置本接口的 `Timeout (Seconds)`。默认 60 秒，必须为正整数；保存后后续回传立即生效，无需重启服务。HTTP 连接超时固定为 15 秒，页面配置仅控制连接建立后等待 Ginlong 响应的读取时间。

超时不会自动重发。若系统提示“结果未知”，接收方可能已经处理请求；请先核对 Ginlong 侧结果，再按确认窗口选择是否实际重复回传。明确失败可按现有流程重试。
