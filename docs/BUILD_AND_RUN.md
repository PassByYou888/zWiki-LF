# Build and Run zWiki-LF

zWiki-LF has two runnable halves that share one SQLite database:

- the **Python service** (`wiki_lf_service.py`) — hosts the wiki core, the LingoFuse endpoint `ipc:wiki` and the local Flask web UI on `http://127.0.0.1:8790/`;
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
- `version` — service version (`0.1.0`).
- `host`, `port` — Flask bind address (`127.0.0.1`, `8790`).
- `web_title`, `web_subtitle` — site title shown by every page.
- `submit_token`, `admin_token` — optional shared secrets for `/api/submit` and admin APIs; empty means open (local single-user default).
- `allow_direct_put` — reserved key kept in `service.json` for forward compatibility; version 0.1.0 does not branch on it (direct `wiki.put` is governed by `admin_token` only).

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
- `--info`, `--health` — print service info / health and exit.
- `--selftest` — offline self test of the core and web app (should print `SELFTEST OK passed=20/20`).

Verification:

```powershell
Invoke-WebRequest http://127.0.0.1:8790/api/health -UseBasicParsing
# {"ok":true,"data":{"status":"ok","db_ok":true,"pages":5,"revisions":...,"pending":...}}

python wiki_lf_service.py --selftest
python tests\lf_client_smoke.py ipc:wiki
# SMOKE PASS passed=17/17

powershell -ExecutionPolicy Bypass -File scripts\stop_service.ps1
```

On first start with an empty database the service seeds five small pages: `首页`, `使用指南`, `外部提交流`, `LingoFuse 提交流指南`, `zCrawl-LF 爬虫回传示例` (plus one pending sample submission from zCrawl-LF), so the UI and the review flow are usable immediately.

## 4. Web UI walkthrough

- Home `http://127.0.0.1:8790/` — page directory grouped by category, recent changes, pending submissions counter.
- Click a page title → rendered Markdown (tables, fenced code, `[[wikilinks]]`), tags, revision history list, backlinks, buttons: 编辑 / 历史 / 对比 / 保护 / 删除 / 回退.
- `编辑` → left textarea + right live preview (`/api/preview`), fields for summary, author, tags, category; saving calls the same core as `wiki.put` and creates a new revision.
- `待审核` → queue with counts; open a submission to see metadata, raw Markdown and rendered preview; approve merges into a new or existing page, reject just closes the row.
- `最近更改` → activity stream; `搜索` → LIKE search with highlighted matches.
- Theme: the header toggle switches light/dark and stores the choice in `localStorage`; `?theme=dark` / `?theme=light` forces a theme for screenshots.

## 5. Pascal client and demos

Requirements: FPC 3.2.2 + Lazarus (LCL), a directory with the Z core units (`Z.Core.pas` etc.), and the four LingoFuse DLLs in `deploy\`.

```powershell
# from the repository root
powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
```

The script copies `clients\pascal\Wiki*.pas` + `WikiDemo.Kit.pas` + LingoFuse bindings into `demos\pascal\Common\`, copies DLLs from `deploy\` into `demos\pascal\Binary\`, then runs `lazbuild` on the three projects and prints `BUILD_OK`. See `demos\pascal\README.md` for the exact `--auto` command lines and `demos\pascal\LEDGER.md` for recorded results.

## 6. Repository layout

- `wiki_lf_service.py` — service entry (LingoFuse App `Wiki` + optional web UI).
- `wiki_cli.py` — command line client for the core: `list`, `get`, `search`, `put`, `submit`, `ingest`, `submissions`, `review`, `history`, `diff`, `stats`, `recent`, `export`, `import`, `serve`.
- `src/zwikilf/` — `config.py`, `proto.py`, `store.py` (SQLite schema), `markdown_view.py` (markdown-it-py + wikilinks), `service.py` (business logic), `lfbridge.py` (LingoFuse exposure), `web.py` (Flask app), `__init__.py`.
- `web/` — `templates/*.html` (12 Jinja templates including `base`, `404`, `error`) and `static/wiki.css`, `static/wiki.js`.
- `clients/pascal/` — Pascal client library (see `docs/PASCAL_CLIENT.md`).
- `demos/pascal/` — three LCL demos (1710 Studio, 1711 Submitter, 1712 Review), build script, screenshots, README and LEDGER.
- `tests/lf_client_smoke.py` — 17-check LingoFuse smoke test.
- `scripts/` — `start_service.ps1`, `stop_service.ps1`.
- `docs/` — `API.md`, `PASCAL_CLIENT.md`, `BUILD_AND_RUN.md`, `WORKFLOW.md`.
- `screenshots/web/` — eleven Web UI screenshots (light and dark theme).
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
```

`wiki_cli.py` works directly against the SQLite store (no running service needed); the service, the web UI, the HTTP API and the LingoFuse endpoint operate on the same database file, so CLI writes are visible in the browser immediately.