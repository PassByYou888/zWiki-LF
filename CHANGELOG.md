# Changelog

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