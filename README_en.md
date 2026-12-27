# zWiki-LF

**A wiki information system for the Z-series and the Pascal ecosystem (server + phone-friendly): edit pages in the browser and get a diffable revision on every save; the import center ingests a whole directory in one click across 424 formats (Office, ebooks, text, data/config, web and 284 source-code suffixes) with syntax highlighting for every imported source file; the media & file library accepts any image, video or whole file and asks you to pick "archive as-is" or "split into wiki knowledge"; the backend server exposes native MCP (Streamable HTTP + stdio, 30 tools) and the front-end console/submit pages can call MCP through Z-AgentHub; external tool streams (crawlers, remote scripts, other LingoFuse services, Pascal clients) submit items over LingoFuse / HTTP / MCP into a review queue where a human approves or rejects them. A built-in Chinese demo dataset lets you see a full wiki in one click.**

zWiki-LF is a standalone repository in the z series. The server is a long-running Python process (App `Wiki`, endpoint `ipc:wiki`) with an embedded Flask web UI and an SQLite store. It listens on `0.0.0.0:8790` by default: open `http://127.0.0.1:8790/` on this machine, or `http://<LAN-IP>:8790/` from a phone on the same Wi-Fi to browse, search, play media and download files. It exposes 24 LingoFuse APIs, 30 MCP tools (`POST /mcp` and `python wiki_mcp.py --stdio`) plus a set of HTTP JSON APIs: `wiki.info`, `wiki.health`, `wiki.ping`, `wiki.bye`, `wiki.shutdown`, `wiki.get`, `wiki.list`, `wiki.search`, `wiki.put`, `wiki.delete`, `wiki.submit`, `wiki.ingest`, `wiki.submissions`, `wiki.submission`, `wiki.review`, `wiki.history`, `wiki.diff`, `wiki.stats`, `wiki.recent`, `wiki.demo`, `wiki.rag_status`, `wiki.rag_sync`, `wiki.rag_search`, `wiki.rag_ask`.

The content editing system has three layers: **pages** (title, slug, Markdown body, summary, category, tags, protection flag), **revisions** (every save appends `rN`; history list, unified diff between any two revisions, revert as a new revision) and the **review queue** (external submissions enter as `pending`; approval creates a page or appends/replaces into an existing page per `attach_mode`; rejection only closes the row). Every write is recorded in the activity stream, visible on the web "recent changes" page, through `wiki.recent` and in the Pascal review workbench.

## New in v0.10: media (image / video) & whole-file library

- **Upload any media or file**: new `/library` page and API accept images, video, audio, PDF, Office documents, archives, source code and any other file (default 2 GB per file, 100 per batch). Content is stored immutably by SHA-256 content address, deduplicated automatically, and described with title, summary, category, tags, author and source.
- **Explicit two-mode upload**: **archive** keeps the original bytes in the Wiki server file library with original filename, size, MIME and download link; **split** turns image/video/audio into a playable, embeddable Wiki page (idempotent re-split, no duplicate revisions) and sends documents, text, configs and 424 source formats through the existing conversion, splitting and syntax-highlighting pipeline to produce searchable Wiki pages. An archived item can be split into pages at any time later.
- **Phone and desktop**: library list, type/keyword filters, detail page, native `<video>`/`<audio>` players, image lightbox and attachment download work at 1440px desktop and 390px phone; video supports HTTP Range 206 seeking and HEAD so mobile browsers can stream directly.
- **Z-series-inspired internal storage**: SQLite metadata table `library_items` + FTS5 trigram index `library_fts` + content-addressed blob directory `data/library/blobs/<sha[:2]>/<sha[2:4]>/<sha>`, atomic write via temp file and rename, streaming ranged reads — aligned with the immutable object and index separation ideas in the Z-series knowledge base `ObjectData` and `Z.ZDB2.DataSet.SQL` notes.
- **Global search and editor integration**: `/search` mixes wiki pages with library items; the editor toolbar adds a "Media library" picker that inserts `![title](/media/library/<sha>)`, `!video[title](/media/library/<sha>)` or `!audio[title](/media/library/<sha>)`; the renderer supports video/audio/image embeds with URL whitelist validation.
- **MCP / CLI parity**: five new MCP tools — `wiki_library_capabilities`, `wiki_library_list`, `wiki_library_get`, `wiki_library_submit`, `wiki_library_split` (30 tools in total: 18 read-only + 12 write) — let external agents submit local paths, choose archive/split or split an archived item; CLI adds `wiki_cli.py library list|get|submit|split|capabilities|stats`.
- **Tests**: new `tests/test_library.py` (12 unittest cases), full unittest run **24 tests OK**, `--selftest` **120/120 PASS**; real Edge CDP checks at 1440×1050 desktop and 390×844@2x phone passed 23 checkpoints with zero horizontal overflow, video `readyState=4`, and editor media picker inserting `!video[]`; 25 real screenshots in `docs/screenshots/v10/`.
- **Installer**: `zWiki-LF-Setup-0.10.0.exe` and `zWiki-LF-Portable-0.10.0.zip`.

## New in v0.9: one-click directory import, 424 formats and syntax highlighting for every language

- **One-click whole-directory import**: the `/import` center and `POST /api/import/docs` recursively scan a directory (local disk, whole drive, UNC share) and keep the directory hierarchy in the wiki. The upload area adds a "upload entire directory" (`webkitdirectory`) control that walks sub-folders, preserves relative paths and imports every supported file. Re-importing the same directory deduplicates by SHA-256 (unchanged files are skipped), updates changed files as new revisions, and the background job shows live scan/import/update/skip/fail counters and the current file.
- **424-format catalog**: `src/zwikilf/formats.py` defines six groups: Office & office documents (41: DOC/DOCX, XLS/XLSX/XLSB, PPT/PPTX, PDF, RTF, ODF/ODS/ODP, OFD, VSDX, iWork and more), ebooks & mail (6: EPUB, MOBI, AZW3, FB2, MHTML, EML), text & Markdown (21), data/config/markup (62: JSON/JSONL/YAML/TOML/CSV/TSV/XML/HTML/H5/INI/ENV and more), web (10) and source code (284). Special file names such as `Makefile`, `Dockerfile`, `CMakeLists.txt`, `package.json`, `go.mod`, `.env` and `.editorconfig` are recognized as well.
- **Full LingoFuse and Notepad++ source coverage**: 110 source languages and 113 LingoFuse-related extensions, mapped against every LingoFuse language directory; all 95 languages / 243 suffixes declared in the Notepad++ language model (`langs.model.xml`) are covered (0 missing). `.v` is detected as V or Verilog from its content; newer languages such as Beef, C3, Cangjie, MoonBit and FreeBasic map to a close lexer or the built-in tokenizer.
- **Every imported source file is highlighted**: `src/zwikilf/highlight.py` prefers Pygments (bundled `Pygments>=2.18`; the 0.9.0 installer ships 2.21.1 with 98 native lexers) and falls back to a built-in tokenizer. It emits a uniform `.code-block.hljs` block (header bar, language label, token colors) for page rendering, import preview, Chinese/English UI and mobile; even unknown fence languages use the fallback, so no plain-text code blocks remain.
- **Convert & highlight preview**: a new preview card in the import center accepts any supported file (`.vue`, `.rs`, `.pas`, configs, Office docs, …), shows the converted Markdown, detected language, highlight engine, character count and warnings before committing it to the wiki.
- **Automatic splitting for very large files**: oversized logs/text are split at ~480K characters into numbered pages (default up to 80 parts per file); continuation pages re-open the original code fence language and a "Parts · 分卷" navigation is generated at the top.
- **MCP and CLI parity**: three new MCP tools — `wiki_import_capabilities`, `wiki_import_docs`, `wiki_import_job` (25 MCP tools in total, 15 read-only) — accept `roots`/`paths`, `groups`/`exts`, auto category and wait time. `wiki_cli.py import-docs` defaults to `category=auto`, a 64 MB per-file limit and `.py,.md,@office,@code` style `--exts`.
- **Modern import-center UI**: desktop format-group cards with select-all/clear/office-only/code-only shortcuts, an expandable 424-format catalog, a three-column upload/preview/capabilities row and a six-cell KPI strip; mobile keeps a single-column 390px layout with format groups, preview and upload usable and zero horizontal overflow measured over CDP.
- **Installer**: `zWiki-LF-Setup-0.9.0.exe` and `zWiki-LF-Portable-0.9.0.zip` bundle Pygments into the embedded Python runtime, so every source file is highlighted offline after installation.

## New in v0.8: one-click document-to-Markdown ingestion, Ember & Slate UI, ZSearch / Z-AgentChat default knowledge source

- **Document conversion & batch import center**: `/import`, `wiki_cli.py import-docs` and `/api/import/docs*`; scans single files, folders, whole drives and UNC shares; background job with scan/import/update/skip/fail counters. Uses bundled Microsoft MarkItDown first, falling back to the built-in parser.
- **FTS5 trigram full-text search** with bm25 ranking and multi-term natural-language coverage; `/api/search` returns `url=/wiki/<slug>` and `/api/health` advertises `wiki_role=knowledge_source`.
- **ZSearch Studio / Z-AgentChat default knowledge source**: both auto-detect the local wiki at `http://127.0.0.1:8790` and search it before public search.
- **Unified Ember & Slate Web UI**: left rail, global search, light/dark themes, responsive mobile layout, knowledge pipeline and RAG status cards.
- **Verification and installer**: `--selftest` **114/114 PASS**; PDF/DOCX conversion and dedupe checks passed; `zWiki-LF-Setup-0.8.0.exe` bundles MarkItDown and `zWiki-LF-Portable-0.8.0.zip`.

## New in v0.7: full English + Chinese bilingual stack, modern UI and complete MCP integration

- **Bilingual across the whole stack (English + Chinese first, extensible)**: the Web UI picks its locale from `?lang=en|zh-CN` → Cookie → `Accept-Language` → Chinese default; navigation, home, search, editor/mobile editor, workspace, submit, review, error pages, `/llms.txt`, `/feed.xml` and the manifest are bilingual. All 21 MCP tools expose localized titles/descriptions/parameters via `params.lang` or `_meta.lang`; CLI supports `--lang` / `--demo-lang`; the three desktop tools and the control center include a persistent 中文 / EN switch.
- **Bilingual demo datasets, ready after install**: built-in Chinese and English (`Nebula Labs International Team`, 10 pages + 6 external submissions each, with revisions, links and a review queue) datasets. A fresh start loads both; Web home and CLI offer "Add demo data (append)" / "Use demo data (reset)", and `--demo-lang en|zh-CN` loads one language. Both fresh installs and in-place upgrades populate both datasets automatically.
- **Modern Web UI v0.7**: 16 templates, design-system CSS and interaction JS rebuilt — indigo palette, light/dark themes, dashboard cards, live editor preview, fixed mobile save bar, horizontally scrollable mobile nav, `/` search shortcut, bilingual MCP tool console (local Wiki MCP / Z-AgentHub tools), reduced-motion and print styles; verified with real Edge at 1440×1050 and 390×844 (CDP mobile viewport, zero horizontal overflow).
- **Modern desktop tools (paired LCL `.lfm` + `.pas`)**: new shared unit `demos/pascal/Common/Wiki.UiKit.pas` (persisted UI language at `%LOCALAPPDATA%\zWiki-LF\desktop_ui.ini`, shared colors and button styles); `zWiki Studio`, `zWiki Submitter` and `zWiki Review` now use a unified light card layout, Z brand block and 中文/EN toggle while keeping `--auto` automation and direct LingoFuse access.
- **Modern control center with MCP / Z-AgentHub**: `zWiki 控制中心` is rebuilt with white cards, colored status cards (Wiki / local model / Z-AgentHub / OpenAI relay), 中文/EN switch and a three-usage-paths layout (desktop GUI, Web/mobile editing, external agents over MCP), retaining one-click start/stop, model download/verify, phone URL, MCP config and OpenAI samples; log paths are shortened to `%LOCALAPPDATA%`.
- **Modern installer**: `zWiki-LF-Setup-0.7.0.exe` ships bilingual SFX prompts, extraction dialogs and installer messages; installs per-user under `%LOCALAPPDATA%\Programs\zWiki-LF` without admin. `install.ps1` / `uninstall.ps1` / `build_installer.ps1` are saved with UTF-8 BOM for Windows PowerShell 5.1; the build pipeline supports a full Python 3.14 + PyInstaller 6.22 Tkinter build. `zWiki-LF-Portable-0.7.0.zip` runs without installation.
- **Verified**: `--selftest` **114/114 PASS**; bilingual Web/MCP check `fails=0`; installed end-to-end **28/28 PASS** (health v0.7.0, bilingual pages, `/api/demo`, bilingual `/llms.txt` defaults, Wiki MCP initialize + 21 tools + English descriptions + zh/en search, Z-AgentHub 21 `mcp__zwiki__*` tools and call, relay `/v1/models` + chat, installed Studio/Submitter/Review `--auto --lang=en`, `zWiki-ctl --headless --status --json` 4/4 services).
- **Real screenshots (`docs/screenshots/v07/`)**: `installer_prompt.png`, `icons_sheet.png`, `web_home_zh.png`, `web_home_en.png`, `web_page_en.png`, `web_console_en.png`, `web_editor_en.png`, `web_mobile_zh.png`, `web_mobile_en.png`, `web_mobile_editor_en.png`, `control_center_zh.png`, `control_center_en.png`, `studio_zh.png`, `studio_en.png`, `submitter_zh.png`, `submitter_en.png`, `review_zh.png`, `review_en.png` (LAN IP redacted as `<LAN-IP>`; see `docs/verification.md` v0.7.0).

## New in v0.6: Windows all-in-one installer + portable bundle

- **One installer installs the full stack**: `zWiki-LF-Setup-0.6.0.exe` bundles the Wiki server, zWiki Studio / Submitter / Review desktop tools, the Z-AgentHub MCP hub + OpenAI-compatible relay, llama.cpp and an embedded Python 3.12 runtime with LingoFuse. It installs per-user under `%LOCALAPPDATA%\Programs\zWiki-LF` without administrator rights and creates Start Menu / Desktop shortcuts with distinct icons.
- **Control center + CLI twin**: `zWiki 控制中心.exe` is a windowed GUI (no console window) with four status cards (Wiki / local model / Z-AgentHub / OpenAI relay), one-click start/stop, model download and verification, phone URL, MCP config and tool shortcuts. `zWiki-ctl.exe` is the console-subsystem twin; `zWiki 控制中心.exe --headless ...` automatically delegates to it and forwards JSON output.
- **Download the model, then use it**: first run downloads `Qwen3-0.6B-Q8_0.gguf` (ModelScope primary, hf-mirror fallback, 639,446,688-byte check) and then starts all four services; with a model already present it starts everything immediately. If the model is not downloaded yet, Wiki and Z-AgentHub still run.
- **Three usage paths**: desktop GUI + built-in editor (Studio / Submitter / Review), browser Web UI editing on desktop and phone, and external AI agents over Z-AgentHub MCP / OpenAI-compatible gateway (`qwen3-0.6b`).
- **Portable zip**: `zWiki-LF-Portable-0.6.0.zip` keeps config/database/logs/model under its own `userdata\` directory (`portable.flag`), without writing `%LOCALAPPDATA%` or registry entries.
- **Verified**: real SFX install and in-place upgrade, first-run model download, 4/4 services healthy, 16/16 end-to-end checks (including Wiki MCP 21 tools, Hub `mcp__zwiki__*` tools, relay chat completion), the three desktop tools launched via `--open-tool`, and both CLI entry points returning the same JSON. See `docs/INSTALLER.md` and `docs/verification.md`.

## New in v0.5: online editor workbench + mobile editing (dual-end with offline tools)

- **Online editor workbench**: `/new` and `/edit/<slug>` are rewritten into a full editor — title and collapsible page settings, a Markdown toolbar (H2, bold, italic, quote, lists, code, code block, link, wikilink, image, table, divider), left edit + right live preview on desktop, character/line/reading-time counters, `Ctrl/⌘+S` shortcuts and inline help.
- **Mobile editing**: below 960px an Edit/Preview tab switches between single-column panes; below 640px a fixed bottom save bar (preview toggle + save) keeps actions in reach, the toolbar scrolls horizontally with 40px+ targets and the textarea uses 16px text. Article pages add a fixed mobile "编辑本页 / 历史" bar, so phones can create, edit, preview and save end to end.
- **Draft auto-save and recovery**: edits are debounced (700ms) into `localStorage` (`zwiki-draft:<slug>` / `zwiki-draft:new`); leaving with unsaved changes warns the user; reopening shows a banner to restore or discard the draft; a successful save clears it.
- **Conflict protection**: `save_page(..., base_rev=...)` uses optimistic concurrency. The editor posts `base_rev`; if someone saved first, the server returns HTTP 409 and renders a comparison page (current server revision vs. your version) with actions to load latest and keep editing, view diff, or force overwrite. Creating a page with an existing title is caught the same way.
- **Dual-end support**: online web editing and offline desktop/CLI/LingoFuse editing share the same SQLite store, revisions and review queue; they run together or independently, and the existing 24 LingoFuse APIs, Pascal client and demos stay compatible.
- **Tests and screenshots**: `--selftest` grew from 102 to **114/114 PASS**; real Edge CDP browser checks passed **46/46** (toolbar, live preview, mobile tab switch, draft restore/discard, mobile save, 409 conflict, force overwrite, mobile create, zero JS errors, zero horizontal overflow on all 9 captures); 9 new real screenshots (`web_28`–`web_30`, `web_m12`–`web_m17`).

## New in v0.4: native MCP server + console + Z-AgentHub binding

- **Backend MCP server**: `src/zwikilf/mcp.py` exposes 21 tools (13 read-only + 8 write), over Streamable HTTP `POST /mcp` (protocol `2025-06-18`, Bearer / `X-MCP-Token` auth, 8 MiB body limit) and stdio `python wiki_mcp.py --stdio`; supports `initialize`, `ping`, `tools/list`, `tools/call`, `notifications/*`, `resources/list`, `prompts/list` and JSON-RPC batches.
- **Console `/console`**: switch between "Z-AgentHub tools" and "local Wiki MCP", filter tools, inspect schemas, edit JSON arguments, call, view result JSON with duration, error states and copy. The browser never sees tokens; the server proxies Hub `/mcp`.
- **External submission `/submit`**: structured form (source tool, author, title, category, tags, URL, dedupe key, summary, target slug, attach mode, Markdown body), live preview and MCP examples; submitting redirects to the review detail.
- **Z-AgentHub binding**: `integrations/z-agenthub/z_agenthub.zwiki.json` registers zWiki under `sources.mcp_servers`; after Hub starts it discovers 21 `mcp__zwiki__*` tools (total 21 → 42), callable through the Hub, while the Wiki console can call other Hub tools.
- **Standalone or combined**: with `agenthub.base_url` / `rag.base_url` empty, local MCP, page editing, demo data and phone access work normally; configured, they cooperate with Z-AgentHub MCP / RAG.
- **UI rebuild**: three-layer semantic tokens, light/dark themes, 640px mobile layout (wrapping nav, single-column tool panel, 300px body textarea), complete empty/loading/success/error states; see `docs/DESIGN.md` and `docs/UI_DESIGN.md`.
- **Tests & docs**: `--selftest` 54 → **102/102 PASS**; real two-service e2e `scripts/test_mcp_agenthub.py` **35/35 PASS**; LingoFuse smoke stays **21/21 PASS**; new `docs/MCP_API.md`, `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/UI_DESIGN.md`, `docs/verification.md` and 11 real screenshots.

## New in v0.3: cooperation with Z-AgentHub RAG / Weaver

zWiki-LF and Z-AgentHub's RAG subsystem are two services that **run independently or cooperate when configured together**: Wiki owns structured pages, revisions and review; RAG owns document conversion, chunking, hybrid retrieval and Q&A. Point each at the other and the loop works both ways; leave the peer address empty and each keeps working standalone.

- **RAG → Wiki**: Z-AgentHub Weaver reads `/api/health`, `/api/stats`, `/api/pages`, `/api/page/<slug>`, `/api/search` to pull and live-search Wiki pages (hash-based incremental sync, source `wiki:<slug>`), and writes RAG documents/answers back through `/api/weaver/wiki/submit` → Wiki `/api/submit` into the review queue, where approval creates or merges the page.
- **Wiki → RAG**: new `src/zwikilf/ragbridge.py` (stdlib HTTP client only). Set `rag.base_url` to the Z-AgentHub Hub and `rag.token` to its bearer token (or `env:NAME`) in `config/service.json`: the home page 「Z-AgentHub RAG 协同」 card shows connected status plus RAG document/chunk counters; new LingoFuse APIs `wiki.rag_status`, `wiki.rag_sync`, `wiki.rag_search`, `wiki.rag_ask` (20 → 24 APIs), HTTP `GET /api/rag`, `POST /api/rag/sync|search|ask`, and CLI `wiki_cli.py rag status|sync|search|ask`.
- **Optional auto push**: with `rag.auto_push: true`, each created/updated page is best-effort pushed into RAG with the same `source=wiki:<slug>` (same-source replacement, no duplicates vs Weaver). An offline RAG costs at most 2 seconds and only adds a `rag_push` activity entry; it never fails or blocks a Wiki save.
- **One-command joint check**: `python scripts\demo_rag_cooperation.py --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 --hub-token <token>` runs 10 bidirectional checks. Full setup and interfaces are in `docs\INTEGRATION_RAG.md`. Real two-service run passed `10/10`: after clearing RAG, a full Weaver sync pulled all 13 pages (`ingested=13 unchanged=0 failed=0`), RAG search hit `wiki:`-sourced documents, Weaver wrote back into the review queue, and Wiki called RAG status/search/single-page push successfully.
- **Compatibility and tests**: `--selftest` grew from 36 to 54 checks (local mock Hub covering status/sync/search/ask/single-page push/auto push/offline isolation/auth mapping/HTTP API/home card and upstream 500 → `INTERNAL` mapping). The Pascal client and 1710–1712 demos need no changes.

## v0.2 features: Chinese demo data + phone support

**Built-in Chinese demo site "星云科技团队知识库"**: `src\zwikilf\demo_data.py` holds 11 Chinese pages (four of them — 首页, 新员工入职指南, 部署与发布手册, 2026 年 Q4 项目里程碑 — carry edit history, 16 demo revisions in total, so history and diff views have real changes) and 6 external submission samples (2 pending: a crawler-returned Python 3.14 feature summary and a remote inspection record; 2 approved, which auto-created the pages 《SQLite WAL 模式实践笔记》 and 《开源 Wiki 选型对比（外部回传）》; 2 rejected: spam and a duplicate copy). After loading: 13 pages, 18 revisions, 2 pending submissions.

**Two ways to load it (one click each on the home page "演示数据" card)**:

- **Add demo data**: keep existing pages/submissions and add only what is missing; safe to run twice. CLI: `python wiki_lf_service.py --demo` or `wiki_cli.py demo load`; LingoFuse: `wiki.demo` `{"action":"load"}`; HTTP: `POST /api/demo` `{"action":"load"}`.
- **Use demo data (reset)**: wipe all pages, revisions and submissions, then load only the demo dataset — best for "clone and see it work". CLI: `python wiki_lf_service.py --demo-reset` or `wiki_cli.py demo reset`; LingoFuse: `wiki.demo` `{"action":"reset"}`; HTTP: `POST /api/demo` `{"action":"reset"}`.
- **Status**: loaded counts and `mode` (off / partial / demo). CLI: `wiki_cli.py demo status`; LingoFuse: `wiki.demo` `{"action":"status"}`; HTTP: `GET /api/demo`.

`config\service.json` also accepts `"demo_on_start": "append"` or `"reset"` to load demo data on service start.

**Phone / server use**: default `host` is `0.0.0.0`; the startup log prints the local URL and the phone/LAN URL (e.g. `http://<LAN-IP>:8790/`). The web UI adapts below 640px: horizontally scrollable top navigation, full-width search, 40px+ touch targets, horizontally scrollable tables and code blocks, 16px inputs so iOS does not zoom on focus; pages ship `manifest.webmanifest` and an icon so they can be added to the home screen. If a phone cannot connect, allow the TCP port in the Windows firewall. **Note**: web forms have no login; when listening on `0.0.0.0` use it only on a trusted LAN, and configure `submit_token` / `admin_token` or a reverse proxy with auth before exposing it publicly.

## Verification results for this version

All numbers below come from real runs on a single Windows x64 machine on 2026-12-27:

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=120/120` (v0.10 adds 6 media-library checks: capabilities, archive, video Range/HEAD, split page, mixed search, MCP tools).
- `python -m unittest discover -s tests -p 'test_*.py'` → `Ran 24 tests ... OK` (includes the 12 v0.10 `tests/test_library.py` cases: archive dedupe/stats, video Range/HEAD/download/416, SVG CSP, video split page, document/source split, oversized/unsupported split, re-split, bilingual UI, web form upload, Markdown media embeds + editor, path API/MCP tools, CLI).
- Real Edge CDP acceptance (v0.10): 23 checkpoints across the demo service at 1440px desktop and 390×844@2x phone, all zero horizontal overflow; video `readyState=4, duration=10.026667, controls=true`; media picker listed 6 items and inserted `!video[产品演示视频](/media/library/<sha>)`; 25 real screenshots in `docs/screenshots/v10/`.
- v0.9 records kept: `--selftest` 114/114, `tests/test_formats_highlight_import.py` 7/7, `tests/test_webimport.py` 5/5, 424-format coverage and 17 v0.9 screenshots.
- v0.5 Edge CDP record kept: `EDITOR UI CHECKS passed=46/46`.
- v0.4 records kept: `--selftest` 102/102; real two-service e2e `scripts\test_mcp_agenthub.py` 35/35 (MCP HTTP/stdio protocol, auth and error codes, 21 tools, `/api/mcp/*` and `/api/agenthub/*`, `/console` and `/submit`, Hub envelope handling); LingoFuse smoke stays 21/21; 11 v0.4 screenshots (console light/dark via Hub, local call, error state, filled submit page, home, review queue/detail, phone console/submit/home).
- v0.3 records kept: `--selftest` 54/54, `lf_client_smoke.py` 21/21, `scripts\demo_rag_cooperation.py` 10/10 (see v0.3 section and `docs\INTEGRATION_RAG.md`).
- `python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21` (v0.2's 19 checks + `wiki.rag_status` standalone detection + `wiki.rag_search` returning `INVALID_ARGUMENT` when RAG is not configured; v0.3 leaves old API behaviour unchanged and the Pascal protocol compatible).
- **Real two-service cooperation (v0.3)**: with zWiki-LF and Z-AgentHub Hub running side by side from separate configs, `scripts\demo_rag_cooperation.py` → `RAG COOPERATION DEMO OK passed=10/10`; after clearing RAG a full Weaver sync reported `total=13 ingested=13 unchanged=0 failed=0`, `13` documents / `63` chunks, RAG search hit `wiki:` sources, Weaver wrote back into the review queue. On a real LingoFuse endpoint, `wiki.rag_status`, `wiki.rag_sync` (no token → `FORBIDDEN`; with token single-page push → `unchanged`) and `wiki.rag_search` all passed. With no Q&A model backend running, `wiki.rag_ask` returns a structured `INTERNAL` error (no crash, other APIs unaffected); the ask path passes against the mock Hub. Details in section 7 of `docs\INTEGRATION_RAG.md`.
- v0.2 records kept: `--demo-reset` start gave `pages_created=11 skipped=0 revisions=16 submissions=6 reviewed=4 -> mode=demo`; `/api/health` returned `demo_mode=demo pages=13 pending=2 revisions=18`; Edge CDP phone emulation (390×844 @2x) reported no horizontal overflow on home/article/search; 20 v0.2 screenshots live in `screenshots\web\`.
- v0.3 screenshots: 6 real Edge CDP captures (desktop connected light/dark, RAG write-back review queue and detail, standalone card, phone connected home); the phone viewport reported `innerWidth=390`, `scrollWidth=390` with no horizontal overflow; all saved in `screenshots\web\`.
- The Pascal client library and the three Lazarus demos are unchanged in v0.2/v0.3; the v0.1.0 run records remain valid: 1710 `DEMO_OK` (1136×799), 1711 `DEMO_OK` (1056×819), 1712 `DEMO_OK` (1096×799); FPC 3.2.2 + Lazarus `lazbuild` `BUILD_OK`.
- `python -m py_compile` passed for all Python sources (re-run for v0.3).
- Real Z-AgentHub RAG / Weaver joint-run results are recorded in section 7 of `docs\INTEGRATION_RAG.md`.

## Requirements

- Windows x64 (web UI, LingoFuse service and Pascal client were verified there; the Python core is standard library + Flask and portable to Linux/macOS).
- Python 3.11–3.14, `pip install -r requirements\runtime.txt` (Flask, Werkzeug, markdown-it-py); verified on Python 3.14.
- LingoFuse runtime: the `lingofuse` Python package (installed locally; not needed for `--web-only`); on the native side four DLLs (`LingoFuse64.dll`, `z_ipc_64.dll`, `mimalloc64.dll`, `mimalloc-redirect.dll`) go into `deploy\` and are never committed.
- Pascal builds need Lazarus 2.x (FPC 3.2.2) and the Z core units (`Z.Core` etc., copied from the local core library into `demos\pascal\Temp\zcore` at build time, not redistributed).

## Quick start

**Fastest Windows path (no Python needed)**: run `zWiki-LF-Setup-0.10.0.exe` (bilingual installer prompts), open "zWiki 控制中心", wait for the model download and click start; on first start the Chinese and English demo datasets are already loaded. From the control center you can open zWiki Studio, the Wiki home/editor, submitter/review and MCP config, and switch 中文 / EN. See `docs/INSTALLER.md`. Or unzip `zWiki-LF-Portable-0.10.0.zip` and run `zWiki 控制中心.exe`.

1. **Install Python dependencies**:
   ```powershell
   python -m pip install -r requirements\runtime.txt
   ```
   Copy the four LingoFuse DLLs into `deploy\` (skip this and use `--web-only` if you do not need LingoFuse).
2. **Start the service** (web UI and `ipc:wiki` endpoint together by default, listening on `0.0.0.0:8790`):
   ```powershell
   # Recommended: load the Chinese demo data and see a full wiki immediately (replaces current content)
   python wiki_lf_service.py --demo-reset
   # Or: keep existing content and only add the demo data
   python wiki_lf_service.py --demo
   # Plain start (no demo data)
   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1
   ```
   A plain first start seeds `data\wiki.db` with 3 pages. Local directories, port, bind address and tokens can be overridden in `config\service.local.json` (ignored by Git).
3. **Open the web UI**: `http://127.0.0.1:8790/` locally; from a phone on the same Wi-Fi open the `http://<LAN-IP>:8790/` URL printed in the startup log; health check: `http://127.0.0.1:8790/api/health`.
4. **Demo data actions**: use the two buttons on the home "演示数据" card, or `python wiki_cli.py demo status|load|reset`.
5. **(Optional) cooperate with Z-AgentHub RAG**: keep zWiki-LF running, enable `rag.enabled` in Z-AgentHub and set `rag.weaver.wiki_base_url` to `http://127.0.0.1:8790`; set `rag.base_url` to the Z-AgentHub Hub and `rag.token` to its bearer token in `config\service.local.json`, restart, confirm the home 「Z-AgentHub RAG 协同」 card shows 「已连接」, then run `python scripts\demo_rag_cooperation.py --hub-token <token>` for the 10-point bidirectional loop. With `rag.base_url` empty the Wiki runs standalone. See `docs\INTEGRATION_RAG.md`.
6. **Self test and smoke test**:
   ```powershell
   python wiki_lf_service.py --selftest
   python tests\lf_client_smoke.py ipc:wiki
   ```
7. **Command line** (`wiki_cli.py` works directly on the same SQLite file, no running service needed):
   ```powershell
   python wiki_cli.py list
   python wiki_cli.py get 首页
   python wiki_cli.py put "New page" --file page.md --author editor --tags "intro, sample"
   python wiki_cli.py submit "External item" --file item.md --source zCrawl-LF --url https://example.org/a
   python wiki_cli.py submissions --status pending
   python wiki_cli.py review 1 approve --reviewer reviewer --note "verified"
   python wiki_cli.py history 首页
   python wiki_cli.py diff 首页
   python wiki_cli.py demo status
   python wiki_cli.py rag status
   ```
8. **Build and run the Pascal demos** (sources in `demos\pascal\`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
   $env:WIKI_LF_ROOT = (Get-Location).Path
   .\demos\pascal\Binary\_1710_zWiki_Studio.exe --auto --base=<repo>
   ```
   Full switch lists, evidence and known notes for all three demos are in `demos\pascal\README.md` and `demos\pascal\LEDGER.md`.

## Web UI features

- **Pages**: the home page lists pages by category, recent changes and the pending count; the page view renders Markdown (tables, fenced code, `[[wikilink]]` internal links with missing-target styling), tags, author, source, revision number, backlinks and history.
- **Demo data**: the home "演示数据" card shows the current status (not loaded / partial / loaded) plus "加入演示数据" and "使用演示数据（重置）" buttons and the phone access URL.
- **RAG cooperation status**: the home 「Z-AgentHub RAG 协同」 card shows standalone / connected / unavailable (Wiki still standalone), RAG document and chunk counters, embedding mode, bidirectional workflow notes and whether auto push is enabled.
- **Online editing (v0.5)**: `/new` and `/edit/<slug>` provide the full editor workbench — title and collapsible page settings, Markdown toolbar, desktop left edit + right live preview, character/line counters, `Ctrl/⌘+S` shortcuts. Drafts auto-save to `localStorage` with restore/discard on reopen; `base_rev` optimistic locking returns a 409 conflict page (load latest, view diff, or force overwrite). On phones the Edit/Preview tabs switch panes, the bottom save bar is fixed and article pages add a fixed "编辑本页 / 历史" bar. Saving appends a revision; history, unified diff, revert (as a new revision), protection toggle and delete remain available.
- **External submissions**: `/review` lists pending submissions with id, title, source, author, time and counters; the detail page shows raw Markdown and rendered preview side by side with one-click approve or reject; approval jumps to the new page with `?approved=<id>`.
- **Search and activity**: `/search` does a LIKE search over title, body, tags and summary with highlighted hits; `/recent` shows the create / update / delete / submit / approve / reject / ingest / demo stream.
- **Phone layout**: below 640px the UI switches to a phone layout (single-row scrollable nav, single-column cards, taller buttons, stacked forms, scrollable tables/code, fixed editor save bar); `/manifest.webmanifest` and `/static/icon.svg` allow adding to the home screen.
- **Machine-readable endpoints**: `/feed.xml` (RSS), `/sitemap.xml`, `/robots.txt`, `/llms.txt` (live page index, interfaces and demo status).
- **Theme**: a header toggle switches light/dark and stores the choice in `localStorage`; `?theme=dark` or `?theme=light` forces a theme for screenshots.

## Service API summary

LingoFuse call: `app=Wiki`, endpoint `ipc:wiki`, parameters are a JSON object; responses are `{"ok":true,"v":1,"api":"...","data":{...},"meta":{...}}` or `{"ok":false,"v":1,"error":{"code":"...","message":"..."}}`.

- `wiki.info` / `wiki.health` / `wiki.ping` / `wiki.stats` / `wiki.recent` — service info (with demo status), health (with `demo_mode`), statistics, activity stream.
- `wiki.get` / `wiki.list` / `wiki.search` — read a page by title or slug, paginated listing, keyword search.
- `wiki.put` / `wiki.delete` — trusted editing: create or append a revision (identical content is a no-op), delete a page.
- `wiki.history` / `wiki.diff` — revision history, unified diff between any two revisions.
- `wiki.submit` / `wiki.ingest` — external tool stream: single submission, batch submission (≤200 items, dedupe by `dedupe_key` / `url`, duplicates return the existing row).
- `wiki.submissions` / `wiki.submission` — review queue listing and full detail (including content).
- `wiki.review` — `approve` creates a page or merges into the target page (`attach_mode=auto|replace`), `reject` only marks the row; non-pending rows raise `CONFLICT`.
- `wiki.demo` — `status` (default) reports demo data state; `load` appends missing demo data (idempotent); `reset` replaces all content with the demo dataset (admin token required if configured).
- `wiki.rag_status` / `wiki.rag_sync` / `wiki.rag_search` / `wiki.rag_ask` — optional Z-AgentHub RAG cooperation: connection status, Weaver sync or single-page push, RAG search and RAG ask (requires `rag.base_url` and token; `rag_sync` requires `admin_token`).
- `wiki.bye` / `wiki.shutdown` — client goodbye and service exit.

Error codes: `BAD_REQUEST`, `INVALID_ARGUMENT`, `NOT_FOUND`, `CONFLICT`, `FORBIDDEN`, `PAYLOAD_TOO_LARGE`, `INTERNAL`. Complete fields, HTTP APIs and form routes are in `docs\API.md`; workflow in `docs\WORKFLOW.md`; RAG cooperation in `docs\INTEGRATION_RAG.md`; Pascal client in `docs\PASCAL_CLIENT.md`; build and run in `docs\BUILD_AND_RUN.md`.

## Repository layout

- `wiki_lf_service.py` — service entry (LingoFuse App `Wiki` + optional Flask web UI); supports `--web-only`, `--no-web`, `--info`, `--health`, `--selftest`, `--demo`, `--demo-reset`.
- `wiki_cli.py` — command line client: `serve`, `list`, `get`, `search`, `put`, `submit`, `ingest`, `submissions`, `review`, `history`, `diff`, `stats`, `recent`, `export`, `import`, `demo`, `rag`.
- `src\zwikilf\` — `config.py` (LAN detection + `rag` settings), `proto.py`, `store.py` (SQLite schema), `markdown_view.py` (markdown-it-py + wikilink resolver), `demo_data.py` (built-in Chinese demo dataset), `ragbridge.py` (optional Z-AgentHub RAG/Weaver client), `mcp.py` (native MCP core, HTTP + stdio, 21 tools), `agenthub_mcp.py` (Hub MCP client and normalization), `service.py` (core logic + demo loader + RAG hooks + optimistic-lock `base_rev`), `lfbridge.py` (exposes 24 LingoFuse APIs), `web.py` (Flask app + manifest + `/mcp` + `/api/mcp/*` + `/api/agenthub/*` + `/api/demo` + `/api/rag*`).
- `web\` — 15 Jinja templates (`base`, `index`, `console`, `submit`, `page`, `edit`, `conflict`, `history`, `diff`, `review`, `review_detail`, `search`, `recent`, `404`, `error`) and `static\wiki.css` (v0.5 token system, editor workbench + phone rules), `static\wiki.js`, `static\icon.svg`.
- `clients\pascal\` — Pascal client library: `Wiki.Types`, `Wiki.Json`, `Wiki.Protocol`, `Wiki.Client`, `Wiki.Facade`, `Wiki.Service.Manager`, `WikiDemo.Kit`, `lingofuse_import.pas`, `lingofuse_helper.pas`.
- `demos\pascal\` — three LCL demos (1710 / 1711 / 1712), `build_demo.ps1`, `README.md`, `LEDGER.md`, `screenshots\`.
- `tests\lf_client_smoke.py` — 21-check LingoFuse smoke test.
- `scripts\` — `start_service.ps1`, `stop_service.ps1`, `demo_rag_cooperation.py` (bidirectional HTTP cooperation demo).
- `screenshots\web\` — 46 web UI screenshots (20 from v0.2, 6 from v0.3, 11 from v0.4, 9 from v0.5; listed below).
- `config\`, `requirements\`, `deploy\` (local DLLs, ignored), `docs\`, `source-data\`, `LICENSES\`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `llms.txt`, `CHANGELOG.md`.

## Dependencies

- Python runtime: Flask (BSD-3-Clause), Werkzeug (BSD-3-Clause), markdown-it-py (MIT) via `requirements\runtime.txt`; storage uses the standard library `sqlite3`; no model weights or GPU required.
- LingoFuse: the Python side imports the `lingofuse` package installed locally (MIT, author Lao Zhang, not bundled); the native side uses the four DLLs in `deploy\` (not in Git); the Pascal side uses `clients\pascal\lingofuse_import.pas` and `lingofuse_helper.pas` (MIT, unmodified).
- Pascal build dependencies: FPC 3.2.2, Lazarus LCL (three demos), Z core units (`Z.Core` etc., from the local core library, not redistributed).
- Related projects: zCrawl-LF (service skeleton, Pascal client unit style and demo layout; its crawler output is what the "crawler回传" samples in this wiki imitate), zCaption-LF / zTTS (LingoFuse service patterns); upstream Flask (https://github.com/pallets/flask ) and markdown-it-py (https://github.com/executablebooks/markdown-it-py ). The demo site's people, policies and numbers are fictional.

## Z-Series Tool System and Repository Links

- Base of the tool system: Z-AgentHub (including the Z-AgentHub RAG information support subsystem).
- Tools that depend on Z-AgentHub: Z-AgentHub RAG, Z-AgentChat, ZSearch Studio, zWiki-LF.
- Layering: Z-AgentChat is the top-level application; below it sits ZSearch Studio in the middle; the base is Z-AgentHub (with RAG).
- Retrieval chain: when Z-AgentChat triggers a search, it forwards the request to ZSearch Studio; ZSearch Studio decides by environment whether to search zWiki-LF, and forwards the query to Z-AgentHub RAG at the same time.
- This repository: This repository is the local knowledge base of the Z-series tool system; it depends on Z-AgentHub (RAG / Weaver) and is searched automatically by ZSearch Studio and Z-AgentChat.

### Other Z-series tool repositories

- Z-Studio Desktop: https://github.com/PassByYou888/Z-Studio
- Z-AgentHub (with RAG): https://github.com/PassByYou888/Z-AgentHub
- Z-AgentChat: https://github.com/PassByYou888/Z-AgentChat
- ZSearch Studio: https://github.com/PassByYou888/ZSearch-Studio
- Z-MediaStudio: https://github.com/PassByYou888/Z-MediaStudio
- Z.ImLang Studio: https://github.com/PassByYou888/Z-ImLang
- zCaption Studio (zCaption-LF): https://github.com/PassByYou888/zCaption-LF
- zFileTunnel-LF: https://github.com/PassByYou888/zFileTunnel-LF
- Z-Snap: https://github.com/PassByYou888/Z-Snap
- zSDCPP-LF (zSDStudio): https://github.com/PassByYou888/zSDCPP-LF
- zShell (remote execution studio): https://github.com/PassByYou888/zShell

## Technology systems

- **S07 Cross-language RPC and distributed systems** — LingoFuse service (App `Wiki`, endpoint `ipc:wiki`), JSON envelope v1 protocol, 24 APIs, 7-unit Pascal client + 2 LingoFuse binding units, `TWIKIServiceManager` auto-start and attach management.
- **Wiki content and revision governance** — SQLite tables for pages / revisions / submissions / activity, append-only revisions, unified diff, revert-as-new-revision, page protection, wikilink resolution and backlinks, LIKE search.
- **External tool stream review** — `wiki.submit` / `wiki.ingest` / HTTP `/api/submit` enqueue, `dedupe_key` and URL dedupe, `wiki.review` approve-to-page or append/replace by `attach_mode`, rejection with reviewer trail.
- **Demo data and mobile** — built-in Chinese demo dataset (11 pages + 6 submissions; append and reset modes; CLI / Web / LingoFuse / HTTP entry points), `0.0.0.0` server bind with LAN address detection, phone responsive layout and PWA manifest.
- **Z-AgentHub RAG cooperation** — optional two-way bridge: Weaver pulls/searches Wiki pages and writes RAG docs back into the review queue over public HTTP APIs; Wiki calls RAG status/sync/search/ask via `ragbridge.py`, supports best-effort auto push, stays fully isolated when RAG is offline; `scripts\demo_rag_cooperation.py` checks the loop.
- **Local web UI and discoverability** — Flask with 15 templates, markdown-it-py live preview, v0.5 online editor workbench and mobile editing, light/dark themes, RSS, sitemap, `llms.txt`, `robots.txt`.

## Code statistics

Counts cover source files in the repository only (no binaries, build outputs, runtime data or third-party bindings). Physical lines; code lines exclude blank lines and pure comment lines.

- 53 code files, 18,681 physical lines, 16,284 code lines.
- Python: 18 files, 6,708 physical lines, 5,743 code lines (service entry, `wiki_cli.py`, `wiki_mcp.py`, `src\zwikilf\*` incl. `demo_data.py`, `ragbridge.py`, `mcp.py`, `agenthub_mcp.py`, `tests\lf_client_smoke.py`, `scripts\demo_rag_cooperation.py`, `scripts\test_mcp_agenthub.py`).
- Pascal: 12 files, 8,352 physical lines, 7,076 code lines (7 client units, 2 LingoFuse binding units, 3 demo `.pas` units).
- PowerShell: 3 files, 139 physical lines, 114 code lines (`scripts\start_service.ps1`, `scripts\stop_service.ps1`, `demos\pascal\build_demo.ps1`).
- Lazarus forms: 3 files, 697 physical lines (3 `.lfm` files).
- Web (HTML / JS / CSS / SVG): 17 files, 2,785 physical lines, 2,654 code lines.

## Hypothetical AI regeneration cost estimate

This is a hypothetical estimate, not an actual expense; the code was not necessarily generated entirely by AI. Conservative rule of thumb: reading at 20× input tokens and generation at 8× output tokens.

- Engineering input about 18,681 × 20 = 373,620 tokens; output about 18,681 × 8 = 149,448 tokens; about 523,068 tokens in total.
- Low-cost coding plan at about CNY 184 / 464k tokens: about CNY 207 (USD 29).
- High-end frontier model at about CNY 395 / 464k tokens: about CNY 445 (USD 62).
- Human review, demo content curation, real-service screenshot checks and Pascal build verification are not included in these figures.

## Demos and real screenshots

Screenshots are in several groups: Lazarus/FPC GUI demos, desktop and phone web UI captures from each version. The 25 real v0.10 media & file library screenshots live in [`docs/screenshots/v10/`](docs/screenshots/v10/) — library and upload panel, media grid (zh/en/dark), video player and item detail, archived zip detail, mixed search, split-generated video/document wiki pages, editor media picker and inserted embed, at 1440px desktop and 390×844 phone. v0.9 import-center screenshots are in [`docs/screenshots/v09/`](docs/screenshots/v09/), v0.7 bilingual UI in [`docs/screenshots/v07/`](docs/screenshots/v07/).

![v0.10 Chinese media and file library](docs/screenshots/v10/library_upload_zh.png)

![v0.10 Chinese media grid](docs/screenshots/v10/library_grid_zh.png)

![v0.10 video detail and player](docs/screenshots/v10/library_item_video_zh.png)

![v0.10 editor media picker](docs/screenshots/v10/editor_media_picker_zh.png)

![v0.10 mobile media grid](docs/screenshots/v10/library_grid_mobile_zh.png)

![v0.10 mobile video playback](docs/screenshots/v10/library_item_mobile_zh.png)

The following are the earlier Lazarus demos and v0.2 demo-data captures (all original PNGs of real running views).

**1710 zWiki Studio** — LCL GUI (`.lfm` + `.pas` pairs): page list with revision numbers and search on the left, Markdown editor, summary and "save as revision (wiki.put)" on the right.

![zWiki Studio demo 1710](demos/pascal/screenshots/1710_zWiki_Studio.png)

**1711 zWiki Submitter** — LCL GUI: external submission desk (source tool, submitter, category, summary, title, original link, tags, dedupe key, editable body) with buttons "submit to review queue (wiki.submit)", "batch ingest two items (wiki.ingest)" and "view pending queue".

![zWiki Submitter demo 1711](demos/pascal/screenshots/1711_zWiki_Submitter.png)

**1712 zWiki Review** — LCL GUI: review workbench with the pending queue on the left and, on the right, submission metadata, full Markdown body, reviewer / note fields and "approve" / "reject" buttons.

![zWiki Review demo 1712](demos/pascal/screenshots/1712_zWiki_Review.png)

**Web 01 home (light)** — home with the v0.2 demo dataset loaded: stats (13 pages / 18 revisions / 2 pending / 2 approved / 29 activities), the "演示数据" card with add/reset buttons and the phone URL, then page directory, external submission stream and recent changes.

![zWiki-LF web home light](screenshots/web/web_01_home.png)

**Web 02 home (dark)** — the same home page in dark theme, including the demo card and phone hint.

![zWiki-LF web home dark](screenshots/web/web_02_home_dark.png)

**Web 03 page rendering (light)** — the 《LingoFuse 外部提交流演示》 page: workflow, curl / Python examples and parameter table.

![zWiki-LF web page light](screenshots/web/web_03_page.png)

**Web 04 page rendering (dark)** — the same page in dark theme.

![zWiki-LF web page dark](screenshots/web/web_04_page_dark.png)

**Web 05 edit with live preview** — editing 《部署与发布手册》: Markdown source on the left, live preview on the right, currently r3 and saving would create r4.

![zWiki-LF web edit preview](screenshots/web/web_05_edit_preview.png)

**Web 06 review queue** — the two pending demo submissions (crawler-returned Python 3.14 summary, remote inspection record) with approve / reject forms.

![zWiki-LF web review queue](screenshots/web/web_06_review_queue.png)

**Web 07 review detail** — one pending submission in detail: summary, source URL, dedupe key, target slug, rendered preview and approve / reject buttons.

![zWiki-LF web review detail](screenshots/web/web_07_review_detail.png)

**Web 08 revision history** — revisions r1 / r2 / r3 of 《部署与发布手册》 with diff and revert actions.

![zWiki-LF web history](screenshots/web/web_08_history.png)

**Web 09 revision diff** — r1 → r3 unified diff of 《部署与发布手册》 showing the added release-freeze window and emergency release channel sections.

![zWiki-LF web diff](screenshots/web/web_09_diff.png)

**Web 10 search** — Chinese keyword "爬虫" results with highlighted snippets, category, tags and revision number.

![zWiki-LF web search](screenshots/web/web_10_search.png)

**Web 11 recent changes** — the demo activity stream: demo reset, approved page creation, rejections, crawler submissions in reverse chronological order.

![zWiki-LF web recent](screenshots/web/web_11_recent.png)

**Web 12 demo page: 新员工入职指南** — demo article with tables, fenced code and `[[wikilink]]` links, author 人事小星, r2.

![zWiki-LF demo page](screenshots/web/web_12_demo_page.png)

**Web 13 multi-revision demo page: 部署与发布手册** — body with environment table, release commands, rollback plan and appended sections; r3 / r2 / r1 history at the bottom.

![zWiki-LF demo page versions](screenshots/web/web_13_demo_page_versions.png)

**Phone Web M01 home** — 390×844 viewport: brand + theme toggle on one row, full-width search, horizontally scrollable nav, 3-column stats, full-width demo buttons.

![zWiki-LF mobile home](screenshots/web/web_m01_home_mobile.png)

**Phone Web M02 demo card** — scrolling the phone home: large "加入演示数据" / "使用演示数据（重置）" buttons, CLI hints and the phone access URL.

![zWiki-LF mobile demo card](screenshots/web/web_m02_demo_card_mobile.png)

**Phone Web M03 article** — reading 《新员工入职指南》 on a phone: title, revision meta, edit / history buttons and body typography.

![zWiki-LF mobile page](screenshots/web/web_m03_page_mobile.png)

**Phone Web M04 search** — searching "发布" on a phone: 7 hits with highlighted snippets.

![zWiki-LF mobile search](screenshots/web/web_m04_search_mobile.png)

**Phone Web M05 review queue** — pending submissions on a phone with stacked detail link, reviewer, note and action fields.

![zWiki-LF mobile review](screenshots/web/web_m05_review_mobile.png)

**Phone Web M06 diff** — r1 → r3 diff on a phone with horizontally scrollable code lines.

![zWiki-LF mobile diff](screenshots/web/web_m06_diff_mobile.png)

**Phone Web M07 home (dark)** — phone home and demo card in dark theme.

![zWiki-LF mobile home dark](screenshots/web/web_m07_home_dark_mobile.png)

**v0.3 RAG cooperation (light)** — the new "Z-AgentHub RAG 协同" home card showing connected status, RAG index `13 docs · 63 chunks · hash`, the two-way description and auto push enabled; the recent activity panel shows RAG sync and Weaver write-back entries.

![zWiki-LF v0.3 RAG connected home light](screenshots/web/web_14_rag_home_connected.png)

**v0.3 RAG cooperation (dark)** — the same home page in dark theme; cards, RAG index and review queue remain readable.

![zWiki-LF v0.3 RAG connected home dark](screenshots/web/web_15_rag_home_connected_dark.png)

**v0.3 RAG write-back review queue** — two Chinese submissions written back by Z-AgentHub Weaver via `/api/weaver/wiki/submit` (the 「退换货政策」 demo page and 「Z-AgentHub RAG 回写：发布前检查清单」) sitting in the pending queue next to the demo submissions.

![zWiki-LF v0.3 RAG review queue](screenshots/web/web_16_rag_review_queue.png)

**v0.3 RAG write-back review detail** — summary, source `z-agenthub-weaver`, tags and rendered preview of the written-back item, ready for human approval or rejection.

![zWiki-LF v0.3 RAG review detail](screenshots/web/web_17_rag_review_detail.png)

**v0.3 standalone mode** — with `rag.base_url` empty, the home card shows "独立运行" and explains how to run together with Z-AgentHub RAG / Weaver; editing, search and review keep working normally.

![zWiki-LF v0.3 RAG standalone home](screenshots/web/web_18_rag_home_standalone.png)

**v0.3 phone RAG cooperation home** — 390×844 @2x phone viewport: the demo-data card and the connected "Z-AgentHub RAG 协同" card stack vertically with no horizontal overflow; browsing and search continue on the phone.

![zWiki-LF v0.3 RAG connected mobile](screenshots/web/web_m08_rag_home_connected.png)

**v0.4 console (light)** — `/console` calls `mcp__zwiki__wiki_search` through Z-AgentHub; status cards show 21 local MCP tools, 42 Hub tools (21 Wiki), standalone RAG and demo data.

![zWiki-LF v0.4 MCP console light](screenshots/web/web_19_mcp_console_light.png)

**v0.4 console (dark)** — the same console in dark theme.

![zWiki-LF v0.4 MCP console dark](screenshots/web/web_20_mcp_console_dark.png)

**v0.4 console error state** — calling `wiki_get_page` without a required argument shows `INVALID_ARGUMENT: slug is required` with red error JSON.

![zWiki-LF v0.4 MCP error state](screenshots/web/web_25_mcp_console_error_state.png)

**v0.4 external submission** — `/submit` filled with source `crawler-demo`, title, tags, Markdown body, live preview and MCP examples.

![zWiki-LF v0.4 MCP submit filled](screenshots/web/web_22_mcp_submit_filled.png)

**v0.4 home (light)** — new "MCP 与 Z-AgentHub" card (21 tools · Hub configured), demo data card and review entry unchanged.

![zWiki-LF v0.4 MCP home light](screenshots/web/web_23_mcp_home_light.png)

**v0.4 phone console** — 390×844 @2x: wrapping nav, single-column status cards, scrollable tool list and source switch.

![zWiki-LF v0.4 MCP console mobile](screenshots/web/web_m09_mcp_console_mobile.png)

**v0.4 phone external submission** — single-column form, full Markdown body with 300px editor and preview.

![zWiki-LF v0.4 MCP submit mobile](screenshots/web/web_m10_mcp_submit_mobile.png)

**v0.4 phone home** — demo data, MCP and Z-AgentHub cards and page directory fit 390px with no horizontal overflow.

![zWiki-LF v0.4 MCP home mobile](screenshots/web/web_m11_mcp_home_mobile.png)

**v0.5 online editor workbench (desktop light)** — `/edit/部署与发布手册`: title and page settings, Markdown toolbar, left source editor and right live preview, with character/line counters and preview status.

![zWiki-LF v0.5 online editor desktop light](screenshots/web/web_28_online_editor_desktop_light.png)

**v0.5 online editor workbench (desktop dark)** — the same workbench in dark theme.

![zWiki-LF v0.5 online editor dark](screenshots/web/web_29_online_editor_dark.png)

**v0.5 conflict comparison page** — saving a stale revision returns a 409 page comparing the latest server version r2 and your version r1, with actions to load latest, view diff, or force overwrite.

![zWiki-LF v0.5 online editor conflict](screenshots/web/web_30_online_editor_conflict.png)

**v0.5 mobile editor (edit mode)** — 390×844 @2x: edit/preview tabs, horizontally scrollable Markdown toolbar, 16px textarea and fixed bottom save bar.

![zWiki-LF v0.5 mobile editor edit](screenshots/web/web_m12_online_editor_mobile_edit.png)

**v0.5 mobile editor (preview mode)** — switching to Preview renders the article in a single column; the bottom button becomes "继续编辑 / 保存修改".

![zWiki-LF v0.5 mobile editor preview](screenshots/web/web_m13_online_editor_mobile_preview.png)

**v0.5 mobile page settings** — category, tags, author and edit summary fields in a single-column mobile layout.

![zWiki-LF v0.5 mobile editor settings](screenshots/web/web_m14_online_editor_mobile_settings.png)

**v0.5 mobile draft recovery** — a draft auto-saved locally after leaving is offered for restore or discard when the page is reopened.

![zWiki-LF v0.5 mobile editor draft](screenshots/web/web_m15_online_editor_mobile_draft.png)

**v0.5 mobile conflict page** — the 409 comparison page stacked vertically on a phone with full-width actions.

![zWiki-LF v0.5 mobile editor conflict](screenshots/web/web_m16_online_editor_mobile_conflict.png)

**v0.5 mobile article edit bar** — a fixed bottom "编辑本页 / 历史" bar on article pages gives one-tap access to online editing.

![zWiki-LF v0.5 mobile page edit bar](screenshots/web/web_m17_online_editor_mobile_page_editbar.png)

**v0.9 Import Center (Chinese desktop)** — `/import`: six KPI cells, one-click local directory / whole drive / UNC share import, web mirror, 424 formats and 110-language highlight capability.

![zWiki-LF v0.9 import center zh](docs/screenshots/v09/import_zh.png)

**v0.9 Format groups (Chinese desktop)** — filter by Office / ebooks / text / data-config / web / source code with select-all, clear, office-only and code-only shortcuts.

![zWiki-LF v0.9 format groups zh](docs/screenshots/v09/import_formats_zh.png)

**v0.9 Full format catalog (Chinese desktop)** — an expandable catalog of all 424 formats with extension, group and highlight language.

![zWiki-LF v0.9 format catalog zh](docs/screenshots/v09/import_catalog_zh.png)

**v0.9 Upload and whole-directory upload (Chinese desktop)** — pick any files or one entire folder; sub-directories and relative paths are preserved, deduplicated by SHA-256 and split into parts when needed.

![zWiki-LF v0.9 upload directory zh](docs/screenshots/v09/import_upload_zh.png)

**v0.9 Convert & highlight preview (Chinese desktop)** — a Vue SFC preview showing converted Markdown and real token colors before committing.

![zWiki-LF v0.9 preview highlight zh](docs/screenshots/v09/import_preview_zh.png)

**v0.9 Imported Rust page (Chinese desktop)** — `main.rs` lands in the Source Code category and renders with a header bar, language badge and full highlighting.

![zWiki-LF v0.9 imported Rust page](docs/screenshots/v09/wiki_code_highlight_zh.png)

**v0.9 Oversized log split into parts (Chinese desktop)** — a 1.15 MB log is split into numbered parts with a "Parts · 分卷" navigation and fenced, highlighted continuations.

![zWiki-LF v0.9 large log parts](docs/screenshots/v09/wiki_parts_zh.png)

**v0.9 Import Center (Chinese dark theme)** — the same import center in dark theme.

![zWiki-LF v0.9 import center dark](docs/screenshots/v09/import_zh_dark.png)

**v0.9 Import Center (English desktop)** — full English UI for format groups, upload, preview and capability report.

![zWiki-LF v0.9 import center en](docs/screenshots/v09/import_en.png)

**v0.9 Upload directory (English desktop)** — file picker and one-click whole-directory upload with format-group filter.

![zWiki-LF v0.9 upload directory en](docs/screenshots/v09/import_upload_en.png)

**v0.9 Convert & highlight preview (English desktop)** — Rust source preview with language, engine and character-count badges.

![zWiki-LF v0.9 preview highlight en](docs/screenshots/v09/import_preview_en.png)

**v0.9 Import Center (390×844 @2x, Chinese mobile)** — single-column cards, top search, language/theme toggles and bottom navigation all usable with zero horizontal overflow.

![zWiki-LF v0.9 import center mobile zh](docs/screenshots/v09/import_mobile_zh.png)

**v0.9 Format groups (Chinese mobile)** — format-group cards stack in one column; select groups before choosing files or a directory.

![zWiki-LF v0.9 mobile format groups zh](docs/screenshots/v09/import_mobile_formats_zh.png)

**v0.9 Upload area (Chinese mobile)** — file picker, whole-directory upload, auto category and commit mode fit on one mobile screen.

![zWiki-LF v0.9 mobile upload zh](docs/screenshots/v09/import_mobile_upload_zh.png)

**v0.9 Highlight preview (Chinese mobile)** — real highlight result after previewing a Vue SFC; code scrolls inside its block and the page does not overflow.

![zWiki-LF v0.9 mobile preview zh](docs/screenshots/v09/import_mobile_preview_zh.png)

**v0.9 Import Center (English mobile)** — English mobile import center at 390×844 with zero horizontal overflow.

![zWiki-LF v0.9 import center mobile en](docs/screenshots/v09/import_mobile_en.png)

**v0.9 Imported Rust page (Chinese mobile)** — reading a syntax-highlighted source page on a phone.

![zWiki-LF v0.9 mobile Rust page](docs/screenshots/v09/wiki_code_highlight_mobile_zh.png)

## About the author

**Lao Zhang (老张)** — independent developer, z-series open-source tools.

- QQ: 600585
- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- ModelScope: [PassByYou888](https://www.modelscope.cn/models/PassByYou888)