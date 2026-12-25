# zWiki-LF

**A local wiki information system for the Z-series and the Pascal ecosystem: edit pages in the browser and get a diffable revision on every save; external tool streams (crawlers, remote scripts, other LingoFuse services, Pascal clients) submit items over LingoFuse into a review queue where a human approves or rejects them.**

zWiki-LF is a standalone repository in the z series. The server is a long-running Python process (App `Wiki`, endpoint `ipc:wiki`) that embeds a local Flask web UI (default `http://127.0.0.1:8790/`) and an SQLite store, and exposes 19 LingoFuse APIs plus a set of HTTP JSON APIs: `wiki.info`, `wiki.health`, `wiki.ping`, `wiki.bye`, `wiki.shutdown`, `wiki.get`, `wiki.list`, `wiki.search`, `wiki.put`, `wiki.delete`, `wiki.submit`, `wiki.ingest`, `wiki.submissions`, `wiki.submission`, `wiki.review`, `wiki.history`, `wiki.diff`, `wiki.stats`, `wiki.recent`.

The content editing system has three layers: **pages** (title, slug, Markdown body, summary, category, tags, protection flag), **revisions** (every save appends `rN`; history list, unified diff between any two revisions, revert as a new revision) and the **review queue** (external submissions enter as `pending`; approval creates a page or appends/replaces into an existing page per `attach_mode`; rejection only closes the row). Every write is recorded in the activity stream, visible on the web "recent changes" page, through `wiki.recent` and in the Pascal review workbench.

The protocol is language-neutral: the server returns a uniform JSON envelope; the Pascal client consists of 7 `Wiki.*.pas` units and ships with 3 real Lazarus/LCL GUI demos: 1710 desktop studio, 1711 external submission desk and 1712 review workbench. Adding C++, Go, Rust, C# and other languages later only requires implementing the same JSON envelope.

## Verification results for this version

All numbers below come from real runs on a single Windows x64 machine on 2026-12-26:

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=20/20`, covering seed pages, submit, dedupe, approve-to-page, edit revision, history, diff, search, batch ingest, revert, delete and web routes (including `/feed.xml` and `/llms.txt`).
- `python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=17/17` over the real `ipc:wiki` endpoint: info, health, ping, get, list, search, put, history, diff, submit, submissions, submission, review, ingest, stats, recent, delete.
- 11 real web UI screenshots (light and dark) were captured from the running local service: home, page, edit preview, review queue, review detail, history, diff, search, recent changes.
- Pascal demo 1710 `--auto`: `pages total=6` → opened `首页` r4 → `saved: updated 首页 r5` → `DEMO_OK`, screenshot `True 1136x799`.
- Pascal demo 1711 `--auto`: `submission #8 pending from zCrawl-LF` → `DEMO_OK`, screenshot `True 1056x819`.
- Pascal demo 1712 `--auto --id=8 --action=approve`: `submission #8 approved -> 爬虫回传lingofuse-外部提交流实践-034054 r1`, `DEMO_OK`; `--id=4 --action=none` captured the pending detail screenshot `True 1096x799`.
- FPC 3.2.2 + Lazarus `lazbuild` built projects 1710 / 1711 / 1712; `build_demo.ps1` printed `BUILD_OK`; each exe is about 2.9 MB.
- `python -m compileall src wiki_lf_service.py wiki_cli.py` passed.

## Requirements

- Windows x64 (web UI, LingoFuse service and Pascal client were verified there; the Python core is standard library + Flask and portable).
- Python 3.11–3.14, `pip install -r requirements\runtime.txt` (Flask, Werkzeug, markdown-it-py); verified on Python 3.14.
- LingoFuse runtime: the `lingofuse` Python package (installed locally; not needed for `--web-only`); on the native side four DLLs (`LingoFuse64.dll`, `z_ipc_64.dll`, `mimalloc64.dll`, `mimalloc-redirect.dll`) go into `deploy\` and are never committed.
- Pascal builds need Lazarus 2.x (FPC 3.2.2) and the Z core units (`Z.Core` etc., copied from the local core library into `demos\pascal\Temp\zcore` at build time, not redistributed).

## Quick start

1. **Install Python dependencies**:
   ```powershell
   python -m pip install -r requirements\runtime.txt
   ```
   Copy the four LingoFuse DLLs into `deploy\` (skip this and use `--web-only` if you do not need LingoFuse).
2. **Start the service** (web UI and `ipc:wiki` endpoint together by default):
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1
   # or in the foreground: python wiki_lf_service.py
   ```
   On first start `data\wiki.db` is seeded with 5 pages and 1 sample pending submission. Local directories, port and tokens can be overridden in `config\service.local.json` (ignored by Git).
3. **Open the web UI**: `http://127.0.0.1:8790/`; health check: `http://127.0.0.1:8790/api/health`.
4. **Self test and smoke test**:
   ```powershell
   python wiki_lf_service.py --selftest
   python tests\lf_client_smoke.py ipc:wiki
   ```
5. **Command line** (`wiki_cli.py` works directly on the same SQLite file, no running service needed):
   ```powershell
   python wiki_cli.py list
   python wiki_cli.py get 首页
   python wiki_cli.py put "New page" --file page.md --author editor --tags "intro, sample"
   python wiki_cli.py submit "External item" --file item.md --source zCrawl-LF --url https://example.org/a
   python wiki_cli.py submissions --status pending
   python wiki_cli.py review 1 approve --reviewer reviewer --note "verified"
   python wiki_cli.py history 首页
   python wiki_cli.py diff 首页
   ```
6. **Build and run the Pascal demos** (sources in `demos\pascal\`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
   $env:WIKI_LF_ROOT = (Get-Location).Path
   .\demos\pascal\Binary\_1710_zWiki_Studio.exe --auto --base=<repo>
   ```
   Full switch lists, evidence and known notes for all three demos are in `demos\pascal\README.md` and `demos\pascal\LEDGER.md`.

## Web UI features

- **Pages**: the home page lists pages by category, recent changes and the pending count; the page view renders Markdown (tables, fenced code, `[[wikilink]]` internal links with missing-target styling), tags, author, source, revision number, backlinks and history.
- **Editing**: the editor shows Markdown source on the left and a live preview on the right (`/api/preview`), with summary, author, tags and category fields; saving appends a revision. History, unified diff between any two revisions, revert (as a new revision), protection toggle and delete are available from the page.
- **External submissions**: `/review` lists pending submissions with id, title, source, author, time and counters; the detail page shows raw Markdown and rendered preview side by side with one-click approve or reject; approval jumps to the new page with `?approved=<id>`.
- **Search and activity**: `/search` does a LIKE search over title, body, tags and summary with highlighted hits; `/recent` shows the create / update / delete / submit / approve / reject / ingest stream.
- **Machine-readable endpoints**: `/feed.xml` (RSS), `/sitemap.xml`, `/robots.txt`, `/llms.txt` (live page index and interface summary).
- **Theme**: a header toggle switches light/dark and stores the choice in `localStorage`; `?theme=dark` or `?theme=light` forces a theme for screenshots.

## Service API summary

LingoFuse call: `app=Wiki`, endpoint `ipc:wiki`, parameters are a JSON object; responses are `{"ok":true,"v":1,"api":"...","data":{...},"meta":{...}}` or `{"ok":false,"v":1,"error":{"code":"...","message":"..."}}`.

- `wiki.info` / `wiki.health` / `wiki.ping` / `wiki.stats` / `wiki.recent` — service info, health, statistics, activity stream.
- `wiki.get` / `wiki.list` / `wiki.search` — read a page by title or slug, paginated listing, keyword search.
- `wiki.put` / `wiki.delete` — trusted editing: create or append a revision (identical content is a no-op), delete a page.
- `wiki.history` / `wiki.diff` — revision history, unified diff between any two revisions.
- `wiki.submit` / `wiki.ingest` — external tool stream: single submission, batch submission (≤200 items, dedupe by `dedupe_key` / `url`, duplicates return the existing row).
- `wiki.submissions` / `wiki.submission` — review queue listing and full detail (including content).
- `wiki.review` — `approve` creates a page or merges into the target page (`attach_mode=auto|replace`), `reject` only marks the row; non-pending rows raise `CONFLICT`.
- `wiki.bye` / `wiki.shutdown` — client goodbye and service exit.

Error codes: `BAD_REQUEST`, `INVALID_ARGUMENT`, `NOT_FOUND`, `CONFLICT`, `FORBIDDEN`, `PAYLOAD_TOO_LARGE`, `INTERNAL`. Complete fields, HTTP APIs and form routes are in `docs\API.md`; workflow in `docs\WORKFLOW.md`; Pascal client in `docs\PASCAL_CLIENT.md`; build and run in `docs\BUILD_AND_RUN.md`.

## Repository layout

- `wiki_lf_service.py` — service entry (LingoFuse App `Wiki` + optional Flask web UI); supports `--web-only`, `--no-web`, `--info`, `--health`, `--selftest`.
- `wiki_cli.py` — command line client: `serve`, `list`, `get`, `search`, `put`, `submit`, `ingest`, `submissions`, `review`, `history`, `diff`, `stats`, `recent`, `export`, `import`.
- `src\zwikilf\` — `config.py`, `proto.py`, `store.py` (SQLite schema), `markdown_view.py` (markdown-it-py + wikilink resolver), `service.py` (core logic), `lfbridge.py` (exposes 19 LingoFuse APIs), `web.py` (Flask app).
- `web\` — 12 Jinja templates (`base`, `index`, `page`, `edit`, `history`, `diff`, `review`, `review_detail`, `search`, `recent`, `404`, `error`) and `static\wiki.css`, `static\wiki.js`.
- `clients\pascal\` — Pascal client library: `Wiki.Types`, `Wiki.Json`, `Wiki.Protocol`, `Wiki.Client`, `Wiki.Facade`, `Wiki.Service.Manager`, `WikiDemo.Kit`, `lingofuse_import.pas`, `lingofuse_helper.pas`.
- `demos\pascal\` — three LCL demos (1710 / 1711 / 1712), `build_demo.ps1`, `README.md`, `LEDGER.md`, `screenshots\`.
- `tests\lf_client_smoke.py` — 17-check LingoFuse smoke test.
- `scripts\` — `start_service.ps1`, `stop_service.ps1`.
- `screenshots\web\` — 11 web UI screenshots.
- `config\`, `requirements\`, `deploy\` (local DLLs, ignored), `docs\`, `source-data\`, `LICENSES\`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `llms.txt`, `CHANGELOG.md`.

## Dependencies

- Python runtime: Flask (BSD-3-Clause), Werkzeug (BSD-3-Clause), markdown-it-py (MIT) via `requirements\runtime.txt`; storage uses the standard library `sqlite3`; no model weights or GPU required.
- LingoFuse: the Python side imports the `lingofuse` package installed locally (MIT, author Lao Zhang, not bundled); the native side uses the four DLLs in `deploy\` (not in Git); the Pascal side uses `clients\pascal\lingofuse_import.pas` and `lingofuse_helper.pas` (MIT, unmodified).
- Pascal build dependencies: FPC 3.2.2, Lazarus LCL (three demos), Z core units (`Z.Core` etc., from the local core library, not redistributed).
- Related projects: zCrawl-LF (service skeleton, Pascal client unit style and demo layout; its crawler output is what the "crawler回传" samples in this wiki imitate), zCaption-LF / zTTS (LingoFuse service patterns); upstream Flask (https://github.com/pallets/flask ) and markdown-it-py (https://github.com/executablebooks/markdown-it-py ).

## Technology systems

- **S07 Cross-language RPC and distributed systems** — LingoFuse service (App `Wiki`, endpoint `ipc:wiki`), JSON envelope v1 protocol, 19 APIs, 7-unit Pascal client + 2 LingoFuse binding units, `TWIKIServiceManager` auto-start and attach management.
- **Wiki content and revision governance** — SQLite tables for pages / revisions / submissions / activity, append-only revisions, unified diff, revert-as-new-revision, page protection, wikilink resolution and backlinks, LIKE search.
- **External tool stream review** — `wiki.submit` / `wiki.ingest` / HTTP `/api/submit` enqueue, `dedupe_key` and URL dedupe, `wiki.review` approve-to-page or append/replace by `attach_mode`, rejection with reviewer trail.
- **Local web UI and discoverability** — Flask with 12 templates, markdown-it-py live preview, light/dark themes, RSS, sitemap, `llms.txt`, `robots.txt`.

## Code statistics

Counts cover source files in the repository only (no binaries, build outputs, runtime data or third-party bindings). Physical lines; code lines exclude blank lines and pure comment lines.

- 43 code files, 12,521 physical lines, 10,726 code lines.
- Python: 11 files, 2,455 physical lines, 2,002 code lines (service entry, `wiki_cli.py`, `src\zwikilf\*`, `tests\lf_client_smoke.py`).
- Pascal: 12 files, 8,352 physical lines, 7,076 code lines (7 client units, 2 LingoFuse binding units, 3 demo `.pas` units).
- PowerShell: 3 files, 139 physical lines, 114 code lines (`scripts\start_service.ps1`, `scripts\stop_service.ps1`, `demos\pascal\build_demo.ps1`).
- Lazarus forms: 3 files, 697 physical lines (3 `.lfm` files).
- Web (HTML / JS / CSS): 14 files, 878 physical lines, 837 code lines.

## Hypothetical AI regeneration cost estimate

This is a hypothetical estimate, not an actual expense; the code was not necessarily generated entirely by AI. Conservative rule of thumb: reading at 20× input tokens and generation at 8× output tokens.

- Engineering input about 12,521 × 20 = 250,420 tokens; output about 12,521 × 8 = 100,168 tokens; about 350,588 tokens in total.
- Low-cost coding plan at about CNY 184 / 464k tokens: about CNY 139 (USD 19).
- High-end frontier model at about CNY 395 / 464k tokens: about CNY 298 (USD 41).
- Human review, seed content curation, real-service screenshot checks and several rounds of Pascal build verification are not included in these figures.

## Demos and real screenshots

Screenshots are in two groups: Lazarus/FPC GUI demos first, web UI second; all are original PNG captures of real running windows.

**1710 zWiki Studio** — LCL GUI (`.lfm` + `.pas` pairs): page list with revision numbers and search on the left, Markdown editor, summary and "save as revision (wiki.put)" on the right; this run saved `首页` from r4 to r5 and refreshed the selected item to `首页 · r5`.

![zWiki Studio demo 1710](demos/pascal/screenshots/1710_zWiki_Studio.png)

**1711 zWiki Submitter** — LCL GUI: external submission desk (source tool, submitter, category, summary, title, original link, tags, dedupe key, editable body) with buttons "submit to review queue (wiki.submit)", "batch ingest two items (wiki.ingest)" and "view pending queue"; the run created submission #8 (pending).

![zWiki Submitter demo 1711](demos/pascal/screenshots/1711_zWiki_Submitter.png)

**1712 zWiki Review** — LCL GUI: review workbench with the pending queue on the left and, on the right, submission #4 metadata and full Markdown body, reviewer / note fields and "approve" / "reject" buttons.

![zWiki Review demo 1712](demos/pascal/screenshots/1712_zWiki_Review.png)

**Web 01 home (light)** — header navigation (home / new page / search / review queue / recent changes / theme toggle), page directory grouped by category with revision numbers, recent changes and pending counter; body is the seeded `首页`.

![zWiki-LF web home light](screenshots/web/web_01_home.png)

**Web 02 home (dark)** — the same home page in dark theme, confirming text and card contrast.

![zWiki-LF web home dark](screenshots/web/web_02_home_dark.png)

**Web 03 page rendering (light)** — Markdown rendering of the `LingoFuse 提交流指南` page: tables, fenced code and `[[wikilink]]` links.

![zWiki-LF web page light](screenshots/web/web_03_page.png)

**Web 04 page rendering (dark)** — the same page in dark theme.

![zWiki-LF web page dark](screenshots/web/web_04_page_dark.png)

**Web 05 edit with live preview** — editor page with Markdown source on the left and live preview on the right, summary field and save button below.

![zWiki-LF web edit preview](screenshots/web/web_05_edit_preview.png)

**Web 06 review queue** — pending submissions list (id, title, source, author, category, time) with approve / reject forms.

![zWiki-LF web review queue](screenshots/web/web_06_review_queue.png)

**Web 07 review detail** — one submission in detail: raw Markdown and rendered preview, reviewer, note and approve / reject buttons.

![zWiki-LF web review detail](screenshots/web/web_07_review_detail.png)

**Web 08 revision history** — page revision list (revision, author, source, summary, time, size) with links to diff and revert.

![zWiki-LF web history](screenshots/web/web_08_history.png)

**Web 09 revision diff** — unified diff between two revisions, green for added lines, red for removed lines, with added / removed counts.

![zWiki-LF web diff](screenshots/web/web_09_diff.png)

**Web 10 search** — keyword search hits over title, body, tags and summary with highlighted snippets.

![zWiki-LF web search](screenshots/web/web_10_search.png)

**Web 11 recent changes** — activity stream: create / update / submit / approve / reject / ingest events in reverse chronological order, filterable by kind.

![zWiki-LF web recent](screenshots/web/web_11_recent.png)

## About the author

**Lao Zhang (老张)** — independent developer, z-series open-source tools.

- QQ: 600585
- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- ModelScope: [PassByYou888](https://www.modelscope.cn/models/PassByYou888)