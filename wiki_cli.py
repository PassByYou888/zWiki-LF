# -*- coding: utf-8 -*-
"""zWiki-LF command line client (operates the local SQLite/wiki core directly).

    python wiki_cli.py list
    python wiki_cli.py get <slug>
    python wiki_cli.py search "关键词"
    python wiki_cli.py put "标题" --file page.md --summary "摘要" --tags a,b
    python wiki_cli.py submit "标题" --file ext.md --source my-tool
    python wiki_cli.py review <id> approve --note ok
    python wiki_cli.py demo load
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from zwikilf import __version__, config as cfgmod  # noqa: E402
from zwikilf.proto import ProtocolError  # noqa: E402


def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def _content_from_args(args) -> str:
    if getattr(args, "file", None):
        return _read_text(args.file)
    if getattr(args, "stdin", False):
        return sys.stdin.read()
    return getattr(args, "content", "") or ""


def _dump(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wiki_cli", description="zWiki-LF CLI")
    ap.add_argument("--config", default=None, help="path to service.json")
    ap.add_argument("--version", action="store_true")
    ap.add_argument("--json", action="store_true", help="print raw JSON")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("list"); p.add_argument("--category", default=""); p.add_argument("--tag", default=""); p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("get"); p.add_argument("slug"); p.add_argument("--history", action="store_true")
    p = sub.add_parser("search"); p.add_argument("q"); p.add_argument("--limit", type=int, default=20)
    sub.add_parser("stats")
    p = sub.add_parser("recent"); p.add_argument("--limit", type=int, default=30); p.add_argument("--kind", default="")
    p = sub.add_parser("put"); p.add_argument("title"); p.add_argument("--content", default=""); p.add_argument("--file", default=None); p.add_argument("--stdin", action="store_true")
    p.add_argument("--summary", default=""); p.add_argument("--author", default="cli"); p.add_argument("--tags", default=""); p.add_argument("--category", default="general"); p.add_argument("--comment", default="")
    p = sub.add_parser("delete"); p.add_argument("slug"); p.add_argument("--actor", default="cli")
    p = sub.add_parser("revert"); p.add_argument("slug"); p.add_argument("rev", type=int); p.add_argument("--actor", default="cli")
    p = sub.add_parser("history"); p.add_argument("slug")
    p = sub.add_parser("diff"); p.add_argument("slug"); p.add_argument("--from", dest="from_rev", type=int, default=0); p.add_argument("--to", dest="to_rev", type=int, default=0)
    p = sub.add_parser("submit"); p.add_argument("title"); p.add_argument("--content", default=""); p.add_argument("--file", default=None); p.add_argument("--stdin", action="store_true")
    p.add_argument("--source", default="cli"); p.add_argument("--author", default="cli"); p.add_argument("--summary", default=""); p.add_argument("--category", default="general"); p.add_argument("--tags", default=""); p.add_argument("--url", default="")
    p = sub.add_parser("ingest"); p.add_argument("file"); p.add_argument("--source", default="cli"); p.add_argument("--author", default="cli")
    p = sub.add_parser("submissions"); p.add_argument("--status", default="pending"); p.add_argument("--limit", type=int, default=100)
    p = sub.add_parser("submission"); p.add_argument("id", type=int)
    p = sub.add_parser("review"); p.add_argument("id", type=int); p.add_argument("action", choices=["approve", "reject"]); p.add_argument("--reviewer", default="cli"); p.add_argument("--note", default="")
    p = sub.add_parser("export"); p.add_argument("--out", default="")
    p = sub.add_parser("import"); p.add_argument("file"); p.add_argument("--actor", default="cli-import")
    p = sub.add_parser("demo"); p.add_argument("action", nargs="?", default="status", choices=["status", "load", "reset"]); p.add_argument("--lang", default="zh-CN")
    sub.add_parser("mcp-tools")

    args = ap.parse_args(argv)
    if args.version:
        print("zWiki-LF %s" % __version__)
        return 0
    if not args.cmd:
        ap.print_help()
        return 0

    cfg = cfgmod.load_config(args.config)
    cfgmod.ensure_runtime_dirs(cfg)

    if args.cmd == "mcp-tools":
        from zwikilf.mcp import build_tool_specs
        print("\n".join(t["name"] for t in build_tool_specs()))
        return 0

    from zwikilf.service import WikiService
    svc = WikiService(cfg)
    try:
        if args.cmd == "list":
            data = svc.list_pages(category=args.category, tag=args.tag, limit=args.limit)
            if args.json:
                _dump(data); return 0
            for p in data.get("pages") or []:
                print("%-32s %s  (rev %s)" % (p.get("slug"), p.get("title"), p.get("current_rev")))
            return 0
        if args.cmd == "get":
            data = svc.get_page(args.slug, with_history=args.history)
            if args.json:
                _dump(data); return 0
            print(data.get("content") or "")
            return 0
        if args.cmd == "search":
            data = svc.search(args.q, limit=args.limit)
            if args.json:
                _dump(data); return 0
            for r in data.get("results") or []:
                print("%s\t%s\t%s" % (r.get("slug"), r.get("title"), (r.get("snippet") or "").replace("\n", " ")))
            return 0
        if args.cmd == "stats":
            _dump(svc.stats()); return 0
        if args.cmd == "recent":
            _dump(svc.recent(limit=args.limit, kind=args.kind)); return 0
        if args.cmd == "put":
            content = _content_from_args(args)
            if not content.strip():
                print("content is required (--content/--file/--stdin)", file=sys.stderr); return 2
            res = svc.save_page(args.title, content, summary=args.summary, author=args.author,
                                tags=args.tags, category=args.category, source="cli", comment=args.comment)
            _dump(res); return 0
        if args.cmd == "delete":
            _dump(svc.delete_page(args.slug, actor=args.actor, source="cli")); return 0
        if args.cmd == "revert":
            _dump(svc.revert_page(args.slug, args.rev, actor=args.actor, source="cli")); return 0
        if args.cmd == "history":
            _dump(svc.history(args.slug)); return 0
        if args.cmd == "diff":
            _dump(svc.diff(args.slug, args.from_rev, args.to_rev)); return 0
        if args.cmd == "submit":
            content = _content_from_args(args)
            res = svc.submit(args.title, content, source=args.source, author=args.author,
                             summary=args.summary, category=args.category, tags=args.tags, url=args.url)
            _dump(res); return 0
        if args.cmd == "ingest":
            items = json.loads(_read_text(args.file))
            if isinstance(items, dict) and isinstance(items.get("items"), list):
                items = items["items"]
            _dump(svc.ingest(items, source=args.source, author=args.author)); return 0
        if args.cmd == "submissions":
            _dump(svc.list_submissions(args.status, limit=args.limit)); return 0
        if args.cmd == "submission":
            _dump(svc.get_submission(args.id)); return 0
        if args.cmd == "review":
            _dump(svc.review(args.id, args.action, reviewer=args.reviewer, note=args.note)); return 0
        if args.cmd == "export":
            data = svc.export_all()
            if args.out:
                with open(args.out, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                print("exported to %s" % args.out)
            else:
                _dump(data)
            return 0
        if args.cmd == "import":
            data = json.loads(_read_text(args.file))
            _dump(svc.import_data(data, actor=args.actor)); return 0
        if args.cmd == "demo":
            if args.action == "status":
                _dump(svc.demo_status(lang=args.lang)); return 0
            _dump(svc.load_demo(reset=(args.action == "reset"), actor="cli", lang=args.lang)); return 0
    except ProtocolError as exc:
        print("error [%s]: %s" % (exc.code, exc.message), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
