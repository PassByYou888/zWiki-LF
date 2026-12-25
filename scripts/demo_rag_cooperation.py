#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Joint demo: zWiki-LF <-> Z-AgentHub RAG / Weaver cooperation.

Prerequisites (two independent services, run on the same machine or a LAN):

  1. zWiki-LF web service:  python wiki_lf_service.py --demo --host 127.0.0.1 --port 8790
  2. Z-AgentHub HTTP Hub:   python src/hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 19200
     with rag.enabled + rag.weaver.wiki_base_url = http://127.0.0.1:8790
     and rag.weaver.wiki_token matching zWiki's submit_token (if set).

Then run:

  python scripts/demo_rag_cooperation.py \
      --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 \
      --hub-token <operator token> [--wiki-admin-token <token>] [--keep-submission]

The script proves the bidirectional loop using only public HTTP APIs:
  RAG -> Wiki : Weaver syncs Wiki pages into RAG; RAG searches them; RAG submits a
                document back to the Wiki review queue.
  Wiki -> RAG : Wiki calls RAG status/search and pushes one page into RAG.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional, Tuple


def _error_text(body: Any) -> str:
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")
        if err:
            return str(err)
    return ""


def http_json(
    method: str,
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 60.0,
) -> Tuple[int, Dict[str, Any]]:
    data = None
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    try:
        body = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        body = {"ok": False, "error": "非 JSON 响应：" + raw[:200]}
    return status, body if isinstance(body, dict) else {"ok": False, "error": "非对象 JSON"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="zWiki-LF <-> Z-AgentHub RAG/Weaver joint cooperation demo")
    ap.add_argument("--wiki", default="http://127.0.0.1:8790", help="zWiki-LF base URL")
    ap.add_argument("--hub", default="http://127.0.0.1:19200", help="Z-AgentHub HTTP base URL")
    ap.add_argument("--hub-token", default=os.environ.get("Z_AGENTHUB_TOKEN", ""), help="Z-AgentHub bearer token")
    ap.add_argument("--wiki-admin-token", default=os.environ.get("ZWIKI_ADMIN_TOKEN", ""),
                    help="zWiki admin_token (only needed when configured)")
    ap.add_argument("--query", default="指南", help="search keyword used on both sides")
    ap.add_argument("--keep-submission", action="store_true",
                    help="leave the demo submission in the Wiki review queue (default: reject cleanup)")
    args = ap.parse_args(argv)

    wiki = args.wiki.rstrip("/")
    hub = args.hub.rstrip("/")
    hub_headers = {"Authorization": "Bearer " + args.hub_token} if args.hub_token else {}
    wiki_admin = {"X-Wiki-Token": args.wiki_admin_token} if args.wiki_admin_token else {}
    checks = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        checks.append((name, bool(cond)))
        print("[%s] %s%s" % ("PASS" if cond else "FAIL", name, (" — " + detail) if detail else ""))

    def hub_call(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        status, body = http_json(method, hub + path, payload, headers=hub_headers)
        if status >= 400 or body.get("ok") is False:
            raise RuntimeError("Hub %s %s -> HTTP %s: %s" % (method, path, status, _error_text(body) or body))
        return body

    def wiki_call(method: str, path: str, payload: Optional[Dict[str, Any]] = None,
                  admin: bool = False) -> Dict[str, Any]:
        status, body = http_json(method, wiki + path, payload, headers=(wiki_admin if admin else None))
        if status >= 400 or body.get("ok") is False:
            raise RuntimeError("Wiki %s %s -> HTTP %s: %s" % (method, path, status, _error_text(body) or body))
        return body.get("data") if isinstance(body.get("data"), (dict, list)) else {}

    try:
        # 1. both services are alive
        health = wiki_call("GET", "/api/health")
        check("1. zWiki health", health.get("status") == "ok",
              "pages=%s revisions=%s pending=%s" % (health.get("pages"), health.get("revisions"), health.get("pending")))
        wstatus = hub_call("GET", "/api/weaver/status?probe=1")
        rag = wstatus.get("rag") or {}
        stats = rag.get("stats") or {}
        wbridge = (wstatus.get("weaver") or {}).get("wiki") or {}
        check("2. Hub Weaver connected to Wiki", bool(wbridge.get("connected")),
              "hub=%s rag_docs=%s chunks=%s wiki_bridge=%s" % (
                  hub, stats.get("documents"), stats.get("chunks"), wbridge.get("connected")))

        # 2. RAG -> Wiki: Weaver pulls all Wiki pages into RAG
        sync = hub_call("POST", "/api/weaver/wiki/sync", {"full": True, "max_pages": 200})
        check("3. Weaver sync Wiki -> RAG", int(sync.get("failed") or 0) == 0 and int(sync.get("total") or 0) >= 1,
              "total=%s ingested=%s unchanged=%s failed=%s" % (
                  sync.get("total"), sync.get("ingested"), sync.get("unchanged"), sync.get("failed")))

        # 3. RAG search finds a synced Wiki page
        search = hub_call("POST", "/api/rag/search", {"query": args.query, "top_k": 3})
        hits = search.get("hits") or []
        wiki_sources = [str(h.get("source") or "") for h in hits if str(h.get("source") or "").startswith("wiki:")]
        check("4. RAG search hits Wiki-sourced docs", bool(wiki_sources),
              "query=%r hits=%s wiki_sources=%s" % (args.query, len(hits), wiki_sources[:3]))
        for h in hits[:3]:
            print("       - %s  [%s]  score=%s" % (h.get("title"), h.get("source"), h.get("score")))

        # 4. RAG -> Wiki: submit an RAG/Weaver document back to the Wiki review queue
        stamp = time.strftime("%Y%m%d-%H%M%S")
        sub = hub_call("POST", "/api/weaver/wiki/submit", {
            "title": "zWiki × Z-AgentHub RAG 协同演示 " + stamp,
            "content": "# zWiki × Z-AgentHub RAG 协同演示\n\n"
                       "这条记录由 Z-AgentHub Weaver 通过 Wiki 审核队列提交，用于验证 RAG -> Wiki 回写链路。\n",
            "summary": "RAG/Weaver 回写审核队列演示",
            "category": "z-agenthub",
            "tags": ["z-agenthub", "rag", "wiki"],
        })
        submission = ((sub.get("submission") or {}).get("submission")
                      if isinstance(sub.get("submission"), dict) else None) or {}
        sid = submission.get("id")
        check("5. Weaver submits RAG doc to Wiki review queue",
              bool(sid) and submission.get("status") == "pending", "submission_id=%s" % sid)

        pending = wiki_call("GET", "/api/submissions?status=pending")
        pending_ids = [s.get("id") for s in (pending.get("submissions") or [])]
        check("6. Wiki pending queue contains the submission", sid in pending_ids,
              "pending=%s" % (pending.get("counts") or {}).get("pending"))
        if sid and not args.keep_submission:
            rejected = wiki_call("POST", "/api/review",
                                 {"id": sid, "action": "reject", "reviewer": "rag-demo", "note": "demo cleanup"},
                                 admin=True)
            check("7. Demo submission cleaned up (rejected)", rejected.get("status") == "rejected")

        # 5. Wiki -> RAG: Wiki status, search, and single-page push
        wrag = wiki_call("GET", "/api/rag?force=1")
        check("8. Wiki reports RAG connected", bool(wrag.get("configured")) and bool(wrag.get("connected")),
              "docs=%s chunks=%s auto_push=%s" % (
                  wrag.get("rag_documents"), wrag.get("rag_chunks"), wrag.get("auto_push")))
        wsearch = wiki_call("POST", "/api/rag/search", {"query": args.query, "top_k": 3})
        check("9. Wiki asks RAG search", bool(wsearch.get("hits")),
              "hits=%s" % len(wsearch.get("hits") or []))

        pages = wiki_call("GET", "/api/pages?limit=1")
        first_slug = (pages.get("pages") or [{}])[0].get("slug") or "首页"
        pushed = wiki_call("POST", "/api/rag/sync", {"slug": first_slug}, admin=True)
        doc_id = ((pushed.get("result") or {}).get("doc_id")
                  if isinstance(pushed.get("result"), dict) else "")
        check("10. Wiki pushes a page into RAG", pushed.get("mode") == "page" and bool(doc_id),
              "slug=%s doc_id=%s" % (first_slug, doc_id))
    except Exception as exc:  # noqa: BLE001
        print("DEMO ERROR:", exc)
        checks.append(("demo completed without exception", False))

    passed = sum(1 for _, ok in checks if ok)
    print("RAG COOPERATION DEMO %s passed=%d/%d" % (
        "OK" if passed == len(checks) else "FAILED", passed, len(checks)))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())