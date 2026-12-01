# API02 收货确认操作手册

适用对象：Odoo 仓库/订单操作人员。此手册描述真实业务页面操作；用户不需要查看或编辑原始 JSON。

## 1. 用途与操作时机

在收货业务节点把入库订单当前的收货确认状态回传给 Ginlong。订单生命周期 State 与收货业务 Status 是两个字段；回传只读取 Status，不读取 Picking 或 实际作业行，也不改变库存。

## 2. 操作前置条件

管理员在 Settings → Ginlong APIs 为对应 API 配置完整接收 URL，路径使用 V3.2 对应 Object ID。回传通过 HTTP POST、application/json 发送。操作人员不需要手工组装 JSON，也不应直接调用回传 URL。

- API01 已创建且用户有权限查看的入库订单；管理员已在 Settings → Ginlong APIs 配置 API02 Endpoint。

## 3. 菜单与页面

业务菜单路径：WorldDepot → Inbound → Orders。

打开单据后进入“Ginlong 回传数据” Notebook。页面显示只读回传状态、最近回传时间和最近错误；实际数据仍来自现有订单、Picking 或实盘结果。

## 4. 操作步骤

1. 进入 WorldDepot → Inbound → Orders，搜索并打开目标入库订单。
2. 先按现有 WMS 流程确认订单；如本次尚未收货确认，订单业务 Status 应为 Planning。
3. 打开 Ginlong 回传数据 Notebook，核对订单 Reference、State、Status 和只读回传摘要。
4. 如需回传收货确认，返回订单标准业务操作区，点击“收货确认”。此操作把业务 Status 记为 Arrive 并在 Chatter 记录操作日志；不改变生命周期 State，也不创建/过账 Picking。
5. 重新打开 Ginlong 回传数据页，核对 Status 后点击“回传锦浪：收货确认”。

## 5. 业务结果与库存影响

Planning 映射 receiptConfirmed=N；Arrive 或 Inbound 映射 Y。回传按钮本身不改变订单 State、Status 或库存。收货确认业务操作应在 Chatter 留下状态变化、操作人与时间。

## 6. 回传内容核对

业务用户无需打开 JSON 编辑器。核对订单号及订单 Status：Planning 应回传“未收货确认”，Arrive/Inbound 应回传“已收货确认”。管理员/接口人员可在 Ginlong APIs → API 日志查看实际发送字段和结果。

## 7. 成功、失败与重复回传

- 成功时页面显示本次回传结果；订单/作业记录上的只读“最近成功、时间、错误”区域可查看最近状态。必要时刷新并重新打开单据读取最新值。
- 每次实际 HTTP 请求均追加一条 API 日志；查看路径为 Ginlong APIs → API 日志，按 API 编号、业务单号或状态搜索。历史日志保留。
- 失败时先看页面错误和 API 日志详情，再修正 Endpoint 或源业务记录；保存后重新执行对应回传按钮。
- 相同 Payload 已成功回传时再次点击会打开确认窗口，并提示接收方可能重复处理。只有点击“确定重复回传”才会实际重新发送；点击“不重复回传”只关闭窗口，不发送请求。上次结果未知时会显示接收方可能已处理的风险提示，仍使用相同两个按钮决定是否重发。明确失败时再次点击回传按钮会直接重试，不弹确认窗口。每次实际发送均追加 API Event 和 API Log。

- **回传结果判定：** `returnStatus=Y` 表示成功，`returnStatus=N` 表示失败；`exceptionInfo`、`operationTime` 缺失、null 或空字符串不改变结果。`returnStatus` 缺失/非法、响应无法解析或不是 JSON 对象时显示“结果未知”，按页面提示确认后再重试。页面、API Event 与 API Log 使用同一结果分类；API Log 保留原始响应正文供管理员查看。

## 8. 操作页面截图

![入库订单的 Ginlong 回传数据页：收货业务状态和 API02 按钮。](screenshots/api02_inbound_callback.png)

> 截图来自实际 Odoo 业务页面。订单号、货主、产品、托盘及其他测试标识已遮盖；界面字段和按钮保持可见。
