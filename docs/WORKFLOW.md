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