# -*- coding: utf-8 -*-
"""Built-in English demo dataset for zWiki-LF (v0.7+).

Loaded through ``WikiService.load_demo(lang="en")``.  Mirrors the Chinese demo
in structure: 10 interlinked pages (with multi-revision history) and 6 sample
external submissions (2 pending, 2 approved, 2 rejected).
"""

from __future__ import annotations

DEMO_NAME = "Nebula Labs International Team (English demo)"
DEMO_VERSION = 1

DEMO_PAGES = [
    {
        "title": "Home",
        "category": "general",
        "tags": "home,start,handbook",
        "summary": "Welcome to the Nebula Labs team wiki — start here.",
        "author": "People Ops",
        "content": """# Welcome to Nebula Labs

This is the **Nebula Labs International Team** demo wiki. It shows a realistic
company handbook with cross-links, tags, revision history, and an inbound
review queue.

## Start here

- New to the team? Read [[New Hire Onboarding Guide]] in your first week.
- Shipping a change? Follow [[Deployment & Release Runbook]].
- Writing a proposal? Use the [[Product Review Process]].
- Need a quick answer? Browse [[Frequently Asked Questions (FAQ)]].

## How this wiki works

- Pages are written in Markdown and linked with `[[Page title]]`.
- Every save creates a revision that can be diffed and reverted.
- External tools, crawlers, and AI agents can submit content through
  `wiki.submit` / `wiki.put` or the native MCP tool `wiki_submit`; reviewers
  approve items before they are published.

```text
LingoFuse App: Wiki   endpoint: ipc:wiki
Web UI: http://127.0.0.1:8790/
MCP: POST /mcp (HTTP) · python wiki_mcp.py --stdio
```

> Tip: switch the UI language at any time from the top bar (English / 中文).
""",
    },
    {
        "title": "New Hire Onboarding Guide",
        "category": "docs",
        "tags": "onboarding,people,guide",
        "summary": "Your first-week checklist, tools, and who to ask for help.",
        "author": "People Ops",
        "content": """# New Hire Onboarding Guide

Welcome aboard! This guide walks you through your first week at Nebula Labs.

## Day 1 — access and setup

1. Sign in to the company identity provider and enable two-factor authentication.
2. Accept the calendar invite for your buddy introduction.
3. Install the developer tools listed in [[Engineering Style Guide]].

## Week 1 — people and context

- Meet your onboarding buddy for a 30-minute welcome coffee.
- Read [[Product Review Process]] to understand how decisions are made.
- Book a 1:1 with your manager to agree on 30/60/90-day goals.

## Checklist

- [ ] Laptop and accounts ready
- [ ] Added to team chat and calendar
- [ ] Completed security awareness training
- [ ] Published a short "hello" page in this wiki
- [ ] Shadowed one deployment using [[Deployment & Release Runbook]]

## Who to ask

| Topic | Owner |
| --- | --- |
| Laptop, accounts, access | IT Helpdesk |
| Payroll and benefits | People Ops |
| Architecture and code review | Your team's tech lead |
""",
        "edits": [
            {
                "append": "## Buddy programme\n\nEvery new joiner gets a buddy for the first 30 days. The buddy checks in twice a week and explains how the team uses this wiki.",
                "summary": "Add buddy programme details",
                "author": "People Ops",
                "comment": "Add buddy programme section",
            }
        ],
    },
    {
        "title": "Product Review Process",
        "category": "general",
        "tags": "product,process,decision",
        "summary": "How proposals go from draft to an approved decision.",
        "author": "Product Team",
        "content": """# Product Review Process

Every significant product change goes through a lightweight review so that
teams share context before committing engineering time.

## Before the review

1. Create a one-page brief: problem, evidence, proposal, risks, and success metrics.
2. Share the brief in the product channel at least **48 hours** in advance.
3. Book a 30-minute review slot with design, engineering, and support.

## During the review

- The owner presents for 10 minutes and leaves the rest for questions.
- Decisions are recorded as **Approve**, **Approve with changes**, or **Hold**.
- Every decision gets an owner and a follow-up date.

## After the review

- Publish the decision in this wiki and link the brief.
- Create delivery tasks in the tracker.
- Revisit "Hold" items after two weeks.

## Related pages

- [[Engineering Style Guide]]
- [[Q4 2026 Product Roadmap]]
""",
    },
    {
        "title": "Engineering Style Guide",
        "category": "python",
        "tags": "engineering,python,standards",
        "summary": "Practical coding standards and review expectations for the team.",
        "author": "Engineering Team",
        "content": """# Engineering Style Guide

We optimise for **clarity, small changes, and automated checks**.

## Python conventions

- Target Python 3.12+ and keep functions small and typed.
- Use `pathlib` for file paths and `argparse` for CLI tools.
- Prefer standard-library solutions before adding dependencies.
- Format with `ruff format` and lint with `ruff check`.

## Change size

Aim for pull requests under 400 changed lines. Split refactors from feature
work whenever possible so reviewers can reason about one thing at a time.

## Tests

- Every bug fix includes a regression test.
- New API endpoints include at least one happy-path and one error-path test.
- Run the full self-test before requesting review.

## Code review

Reviewers should check correctness first, then security, then maintainability.
Leave non-blocking suggestions prefixed with `nit:` so authors know they are
optional.

> Good code is code the next person can safely change.

## Related pages

- [[Deployment & Release Runbook]]
- [[Glossary]]
""",
    },
    {
        "title": "Deployment & Release Runbook",
        "category": "devops",
        "tags": "deploy,release,runbook",
        "summary": "Step-by-step checklist for safe production deployments.",
        "author": "Platform Team",
        "content": """# Deployment & Release Runbook

Use this runbook for every production release.

## Pre-flight checks

1. Confirm the release branch is green in CI.
2. Verify the change list and rollback plan in the release ticket.
3. Check that the database migration has been reviewed.

## Deploy

```bash
git checkout main
git pull --ff-only origin main
git tag -a vX.Y.Z -m "Release vX.Y.Z"
git push origin main vX.Y.Z
```

Wait for the release pipeline to finish, then run the smoke checks below.

## Smoke checks

- Health endpoint returns `200 OK`.
- Sign in and load one page from each category.
- Run a search query and confirm results render.
- Confirm dashboards show no new error spike for 15 minutes.

## Rollback

If smoke checks fail, stop the rollout and redeploy the previous tag.
Record the incident in [[Meeting Notes Template]] and open a follow-up action.
""",
        "edits": [
            {
                "append": "## Release window\n\nStandard releases go out Tuesday to Thursday, 10:00–16:00 local time. Friday releases require sign-off from the on-call lead.",
                "summary": "Add release window policy",
                "author": "Platform Team",
                "comment": "Add release window policy",
            },
            {
                "append": "## Post-release\n\nAfter 24 hours with no incidents, update the release notes and attach the smoke-check log to the release ticket.",
                "summary": "Add post-release follow-up",
                "author": "Platform Team",
                "comment": "Add post-release follow-up",
            },
        ],
    },
    {
        "title": "Frequently Asked Questions (FAQ)",
        "category": "docs",
        "tags": "faq,help",
        "summary": "Quick answers to the questions new joiners ask most.",
        "author": "People Ops",
        "content": """# Frequently Asked Questions (FAQ)

## How do I edit a page?

Open the page and choose **Edit**. Desktop users get a Markdown editor with a
live preview; on mobile, switch between Edit and Preview and save from the
fixed bottom bar. Every save creates a new revision.

## How do external tools submit content?

Use the **Submit** page, the MCP tool `wiki_submit`, or `POST /api/submit`.
Submissions enter the review queue and do not change public pages until a
reviewer approves them.

## Can I use AI agents with the wiki?

Yes. The server exposes native MCP over HTTP (`POST /mcp`) and stdio
(`python wiki_mcp.py --stdio`), and can also bind to Z-AgentHub.

## Where are drafts stored?

Drafts are stored in your browser's local storage and never uploaded until you
press **Save changes**.

## Related pages

- [[New Hire Onboarding Guide]]
- [[LingoFuse Submission Guide]]
""",
    },
    {
        "title": "Meeting Notes Template",
        "category": "general",
        "tags": "template,meeting",
        "summary": "A consistent structure for meeting notes and action items.",
        "author": "Operations",
        "content": """# Meeting Notes Template

Copy this template for recurring or project meetings.

```markdown
# Meeting title — YYYY-MM-DD

**Attendees:**
**Facilitator:**
**Note taker:**

## Context
One or two sentences on why we are meeting.

## Decisions
- Decision — owner

## Action items
| Action | Owner | Due |
| --- | --- | --- |
| | | |
```

## Tips

- Capture decisions, not transcripts.
- Every action item needs an owner and a due date.
- Link related pages such as [[Q4 2026 Product Roadmap]].
""",
    },
    {
        "title": "Q4 2026 Product Roadmap",
        "category": "general",
        "tags": "roadmap,2026,q4",
        "summary": "Company priorities and milestones for the fourth quarter of 2026.",
        "author": "Product Team",
        "content": """# Q4 2026 Product Roadmap

## Theme: trustworthy collaboration

### October — Foundation

- Launch the bilingual team wiki with desktop, web, and MCP access.
- Publish the [[Engineering Style Guide]] and onboarding refresh.

### November — Integrations

- Ship Z-AgentHub RAG cooperation for two-way search and review.
- Add external ingestion adapters for crawlers and sync jobs.

### December — Scale

- Improve mobile editing and offline draft recovery.
- Complete the first accessibility and internationalisation audit.

## Success metrics

| Metric | Target |
| --- | --- |
| Weekly active editors | 80% of the team |
| Median page find time | under 30 seconds |
| Review queue response time | under 1 business day |

## Risks

- Integration dependencies may slip; maintain a standalone mode for the wiki.
- Content migration needs clear per-team owners.
""",
        "edits": [
            {
                "append": "## Milestone update\n\nThe bilingual wiki shipped ahead of schedule. Integration work is on track and the accessibility audit is scheduled for mid-December.",
                "summary": "Update milestone status",
                "author": "Product Team",
                "comment": "Update milestone status",
            }
        ],
    },
    {
        "title": "LingoFuse Submission Guide",
        "category": "lingofuse",
        "tags": "lingofuse,integration,mcp",
        "summary": "How crawlers, scripts, and agents submit content to the review queue.",
        "author": "Platform Team",
        "content": """# LingoFuse Submission Guide

External tool flows can submit content through LingoFuse, HTTP, or MCP.
Nothing is published until a reviewer approves the submission.

## Via LingoFuse (App `Wiki`, endpoint `ipc:wiki`)

```text
wiki.submit  {title, content, source, author, url, category, tags, dedupe_key}
wiki.ingest  {items: [...], source, author}
wiki.review  {id, action: approve|reject, reviewer}
wiki.search  {q, limit}
```

## Via native MCP

The zWiki-LF server exposes 21 MCP tools. The most useful for pipelines are:

- `wiki_submit` — submit a single item
- `wiki_ingest` — submit a batch (up to 200 items)
- `wiki_submissions` — inspect the review queue
- `wiki_review` — approve or reject an item

## Via HTTP

`POST /api/submit` with a JSON object or `{ "items": [...] }`.

## Deduplication

Provide `dedupe_key`, or provide `url` and the URL is used as the dedupe key.
Duplicate pending submissions are ignored.
""",
    },
    {
        "title": "Glossary",
        "category": "docs",
        "tags": "glossary,reference",
        "summary": "Shared vocabulary used across Nebula Labs documentation.",
        "author": "Operations",
        "content": """# Glossary

| Term | Meaning |
| --- | --- |
| **Wiki** | This shared, versioned knowledge base. |
| **Revision** | An immutable snapshot created every time a page is saved. |
| **Submission** | Content sent by an external tool or user and waiting for review. |
| **MCP** | Model Context Protocol — the standard interface that lets AI agents call Wiki tools. |
| **LingoFuse** | Z-series service bus; the Wiki is exposed as App `Wiki` at `ipc:wiki`. |
| **Z-AgentHub** | Optional agent hub and RAG service that can work together with the Wiki. |

## Related pages

- [[Engineering Style Guide]]
- [[LingoFuse Submission Guide]]
""",
    },
]

DEMO_SUBMISSIONS = [
    {
        "title": "Crawler digest: Python 3.14 release highlights",
        "content": "# Python 3.14 release highlights\n\nA crawler captured the latest release notes:\n\n- Improved error messages and debugging context\n- Faster startup and lower memory for free-threaded builds\n- Updated `pathlib` and `annotationlib` utilities\n\n## Why it matters\n\nReview the new features before upgrading internal tooling.\n\n> Captured by a sample crawler and waiting for human review.",
        "source": "demo-crawler",
        "author": "crawler-bot",
        "summary": "Crawler digest of Python 3.14 highlights awaiting review",
        "category": "python",
        "tags": "python,release,crawler",
        "url": "https://example.org/python-314-highlights",
        "dedupe_key": "demo-en:crawler:python314",
        "attach_mode": "auto",
    },
    {
        "title": "Remote check: weekly service health report",
        "content": "# Weekly service health report\n\n- API availability: 99.98%\n- Median page load: 180 ms\n- Review queue oldest pending item: 6 hours\n- Open incidents: 0\n\n## Notes\n\nAll checks passed. No action required.\n\n> Submitted by an automated monitoring job; pending review.",
        "source": "remote-monitor",
        "author": "monitor-bot",
        "summary": "Automated weekly service health snapshot",
        "category": "devops",
        "tags": "monitoring,health,automation",
        "url": "https://example.org/monitor/weekly-2026-12-22",
        "dedupe_key": "demo-en:monitor:2026-12-22",
        "attach_mode": "auto",
    },
    {
        "title": "SQLite WAL mode field notes",
        "content": "# SQLite WAL mode field notes\n\nWrite-ahead logging (WAL) lets readers and a writer proceed at the same time.\n\n## Practical settings\n\n- `PRAGMA journal_mode=WAL;`\n- `PRAGMA synchronous=NORMAL;`\n- Keep busy timeouts short and retry with backoff.\n\n## Lesson learned\n\nWAL solved most read contention on the team wiki without changing application code.\n\n> Captured from an external engineering note; reviewed and approved.",
        "source": "zCrawl-LF",
        "author": "crawler-bot",
        "summary": "Practical SQLite WAL settings from production",
        "category": "python",
        "tags": "sqlite,database,reliability",
        "url": "https://example.org/notes/sqlite-wal",
        "dedupe_key": "demo-en:note:sqlite-wal",
        "review": {"action": "approve", "reviewer": "Demo Reviewer", "note": "Accurate and useful — approved."},
    },
    {
        "title": "Open-source wiki comparison (external digest)",
        "content": "# Open-source wiki comparison\n\n| Project | Strengths | Trade-offs |\n| --- | --- | --- |\n| Classic wiki | Rich editing, large community | Heavy setup, plugin sprawl |\n| Git-based docs | Review workflow, version history | Less friendly for non-technical editors |\n| zWiki-LF | Bilingual UI, desktop + web + MCP, built-in review queue | Younger ecosystem |\n\n## Takeaway\n\nA modern team wiki should support both human editors and AI agents without forcing a heavy migration.\n\n> External research digest; approved for reference.",
        "source": "zCrawl-LF",
        "author": "crawler-bot",
        "summary": "Comparison of wiki approaches with a focus on agent-ready workflows",
        "category": "research",
        "tags": "research,comparison,wiki",
        "url": "https://example.org/research/wiki-comparison",
        "dedupe_key": "demo-en:research:wiki-comparison",
        "review": {"action": "approve", "reviewer": "Demo Reviewer", "note": "Useful reference — approved."},
    },
    {
        "title": "Limited-time discount on traffic packages",
        "content": "# Huge discount!\n\nBuy now and get 90% off traffic packages. Click the link today!",
        "source": "unknown-promo",
        "author": "promo-bot",
        "summary": "Promotional spam",
        "category": "general",
        "tags": "spam",
        "url": "https://example.org/promo/deal",
        "dedupe_key": "demo-en:spam:traffic",
        "review": {"action": "reject", "reviewer": "Demo Reviewer", "note": "Promotional spam — rejected."},
    },
    {
        "title": "New Hire Onboarding Guide (duplicate copy)",
        "content": "# New Hire Onboarding Guide\n\nA duplicate copy of an existing page submitted by an outdated crawler.",
        "source": "old-crawler",
        "author": "crawler-bot",
        "summary": "Duplicate of an existing onboarding page",
        "category": "docs",
        "tags": "duplicate,onboarding",
        "url": "https://example.org/old/onboarding",
        "dedupe_key": "demo-en:dup:onboarding",
        "attach_mode": "auto",
        "review": {"action": "reject", "reviewer": "Demo Reviewer", "note": "Duplicates the existing New Hire Onboarding Guide — rejected."},
    },
]