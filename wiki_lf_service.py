# -*- coding: utf-8 -*-
"""Command line entry point for the zWiki-LF service (App "Wiki", endpoint ipc:wiki).

    python wiki_lf_service.py                 # bind ipc:wiki + web UI on 127.0.0.1:8790
    python wiki_lf_service.py --endpoint ipc:wiki_dev --port 8791
    python wiki_lf_service.py --web-only      # only the Flask web UI
    python wiki_lf_service.py --info
    python wiki_lf_service.py --health
    python wiki_lf_service.py --selftest
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class _Tee:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._fh = open(path, "a", encoding="utf-8", buffering=1)
        self._lock = threading.Lock()

    def log(self, msg: str) -> None:
        line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
        with self._lock:
            try:
                print(msg, flush=True)
            except Exception:  # noqa: BLE001
                pass
            try:
                self._fh.write(line + "\n")
                self._fh.flush()
            except Exception:  # noqa: BLE001
                pass


def _start_web(cfg, svc, host: str, port: int) -> None:
    from werkzeug.serving import make_server

    from zwikilf.web import create_app

    app = create_app(cfg, service=svc)
    srv = make_server(host, port, app, threaded=True)
    t = threading.Thread(target=srv.serve_forever, name="zwiki-web", daemon=True)
    t.start()
    return srv


def _selftest(cfg) -> int:
    """Offline self test of the service core (no LingoFuse, no socket needed)."""
    import tempfile

    from zwikilf import config as cfgmod
    from zwikilf.web import create_app

    tmp = tempfile.mkdtemp(prefix="zwiki_selftest_")
    c = dict(cfg)
    c["db_path"] = os.path.join(tmp, "wiki.db")
    c["data_dir"] = tmp
    from zwikilf.service import WikiService

    svc = WikiService(c)
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    check("seed pages >= 3", svc.count_pages() >= 3)
    r = svc.submit(title="外部测试条目", content="来自爬虫的正文，见 [[首页]]。",
                   source="crawler", author="crawler-bot", summary="selftest", tags="测试, 爬虫",
                   url="https://example.org/a", dedupe_key="selftest:1")
    check("submit pending", r["duplicate"] is False and r["submission"]["status"] == "pending")
    sid = r["submission"]["id"]
    r2 = svc.submit(title="外部测试条目", content="重复", source="crawler", dedupe_key="selftest:1")
    check("dedupe", r2["duplicate"] is True and r2["submission"]["id"] == sid)
    rv = svc.review(sid, "approve", reviewer="tester", note="ok")
    check("approve creates page", rv["status"] == "approved" and rv["created"] is True)
    pg = svc.get_page("外部测试条目")
    check("page content", "来自爬虫的正文" in pg["content"] and "crawler-bot" == pg["author"])
    svc.save_page(title="外部测试条目", content=pg["content"] + "\n补充一行。", author="editor",
                  comment="edit", source="web")
    hist = svc.history("外部测试条目")
    check("history 2 revs", len(hist) == 2 and hist[0]["rev"] == 2)
    d = svc.diff("外部测试条目", 1, 2)
    check("diff has added line", "+补充一行。" in d["diff"] and d["added"] >= 1)
    s = svc.search("爬虫")
    check("search hits", any(x["slug"] == "外部测试条目" for x in s["results"]))
    res = svc.ingest([{"title": "批量一", "content": "a"}, {"title": "批量二", "content": "b"},
                      {"title": "", "content": "bad"}], source="crawler")
    check("ingest counts", res["accepted"] == 2 and res["rejected"] == 1)
    svc2 = svc.revert_page("外部测试条目", 1, actor="tester")
    check("revert creates rev 3", svc2["rev"] == 3 and "来自爬虫的正文" in svc.get_page("外部测试条目")["content"])
    first_batch = res["accepted_ids"][0]
    rr = svc.review(first_batch, "approve", reviewer="tester")
    check("approve ingested item", rr["status"] == "approved")
    svc.delete_page("批量一", actor="tester")
    check("delete", svc.search("批量一")["total"] == 0)

    app = create_app(c, service=svc)
    cl = app.test_client()
    check("web index 200", cl.get("/").status_code == 200)
    check("web page 200", cl.get("/wiki/首页").status_code == 200)
    check("web search 200", cl.get("/search?q=爬虫").status_code == 200)
    sub_resp = cl.post("/api/submit", json={"title": "API 条目", "content": "api body"}).get_json()
    check("api submit", sub_resp["data"]["submission"]["status"] == "pending")
    api_id = sub_resp["data"]["submission"]["id"]
    check("api review", cl.post("/api/review", json={"id": api_id, "action": "approve"}).get_json()["data"]["status"] == "approved")
    check("api get", cl.get("/api/page/API 条目").status_code == 200)
    check("preview", "<h1>" in cl.post("/api/preview", json={"content": "# hi"}).get_json()["html"])
    check("feed", cl.get("/feed.xml").status_code == 200 and cl.get("/llms.txt").status_code == 200)

    # ---- v0.2: built-in Chinese demo data + demo actions + mobile web
    from zwikilf.demo_data import DEMO_PAGES, DEMO_SUBMISSIONS

    d1 = svc.load_demo(reset=False, actor="tester")
    st1 = svc.demo_status()
    # the seeded home page may already exist, so demo pages are either created or skipped
    check("demo append creates pages", d1["pages_created"] + d1["pages_skipped"] == len(DEMO_PAGES)
          and d1["pages_created"] >= len(DEMO_PAGES) - 1 and st1["loaded"])
    check("demo submissions", d1["submissions_created"] == len(DEMO_SUBMISSIONS)
          and d1["submissions_reviewed"] == 4 and d1["submissions_duplicate"] >= 0)
    d2 = svc.load_demo(reset=False, actor="tester")
    check("demo append idempotent", d2["pages_created"] == 0 and d2["submissions_created"] == 0
          and d2["pages_skipped"] == len(DEMO_PAGES))
    check("demo approved page exists", svc.get_page("SQLite WAL 模式实践笔记")["current_rev"] == 1)
    check("demo revisions", len(svc.history("部署与发布手册")) == 3)
    check("demo diff", svc.diff("部署与发布手册", 1, 3)["added"] >= 3)
    check("demo chinese search", any(r["slug"] == "新员工入职指南" for r in svc.search("导师制度")["results"]))
    d3 = svc.load_demo(reset=True, actor="tester")
    check("demo reset", d3["pages_created"] == len(DEMO_PAGES) and d3["pages_skipped"] == 0
          and svc.demo_status()["mode"] == "demo" and svc.count_pages() == len(DEMO_PAGES) + 2)
    check("demo pending queue", svc.list_submissions("pending")["counts"]["pending"] == 2)
    check("api demo get", cl.get("/api/demo").get_json()["data"]["loaded"] is True)
    check("api demo post", cl.post("/api/demo", json={"action": "reset"}).get_json()["data"]["demo"]["mode"] == "demo")
    web_demo = cl.post("/demo", data={"action": "append"})
    check("web demo post", web_demo.status_code in (301, 302, 303) and "demo=" in web_demo.headers.get("Location", ""))
    home_html = cl.get("/").get_data(as_text=True)
    check("web demo card", "加入演示数据" in home_html and "使用演示数据" in home_html)
    check("web mobile viewport", 'name="viewport"' in home_html and "manifest.webmanifest" in home_html)
    check("manifest", cl.get("/manifest.webmanifest").status_code == 200)
    check("web search mobile ok", cl.get("/search?q=发布").status_code == 200)

    passed = sum(1 for _, ok in checks if ok)
    for name, ok in checks:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    print("SELFTEST %s passed=%d/%d" % ("OK" if passed == len(checks) else "FAILED", passed, len(checks)))
    return 0 if passed == len(checks) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wiki_lf_service",
                                 description="zWiki-LF wiki service over LingoFuse (App Wiki) + local web UI")
    ap.add_argument("--config", default=None)
    ap.add_argument("--endpoint", default=None)
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--web-only", action="store_true")
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--demo", action="store_true",
                    help="add the built-in Chinese demo data on start (keeps existing pages)")
    ap.add_argument("--demo-reset", action="store_true",
                    help="reset the wiki to the built-in Chinese demo data on start (wipes current content)")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    from zwikilf import config as cfgmod
    from zwikilf.service import WikiService

    cfg = cfgmod.load_config(args.config)
    if args.endpoint:
        cfg["endpoint"] = args.endpoint
    if args.host:
        cfg["host"] = args.host
    if args.port:
        cfg["port"] = args.port
    cfgmod.ensure_runtime_dirs(cfg)

    if args.selftest:
        return _selftest(cfg)
    if args.info or args.health:
        svc = WikiService(cfg)
        print(json.dumps(svc.info() if args.info else svc.health(), ensure_ascii=False, indent=2))
        return 0

    log_path = os.path.join(cfg["log_dir"], "wiki_service.log")
    tee = _Tee(log_path)
    svc = WikiService(cfg)
    host = cfg.get("host", "127.0.0.1")
    port = int(cfg.get("port", 8790))
    demo_mode = "reset" if args.demo_reset else ("append" if args.demo else str(cfg.get("demo_on_start") or "").strip().lower())
    if demo_mode in ("reset", "use", "replace", "append", "load", "add", "join"):
        dres = svc.load_demo(reset=demo_mode in ("reset", "use", "replace"), actor="service-start")
        tee.log("[wiki.service] demo data (%s): pages_created=%d skipped=%d revisions=%d submissions=%d reviewed=%d -> mode=%s"
                % (demo_mode, dres["pages_created"], dres["pages_skipped"], dres["revisions_added"],
                   dres["submissions_created"], dres["submissions_reviewed"], dres["demo"]["mode"]))
    if not args.no_web:
        try:
            _start_web(cfg, svc, host, port)
            tee.log("[wiki.service] web UI on http://%s:%s/ (db=%s)" % (host, port, cfg["db_path"]))
            if host in ("0.0.0.0", "::", ""):
                tee.log("[wiki.service] local: http://127.0.0.1:%s/" % port)
                for url in cfgmod.lan_urls(cfg):
                    tee.log("[wiki.service] phone / LAN access: %s" % url)
                tee.log("[wiki.service] 手机与电脑连同一 Wi-Fi，用浏览器打开上面的手机地址即可浏览与搜索"
                        "（若无法访问，请在 Windows 防火墙放行 TCP %s 端口）" % port)
        except Exception as exc:  # noqa: BLE001
            tee.log("[wiki.service] web UI failed to start: %s: %s" % (type(exc).__name__, exc))
            if args.web_only:
                return 2
    if args.web_only:
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        return 0

    from zwikilf.lfbridge import WikiLFService

    lf = WikiLFService(cfg, endpoint=cfg.get("endpoint"), logger=tee.log, verbose=args.verbose, service=svc)
    try:
        lf.start()
    except Exception as exc:  # noqa: BLE001
        tee.log("[wiki.service] failed to start LingoFuse service: %s: %s" % (type(exc).__name__, exc))
        return 2
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        lf.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())