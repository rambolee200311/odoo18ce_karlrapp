# BeeSmart WMS 标准 API 与 Webhook 集成规范 v1.0

本目录的正式对外协议是 [BeeSmart WMS Standard API & Webhook Integration Specification v1.0](BeeSmart_WMS_Standard_API_Webhook_Integration_Specification_v1.0.md)。该协议面向所有新客户，提供中英文内容，不是客户专属的定制接口说明。

The authoritative customer-facing specification in this directory is [BeeSmart WMS Standard API & Webhook Integration Specification v1.0](BeeSmart_WMS_Standard_API_Webhook_Integration_Specification_v1.0.md). It is the bilingual default protocol for all new customers, not a customer-specific integration guide.

## 内容索引 / Contents

| 内容 / Topic | 正式规范章节 / Specification section |
|---|---|
| 接入模型、长期 Webhook 订阅 / Integration model and persistent Webhook subscriptions | 1 |
| Token 认证、Endpoint 与 Project Scope 授权 / Token authentication, Endpoint and Project Scope authorization | 2 |
| 入站通用规则、HTTP 和响应包络 / Common inbound rules, HTTP and response envelopes | 3 |
| IN01–IN06 六个标准 API：字段、请求与响应 / Six standard APIs IN01–IN06: fields, requests and responses | 4 |
| 六个 Webhook：触发点、Headers、Payload 和响应 / Six Webhooks: triggers, headers, payloads and responses | 5 |
| 入站幂等、通知关联及去重 / Inbound idempotency, event correlation and deduplication | 6 |
| 错误码、HTTP 状态和 Webhook 投递结果 / Error codes, HTTP statuses and Webhook delivery outcomes | 7 |
| 产品至库存、仓储事件的完整业务交互 / End-to-end product, inventory and warehouse-event flow | 8 |
| 当前协议能力边界 / Current protocol boundaries | 9 |

## 使用说明 / Usage

- 新客户应以正式规范中的 `{API_BASE_URL}`、Endpoint 路径和双方确认的主数据编码配置客户端。
- Webhook Subscription 在业务开始前由 BeeSmart 配置并长期生效；客户不需要在每次下单时创建订阅。
- The English and Chinese text describe the same protocol. Field names, enum values, route paths, error codes, and public error messages are case-sensitive protocol values.
- 协议仅描述当前已实现行为。本文没有客户凭据、内部架构说明、数据库设计或开发/测试过程记录。

## 静态开发者门户 / Static Developer Portal

The independent static site is generated from the formal Markdown specification. Edit the Markdown source, then rebuild; do not edit generated files in `site/` directly.

```sh
python3 docs/wd_api_platform/external_api/build_site.py
```

Generated output: `docs/wd_api_platform/external_api/site/`. It contains `index.html` and local assets only, so it can be copied to an Nginx document root and served without a backend or CDN. The website starts in English and includes an English/中文 switch.

静态网站由正式 Markdown 协议生成。更新协议源文件后重新构建；不要直接修改 `site/` 中生成的文件。输出目录为 `docs/wd_api_platform/external_api/site/`，包含 `index.html` 和本地静态资源，可复制到 Nginx 网站根目录直接部署，无需后端或 CDN。网站默认英文，并提供中英文切换。

## 发布 / Deployment

- [宝塔正式发布手册](BAOTA_DEPLOYMENT_GUIDE.md)：使用 zgate 上的宝塔 HTML 项目和 Nginx 发布静态门户；不使用 Python 项目或反向代理。
