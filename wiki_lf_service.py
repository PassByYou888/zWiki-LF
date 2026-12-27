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
    # Self test must be hermetic: never inherit a live RAG / AgentHub endpoint
    # from the operator's config/service.json (it may be offline).
    c["rag"] = {"base_url": "", "token": "", "timeout_s": 1, "auto_push": False,
                "wiki_url": "", "category": "z-agenthub"}
    c["agenthub"] = {"base_url": "", "token": "", "timeout_s": 1}
    c["library"] = dict(cfg.get("library") or {})
    c["library"]["split_max_mb"] = 64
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
    check("web rag standalone card", "Z-AgentHub RAG 协同" in home_html and "独立运行" in home_html)

    # ---- v0.3: optional Z-AgentHub RAG collaboration (mock Hub on 127.0.0.1)
    import urllib.parse
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from zwikilf.proto import E_FORBIDDEN, E_INTERNAL
    from zwikilf.service import WikiService as _WikiService

    calls = []

    class _MockHub(BaseHTTPRequestHandler):
        def log_message(self, *_a):
            return

        def _send(self, obj, status=200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            calls.append(("GET", path, None, self.headers.get("Authorization")))
            if path == "/api/weaver/status":
                self._send({
                    "ok": True, "enabled": True,
                    "rag": {"stats": {"documents": 7, "chunks": 21, "chars": 5000},
                            "embedding": {"mode": "hash"}, "top_k": 5, "alpha": 0.65},
                    "weaver": {"wiki": {"enabled": True, "connected": True,
                                        "base_url": "http://127.0.0.1:8790", "category": "z-agenthub",
                                        "stats": {"pages": 7}}},
                })
            else:
                self._send({"ok": False, "error": "not found"}, 404)

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            auth = self.headers.get("Authorization") or ""
            calls.append(("POST", path, payload, auth))
            if auth != "Bearer test-token":
                self._send({"ok": False, "error": "缺少访问令牌"}, 401)
                return
            if path == "/mcp":
                method = str(payload.get("method") or "")
                rid = payload.get("id")
                if method.startswith("notifications/"):
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if method == "initialize":
                    result = {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "mock-z-agenthub", "version": "0.4.0"},
                    }
                elif method == "tools/list":
                    result = {"tools": [
                        {"name": "mcp__zwiki__wiki_search", "description": "经 Hub 调用 Wiki 搜索",
                         "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
                        {"name": "mcp__zwiki__wiki_submit", "description": "经 Hub 提交 Wiki 条目",
                         "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}}}},
                        {"name": "builtin_echo", "description": "Mock Hub 内置工具",
                         "inputSchema": {"type": "object", "properties": {}}},
                    ]}
                elif method == "tools/call":
                    params = payload.get("params") or {}
                    tname = str(params.get("name") or "")
                    targs = params.get("arguments") or {}
                    if tname == "mcp__zwiki__wiki_search":
                        body = {"ok": True, "data": {"query": targs.get("q"), "results": [
                            {"slug": "部署与发布手册", "title": "部署与发布手册"}]}}
                        result = {"content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}],
                                  "isError": False, "structuredContent": body}
                    elif tname == "builtin_echo":
                        body = {"ok": True, "data": {"echo": targs}}
                        result = {"content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}],
                                  "isError": False}
                    else:
                        body = {"ok": False, "error": {"code": "UNKNOWN_TOOL", "message": "unknown tool: %s" % tname}}
                        result = {"content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}],
                                  "isError": True}
                else:
                    self._send({"jsonrpc": "2.0", "id": rid,
                                "error": {"code": -32601, "message": "method not found: %s" % method}})
                    return
                self._send({"jsonrpc": "2.0", "id": rid, "result": result})
                return
            if path == "/api/weaver/wiki/sync":
                self._send({"ok": True, "total": 7, "ingested": 2, "unchanged": 5, "failed": 0, "documents": []})
            elif path == "/api/rag/search":
                self._send({"ok": True, "query": payload.get("query"),
                            "hits": [{"doc_id": "d1", "title": "部署与发布手册", "score": 0.9,
                                      "source": "wiki:部署与发布手册"}]})
            elif path == "/api/rag/ask":
                if payload.get("question") == "trigger-500":
                    self._send({"ok": False, "error": "upstream rag exploded"}, 500)
                else:
                    self._send({"ok": True, "answer": "测试答案", "citations": [], "hits": []})
            elif path == "/api/rag/ingest":
                self._send({"ok": True, "status": "ingested", "doc_id": "doc-mock-1"})
            else:
                self._send({"ok": False, "error": "not found"}, 404)

    mock = ThreadingHTTPServer(("127.0.0.1", 0), _MockHub)
    mock_port = mock.server_address[1]
    mock_thread = threading.Thread(target=mock.serve_forever, name="zwiki-selftest-mock-rag", daemon=True)
    mock_thread.start()
    try:
        c_rag = dict(c)
        c_rag["db_path"] = os.path.join(tmp, "wiki_rag.db")
        c_rag["admin_token"] = "adm-secret"
        c_rag["submit_token"] = ""
        c_rag["rag"] = {
            "base_url": "http://127.0.0.1:%d" % mock_port,
            "token": "test-token", "timeout_s": 3, "auto_push": False,
            "wiki_url": "", "category": "z-agenthub",
        }
        svc_rag = _WikiService(c_rag)
        st = svc_rag.rag_status(probe=True, force=True)
        check("rag status", st["configured"] and st["connected"] and st["rag_documents"] == 7
              and st["rag_chunks"] == 21 and st["wiki_bridge"]["connected"] is True)
        calls.clear()
        sy = svc_rag.rag_sync(max_pages=100)
        check("rag sync", sy["mode"] == "weaver_sync" and sy["result"]["ingested"] == 2
              and any(x[1] == "/api/weaver/wiki/sync" and x[2].get("max_pages") == 100
                      and x[3] == "Bearer test-token" for x in calls))
        sr = svc_rag.rag_search("发布", top_k=3)
        check("rag search", len(sr["hits"]) == 1
              and any(x[1] == "/api/rag/search" and x[2].get("query") == "发布" for x in calls))
        ak = svc_rag.rag_ask("上线前检查什么", top_k=2)
        check("rag ask", ak["answer"] == "测试答案")
        pu = svc_rag.rag_sync(slug="首页")
        push_calls = [x for x in calls if x[1] == "/api/rag/ingest"]
        check("rag push page", pu["mode"] == "page" and len(push_calls) == 1
              and push_calls[0][2].get("source") == "wiki:首页"
              and "# 首页" in push_calls[0][2].get("text", "")
              and "wiki" in push_calls[0][2].get("tags", []))

        c_auto = dict(c_rag)
        c_auto["db_path"] = os.path.join(tmp, "wiki_rag_auto.db")
        c_auto["rag"] = dict(c_rag["rag"])
        c_auto["rag"]["auto_push"] = True
        svc_auto = _WikiService(c_auto)
        calls.clear()
        saved = svc_auto.save_page(title="自动推送测试页", content="# 自动推送测试页\n\n正文 alpha。",
                                   author="tester", comment="auto", source="web")
        auto_calls = [x for x in calls if x[1] == "/api/rag/ingest"
                      and (x[2] or {}).get("source") == "wiki:自动推送测试页"]
        check("rag auto push", saved.get("rag", {}).get("pushed") is True and len(auto_calls) == 1
              and "正文 alpha" in auto_calls[0][2].get("text", ""))

        c_down = dict(c_auto)
        c_down["db_path"] = os.path.join(tmp, "wiki_rag_down.db")
        c_down["rag"] = dict(c_auto["rag"])
        c_down["rag"]["base_url"] = "http://127.0.0.1:1"
        c_down["rag"]["timeout_s"] = 0.5
        svc_down = _WikiService(c_down)
        saved2 = svc_down.save_page(title="RAG 离线写入测试", content="离线仍可保存", author="tester", source="web")
        check("rag failure isolated", saved2["created"] is True
              and saved2.get("rag", {}).get("pushed") is False
              and "离线仍可保存" in svc_down.get_page("RAG 离线写入测试")["content"])

        c_bad = dict(c_rag)
        c_bad["db_path"] = os.path.join(tmp, "wiki_rag_bad.db")
        c_bad["rag"] = dict(c_rag["rag"])
        c_bad["rag"]["token"] = "wrong"
        svc_bad = _WikiService(c_bad)
        bad_code = None
        try:
            svc_bad.rag_ask("x")
        except Exception as exc:  # noqa: BLE001
            bad_code = getattr(exc, "code", None)
        check("rag auth error", bad_code == E_FORBIDDEN)

        upstream_code = None
        try:
            svc_rag.rag_ask("trigger-500")
        except Exception as exc:  # noqa: BLE001
            upstream_code = getattr(exc, "code", None)
        check("rag upstream 500 -> INTERNAL", upstream_code == E_INTERNAL)

        app_rag = create_app(c_rag, service=svc_rag)
        cl_rag = app_rag.test_client()
        j = cl_rag.get("/api/rag?force=1").get_json()
        check("api rag status", j["ok"] and j["data"]["connected"] is True)
        check("api rag sync forbidden", cl_rag.post("/api/rag/sync", json={}).status_code == 403)
        ok_sync = cl_rag.post("/api/rag/sync", json={"full": True},
                              headers={"X-Wiki-Token": "adm-secret"}).get_json()
        check("api rag sync", ok_sync["ok"] and ok_sync["data"]["mode"] == "weaver_sync")
        ok_search = cl_rag.post("/api/rag/search", json={"query": "发布", "top_k": 2}).get_json()
        check("api rag search", ok_search["ok"] and ok_search["data"]["hits"][0]["title"] == "部署与发布手册")
        ok_ask = cl_rag.post("/api/rag/ask", json={"question": "上线前要检查什么"}).get_json()
        check("api rag ask", ok_ask["ok"] and ok_ask["data"]["answer"] == "测试答案")
        check("api rag empty query 400", cl_rag.post("/api/rag/search", json={"query": ""}).status_code == 400)
        html_rag = cl_rag.get("/").get_data(as_text=True)
        check("web rag card connected", "Z-AgentHub RAG 协同" in html_rag and "已连接" in html_rag)
        check("rag standalone default", svc.rag_status(probe=False)["configured"] is False
              and svc.rag_status(probe=False)["mode"] == "standalone")

        # ---- v0.4: native MCP server (HTTP + stdio) + front-end maintenance console + Hub MCP
        import io

        from zwikilf.mcp import WikiMCPCore, stdio_main

        c_mcp = dict(c)
        c_mcp["db_path"] = os.path.join(tmp, "wiki_mcp.db")
        c_mcp["mcp"] = {"http_enabled": True, "token": "mcp-secret", "server_name": "zwiki-lf-mcp",
                        "allow_writes": True, "max_body_bytes": 2 * 1024 * 1024}
        c_mcp["agenthub"] = {"base_url": "http://127.0.0.1:%d" % mock_port,
                             "token": "test-token", "timeout_s": 3}
        svc_mcp = _WikiService(c_mcp)
        app_mcp = create_app(c_mcp, service=svc_mcp)
        cl_mcp = app_mcp.test_client()
        AUTH = {"Authorization": "Bearer mcp-secret"}
        check("mcp GET 405", cl_mcp.get("/mcp").status_code == 405)
        opt = cl_mcp.options("/mcp")
        check("mcp OPTIONS 204", opt.status_code == 204 and "POST" in (opt.headers.get("Allow") or ""))
        check("mcp unauthorized 401", cl_mcp.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401)
        init_r = cl_mcp.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                           "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                      "clientInfo": {"name": "selftest", "version": "1"}}},
                             headers=AUTH)
        init_j = init_r.get_json()
        check("mcp initialize", init_r.status_code == 200 and init_j["result"]["protocolVersion"] == "2025-06-18"
              and init_j["result"]["serverInfo"]["name"] == "zwiki-lf-mcp"
              and "tools" in init_j["result"]["capabilities"])
        note = cl_mcp.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                           headers=AUTH)
        check("mcp notification 202", note.status_code == 202 and not note.get_data())
        ping = cl_mcp.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "ping"}, headers=AUTH).get_json()
        check("mcp ping", ping.get("result") == {})
        tlist = cl_mcp.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
                            headers=AUTH).get_json()
        tool_names = [t["name"] for t in tlist["result"]["tools"]]
        expected_tools = ["wiki_status", "wiki_list_pages", "wiki_get_page", "wiki_search", "wiki_history",
                          "wiki_diff", "wiki_recent", "wiki_submissions", "wiki_submission", "wiki_demo_status",
                          "wiki_save_page", "wiki_delete_page", "wiki_revert_page", "wiki_submit", "wiki_ingest",
                          "wiki_review", "wiki_demo_load", "wiki_import_web",
                          "wiki_import_capabilities", "wiki_import_docs", "wiki_import_job",
                          "wiki_rag_status", "wiki_rag_sync", "wiki_rag_search", "wiki_rag_ask",
                          "wiki_library_capabilities", "wiki_library_list", "wiki_library_get",
                          "wiki_library_submit", "wiki_library_split"]
        check("mcp tools/list 30 tools", len(tool_names) == len(expected_tools)
              and all(n in tool_names for n in expected_tools))
        check("mcp tool schema shape", all(
            t.get("inputSchema", {}).get("type") == "object" and t.get("description")
            for t in tlist["result"]["tools"]))

        def mcp_call(name, arguments=None, client=None, rid=10):
            resp = (client or cl_mcp).post("/mcp", json={
                "jsonrpc": "2.0", "id": rid, "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }, headers=AUTH).get_json()
            result = resp["result"]
            payload = json.loads(result["content"][0]["text"])
            return result, payload

        call_res, call_pay = mcp_call("wiki_search", {"q": "Wiki", "limit": 3})
        check("mcp tools/call search", call_res["isError"] is False and call_pay["ok"] is True
              and call_pay["data"]["total"] >= 1 and call_res.get("structuredContent", {}).get("ok") is True)
        st_res, st_pay = mcp_call("wiki_status")
        check("mcp tools/call status", st_pay["ok"] and st_pay["data"]["mcp"]["tool_count"] == len(expected_tools)
              and st_pay["data"]["service"] == "zWiki-LF")
        unk_res, unk_pay = mcp_call("no_such_tool")
        check("mcp unknown tool isError", unk_res["isError"] is True
              and unk_pay["error"]["code"] == "UNKNOWN_TOOL")
        parse_resp = cl_mcp.post("/mcp", data="{not json", content_type="application/json", headers=AUTH).get_json()
        check("mcp parse error -32700", parse_resp["error"]["code"] == -32700)
        bad_req = cl_mcp.post("/mcp", json={"jsonrpc": "1.0", "id": 9, "method": "ping"}, headers=AUTH).get_json()
        check("mcp invalid request -32600", bad_req["error"]["code"] == -32600)
        batch_resp = cl_mcp.post("/mcp", json=[
            {"jsonrpc": "2.0", "id": 21, "method": "ping"},
            {"jsonrpc": "2.0", "id": 22, "method": "tools/list"},
        ], headers=AUTH).get_json()
        check("mcp batch", isinstance(batch_resp, list) and len(batch_resp) == 2
              and batch_resp[0]["result"] == {} and len(batch_resp[1]["result"]["tools"]) == len(expected_tools))
        too_big = cl_mcp.post("/mcp", data=b"x" * (2 * 1024 * 1024 + 10), content_type="application/json", headers=AUTH)
        check("mcp body limit 400", too_big.status_code == 400)

        save_res, save_pay = mcp_call("wiki_save_page", {
            "title": "MCP 页面", "content": "# MCP 页面\n\n来自 MCP 正文，见 [[首页]]。",
            "summary": "MCP selftest", "author": "mcp-tester", "category": "docs", "tags": "MCP,测试",
        })
        mcp_slug = (save_pay.get("data") or {}).get("slug") or ""
        check("mcp save_page", save_res["isError"] is False and save_pay["data"]["created"] is True
              and save_pay["data"]["rev"] == 1 and bool(mcp_slug))
        get_res, get_pay = mcp_call("wiki_get_page", {"slug": mcp_slug, "with_history": True})
        check("mcp get_page", get_pay["ok"] and "来自 MCP 正文" in get_pay["data"]["content"]
              and len(get_pay["data"].get("history") or []) == 1)
        hist_res, hist_pay = mcp_call("wiki_history", {"slug": mcp_slug})
        check("mcp history", hist_pay["ok"] and len(hist_pay["data"]["history"]) == 1)
        upd_res, upd_pay = mcp_call("wiki_save_page", {
            "slug": mcp_slug, "title": "MCP 页面", "content": "# MCP 页面\n\n来自 MCP 正文第二版。",
            "author": "mcp-tester", "comment": "MCP update",
        })
        check("mcp update_page rev2", upd_pay["ok"] and upd_pay["data"]["created"] is False
              and upd_pay["data"]["rev"] == 2)
        diff_res, diff_pay = mcp_call("wiki_diff", {"slug": mcp_slug, "from_rev": 1, "to_rev": 2})
        check("mcp diff", diff_pay["ok"] and "第二版" in diff_pay["data"]["diff"] and diff_pay["data"]["added"] >= 1)
        rev_res, rev_pay = mcp_call("wiki_revert_page", {"slug": mcp_slug, "rev": 1, "actor": "mcp-tester"})
        check("mcp revert_page", rev_pay["ok"] and rev_pay["data"]["rev"] == 3)
        pages_res, pages_pay = mcp_call("wiki_list_pages", {"category": "docs", "limit": 20})
        check("mcp list_pages", pages_pay["ok"] and any(p["slug"] == mcp_slug for p in pages_pay["data"]["pages"]))
        recent_res, recent_pay = mcp_call("wiki_recent", {"limit": 10})
        check("mcp recent", recent_pay["ok"] and len(recent_pay["data"]["items"]) >= 1)

        # ---- v0.10 media & file library (MCP + Range playback + split page)
        lib_png = os.path.join(tmp, "selftest_图.png")
        with open(lib_png, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
        lib_sub_res, lib_sub_pay = mcp_call("wiki_library_submit", {
            "paths": [lib_png], "mode": "archive", "tags": "selftest, 媒体"})
        lib_item = (lib_sub_pay.get("data") or {}).get("items", [{}])[0].get("item") or {}
        lib_sha = lib_item.get("sha256", "")
        check("mcp library submit archive", lib_sub_res["isError"] is False and lib_sub_pay["ok"]
              and lib_item.get("kind") == "image" and len(lib_sha) == 64)
        rng_resp = cl_mcp.get("/media/library/" + lib_sha, headers={"Range": "bytes=0-7"})
        check("media library range 206", rng_resp.status_code == 206 and len(rng_resp.data) == 8
              and rng_resp.headers.get("Content-Range", "").startswith("bytes 0-7/"))
        lib_list_res, lib_list_pay = mcp_call("wiki_library_list", {"q": "selftest", "kind": "image"})
        check("mcp library list/search", lib_list_pay["ok"] and lib_list_pay["data"]["total"] >= 1)
        lib_split_res, lib_split_pay = mcp_call("wiki_library_split", {"id": lib_item.get("id"),
                                                                       "title": "selftest_媒体页"})
        check("mcp library split -> page", lib_split_res["isError"] is False and lib_split_pay["ok"]
              and lib_split_pay["data"].get("target") == "page"
              and bool(lib_split_pay["data"].get("page", {}).get("slug")))
        if lib_split_pay.get("data", {}).get("page", {}).get("slug"):
            media_html = cl_mcp.get("/wiki/" + lib_split_pay["data"]["page"]["slug"]).get_data(as_text=True)
            check("media page embeds library image", "/media/library/" + lib_sha in media_html)
        else:
            check("media page embeds library image", False)
        lib_cap_res, lib_cap_pay = mcp_call("wiki_library_capabilities")
        check("mcp library capabilities", lib_cap_pay["ok"] and len(lib_cap_pay["data"].get("modes") or []) == 2)

        sub_res, sub_pay = mcp_call("wiki_submit", {
            "title": "MCP 外部提交", "content": "来自 MCP 工具流的正文。", "source": "mcp-selftest",
            "author": "mcp-crawler", "url": "https://example.org/mcp-submit", "category": "docs",
            "tags": "MCP,爬虫",
        })
        mcp_sub_id = (sub_pay.get("data") or {}).get("submission", {}).get("id")
        check("mcp submit pending", sub_res["isError"] is False and sub_pay["ok"] is True
              and sub_pay["data"]["submission"]["status"] == "pending" and bool(mcp_sub_id))
        subs_res, subs_pay = mcp_call("wiki_submissions", {"status": "pending", "limit": 50})
        check("mcp submissions", subs_pay["ok"] and any(s["id"] == mcp_sub_id for s in subs_pay["data"]["submissions"]))
        one_res, one_pay = mcp_call("wiki_submission", {"id": mcp_sub_id})
        check("mcp submission detail", one_pay["ok"] and one_pay["data"]["title"] == "MCP 外部提交")
        ing_res, ing_pay = mcp_call("wiki_ingest", {"items": [
            {"title": "MCP 批量一", "content": "批量正文一"}, {"title": "MCP 批量二", "content": "批量正文二"},
        ], "source": "mcp-batch"})
        check("mcp ingest", ing_pay["ok"] and ing_pay["data"]["accepted"] == 2)
        rev_res, rev_pay = mcp_call("wiki_review", {"id": mcp_sub_id, "action": "approve",
                                                     "reviewer": "mcp-reviewer", "note": "ok via mcp"})
        check("mcp review approve", rev_pay["ok"] and rev_pay["data"]["status"] == "approved")
        demo_s_res, demo_s_pay = mcp_call("wiki_demo_status")
        check("mcp demo_status", demo_s_pay["ok"] and "pages_total" in demo_s_pay["data"])
        demo_l_res, demo_l_pay = mcp_call("wiki_demo_load", {"action": "load"})
        demo_l2_res, demo_l2_pay = mcp_call("wiki_demo_load", {"action": "load"})
        check("mcp demo_load append", demo_l_pay["ok"] and demo_l_pay["data"]["pages_created"] >= 1
              and demo_l2_pay["ok"] and demo_l2_pay["data"]["pages_created"] == 0)
        rag_s_res, rag_s_pay = mcp_call("wiki_rag_status", {"probe": False})
        check("mcp rag_status", rag_s_pay["ok"] and rag_s_pay["data"]["configured"] is False)
        rag_search_res, rag_search_pay = mcp_call("wiki_rag_search", {"query": "x"})
        check("mcp rag_search not configured isError", rag_search_res["isError"] is True
              and rag_search_pay["ok"] is False)

        # read-only mode blocks write tools, keeps read tools working
        c_ro = dict(c_mcp)
        c_ro["db_path"] = os.path.join(tmp, "wiki_mcp_ro.db")
        c_ro["mcp"] = dict(c_mcp["mcp"])
        c_ro["mcp"]["allow_writes"] = False
        svc_ro = _WikiService(c_ro)
        app_ro = create_app(c_ro, service=svc_ro)
        cl_ro = app_ro.test_client()
        ro_res, ro_pay = mcp_call("wiki_save_page", {"title": "只读测试", "content": "x"},
                                  client=cl_ro, rid=30)
        check("mcp read-only blocks write", ro_res["isError"] is True and ro_pay["error"]["code"] == "FORBIDDEN")
        ro_ok_res, ro_ok_pay = mcp_call("wiki_status", client=cl_ro, rid=31)
        check("mcp read-only allows read", ro_ok_pay["ok"] and ro_ok_pay["data"]["mcp"]["allow_writes"] is False)

        # stdio transport (same core, newline-delimited JSON-RPC)
        core = WikiMCPCore(svc_mcp, c_mcp)
        stdio_in = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n" +
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n" +
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n" +
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                        "params": {"name": "wiki_search", "arguments": {"q": "发布", "limit": 2}}}) + "\n"
        )
        stdio_out = io.StringIO()
        stdio_main(core, stdin=stdio_in, stdout=stdio_out, stderr=io.StringIO())
        lines = [json.loads(x) for x in stdio_out.getvalue().splitlines() if x.strip()]
        stdio_payload = json.loads(lines[2]["result"]["content"][0]["text"])
        check("mcp stdio transport", len(lines) == 3 and lines[0]["result"]["protocolVersion"] == "2025-06-18"
              and len(lines[1]["result"]["tools"]) == len(expected_tools)
              and lines[2]["id"] == 3 and stdio_payload["ok"] and stdio_payload["data"]["total"] >= 1)

        # front-end workbench + MCP panel + submit page + Hub MCP proxy
        console_html = cl_mcp.get("/console").get_data(as_text=True)
        check("web console page", "MCP 工具调用" in console_html and "Z-AgentHub 工具" in console_html
              and "本机 Wiki MCP" in console_html and "mcp__zwiki__wiki_search" in console_html)
        check("web console connected card", "已连接 · 3 个工具" in console_html
              and "Wiki 工具 2 个" in console_html)
        check("web mcp status api", cl_mcp.get("/api/mcp/status?force=1").get_json()["data"]["server"]["tool_count"] == len(expected_tools))
        local_call = cl_mcp.post("/api/mcp/local-call", json={"name": "wiki_search",
                                                               "arguments": {"q": "发布", "limit": 2}}).get_json()
        check("api local mcp call", local_call["ok"] and local_call["data"]["result"]["ok"]
              and local_call["data"]["result"]["parsed"]["data"]["total"] >= 1)
        hub_tools = cl_mcp.get("/api/agenthub/tools").get_json()
        check("api agenthub tools", hub_tools["ok"] and hub_tools["data"]["tool_count"] == 3)
        hub_call = cl_mcp.post("/api/agenthub/call", json={
            "name": "mcp__zwiki__wiki_search", "arguments": {"q": "发布"}}).get_json()
        check("api agenthub call", hub_call["ok"] and hub_call["data"]["result"]["ok"]
              and hub_call["data"]["result"]["parsed"]["data"]["query"] == "发布")
        hub_bad = cl_mcp.post("/api/agenthub/call", json={"name": "nope", "arguments": {}})
        hub_bad_j = hub_bad.get_json()
        check("api agenthub tool error envelope", hub_bad.status_code == 200
              and hub_bad_j["ok"] and hub_bad_j["data"]["result"]["is_error"] is True)
        check("api agenthub invalid args", cl_mcp.post("/api/agenthub/call", json={"name": "", "arguments": {}}).status_code == 400)
        submit_page = cl_mcp.get("/submit")
        submit_html = submit_page.get_data(as_text=True)
        check("web submit page", submit_page.status_code == 200 and "提交到审核队列" in submit_html
              and "wiki_submit" in submit_html and "用 MCP 提交" in submit_html)
        bad_submit = cl_mcp.post("/submit", data={"title": "", "content": ""})
        check("web submit validation 400", bad_submit.status_code == 400)
        ok_submit = cl_mcp.post("/submit", data={
            "source": "web-form-selftest", "author": "tester", "title": "网页表单提交条目",
            "content": "## 网页提交\n\n来自网页表单的正文。", "category": "docs",
            "tags": "网页,提交", "summary": "网页表单提交摘要",
        })
        loc = ok_submit.headers.get("Location", "")
        check("web submit post redirect", ok_submit.status_code in (301, 302, 303)
              and "/review/" in loc and "submitted=1" in loc)
        detail_html = cl_mcp.get(loc.split("?")[0] + "?submitted=1").get_data(as_text=True) if loc else ""
        check("web submit detail notice", "提交到审核队列" in detail_html and "已提交到审核队列" in detail_html)
        llms = cl_mcp.get("/llms.txt").get_data(as_text=True)
        check("llms mentions mcp", "/mcp" in llms and "wiki_mcp.py --stdio" in llms and "sources.mcp_servers" in llms)
    finally:
        mock.shutdown()
        mock.server_close()

    # ---- v0.5: online editing workbench + mobile editing + conflict guard
    from zwikilf.proto import E_CONFLICT, ProtocolError

    new_html = cl.get("/new").get_data(as_text=True)
    check("web editor new workbench", all(x in new_html for x in (
        'id="editorForm"', 'data-view="edit"', 'data-md="bold"', 'data-md="wikilink"',
        'id="editorMeta"', 'id="draftBanner"', 'id="tabEdit"', 'id="tabPreview"',
        'id="previewToggleBtn"', 'id="savePageBtn"', 'name="base_rev"', "在线编辑器")))
    check("web editor mobile hints", "手机端" in new_html and "草稿" in new_html
          and "自动保存" in new_html and "预览" in new_html)
    cur_slug = "首页"
    cur = svc.get_page(cur_slug)
    cur_rev = int(cur["current_rev"])
    edit_html = cl.get("/edit/" + cur_slug).get_data(as_text=True)
    check("web editor edit page", ('name="base_rev" id="baseRevInput" value="%d"' % cur_rev) in edit_html
          and "修订 r%d" % cur_rev in edit_html and "draftBanner" in edit_html)
    base_content = cur["content"]
    save_ok = cl.post("/save", data={
        "is_new": "0", "slug": cur_slug, "base_rev": str(cur_rev), "title": cur["title"],
        "content": base_content + "\n\nv0.5 在线编辑保存测试。", "category": cur["category"],
        "tags": ", ".join(cur["tags"]), "author": "selftest-editor", "summary": "在线编辑工作台测试",
    })
    after = svc.get_page(cur_slug)
    check("web editor save with base_rev", save_ok.status_code in (301, 302, 303)
          and "?saved=1" in save_ok.headers.get("Location", "")
          and int(after["current_rev"]) == cur_rev + 1
          and "v0.5 在线编辑保存测试" in after["content"])
    check("web editor saved notice clears draft", "已保存" in cl.get("/wiki/" + cur_slug + "?saved=1").get_data(as_text=True))
    prev_rev = int(after["current_rev"])
    prev_content = after["content"]
    stale = cl.post("/save", data={
        "is_new": "0", "slug": cur_slug, "base_rev": str(cur_rev), "title": after["title"],
        "content": prev_content + "\n\n基于旧版本的冲突内容。", "category": after["category"],
        "tags": ", ".join(after["tags"]), "author": "selftest-conflict", "summary": "冲突测试",
    })
    stale_html = stale.get_data(as_text=True)
    still = svc.get_page(cur_slug)
    check("web editor stale base_rev returns 409", stale.status_code == 409
          and "页面已被其他人更新" in stale_html and "用我的版本覆盖保存" in stale_html
          and "加载最新版本继续编辑" in stale_html and "最新版本" in stale_html and "你的版本" in stale_html
          and int(still["current_rev"]) == prev_rev and "基于旧版本的冲突内容" not in still["content"])
    force = cl.post("/save", data={
        "is_new": "0", "slug": cur_slug, "base_rev": str(prev_rev), "force_overwrite": "1",
        "title": after["title"], "content": prev_content + "\n\n冲突后确认覆盖。",
        "category": after["category"], "tags": ", ".join(after["tags"]),
        "author": "selftest-overwrite", "summary": "覆盖保存测试",
    })
    forced = svc.get_page(cur_slug)
    check("web editor force overwrite", force.status_code in (301, 302, 303)
          and int(forced["current_rev"]) == prev_rev + 1 and "冲突后确认覆盖" in forced["content"])
    new_res = cl.post("/save", data={
        "is_new": "1", "base_rev": "0", "title": "在线编辑新建测试", "content": "# 在线编辑新建测试\n\n手机也能写。",
        "category": "docs", "tags": "在线编辑, 测试", "author": "selftest-new", "summary": "新建测试",
    })
    created = svc.get_page("在线编辑新建测试")
    check("web editor create page", new_res.status_code in (301, 302, 303)
          and created["current_rev"] == 1 and "手机也能写" in created["content"])
    collide = cl.post("/save", data={
        "is_new": "1", "base_rev": "0", "title": "在线编辑新建测试",
        "content": "# 同名冲突\n\n不应覆盖已有页面。", "category": "docs",
    })
    collided = svc.get_page("在线编辑新建测试")
    check("web editor new title conflict", collide.status_code == 409
          and "页面已被其他人更新" in collide.get_data(as_text=True)
          and "不应覆盖已有页面" not in collided["content"])
    try:
        svc.save_page(title=created["title"], content="x", base_rev=0, source="api")
        direct_conflict = False
    except ProtocolError as exc:
        direct_conflict = (exc.code == E_CONFLICT)
    check("service save_page base_rev conflict", direct_conflict)
    bad_save = cl.post("/save", data={"is_new": "1", "base_rev": "0", "title": "", "content": "x"})
    check("web editor missing title 400", bad_save.status_code == 400)
    tbl = cl.post("/api/preview", json={"content": "| 列 1 | 列 2 |\n| --- | --- |\n| 甲 | 乙 |"}).get_json()
    check("api preview table", tbl["ok"] and "<table>" in tbl["html"] and "甲" in tbl["html"])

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
                    help="add built-in demo data on start (keeps existing pages); pair with --demo-lang en for English")
    ap.add_argument("--demo-reset", action="store_true",
                    help="reset the wiki to built-in demo data only on start (wipes current content)")
    ap.add_argument("--demo-lang", default=None, choices=["zh-CN", "zh", "en"],
                    help="demo data language for --demo / --demo-reset / demo_on_start (zh-CN or en)")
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
    demo_lang_raw = str(args.demo_lang or cfg.get("demo_lang") or "").strip().lower()
    demo_lang = "en" if demo_lang_raw in ("en", "en-us", "en-gb") else "zh-CN"
    if demo_mode in ("reset", "use", "replace", "append", "load", "add", "join"):
        # Bilingual out of the box: when the user has not pinned a language,
        # load both the Chinese and English demo datasets (idempotent).
        demo_langs = [demo_lang] if demo_lang_raw else ["zh-CN", "en"]
        for lg in demo_langs:
            dres = svc.load_demo(reset=demo_mode in ("reset", "use", "replace"), actor="service-start", lang=lg)
            tee.log("[wiki.service] demo data (%s, lang=%s): pages_created=%d skipped=%d revisions=%d submissions=%d reviewed=%d -> mode=%s"
                    % (demo_mode, lg, dres["pages_created"], dres["pages_skipped"], dres["revisions_added"],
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