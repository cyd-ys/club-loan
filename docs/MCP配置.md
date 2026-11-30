# MCP 配置片段

## WorkBuddy / 通用 MCP 客户端（`mcp.json`）

令牌与绝对路径已脱敏，按你本机的实际位置替换。

```json
{
  "mcpServers": {
    "club-assets": {
      "command": "<你的 Python 解释器路径>",
      "args": ["<仓库路径>/club-mcp/server.py"],
      "env": {
        "CLUB_API_BASE": "http://127.0.0.1:8001/api",
        "CLUB_API_TOKEN": "<登录后拿到的成员令牌>",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

`CLUB_API_TOKEN` 从 `POST /api/login` 的返回里取，每个成员一个，不要用管理员的。

## dsh web（`cordis.patch.yml`）

dsh 用 Cordis 插件加载 MCP，一个 server 对应一个实例：

```yaml
- insert:
    - id: club-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        transport: stdio
        serverName: club
        command: <你的 Python 解释器路径>
        args:
          - <仓库路径>/club-mcp/server.py
        env:
          CLUB_API_BASE: 'http://127.0.0.1:8001/api'
          CLUB_API_TOKEN: '<成员令牌>'
          PYTHONIOENCODING: utf-8
        cwd: <仓库路径>/club-mcp
        toolCallTimeoutMs: 15000
        closeTimeoutMs: 5000
        expandTemplates: false
        failOnStartupError: false
```

工具在模型侧的名字形如 `mcp__club__query_items`。

## 为什么只配两个工具

源码里 import 的就是 `query_items` 与 `create_loan`，其余接口不注册。筛选理由：

| 接口 | 暴露 | 理由 |
|---|---|---|
| `GET /items` | ✅ | 只读，是回答"能不能借"的前提，有信息增益 |
| `POST /loans` | ✅ | 产出可验证的结果（一张单号），且提交后仍需人工审批 |
| `POST /loans/{id}/approve` | ❌ | 审批是替人担责的决定，AI 不能自己批自己的单 |
| `GET /loans`（全部） | ❌ | 含他人信息，越权风险 |
| `POST /register` | ❌ | 账号创建不该由对话触发 |

## 验证 MCP 是否连上

```bash
# 服务端日志出现这行，说明 dsh 已经拉到工具列表
grep "ListToolsRequest" /var/log/dsh-web.log
```

或用仓库里的 `club-mcp/test_client.py` 直接跑一遍四个场景（正常查询、查不到、建单成功、超量被拒）。
