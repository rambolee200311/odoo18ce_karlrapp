# 外部系统接入说明 / External System Integration Guide

BeeSmart WMS 对外接口的正式依据是 [BeeSmart WMS Standard API & Webhook Integration Specification v1.0](external_api/BeeSmart_WMS_Standard_API_Webhook_Integration_Specification_v1.0.md)。该文件包含中英文协议、认证授权、六个标准 API、六个标准 Webhook、字段定义、报文示例、幂等、错误码及异常处理。

The authoritative customer-facing protocol is [BeeSmart WMS Standard API & Webhook Integration Specification v1.0](external_api/BeeSmart_WMS_Standard_API_Webhook_Integration_Specification_v1.0.md). It provides the bilingual specification, authentication and authorization, six standard APIs, six standard Webhooks, field definitions, payload examples, idempotency, error codes, and exception handling.

## Webhook 订阅提示 / Webhook subscription note

客户在业务开始前向 BeeSmart 提供接收 URL、订阅事件、Project Scope 及接收端认证要求，由 BeeSmart 配置长期订阅。新增订单时不需要、也没有逐单创建订阅的接口。订阅仅作用于启用后范围匹配的新事件，不补发订阅启用前的历史事件。

Before business activity, provide BeeSmart with the receiver URL, requested events, Project Scope, and receiver-authentication requirements so a persistent subscription can be configured. Customers do not need to, and cannot, create a subscription for each order. A subscription applies to new matching events after it is enabled; it does not backfill historical events.
