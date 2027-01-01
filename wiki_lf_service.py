# -*- coding: utf-8 -*-
"""zWiki-LF lean service entry.

Runs the local Wiki: Flask web UI (browse / search / edit / review) + JSON
HTTP API + native MCP server (Streamable HTTP at ``POST /mcp``) on top of
the SQLite database.  Z-AgentHub discovers this service automatically and
registers its MCP tools for agents.

    python wiki_lf_service.py                 # start the web service
    python wiki_lf_service.py --port 8790 --host 127.0.0.1
    python wiki_lf_service.py --demo --demo-lang zh-CN
    python wiki_lf_service.py --selftest      # run the built-in smoke test
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from zwikilf import __version__, config as cfgmod  # noqa: E402


class _Tee:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fh = open(path, "a", encoding="utf-8")

    def log(self, msg: str) -> None:
        line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
        try:
            print(line, flush=True)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.fh.write(line + "\n")
            self.fh.flush()
        except Exception:  # noqa: BLE001
            pass


def _selftest(cfg) -> int:
    """Run a quick end-to-end smoke test against a temporary database."""
    from zwikilf.proto import ProtocolError
    from zwikilf.service import WikiService
    from zwikilf.mcp import WikiMCPCore

    failures = []

    def check(name, cond):
        if cond:
            print("  [ok] %s" % name)
        else:
            failures.append(name)
            print("  [FAIL] %s" % name)

    tmp = tempfile.mkdtemp(prefix="zwiki-selftest-")
    tcfg = dict(cfg)
    tcfg["data_dir"] = os.path.join(tmp, "data")
    tcfg["log_dir"] = os.path.join(tmp, "logs")
    os.makedirs(tcfg["data_dir"], exist_ok=True)
    os.makedirs(tcfg["log_dir"], exist_ok=True)
    tcfg["db_path"] = os.path.join(tcfg["data_dir"], "wiki.db")
    tcfg["root"] = cfg.get("root") or HERE

    svc = WikiService(tcfg)

    # --- core page lifecycle
    r = svc.save_page("Selftest Page", "# Selftest\n\nhello wiki alpha", summary="smoke",
                      author="selftest", tags="smoke, core", category="docs")
    slug = r["slug"]
    check("save_page creates page", bool(r.get("created")) and bool(slug))
    r2 = svc.save_page("Selftest Page", "# Selftest\n\nhello wiki beta", summary="smoke2",
                       author="selftest", tags="smoke", category="docs")
    check("save_page updates revision", (not r2.get("created")) and r2.get("rev", 0) >= 2)
    page = svc.get_page(slug, with_history=True)
    check("get_page content + history", "beta" in page["content"] and len(page.get("history") or []) >= 2)
    sr = svc.search("beta")
    check("search finds page", any(x.get("slug") == slug for x in sr.get("results") or []))
    d = svc.diff(slug)
    check("diff works", isinstance(d, dict) and bool(d))
    rv = svc.revert_page(slug, 1, actor="selftest")
    check("revert_page", rv.get("rev", 0) >= 3 and "alpha" in svc.get_page(slug)["content"])
    check("recent activity", len(svc.recent(limit=10)) >= 1)

    # --- submit / review flow
    sub = svc.submit("External Candidate", "content from external tool", source="selftest",
                     author="selftest", summary="s", category="docs", tags="ext")
    sid = (sub.get("submission") or {}).get("id")
    check("submit queues item", bool(sid))
    pend = svc.list_submissions("pending", limit=50)
    check("submissions list", any(int(x["id"]) == int(sid) for x in pend.get("submissions") or []))
    rv2 = svc.review(int(sid), "approve", reviewer="selftest", note="ok")
    check("review approve", bool(rv2.get("ok", True)))
    check("approved page exists", bool(svc.resolve_title("External Candidate")))
    sub2 = svc.submit("Rejected Candidate", "nope", source="selftest", author="selftest")
    sid2 = (sub2.get("submission") or {}).get("id")
    rj = svc.review(int(sid2), "reject", reviewer="selftest", note="no")
    check("review reject", bool(rj.get("ok", True)))

    # --- ingest
    ing = svc.ingest([{"title": "Ingest A", "content": "a body", "summary": "a"},
                      {"title": "Ingest B", "content": "b body", "summary": "b"}], source="selftest")
    check("ingest batch", int(ing.get("accepted") or 0) >= 2)

    # --- export / import
    exp = svc.export_all()
    check("export_all", bool(exp.get("pages")))
    imp = svc.import_data({"pages": [{"title": "Imported Page", "content": "imported body",
                                      "summary": "imp", "category": "docs", "tags": "imp"}]},
                          actor="selftest")
    check("import_data", bool(imp))
    check("imported page readable", bool(svc.resolve_title("Imported Page")))

    # --- delete
    dl = svc.delete_page(slug, actor="selftest")
    check("delete_page", bool(dl))
    try:
        svc.get_page(slug)
        gone = False
    except ProtocolError:
        gone = True
    check("deleted page gone", gone)

    # --- MCP core
    mcp = WikiMCPCore(svc, tcfg)
    names = mcp.tool_names()
    check("mcp tools >= 15", len(names) >= 15)
    for removed in ("wiki_rag_status", "wiki_library_list", "wiki_import_docs"):
        check("mcp no %s" % removed, removed not in names)
    init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    check("mcp initialize", bool(init) and "result" in init)
    tl = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    check("mcp tools/list", bool(tl) and len(tl.get("result", {}).get("tools") or []) == len(names))
    res = mcp.call_tool("wiki_search", {"q": "imported"})
    check("mcp wiki_search", bool(res) and not res.get("isError"))
    res = mcp.call_tool("wiki_save_page", {"title": "MCP Page", "content": "saved via mcp", "author": "selftest"})
    check("mcp wiki_save_page", bool(res) and not res.get("isError"))
    res = mcp.call_tool("wiki_get_page", {"slug": "mcp-page"})
    check("mcp wiki_get_page", bool(res) and not res.get("isError"))

    # --- web app (test client, no network)
    from zwikilf.web import create_app
    app = create_app(tcfg, svc)
    c = app.test_client()
    check("GET / 200", c.get("/").status_code == 200)
    check("GET /search 200", c.get("/search?q=imported").status_code == 200)
    check("GET /new 200", c.get("/new").status_code == 200)
    check("GET /edit 200", c.get("/edit/imported-page").status_code == 200)
    check("GET /submit 200", c.get("/submit").status_code == 200)
    check("GET /review 200", c.get("/review").status_code == 200)
    check("GET /recent 200", c.get("/recent").status_code == 200)
    check("GET /api/health 200", c.get("/api/health").status_code == 200)
    r = c.post("/save", data={"title": "Web Page", "content": "web saved body", "category": "docs",
                              "tags": "web", "summary": "web", "author": "selftest"},
               follow_redirects=False)
    check("POST /save redirect", r.status_code in (301, 302, 303))
    check("web page exists", bool(svc.resolve_title("Web Page")))
    r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
               headers={"Authorization": "Bearer " + str((tcfg.get("mcp") or {}).get("token") or "")})
    check("POST /mcp tools/list", r.status_code == 200 and len((r.get_json() or {}).get("result", {}).get("tools") or []) >= 15)
    for gone_path in ("/console", "/library", "/import", "/api/rag", "/api/agenthub/status"):
        check("removed route %s -> 404" % gone_path, c.get(gone_path).status_code == 404)

    if failures:
        print("\nSELFTEST FAILED (%d): %s" % (len(failures), ", ".join(failures)))
        return 1
    print("\nSELFTEST OK (all checks passed)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wiki_lf_service",
                                 description="zWiki-LF - local Wiki service (Web UI + MCP)")
    ap.add_argument("--config", default=None, help="path to service.json")
    ap.add_argument("--host", default=None, help="bind host (default: config host)")
    ap.add_argument("--port", type=int, default=None, help="bind port (default: 8790)")
    ap.add_argument("--data-dir", default=None, help="override data directory")
    ap.add_argument("--log-dir", default=None, help="override log directory")
    ap.add_argument("--demo", action="store_true", help="load demo data at startup (append)")
    ap.add_argument("--demo-lang", default="zh-CN", choices=["zh-CN", "en"])
    ap.add_argument("--selftest", action="store_true", help="run built-in smoke test and exit")
    ap.add_argument("--version", action="store_true", help="print version and exit")
    args = ap.parse_args(argv)

    if args.version:
        print("zWiki-LF %s" % __version__)
        return 0

    cfg = cfgmod.load_config(args.config)
    if args.data_dir:
        cfg["data_dir"] = os.path.abspath(args.data_dir)
        cfg["db_path"] = os.path.join(cfg["data_dir"], "wiki.db")
    if args.log_dir:
        cfg["log_dir"] = os.path.abspath(args.log_dir)
    if args.host:
        cfg["host"] = args.host
    if args.port:
        cfg["port"] = int(args.port)
    cfgmod.ensure_runtime_dirs(cfg)

    if args.selftest:
        print("zWiki-LF %s selftest ..." % __version__)
        return _selftest(cfg)

    from zwikilf.service import WikiService
    from zwikilf.web import create_app

    log = _Tee(os.path.join(cfg["log_dir"], "wiki-web.log"))
    svc = WikiService(cfg)
    if args.demo or cfg.get("demo_on_start"):
        action = "reset" if str(cfg.get("demo_on_start") or "").lower() == "reset" else "append"
        res = svc.load_demo(reset=(action == "reset"), actor="startup", lang=args.demo_lang)
        log.log("demo data loaded: created=%s skipped=%s" % (res.get("pages_created"), res.get("pages_skipped")))

    app = create_app(cfg, svc)
    host = cfg.get("host", "127.0.0.1")
    port = int(cfg.get("port", 8790))
    log.log("zWiki-LF %s starting on http://%s:%s/ (db: %s)" % (__version__, host, port, cfg["db_path"]))
    log.log("MCP endpoint: http://127.0.0.1:%s/mcp" % port)
    try:
        app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
    except KeyboardInterrupt:
        log.log("stopped by user")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
