# API08 发货完成操作手册

适用对象：Odoo 仓库/订单操作人员。此手册描述真实业务页面操作；用户不需要查看或编辑原始 JSON。

## 1. 用途与操作时机

在出库订单的实际离仓业务确认节点回传订单级发货完成状态。项目采用一步出库：关联出库 Picking 完成并过账后，订单按钮只改变订单业务 Status 并回传；不创建第二张 Picking，不发生第二次库存移动。

## 2. 操作前置条件

管理员在 Settings → Ginlong APIs 为对应 API 配置完整接收 URL，路径使用 V3.2 对应 Object ID。回传通过 HTTP POST、application/json 发送。操作人员不需要手工组装 JSON，也不应直接调用回传 URL。

- 目标出库订单仅关联一张出库 Picking，且状态为 Done；API08 Endpoint 已配置。

## 3. 菜单与页面

业务菜单路径：WorldDepot → Outbound → Orders。

打开单据后进入“Ginlong 回传数据” Notebook。页面显示只读回传状态、最近回传时间和最近错误；实际数据仍来自现有订单、Picking 或实盘结果。

## 4. 操作步骤

1. 进入 WorldDepot → Outbound → Orders，打开出库订单。
2. 确认关联 Picking 状态为 Done，且实际产品/SN/数量已由标准 Picking 过账。若 Picking 未 Done，不执行离仓确认。
3. 打开 Ginlong 回传数据 Notebook，核对 API08 区域和订单状态。
4. 点击一次“确认离仓并回传锦浪：发货完成”。这一个操作同时把订单业务状态更新为 Outbound 并回传，不需要先单独更改状态再执行第二个回传按钮。

## 5. 业务结果与库存影响

出库订单业务状态变为 Outbound；页面显示回传结果。库存仍是之前那张 Done Picking 过账后的物理库存。

## 6. 回传内容核对

业务用户无需打开 JSON 编辑器。管理员/接口人员可在 Ginlong APIs → API 日志核对本次发送的数据和结果。

核对订单号和发货确认结果为“是”。该按钮不创建 Picking、不重复录入发货明细、不产生库存移动。

## 7. 成功、失败与重复回传

- 成功时页面显示本次回传结果；订单/作业记录上的只读“最近成功、时间、错误”区域可查看最近状态。必要时刷新并重新打开单据读取最新值。
- 每次实际 HTTP 请求均追加一条 API 日志；查看路径为 Ginlong APIs → API 日志，按 API 编号、业务单号或状态搜索。历史日志保留。
- 失败时先看页面错误和 API 日志详情，再修正 Endpoint 或源业务记录；保存后重新执行对应回传按钮。
- 相同 Payload 已成功时再次点击会显示历史成功及可能重复处理的提示；结果未知时会显示接收方可能已处理的风险提示。点击“确定重复回传”才会实际重新发送并追加 API Event、API Log；点击“不重复回传”不发送。明确失败时重新点击回传按钮会直接重试，不弹确认窗口。

- Ginlong `exceptionInfo` 可包含最多 4000 个字符；超过上限时保留前 3997 个字符并追加 `...`；完整错误详情和完整原始响应保存在 API 日志中，管理员可在日志详情中查看。

- **回传结果判定：** `returnStatus=Y` 表示成功，`returnStatus=N` 表示失败；`exceptionInfo`、`operationTime` 缺失、null 或空字符串不改变结果。`returnStatus` 缺失/非法、响应无法解析或不是 JSON 对象时显示“结果未知”，按页面提示确认后再重试。页面、API Event 与 API Log 使用同一结果分类；API Log 保留原始响应正文供管理员查看。

## 8. 操作页面截图

![出库订单的 API08 发货确认入口；不建立第二张 Picking。](screenshots/api08_shipment_callback.png)

> 截图来自实际 Odoo 业务页面。订单号、货主、产品、托盘及其他测试标识已遮盖；界面字段和按钮保持可见。
## 管理员 Endpoint 与响应超时设置

管理员可在 **WorldDepot → Ginlong APIs → API 设置** 分别配置本接口的 `Timeout (Seconds)`。默认 60 秒，必须为正整数；保存后后续回传立即生效，无需重启服务。HTTP 连接超时固定为 15 秒，页面配置仅控制连接建立后等待 Ginlong 响应的读取时间。

超时不会自动重发。若系统提示“结果未知”，接收方可能已经处理请求；请先核对 Ginlong 侧结果，再按确认窗口选择是否实际重复回传。明确失败可按现有流程重试。
