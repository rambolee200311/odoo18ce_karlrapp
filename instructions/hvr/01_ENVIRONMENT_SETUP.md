# 01 · 环境与测试数据

## 环境

| 项目 | 当前设置 |
|---|---|
| 数据库 | `odoo18ce_api`（本地隔离数据库） |
| Odoo URL | <http://127.0.0.1:8099/odoo> |
| Odoo 登录页 | <http://127.0.0.1:8099/web/login> |
| Mock Client | <http://127.0.0.1:18210/client> |
| Mock Receiver | <http://127.0.0.1:18210/receiver> |
| Modules | Core `18.0.1.0.15`；Master Data `18.0.1.0.4`；Order Management `18.0.1.0.5` |
| Mock 绑定 | 仅 `127.0.0.1`，不访问真实客户 Endpoint |

Odoo 当前服务以项目根目录的 `odoo.conf` 启动并连接本机 PostgreSQL。先检查，不要重复启动：

```bash
curl -I http://127.0.0.1:8099/web/login
python3 instructions/hvr/mock/mock_server.py status
```

如果 Odoo 没有响应，在项目根目录启动：

```bash
./venv/bin/python odoo-bin -c odoo.conf
```

Mock 环境命令：

```bash
python3 instructions/hvr/mock/mock_server.py start
python3 instructions/hvr/mock/mock_server.py status
python3 instructions/hvr/mock/mock_server.py stop
python3 instructions/hvr/mock/mock_server.py clear
```

`clear` 只清空本地 `receiver_requests.jsonl`，不会修改 Odoo 审计记录。切换 Mock Receiver 响应模式在 Receiver 页完成；服务重启后恢复为 HTTP 200。

## 账号

初始化脚本创建了三名本地测试用户和一名 API User：

| 身份 | Odoo Login / 名称 | 权限 |
|---|---|---|
| IT Administrator | `hvr.it.20261203a` | Odoo 内部用户、API Integration Administrator |
| Warehouse Operator | `hvr.operator.20261203a` | WD Order Manager、Master Data User、Project User、Stock Manager（由组继承） |
| API Execution User | `hvr.execution.20261203a` | WD Order Manager、Master Data Manager、Project User；用于 IN01–IN06 ORM 执行及审计身份 |
| API User | `HVR20261203A API Client` | 外部凭据身份；绑定上面的 Execution User，授权 IN01–IN06、Webhook Delivery 与单一 Project Scope |

密码、API Key、API Secret 只保存在：

`debug_logs/hvr_manual/HVR20261203A-credentials.json`

该文件被 `.gitignore` 下的 `debug_logs/` 排除，权限为 `0600`，仅当前系统用户可读写。**不要把该文件粘贴到聊天、提交 Git 或复制到文档。** API User 不是 Odoo 登录用户；它使用 Mock Client 自动获取 Token。

在这台 Mac 上可用 Finder/文本编辑器查看本地账号密码和 API 凭据：

```bash
open debug_logs/hvr_manual/HVR20261203A-credentials.json
```

仅将其中三个 Odoo login/password 用于 Odoo 登录；API Key/Secret 由 Mock Client 自动用于获取 Token，不要复制到请求记录或人工 HVR 结果表。

## 当前隔离测试编码

| 主数据 | 编码 / 名称 |
|---|---|
| Company | My Company |
| Customer | `HVR20261203A-CUSTOMER` |
| Inventory Owner | `HVR20261203A-OWNER` |
| Project | `HVR20261203A-PROJECT` |
| Warehouse | `H1203`，一步收货、一次出库；另有内部移库类型 |
| Stock Location | `H1203/Stock` |
| Transfer Bin | `H1203/Stock/HVR20261203A Transfer Bin` |
| Receipt Category | `HVR20261203A-RECEIPT` |
| Delivery Category | `HVR20261203A-DELIVERY` |
| Products | `HVR20261203A-STD`（none）、`HVR20261203A-LOT`（lot）、`HVR20261203A-SERIAL`（serial） |
| UoM / Product Category | `Units` / `HVR20261203A Products` |

完整动态编码也保存在本地凭据 JSON 的 `data_codes` 中。Mock Client 会从该文件加载，不需要手工复制密钥。

## 重复初始化与隔离

初始数据通过 Odoo shell 与 ORM 创建，脚本只负责测试身份、主数据、Endpoint 授权范围和本地订阅：

```bash
./venv/bin/python odoo-bin shell -c odoo.conf -d odoo18ce_api --no-http < instructions/hvr/scripts/prepare_manual_hvr.py
```

同一 Run ID 再运行会复用同一数据，不删除或重置订单、库存、Picking、Event、Delivery 或 API Log。它会输出 `fresh_business_start`；只有该值为 `true` 才表示仍为初始零库存/零订单状态。若要准备全新的人工轮次，应使用新的 `WD_HVR_RUN_ID`（其最后四位数字须生成未使用的五字符仓库编码），并在初始化和启动 Mock 时使用相同环境变量；旧轮次数据会保留。

## Mock 安全边界

- Mock Client 的目标地址在程序中固定为本地 Odoo `127.0.0.1:8099`，不会接收任意 URL。
- API Key/Secret 只用于服务器端换 Token；Bearer Token 留在本机 Mock 进程内存，不显示在页面或本地调用记录。
- Mock Receiver 的 Authorization、Token、Secret、Key、Cookie 等 Header 值保存为 `[REDACTED]`。
- 默认 Webhook 响应为 HTTP 200；失败/超时模式需由人工在 Receiver 页面切换。
- API Core Webhook 自动调度每分钟扫描一次；需要立即验证时可在 Delivery 表单点 `Send / Retry`。

## 准备阶段自检记录

Codex 为确认本地环境可用，已通过 Mock Client 实际获取一次 Token 并发送一次只读 IN06 期初查询。API Log `1410`（`CORE_TOKEN`）和 `1411`（`IN06`）均成功；IN06 返回空库存。Mock Client 本地调用记录保留这两次自检。它们不是项目负责人的人工 HVR，也没有创建订单、Picking 或库存，不计入人工验收结果。
