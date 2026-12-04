# BeeSmart Developer Portal 宝塔正式发布手册

## 1. 正式部署架构

Developer Portal 是纯静态站点。`build_site.py` 只在本地生成发布文件，不是服务器运行程序。正式发布统一使用 zgate 上的宝塔「HTML项目」，由 Nginx 通过 HTTPS 提供静态文件。

| 配置项 | 正式值 |
|---|---|
| 部署服务器 | 现有 zgate |
| 域名 | `developer.beesmartlogistics.com` |
| DNS 管理 | AWS Route 53 |
| 宝塔网站类型 | HTML 项目 |
| 网站根目录 | `/www/wwwroot/developer.beesmartlogistics.com` |
| Web Server | Nginx |
| 访问协议 | HTTPS，443 |
| Python 运行环境 | 不需要 |
| PostgreSQL | 不需要 |
| 独立 EC2 | 不需要 |
| 新增监听端口 | 不需要 |
| 反向代理 | 不需要 |

正式站点只需上传 `index.html` 和 `assets/`。不在服务器运行 Python，不配置应用进程，不需要数据库。

> 本手册依据上述目标架构编写。zgate 当前站点占用、AWS Route 53 解析及 SSL 证书覆盖情况尚未检查；首次正式发布前需按第 4 节核实。不得覆盖同域名或根目录下已有业务站点。

## 2. 本地构建与打包

Markdown 是唯一文档内容源。修改正式 Markdown 或 `site_template/` 后，在仓库根目录执行：

```sh
python3 docs/wd_api_platform/external_api/build_site.py
cd docs/wd_api_platform/external_api/site
zip -r ../beesmart-developer-portal.zip index.html assets
```

构建产物为 `docs/wd_api_platform/external_api/site/`。发布包 `docs/wd_api_platform/external_api/beesmart-developer-portal.zip` 解压后应直接包含：

```text
index.html
assets/
├── beesmart-logo.png
├── portal.css
└── portal.js
```

不要把 `site/` 目录本身嵌套进网站根目录；不要上传 Markdown、构建脚本或 `site_template/`；不要在服务器直接改生成的 `index.html`。

## 3. 在宝塔配置 HTML 项目

### 3.1 首次建站

1. 登录 zgate 的宝塔面板，进入「网站 → HTML项目 → 添加项目」。
2. 绑定域名 `developer.beesmartlogistics.com`。
3. 网站根目录设为 `/www/wwwroot/developer.beesmartlogistics.com`。
4. 创建站点后，确认宝塔为该域名配置的是 Nginx HTML 静态站点。不要创建 Python 项目、反向代理或新的应用端口。

如果域名或根目录已经被使用，先停止发布并确认现有站点用途，不要覆盖现有文件。

### 3.2 DNS 与 HTTPS

1. 在 AWS Route 53 检查 `developer.beesmartlogistics.com` 当前记录。按 zgate 现有对外网络入口设置记录目标；不要猜测或复用未经核实的 IP。
2. 在宝塔 HTML 项目「设置 → 域名管理」确认域名已绑定。
3. 在「设置 → SSL」检查证书是否有效且覆盖 `developer.beesmartlogistics.com`；若没有，申请或部署证书并启用 HTTPS。
4. 检查 zgate 的 Nginx 和云端/系统防火墙现有 `80/443` 入口。此次不增加端口或单独服务器。

该网站没有 SPA 路由，不需要配置 `try_files` 伪静态规则。

### 3.3 上传首版文件

1. 在宝塔「文件」中打开 `/www/wwwroot/developer.beesmartlogistics.com`。
2. 上传 `beesmart-developer-portal.zip` 并解压。
3. 确认 `index.html` 直接位于网站根目录，`assets/` 与之同级。
4. 确认 Nginx 可读文件。通常文件权限为 `644`、目录权限为 `755`。

## 4. 首次发布前现场核对

以下项目当前未验证，正式上线操作人需在宝塔和 AWS 控制台实际确认并在发布记录中注明结果：

- zgate 是否已有 `developer.beesmartlogistics.com` 站点或路径冲突。
- zgate 的现有公网入口及 AWS Route 53 记录目标。
- Nginx 是否正常运行并可提供该域名的 `80/443` 服务。
- SSL 证书是否覆盖该域名、有效且可自动续期。
- 宝塔 HTML 项目的最终站点根目录是否为 `/www/wwwroot/developer.beesmartlogistics.com`。

若以上任一项与本手册不符，先更新发布记录和部署参数，再发布；不得自行新建 EC2 或开放新应用端口作为绕行方案。

## 5. 发布后验证

在浏览器访问 `https://developer.beesmartlogistics.com/`，确认：

1. 首页能加载，默认语言为 English，中英文切换可用。
2. 左侧目录、正文和章节导航显示正常，桌面与手机布局可用。
3. 文档搜索、JSON 高亮及复制功能可用。
4. 浏览器开发者工具 Network 中 `assets/portal.css`、`assets/portal.js`、`assets/beesmart-logo.png` 返回 `200`，无 404。
5. 页面使用有效 HTTPS 证书，没有混合内容或 CDN 依赖。

也可在服务器终端检查：

```sh
curl -I https://developer.beesmartlogistics.com/
curl -I https://developer.beesmartlogistics.com/assets/portal.css
curl -I https://developer.beesmartlogistics.com/assets/portal.js
curl -I https://developer.beesmartlogistics.com/assets/beesmart-logo.png
```

期望资源请求均返回 `200 OK`。浏览器仍显示旧文件时，执行强制刷新（Windows/Linux：`Ctrl+F5`；macOS：`Command+Shift+R`）。

## 6. 后续版本更新与回滚

### 6.1 发布步骤

1. 记录本次协议版本、Git Commit、发布时间和发布人员。
2. 本地重新构建并打包，确认包内只有入口文件及静态资源。
3. 在宝塔备份当前网站根目录中的 `index.html` 和完整 `assets/` 目录，将备份路径写入发布记录。
4. 上传新 `assets/` 后再上传新 `index.html`，避免新页面先引用尚未上传的资源。
5. 按第 5 节完成线上检查，并在发布记录填写结果。

### 6.2 回滚步骤

1. 从发布记录找到上一个已验证版本及其备份路径。
2. 将备份的 `assets/` 和 `index.html` 恢复到 `/www/wwwroot/developer.beesmartlogistics.com`。
3. 强制刷新浏览器，并重新执行第 5 节的关键检查。
4. 在发布记录中注明回滚时间、执行人、回滚到的 Git Commit 和检查结果。

静态 HTML 发布不需要重启 Python 服务或应用进程；如果只是更新文件，也不需要重启 Nginx。

## 7. 发布版本记录

每次发布（包括首次发布）填写一行。尚未执行的字段保持待填写，不预填虚构信息。

| 发布版本 | 协议版本 | Git Commit | 发布时间（Asia/Shanghai） | 发布人员 | 备份/回滚版本 | 验证结果及备注 |
|---|---|---|---|---|---|---|
| 待首次正式发布 | BeeSmart WMS Standard API & Webhook Integration Specification v1.0 | 待填写 | 待填写 | 待填写 | 待填写 | 待发布 |

## 8. 官方说明

宝塔官方将纯静态网站归为 HTML 项目，支持直接上传 `index.html` 和 CSS、JS、图片资源；Python 项目用于运行 Python 服务程序。本门户只采用 HTML 项目部署：[宝塔 HTML 静态项目文档](https://docs.bt.cn/user-guide/site/html/)。
