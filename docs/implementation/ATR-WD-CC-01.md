# ATR-WD-CC-01 — CC-01 自动化验收记录

| 项目 | 内容 |
|---|---|
| CC | [CC-01 Core 骨架、身份与 Registry](../wd_api_platform/CC-01_Core_Identity_Registry.md) |
| IHR | [IHR-WD-CC-01](./IHR-WD-CC-01.md) |
| 模块 | `wd_api_integration_core 18.0.1.0.5` |
| 数据库 | `odoo18ce_api`（隔离开发库） |
| 最终结果 | **PASS：15 个 Odoo 测试，0 failed，0 error** |
| 真实 Ginlong / 生产 | 未访问 |
| 人工 HVR | N/A；按 CC-01 指令不要求完整人工 HVR |

## 1. 最终执行记录

| RUN | 执行范围 | 结果 | 证据 |
|---|---|---|---|
| ATR-RUN-001 | Core 模块升级及测试，初次加入 Execution User/Registry 用例 | **FAIL：14 项中 4 errors（保留历史）** | `/tmp/wd_api_core_cc01_20261203_test.log` |
| ATR-RUN-002 | 修正第一轮夹具及校验问题后复测 | **FAIL：14 项中 1 error（保留历史）**；管理界面运行数据测试的测试用户缺少 Core 管理组 | `/tmp/wd_api_core_cc01_20261203_test2.log` |
| ATR-RUN-003 | 调整测试用户权限后模块升级与全套测试 | **PASS：14 项，0 failed、0 error** | `/tmp/wd_api_core_cc01_20261203_test3.log` |
| ATR-RUN-004 | 收尾发现并修复 Event Type 重复 `create()` 遮蔽协议写保护；增加手工创建拒绝及共享 Execution User 断言后，重新升级和全套测试 | **PASS：15 项，0 failed、0 error；19 Odoo test stats，876 queries** | `/tmp/wd_api_core_cc01_20261203_final_test.log`，最终摘要 `0 failed, 0 error(s) of 15 tests` |
| ATR-RUN-005 | 8099 服务重启、HTTP 健康及 Token 错误凭据核验、ORM 模块版本核验 | **PASS：`/web/login` 200；错误凭据 Token 请求 401；installed/latest 均为 `18.0.1.0.5`** | `/tmp/wd_api_core_cc01_8099.log`；ORM 输出；HTTP 响应文件 `/tmp/wd_api_core_cc01_8099_token_invalid.json` |

ATR-RUN-004 实际命令：

```text
venv/bin/python -m py_compile mymodules/wd_api_integration_core/models/api_event_type.py mymodules/wd_api_integration_core/tests/test_api_core_identity.py mymodules/wd_api_integration_core/tests/test_api_core_http.py
venv/bin/python odoo-bin -c odoo.conf -d odoo18ce_api -u wd_api_integration_core --test-enable --test-tags /wd_api_integration_core --stop-after-init --http-port=8098 --workers=0 --logfile=/tmp/wd_api_core_cc01_20261203_final_test.log --log-level=info
```

同一执行步骤用 `lxml` 解析了模块 XML 文件，全部通过。运行中的 8099 PID 25287 在检查时监听中；ORM 确认 `worlddepot` 和 `ginlong_apis` 未安装。

## 2. 测试覆盖矩阵

所有最终 PASS 均来自真实 Odoo ORM/HTTP 测试行为及断言，不以文件存在或方法签名代替。

| 覆盖项 | 实际测试及断言 | 结果 |
|---|---|---|
| API User、Execution User 必填及多对一关联 | `TestApiCoreIdentity.test_required_execution_user_and_execution_identity_audit`：缺 Execution User 创建失败；两个 API User 可共用一个 Odoo 用户 | PASS |
| Execution User ORM 身份与审计 | 同上：以 Execution User 创建/修改隔离 `res.partner`，断言 `create_uid`、`write_uid`；Recordset 非超级用户 | PASS |
| Execution User 原生 ACL | 同上：将受限 `public` 用户设为执行身份，读取 Core 模型触发 `AccessError` | PASS |
| Execution User 停用后的既有 Token | `TestApiCoreIdentity.test_inactive_execution_user_blocks_existing_token`：认证拒绝 | PASS |
| 停用 Execution User 的 HTTP Token 请求 | `TestApiCoreTokenHttp.test_inactive_execution_user_cannot_obtain_token_over_http`：真实路由返回 401，不泄露 Secret | PASS |
| API User Secret 存储及向导清除 | `test_secret_is_hashed_and_cleared_from_wizard`：PBKDF2-SHA256 摘要、关闭向导后 Secret 清除 | PASS |
| Token HTTP 签发及无效凭据 | `TestApiCoreTokenHttp.test_valid_and_invalid_credentials`：有效凭据 200/Bearer；错误 Secret 401 且响应不回显 | PASS |
| Token 过期、撤销和 API User 停用 | `test_expired_and_revoked_token_are_rejected`、`test_deactivated_user_revokes_tokens_permanently` | PASS |
| Endpoint 授权和 Scope 匹配 | `test_endpoint_and_scope_are_checked_without_business_models`：路径、方法、停用、未注册及 scope 不匹配拒绝；不访问业务模型 | PASS |
| JSON 配置结构和 Event 版本唯一性 | `test_event_code_and_schema_version_must_be_unique`：重复 Event Code + Schema Version 拒绝 | PASS |
| JSON→Registry 同步与运行数据保留 | `test_registry_sync_updates_protocol_fields_and_preserves_runtime_fields`：配置更新协议字段但保留 active/API User 授权 | PASS |
| Registry 协议字段保护 | `test_registry_protocol_metadata_is_read_only_but_runtime_fields_are_writable`：手工创建、编辑、删除 Endpoint/Event 元数据拒绝；有权限用户可以维护运行数据 | PASS |
| 配置异常和无部分更新 | `test_invalid_json_is_reported_without_partial_registry_update`、`test_settings_reload_reports_invalid_configuration`：非法 JSON 返回明确错误，原 Registry 不变 | PASS |
| Token TTL | `test_token_ttl_must_be_positive`：非正值拒绝 | PASS |
| Core ACL 与审计数据只读 | `test_admin_acl_and_token_audit_read_only` | PASS |

最终测试方法共 15 项：`TestApiCoreIdentity` 13 项，`TestApiCoreTokenHttp` 2 项。生产 Registry JSON 当前保持空 Endpoint/Event 清单；上述 Registry 行为测试通过测试专用 fixture 执行，不把测试端点注册进正式配置。

## 3. 失败历史及处理

- RUN-001 的 4 个错误分别来自：隔离库没有 `base.user_public` XML ID；测试管理员尚未加入 Core 管理组；同步忽略 inactive Registry 行后试图插入重复 Endpoint；必填 Execution User 错误落到数据库 NOT NULL 异常而非预期的明确 `ValidationError`。后续通过按 login 查找测试 `public` 用户、授予测试管理员组、按 `active_test=False` 同步历史 Registry 行、增加模型层必填校验修正。
- RUN-002 仍有 1 个 AccessError，原因是运行数据写入测试所用管理员没有 Core 管理组；在夹具中显式配置授权后 RUN-003 通过。
- RUN-003 通过后，最终审查发现 Event Type 模型重复定义 `create()`，后一个定义遮蔽了协议元数据创建保护。RUN-004 合并方法并增加创建拒绝测试，最终 15 项全部通过。
- 上述失败记录均保留，不计入最终 PASS；没有通过放宽业务或权限规则使测试变绿。

## 4. 边界与未执行项

- 未测试后续 CC 的业务 Handler、API Log 双身份持久化、Required/Type Validator、Error/Log 组件及 WMS 业务数据；这些不属于 CC-01。本次确认 API 认证上下文同时返回 API User 与 Execution User，API Log 双身份字段留 CC-02。
- 管理视图中的 Execution User 字段已纳入并通过 Odoo XML 解析/模块升级；本次未组织人工浏览器 HVR。
- 没有调用真实 Ginlong、生产环境或旧客户模块。
- 最终测试结果仅代表 CC-01 当前代码基线 `18.0.1.0.5`。CC-01 自动化和本地 HTTP 验收为 PASS；不得外推为 CC-02 至 CC-09 或完整项目验收通过。
