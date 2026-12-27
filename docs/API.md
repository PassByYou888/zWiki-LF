# zWiki-LF API Reference

zWiki-LF exposes the same wiki core through three faces: a **LingoFuse service** (App `Wiki`, endpoint `ipc:wiki`), a **local HTTP JSON API** under `/api/`, and a small **HTTP form UI** rendered by Flask. All three share one SQLite database (`pages`, `revisions`, `submissions`, `activity`, plus the v0.10 media/file library tables `library_items` and `library_fts`) and one set of validation rules.

## 1. LingoFuse wire protocol

A call carries UTF-8 JSON text through LingoFuse string-bytes handles (the same convention as zCrawl-LF / zCaption-LF).

Request:

```json
{"v":1, "seq":7, "data": {"slug":"首页"}}
```

Success response:

```json
{"ok":true, "v":1, "api":"wiki.get", "data":{"slug":"首页","current_rev":5,"content":"..."}, "meta":{"elapsed_ms":1.8,"ts":1766...,"api":"wiki.get"}}
```

Failure response:

```json
{"ok":false, "v":1, "api":"wiki.get", "error":{"code":"NOT_FOUND","message":"page not found: nope"}, "meta":{...}}
```

- `v` — protocol version (`1`).
- `seq` — optional caller sequence number (not echoed back; for caller log correlation only).
- `data` — parameter object; if omitted, the top-level object minus `v`/`seq` is used as `data`.
- Error codes: `BAD_REQUEST`, `INVALID_ARGUMENT`, `NOT_FOUND`, `CONFLICT`, `FORBIDDEN`, `PAYLOAD_TOO_LARGE`, `INTERNAL`.
- Content limits: title 300 chars, page content 512K chars, submission content 256K chars; one `wiki.ingest` call takes at most 200 items.

Token checks: when `config/service.json` sets a non-empty `submit_token` or `admin_token`, write APIs require the same token in the `token` field of `data`. Empty tokens (default) leave the local endpoint open.

## 2. LingoFuse API list

Service and health:

- `wiki.info` — name, version, `app`, `endpoint`, `web_url`, capability counters, `demo` (built-in demo dataset status), and `rag` (`configured/base_url/auto_push/category`).
- `wiki.health` — `status`, `db_ok`, `pages`, `revisions`, `pending`, `demo_mode` (`off` / `partial` / `demo`), `rag_configured`, `uptime_s`, active `callers`.
- `wiki.ping` — `{pong:true, ts, note}`.
- `wiki.bye` — client goodbye (does not count as error).
- `wiki.shutdown` — stop the service (admin token when configured).

Pages and revisions:

- `wiki.get` — `{slug | title, history?}`; returns the page with `content`, `summary`, `category`, `tags`, `author`, `source`, `protected`, `current_rev`, `created_at`, `updated_at`, `backlinks`, optional `history`.
- `wiki.list` — `{category?, tag?, limit?=50, offset?=0, sort?=updated}`; returns `{total, limit, offset, pages:[{slug,title,summary,category,tags,current_rev,updated_at,...}]}`.
- `wiki.search` — `{q, limit?=20}`; LIKE search over title/content/tags/summary, title hits first, returns `{query,total,results:[{slug,title,snippet,current_rev,updated_at}]}`.
- `wiki.put` — `{title, content, slug?, summary?, author?, tags?, category?, comment?, source?, force?}`; creates a page (rev 1) or appends a new revision (`current_rev + 1`). Identical content is a no-op (`changed:false`). Protected pages reject non-web sources unless `force:true`. Returns `{slug, rev, created, changed, title}`; when `rag.base_url` is set and `rag.auto_push` is true, the result also carries `rag:{pushed:true,result}` or `rag:{pushed:false,error}` (RAG failures never fail the write).
- `wiki.delete` — `{slug | title, actor?}`; removes the page and all its revisions.
- `wiki.history` — `{slug | title}`; returns `{slug, history:[{rev,title,summary,author,source,comment,created_at,size}]}` newest first.
- `wiki.diff` — `{slug | title, from_rev?, to_rev?}`; unified diff (default `to_rev = current`, `from_rev = to_rev - 1`) with `added`, `removed`, `identical`, and revision meta.
- `wiki.stats` — page/revision/submission counters, top categories/tags, latest activity.
- `wiki.recent` — `{limit?=30, kind?}`; returns `{activities:[...]}` (kinds: `create`, `update`, `delete`, `submit`, `approve`, `reject`, `ingest`, `demo`, `rag_push`).

External submission flow:

- `wiki.submit` — `{title, content, source?, author?, summary?, category?, tags?, url?, dedupe_key?, target_slug?, attach_mode?, payload?}`. Puts the item into the review queue with status `pending`. When `dedupe_key` is empty and `url` is set, the key becomes `url:<lowercase url>`. A pending or approved submission with the same key returns `{duplicate:true, submission}` instead of creating a new row. `attach_mode` (`auto` append dated section to an existing page, `replace`, used when the target page exists at approval time).
- `wiki.ingest` — `{items:[{title, content, url?, tags?, category?, author?, summary?, dedupe_key?, target_slug?, attach_mode?}], source?, author?, category?, tags?}`. Batch wrapper around `wiki.submit`; returns `{accepted, duplicate, rejected, accepted_ids, duplicate_ids, rejected_items}`.
- `wiki.submissions` — `{status?=pending|approved|rejected|all, limit?=100}`; returns `{status, submissions:[...], counts:{pending,approved,rejected}}`.
- `wiki.submission` — `{id}`; returns `{submission:{... with full content, payload, review fields}}`.
- `wiki.review` — `{id, action:"approve"|"reject", reviewer?, note?}`. `approve` creates the page (or appends/replaces on the existing target page per `attach_mode`), records `result_slug` / `result_rev`; `reject` only marks the row. Reviewing a non-pending submission raises `CONFLICT`. Returns `{id, status, reviewer, slug?, rev?, created?}`.

Built-in demo data (v0.2):

- `wiki.demo` — `{action?: "status"|"load"|"reset", actor?}`.
  - `status` (default) — returns `{name, version, pages_total, pages_present, submissions_total, submissions_present, loaded, mode}` where `mode` is `off` / `partial` / `demo`.
  - `load` — append mode ("加入演示数据"): keeps existing pages/submissions and creates only the missing demo pages (plus their revisions) and demo submissions, then runs the scripted reviews (2 approved → pages created, 2 rejected). Idempotent: a second call creates nothing (`pages_skipped` = 11, `submissions_duplicate` = 6). Returns counters plus `demo` and `stats`.
  - `reset` — replace mode ("使用演示数据"): wipes `activity`, `submissions`, `revisions`, `pages` and reloads the demo dataset only. Requires `admin_token` when configured. Returns the same shape with `reset:true`.
  - Demo dataset: 11 curated Chinese pages (4 of them with edit history, 16 revisions), 6 submissions (2 pending, 2 approved, 2 rejected); after load there are 13 pages, 18 revisions and 2 pending submissions.

Z-AgentHub RAG collaboration (v0.3, optional — standalone when `rag.base_url` is empty):

- `wiki.rag_status` — `{probe?:true, force?:false}`; returns `{configured, connected, mode:"standalone"|"cooperate", base_url, auto_push, category, wiki_url, message}` plus, when connected, `rag_documents`, `rag_chunks`, `rag_chars`, `embedding_mode`, `wiki_bridge` (Z-AgentHub `weaver.status` response parsed).
- `wiki.rag_sync` — `{slug?, full?, category?, max_pages?, token?}`; needs `admin_token` when configured. With `slug` renders that page to Markdown (same layout and `source=wiki:<slug>` as Z-AgentHub Weaver) and calls Z-AgentHub `POST /api/rag/ingest`; without `slug` calls `POST /api/weaver/wiki/sync` (incremental by hash, `full:true` for full resync). Returns `{mode:"page"|"weaver_sync", result}`.
- `wiki.rag_search` — `{query, top_k?=5, alpha?, hybrid?}`; calls Z-AgentHub `POST /api/rag/search` and returns its `{hits, ...}` payload.
- `wiki.rag_ask` — `{question, top_k?=5}`; calls Z-AgentHub `POST /api/rag/ask` (requires the Hub's chat model) and returns `{answer, citations, hits, ...}`.
- Errors: not configured / empty query → `INVALID_ARGUMENT`; 401/403 from the Hub → `FORBIDDEN`; unreachable Hub or unexpected upstream error → `INTERNAL`. Wiki writes are never blocked by RAG failures.

## 2.1 MCP API（v0.4，v0.10 更新）

zWiki-LF 同时是标准 MCP 服务器：Streamable HTTP `POST /mcp` 与 stdio `python wiki_mcp.py --stdio`，协议版本 `2025-06-18`。完整说明见 `docs/MCP_API.md`。

- 方法：`initialize`、`notifications/*`（HTTP 202 空响应）、`ping`、`tools/list`、`tools/call`、`resources/list`、`prompts/list`、JSON-RPC 批量请求。
- 鉴权：`mcp.token` 非空时校验 `Authorization: Bearer <token>` 或 `X-MCP-Token`，失败返回 HTTP 401 + `-32001`；`GET /mcp` 405，`OPTIONS /mcp` 204；请求体超过 `mcp.max_body_bytes`（默认 8 MiB）返回 400。
- 工具结果：`{content:[{type:"text",text:"<JSON>"}], structuredContent:{ok,data|error}, isError}`；成功 `{"ok":true,"data":...}`，失败 `{"ok":false,"error":{"code","message"}}`；`mcp.allow_writes=false` 时写工具返回 `FORBIDDEN`。
- 当前 30 个工具（18 个只读 + 12 个写）：v0.9 的导入工具 `wiki_import_capabilities` / `wiki_import_docs` / `wiki_import_job` / `wiki_import_web`，v0.10 的媒体库工具 `wiki_library_capabilities` / `wiki_library_list` / `wiki_library_get` / `wiki_library_submit` / `wiki_library_split`，以及页面、搜索、修订、提交、审核、演示数据、RAG 等工具（完整清单与示例见 `docs/MCP_API.md`）。
- 写工具来源记为 `mcp`，受保护页面默认拒绝来自 `mcp` 的写入（与 LingoFuse 来源同等约束）。
- Z-AgentHub 绑定配置见 `integrations/z-agenthub/z_agenthub.zwiki.json`；前台 `/console` 通过 `/api/mcp/*` 与 `/api/agenthub/*` 代理调用。

## 3. HTTP JSON API

- `GET /api/health` — `{ok:true, data:{status, db_ok, pages, revisions, pending, demo_mode, rag_configured, uptime_s}}`.
- `GET /api/stats` — same payload as `wiki.stats`.
- `GET /api/pages?category=&tag=&limit=50&offset=0` — page listing.
- `GET /api/page/<slug>` — one page with history (404 JSON when missing).
- `GET /api/search?q=&limit=20` — search results.
- `POST /api/preview` — `{content}` → `{ok:true, html}` (Markdown + `[[wikilink]]` rendering).
- `POST /api/submit` — same fields as `wiki.submit`; when the body has `items:[...]` it runs the batch ingest path. Requires `submit_token` when configured (`X-Wiki-Token` header, `?token=`, or `token` in the JSON body).
- `GET /api/submissions?status=pending&limit=100` — review queue listing.
- `POST /api/review` — `{id, action:"approve"|"reject", reviewer?, note?}`; requires `admin_token` when configured.
- `GET /api/export` — full dump of pages, revisions, submissions, activity (`admin_token` when configured).
- `POST /api/import` — import a dump produced by `/api/export` (`admin_token` when configured).
- `GET /api/demo` — `{ok:true, data:{...demo status...}}` (same payload as `wiki.demo` `status`).
- `POST /api/demo` — `{action:"status"|"load"|"reset", actor?}`; `load` appends missing demo data, `reset` replaces all content with the demo dataset. Requires `admin_token` when configured (`X-Wiki-Token` / `X-Wiki-Admin` header, `?token=`, or `token` in the body).
- `GET /api/rag?probe=1&force=0` — optional Z-AgentHub RAG status (same payload as `wiki.rag_status`; 5-second cache, `force=1` bypasses).
- `POST /api/rag/sync` — `{slug?, full?, category?, max_pages?, actor?}`; requires `admin_token` when configured; same as `wiki.rag_sync`.
- `POST /api/rag/search` — `{query, top_k?, alpha?, hybrid?}`; same as `wiki.rag_search`.
- `POST /api/rag/ask` — `{question, top_k?}`; same as `wiki.rag_ask`.
- `GET /manifest.webmanifest` — PWA manifest (`name`, `short_name`, `start_url`, `display:standalone`, theme colors, SVG icon `/static/icon.svg`).
- `POST /mcp` — native MCP endpoint (JSON-RPC 2.0 / MCP `2025-06-18`); `GET /mcp` → 405, `OPTIONS /mcp` → 204.
- `GET /api/mcp/status?force=1` — local MCP + Z-AgentHub connection status, tool counts and `wiki_tools`.
- `GET /api/mcp/tools` — local MCP `tools/list`.
- `POST /api/mcp/local-call` — `{name, arguments}` → call a local Wiki MCP tool.
- `GET /api/agenthub/status?force=1` — Z-AgentHub connection status.
- `GET /api/agenthub/tools` — tool list fetched through Z-AgentHub.
- `POST /api/agenthub/call` — `{name, arguments}` → call a tool through Z-AgentHub.
- **媒体与文件库（v0.10）**：
  - `GET /api/library/capabilities` — 媒体库能力（模式 archive/split、大小上限、支持类型、存储路径策略）。
  - `GET /api/library?kind=&category=&q=&limit=&offset=` — 列出/筛选媒体与文件条目（含 FTS 搜索与分页）。
  - `GET /api/library/<id-or-sha>` — 单条详情（原始文件名、MIME、大小、SHA-256、下载/媒体 URL、拆分生成的 `page_slug`）。
  - `POST /api/library/upload` — `multipart/form-data` 上传（字段 `files`、`mode=archive|split`、`kind`、`title`、`summary`、`category`、`tags`、`author`）或 JSON `{paths:[...], mode, ...}` 提交服务器本地路径。
  - `POST /api/library/submit` — JSON 路径提交，支持 `paths`/`path`、`mode`、`recursive`、`max_files`。
  - `POST /api/library/<id>/split` — 把已存档条目（如压缩包/文档/视频）再拆分为 Wiki 页面，可选覆盖 `title`/`summary`/`category`/`tags`/`author`。
  - `GET|HEAD /media/library/<sha>` — 内联读取媒体/文件；支持 `Range`（HTTP 206/416）与 `HEAD`，`?download=1` 强制附件下载；SVG 以 `Content-Security-Policy: sandbox` 返回。

## 4. HTTP form UI routes

- `GET /` — home: page directory by category, recent changes, pending queue counter, the 「演示数据」 card (status + add/reset buttons + phone access URL), and the 「Z-AgentHub RAG 协同」 card (standalone / connected / unavailable status, RAG document & chunk counters).
- `POST /demo` — form action `action=append` ("加入演示数据") or `action=reset` ("使用演示数据（重置）"); redirects to `/?demo=appended|reset|unchanged`.
- `GET /wiki/<slug>` — rendered page with修订历史、反向链接、修订 diff 入口、编辑/历史/保护/删除按钮。
- `GET /new`, `GET /edit/<slug>`, `POST /save` — online editor workbench (v0.5): desktop left Markdown edit + right live preview, mobile Edit/Preview tabs and fixed bottom save bar, Markdown toolbar, local draft auto-save/restore, 409 conflict comparison page. `POST /save` accepts `is_new`, `slug`, `title`, `content`, `category`, `tags`, `author`, `summary`, optional `base_rev` and `force_overwrite=1`; stale `base_rev` returns HTTP 409 with `conflict.html` and does not write; success redirects to `/wiki/<slug>?saved=1`, which clears the local draft. Creates a revision via the same validation as `wiki.put`.
- `GET /history/<slug>`, `GET /diff/<slug>?from=&to=`, `POST /revert/<slug>/<rev>`, `POST /protect/<slug>`, `POST /delete/<slug>` — revision history, unified diff view, revert (creates a new revision with old content), protection toggle, delete.
- `GET /search?q=` — highlighted search results.
- `GET /recent?kind=` — activity stream (create/update/submit/approve/reject/...).
- `GET /review?status=pending`, `GET /review/<id>`, `POST /review/<id>` — review queue, submission detail with rendered preview and raw Markdown, approve/reject.
- `GET /console` — browser maintenance console: MCP status cards, Z-AgentHub / local MCP tool panel (filter, schema, JSON arguments, call, duration, result, copy, error state), run/connection info and quick links.
- `GET /submit`, `POST /submit` — structured external submission form (source tool, author, title, category, tags, url, dedupe_key, summary, target_slug, attach_mode, Markdown body), live preview and MCP examples; success redirects to `/review/<id>?submitted=1`.
- `GET /feed.xml`, `GET /sitemap.xml`, `GET /robots.txt`, `GET /llms.txt` — machine-readable feeds generated from the live wiki.
- `GET /library` — 媒体与文件库页面（上传区含模式二选一、网格列表、类型/关键词筛选、中英双语、手机适配）。
- `POST /library/upload` — 表单上传（文件 + `mode` + 元数据），完成后重定向到 `/library?uploaded=<n>`。
- `GET /library/item/<id>` — 条目详情（图片灯箱、`<video>`/`<audio>` 播放器、元数据、下载、拆分为知识库按钮与关联 Wiki 页面链接）。
- `POST /library/item/<id>/split` — 对已存档条目执行拆分，生成 Wiki 页面后重定向到页面或详情。

## 5. Errors and edge behaviour

- Empty title or empty submission content → `INVALID_ARGUMENT`.
- Save conflict: when `base_rev` is provided to `save_page` (or `POST /save`) and differs from the page's `current_rev`, the write is rejected with `E_CONFLICT` (HTTP 409 conflict page). Creating a page whose title already exists follows the same protection; explicit overwrite uses `force_overwrite=1` / `force=True`.
- Missing page / revision / submission → `NOT_FOUND`.
- Reviewing an already reviewed submission → `CONFLICT`; the HTTP layer maps it to 409.
- Duplicate submission keys are never an error; callers get `duplicate:true` plus the existing record.
- `wiki.get` and `wiki.search` accept Chinese titles and slugs interchangeably; pages are addressed by slug (derived from the title via lower-casing and replacing non-word runs with `-`), and title lookup falls back to a case-insensitive match.
- Demo data: `load` is idempotent and never overwrites an existing page or an already recorded demo submission (checked by `dedupe_key` across all statuses, so rejected demo samples are not re-submitted); `reset` is destructive by design (it clears all pages, revisions, submissions and activity before loading).
- Mobile / server mode: the service binds `0.0.0.0` by default so phones on the same network can browse and search; the web UI has no login, so configure `submit_token` / `admin_token` or restrict the network before exposing it beyond a trusted LAN.
- RAG bridge: Z-AgentHub HTTP responses are plain objects with top-level `ok` (not zWiki's `data` envelope); the bridge unwraps messages defensively and never retries writes. See `docs/INTEGRATION_RAG.md` for the joint setup and `scripts/demo_rag_cooperation.py` for the end-to-end check.
- Media / file library (v0.10): `mode=archive` stores the original file immutable and never creates a page; `mode=split` creates a playable/embeddable page for image/video/audio (idempotent for the same `/media/library/<sha>` in the same slug) and routes documents/text/configs/source via `svc.docs.save_uploads` (oversized or unsupported files report `split.skipped` / warnings rather than failing the batch). Re-uploading the same bytes dedupes by SHA-256; missing blobs return 404 on `/media/library/<sha>`; unsatisfiable `Range` returns 416; `library_items` search uses the trigram FTS index and also matches titles/summary/tags.