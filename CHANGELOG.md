# Changelog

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