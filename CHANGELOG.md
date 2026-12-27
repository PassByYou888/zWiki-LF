# Changelog

## v0.10.0 — 2026-12-27

Image/video media and whole-file library: upload any file, explicitly choose "archive whole file" or "split into wiki knowledge", search/browse/play/download on phone and desktop, stored with SQLite metadata + FTS5 + SHA-256 content-addressed blobs (Z-series object-store ideas), plus 5 new MCP tools and CLI `library`.

### Added

- `src/zwikilf/library.py` — media & file library core: `submit_paths` / `submit_uploads` (multipart uploads), two modes `archive` (immutable whole file) and `split` (image/video/audio → playable/embeddable wiki page; documents, text, configs and 424 source formats → existing conversion/splitting/highlighting pipeline), SHA-256 dedupe, atomic blob writes (`data_dir/library/blobs/<sha[:2]>/<sha[2:4]>/<sha>`), ranged streaming reads, `split_archived_item`, `list_items`/`get_item`/`stats`/`capabilities`, idempotent media page creation, `sync_document_links` backfilling `page_slug` for split documents.
- SQLite schema: `library_items` metadata table and `library_fts` FTS5 trigram index; config `library` defaults (`max_file_mb=2048`, `max_batch=100`, `chunk_kb=1024`, `split_max_mb=64`).
- Web UI `/library` and `/library/item/<id>`: upload form with mode/kind selector, drag-and-drop file input, batch upload, type/keyword filters, responsive media grid, image lightbox, native `<video>`/`<audio>` players, file metadata and download, "split archived item" action, bilingual (zh/CN + EN), light/dark themes, mobile 390px layout; library item count on the home stats strip.
- Editor media picker (toolbar "媒体库"): lists library items, inserts `![title](/media/library/<sha>)`, `!video[...]`, `!audio[...]`; Markdown renderer supports video/audio embeds and validates media URLs; global `/search` mixes wiki pages and library items.
- HTTP routes: `GET /library`, `POST /library/upload`, `GET /library/item/<id>`, `POST /library/item/<id>/split`; APIs `GET /api/library/capabilities`, `GET /api/library`, `GET /api/library/<id-or-sha>`, `POST /api/library/upload` (multipart or JSON paths), `POST /api/library/submit`, `POST /api/library/<id>/split`; media `GET|HEAD /media/library/<sha>` (inline / Range 206 / `?download=1` attachment, SVG served with CSP sandbox).
- MCP tools (5 new; **30 tools total**, 18 read-only + 12 write): `wiki_library_capabilities`, `wiki_library_list`, `wiki_library_get`, `wiki_library_submit` (`paths`/`path`, `mode=archive|split`, title/summary/tags/category/author/recursive/max_files/wait_seconds), `wiki_library_split` (`id` or sha). README/metadata localized for zh/en.
- CLI `wiki_cli.py library list|get|submit|split|capabilities|stats` with `--mode archive|split`, `--kind`, `--category`, `--title`, `--summary`, `--tags`, `--author`, `--limit`, `--timeout`, `--json`.
- `tests/test_library.py` — 12 unittest cases (archive dedupe/stats, video Range/HEAD/download/416, SVG CSP, video split page, document/source split, oversized/unsupported split, re-split archived item, list search + bilingual UI, web form upload, Markdown media embed + editor, path API/MCP tools, CLI library).
- `docs/screenshots/v10/` — 25 real Edge screenshots + `browser_report.json` (desktop 1440px and mobile 390×844, zh/en/dark).

### Changed

- Version 0.10.0 in `src/zwikilf/__init__.py`, `src/zwikilf/config.py`, `config/service.json` and `installer/build_installer.ps1`.
- `wiki_lf_service.py --selftest` expects 30 tools and adds 6 media-library checks; selftest isolates `rag`/`agenthub` config so an offline Hub cannot fail the run.
- Home page, nav, search results, editor toolbar, i18n dictionaries (`MESSAGES["en"].update` for server-rendered English) and CSS updated for the media library; mobile 6-cell stat strip keeps the last row balanced.
- Web header, README, README_en, llms.txt, MCP/API docs and verification notes updated to 30 MCP tools and v0.10 features.

## v0.9.0 — 2026-12-27

One-click whole-directory import, a 424-format catalog (Office, ebooks, text, data/config, web and 284 source-code suffixes across 110 languages), guaranteed syntax highlighting for every imported source file, oversized-file splitting, import preview, and three new MCP import tools.

### Added

- `src/zwikilf/formats.py` — unified 424-format catalog in six groups (office 41, ebook 6, text 21, data 62, web 10, code 284); 284 source extensions, 110 languages, 113 LingoFuse-related extensions, 95 Notepad++ languages / 243 suffixes fully covered; special filenames (`Makefile`, `Dockerfile`, `CMakeLists.txt`, `package.json`, `go.mod`, `.env`, `.editorconfig`, …); `@group`/`group` extension filters; content-based V vs Verilog detection.
- `src/zwikilf/highlight.py` — Pygments-first highlight engine (98 native lexers) with a built-in tokenizer fallback so every code fence is highlighted; `highlight_code`, `highlight_capabilities`, `supported_language_matrix`; unified `.code-block.hljs` output with header bar and token colors.
- Import center `/import`: expandable 424-format catalog, format-group cards with select-all/clear/office-only/code-only shortcuts, one-click whole-directory upload (`webkitdirectory`), automatic category detection (`auto`: code → `code`, others → `docs`), live job progress, source table part counts, and a "Convert & highlight preview" card (`POST /api/import/preview`) showing converted Markdown, detected language, engine, character count and warnings.
- Very large text handling: split at ~480K characters into up to 80 numbered parts with re-opened code fences and a `Parts · 分卷` navigation; `doc_sources.parts_json` (with migration for existing databases); `code` default category.
- MCP tools `wiki_import_capabilities`, `wiki_import_docs`, `wiki_import_job` (3 new; 25 tools in total, 15 read-only), with `roots`/`paths`, `groups`/`exts`, auto category and wait time.
- CLI `wiki_cli.py import-docs`: default `category=auto`, 64 MB default per-file limit, `--exts` accepts `.py,.md,@office,@code`.
- New deterministic converters and fallbacks for RTF, ODF/ODS/ODP, OFD, VSDX, FB2, MHTML, EML, legacy OLE Office, iWork, IPYNB, XLSB and source-code fences; MarkItDown restricted to formats where it adds value so source fences are not lost.
- `tests/test_formats_highlight_import.py` — 7 tests for catalog, special filenames, Notepad++/LingoFuse coverage, fallback highlighting, part fence preservation, directory import/idempotency and MCP + bilingual web rendering.
- `docs/screenshots/v09/` — 17 real Edge screenshots (desktop Chinese/English, dark theme, mobile 390×844).

### Changed

- Version 0.9.0 in `src/zwikilf/__init__.py`, `config/service.json` and `installer/build_installer.ps1`.
- Import uploads default to 64 MB per file; directory and folder uploads preserve relative directory structure; `save_uploads` supports nested paths.
- Import center layout: full-width three-column upload/preview/capability row on desktop, six-cell KPI strip, mobile single-column with `min-width: 0` containment for wide tables and code blocks (zero horizontal overflow).
- Installer pip step now includes `Pygments>=2.18` in the embedded Python runtime.
- Windows installer build now normalizes a Python root passed to `-LingoFusePython` to its real `Lib\site-packages\lingofuse` package directory, so packaged LingoFuse services import correctly and package size stays normal.
- Import center English localization completed for all static labels, format group names, dynamic job progress/status strings, upload controls and CLI examples; top search hint is kept unclipped at 1440px in both languages (the legacy absolute-positioned `kbd` rule is reset inside the flex search bar).
- Web UI, i18n, MCP metadata and README/README_en/llms.txt updated for the new import center.

## v0.8.0 — 2026-12-27

Document conversion center, FTS5 knowledge-source upgrade, Ember & Slate Web UI and Search/Chat integration.

### Added

- `src/zwikilf/docimport.py` — `DocConverter` / `scan_documents` / `DocImportManager`: converts DOCX, PDF, PPTX, XLSX/XLSM, HTML, Markdown, TXT/RTF, CSV/TSV, JSON/XML and EPUB into Markdown Wiki pages. Prefers Microsoft MarkItDown (bundled under `app/vendor/markitdown`), with built-in fallbacks. Scans single files, folders, whole drives, server folders and UNC shares with extension/size/count limits and skip-directory protection. Background jobs (`publish` / `review`) expose live progress, dedupe by path + SHA-256, update changed files in place with a new revision, and record sources in `doc_sources` / `import_jobs`.
- `web/templates/import.html` and routes `/import`, `/import/start`, `/import/upload`; APIs `/api/import/docs*`, `/api/import/upload`, `/api/import/preview`, `/api/convert/status`; CLI `wiki_cli.py import-docs`.
- SQLite FTS5 trigram index (`pages_fts`) with triggers and search improvement: exact phrase first, then multi-term coverage filtering for natural-language questions and LIKE fallback. Search responses add `url=/wiki/<slug>`, `source=zWiki-LF`, `mode`; `/api/health` advertises `wiki_role=knowledge_source`.
- Ember & Slate Web UI: new `base.html` shell (left rail, top global search, language/theme switch), knowledge-OS home page with pipeline / source / RAG cards, responsive import center and v0.8 CSS tokens.

### Changed

- Version 0.8.0 in service/config; install guide page mentions document import and ZSearch / Z-AgentChat linkage; demo reset clears the new tables.
- Windows installer/portable bundle include the MarkItDown conversion engine (Python 3.12 cache) and bump the SFX version text to 0.8.0.

## v0.7.0 — 2026-12-27

Bilingual (English + Chinese) modernization of the whole zWiki-LF product: modern Web UI / desktop LCL tools / Tkinter control center, bilingual demo datasets loaded automatically, localized MCP tools, rebuilt Windows installer and portable bundle.

### Added

- `src/zwikilf/demo_data_en.py` — English demo dataset (`Nebula Labs International Team`): 10 pages (`Home`, onboarding, style guide, runbooks, FAQ…), 6 crawler/remote submissions (2 pending, 2 approved creating pages, 2 rejected), dedupe prefix `demo-en:`. Service startup loads **both** Chinese and English demo datasets when no language is pinned; `--demo-lang en|zh-CN` selects one. Upgraded installs trigger the bilingual seed once via `demo_bilingual_loaded` in `install.json`.
- Full Web i18n: `src/zwikilf/i18n.py` template dictionary (439+ keys) and 76 JS message keys; locale resolution `?lang=` → Cookie `zwiki_lang` → `Accept-Language` → `zh-CN`; localized `/`, `/new`, `/edit`, `/console`, `/submit`, `/review`, `/demo`, `/api/demo`, `/llms.txt`, `/feed.xml`, `/manifest.webmanifest`, error pages.
- MCP localization: `EN_TOOL_META` for all 21 tools, `localize_tool_specs`, `WikiMCPCore.tools(lang=None)`, `params.lang` / `_meta.lang` override, English `wiki_search` examples and demo-lang schema enum; `public_info()` advertises `languages: ["en", "zh-CN"]`.
- Web UI v0.7 design system: all 16 templates rewritten, `web/static/wiki.css` v0.7 (indigo tokens, light/dark, responsive mobile bottom save bar, reduced-motion, print), `web/static/wiki.js` rewritten (bilingual 76-key dictionary, `/` search shortcut, bilingual MCP console with tool source badges).
- Desktop tools modernization with paired `.lfm` + `.pas`: shared `demos/pascal/Common/Wiki.UiKit.pas` (language persistence in `%LOCALAPPDATA%\zWiki-LF\desktop_ui.ini`, `--lang=en|zh-CN`, shared palette/button helpers); `_1710_zWiki_Studio`, `_1711_zWiki_Submitter`, `_1712_zWiki_Review` redesigned as light cards with Z brand bar and 中文/EN toggle, keeping `--auto --json --log --shot` automation.
- Control center rewritten (`installer/zwiki_control_center.py`): bilingual `CC_TEXT`, `--lang en|zh-CN`, persisted `control_center_ui.json`, white cards with colored accent bars, four service cards, three-usage-paths panels, language toggle, pretty `%LOCALAPPDATA%` paths, bilingual logs/dialogs; headless twin `zWiki-ctl.exe` unchanged CLI surface.
- Bilingual Windows installer: `zWiki-LF-Setup-0.7.0.exe` SFX prompts/extract/cancel text in English + Chinese; `install.ps1` / `uninstall.ps1` / `build_installer.ps1` saved with UTF-8 BOM for Windows PowerShell 5.1; build pipeline works with a full Python 3.14 + PyInstaller 6.22 + Pillow 13 toolchain.
- `docs/screenshots/v07/` — 18 real screenshots: installer prompt, icon sheet, Web desktop zh/en, Web page/console/editor EN, mobile 390×844 zh/en/editor, control center zh/en, Studio zh/en, Submitter zh/en, Review zh/en (LAN IP redacted as `<LAN-IP>`).

### Changed

- Version bumped to `0.7.0` in `src/zwikilf/__init__.py`, `src/zwikilf/config.py`, `config/service.json`, `wiki_lf_service.py`, installer scripts and manifest.
- `wiki_lf_service.py` / `wiki_cli.py` accept `--lang` and `--demo-lang`.
- `build_installer.ps1` LingoFuse probe now ignores non-path log lines printed on import.
- Web header spacing/search fixes: nav CTA no longer clipped at 1440px, search input padding uses a higher-specificity selector so the icon does not overlap placeholder text, English placeholder shortened to `Search wiki…`.
- `docs/INSTALLER.md`, `README.md`, `README_en.md`, `docs/verification.md` updated for v0.7.0.

### Verified

- `wiki_lf_service.py --selftest` → `SELFTEST OK passed=114/114`.
- `check_web_v07.py` → `SUMMARY fails=0`.
- Real SFX install + in-place upgrade over a running 4/4 stack: installs to `%LOCALAPPDATA%\Programs\zWiki-LF` (v0.7.0), first-run downloads `Qwen3-0.6B-Q8_0.gguf` (639,446,688 bytes) and starts 4/4 services; bilingual demo data present (`/api/demo?lang=en`: `10/10` pages, `6/6` submissions).
- `verify_v070_install.py` on the installed final build → `VERIFY OK passed=28/28`: health v0.7.0, zh/en home/editor/console/submit/review, `/api/demo?lang=en`, `/llms.txt` bilingual defaults, Wiki MCP initialize + 21 tools + English description + zh/en `wiki_search`, Hub `/healthz` + MCP initialize + 21 `mcp__zwiki__*` tools + call, relay `/v1/models` + chat completion, installed Studio/Submitter/Review `--auto --lang=en`, `zWiki-ctl --headless --status --json` 4/4 services.
- Real Edge headless desktop screenshots at 1440×1050; Edge CDP mobile viewport 390×844 `innerWidth=390 scrollWidth=390 overflow=False` for zh/en home and English editor.

## v0.6.0 — 2026-12-26

Windows all-in-one installer and portable bundle: Wiki server + desktop tools + Z-AgentHub MCP + llama.cpp local model + embedded Python/LingoFuse, with a GUI control center and a console CLI twin.

### Added

- `installer/build_installer.ps1` — reproducible Windows build pipeline: icon generation (`installer/icons/generate_icons.py`), `windres` + `lazbuild` for the three LCL tools with icons, Wiki app + embedded Python 3.12 (`Flask` / `markdown-it-py` / `Werkzeug` / `lingofuse`), llama.cpp runtime, Z-AgentHub source snapshot, PyInstaller GUI/CLI control-center builds, 7zS SFX setup EXE and portable ZIP packaging.
- `installer/zwiki_control_center.py` — `zWiki 控制中心.exe` (windowed GUI, Tkinter): four status cards (Wiki / local model / Z-AgentHub / OpenAI relay), start/stop, model download/verify with progress and resume, phone LAN URL copy, MCP config JSON copy, OpenAI sample copy, log panel, open data/log directories, open Studio / Submitter / Review and Web entries.
- `installer/install.ps1`, `install.cmd`, `uninstall.ps1` — per-user installer/upgrader/uninstaller: per-user default `%LOCALAPPDATA%\Programs\zWiki-LF`, UTF-8 BOM for Windows PowerShell 5.1, bundled short-cut icons, HKCU uninstall entry, upgrade stops old services and closes the old control-center window before replacing files, install log at `%TEMP%\zWiki-LF-install.log` with a message box on failure.
- `installer/zwiki_model_dl.py` — resumable `.part` model downloader: ModelScope primary + hf-mirror fallback, expected-size verification, JSON-lines progress.
- `installer/icons/` — 12 icon families (control center, Studio, Submitter, Review, installer, server, web, MCP, llama, CLI, agent hub) as PNG + uncompressed-DIB ICO, plus Web PNG/ICO favicons, 192/512 icons, apple-touch-icon and `manifest.webmanifest`.
- `docs/INSTALLER.md` — Chinese guide covering bundle contents, requirements/ports, first run, three usage paths, CLI, portable mode, layout, FAQ and build instructions.
- `docs/screenshots/v06/` — real captured screenshots: `installer_prompt.png`, `icons_sheet.png`, `control_center.png`, `web_home_installed.png`.

### Changed

- `zWiki 控制中心.exe` is built as a windowed (`--windowed`) PyInstaller executable; a console-subsystem twin `zWiki-ctl.exe` (`--console`) handles headless CLI calls, and the GUI delegates headless calls to it while forwarding stdout/stderr.
- `installer/build_installer.ps1` uses `-mf=off` (pure LZMA2) for the SFX payload to stay compatible with the 7zS stub, and falls back to the Tsinghua PyPI mirror when the default pip source times out.
- `src/zwikilf/__init__.py` and `config/service.json` report version `0.6.0`.

### Fixed

- Control center GUI callbacks referenced unassigned `ui.start_all_bg` / `ui.open_path`, which prevented auto-start after model download and directory buttons from working; now call the local functions directly.
- LCL desktop tools failed to start with `FPImageException: Bitmap with unknown compression (268435456)` when ICO files contained PNG-compressed 256px frames; icons now use standard DIB frames up to 128px.
- `install.ps1` / `uninstall.ps1` now close a running control-center process from the target install directory so upgrades and uninstalls do not fail on locked EXE files.
- `install.cmd` no longer hangs on an invisible `pause` when the SFX installer hits an error; it logs to `%TEMP%\zWiki-LF-install.log` and shows a message box.

### Verified

- `verify_v060_install.py` on the installed final build → `VERIFY OK passed=16/16`: health v0.6.0, demo data, `/`, `/new`, `/console`, `/submit`, `/review`, Wiki MCP initialize + 21 tools + `wiki_search`, Hub `/healthz` + MCP initialize + 21 registered `mcp__zwiki__*` tools + call through Hub, relay `/v1/models` + chat completion.
- Real SFX install, in-place upgrade over a running control center, uninstall with `-Silent -PurgeUserData`; first-run model download completed (639,446,688 bytes) and all four services healthy; `--open-tool studio|submitter|review` opened all three desktop tools.
- `zWiki 控制中心.exe --headless --status --json` and `zWiki-ctl.exe --headless --status --json` both return the same JSON (4/4 services, model ready).

## v0.5.0 — 2026-12-26

Dual-end content editing: a full online editor workbench with mobile support alongside the offline desktop/CLI/LingoFuse editing path, with draft recovery and optimistic-concurrency conflict protection.

### Added

- `web/templates/edit.html` — rewritten as the online editing workbench: title + collapsible page settings, Markdown toolbar (H2, bold, italic, quote, lists, code, code block, link, wikilink, image, table, divider), live preview with status/updated time, character/line/reading-time counters, keyboard shortcuts and an inline help panel.
- `web/templates/conflict.html` — 409 conflict comparison page: current server revision vs. your local version side by side, actions to load latest and keep editing, view diff, or force overwrite.
- `web/templates/page.html` — mobile fixed bottom action bar (`编辑本页 / 历史`) on article pages; `saved=1` clears local drafts for the saved page and for new pages.
- `web/static/wiki.js` — standalone `initWikiEditor` controller: `localStorage` draft auto-save (`zwiki-draft:<slug>` / `zwiki-draft:new`, 700ms debounce), reopen banner with restore/discard, `beforeunload` guard, `pagehide` flush, toolbar selection transforms, debounced preview cache, edit/preview tabs, validation and save state.
- `web/static/wiki.css` — editor workbench, toolbar, preview pane, draft banner, conflict grid and mobile rules: ≤960px tabs switch single-column edit/preview; ≤640px fixed bottom savebar, horizontally scrollable toolbar with 40px+ targets, 16px textarea, compact editor head, single-row scrollable main nav and hidden editor footer.
- `src/zwikilf/service.py` — `save_page(..., base_rev=None)` optimistic concurrency: when `base_rev` differs from `current_rev` and `force` is false, raises `E_CONFLICT`.
- `src/zwikilf/web.py` — `/new` and `/edit/<slug>` pass `base_rev` (0 for new pages); `POST /save` accepts `base_rev` and `force_overwrite`; stale `base_rev` returns HTTP 409 with `conflict.html`; success redirects with `saved=1`.
- `wiki_lf_service.py` — 12 new selftest checks for the v0.5 editor (workbench markers, base_rev save, draft cleanup notice, 409 conflict, force overwrite, create page, duplicate-title conflict, service-layer conflict, missing title 400, preview table).
- Docs updated: `README.md`, `README_en.md`, `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/UI_DESIGN.md`, `docs/API.md`, `docs/WORKFLOW.md`, `docs/verification.md`, `llms.txt`.
- Screenshots: 9 real Edge CDP captures (`web_28`–`web_30`, `web_m12`–`web_m17`) covering desktop light/dark editor, conflict page and mobile edit/preview/settings/draft/conflict/article edit bar.

### Changed

- `config/service.json` version `0.5.0`; subtitle and phone access hints mention online editing on desktop and phone.
- Desktop editor save bar is in normal flow (no longer overlays the editor); on phones it becomes the fixed bottom action bar.
- Article mobile tables scroll horizontally inside the card instead of being clipped.
- Mobile main nav uses a single horizontally scrollable row instead of wrapping to multiple lines.

### Verified

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=114/114` (12 new v0.5 checks).
- Edge CDP real browser checks → `EDITOR UI CHECKS passed=46/46` (toolbar selection + live preview, dark theme, mobile tabs, fixed savebar, draft auto-save/restore/discard, mobile save persistence, stale-save 409 conflict page, force overwrite, mobile new page, zero JS errors, zero horizontal overflow on all 9 screenshots).
- `python -m py_compile` all Python sources, `node --check web/static/wiki.js`, `git diff --check` passed.
- Existing LingoFuse 24 APIs, MCP 21 tools, Pascal client and 1710–1712 demos are unchanged.

### Notes

- Online web editing and offline desktop/CLI/LingoFuse editing share the same SQLite store and revision model; they can be used together or independently.
- Web forms still have no login; keep the service on a trusted LAN or put authenticated reverse proxy in front before exposing publicly.

## v0.4.0 — 2026-12-26

Native MCP on the backend, a browser console and external submission page wired to MCP, and a two-way Z-AgentHub binding.

### Added

- `src/zwikilf/mcp.py` — `WikiMCPCore` exposing 21 tools (13 read-only + 8 write) over JSON-RPC 2.0 / MCP `2025-06-18`: Streamable HTTP `POST /mcp` (Bearer or `X-MCP-Token`, 8 MiB body limit, 401 + `-32001` on auth failure) and `stdio_main()`; supports `initialize`, `notifications/*`, `ping`, `tools/list`, `tools/call`, `resources/list`, `prompts/list` and JSON-RPC batches.
- `wiki_mcp.py` — CLI entry: `--stdio`, `--info`, `--list-tools`, `--config`.
- `src/zwikilf/agenthub_mcp.py` — Hub MCP client (`initialize` / `list_tools` / `call_tool` / `status`) plus `normalize_mcp_tool_result()` that unwraps the Hub's `{"ok":true,"result":"<JSON>"}` envelope and normalizes string errors.
- Configuration: `mcp` (`http_enabled`, `token`, `server_name`, `allow_writes`, `max_body_bytes`) and `agenthub` (`base_url`, `token`, `timeout_s`) settings in `config/service.json`, `config.py` helpers and `ZWIKI_LF_SKIP_LOCAL=1` to skip the local override file in isolated runs.
- Web routes: `GET/POST /submit`, `/console`, `GET /api/mcp/status`, `GET /api/mcp/tools`, `POST /api/mcp/local-call`, `GET /api/agenthub/status`, `GET /api/agenthub/tools`, `POST /api/agenthub/call`; `service.info()/health()` now include `mcp` and `agenthub` blocks; protected-page writes from source `mcp` are tracked.
- Templates `console.html` (MCP tool panel with Hub/local switch, filter, schema, JSON args, call, duration, copy and error state) and `submit.html` (structured external submission with live preview and MCP examples); base navigation adds 维护台 and 外部提交.
- Full UI refresh in `web/static/wiki.css` and `wiki.js`: three-layer semantic tokens, light/dark themes, focus-visible rings, disabled/loading states, mobile rules (wrapping nav, 64px spacing, 300px body editor, scroll list only) and confirmation dialogs.
- `integrations/z-agenthub/z_agenthub.zwiki.json` + `README.md` — Hub config registering zWiki as an external MCP server (`risk=write`, `timeout_s=30`) and binding instructions.
- `scripts/test_mcp_agenthub.py` — real two-process e2e (zWiki + Z-AgentHub, isolated ports/data, 35 checks).
- Docs: `docs/MCP_API.md`, `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/UI_DESIGN.md`, `docs/verification.md`; updates to `README.md`, `README_en.md`, `docs/API.md`, `docs/BUILD_AND_RUN.md`, `docs/WORKFLOW.md`, `llms.txt`.
- Screenshots: 11 real Edge CDP captures (`web_19`–`web_23`, `web_25`–`web_27`, `web_m09`–`web_m11`).

### Changed

- `config/service.json` version `0.4.0`; home page now shows an "MCP 与 Z-AgentHub" card; footer and dynamic `/llms.txt` describe the MCP endpoint.
- Front-end console defaults to Z-AgentHub source when configured and sorts `mcp__zwiki__*` tools first; selecting a tool scrolls only the list container.

### Verified

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=102/102` (48 new checks).
- `python scripts/test_mcp_agenthub.py --workdir <tmp> --agenthub-dir <Z-AgentHub>` → `MCP AGENTHUB E2E OK passed=35/35`; Hub tool count 21 → 42 with 21 `mcp__zwiki__*`.
- `python tests/lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21`.
- Screenshots: all 11 `overflow=False` at 1440px desktop and 390×844 @2x phone; review findings fixed (submit textarea height, Hub tool ordering, mobile scroll anchor, mobile nav wrapping, howto list layout).

### Notes

- Existing LingoFuse / HTTP APIs and Pascal clients (1710–1712) are unchanged.
- Start zWiki-LF before Z-AgentHub: the Hub registers external MCP servers only at startup and does not retry.
- Web forms and MCP default to open local mode; set `mcp.token` / `submit_token` / `admin_token` or restrict the network before exposing beyond a trusted LAN.

## v0.3.0 — 2026-12-26

Optional cooperation with the Z-AgentHub RAG / Weaver subsystem; both services still run fully standalone.

### Added

- `src/zwikilf/ragbridge.py` — zero-dependency (stdlib `urllib`) client for the Z-AgentHub HTTP API: `status()` (Weaver/RAG counters), `sync()` (Weaver Wiki → RAG incremental/full sync), `search()`, `ask()`, `ingest_text()`, and `push_page()` which renders a Wiki page with the same `source=wiki:<slug>`, metadata block and tag list as Z-AgentHub Weaver so the same page never duplicates in RAG.
- `config.py` — `DEFAULT_RAG` + `rag_settings()` (`base_url`, `token` with `env:NAME` resolution, `timeout_s`, `auto_push`, `wiki_url`, `category`); 4 new LingoFuse API constants (`wiki.rag_status`, `wiki.rag_sync`, `wiki.rag_search`, `wiki.rag_ask`) — total 20 → 24.
- `service.py` — cached `rag_status()` (5 s TTL, 2 s probe cap), `rag_sync()` / `rag_search()` / `rag_ask()` with protocol error mapping, `rag` block in `wiki.info`, `rag_configured` in `wiki.health`, and best-effort `_auto_push_rag()` after page create/update when `rag.auto_push` is true (2 s cap, failures logged as `rag_push` activity and attached as `rag:{pushed:false,error}` without failing the write).
- `lfbridge.py` — handlers/routes for the 4 new APIs; `wiki.rag_sync` requires `admin_token`.
- `web.py` + templates — `GET /api/rag` (optional `probe`/`force`), `POST /api/rag/sync` (`admin_token`), `POST /api/rag/search`, `POST /api/rag/ask`; home page 「Z-AgentHub RAG 协同」 card (独立运行 / 已连接 / 未连接 · Wiki 仍可独立运行, RAG document/chunk counters, embedding mode, auto-push state); footer and dynamic `/llms.txt` updated; activity kind `rag_push`.
- `wiki_cli.py rag status|sync|search|ask` (`--slug`, `--full`, `--category`, `--top-k`); `config/service.json` bumps to 0.3.0 with empty `rag` block (standalone default).
- `scripts/demo_rag_cooperation.py` — 10-point joint HTTP loop between a running zWiki-LF and Z-AgentHub Hub (health, Weaver connection, sync, RAG search for `wiki:` docs, RAG → Wiki review submission, queue check, cleanup, Wiki → RAG status/search/push).
- `docs/INTEGRATION_RAG.md` + updates to `docs/API.md`, `docs/WORKFLOW.md`, `docs/BUILD_AND_RUN.md`, `README.md`, `README_en.md`, `llms.txt`.
- Tests: `--selftest` 36 → 54 checks, including a local mock Z-AgentHub Hub covering standalone status, connected status parsing, sync payload/auth, search, ask, single-page push, auto push, offline isolation, 401 → `FORBIDDEN` mapping, upstream 500 → `INTERNAL`, `/api/rag*` status/sync forbidden/sync/search/ask/empty-query, web card, and standalone default; `tests/lf_client_smoke.py` 19 → 21 checks (`wiki.rag_status` standalone, unconfigured `wiki.rag_search`).
- Screenshots: 6 real Edge CDP captures for v0.3 (`web_14`–`web_18`, `web_m08`) covering connected light/dark home, RAG write-back review queue/detail, standalone card and phone layout.

### Verified

- Real two-service run on 2026-12-26 (zWiki-LF on 8790, Z-AgentHub Hub on 19200, isolated configs): `scripts/demo_rag_cooperation.py` → `RAG COOPERATION DEMO OK passed=10/10`. After clearing RAG, Weaver full sync `total=13 ingested=13 unchanged=0 failed=0`; RAG search hit `wiki:新员工入职指南`; Weaver wrote a Chinese document back to the review queue (cleaned up after check); Wiki reported `docs=13 chunks=63 auto_push=true`; Wiki pushed one page (`doc_id=doc_8b2c8ddf2165`).
- With `auto_push=true`, a `--demo-reset` start pushed all 13 pages automatically (13 docs / 63 chunks) and a following Weaver sync reported `unchanged=13`, proving same-source dedupe.
- Real LingoFuse endpoint check: `wiki.rag_status` connected; `wiki.rag_sync` without admin token → `FORBIDDEN`; with token single-page push (`slug=首页`) → `mode=page`, `doc_id=doc_2ae1ec326b83`, `status=unchanged`; `wiki.rag_search` → 3 hits. `wiki.rag_ask` returned a structured `INTERNAL` error while no Q&A model backend was running (ask path passes against the mock Hub).
- Fixed during joint testing: generic upstream 5xx mapping referenced an unimported `E_INTERNAL` constant; fixed and covered by a new selftest check.

### Notes

- Existing HTTP/LingoFuse/Pascal interfaces are unchanged; Pascal clients and 1710–1712 demos need no changes.
- With `rag.base_url` empty the Wiki performs no outbound RAG calls; with RAG offline the Wiki remains fully usable.
- `rag.token` should come from `config/service.local.json` or `env:Z_AGENTHUB_TOKEN`; never commit real tokens.
- Joint test was run against Z-AgentHub's current RAG / Weaver endpoints; `wiki.rag_ask` needs Z-AgentHub's Q&A model backend to be running.

## v0.2.0 — 2026-12-26

Chinese demo dataset, one-click demo actions, and phone/server support.

### Added

- Built-in Chinese demo dataset `src/zwikilf/demo_data.py` (fictional team "星云科技团队知识库"): 11 pages (4 with edit history, 16 demo revisions) and 6 external submissions (2 pending, 2 approved that auto-create the pages 《SQLite WAL 模式实践笔记》 and 《开源 Wiki 选型对比（外部回传）》, 2 rejected). Loaded state: 13 pages, 18 revisions, 2 pending.
- Demo actions in `WikiService.load_demo(reset=False|True)` and `demo_status()`: append mode ("加入演示数据", idempotent, keeps existing pages) and reset mode ("使用演示数据", wipes and loads only demo content).
- Home page 「演示数据」 card with status badge, "加入演示数据" / "使用演示数据（重置）" buttons, CLI hints and the phone access URL; `POST /demo` form route with `?demo=` notice.
- HTTP `GET/POST /api/demo`; LingoFuse API `wiki.demo` (`status` / `load` / `reset`) — now 20 APIs, exposed from `lfbridge.py`; `wiki.info` carries `demo`, `wiki.health` carries `demo_mode`.
- CLI `wiki_cli.py demo status|load|reset`; service flags `--demo` and `--demo-reset`; config key `demo_on_start`.
- Phone/server mode: default `host` changed to `0.0.0.0`, startup log prints local + LAN URLs, `config.lan_ipv4_list()` / `lan_urls()` helpers.
- Responsive phone layout (`max-width: 640px`): scrollable top nav, full-width search, touch-sized buttons, stacked forms, horizontally scrollable tables / code blocks / diffs, 16px inputs, compact review actions; PWA manifest `/manifest.webmanifest` and SVG icon `/static/icon.svg`; theme/color meta tags.
- Tests: `--selftest` extended from 20 to 36 checks (demo data, API, web card, manifest); `tests/lf_client_smoke.py` extended from 17 to 19 checks (`wiki.demo` status + load).
- Screenshots refreshed for the v0.2 demo data (13 desktop) and 7 phone screenshots captured via Edge CDP emulation at 390×844 @2x; README / README_en / docs updated.

### Fixed

- Top-bar "新建页面" button text contrast (nav link color no longer overrides the primary button) and dark-mode primary button text color.
- Mobile review queue forms now stack cleanly (inline `display:inline` overrides removed).

### Notes

- `host` = `0.0.0.0` makes the web UI reachable from the LAN; HTML forms have no login, so use only on a trusted network or configure tokens / a reverse proxy.
- Pascal client library and demos unchanged; protocol backward compatible.

## v0.1.0 — 2026-12-26

First public release of zWiki-LF (Wiki information system over LingoFuse).

### Added

- Python service `wiki_lf_service.py` (LingoFuse App `Wiki`, endpoint `ipc:wiki`) with 19 APIs: `wiki.info`, `wiki.health`, `wiki.ping`, `wiki.bye`, `wiki.shutdown`, `wiki.get`, `wiki.list`, `wiki.search`, `wiki.put`, `wiki.delete`, `wiki.submit`, `wiki.ingest`, `wiki.submissions`, `wiki.submission`, `wiki.review`, `wiki.history`, `wiki.diff`, `wiki.stats`, `wiki.recent`.
- SQLite store with `pages`, `revisions`, `submissions` and `activity` tables; append-only revisions, unified diff, revert-as-new-revision, page protection, LIKE search, dedupe by `dedupe_key` / URL.
- Flask web UI with 12 templates and live Markdown preview: home, page view, editor, history, diff, search, review queue, review detail, recent changes, RSS, sitemap, `llms.txt`, `robots.txt`; light and dark themes.
- HTTP JSON API: `/api/health`, `/api/stats`, `/api/pages`, `/api/page/<slug>`, `/api/search`, `/api/preview`, `/api/submit`, `/api/submissions`, `/api/review`, `/api/export`, `/api/import`.
- `wiki_cli.py` command line tool covering serving, pages, submissions, review, history, diff, stats, export and import.
- Pascal client library (`clients/pascal/`): `Wiki.Types`, `Wiki.Json`, `Wiki.Protocol`, `Wiki.Client`, `Wiki.Facade`, `Wiki.Service.Manager`, `WikiDemo.Kit` plus unmodified LingoFuse bindings.
- Three Lazarus/FCL demos in `demos/pascal/`: 1710 zWiki Studio (browse / search / edit / save revision), 1711 zWiki Submitter (external submission desk), 1712 zWiki Review (review workbench), with `build_demo.ps1` and PNG screenshots.
- Docs: `README.md`, `README_en.md`, `docs/API.md`, `docs/PASCAL_CLIENT.md`, `docs/BUILD_AND_RUN.md`, `docs/WORKFLOW.md`, `llms.txt`, `THIRD_PARTY_NOTICES.md`, `LICENSES/`, `source-data/README.md`.
- 11 web UI screenshots (light / dark) under `screenshots/web/`.
- `tests/lf_client_smoke.py` (17 checks) and `--selftest` (20 checks).

### Known limitations

- `allow_direct_put` in `config/service.json` is reserved and not evaluated in 0.1.0; direct `wiki.put` is governed by `admin_token` only.
- Web UI has no user login; token checks (`submit_token`, `admin_token`) apply to the HTTP JSON API and LingoFuse write APIs, while HTML form routes rely on the local-only bind (`127.0.0.1`).
- Search is SQL LIKE based (case-insensitive for ASCII), not full-text ranked.
- The web UI was verified on Windows x64; the Python core is portable but other platforms are untested.