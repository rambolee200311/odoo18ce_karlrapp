# Ginlong APIs 生产部署手册

本文供发布人员按目标 Git 提交在生产环境部署 Ginlong 与 WorldDepot 相关变更。本文只描述部署步骤，不包含生产凭据；所有 `<...>` 项都应由部署负责人从安全配置或目标环境取得。

> **安全边界：** 本手册不代表已执行生产部署。不要在生产环境运行自动化测试、HVR Payload、开发脚本或未经批准的 API01/03/05 写入请求。回传 Endpoint 指向真实锦浪时，点击回传按钮会产生真实外部请求。

## 1. 当前 Git 基线和部署范围

### 1.1 已核对的本地发布基线

本手册编写前，本地与 `origin/main` 一致：

| 项目 | 值 |
|---|---|
| Branch | `main` |
| Git commit | `5db27dc9281e36a52eb58fefb27d3abaacc62bde` |
| Ginlong APIs manifest | `18.0.2.0.68` |
| WorldDepot manifest | `0.8.3` |
| Git tag | 当前仓库没有发布 tag |

`5db27dc` 是本地代码核对时的版本；本次 README、部署手册和依赖文件命名调整完成后，正式发布目标 SHA 会变化。发布时必须记录最终提交 SHA，不能只记录分支名或模块 manifest 版本。

当前没有生产服务器已部署 SHA 的可核验证据，因此不能据此断言生产“只需更新以下几个提交”。发布负责人应先从生产部署记录或当前 checkout 取得 `PRODUCTION_SHA`，再计算准确差异：

```bash
git fetch origin
PRODUCTION_SHA="<read-from-production-deployment-record>"
RELEASE_SHA="<approved-release-commit>"
git rev-parse "$RELEASE_SHA"
git diff --name-status "${PRODUCTION_SHA}..${RELEASE_SHA}"
git diff --name-only "${PRODUCTION_SHA}..${RELEASE_SHA}" | awk -F/ '$1 == "mymodules" {print $2}' | sort -u
```

未找到生产 SHA 时，按当前确认的完整模块范围核对和升级，并在部署记录标明“原生产 SHA 未能核实”；不要把某个历史 commit 猜成生产基线。

### 1.2 实际 Git 差异和需要部署的模块

核对窗口 `ef70d86^..5db27dc` 是当前 Ginlong 改动序列的代码审查窗口，**不是已确认的生产差异范围**。该窗口下实际修改过的 Odoo 模块如下：

| 模块 | Git 差异中已确认的内容 | 部署要求 |
|---|---|---|
| `worlddepot` | API01 托盘/SN 预报在订单中的持久化及 Create Receipt 数据传递；出库订单 Picking 库存分配；盘点菜单安装顺序。 | 若这些文件不在生产 SHA 中，升级 `worlddepot`。Ginlong 与它有模块依赖。 |
| `ginlong_apis` | API01–10 接口/回传、产品 Upsert、API09 仓库编码、回传确认/超时/响应处理、日志与管理界面。 | 目标环境未安装时安装；已安装时升级。 |
| `auditlog` | 与相关 WMS 操作权限配套的 ACL 差异。 | 仅当该 ACL 文件相对生产 SHA 有变化且模块已安装时升级。 |
| `column_reorder` | manifest/ACL 配置差异。 | 仅当差异存在且模块已安装时升级。 |
| `wd_charge_pricing` | 与相关 WMS 操作权限配套的 ACL 差异。 | 仅当该 ACL 文件相对生产 SHA 有变化且模块已安装时升级。 |

上述审查窗口没有 Odoo 官方 `odoo/` 或 `addons/` 源码修改。API 自动化测试、文档和 HVR 文件随 Git 仓库保留，但不是 Odoo 模块升级目标。真正的部署模块清单以 `PRODUCTION_SHA..RELEASE_SHA` 的实际 diff 与生产已安装模块状态为准。

若审查窗口中的代码都尚未部署，升级顺序为：

1. `worlddepot`；
2. 已安装且有差异的 `auditlog`、`column_reorder`、`wd_charge_pricing`；
3. `ginlong_apis`。

Ginlong manifest 依赖 `worlddepot`。升级前确认两个模块及支持模块的当前代码来自同一个 Release SHA，不要只复制 `ginlong_apis` 子目录而漏掉 WorldDepot 的模型、视图或 ACL 变更。

## 2. 上线前准备

### 2.1 记录目标与环境

部署单中记录：

- 生产主机/服务标识、数据库名、Odoo 配置文件位置及 Odoo Python 虚拟环境路径。
- 当前生产 Git SHA、目标 Release SHA、回滚 SHA。
- `worlddepot`、`ginlong_apis` 及本次涉及的支持模块当前安装状态和版本。
- 当前配置的回传 Endpoint、超时、限流值、API User 项目权限，以及仓库 Ginlong 编码。
- 操作负责人、维护窗口、开始/结束时间和验证结果。

### 2.2 备份数据库、Filestore 和配置

1. 安排维护窗口；停止生产 Odoo Web/Worker 服务，或使用已验证的原子 Release 切换流程，避免代码和模块升级期间有 Worker 使用不同版本。
2. 记录当前 Git SHA，并保存当前代码/Release 目录及部署配置副本。
3. 备份目标 PostgreSQL 数据库。使用受控的 PostgreSQL 认证方式，不把密码写入命令历史：

   ```bash
   DATABASE_NAME="production_database"
   BACKUP_DIR="/secure/backup/location"
   BACKUP_STAMP="YYYYMMDD-HHMMSS"
   pg_dump --format=custom --file="$BACKUP_DIR/$DATABASE_NAME-$BACKUP_STAMP.dump" "$DATABASE_NAME"
   ```

4. 按 `odoo.conf` 的 `data_dir` 备份对应数据库的 Filestore：

   ```bash
   ODOO_DATA_DIR="/configured/odoo/data_dir"
   tar -czf "$BACKUP_DIR/$DATABASE_NAME-filestore-$BACKUP_STAMP.tar.gz" "$ODOO_DATA_DIR/filestore/$DATABASE_NAME"
   ```

5. 安全保存 `odoo.conf`、环境变量和 Odoo `ir.config_parameter` 中本次可能调整的配置。不要把含密码/Secret 的配置副本放入 Git 或普通工单附件。
6. 确认数据库备份文件和 Filestore 归档可读取，并记录存放位置。升级前数据库与 Filestore 必须成对备份。

### 2.3 Git Release 校验

在部署 checkout 中获取并切换到批准的 Release SHA：

```bash
git fetch origin
RELEASE_SHA="<approved-release-commit>"
git checkout --detach "$RELEASE_SHA"
git status --short
git rev-parse HEAD
```

确认工作区没有非预期修改，`HEAD` 等于部署单中的目标 SHA。对照生产 SHA 检查完整 Git 差异；至少确认上表中涉及的 Odoo 模块目录和依赖文件是否在差异中。保留差异清单作为部署记录。

## 3. Python 依赖

Ginlong 的额外依赖文件为 `mymodules/ginlong_apis/extra_requirements.txt`。必须使用 Odoo 服务的同一个 Python 虚拟环境安装：

```bash
ODOO_PYTHON="/path/to/odoo-venv/bin/python"
"$ODOO_PYTHON" -m pip install -r mymodules/ginlong_apis/extra_requirements.txt
"$ODOO_PYTHON" -m pip check
```

依赖版本和用途：

| 包 | 版本 | 用途及兼容说明 |
|---|---|---|
| `requests` | Python `<3.11` 为 `2.25.1`；`>=3.11` 为 `2.31.0` | Ginlong 回传 HTTP 客户端。版本条件与仓库根目录 Odoo `requirements.txt` 一致。 |
| `passlib` | `1.7.4` | WorldDepot API User Secret 的 bcrypt 验证接口。 |
| `bcrypt` | `4.0.1` | passlib 使用的 bcrypt 后端；版本与 `mymodules/worlddepot/requirements.txt` 对齐。 |

本次核对的开发环境为 Python `3.11.9`，其中 `requests 2.31.0`、`passlib 1.7.4`、`bcrypt 4.0.1` 已安装；passlib/bcrypt 的 hash/verify 行为验证通过。此证据不替代生产 Odoo Python 环境的 `pip check`。部署时不要无依据升级/降级这些包，也不要只升级 bcrypt 或 passlib 中的一项。

## 4. WorldDepot 与 Ginlong 模块安装/升级

确认生产 `addons_path` 包含本次 Release 中的 `mymodules`，且目标数据库正在运行受支持的 Odoo 18 环境。

### 4.1 已安装模块升级

停止 Odoo 服务后，先升级依赖和有 ACL 差异的模块，再升级 Ginlong：

```bash
ODOO_PYTHON="/path/to/odoo-venv/bin/python"
ODOO_BIN="/path/to/odoo-bin"
ODOO_CONF="/path/to/odoo.conf"
DATABASE_NAME="production_database"
"$ODOO_PYTHON" "$ODOO_BIN" -c "$ODOO_CONF" -d "$DATABASE_NAME" -u worlddepot,auditlog,column_reorder,wd_charge_pricing --stop-after-init
"$ODOO_PYTHON" "$ODOO_BIN" -c "$ODOO_CONF" -d "$DATABASE_NAME" -u ginlong_apis --stop-after-init
```

上述示例按审查窗口中五个有变化的模块编写。**执行前**从真实 Git diff 与生产 `ir.module.module` 安装状态生成模块清单；把命令中的支持模块列表删减为本次有差异且生产已安装的模块，若无差异则从 `-u` 列表删除。不要照抄并升级生产未安装的支持模块。

若 Ginlong 模块已有安装记录，使用 `-u ginlong_apis` 升级。Ginlong 模块尚未安装时，先确保 WorldDepot 已安装/升级，然后在 Apps 安装 Ginlong，或运行：

```bash
"$ODOO_PYTHON" "$ODOO_BIN" -c "$ODOO_CONF" -d "$DATABASE_NAME" -i ginlong_apis --stop-after-init
```

如果 WorldDepot 也尚未安装，先用 Apps 或 `-i worlddepot` 安装并确认成功，再安装 Ginlong。Ginlong manifest 声明依赖 `worlddepot`，但生产首次安装前仍须确认依赖模块及其既有业务配置已准备好。不要对已安装模块使用 `-i` 替代升级。

### 4.2 命令执行检查

- 两条升级命令均须退出码为 0；检查完整 Odoo 日志，确认无 XML、ACL、字段迁移、依赖或 registry 初始化错误。
- 通过 Odoo Apps/模块信息确认 `worlddepot` 与 `ginlong_apis` 均处于 Installed 状态，并确认 Ginlong manifest 版本为 `18.0.2.0.68`。WorldDepot manifest 当前为 `0.8.3`；版本号未变化不能代替代码 SHA 校验。
- 若升级中断或出现数据库结构错误，停止后续启动和用户写入操作，按回滚章节处理，不要反复升级碰运气。

## 5. 生产参数配置

模块升级完成后，通过管理员账号进入 Odoo **Settings → Ginlong APIs** 配置；不要把生产配置写进代码、文档或 Git。

### 5.1 回传 Endpoint

项目已确认的锦浪服务地址：

- 测试环境：`http://43.114.12.229:7003/API/WMS_JSON/{objectid}`
- 正式环境：`http://43.114.12.229:7004/API/WMS_JSON/{objectid}`

五个回传接口分别保存完整 URL，并使用对应 Object ID：

| API | 正式 Endpoint 路径 |
|---|---|
| API02 | `/API/WMS_JSON/TPL_Receipt_Confirmation` |
| API04 | `/API/WMS_JSON/TPL_Inbound_Completion` |
| API06 | `/API/WMS_JSON/TPL_Picking_Completed` |
| API08 | `/API/WMS_JSON/TPL_Shipment_Completed` |
| API10 | `/API/WMS_JSON/TPL_Stocktaking_Completed` |

在正式配置中使用已批准的 7004 环境完整 URL。上线时由双方确认网络访问和接口可达性；本手册不执行连接探测，也不代发真实业务回传。

### 5.2 其他业务配置

- **API User**：使用已批准的生产 API User；确认有效状态、所属 Project 和访问 API 权限。按安全流程配置/交付 Key、Secret，不在日志或工单中粘贴 Token。Token 由 API User 认证接口签发，默认有效 3600 秒。
- **Owner**：为会参与 Ginlong 业务的 Partner 设置正确 `ginlong_owner_code`。库存隔离与产品识别依据编码，不是联系人显示名称。
- **Warehouse**：为生产仓库设置 `ginlong_warehouse_code`。当前项目确认的仓库 Ginlong 编码为 `8013`；部署到不同仓库/环境前应由业务负责人核实对应关系，不能仅凭 Odoo 仓库名称推断。
- **限流**：API01/03/05/09 默认 10 次/秒，API07 默认 100 次/秒；只在双方确认后调整。
- **读取响应超时**：API02/04/06/08/10 分别配置，默认 60 秒，必须大于 0；连接超时固定 15 秒。确认接口设置没有沿用测试环境值。
- **响应字段**：`exceptionInfo` 上限为 4000 字符；超过时对外使用 3997 字符加 `...`，API Log 保留完整内容。

## 6. 服务重启与上线验证

### 6.1 启动服务

完成依赖安装、模块升级及参数复核后，按生产运维平台重启 Odoo 服务，例如：

```bash
ODOO_SERVICE="configured-odoo-service"
sudo systemctl restart "$ODOO_SERVICE"
sudo systemctl status "$ODOO_SERVICE" --no-pager
```

如使用容器、Supervisor 或托管平台，使用对应运维流程。确认全部 Web/Worker 进程都加载同一 Release SHA；不能只重启一个 Web Worker。

### 6.2 验证清单

按顺序记录每项实际结果：

1. Odoo 服务正常启动，日志没有模块加载、registry、依赖或数据库升级错误。
2. 确认生产实例运行 Release SHA；确认 `worlddepot`、`ginlong_apis` 和实际涉及的支持模块已安装/升级。
3. 管理员能打开 **WorldDepot → Ginlong APIs**；Ginlong API 日志、幂等记录菜单仅显示 Ginlong API01–API10 记录，审计数据只读。
4. 检查五个回传 Endpoint、每接口读取超时、入站限流配置、Owner 编码和 Warehouse `8013` 映射；核对实际生产参数，没有测试 URL。
5. 使用经批准的生产 API User，通过 Token API 获取短期 Token，并只在受控测试工具内进行认证检查；不把 Token 输出到 shell 日志、截图、API Log 或部署记录。
6. 可先用双方批准的 API09 请求做只读检查，确认请求 Owner/Warehouse 编码及响应字段；记下 API Log ID 和结果。该检查不得被表述为库存同步或真实业务链验收。
7. API01/03/05 的写入以及 API02/04/06/08/10 的回传会产生业务记录或真实外部副作用。只有在双方已批准的生产验证窗口和专用业务单号下执行；否则只检查设置，不发送请求。
8. 验证 API Log 记录真实接口、业务键、响应状态和完整异常信息，同时不显示认证凭据。

上线验证记录至少包含：目标 SHA、模块状态/版本、配置复核人、只读 API09 的请求时间与 API Log ID（如已批准执行）、问题及处置。不能将内部 Mock、自动化测试或本地开发环境结果记成生产验证通过。

## 7. 回滚方案

若升级失败、Odoo 无法启动或关键业务入口异常：

1. 立即停止 Web/Worker 服务，暂停 Ginlong API 写入及回传操作。
2. 记录失败日志、目标 SHA 和错误，不在已失败数据库上反复尝试不相关变更。
3. 将代码回到部署单记录的 `ROLLBACK_SHA`（或切回上一份不可变 Release 目录），并恢复此前的 Python 依赖版本。
4. 如果 Odoo 模块升级已经修改数据库结构，使用**同一时间点**的数据库备份和 Filestore 备份恢复；不要只回滚代码却保留不兼容的 schema。恢复数据库会丢弃备份时间之后的写入，执行前需业务负责人和运维确认数据影响。
5. 恢复需要的旧 Endpoint/系统配置；如果从完整数据库备份恢复，配置也会恢复到备份时状态。
6. 启动上一 Release，检查服务、模块状态、日志和用户登录。未经验证不要恢复生产 Ginlong 回传按钮操作。
7. 保存回滚时间、恢复 SHA、备份标识、数据影响、验证结果及后续修复负责人。

如果不能接受恢复备份导致的业务数据回退，不要执行数据库恢复；保持写操作暂停并提交兼容修复方案，经批准后前向修复。

## 8. 发布记录模板

```text
环境 / 数据库：
生产原 SHA：
目标 Release SHA：
回滚 SHA：
Git 差异模块：
变更模块及版本：
Python 版本及依赖检查：
数据库 / Filestore 备份位置：
升级命令及退出状态：
Endpoint / Warehouse 编码复核：
服务重启及进程 SHA：
上线验证结果 / API Log ID：
回滚情况：
操作人 / 时间：
```
