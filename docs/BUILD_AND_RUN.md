# Build and Run zWiki-LF

zWiki-LF has two runnable halves that share one SQLite database:

- the **Python service** (`wiki_lf_service.py`) — hosts the wiki core, the LingoFuse endpoint `ipc:wiki` and the Flask web UI on `http://0.0.0.0:8790/` (local browser: `http://127.0.0.1:8790/`, phone on the same Wi-Fi: `http://<LAN-IP>:8790/`);
- the **Pascal clients / demos** (`clients/pascal/`, `demos/pascal/`) — talk to the service over LingoFuse.

## 1. Python environment

Requirements: Python 3.11–3.14 (verified on Python 3.14, Windows x64).

```powershell
python -m pip install -r requirements\runtime.txt
```

`requirements/runtime.txt` installs Flask (BSD-3-Clause), Werkzeug and markdown-it-py (MIT). The `lingofuse` Python binding (MIT) comes from a local LingoFuse distribution and is needed only for the IPC half; `--web-only` works without it.

The LingoFuse native runtime (`LingoFuse64.dll`, `z_ipc_64.dll`, `mimalloc64.dll`, `mimalloc-redirect.dll`) must be copied into `deploy\` before the service can expose `ipc:wiki`. Those DLLs are not committed (`.gitignore` excludes `deploy/*.dll`).

## 2. Configuration

`config/service.json` (committed defaults):

- `app` — LingoFuse application name (`Wiki`).
- `endpoint` — LingoFuse endpoint (`ipc:wiki`).
- `version` — service version (`0.3.0`).
- `host`, `port` — Flask bind address (`0.0.0.0`, `8790`). `0.0.0.0` listens on every IPv4 interface so phones on the same LAN can browse and search; set `127.0.0.1` to keep it local-only.
- `web_title`, `web_subtitle` — site title shown by every page.
- `submit_token`, `admin_token` — optional shared secrets for `/api/submit` and admin APIs (`wiki.put`, `wiki.delete`, `wiki.review`, `wiki.demo load|reset`, `/api/demo`, `/api/review`, `/api/export`, `/api/import`); empty means open (local single-user default).
- `allow_direct_put` — reserved key kept in `service.json` for forward compatibility; direct `wiki.put` is governed by `admin_token` only.
- `demo_on_start` — `""` (off), `"append"` (add demo data on start, keep existing pages) or `"reset"` (replace all content with the demo dataset on start).
- `rag` — optional Z-AgentHub RAG collaboration: `base_url` (empty = standalone), `token` (Bearer token or `env:NAME`), `timeout_s` (default 8), `auto_push` (default false), `wiki_url` (optional link base written into RAG page metadata), `category` (default `z-agenthub`). See `docs/INTEGRATION_RAG.md`.
- `mcp` — native MCP server (v0.4): `http_enabled` (default true, mounts `POST /mcp`), `token` (empty = open local mode; supports `env:NAME`; checked as `Authorization: Bearer` or `X-MCP-Token`), `server_name` (default `zwiki-lf-mcp`), `allow_writes` (default true; false returns `FORBIDDEN` for write tools), `max_body_bytes` (default 8388608).
- `agenthub` — optional Z-AgentHub MCP binding: `base_url` (empty = not connected; if empty and `rag.base_url` is set, it reuses the RAG address), `token`, `timeout_s` (default 8). The browser console proxies through the server and never receives the token.

Environment note: `ZWIKI_LF_SKIP_LOCAL=1` skips `config/service.local.json` (used by tests and screenshot runs so an explicit config file stays isolated).

`config/service.local.json` (ignored by Git) overrides any of the above on one machine, typically `data_dir` and `log_dir`. When absent, data goes to `data\wiki.db` and logs to `logs\` inside the repository.

## 3. Start, check and stop

```powershell
# one-shot start in background (writes logs\service.pid, service_out.log, service_err.log)
powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1

# or run in the foreground
python wiki_lf_service.py
```

Command line switches of `wiki_lf_service.py`:

- `--config <path>` — alternate service.json.
- `--endpoint <name>`, `--host <addr>`, `--port <n>` — override endpoint / web bind.
- `--web-only` — Flask UI only, no LingoFuse binding.
- `--no-web` — LingoFuse only, no HTTP server.
- `--demo` — add the built-in Chinese demo data on start (keeps existing pages/submissions, only adds what is missing).
- `--demo-reset` — replace the wiki content with the built-in Chinese demo data on start (wipes current pages, revisions and submissions).
- `--info`, `--health` — print service info / health and exit.
- `--selftest` — offline self test of the core, web app, RAG bridge and MCP core (102 checks; should print `SELFTEST OK passed=102/102`).
- `wiki_mcp.py` — MCP entry: `--stdio` (newline-delimited JSON-RPC 2.0), `--info`, `--list-tools`, `--config <path>`, `--server-name <name>`.

Verification:

```powershell
Invoke-WebRequest http://127.0.0.1:8790/api/health -UseBasicParsing
# {"ok":true,"data":{"status":"ok","db_ok":true,"pages":13,"revisions":18,"pending":2,"demo_mode":"demo",...}}

python wiki_lf_service.py --selftest
# SELFTEST OK passed=54/54
python tests\lf_client_smoke.py ipc:wiki
# SMOKE PASS passed=21/21

powershell -ExecutionPolicy Bypass -File scripts\stop_service.ps1
```

On first start with an empty database and no demo flag the service seeds three small pages (`首页`, `使用指南`, `外部提交流`), so the UI and the review flow are usable immediately.

### See the demo in one click

```powershell
# option A: start with the demo dataset loaded (13 pages / 18 revisions / 2 pending / 2 approved / 2 rejected)
python wiki_lf_service.py --demo-reset

# option B: start anywhere, then use the home-page 「演示数据」 card:
#   「加入演示数据」    -> POST /demo action=append   (keep current content, add missing demo data; idempotent)
#   「使用演示数据（重置）」 -> POST /demo action=reset  (wipe and load only the demo dataset)

# CLI equivalents
python wiki_cli.py demo status
python wiki_cli.py demo load      # append
python wiki_cli.py demo reset     # reset to demo data only

# HTTP / LingoFuse equivalents
# GET  http://127.0.0.1:8790/api/demo
# POST http://127.0.0.1:8790/api/demo  {"action":"load"|"reset"}
# wiki.demo {"action":"status"|"load"|"reset"}
```

### RAG cooperation check (optional)

1. Keep zWiki-LF running on `http://127.0.0.1:8790` (see above).
2. Start Z-AgentHub HTTP with `rag.enabled` and `rag.weaver.wiki_base_url=http://127.0.0.1:8790` (see `docs/INTEGRATION_RAG.md`), e.g. on `http://127.0.0.1:19200`.
3. In `config/service.local.json` set `rag.base_url` and `rag.token` (or `rag.token: "env:Z_AGENTHUB_TOKEN"`), restart zWiki-LF; the home page 「Z-AgentHub RAG 协同」 card should show 「已连接」.
4. Run the joint loop:
   ```powershell
   python scripts\demo_rag_cooperation.py --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 --hub-token <operator-token>
   ```
   Expected last line: `RAG COOPERATION DEMO OK passed=10/10`.
   Without a configured RAG, leave `rag.base_url` empty: the Wiki works standalone and shows 「独立运行」.

### MCP and Z-AgentHub binding check (v0.4)

1. Start zWiki-LF (web + MCP) on `http://127.0.0.1:8790` with demo data: `python wiki_lf_service.py --demo-reset`.
2. Open `http://127.0.0.1:8790/console` — the local MCP card shows 21 tools (HTTP + stdio); open `http://127.0.0.1:8790/submit` for the structured external submission page.
3. Start Z-AgentHub **after** zWiki is ready, using `integrations/z-agenthub/z_agenthub.zwiki.json` (example port `19261`, token `zah-demo-token`). The Hub registers external MCP only at startup and does not retry; restart the Hub if zWiki was started later.
4. Check `GET /api/health` / `GET /api/mcp/status?force=1`: expected `hub.connected=true`, `hub.tool_count=42`, `wiki_tools=21`.
5. To make `/console` default to Hub tools, put `agenthub.base_url` and `agenthub.token` in `config/service.local.json` (or set `agenthub` in your config file).
6. One-command real two-process check:
   ```powershell
   python scripts\test_mcp_agenthub.py --workdir <tmp-dir> --agenthub-dir <path-to-Z-AgentHub>
   ```
   Expected last line: `MCP AGENTHUB E2E OK passed=35/35`.

### Phone access (same Wi-Fi)

1. Start the service; the log prints `local: http://127.0.0.1:8790/` and `phone / LAN access: http://<LAN-IP>:8790/`.
2. Connect the phone to the same Wi-Fi and open that LAN URL in the mobile browser: browse pages, use the search box, read history/diff, open the review queue. The layout switches below 640px (scrollable nav, full-width search, 40px+ buttons, scrollable tables/code).
3. If the phone cannot connect, allow TCP 8790 in the Windows firewall (tested here with firewall profiles off).
4. `manifest.webmanifest` + `/static/icon.svg` allow “Add to Home Screen”. There is no login on HTML forms — use only on a trusted LAN or put an authenticating reverse proxy in front.

## 4. Web UI walkthrough

- Home `http://127.0.0.1:8790/` — header navigation, stats, the 「演示数据」 card (status, 加入演示数据 / 使用演示数据（重置）, phone access URL), the 「Z-AgentHub RAG 协同」 card (standalone / connected / unavailable), page directory grouped by category, recent changes, pending submissions.
- Click a page title → rendered Markdown (tables, fenced code, `[[wikilinks]]`), tags, revision history list, backlinks, buttons: 编辑 / 历史 / 对比 / 保护 / 删除 / 回退.
- `编辑` → left textarea + right live preview (`/api/preview`), fields for summary, author, tags, category; saving calls the same core as `wiki.put` and creates a new revision.
- `待审核` → queue with counts; open a submission to see metadata, raw Markdown and rendered preview; approve merges into a new or existing page, reject just closes the row.
- `最近更改` → activity stream; `搜索` → LIKE search with highlighted matches.
- Theme: the header toggle switches light/dark and stores the choice in `localStorage`; `?theme=dark` / `?theme=light` forces a theme for screenshots.
- Mobile: open the LAN URL from a phone (or narrow a desktop browser below 640px); the same pages, search, review and diff flows work with touch-sized controls.

## 5. Pascal client and demos

Requirements: FPC 3.2.2 + Lazarus (LCL), a directory with the Z core units (`Z.Core.pas` etc.), and the four LingoFuse DLLs in `deploy\`.

```powershell
# from the repository root
powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
```

The script copies `clients\pascal\Wiki*.pas` + `WikiDemo.Kit.pas` + LingoFuse bindings into `demos\pascal\Common\`, copies DLLs from `deploy\` into `demos\pascal\Binary\`, then runs `lazbuild` on the three projects and prints `BUILD_OK`. See `demos\pascal\README.md` for the exact `--auto` command lines and `demos\pascal\LEDGER.md` for recorded results.

## 6. Repository layout

- `wiki_lf_service.py` — service entry (LingoFuse App `Wiki` + optional web UI).
- `wiki_cli.py` — command line client for the core: `list`, `get`, `search`, `put`, `submit`, `ingest`, `submissions`, `review`, `history`, `diff`, `stats`, `recent`, `export`, `import`, `serve`, `demo`, `rag`.
- `src/zwikilf/` — `config.py` (incl. LAN address detection, `mcp`, `agenthub` and `rag` settings), `proto.py`, `store.py` (SQLite schema), `markdown_view.py` (markdown-it-py + wikilinks), `demo_data.py` (built-in Chinese demo data), `ragbridge.py` (optional Z-AgentHub RAG/Weaver client), `mcp.py` (native MCP core, 21 tools, HTTP + stdio), `agenthub_mcp.py` (Z-AgentHub MCP client + result normalization), `service.py` (business logic + demo loader + RAG hooks), `lfbridge.py` (LingoFuse exposure, 24 APIs), `web.py` (Flask app + `/mcp` + `/api/mcp/*` + `/api/agenthub/*` + `/api/demo` + `/api/rag*` + manifest), `__init__.py`.
- `wiki_mcp.py` — MCP stdio / `--info` / `--list-tools` entry.
- `web/` — `templates/*.html` (14 Jinja templates including `console`, `submit`, `base`, `404`, `error`) and `static/wiki.css` (v0.4 token system + phone rules), `static/wiki.js`, `static/icon.svg`.
- `clients/pascal/` — Pascal client library (see `docs/PASCAL_CLIENT.md`).
- `demos/pascal/` — three LCL demos (1710 Studio, 1711 Submitter, 1712 Review), build script, screenshots, README and LEDGER.
- `tests/lf_client_smoke.py` — 21-check LingoFuse smoke test.
- `scripts/` — `start_service.ps1`, `stop_service.ps1`, `demo_rag_cooperation.py` (joint HTTP loop demo), `test_mcp_agenthub.py` (35-check real zWiki + Z-AgentHub e2e).
- `integrations/z-agenthub/` — Hub config example and binding notes.
- `docs/` — `API.md`, `PASCAL_CLIENT.md`, `BUILD_AND_RUN.md`, `WORKFLOW.md`, `INTEGRATION_RAG.md`, `MCP_API.md`, `PRODUCT.md`, `DESIGN.md`, `UI_DESIGN.md`, `verification.md`.
- `screenshots/web/` — 46 real Web UI screenshots (v0.2 20, v0.3 6, v0.4 11, v0.5 9).
- `config/`, `requirements/`, `deploy/` (local DLLs, ignored), `LICENSES/`, `THIRD_PARTY_NOTICES.md`, `LICENSE`, `llms.txt`.

## 7. Minimal end-to-end check from the CLI

```powershell
python wiki_cli.py stats
python wiki_cli.py list
python wiki_cli.py submit "外部条目示例" --file <markdown-file> --source zCrawl-LF --url https://example.org/a
python wiki_cli.py submissions --status pending
python wiki_cli.py review <id> approve --reviewer reviewer --note "ok"
python wiki_cli.py history <slug>
python wiki_cli.py diff <slug>
python wiki_cli.py demo status
python wiki_cli.py rag status
```

`wiki_cli.py` works directly against the SQLite store (no running service needed); the service, the web UI, the HTTP API and the LingoFuse endpoint operate on the same database file, so CLI writes are visible in the browser immediately.