# zWiki-LF Content Workflow

zWiki-LF separates **trusted editing** from **external tool submissions** so that a crawler, a remote script or a scheduled job can feed content in without being able to overwrite pages silently.

```mermaid
flowchart LR
    A[Web editor / wiki.put] --> C[(wiki.db)]
    B[Crawler / remote script / Pascal client] -->|wiki.submit or wiki.ingest| Q[Review queue pending]
    Q -->|approve| C
    Q -->|reject| R[Status rejected]
    C --> H[Revision history r1..rn]
    H --> D[Diff / revert]
    C --> W[Web UI / HTTP API / RSS]
```

## 1. Trusted editing path

- **Online editor workbench (v0.5)** — `/new` and `/edit/<slug>` on desktop and phone (Edit/Preview tabs, fixed bottom save bar, Markdown toolbar, live preview, draft auto-save/restore in `localStorage`, `base_rev` optimistic locking with a 409 comparison page offering load latest / view diff / force overwrite). Online web editing and offline CLI/LingoFuse/Pascal editing share the same SQLite store and revision model and can run together or independently.
- Web UI editor (`/new`, `/edit/<slug>`, `POST /save`), `wiki.put`, HTTP `POST /api/preview` for rendering only, or `wiki_cli.py put`.
- Every save that changes content appends a row to `revisions` with an incremented `current_rev`, the author, source tag (`web`, `lingofuse`, `cli`, `submission`), a comment and a timestamp.
- A save with identical title/content/summary/category/tags is a no-op (`changed:false`), so repeated API calls do not pollute history.
- Pages marked `protected` can only be overwritten from the web layer or with `force:true` (revert and approved submissions use `force:true`).
- Reverting to an old revision is itself a new revision (`revert to rN`), so history is never rewritten.
- Diffs are unified diffs computed between any two revisions (`wiki.diff`, `/diff/<slug>?from=&to=`).

## 2. External tool submission path

Designed for crawlers (for example zCrawl-LF), remote scripts and other LingoFuse services.

1. **Submit** — call `wiki.submit` (one item) or `wiki.ingest` (up to 200 items) or HTTP `POST /api/submit` (single object, or `{items:[...]}` for batch) or `wiki_cli.py submit` / `ingest`.
2. **Deduplicate** — `dedupe_key` (or the original `url`, normalized to `url:<lowercase>`) is checked against pending and approved submissions. A hit returns `{duplicate:true, submission}` with the existing row; the item is not queued twice.
3. **Queue** — accepted items appear as `pending` in `/review` (Web), `wiki.submissions`, `GET /api/submissions` and the Pascal 1712 review workbench. Each row keeps source, author, category, tags, url, summary, attach_mode, payload and full Markdown content.
4. **Review** — `wiki.review` / `POST /review/<id>` / `/api/review` / 1712 Review:
   - `approve` — new title → creates a page at r1 authored by the submitter with comment `approved submission #N (<source>)`; existing target page → `attach_mode=auto` appends a dated section `## 外部提交补充（<source> · <date>）`, `attach_mode=replace` replaces the body; the submission stores `result_slug` and `result_rev`.
   - `reject` — marks the row rejected with reviewer and note; no page is touched.
   - Reviewing an already reviewed row returns `CONFLICT` (HTTP 409).
5. **Traceability** — every submit, approve, reject, ingest, create, update and delete is written to the `activity` table and shown on `/recent`; the submission row keeps `reviewer`, `reviewed_at`, `review_note`.

## 3. Rendering conventions

- Markdown is rendered by markdown-it-py (CommonMark + tables + strikethrough), raw HTML is disabled.
- `[[页面标题]]` links to the page whose slug or title matches; `[[标题|显示文字]]` uses the label. Existing targets render as links, missing targets get the `wikilink-missing` style. Backlinks are computed from these links.
- A leading `# Title` that repeats the page title is stripped by the web view so the heading is not shown twice.
- Categories: `general`, `pascal`, `lingofuse`, `python`, `ai`, `devops`, `docs`, `research`. Tags are comma-separated and normalized.

## 4. Integration examples

Pascal (through LingoFuse):

```pascal
// crawler回传：single submission (review required)
S := Facade.Submit('爬虫回传：示例条目', '# 抓取结果'#13#10#13#10 + Body,
  'zCrawl-LF', 'crawler-bot', '抓取条目，待审核', 'python', '爬虫, LingoFuse',
  'https://example.org/a', 'zcrawl:example.org/a');
// batch
R := Facade.Ingest(ItemsJson, 'zCrawl-LF', 'crawler-bot', 'python', '爬虫');
```

HTTP:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8790/api/submit -ContentType 'application/json' -Body (@{
  title = '远程脚本回传：部署记录'; content = '# 部署记录' + "`n" + '- 版本 0.1.0';
  source = 'remote-script'; author = 'ops-bot'; url = 'https://example.org/deploy/1'
} | ConvertTo-Json)
```

CLI:

```powershell
python wiki_cli.py submit "外部条目示例" --file item.md --source zCrawl-LF --url https://example.org/a
python wiki_cli.py review 5 approve --reviewer reviewer --note "内容核实无误"
```

## 5. Backup, export and import

- `wiki_cli.py export dump.json` or `GET /api/export` (with `admin_token` when configured) dumps all pages and their revisions (`pages`, `revisions`, `format: zwiki-lf-export`, `version: 1`).
- `wiki_cli.py import dump.json` or `POST /api/import` restores pages from such a dump: missing pages are created, existing pages receive the imported body as a new revision, identical pages are skipped (`created` / `updated` / `skipped` counters).
- The SQLite file (`data/wiki.db`) is self-contained (pages, revisions, submissions, activity); copying it while the service is stopped is a valid full backup.

## 6. Demo data workflow (v0.2)

The built-in dataset (`src/zwikilf/demo_data.py`, fictional team "星云科技") exists so anyone can see a populated wiki in one click:

- **加入演示数据 (append)** — `POST /demo action=append`, `wiki_cli.py demo load`, `wiki.demo {"action":"load"}`, `POST /api/demo {"action":"load"}` or `--demo`. Existing pages/submissions stay untouched; missing demo pages are created with their full edit history (首页 r2, 新员工入职指南 r2, 部署与发布手册 r3, 2026 年 Q4 项目里程碑 r2) and missing demo submissions are inserted and scripted-reviewed (2 approved → 《SQLite WAL 模式实践笔记》《开源 Wiki 选型对比（外部回传）》 created; 2 rejected). Running it again is a no-op (`pages_created=0`, `submissions_created=0`).
- **使用演示数据 (reset)** — `POST /demo action=reset`, `wiki_cli.py demo reset`, `wiki.demo {"action":"reset"}`, `POST /api/demo {"action":"reset"}` or `--demo-reset`. Clears activity, submissions, revisions and pages first, then loads the demo dataset only. After reset the wiki contains 13 pages, 18 revisions and 2 pending submissions, and the wrong-page/unsaved cases are easy to demo (r1→r3 diff, approval flow, rejection trail).
- **Status** — `GET /api/demo`, `wiki.demo {"action":"status"}`, `wiki_cli.py demo status`; `wiki.info` carries `demo`, `wiki.health` carries `demo_mode`.
- **Persistence config** — `config/service.json` `"demo_on_start": "append" | "reset"` loads the dataset on service start.
- **Mobile / server** — the service listens on `0.0.0.0:8790` and logs the LAN URL; phones on the same Wi-Fi open that URL to browse and search (responsive layout below 640px, `manifest.webmanifest` for add-to-home-screen). HTML forms have no login, so keep it on a trusted LAN.

## 7. Z-AgentHub RAG cooperation workflow (v0.3)

zWiki-LF and Z-AgentHub's RAG / Weaver subsystem can run independently or together. Both directions use the public HTTP APIs only (see `docs/INTEGRATION_RAG.md` for configuration):

- **RAG → Wiki (Weaver pull + write-back)** — with `rag.weaver.wiki_base_url` set, Z-AgentHub lists `/api/pages` and fetches `/api/page/<slug>`, renders each page to Markdown, ingests it as `source=wiki:<slug>` (hash-based incremental sync, full resync with `full:true`), and exposes live `wiki_search` / `wiki_get` tools. `POST /api/weaver/wiki/submit` sends RAG documents or answers back through `POST /api/submit` (`X-Wiki-Token` = `submit_token`) into the Wiki review queue; reviewers approve or reject them like any external submission.
- **Wiki → RAG (optional bridge)** — set `rag.base_url` and `rag.token` in `config/service.json`; the home page then shows connection status and RAG counters. Wiki can call `wiki.rag_sync` (Weaver sync, or a single page via `slug`), `wiki.rag_search`, `wiki.rag_ask`, and the matching HTTP routes `/api/rag*` / CLI `wiki_cli.py rag …`. Pushing a page uses the same `source=wiki:<slug>` and Markdown layout as Weaver, so the same page never duplicates in RAG.
- **Auto push** — `rag.auto_push: true` pushes each created/updated page after the SQLite write (best effort, 2-second cap, failures recorded as `rag_push` activity entries and never fail the save). Default `false`.
- **Standalone guarantees** — empty `rag.base_url` makes zero outbound RAG calls; RAG without `wiki_base_url` keeps working normally; an offline RAG leaves Wiki fully usable and shows "未连接 · Wiki 仍可独立运行" on the home card.
- **Joint check** — `python scripts/demo_rag_cooperation.py --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 --hub-token <token>` runs the 10-point loop (health, Weaver connection, sync, RAG search for `wiki:` docs, RAG → Wiki review submission, Wiki → RAG status/search/push).

## 8. MCP maintenance and submission workflow (v0.4)

zWiki-LF exposes the same wiki core through MCP and a browser console so both assistants and people can maintain content without hand-written HTTP calls:

- **Backend MCP** — `POST /mcp` (Streamable HTTP) or `python wiki_mcp.py --stdio`; 21 tools split into 13 read-only (`wiki_status`, `wiki_list_pages`, `wiki_get_page`, `wiki_search`, `wiki_history`, `wiki_diff`, `wiki_recent`, `wiki_submissions`, `wiki_submission`, `wiki_demo_status`, `wiki_rag_status`, `wiki_rag_search`, `wiki_rag_ask`) and 8 write tools (`wiki_save_page`, `wiki_delete_page`, `wiki_revert_page`, `wiki_submit`, `wiki_ingest`, `wiki_review`, `wiki_demo_load`, `wiki_rag_sync`). Writes from MCP are tagged source `mcp` and protected pages reject them unless forced, the same as LingoFuse.
- **Browser console** — `/console` shows local MCP / Z-AgentHub connection cards, switches between Hub tools and local Wiki MCP, filters tools, displays schemas, accepts JSON arguments, calls, shows duration and result JSON, copies results, and exposes empty / loading / success / error states.
- **Structured submission page** — `/submit` writes one submission into the review queue through the same validation as `wiki_submit` / `POST /api/submit`: source tool, author, title, category, tags, URL, dedupe_key, summary, target_slug, attach_mode, Markdown body with live preview. Success redirects to `/review/<id>?submitted=1`.
- **Z-AgentHub binding** — start zWiki-LF first, then Z-AgentHub with `integrations/z-agenthub/z_agenthub.zwiki.json`. The Hub discovers 21 `mcp__zwiki__*` tools (total 21 → 42). The console proxies Hub calls server-side; tokens stay on the server. If the Hub was started before zWiki, restart the Hub to re-register.
- **Standalone guarantee** — with `agenthub.base_url` empty, `/console` still calls local Wiki MCP and shows Hub as not connected; with `mcp.allow_writes=false`, write tools return `FORBIDDEN` without touching content.
- **Verification** — `python wiki_lf_service.py --selftest` (102/102) and `python scripts/test_mcp_agenthub.py --agenthub-dir <Z-AgentHub>` (35/35); details in `docs/MCP_API.md` and `docs/verification.md`.

## 9. Online editing, drafts and conflict workflow (v0.5)

- **Entry points** — desktop article page「编辑」/ top nav「新建页面」; mobile article page fixed bottom「编辑本页 / 历史」/ top nav「新建页面」. The same workflow applies to `/new` and `/edit/<slug>`.
- **Editing** — Markdown toolbar transforms the current selection (bold/italic/link wrap selection, block buttons insert templates); desktop shows edit and live preview side by side, ≤960px uses「编辑 / 预览」tabs and single-column panes, ≤640px fixes the save bar at the bottom. `Ctrl/⌘+S` and `Ctrl/⌘+Enter` submit; validation blocks empty title/content inline.
- **Drafts** — 700ms after input, the draft (title/content/category/tags/author/summary + `base_rev`) is written to `localStorage` under `zwiki-draft:<slug>` or `zwiki-draft:new`; `beforeunload` warns on unsaved changes and `pagehide` flushes. Reopening with a differing draft shows a banner to restore or discard; `?saved=1` clears both the page draft and the new-page draft.
- **Optimistic conflict** — `/edit/<slug>` posts the `base_rev` it loaded. If another user/tool saved first, `save_page` raises `E_CONFLICT`; `/save` returns HTTP 409 with `conflict.html` comparing the latest revision and the user's version, plus actions to load latest and keep editing (`/edit/<slug>?conflict=1`), view diff, or force overwrite (`force_overwrite=1`). New-page creation uses `base_rev=0`, so a duplicate title is caught the same way.
- **Revisions** — every successful save appends a new `rN`, appears in history/diff/recent activity, and stays compatible with `wiki.put`, MCP `wiki_save_page` and Pascal clients.
- **Verification** — `python wiki_lf_service.py --selftest` (114/114) and Edge CDP checks (46/46); details in `docs/verification.md`.