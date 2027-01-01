# Changelog

## 0.11.0 — 2026-12-31

精简为独立 Wiki 核心并接入 Z-AgentHub：

- 移除 LingoFuse 桥、RAG 同步、网页导入、文档导入、媒体库、安装器、维护台与全部旧部署脚本。
- 后端只保留 SQLite 数据库、修订历史、FTS5 搜索、网页服务（浏览 / 搜索 / 编辑 / 提交 / 审核）、导出导入。
- 对外只提供标准 MCP 端点 `POST /mcp`（17 个 `wiki_*` 工具）；Z-AgentHub 自动发现并注册为应用 `zwiki`。
- Pascal 桌面三工具改为 HTTP 客户端（直连 `/api/health` 与 `/mcp`），视觉切到 ZSuite 亮色设计令牌。
- 新增统一输出目录 `bin/`：单文件 `zWiki.Server.exe` 与三款桌面 exe、网页资源、配置、数据目录同目录放置。

## 0.10.0

上一版：含 LingoFuse IPC 接入、RAG 桥、网页 / 文档导入、媒体库、安装器与旧式便携包。

## 0.6.0 — 2026-12-27

初版本地 Wiki：网页浏览 / 搜索 / 编辑 / 审核队列、HTTP 与 stdio MCP、Pascal 桌面三工具。
