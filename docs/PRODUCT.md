# zWiki-LF · 产品定义与 PRD-lite（v0.4.0）

## 1. 工具立项卡

- **一句话定位**：给个人、团队与自动化工具流在本地或局域网内沉淀可审核、可回溯 Markdown 知识的 Wiki 信息系统。
- **版本 / 日期**：v0.4.0 / 2026-12-26
- **目标用户**：① 维护内部知识库的个人与团队；② 爬虫、远程脚本、其他 Agent 等外部工具流；③ 使用 MCP 客户端或 Z-AgentHub 的开发者。
- **核心场景**：外部工具通过 MCP / LingoFuse / HTTP 提交内容 → 进入审核队列 → 人工批准建页或追加到既有页面 → 每次修改生成修订，可对比、可回退；手机同 Wi-Fi 可浏览与搜索。
- **真问题**：Markdown 文件夹无法防止自动化脚本直接覆盖正文，缺少修订对比、审核把关、统一检索与标准 MCP 接入。
- **差异化价值**：① 编辑改造体系完整（页面 / 修订 / diff / 回退 / 审核队列）；② 后台原生 MCP + 前台 MCP 维护台，可与 Z-AgentHub、RAG、LingoFuse 独立或组合运行；③ 内置中文演示数据，一条命令即可看完整效果。
- **本版做**：后台 HTTP + stdio MCP（21 个工具）、Web 维护台 `/console`、结构化外部提交页 `/submit`、经 Z-AgentHub 代理调用 MCP、全站 UI 重构与手机适配。
- **本版不做**：多用户登录与权限系统、富文本所见即所得、公网 SaaS 托管、Lazarus 桌面 Demo 改版（1710–1712 保持 v0.1 行为）。
- **成功指标**：北极星为「首次启动后 1 分钟内可打开含演示数据的 Wiki 并完成一次页面搜索」；过程指标为 MCP 端到端联调通过率、审核队列可见性、手机端无横向溢出。
- **约束与风险**：Python 3.11–3.14 + Flask + SQLite；Web 表单默认无登录，只应在可信局域网使用；默认监听 `0.0.0.0:8790`；MCP 写工具需在配置中授权。

## 2. PRD-lite · v0.4.0

### 2.1 背景与问题

zWiki-LF v0.1 提供页面、修订与审核队列；v0.2 加入中文演示数据与手机端；v0.3 与 Z-AgentHub RAG 双向协同。知识库最新生产工艺要求工具必须提供标准 MCP API 并跑通真实 Z-AgentHub 端到端；同时前台缺少统一维护入口，外部提交依赖接口文档。

### 2.2 目标与非目标

- **目标**：
  - 后台服务器同时暴露 Streamable HTTP `POST /mcp` 与 stdio `python wiki_mcp.py --stdio`。
  - 前台维护台 `/console` 可切换「Z-AgentHub 工具 / 本机 Wiki MCP」，查看 schema、调用并展示结果 JSON 与耗时。
  - 外部提交页 `/submit` 提供结构化字段、实时 Markdown 预览与 MCP 接入示例。
  - 与 Z-AgentHub 双向绑定：zWiki 登记到 Hub 的 `sources.mcp_servers`，也可经 Hub 调用自身及其他工具。
- **非目标**：替代 Z-AgentHub 的权限与审计平台；提供公网多租户登录；改变既有 LingoFuse 24 个 API 的语义。

### 2.3 目标用户与场景

- **知识库维护者**：在 `/console` 用自然语言参数调用 `wiki_search`、`wiki_get_page`、`wiki_save_page`，不必手工拼 curl。
- **外部工具流作者**：爬虫或远程脚本通过 MCP `wiki_submit` / `wiki_ingest` 或 HTTP `/api/submit` 投递内容，由人工审核入库。
- **Z-AgentHub 使用者**：在 Hub 中同时看到内置工具与 `mcp__zwiki__wiki_*` 工具，一个入口完成检索、审核与问答。

### 2.4 用户故事与验收

- **ZST-401 后台 MCP**：当 MCP 客户端连接 `POST /mcp` 时，我想完成 `initialize`、`tools/list`、`tools/call`，以便用统一协议读写 Wiki。
  - 验收：Given 服务启动，When 发送 `initialize`（协议 `2025-06-18`）并调用 `wiki_search`，Then 返回 21 个工具且结果含 `structuredContent` 与 `isError:false`。
- **ZST-402 前台维护台**：当我在浏览器打开 `/console` 时，我想选择工具、填 JSON、调用并看结果，以便不装客户端也能维护。
  - 验收：Given Hub 已连接，When 选择 `mcp__zwiki__wiki_search` 并调用 `{"q":"导师","limit":3}`，Then 显示来源、耗时、成功状态与结果 JSON；错误参数显示 `isError` 与错误码。
- **ZST-403 外部提交页**：当我是爬虫作者时，我想用表单提交一条 Markdown，以便进入审核队列。
  - 验收：Given `/submit`，When 填标题与正文并提交，Then 跳转 `/review/<id>?submitted=1`，记录带来源与去重键。
- **ZST-404 双向绑定**：当 Z-AgentHub 启动后，我想在 Hub 侧看到 Wiki 工具并可调用，以便组合运行。
  - 验收：Given `z_agenthub.zwiki.json`，When Hub 就绪，Then 工具总数 42 且包含 21 个 `mcp__zwiki__*`；经 Hub 调用 `wiki_search` 返回成功结果。
- **ZST-405 独立运行**：当不配置 `agenthub.base_url` 与 `rag.base_url` 时，我想照常使用本机 MCP 与页面维护，以便零依赖启动。
  - 验收：Given 默认配置，When 打开 `/console` 并调用本机 `wiki_search`，Then 成功返回且状态卡片显示 Hub / RAG 独立运行。

### 2.5 主流程与关键路径

1. 入口：首页「维护台 / 外部提交」或直接访问 `/console`、`/submit`。
2. 主任务：选择工具（或填提交表单）→ 填参数 → 调用 / 提交。
3. 成功结果：看到结果 JSON 与耗时（或进入审核详情），记录写入活动流。

主路径 3 步内完成。

### 2.6 信息架构

- **对象**：页面（Page）、修订（Revision）、提交（Submission）、活动（Activity）、MCP 工具（Tool）。
- **关系**：提交批准后生成页面或追加到目标页面；页面每次保存生成修订；所有写操作生成活动。
- **状态**：提交 `pending / approved / rejected`；页面保护 `protected`；MCP 工具只读 / 写；连接状态 `connected / standalone / unavailable`。
- **导航层级**：首页 / 维护台 / 外部提交 / 审核队列 / 最近更改 / 新建页面。

### 2.7 边界与异常

- 空数据：首页提示「还没有内容」，演示数据卡片一键载入。
- 无权限：MCP 返回 HTTP 401 + JSON-RPC `-32001`；工具错误返回 `{"ok":false,"error":{...}}`。
- 网络失败/超时：Hub 或 RAG 不可达时显示结构化错误，不阻塞本机 MCP 与页面保存。
- 部分成功：`wiki_ingest` 返回 `accepted / duplicate / rejected` 计数。
- 取消/重复点击：调用按钮在请求期间禁用并显示加载态；相同内容保存为 no-op。

### 2.8 状态清单

- 页面：空 / 加载 / 错误 / 成功。
- 关键控件 8 态：默认 / 悬停 / 焦点 / 按下 / 禁用 / 加载 / 错误 / 成功。
- 主题：浅色与深色共用语义 token，`localStorage['zwiki-theme']` 持久化。

### 2.9 验收标准

- [x] `wiki_lf_service.py --selftest` 102/102 PASS。
- [x] `scripts/test_mcp_agenthub.py` 真实双服务 35/35 PASS。
- [x] 桌面 1440px 与手机 390px 截图无横向溢出，浅色/深色、成功/错误态齐全。
- [x] `git diff --check`、隐私门禁与 Markdown 版式门禁通过。

### 2.10 指标与事件

- 北极星：首次启动到完成一次有效搜索/调用的时间。
- 过程指标：MCP 工具调用成功率、审核队列积压数、手机端无溢出比例。
- 关键事件：首次打开首页、首次调用 MCP 工具、首次提交审核、失败与放弃。