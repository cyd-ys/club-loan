# 社团物资借用

社团的投影仪、对讲机、展架散在几个人手里，借还靠群里喊一句，没人记得清谁借了什么、什么时候该还。这个项目把这件事收进一个可以问、可以查、能落单的系统里。

AI 不是装饰：物品有别名（投影 / 投影机 / projector），时间说法口语化（"下周三晚上"），故障和用途都是自然语言——这些用下拉框接不住。

## 架构

```
dsh web 插件界面（club-panel）
        │  只读快照，不持令牌
        ▼
dsh Agent ──MCP(stdio)──> club-mcp ──HTTP──> Django API
                                                  │
                                            SQLite（4 张表）
```

- **Django**：业务与权限，唯一的写入方。
- **MCP Server**：把「查物资」「建借用单」两个能力交给 AI，其余接口不暴露。
- **dsh web 插件**：输入框上方的快捷入口，内容来自后端接口，不硬编码。

## 环境要求

| 组件 | 版本 |
|---|---|
| Python | 3.12+ |
| Django | 5.1 |
| Node（仅 dsh 插件需要） | 24.9+ |
| 操作系统 | Ubuntu 24.04 / macOS / Windows 均可 |

## 本地启动（后端）

```bash
cd club-assets
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p data

# 配置环境变量
cp .env.example .env
# 编辑 .env：至少把 DJANGO_SECRET_KEY 换成随机串，DJANGO_DEBUG=1

.venv/bin/python manage.py makemigrations assets
.venv/bin/python manage.py migrate
.venv/bin/python manage.py shell < seed.py

.venv/bin/python manage.py runserver 127.0.0.1:8001
```

跑完后 `curl http://127.0.0.1:8001/api/health` 应返回 `{"ok": true, ...}`。

演示账号（seed.py 生成）：

| 账号 | 密码 | 角色 |
|---|---|---|
| admin | admin123456 | 物资管理员 |
| chenyu | test123456 | 成员 |
| zhaolei | test123456 | 成员 |

## 接口

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/health` | 健康检查 | 公开 |
| POST | `/api/register` | 注册 | 公开 |
| POST | `/api/login` | 登录，返回接口令牌 | 公开 |
| GET | `/api/me` | 当前身份 | 登录 |
| GET | `/api/items?q=投影机` | 查物资（支持别名） | 登录 |
| GET | `/api/loans/mine` | 我的借用单 | 登录 |
| POST | `/api/loans` | 创建借用申请 | 登录 |
| POST | `/api/loans/{id}/return` | 归还 | 本人或管理员 |
| POST | `/api/loans/{id}/cancel` | 取消待确认的单 | 本人 |
| POST | `/api/loans/{id}/approve` | 确认/拒绝 | 管理员 |
| GET | `/api/loans` | 全部借用单 | 管理员 |

认证两种：浏览器 session、请求头 `X-Auth-Token: <token>`（MCP 用这个）。

## 网页界面

服务端渲染，给用户手动操作，全程不经过 AI。和上面的接口共用同一套 models 与库存校验。

| 页面 | 路由 | 说明 |
|---|---|---|
| 物资广场 | `/` | 搜索、分类筛选、弹窗提交借用 |
| 我的借用 | `/my` | 查看进度、归还、取消待确认的单 |
| 借用单详情 | `/my/<id>` | 操作时间线 |
| 审批台 | `/approvals` | 管理员确认借出 / 拒绝（仅管理员） |
| 登录 / 注册 | `/login`、`/register` | 登录页带演示账号一键登录 |

部署在 nginx 的 `/club/` 子路径下（`proxy_pass` 剥掉了前缀），必须设 `DJANGO_SCRIPT_NAME=/club`，否则 `{% url %}` 生成的链接会丢前缀、跳到 dsh web 去。路由一律不带结尾斜杠。

## MCP Server

```bash
cd club-mcp
python3 -m venv .venv
.venv/bin/pip install "mcp<2" httpx

export CLUB_API_BASE=http://127.0.0.1:8001/api
export CLUB_API_TOKEN=<登录拿到的 token>
.venv/bin/python server.py
```

两个工具：

- `query_items(keyword)` —— 按名称/别名查物资与可借数量，留空列全部。
- `create_loan(item_id, quantity, purpose, due_at)` —— 创建借用申请，归还时间用 `YYYY-MM-DD HH:MM`。

**不暴露的接口**：`approve`（管理员审批，AI 不该替人做担责决定）、`register`（账号创建）、`/api/loans` 全量列表（越权风险）。

## dsh web 插件

```bash
dsh plugin --profile web add -w <本仓库>/club-panel
```

插件挂在 `conversation.input.dock`（输入框上方），两行：快捷入口 + 可借物资。数据由宿主代取后以只读快照下发，前端不接触令牌。

宿主需要两个环境变量（写进 systemd 或 shell）：

```
CLUB_API_BASE=http://127.0.0.1:8001/api
CLUB_API_TOKEN=<成员令牌>
```

## 部署（Ubuntu + Nginx）

```bash
# 后端
sudo cp deploy/club-assets.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now club-assets

# Nginx：把 /club/ 反代到 8001
location /club/ {
    proxy_pass http://127.0.0.1:8001/;
    proxy_set_header Host $host;
}
```

验证守护：`kill -9 $(systemctl show -p MainPID --value club-assets)`，8 秒内应自动恢复，`systemctl is-active` 返回 `active`。

## 常见错误

| 现象 | 原因 | 处理 |
|---|---|---|
| `That port is already in use` | 8001 被旧进程占用 | `ss -tlnp \| grep 8001` 找到 pid 后 kill |
| `no such table: assets_item` | 没执行迁移 | 重跑 `migrate`，确认 `.env` 里 `DJANGO_DB_PATH` 指向同一个库 |
| `DisallowedHost` | `DJANGO_ALLOWED_HOSTS` 没包含访问域名 | 把它加进 `.env` 后重启 |
| MCP 报 `Connection closed` | `mcp` 装成了 2.x | `pip install "mcp<2"` |
| 插件面板空白 | 宿主缺 `CLUB_API_TOKEN` | 补环境变量后重启 dsh |
| `dangerouslyDisableSandbox` 无关报错 | 忽略 | — |

## 目录

```
club-assets/        Django 后端（models / views / 迁移 / 部署）
club-mcp/           MCP Server（stdio）
club-panel/         dsh web 插件（宿主 + 前端）
```
