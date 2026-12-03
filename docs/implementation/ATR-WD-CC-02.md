# ATR-WD-CC-02：Required/Type Validator、Error 与 API Log

## 1. 执行信息

| 项目 | 内容 |
|---|---|
| 日期 | 2026-12-03 |
| 数据库 | `odoo18ce_api`（隔离开发数据库） |
| 模块版本 | `wd_api_integration_core 18.0.1.0.6` |
| 最终测试日志 | `/tmp/wd_api_core_cc02_final3.log` |
| 8099 服务日志 | `/tmp/wd_api_core_cc02_8099.log` |
| 最终状态 | **PASS：27 tests，0 failed，0 error；项目负责人已批准正式关闭 CC-02（2026-12-03）** |
| 人工 HVR | N/A（本 CC 不要求） |

## 2. 实际命令与部署验证

静态 Python 检查：

```text
venv/bin/python -m py_compile mymodules/wd_api_integration_core/validators.py mymodules/wd_api_integration_core/errors.py mymodules/wd_api_integration_core/controllers/token.py mymodules/wd_api_integration_core/models/api_configuration.py mymodules/wd_api_integration_core/models/api_error.py mymodules/wd_api_integration_core/models/api_log.py mymodules/wd_api_integration_core/tests/test_validation_error_log.py mymodules/wd_api_integration_core/tests/test_api_core_http.py
```

XML 全量解析与模块 JSON 解析均通过。

完整 Core 自动化和组件 HTTP 回归：

```text
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc02_final3.log --log-level=info
```

最终日志结果行：`0 failed, 0 error(s) of 27 tests when loading database 'odoo18ce_api'`。Odoo 模块统计行报告 33 次测试计数、0.77s、1032 queries；该统计计数包含 Odoo 测试阶段内的重复统计，验收用例数以最终结果行的 27 项为准。

随后在运行中的本地 8099 服务，通过 Odoo XML-RPC 原生 `button_immediate_upgrade` 升级 Core；返回 Odoo 模块升级成功动作，ORM 复核状态 `installed`，`installed_version=latest_version=18.0.1.0.6`。本地 `/web/login` 实际 HTTP 返回 200。临时 RPC 升级管理员及凭据在验证后删除。

## 3. 测试契约到执行证据

| 覆盖项 | 实际行为断言 | 测试证据 |
|---|---|---|
| Required 收集缺失/null/空字符串/空白文本 | 一次返回所有字段路径；`0`、`false` 不被判缺失；Payload 深拷贝前后相同 | `TestApiCoreValidationErrorLog.test_required_collects_all_nested_errors_and_accepts_zero_false` |
| Optional 空值和缺省 | 按 `nullable`、`allow_empty` 配置放行，Required/Type 均不改 Payload | `...test_optional_nullable_empty_and_missing_follow_static_rules` |
| Type 严格校验 | 非法数字文本、bool 冒充数值、非法日期及嵌套错误被收集，错误含路径，Payload 未改变 | `...test_type_validation_is_strict_and_collects_full_nested_paths` |
| Required / Type 独立及顺序 | 可单独调用；组合 Pipeline 先 Required，必填失败时不以 Type 结果覆盖 | `...test_required_and_type_are_independent_but_pipeline_is_ordered` |
| 嵌套数组 | 双层数组中的嵌套对象执行 Required/Type，错误定位到 `nested_groups[0][0].sku`，Payload 不变 | `...test_nested_array_items_keep_full_paths_for_both_validators` |
| 字符串长度 | JSON 配置的最小/最大长度边界值通过，短于/长于约束时报 Type 错误 | `...test_string_length_constraints_come_from_json_schema` |
| 配置错误关闭 | 未知字段类型及无效 Schema 不进入部分校验；错误目录返回 `CFG01` | `...test_configuration_errors_fail_before_partial_validator_execution` |
| Error 安全输出 | JSON Error Catalog 驱动稳定错误码、类别、消息、状态；公开结构不泄露诊断 | `...test_error_catalog_separates_public_message_from_diagnostic` |
| API Log 双身份及脱敏 | ORM 断言 API User、Execution User 均记录；Secret/Key/Token 已遮蔽；5000 字符诊断完整；UI/RPC 不能改删 | `...test_api_log_records_both_identities_redacts_secrets_and_is_immutable` |
| API Log 未识别身份 | 两个身份字段可为空；6000 字符请求内容与诊断不截断 | `...test_api_log_allows_unidentified_request_and_keeps_long_payload` |
| CC-01 身份/Registry 回归 | 既有 API User、Execution User、Token、Scope、Registry 权限及状态行为继续通过 | `TestApiCoreIdentity` 13 项，详见模块最终测试日志 |
| Token HTTP 正常/认证失败 | 真实 HTTP 路由分别返回 200、401；成功日志双身份存在，认证拒绝日志双身份为空；凭据不出现在响应或明文日志 | `TestApiCoreTokenHttp.test_valid_and_invalid_credentials` |
| Token HTTP Execution User 停用 | 真实 HTTP 返回 401；请求不获得 API/Execution 身份日志关联 | `...test_inactive_execution_user_cannot_obtain_token_over_http` |
| Token HTTP Required 失败 | 缺少 `api_secret` 返回 400/REQ01；日志保留错误路径且双身份为空 | `...test_required_validation_failure_is_logged_without_identity` |
| Token HTTP 系统异常 | 注入运行异常后真实 HTTP 返回 500/SYS01；响应不包含诊断或 Traceback；日志保留诊断并遮蔽 Secret | `...test_unexpected_http_failure_is_safe_and_logged` |

总计 27 项：CC-01 既有自动化 13 项、CC-02 Validator/Error/Log ORM 10 项、Token HTTP 4 项。HTTP 断言实际执行了五次请求，状态分别覆盖 200、401、401、400、500。

## 4. 日志中的预期异常

`test_unexpected_http_failure_is_safe_and_logged` 特意向 Token Handler 注入 `RuntimeError("private diagnostic")`。服务日志因此记录一条预期 ERROR/Traceback，用于证明 SYS01 路径被执行；该诊断没有进入 HTTP 响应，日志断言确认错误原因仅保留于 API Log。Odoo 最终测试退出码为 0，结果为 0 failed、0 error。

## 5. 边界与结论

- 该报告只覆盖 CC-02 和受影响的 CC-01 Core 回归，不表示 CC-03 幂等/限流/Pipeline、CC-04 Webhook 或标准 WMS API 已完成。
- 未访问真实 Ginlong/生产系统，未执行完整业务 HVR。
- **结论：CC-02 授权范围内的实施和自动化/组件集成验证通过；项目负责人已审阅 ATR/IHR 并批准正式关闭。**
