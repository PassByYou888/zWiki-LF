# -*- coding: utf-8 -*-
"""End-to-end smoke test: talk to a running zWiki-LF service over LingoFuse.

Usage:  python tests/lf_client_smoke.py [endpoint] [--shutdown-server]
"""

from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "src"))
if os.name == "nt":
    try:
        os.add_dll_directory(os.path.join(HERE, "deploy"))
    except Exception:  # noqa: BLE001
        pass
    os.environ["PATH"] = os.path.join(HERE, "deploy") + os.pathsep + os.environ.get("PATH", "")

from zwikilf import config  # noqa: E402

config.ensure_lingofuse_importable()
from lingofuse import C4  # noqa: E402


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    endpoint = args[0] if args else "ipc:wiki"
    shutdown = "--shutdown-server" in sys.argv
    client = C4("Wiki", endpoint, timeout=60000)
    checks = []
    tag = str(int(time.time()))[-6:]

    def check(name, cond, detail=""):
        checks.append((name, bool(cond)))
        print("[%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))

    info = client.json_call("wiki.info", {})
    check("info", info.get("ok") and info.get("data", {}).get("app") == "Wiki",
          "version=%s backend=%s" % (info.get("data", {}).get("version"), info.get("data", {}).get("backend")))

    health = client.json_call("wiki.health", {})
    check("health", health.get("ok") and health.get("data", {}).get("status") == "ok",
          "pages=%s pending=%s" % (health.get("data", {}).get("pages"), health.get("data", {}).get("pending")))

    ping = client.json_call("wiki.ping", {"note": "smoke"})
    check("ping", ping.get("ok") and ping.get("data", {}).get("pong") is True)

    lst = client.json_call("wiki.list", {"limit": 10})
    check("list", lst.get("ok") and lst.get("data", {}).get("total", 0) >= 3, "total=%s" % lst.get("data", {}).get("total"))

    demo = client.json_call("wiki.demo", {"action": "status"})
    dd = demo.get("data", {})
    check("demo_status", demo.get("ok") and dd.get("pages_total", 0) >= 10 and "mode" in dd,
          "mode=%s present=%s/%s" % (dd.get("mode"), dd.get("pages_present"), dd.get("pages_total")))
    demo_load = client.json_call("wiki.demo", {"action": "load", "actor": "smoke-bot"})
    dl = demo_load.get("data", {})
    check("demo_load", demo_load.get("ok") and dl.get("demo", {}).get("loaded") is True
          and dl.get("demo", {}).get("mode") == "demo",
          "pages_created=%s skipped=%s submissions_created=%s" % (
              dl.get("pages_created"), dl.get("pages_skipped"), dl.get("submissions_created")))

    title = "冒烟测试页-" + tag
    put = client.json_call("wiki.put", {
        "title": title, "content": "# 冒烟\n\n第一版正文，引用 [[首页]]。", "author": "smoke-bot",
        "tags": "smoke, lingofuse", "category": "docs", "comment": "smoke create"})
    pd = put.get("data", {})
    check("put_create", put.get("ok") and pd.get("created") is True and pd.get("rev") == 1,
          "slug=%s rev=%s" % (pd.get("slug"), pd.get("rev")))

    rag = client.json_call("wiki.rag_status", {"probe": False})
    rd = rag.get("data", {})
    check("rag_status_standalone", rag.get("ok") and rd.get("configured") is False and rd.get("mode") == "standalone",
          "mode=%s" % rd.get("mode"))
    rag_err = client.json_call("wiki.rag_search", {"query": "x"})
    check("rag_unconfigured_error", rag_err.get("ok") is False
          and rag_err.get("error", {}).get("code") == "INVALID_ARGUMENT",
          "code=%s" % rag_err.get("error", {}).get("code"))

    got = client.json_call("wiki.get", {"slug": title, "history": True})
    gd = got.get("data", {})
    check("get", got.get("ok") and gd.get("current_rev") == 1 and "第一版正文" in gd.get("content", ""),
          "backlinks=%s" % len(gd.get("backlinks") or []))

    put2 = client.json_call("wiki.put", {
        "title": title, "content": "# 冒烟\n\n第一版正文，引用 [[首页]]。\n\n第二版新增一行。",
        "author": "smoke-bot", "tags": "smoke, lingofuse", "category": "docs", "comment": "smoke update"})
    check("put_update", put2.get("ok") and put2.get("data", {}).get("rev") == 2 and put2.get("data", {}).get("created") is False)

    hist = client.json_call("wiki.history", {"slug": title})
    check("history", hist.get("ok") and len(hist.get("data", {}).get("history", [])) == 2)

    dif = client.json_call("wiki.diff", {"slug": title, "from_rev": 1, "to_rev": 2})
    check("diff", dif.get("ok") and "+第二版新增一行。" in dif.get("data", {}).get("diff", ""),
          "+%s -%s" % (dif.get("data", {}).get("added"), dif.get("data", {}).get("removed")))

    sub_title = "外部提交条目-" + tag
    sub = client.json_call("wiki.submit", {
        "title": sub_title, "content": "来自爬虫工具流的正文，补充 [[首页]]。\n\n- 要点一\n- 要点二",
        "source": "zCrawl-LF", "author": "crawler-bot", "summary": "爬虫回传条目",
        "tags": "爬虫, 外部", "category": "docs", "url": "https://example.org/item/" + tag,
        "dedupe_key": "smoke:" + tag})
    sd = sub.get("data", {})
    check("submit", sub.get("ok") and sd.get("duplicate") is False and sd.get("submission", {}).get("status") == "pending",
          "sid=%s" % sd.get("submission", {}).get("id"))

    dup = client.json_call("wiki.submit", {"title": sub_title, "content": "重复", "dedupe_key": "smoke:" + tag})
    check("submit_dedupe", dup.get("ok") and dup.get("data", {}).get("duplicate") is True)

    subs = client.json_call("wiki.submissions", {"status": "pending", "limit": 50})
    ids = [s.get("id") for s in subs.get("data", {}).get("submissions", [])]
    sid = sd.get("submission", {}).get("id")
    check("submissions_pending", subs.get("ok") and sid in ids, "pending=%s" % subs.get("data", {}).get("counts", {}).get("pending"))

    rev = client.json_call("wiki.review", {"id": sid, "action": "approve", "reviewer": "smoke-reviewer", "note": "ok"})
    rd = rev.get("data", {})
    check("review_approve", rev.get("ok") and rd.get("status") == "approved" and rd.get("created") is True,
          "slug=%s rev=%s" % (rd.get("slug"), rd.get("rev")))

    srch = client.json_call("wiki.search", {"q": "爬虫工具流", "limit": 10})
    hits = [r.get("slug") for r in srch.get("data", {}).get("results", [])]
    check("search", srch.get("ok") and any("外部提交条目-" + tag in (h or "") for h in hits), "hits=%s" % len(hits))

    ing = client.json_call("wiki.ingest", {
        "source": "zCrawl-LF", "author": "crawler-bot", "category": "docs", "tags": "批量",
        "items": [
            {"title": "批量条目A-" + tag, "content": "A 正文", "url": "https://example.org/a/" + tag},
            {"title": "批量条目B-" + tag, "content": "B 正文", "url": "https://example.org/b/" + tag},
            {"title": "", "content": "缺少标题"},
        ]})
    idd = ing.get("data", {})
    check("ingest", ing.get("ok") and idd.get("accepted") == 2 and idd.get("rejected") == 1,
          "accepted=%s rejected=%s" % (idd.get("accepted"), idd.get("rejected")))

    miss = client.json_call("wiki.get", {"slug": "不存在的页面-" + tag})
    check("error_not_found", miss.get("ok") is False and miss.get("error", {}).get("code") == "NOT_FOUND",
          "code=%s" % miss.get("error", {}).get("code"))

    bad = client.json_call("wiki.submit", {"title": "", "content": "x"})
    check("error_invalid_argument", bad.get("ok") is False and bad.get("error", {}).get("code") == "INVALID_ARGUMENT")

    # cleanup created pages
    for s in (title, sub_title):
        client.json_call("wiki.delete", {"slug": s, "actor": "smoke-bot"})
    for i in idd.get("accepted_ids", []):
        try:
            client.json_call("wiki.review", {"id": i, "action": "reject", "reviewer": "smoke-bot", "note": "cleanup"})
        except Exception:  # noqa: BLE001
            pass

    passed = sum(1 for _, c in checks if c)
    print("SMOKE %s passed=%d/%d" % ("PASS" if passed == len(checks) else "FAIL", passed, len(checks)))
    if shutdown:
        try:
            client.json_call("wiki.shutdown", {"reason": "smoke"})
            print("shutdown requested")
        except Exception as exc:  # noqa: BLE001
            print("shutdown call error (expected on teardown):", exc)
    else:
        try:
            client.json_call("wiki.bye", {"reason": "smoke"})
        except Exception as exc:  # noqa: BLE001
            print("bye call error:", exc)
    try:
        C4.full_cleanup()
    except Exception as exc:  # noqa: BLE001
        print("full_cleanup error:", exc)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001
        print("SMOKE FAIL:", type(exc).__name__, exc)
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)