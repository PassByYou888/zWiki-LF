# zWiki-LF

Z 系本地 Wiki 信息系统，精简为独立核心：**一个 Wiki 数据库、一套网页服务（浏览 / 搜索 / 编辑 / 审核后台）、一组 Windows 桌面 UI 工具**。它不再依赖 LingoFuse、RAG 桥、媒体库、网页导入或文档导入等任何外围组件，只需要把一个标准 MCP 端点（HTTP `/mcp`）交给 Z-AgentHub，即可被自动发现并入，由 Hub 生成智能体工具，在对话中自动触发 Wiki 检索。

## 定位

- **数据库与版本**：SQLite + FTS5 三元组分词全文检索，页面保存自动生成修订记录，支持 diff、回滚、受保护页面、外链反查（backlinks）。
- **网页服务**：首页、页面浏览、全文搜索、在线编辑、提交、审核队列（批准 / 驳回）、修订历史与差异、最近变更。
- **Windows 桌面 UI 工具**：`zWiki.Studio`（浏览器 + 编辑器 + 保存）、`zWiki.Submitter`（提交条目）、`zWiki.Review`（审核入库）。三款工具使用 ZSuite 设计令牌（与 Z-AgentHub / Z-AgentChat 同一套亮色主题：深棕页头、暖白背景、橙色强调），HTTP 直连本地服务的 `/mcp`，不再使用 IPC。
- **集成面**：唯一对外接口是标准 MCP（JSON-RPC over HTTP，`/mcp`）。Z-AgentHub 通过健康探测自动发现并注册为应用 `zwiki`，智能体即可调用 `wiki_*` 工具。

## 与 Z-AgentHub 的自动并入

1. 启动 `zWiki.Server.exe`（默认监听 `0.0.0.0:8790`），`GET /api/health` 返回 `app=Wiki`、`service=zWiki-LF`。
2. Z-AgentHub 启动时立即探测一次，之后每 5 秒轮询候选地址（`discovery.wiki.urls`、环境变量 `Z_AGENTHUB_WIKI_URL`、`rag.weaver.wiki_base_url`、默认 `http://127.0.0.1:8790`）。
3. 判活成功后 Hub 自动把 `http://127.0.0.1:8790/mcp` 注册为应用 `zwiki`，生成 17 个 `wiki_*` 代理工具；若 Wiki 晚于 Hub 启动，也会在下一轮探测时热并入。
4. 可通过 Hub 的 `GET /api/discovery/status` 查看发现状态（`state=connected`、`detected/registered`、`tool_count=17`），通过 `GET /api/apps` 查看已并入应用，通过 `POST /api/apps/zwiki/call` 调用工具。

Hub 侧可选配置段（全部有默认值）：

```json
{
  "discovery": {
    "wiki": {
      "enabled": true,
      "urls": ["http://127.0.0.1:8790"],
      "interval_s": 5,
      "timeout_s": 1.5,
      "app_id": "zwiki",
      "headers": {},
      "token": ""
    }
  }
}
```

## MCP 工具一览

只读与检索：`wiki_status`、`wiki_list_pages`、`wiki_get_page`、`wiki_search`、`wiki_history`、`wiki_diff`、`wiki_recent`、`wiki_submissions`、`wiki_submission`、`wiki_demo_status`。

写入与审核：`wiki_save_page`、`wiki_delete_page`、`wiki_revert_page`、`wiki_submit`、`wiki_ingest`、`wiki_review`、`wiki_demo_load`。

返回统一包装为 `{"ok":true,"data":{...}}` 或 `{"ok":false,"error":{"code","message"}}`。

## HTTP 接口

- 健康检查：`GET /api/health`
- MCP 端点：`POST /mcp`（JSON-RPC 2.0，支持 `initialize`、`tools/list`、`tools/call`）
- 数据接口：`/api/stats`、`/api/pages`、`/api/page/<slug>`、`/api/search`、`/api/submissions`、`/api/review`、`/api/submit`、`/api/export`、`/api/import`
- 网页路由：`/`、`/wiki/<slug>`、`/edit`、`/save`、`/review`、`/submit`、`/history`、`/diff`、`/search`、`/recent`

## 统一输出目录

构建产物集中在 `bin/`（与 Z-AgentHub 的 `bin/` 同一约定：可执行文件与其依赖同目录，整目录可直接拷走运行）：

- `zWiki.Server.exe`：单文件服务端（内置 Python 运行时与 Flask / markdown-it-py，模板与静态资源从 exe 同目录 `web/` 读取）
- `zWiki.Studio.exe`、`zWiki.Submitter.exe`、`zWiki.Review.exe`：三款桌面前端，自动探测同目录已启动的服务
- `web/templates/`、`web/static/`：网页模板与静态资源
- `config/service.json`：服务配置（端口、令牌、MCP 开关）
- `data/`：SQLite 数据库目录（首次启动自动建库）
- `logs/`：运行日志

## 从源码构建

服务端（Python 3.14，已安装 `requirements/runtime.txt` 与 PyInstaller）：

```powershell
pip install -r requirements/runtime.txt
pyinstaller --onefile --name zWiki.Server --add-data "web;web" wiki_lf_service.py
```

自检：`zWiki.Server.exe --selftest`（或 `python wiki_lf_service.py --selftest`）。

桌面工具（Lazarus / FPC）：

```powershell
./demos/pascal/build_demo.ps1
```

脚本会把 `clients/pascal/` 下的公共单元与 `zsuite/` 主题单元复制到工程目录，再用 `lazbuild` 构建三个 `.lpi`。把生成的 exe 复制到 `bin/` 即完成统一输出目录组装。

## 命令行入口

- 服务 + 网页：`python wiki_lf_service.py --web`
- 仅服务：`python wiki_lf_service.py`
- 命令行工具：`python wiki_cli.py --help`
- 独立 stdio MCP：`python wiki_mcp.py --stdio`

## 许可证

MIT，见 `LICENSE`；第三方运行时组件说明见 `THIRD_PARTY_NOTICES.md`。
