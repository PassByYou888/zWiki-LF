# zWiki-LF MCP API 与 Z-AgentHub 接入（v0.4 起，v0.10 更新）

zWiki-LF 在后台服务器与前台维护工具两层同时接入标准 Model Context Protocol（MCP）：

- **后台服务器**：`src/zwikilf/mcp.py` 的 `WikiMCPCore` 同时服务 Streamable HTTP 与 stdio 两种传输，当前暴露 30 个任务导向工具（18 个只读 + 12 个写工具），其中 v0.8 新增 `wiki_import_web`，v0.9 新增 `wiki_import_capabilities`、`wiki_import_docs`、`wiki_import_job`，v0.10 新增 `wiki_library_capabilities`、`wiki_library_list`、`wiki_library_get`、`wiki_library_submit`、`wiki_library_split`。
- **前台维护台**：`/console` 与 `/submit` 通过后端代理调用 Z-AgentHub `/mcp` 或本机 Wiki MCP，浏览器不接触任何令牌；`/library` 页面也提供服务端代理的媒体库工具入口。
- **Z-AgentHub 绑定**：`integrations/z-agenthub/z_agenthub.zwiki.json` 把 zWiki 登记为 Hub 的 `sources.mcp_servers`，Hub 启动后自动发现全部 `mcp__zwiki__*` 工具（当前 30 个）；也可通过 Hub 统一调用其他工具。

## 1. 传输与协议

### 1.1 Streamable HTTP

- 地址：`POST http://<host>:<port>/mcp`（默认 `http://127.0.0.1:8790/mcp`）。
- 协议版本：`2025-06-18`；`serverInfo`：`{"name":"zwiki-lf-mcp","version":"<当前 __version__，v0.10.0 为 0.10.0>"}`。
- 支持方法：`initialize`、`notifications/*`（HTTP 202 空响应）、`ping`、`tools/list`、`tools/call`、`resources/list`（空列表）、`prompts/list`（空列表），以及 JSON-RPC 批量请求数组。
- `GET /mcp` 返回 405（不提供 SSE 流），`OPTIONS /mcp` 返回 204（CORS 预检）。
- 请求体上限：`mcp.max_body_bytes`，默认 `8388608`（8 MiB）；超限返回 HTTP 400。
- 关闭：`mcp.http_enabled: false` 时不挂载 `/mcp`。

### 1.2 stdio

```powershell
python wiki_mcp.py --stdio
python wiki_mcp.py --stdio --config config\service.local.json
python wiki_mcp.py --info
python wiki_mcp.py --list-tools
```

`--stdio` 使用换行分隔的 JSON-RPC 2.0 消息（每行一条）；日志写入 stderr，不污染 stdout。`--info` 输出服务名、协议版本、工具数量与鉴权要求；`--list-tools` 输出 `tools/list` 结果。

### 1.3 鉴权与错误

- 配置 `mcp.token` 非空时，客户端需携带 `Authorization: Bearer <token>` 或 `X-MCP-Token: <token>`（支持 `env:变量名`）。
- 鉴权失败：HTTP 401，JSON-RPC 错误码 `-32001`。
- JSON-RPC 错误码：`-32700` 解析错误、`-32600` 无效请求、`-32601` 方法不存在、`-32602` 参数无效。
- 工具结果格式：

```json
{
  "content": [{"type": "text", "text": "{\"ok\":true,\"data\":{...}}"}],
  "structuredContent": {"ok": true, "data": {"...": "..."}},
  "isError": false
}
```

- 工具业务错误：`isError: true`，`structuredContent` 为 `{"ok":false,"error":{"code":"INVALID_ARGUMENT","message":"slug is required"}}`；`mcp.allow_writes: false` 时写工具返回 `FORBIDDEN`。

## 2. 工具清单（30 个）

只读工具（18 个）：

- `wiki_status` — 服务健康、页面/修订/审核统计、演示模式、RAG 与 MCP 信息。
- `wiki_list_pages` — 分页列出页面，参数 `category` / `tag` / `limit` / `offset` / `sort`。
- `wiki_get_page` — 按 `slug` 或标题读取页面全文，参数 `slug*`、`with_history`。
- `wiki_search` — 搜索标题、正文、摘要与标签，参数 `q*`、`limit`。
- `wiki_history` — 查看页面修订历史，参数 `slug*`。
- `wiki_diff` — 对比两个修订版本，参数 `slug*`、`from_rev`、`to_rev`。
- `wiki_recent` — 最近活动流，参数 `limit`、`kind`。
- `wiki_submissions` — 审核队列列表，参数 `status`、`limit`。
- `wiki_submission` — 单条提交详情，参数 `id*`。
- `wiki_demo_status` — 演示数据载入状态。
- `wiki_rag_status` — RAG / Weaver 协同状态，参数 `probe`。
- `wiki_rag_search` — RAG 混合检索，参数 `query*`、`top_k`、`alpha`、`hybrid`。
- `wiki_rag_ask` — RAG 问答，参数 `question*`、`top_k`。
- `wiki_import_capabilities` — 查看导入中心能力：424 种格式、6 大格式组、LingoFuse 与 Notepad++ 全部源代码后缀、高亮引擎与统计（v0.9）。
- `wiki_import_job` — 查询文档导入任务进度与结果，参数 `job_id*`、`wait_seconds`（0–600，默认 0）（v0.9）。
- `wiki_library_capabilities` — 媒体与文件库能力：大小上限、支持模式（archive/split）、媒体类型、blob 存储与接口说明（v0.10）。
- `wiki_library_list` — 列出并筛选媒体/文件条目，参数 `kind`、`category`、`q`、`limit`、`offset`（v0.10）。
- `wiki_library_get` — 按 `id` 或 `sha256` 读取单条媒体/文件详情（含拆分生成的页面 slug 与下载/媒体 URL）（v0.10）。

写工具（12 个）：

- `wiki_save_page` — 新建或更新页面，参数 `title*`、`content*`、`slug`、`summary`、`author`、`category`、`tags`、`comment`、`force`。
- `wiki_delete_page` — 删除页面及修订，参数 `slug*`、`actor`。
- `wiki_revert_page` — 回退到历史修订并生成新修订，参数 `slug*`、`rev*`、`actor`。
- `wiki_submit` — 外部提交单条内容进入审核队列，参数 `title*`、`content*`、`source`、`author`、`summary`、`category`、`tags`、`url`、`dedupe_key`、`target_slug`、`attach_mode`。
- `wiki_ingest` — 批量提交，参数 `items*`（单次最多 200 条）、`source`、`author`、`category`、`tags`。
- `wiki_review` — 审核提交，参数 `id*`、`action*`（`approve` / `reject`）、`reviewer`、`note`。
- `wiki_demo_load` — 载入演示数据，参数 `action`（`load` / `reset`）、`actor`。
- `wiki_rag_sync` — 推送单页或触发 Weaver 同步，参数 `slug`、`full`、`category`、`max_pages`、`actor`。
- `wiki_import_web` — 网页镜像导入，参数 `url*`、`title`、`include_links`、`depth`、`max_pages`、`category`、`tags`、`author`、`review`、`html`、`timeout_s`、`max_asset_mb`（v0.8）。
- `wiki_import_docs` — 一键导入目录或文件，参数 `roots` / `paths` / `root`、`groups`、`exts`、`mode`、`category`（默认 `auto`）、`tags`、`recursive`、`max_files`、`max_file_mb`、`author`、`wait_seconds`（0–600，默认 0）（v0.9）。
- `wiki_library_submit` — 把本地路径文件/目录提交到媒体与文件库，参数 `paths` / `path`、`mode`（`archive` 整文件存档 / `split` 拆分为知识库）、`kind`、`title`、`summary`、`category`、`tags`、`author`、`recursive`、`max_files`、`wait_seconds`（v0.10）。
- `wiki_library_split` — 把已存档条目拆分为 Wiki 页面，参数 `id*`（或 `sha256`）、`title`、`summary`、`category`、`tags`、`author`（v0.10）。

参数名后带 `*` 为必填；完整 JSON Schema 可通过 `tools/list`、`python wiki_mcp.py --list-tools` 或 `GET /api/mcp/tools` 获取。

### 2.1 媒体与文件库工具调用示例（v0.10）

```json
{"jsonrpc":"2.0","id":20,"method":"tools/call","params":{
  "name":"wiki_library_capabilities","arguments":{}}}
```

```json
{"jsonrpc":"2.0","id":21,"method":"tools/call","params":{
  "name":"wiki_library_submit","arguments":{
    "paths":["media/demo.mp4","handbook/guide.pdf"],
    "mode":"split","category":"media","tags":["demo"],"wait_seconds":30}}}
```

```json
{"jsonrpc":"2.0","id":22,"method":"tools/call","params":{
  "name":"wiki_library_submit","arguments":{
    "path":"archive/design.zip","mode":"archive","title":"设计稿归档"}}}
```

```json
{"jsonrpc":"2.0","id":23,"method":"tools/call","params":{
  "name":"wiki_library_split","arguments":{"id":6,"title":"设计稿说明"}}}
```

`wiki_library_submit` 的 `mode=archive` 原样保存整文件（不生成页面）；`mode=split` 时图片/视频/音频生成可播放/嵌入的 Wiki 页面，文档/文本/源码走现有转换、分卷与高亮流程。已存档条目可随时用 `wiki_library_split` 再拆分为知识库。

### 2.2 导入类工具调用示例（v0.9）

```json
{"jsonrpc":"2.0","id":10,"method":"tools/call","params":{
  "name":"wiki_import_capabilities","arguments":{}}}
```

```json
{"jsonrpc":"2.0","id":11,"method":"tools/call","params":{
  "name":"wiki_import_docs","arguments":{
    "roots":["docs/手册","code/仓库"],
    "groups":["@office","@code"],
    "category":"auto","mode":"publish","max_files":2000,"max_file_mb":64,
    "wait_seconds":30}}}
```

```json
{"jsonrpc":"2.0","id":12,"method":"tools/call","params":{
  "name":"wiki_import_job","arguments":{"job_id":1,"wait_seconds":10}}}
```

`wiki_import_docs` 与网页导入、`/api/import/docs` 共用同一个任务管理器；`mode=review` 时逐文件进入审核队列，`category=auto` 会把源代码归入 `code` 分类、其余归入 `docs` 分类。

## 3. 调用示例

### 3.1 curl（HTTP）

```powershell
# 初始化
$body = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"demo","version":"1.0"}}}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8790/mcp -ContentType 'application/json' -Headers @{ Authorization = 'Bearer zwiki-mcp-demo-token' } -Body $body

# 调用工具
$call = '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"wiki_search","arguments":{"q":"导师","limit":3}}}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8790/mcp -ContentType 'application/json' -Headers @{ Authorization = 'Bearer zwiki-mcp-demo-token' } -Body $call
```

### 3.2 stdio

```powershell
$init = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"ps","version":"1.0"}}}'
$init | python wiki_mcp.py --stdio
```

### 3.3 外部工具流提交

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"wiki_submit","arguments":{"title":"爬虫回传：示例","content":"# 示例\n\n正文","source":"crawler-demo","url":"https://example.org/item/1","dedupe_key":"crawler:1"}}}
```

提交成功后返回 `{"ok":true,"data":{"id":7,"duplicate":false,"status":"pending",...}}`，随后可在审核队列批准或驳回。

## 4. 配置

`config/service.json`（`config/service.local.json` 可覆盖）：

```json
{
  "mcp": {
    "http_enabled": true,
    "token": "",
    "server_name": "zwiki-lf-mcp",
    "allow_writes": true,
    "max_body_bytes": 8388608
  },
  "agenthub": {
    "base_url": "",
    "token": "",
    "timeout_s": 8
  }
}
```

- `mcp.token` 为空表示本机免令牌；监听 `0.0.0.0` 或开放局域网时建议设置令牌（可用 `env:ZWIKI_MCP_TOKEN`）。
- `agenthub.base_url` 为空时，前台「Z-AgentHub 工具」来源显示未连接；若 `rag.base_url` 已配置则自动复用它作为 Hub 地址。
- `ZWIKI_LF_SKIP_LOCAL=1` 可跳过 `config/service.local.json` 覆盖，供自动化测试与截图隔离使用。

## 5. Z-AgentHub 集成

1. 复制 `integrations/z-agenthub/z_agenthub.zwiki.json` 为 Hub 配置（示例端口 `19261`，令牌 `zah-demo-token`）。
2. 先启动 zWiki-LF（`http://127.0.0.1:8790`），再启动 Z-AgentHub。Hub 只在启动时注册外部 MCP，若先启动 Hub 后启动 zWiki，需要重启 Hub。
3. Hub 的 `sources.mcp_servers` 中 `id=zwiki`、`url=http://127.0.0.1:8790/mcp`，携带 `Authorization: Bearer zwiki-mcp-demo-token`，`risk=write`、`timeout_s=30`。
4. 验证：v0.9 起 Hub 会发现 25 个 `mcp__zwiki__wiki_*` 工具（在 v0.4 的 21 个基础上新增 `wiki_import_web`、`wiki_import_capabilities`、`wiki_import_docs`、`wiki_import_job`）；经 Hub 调用 `mcp__zwiki__wiki_search` 或 `mcp__zwiki__wiki_import_capabilities` 均返回 Wiki 结果。
5. 前台在 `config/service.local.json` 配置 `agenthub.base_url=http://127.0.0.1:19261` 与 `agenthub.token=zah-demo-token` 后，`/console` 默认使用「Z-AgentHub 工具」来源。

Hub 返回格式为 `{"ok":true,"result":"<JSON 文本>"}`，zWiki 的 `normalize_mcp_tool_result` 会自动解包内层 JSON，并统一错误结构。完整示例见 `integrations/z-agenthub/README.md`。

## 6. 前台代理 API

- `GET /api/mcp/status?force=1` — 本机 MCP 与 Hub 连接状态、工具数量、Wiki 工具列表。
- `GET /api/mcp/tools` — 本机 MCP `tools/list` 结果。
- `POST /api/mcp/local-call` — `{name, arguments}`，调用本机 Wiki MCP 工具。
- `GET /api/agenthub/status?force=1` — Z-AgentHub 连接状态。
- `GET /api/agenthub/tools` — 经 Hub 获取工具列表。
- `POST /api/agenthub/call` — `{name, arguments}`，经 Hub 调用工具。

这些接口供 `/console` 使用，鉴权由服务端配置的令牌完成，浏览器端不保存第三方令牌；对外开放时请配合 `admin_token` 或反向代理鉴权。

## 7. 安全建议

- 生产或共享局域网使用：设置 `mcp.token`、`submit_token`、`admin_token`，或只监听 `127.0.0.1` 并前置反向代理。
- 不需要写能力时设置 `mcp.allow_writes: false`，写工具会返回 `FORBIDDEN`。
- 不要把真实令牌写入仓库；使用 `config/service.local.json`（已被 `.gitignore` 忽略）或 `env:变量名`。
- 定期通过 `wiki_history`、`wiki_diff`、`wiki_recent` 审计写入；删除与演示数据重置先确认。

## 8. 验证

- 离线自测：`python wiki_lf_service.py --selftest` → `SELFTEST OK passed=102/102`。
- 真实双服务端到端：`python scripts/test_mcp_agenthub.py --agenthub-dir <Z-AgentHub 路径>` → `MCP AGENTHUB E2E OK passed=35/35`。
- 端到端覆盖 HTTP / stdio 协议、鉴权与错误码、Hub 注册与代理调用、`/console` 与 `/submit` 页面行为；详见 `docs/verification.md`。