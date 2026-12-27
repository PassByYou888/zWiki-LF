# -*- coding: utf-8 -*-
"""zWiki-LF command line client (operates the local SQLite/wiki core directly).

    python wiki_cli.py serve                      # web UI + LingoFuse service
    python wiki_cli.py list
    python wiki_cli.py get 首页
    python wiki_cli.py search 爬虫
    python wiki_cli.py put "新页面" --file page.md --author 老张
    python wiki_cli.py submit "外部条目" --file item.md --source crawler --url https://example.org/x
    python wiki_cli.py submissions
    python wiki_cli.py review 1 approve --reviewer 老张
    python wiki_cli.py history 首页
    python wiki_cli.py diff 首页 --from 1 --to 2
    python wiki_cli.py stats
    python wiki_cli.py rag status
    python wiki_cli.py rag sync [--slug 页面] [--full]
    python wiki_cli.py rag search "发布流程"
    python wiki_cli.py import-web https://example.org/page
    python wiki_cli.py library list --kind video
    python wiki_cli.py library submit 演示视频.mp4 --mode split
    python wiki_cli.py library submit 资料.zip --mode archive
    python wiki_cli.py library split 3
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _read_text(path: str) -> str:
    if not path or path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wiki_cli", description="zWiki-LF local CLI")
    ap.add_argument("--config", default=None, help="path to service.json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve", help="start web UI and LingoFuse service")
    p.add_argument("--web-only", action="store_true")
    p.add_argument("--no-web", action="store_true")
    p.add_argument("--host", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--demo", action="store_true", help="add built-in demo data on start (Chinese by default)")
    p.add_argument("--demo-reset", action="store_true", help="use built-in demo data only on start")
    p.add_argument("--demo-lang", default=None, choices=["zh-CN", "zh", "en"], help="demo data language: zh-CN (default) or en")

    p = sub.add_parser("demo", help="built-in demo data: status | load (append) | reset (use demo data)")
    p.add_argument("action", nargs="?", default="status", choices=["status", "load", "append", "reset", "use"])
    p.add_argument("--actor", default="cli-demo")
    p.add_argument("--lang", default="zh-CN", choices=["zh-CN", "zh", "en"], help="demo data language: zh-CN or en")

    p = sub.add_parser("rag", help="cooperate with Z-AgentHub RAG: status | sync | search | ask")
    p.add_argument("action", nargs="?", default="status", choices=["status", "sync", "search", "ask"])
    p.add_argument("query", nargs="?", default="", help="query (search) or question (ask)")
    p.add_argument("--slug", default="", help="sync only this Wiki page instead of calling Weaver sync")
    p.add_argument("--full", action="store_true", help="full Weaver resync (ignore hash cache)")
    p.add_argument("--category", default="", help="limit Weaver sync to one Wiki category")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("list", help="list pages")
    p.add_argument("--category", default="")
    p.add_argument("--tag", default="")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("get", help="show a page")
    p.add_argument("slug")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("search", help="search pages")
    p.add_argument("q")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("put", help="create or update a page directly (trusted editor)")
    p.add_argument("title")
    p.add_argument("--file", required=True, help="markdown file, or - for stdin")
    p.add_argument("--slug", default="")
    p.add_argument("--summary", default="")
    p.add_argument("--author", default="cli")
    p.add_argument("--tags", default="")
    p.add_argument("--category", default="general")
    p.add_argument("--comment", default="wiki_cli put")

    p = sub.add_parser("submit", help="submit content to the review queue (external tool flow)")
    p.add_argument("title")
    p.add_argument("--file", required=True)
    p.add_argument("--source", default="cli")
    p.add_argument("--author", default="cli-tool")
    p.add_argument("--summary", default="")
    p.add_argument("--url", default="")
    p.add_argument("--tags", default="")
    p.add_argument("--category", default="general")
    p.add_argument("--dedupe-key", default="")
    p.add_argument("--target-slug", default="")
    p.add_argument("--attach-mode", default="auto")

    p = sub.add_parser("ingest", help="batch submit from a JSON file ([{title,content,url,...}])")
    p.add_argument("file")
    p.add_argument("--source", default="cli")
    p.add_argument("--author", default="cli-tool")
    p.add_argument("--category", default="general")
    p.add_argument("--tags", default="")

    p = sub.add_parser("submissions", help="list submissions")
    p.add_argument("--status", default="pending")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("review", help="approve or reject a submission")
    p.add_argument("id", type=int)
    p.add_argument("action", choices=["approve", "reject"])
    p.add_argument("--reviewer", default="cli-reviewer")
    p.add_argument("--note", default="")

    p = sub.add_parser("history", help="page revision history")
    p.add_argument("slug")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("diff", help="diff two revisions")
    p.add_argument("slug")
    p.add_argument("--from", dest="from_rev", type=int, default=None)
    p.add_argument("--to", dest="to_rev", type=int, default=None)

    sub.add_parser("stats", help="print wiki statistics")
    p = sub.add_parser("recent", help="recent activity")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("export", help="export all pages/revisions to JSON")
    p.add_argument("file")
    p = sub.add_parser("import", help="import pages from an export JSON file")
    p.add_argument("file")
    p.add_argument("--actor", default="cli-import")

    p = sub.add_parser("library", help="media & file library: list | get | submit | split | capabilities")
    p.add_argument("action", nargs="?", default="list",
                   choices=["list", "get", "submit", "split", "capabilities", "stats"])
    p.add_argument("target", nargs="?", default="", help="for list: search query; get/split: item id or sha256; submit: file/folder path")
    p.add_argument("--paths", nargs="*", default=[], help="submit: additional file/folder paths")
    p.add_argument("--mode", default="archive", choices=["archive", "split"],
                   help="submit: archive = whole-file archive (default); split = split into knowledge base")
    p.add_argument("--kind", default="", help="list filter: image/video/audio/document/archive/other")
    p.add_argument("--category", default="auto")
    p.add_argument("--title", default="")
    p.add_argument("--summary", default="")
    p.add_argument("--tags", default="")
    p.add_argument("--author", default="cli-library")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--timeout", type=float, default=0, help="document split wait timeout seconds (0 = wait until done)")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("import-docs", help="convert documents/source code (office, text, data, web, all LingoFuse/Notepad++ languages) into Wiki pages")
    p.add_argument("roots", nargs="+", help="one or more files, folders, drive roots or UNC shares")
    p.add_argument("--mode", default="publish", choices=["publish", "review"], help="publish directly or submit to review queue")
    p.add_argument("--category", default="auto", help="target category; auto detects source code -> code, others -> docs")
    p.add_argument("--tags", default="")
    p.add_argument("--exts", default="", help="comma separated suffixes or groups, e.g. .py,.md,@office,@code")
    p.add_argument("--no-recursive", action="store_true")
    p.add_argument("--max-files", type=int, default=2000)
    p.add_argument("--max-file-mb", type=float, default=64)
    p.add_argument("--author", default="cli-doc-import")
    p.add_argument("--timeout", type=float, default=0, help="wait timeout seconds (0 = wait until done)")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("import-web", help="mirror a web page (assets + local HTML + Markdown) into Wiki")
    p.add_argument("url", help="http(s) URL of the page to mirror")
    p.add_argument("--title", default="")
    p.add_argument("--include-links", action="store_true", help="keep and download links (depth 1-3); otherwise remove all links")
    p.add_argument("--depth", type=int, default=0, help="link depth 1-3 (only with --include-links)")
    p.add_argument("--max-pages", type=int, default=12)
    p.add_argument("--category", default="web")
    p.add_argument("--tags", default="")
    p.add_argument("--author", default="cli-webimport")
    p.add_argument("--review", action="store_true", help="submit to review queue instead of publishing")
    p.add_argument("--timeout", type=float, default=20)
    p.add_argument("--max-asset-mb", type=float, default=80)
    p.add_argument("--json", action="store_true")
    p.add_argument("--source-html-file", default="", help="crawler supplied HTML file for url")

    args = ap.parse_args(argv)

    from zwikilf import config as cfgmod

    cfg = cfgmod.load_config(args.config)
    cfgmod.ensure_runtime_dirs(cfg)

    if args.cmd == "serve":
        import wiki_lf_service

        argv2 = []
        if args.config:
            argv2 += ["--config", args.config]
        if args.web_only:
            argv2.append("--web-only")
        if args.no_web:
            argv2.append("--no-web")
        if args.host:
            argv2 += ["--host", args.host]
        if args.port:
            argv2 += ["--port", str(args.port)]
        if args.demo:
            argv2.append("--demo")
        if args.demo_reset:
            argv2.append("--demo-reset")
        if args.demo_lang:
            argv2 += ["--demo-lang", args.demo_lang]
        return wiki_lf_service.main(argv2)

    from zwikilf.proto import ProtocolError
    from zwikilf.service import WikiService

    svc = WikiService(cfg)
    try:
        if args.cmd == "list":
            data = svc.list_pages(category=args.category, tag=args.tag, limit=args.limit)
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                for p in data["pages"]:
                    print("%-28s %-30s r%-3d %s" % (p["slug"], p["title"], p["current_rev"], p["updated_at"]))
                print("total=%d" % data["total"])
        elif args.cmd == "get":
            pg = svc.get_page(args.slug, with_history=True)
            if args.json:
                print(json.dumps(pg, ensure_ascii=False, indent=2))
            else:
                print("# %s  (slug=%s, rev=%d, updated=%s, author=%s)" % (
                    pg["title"], pg["slug"], pg["current_rev"], pg["updated_at"], pg["author"]))
                print(pg["content"])
        elif args.cmd == "search":
            res = svc.search(args.q, limit=args.limit)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                for r in res["results"]:
                    print("%-28s %s\n    %s" % (r["slug"], r["title"], r["snippet"]))
                print("total=%d" % res["total"])
        elif args.cmd == "put":
            r = svc.save_page(title=args.title, content=_read_text(args.file), summary=args.summary,
                              author=args.author, tags=args.tags, category=args.category,
                              comment=args.comment, source="cli", slug=args.slug, force=True)
            print(json.dumps(r, ensure_ascii=False))
        elif args.cmd == "submit":
            r = svc.submit(title=args.title, content=_read_text(args.file), source=args.source,
                           author=args.author, summary=args.summary, category=args.category,
                           tags=args.tags, url=args.url, dedupe_key=args.dedupe_key,
                           target_slug=args.target_slug, attach_mode=args.attach_mode)
            print(json.dumps(r, ensure_ascii=False))
        elif args.cmd == "ingest":
            with open(args.file, "r", encoding="utf-8-sig") as f:
                items = json.load(f)
            if isinstance(items, dict):
                items = items.get("items") or []
            r = svc.ingest(items, source=args.source, author=args.author,
                           default_category=args.category, default_tags=args.tags)
            print(json.dumps(r, ensure_ascii=False))
        elif args.cmd == "submissions":
            data = svc.list_submissions(args.status, limit=args.limit)
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                for s in data["submissions"]:
                    print("#%-4d %-9s %-18s %-24s %s" % (s["id"], s["status"], s["source"], s["title"], s["created_at"]))
                print("counts: pending=%(pending)d approved=%(approved)d rejected=%(rejected)d" % data["counts"])
        elif args.cmd == "review":
            print(json.dumps(svc.review(args.id, args.action, reviewer=args.reviewer, note=args.note),
                             ensure_ascii=False))
        elif args.cmd == "history":
            h = svc.history(args.slug)
            if args.json:
                print(json.dumps(h, ensure_ascii=False, indent=2))
            else:
                for r in h:
                    print("r%-3d %s %-14s %-20s %s" % (r["rev"], r["created_at"], r["source"], r["author"], r["comment"]))
        elif args.cmd == "diff":
            d = svc.diff(args.slug, args.from_rev, args.to_rev)
            print("r%d -> r%d  +%d -%d" % (d["from_rev"], d["to_rev"], d["added"], d["removed"]))
            print(d["diff"])
        elif args.cmd == "stats":
            print(json.dumps(svc.stats(), ensure_ascii=False, indent=2))
        elif args.cmd == "recent":
            data = svc.recent(limit=args.limit)
            if args.json:
                print(json.dumps(data, ensure_ascii=False, indent=2))
            else:
                for a in data:
                    print("%s %-8s %-12s %-16s %s  %s" % (a["ts"], a["kind"], a["source"], a["actor"], a["title"], a["detail"]))
        elif args.cmd == "export":
            with open(args.file, "w", encoding="utf-8") as f:
                json.dump(svc.export_all(), f, ensure_ascii=False, indent=1)
            print("exported to %s" % args.file)
        elif args.cmd == "import":
            with open(args.file, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            print(json.dumps(svc.import_data(data, actor=args.actor), ensure_ascii=False))
        elif args.cmd == "library":
            if args.action in ("capabilities", "stats"):
                data = dict(svc.library.capabilities())
                data["stats"] = svc.library.stats()
                print(json.dumps(data, ensure_ascii=False, indent=2))
            elif args.action == "list":
                data = svc.library.list_items(q=args.target, kind=args.kind,
                                              category=args.category if args.category != "auto" else "",
                                              limit=args.limit)
                if args.json:
                    print(json.dumps(data, ensure_ascii=False, indent=2))
                else:
                    for it in data["items"]:
                        print("#%-4d %-8s %-10s %s  %s" % (
                            it["id"], it["kind"], it["size_human"], it["title"], it["filename"]))
                        if it.get("page_slug"):
                            print("      page: /wiki/%s" % it["page_slug"])
                    print("total=%d" % data["total"])
            elif args.action == "get":
                if not args.target:
                    print(json.dumps({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "id or sha256 is required"}},
                                     ensure_ascii=False))
                    return 1
                item = svc.library.get_item(args.target)
                if args.json:
                    print(json.dumps(item, ensure_ascii=False, indent=2))
                else:
                    for k in ("id", "title", "filename", "kind", "mime", "size_human", "sha256",
                              "category", "author", "created_at", "url", "download_url", "page_slug", "embed_markdown"):
                        print("%-14s %s" % (k + ":", item.get(k)))
            elif args.action == "submit":
                paths = [x for x in ([args.target] if args.target else []) + list(args.paths or []) if x]
                if not paths:
                    print(json.dumps({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "at least one path is required"}},
                                     ensure_ascii=False))
                    return 1
                res = svc.library.submit_paths(
                    paths, mode=args.mode, title=args.title, summary=args.summary, tags=args.tags,
                    category=args.category, author=args.author, source="cli")
                job = res.get("job")
                if job and job.get("id"):
                    jid = int(job["id"])
                    if args.timeout and args.timeout > 0:
                        res["job"] = svc.docs.wait_job(jid, timeout=args.timeout)
                    else:
                        while True:
                            jb = svc.docs.get_job(jid)
                            if jb.get("status") not in ("queued", "running"):
                                res["job"] = jb
                                break
                            time.sleep(0.3)
                print(json.dumps(res, ensure_ascii=False, indent=2))
                if not res.get("ok_count"):
                    return 1
            elif args.action == "split":
                if not args.target:
                    print(json.dumps({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "item id or sha256 is required"}},
                                     ensure_ascii=False))
                    return 1
                res = svc.library.split_existing(
                    args.target, author=args.author, category=args.category, tags=args.tags,
                    title=args.title, summary=args.summary)
                job = res.get("job")
                if job and job.get("id"):
                    jid = int(job["id"])
                    res["job"] = svc.docs.wait_job(jid, timeout=args.timeout if args.timeout > 0 else 120.0)
                print(json.dumps(res, ensure_ascii=False, indent=2))
        elif args.cmd == "import-docs":
            exts = [e.strip() for e in re.split(r"[,，;；\s]+", args.exts or "") if e.strip()] or None
            job = svc.docs.create_job(
                roots=args.roots, mode=args.mode, category=args.category, tags=args.tags,
                include_exts=exts, recursive=not args.no_recursive,
                max_files=args.max_files, max_file_mb=args.max_file_mb, author=args.author)
            job_id = int(job["id"])
            if args.timeout and args.timeout > 0:
                job = svc.docs.wait_job(job_id, timeout=args.timeout)
            else:
                while True:
                    job = svc.docs.get_job(job_id)
                    if job.get("status") not in ("queued", "running"):
                        break
                    time.sleep(0.4)
            print(json.dumps(job, ensure_ascii=False, indent=2))
            if job.get("status") == "failed":
                return 1
        elif args.cmd == "import-web":
            html_text = _read_text(args.source_html_file) if args.source_html_file else ""
            try:
                res = svc.webimport.import_url(
                    args.url, title=args.title or "", depth=args.depth,
                    include_links=bool(args.include_links), max_pages=args.max_pages,
                    category=args.category or "web", tags=args.tags or "",
                    author=args.author or "cli-webimport", review=bool(args.review),
                    html=html_text, timeout_s=args.timeout, max_asset_mb=args.max_asset_mb)
            except Exception as exc:  # noqa: BLE001
                print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
                return 1
            print(json.dumps(res, ensure_ascii=False, indent=2))
            if not res.get("ok"):
                return 1
        elif args.cmd == "demo":
            demo_lang = "en" if str(args.lang or "").strip().lower().startswith("en") else "zh-CN"
            if args.action == "status":
                print(json.dumps(svc.demo_status(lang=demo_lang), ensure_ascii=False, indent=2))
            else:
                res = svc.load_demo(reset=args.action in ("reset", "use"), actor=args.actor, lang=demo_lang)
                print(json.dumps(res, ensure_ascii=False, indent=2))
        elif args.cmd == "rag":
            if args.action == "status":
                print(json.dumps(svc.rag_client().status(probe=True), ensure_ascii=False, indent=2))
            elif args.action == "sync":
                res = svc.rag_sync(slug=args.slug, full=args.full, category=args.category, actor="cli-rag")
                print(json.dumps(res, ensure_ascii=False, indent=2))
            elif args.action == "search":
                if not args.query.strip():
                    print(json.dumps({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "query is required"}},
                                     ensure_ascii=False))
                    return 1
                print(json.dumps(svc.rag_search(args.query, top_k=args.top_k), ensure_ascii=False, indent=2))
            elif args.action == "ask":
                if not args.query.strip():
                    print(json.dumps({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "question is required"}},
                                     ensure_ascii=False))
                    return 1
                print(json.dumps(svc.rag_ask(args.query, top_k=args.top_k), ensure_ascii=False, indent=2))
    except ProtocolError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message}}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())