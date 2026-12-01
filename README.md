# 社团物资借用

社团的投影仪、对讲机、展架散在几个人手里，借还靠群里喊一句，没人记得清谁借了什么、什么时候该还。这个项目把这件事收进一个能问、能查、能落单的系统。

AI 在这里不是装饰：物品有别名（投影 / 投影机 / projector），时间说法口语化（"下周三晚上"），用途是自然语言——这些用下拉框接不住。

## 结构

```
backend/            Django 业务与权限（唯一的写入方），含 API 与网页界面
mcp/                MCP Server（stdio，把两个能力交给 AI）
dsh-plugin/         dsh web 业务界面（挂 conversation.input.dock）
dsh-plugin-theme/   外观切换插件（深色 / 浅色 / 跟随系统）
```

调用链：

```
dsh web 界面 --只读快照--> dsh Agent --MCP--> mcp --HTTP--> Django --SQLite
```

界面不接触令牌，所有数据由 dsh 宿主代取。

## 两个入口

同一套数据，两条路径：

| 入口 | 地址 | 说明 |
|---|---|---|
| AI 对话 | `http://106.53.72.211/` | 说"我要借投影仪"，Agent 通过 MCP 调后端 |
| 网页手动 | `http://106.53.72.211/club/` | 服务端渲染，自己点着借、还、审批，完全不经过 AI |

手动界面是后补的：AI 是唯一入口时，网络抖一下、令牌失效一次就没法借东西了。两条通道共用同一套 models 与库存校验，`LoanLog` 记录两边都能看到。

## 快速开始

完整的启动步骤、接口说明、部署与排错都在 **[backend/README.md](backend/README.md)**。

三步预览：

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # 改掉 DJANGO_SECRET_KEY
.venv/bin/python manage.py migrate && .venv/bin/python manage.py shell < seed.py
.venv/bin/python manage.py runserver 127.0.0.1:8001
```

演示账号：`admin / admin123456`（物资管理员）、`chenyu / test123456`（成员）。

## 数据表

四张表，关系一眼能看完：

| 表 | 作用 |
|---|---|
| `Member` | 成员档案，一对一挂 `User`，带角色（成员 / 管理员）和接口令牌 |
| `Item` | 物资，`aliases` 存别名，支撑"投影机"这种口语查询 |
| `Loan` | 借用单，状态从待确认走到已借出、已归还 |
| `LoanLog` | 操作记录，每一次状态变化都留痕 |

设计取舍：库存扣减放在"管理员确认"而不是"提交申请"，避免申请占住库存却没人来领；扣减时用 `select_for_update()` 包住，防止并发超借。

## 不暴露给 AI 的接口

`approve`（管理员审批）不给 AI 调用——那是替人担责的决定。`register` 和全量借用列表同样不暴露。理由写在 `mcp/server.py` 的注释里。

## 已知限制

- SQLite 单文件，适合社团规模；并发量大要换 Postgres。
- 站内 http 明文，仅在内网或临时演示用，正式使用应上 https。
- 界面依赖 dsh web 的插件槽位，脱离 dsh 不可单独运行。
