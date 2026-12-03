# IHR-WD-CC-04：Webhook Service、Outbox 与 Delivery

## 文档信息

| 项目 | 内容 |
|---|---|
| 状态 | Closed |
| 模块 | `wd_api_integration_core` |
| 版本 | `18.0.1.0.12` |
| 数据库 | 隔离开发数据库 `odoo18ce_api` |
| 上游 | Project Constitution v1.1、Implementation Plan v1.0、Standard API & Webhook Contract v1.0（均 Frozen） |
| ATR | [ATR-WD-CC-04](./ATR-WD-CC-04.md) |

## 实施摘要

CC-04 已在独立 Core 模块交付 Webhook Event Type Registry、Subscription、不可变 Event、Delivery/Outbox、HTTP Sender、UNKNOWN 核对向导及最小 Dashboard。业务 Publisher 在调用方现有 ORM 事务中写入 Event 与匹配的 Delivery，不提交事务、不发起 HTTP。已提交 Delivery 由后台 Cron 或 Manual 按钮通过 CC-03 Outbound Pipeline 投递。

Delivery 固定保存发布时的 Payload、Endpoint、API 身份、Scope、URL、认证参数引用和超时。无订阅时不建立 Delivery，不回补历史事件。真实 HTTP Header 凭据只在发送时读取，不写入 Event、Delivery 或 API Log。

发送状态按可确定性分类：2xx 成功；4xx 与连接建立前 ConnectTimeout 进入 Failed，可人工重试；读取超时、5xx、连接建立后的不确定网络异常进入 UNKNOWN，不自动重发，需管理员记录核对结果后才能处理。数据库 compare-and-set 保护同一 Delivery 的并发发送权。

## 主要变更

- 新增 `models/api_webhook.py`、`models/api_webhook_service.py`：Event/Subscription/Delivery 模型、发布/投递服务、UNKNOWN 向导、Dashboard 及并发发送占位。
- 新增 Registry Event Type 配置同步、Webhook Cron、菜单/视图、访问控制及 `tests/test_webhook_outbox.py`。
- 修改模块入口和 `__manifest__.py`，模块版本升至 `18.0.1.0.12`。
- 修正 Subscription 稳定键在创建时的初始化，保证唯一键在创建事务内有效。
- 原子 Delivery claim 使用状态条件更新；只有一个并发调用可取得发送权。
- Odoo HTTP 测试设施只允许 Webhook 行为测试访问本地 loopback Mock Server，其他外部 HTTP 仍受测试拦截。

## 验证结果

- CC-04 定向测试 12 项通过，0 failed、0 error；覆盖 URL 与 Payload 快照、ConnectTimeout/HTTP 5xx/ReadTimeout、陈旧 Processing Cron 恢复和并发发送。
- `wd_api_integration_core` 全量自动化/HTTP 回归 57 项通过，0 failed、0 error。
- Python、XML、JSON 静态检查通过。
- 本地 8099 已重启并完成模块升级；ORM 核实安装与当前代码版本均为 `.12`，两个 Webhook Cron 均启用。
- 组件状态、测试数据清理及临时账号清理证据见 ATR。未访问真实客户系统；HTTP 行为通过本地 Mock Server 验证。

## 范围边界

CC-04 只交付通用 Core Webhook/Outbox 能力。业务事实及事件发布入口由后续业务模块接入；本 CC 未实现 WMS 业务操作、客户 Payload Adapter、Integration Workbench 或完整业务 E2E/HVR。

CC-04 已完成并关闭，后续工作包为 CC-05 `wd_master_data` 主数据管理。真实外部客户联调及完整业务 HVR 仍属于后续业务模块验收范围。
