# Z-AgentHub 集成示例：zWiki-LF 原生 MCP 接入 Hub

本目录给出把 zWiki-LF 的 **后台 MCP 服务** 注册到 Z-AgentHub 的最小配置与验证方式。zWiki-LF 自带原生 MCP（HTTP + stdio），不依赖第三方 MCP SDK；Z-AgentHub 只需在 `sources.mcp_servers` 登记即可看到 `mcp__zwiki__*` 工具。

> Z-AgentHub 是独立仓库，不随 zWiki-LF 打包；这里只提供配置与操作说明。完整协议与 30 个工具说明见 [docs/MCP_API.md](../../docs/MCP_API.md)。

## 两条链路

```text
后台服务器：zWiki-LF Flask 服务 /mcp  ←  Z-AgentHub sources.mcp_servers（id=zwiki）
前台维护台：浏览器 → zWiki-LF /api/agenthub/* 代理 → Z-AgentHub /mcp（发现并调用 Hub 工具）
```

- **后台接入**：zWiki-LF 作为 MCP Server 暴露页面、搜索、提交、审核、演示数据、RAG 等工具，由 Z-AgentHub 统一发现和调度。
- **前台接入**：zWiki-LF 维护台（`/console`）作为 MCP Client 连到 Z-AgentHub `/mcp`，在网页里直接列出并调用 `mcp__zwiki__*` 与 Hub 其他工具；未配置 Hub 时仍可直接调用本机 Wiki MCP。

## 文件

- `z_agenthub.zwiki.json`：基于 Z-AgentHub 示例配置改写，监听 `127.0.0.1:19261`，演示令牌 `zah-demo-token`，登记 zWiki MCP（`id=zwiki`、`url=http://127.0.0.1:8790/mcp`、`Authorization: Bearer zwiki-mcp-demo-token`、`risk=write`、`timeout_s=30`），并关闭无关的 LingoFuse / RAG 开关。
- `../../scripts/test_mcp_agenthub.py`：自动拉起 zWiki 服务与真实 Z-AgentHub，验证 HTTP / stdio / Hub 绑定 / 前台代理全链路。

## 起步步骤

1. 准备 Python 3 与 Z-AgentHub 仓库目录（包含 `src/hub_server.py`）。

2. 准备一份本地运行配置（不要把真实令牌提交到仓库）。复制 `config/service.json` 为 `config/service.local.json`，加入：

```json
{
  "host": "127.0.0.1",
  "port": 8790,
  "mcp": { "token": "zwiki-mcp-demo-token", "allow_writes": true },
  "agenthub": {
    "base_url": "http://127.0.0.1:19261",
    "token": "zah-demo-token",
    "timeout_s": 8
  }
}
```

3. 启动 zWiki-LF 后台服务（终端 A）：

```powershell
python wiki_lf_service.py --web-only --config config\service.local.json
```

服务同时提供网页、LingoFuse（非 `--web-only` 时）、HTTP API 与 `POST http://127.0.0.1:8790/mcp`。

4. 启动 Z-AgentHub（终端 B）：

```powershell
python -X utf8 <Z-AgentHub目录>\src\hub_server.py --config integrations\z-agenthub\z_agenthub.zwiki.json --quiet
```

配置里的 `workspace` 是相对路径 `.`，建议把配置复制到 Z-AgentHub 的工作目录后再传 `--config`，或按需调整 `workspace` 与 `.z_agenthub/` 路径。

5. 验证 Hub 已注册 zWiki 工具：

```powershell
$h = @{ Authorization = 'Bearer zah-demo-token' }
(Invoke-RestMethod -Uri http://127.0.0.1:19261/api/tools -Headers $h).tools |
  Where-Object { $_.name -like 'mcp__zwiki__*' } | Select-Object -ExpandProperty name
```

应看到 30 个工具：`mcp__zwiki__wiki_status`、`wiki_list_pages`、`wiki_get_page`、`wiki_search`、`wiki_history`、`wiki_diff`、`wiki_recent`、`wiki_submissions`、`wiki_submission`、`wiki_demo_status`、`wiki_rag_status`、`wiki_rag_search`、`wiki_rag_ask`、`wiki_import_capabilities`、`wiki_import_docs`、`wiki_import_job`、`wiki_import_web`、`wiki_save_page`、`wiki_delete_page`、`wiki_revert_page`、`wiki_submit`、`wiki_ingest`、`wiki_review`、`wiki_demo_load`、`wiki_rag_sync`、`wiki_library_capabilities`、`wiki_library_list`、`wiki_library_get`、`wiki_library_submit`、`wiki_library_split`。

6. 经 Hub 的 `/mcp` 调用示例：

```powershell
$body = @{
  jsonrpc = '2.0'; id = 1; method = 'tools/call'
  params = @{ name = 'mcp__zwiki__wiki_search'; arguments = @{ q = '演示'; limit = 3 } }
} | ConvertTo-Json -Depth 8 -Compress
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:19261/mcp -Headers $h -ContentType 'application/json' -Body $body
```

或打开 `http://127.0.0.1:8790/console`，在「MCP 工具调用」面板选择「Z-AgentHub 工具」，即可列出并调用 Hub 工具。

## stdio 方式（可选）

Z-AgentHub 的 `sources.mcp_servers` 也支持 stdio。把上面的 `mcp_servers` 条目替换为：

```json
{
  "id": "zwiki",
  "language": "python",
  "transport": "stdio",
  "command": ["python", "wiki_mcp.py", "--stdio", "--config", "config/service.local.json"],
  "cwd": "<zWiki-LF仓库目录>",
  "risk": "write",
  "timeout_s": 30
}
```

stdio 与 HTTP 使用同一个 `WikiMCPCore`，工具清单和返回格式完全一致。

## 通用 MCP 客户端（不绑定 Z-AgentHub）

zWiki-LF 的 MCP 是标准协议，可独立接入任意客户端：

- **Streamable HTTP**：URL 填 `http://127.0.0.1:8790/mcp`；若启用了 `mcp.token`，请求头加 `Authorization: Bearer <token>` 或 `X-MCP-Token: <token>`。
- **stdio**：命令 `python wiki_mcp.py --stdio`，工作目录为本仓库根目录（可加 `--config <路径>`）。
- 协议版本 `2025-06-18`，支持 `initialize`、`ping`、`tools/list`、`tools/call`、`resources/list`、`prompts/list` 与 notifications。

## 自动化验证

不用手工起两个终端，直接运行仓库脚本即可完成全链路断言（真实 zWiki 服务 + 真实 Z-AgentHub）：

```powershell
python scripts\test_mcp_agenthub.py --workdir <tmp-dir>
```

脚本会自行选择空闲端口、生成临时配置、在结束时停掉两个子进程；通过时末尾输出 `RESULT zwiki mcp + agenthub: PASS`。

## 安全提醒

- 演示令牌 `zwiki-mcp-demo-token` / `zah-demo-token` 是公开写在仓库里的本机演示值，部署前必须替换成强随机值，或用 `env:` 引用环境变量。
- zWiki MCP 与 Z-AgentHub 默认只监听回环地址；HTTP 不加密。跨机部署应放在 TLS、VPN 或 SSH 隧道之后，并在反向代理层限制来源。
- `wiki_delete_page`、`wiki_demo_load(reset)` 会删除或重置数据；不需要写能力时把 `mcp.allow_writes` 设为 `false`，仅开放 13 个只读工具。
- 前台维护台通过后端代理访问 Hub，令牌只保存在服务端配置中，不会下发到浏览器。