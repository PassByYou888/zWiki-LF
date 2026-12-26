# -*- coding: utf-8 -*-
"""End-to-end test: zWiki-LF native MCP + real Z-AgentHub binding.

Starts a real zWiki-LF HTTP service and a real Z-AgentHub process, then checks:
1. zWiki-LF MCP over Streamable HTTP (POST /mcp) - auth, initialize, tools/list, tools/call, errors.
2. zWiki-LF MCP over stdio (wiki_mcp.py --stdio).
3. Z-AgentHub registers mcp__zwiki__* tools and calls them via Hub /mcp.
4. zWiki-LF front-end maintenance console proxies MCP through Z-AgentHub (/api/agenthub/* and /console).

Usage:
    python scripts/test_mcp_agenthub.py
    python scripts/test_mcp_agenthub.py --workdir <tmp-dir> --hub-port 19261
    python scripts/test_mcp_agenthub.py --agenthub-dir <Z-AgentHub-directory>

Only the Python standard library is used. The script exits non-zero on any failed check.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
WIKI_TOKEN = "e2e-zwiki-token"
HUB_TOKEN = "e2e-hub-token"
EXPECTED_TOOLS = [
    "wiki_status", "wiki_list_pages", "wiki_get_page", "wiki_search", "wiki_history",
    "wiki_diff", "wiki_recent", "wiki_submissions", "wiki_submission", "wiki_demo_status",
    "wiki_save_page", "wiki_delete_page", "wiki_revert_page", "wiki_submit", "wiki_ingest",
    "wiki_review", "wiki_demo_load", "wiki_rag_status", "wiki_rag_sync", "wiki_rag_search",
    "wiki_rag_ask",
]


class Checks:
    def __init__(self) -> None:
        self.results: List[Tuple[str, bool, str]] = []

    def add(self, name: str, cond: Any, detail: str = "") -> bool:
        ok = bool(cond)
        self.results.append((name, ok, detail))
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + detail) if (detail and not ok) else ""), flush=True)
        return ok

    @property
    def failed(self) -> int:
        return sum(1 for _, ok, _ in self.results if not ok)

    @property
    def total(self) -> int:
        return len(self.results)


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http_json(method: str, url: str, payload: Any = None, headers: Optional[Dict[str, str]] = None,
              timeout: float = 10.0, raw: bool = False) -> Tuple[int, Any, Dict[str, str]]:
    hdrs = {"Accept": "application/json, text/event-stream"}
    if payload is not None:
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            status = resp.status
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        status = exc.code
        resp_headers = {k.lower(): v for k, v in exc.headers.items()}
    if raw:
        return status, body, resp_headers
    try:
        parsed = json.loads(body) if body.strip() else None
    except Exception:  # noqa: BLE001
        parsed = body
    return status, parsed, resp_headers


def mcp_rpc(url: str, method: str, params: Optional[Dict[str, Any]] = None,
            token: str = WIKI_TOKEN, rid: int = 1) -> Tuple[int, Any]:
    headers = {"Authorization": "Bearer " + token} if token else {}
    payload: Dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not method.startswith("notifications/"):
        payload["id"] = rid
    status, body, _ = http_json("POST", url, payload, headers=headers)
    return status, body


def mcp_call(url: str, name: str, arguments: Optional[Dict[str, Any]] = None,
             token: str = WIKI_TOKEN, rid: int = 10) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    status, body = mcp_rpc(url, "tools/call", {"name": name, "arguments": arguments or {}}, token=token, rid=rid)
    if status != 200 or not isinstance(body, dict) or "result" not in body:
        return {"isError": True, "content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}]}, {
            "ok": False, "error": {"code": "HTTP_%s" % status, "message": "unexpected response"}}
    result = body["result"]
    text = ""
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            text += str(item.get("text") or "")
    try:
        parsed = json.loads(text) if text else {}
    except Exception:  # noqa: BLE001
        parsed = {"ok": False, "raw_text": text}
    return result, parsed


def wait_http(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 35.0,
              expect_status: int = 200) -> Optional[Tuple[int, Any]]:
    deadline = time.time() + timeout
    last: Any = None
    while time.time() < deadline:
        try:
            status, body, _ = http_json("GET", url, headers=headers, timeout=3.0)
            last = (status, body)
            if status == expect_status:
                return last
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        time.sleep(0.35)
    print("[warn] wait_http %s last=%r" % (url, last), flush=True)
    return None


def tail(path: Path, n: int = 30) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:  # noqa: BLE001
        return "(no log)"
    return "\n".join(lines[-n:])


def start_process(cmd: List[str], cwd: Path, log_path: Path) -> Tuple[subprocess.Popen, Any]:
    fh = open(log_path, "w", encoding="utf-8", errors="replace")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # Isolate from the developer's config/service.local.json (data_dir / demo data).
    env["ZWIKI_LF_SKIP_LOCAL"] = "1"
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT, env=env, text=True)
    return proc, fh


def stop_process(proc: Optional[subprocess.Popen], fh: Any = None) -> None:
    if proc is not None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except Exception:  # noqa: BLE001
                    pass
    if fh is not None:
        try:
            fh.close()
        except Exception:  # noqa: BLE001
            pass


def parse_hub_tool_text(result: Dict[str, Any]) -> Dict[str, Any]:
    """Extract the zWiki JSON payload from a Hub MCP tool result."""
    text = ""
    for item in (result.get("content") or []):
        if isinstance(item, dict) and item.get("type") == "text":
            text += str(item.get("text") or "")
    try:
        outer = json.loads(text) if text else {}
    except Exception:  # noqa: BLE001
        return {"ok": False, "raw": text}
    if isinstance(outer, dict) and isinstance(outer.get("result"), str):
        try:
            return json.loads(outer["result"])
        except Exception:  # noqa: BLE001
            return outer
    return outer if isinstance(outer, dict) else {"value": outer}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="zWiki-LF native MCP + Z-AgentHub e2e test")
    ap.add_argument("--workdir", default=None, help="working directory (default: temp dir)")
    ap.add_argument("--wiki-port", type=int, default=None, help="zWiki-LF port (default: free port)")
    ap.add_argument("--hub-port", type=int, default=None, help="Z-AgentHub port (default: free port)")
    ap.add_argument("--agenthub-dir", default=None, help="path to Z-AgentHub repo (default: ../Z-AgentHub)")
    ap.add_argument("--python", default=sys.executable, help="python executable used for child processes")
    ap.add_argument("--keep", action="store_true", help="keep the generated workdir (default: keep anyway)")
    args = ap.parse_args(argv)

    hub_dir = Path(args.agenthub_dir).resolve() if args.agenthub_dir else Path(os.environ.get("Z_AGENTHUB_DIR") or (ROOT.parent / "Z-AgentHub")).resolve()
    hub_server = hub_dir / "src" / "hub_server.py"
    if not hub_server.exists():
        print("[fatal] Z-AgentHub not found: %s (pass --agenthub-dir)" % hub_server, flush=True)
        return 2

    workdir = Path(args.workdir).resolve() if args.workdir else Path(
        os.path.join(os.environ.get("TEMP") or "/tmp", "zwiki_mcp_e2e_%d" % int(time.time())))
    if workdir.exists() and not args.keep:
        shutil.rmtree(workdir, ignore_errors=True)
    if workdir.exists() and any(workdir.iterdir()) and not args.keep:
        # Network drives / locked SQLite files may resist deletion: start from a clean sibling dir.
        workdir = workdir.with_name(workdir.name + "_" + str(int(time.time())))
    wiki_dir = workdir / "wiki"
    hub_work = workdir / "hub"
    for d in (wiki_dir, hub_work):
        d.mkdir(parents=True, exist_ok=True)

    wiki_port = args.wiki_port or free_port()
    hub_port = args.hub_port or free_port()
    wiki_base = "http://127.0.0.1:%d" % wiki_port
    hub_base = "http://127.0.0.1:%d" % hub_port
    wiki_mcp_url = wiki_base + "/mcp"
    hub_auth = {"Authorization": "Bearer " + HUB_TOKEN}

    # --- configs -----------------------------------------------------------
    base_cfg = json.loads((ROOT / "config" / "service.json").read_text(encoding="utf-8"))
    base_cfg.update({
        "version": "0.4.0",
        "host": "127.0.0.1",
        "port": wiki_port,
        "db_path": str(wiki_dir / "wiki.db"),
        "data_dir": str(wiki_dir),
        "log_dir": str(wiki_dir / "logs"),
        "admin_token": "e2e-admin",
        "submit_token": "",
        "demo_on_start": "",
        "mcp": {
            "http_enabled": True, "token": WIKI_TOKEN, "server_name": "zwiki-lf-mcp",
            "allow_writes": True, "max_body_bytes": 8388608,
        },
        "agenthub": {"base_url": hub_base, "token": HUB_TOKEN, "timeout_s": 8},
        "rag": {
            "base_url": "", "token": "", "timeout_s": 2, "auto_push": False,
            "wiki_url": "", "category": "z-agenthub",
        },
    })
    wiki_cfg_path = wiki_dir / "service.json"
    wiki_cfg_path.write_text(json.dumps(base_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    hub_cfg = json.loads((ROOT / "integrations" / "z-agenthub" / "z_agenthub.zwiki.json").read_text(encoding="utf-8"))
    hub_cfg["workspace"] = str(hub_work)
    hub_cfg.setdefault("deployment", {})
    hub_cfg["deployment"]["host"] = "127.0.0.1"
    hub_cfg["deployment"]["port"] = hub_port
    hub_cfg["deployment"]["auth"] = {
        "enabled": True,
        "tokens": [{"token": HUB_TOKEN, "user": "e2e-admin", "role": "admin", "tenant": "default"}],
    }
    hub_cfg.setdefault("sources", {})
    hub_cfg["sources"]["mcp_servers"] = [{
        "id": "zwiki",
        "language": "python",
        "transport": "http",
        "url": wiki_mcp_url,
        "headers": {"Authorization": "Bearer " + WIKI_TOKEN},
        "risk": "write",
        "timeout_s": 30,
    }]
    hub_cfg.setdefault("rag", {})
    hub_cfg["rag"]["enabled"] = False
    hub_cfg_path = hub_work / "hub_config.json"
    hub_cfg_path.write_text(json.dumps(hub_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("[info] workdir = %s" % workdir, flush=True)
    print("[info] zWiki-LF = %s  |  Z-AgentHub = %s" % (wiki_base, hub_base), flush=True)

    checks = Checks()
    wiki_proc: Optional[subprocess.Popen] = None
    wiki_fh: Any = None
    hub_proc: Optional[subprocess.Popen] = None
    hub_fh: Any = None
    wiki_log = wiki_dir / "wiki.log"
    hub_log = hub_work / "hub.log"

    try:
        wiki_proc, wiki_fh = start_process(
            [args.python, "-X", "utf8", str(ROOT / "wiki_lf_service.py"), "--web-only", "--config", str(wiki_cfg_path)],
            ROOT, wiki_log)
        health = wait_http(wiki_base + "/api/health", timeout=30)
        if not checks.add("zWiki-LF service started", health is not None, tail(wiki_log)):
            return 1
        status, body, _ = http_json("GET", wiki_base + "/api/health")
        health_data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
        checks.add("zWiki health has mcp flags", status == 200 and isinstance(health_data, dict)
                   and health_data.get("mcp_http") is True and health_data.get("mcp_token_required") is True
                   and health_data.get("agenthub_configured") is True, str(body))

        # ---------------- 1. direct MCP over Streamable HTTP ----------------
        st, _b, _h = http_json("OPTIONS", wiki_mcp_url)
        checks.add("mcp OPTIONS 204", st == 204)
        st, body, _ = http_json("POST", wiki_mcp_url, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        checks.add("mcp auth required (401)", st == 401)
        st, init = mcp_rpc(wiki_mcp_url, "initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "zwiki-e2e", "version": "1.0"},
        }, rid=1)
        checks.add("mcp initialize", st == 200 and isinstance(init, dict)
                   and init.get("result", {}).get("protocolVersion") == "2025-06-18"
                   and init.get("result", {}).get("serverInfo", {}).get("name") == "zwiki-lf-mcp", str(init))
        st, note, _ = http_json("POST", wiki_mcp_url,
                                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                headers={"Authorization": "Bearer " + WIKI_TOKEN}, raw=True)
        checks.add("mcp notification 202 empty", st == 202 and not note)
        st, ping = mcp_rpc(wiki_mcp_url, "ping", rid=2)
        checks.add("mcp ping", st == 200 and ping.get("result") == {}, str(ping))
        st, tools_resp = mcp_rpc(wiki_mcp_url, "tools/list", rid=3)
        tools = tools_resp.get("result", {}).get("tools", []) if isinstance(tools_resp, dict) else []
        names = [t.get("name") for t in tools]
        checks.add("mcp tools/list 21 tools", len(tools) == len(EXPECTED_TOOLS)
                   and all(n in names for n in EXPECTED_TOOLS), ",".join(str(n) for n in names))
        checks.add("mcp tools have object schema + description", all(
            isinstance(t.get("inputSchema"), dict) and t["inputSchema"].get("type") == "object"
            and bool(t.get("description")) for t in tools))

        r, d = mcp_call(wiki_mcp_url, "wiki_demo_load", {"action": "load"}, rid=4)
        checks.add("mcp wiki_demo_load", d.get("ok") is True and d.get("data", {}).get("pages_created", 0) >= 1, str(d))
        r, d = mcp_call(wiki_mcp_url, "wiki_search", {"q": "导师", "limit": 5}, rid=5)
        checks.add("mcp wiki_search", r.get("isError") is False and d.get("ok") is True
                   and d.get("data", {}).get("total", 0) >= 1, str(d))
        r, d = mcp_call(wiki_mcp_url, "wiki_get_page", {"slug": "新员工入职指南", "with_history": True}, rid=6)
        checks.add("mcp wiki_get_page", d.get("ok") is True and "导师" in d.get("data", {}).get("content", "")
                   and len(d.get("data", {}).get("history", [])) >= 1, str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_status", rid=7)
        checks.add("mcp wiki_status", d.get("ok") is True and d.get("data", {}).get("mcp", {}).get("tool_count") == 21,
                   str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_save_page", {
            "title": "E2E MCP 页面", "content": "# E2E MCP 页面\n\n通过 MCP 写入的正文。",
            "summary": "e2e", "author": "e2e-mcp", "category": "docs", "tags": "MCP,E2E",
        }, rid=8)
        e2e_slug = d.get("data", {}).get("slug", "")
        checks.add("mcp wiki_save_page", d.get("ok") is True and d.get("data", {}).get("created") is True and bool(e2e_slug),
                   str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_submit", {
            "title": "E2E 外部提交", "content": "来自 E2E 的外部提交正文。", "source": "e2e-crawler",
            "author": "e2e-crawler", "url": "https://example.org/e2e-submit", "category": "docs", "tags": "E2E,提交",
        }, rid=9)
        e2e_sub_id = d.get("data", {}).get("submission", {}).get("id")
        checks.add("mcp wiki_submit", d.get("ok") is True and d.get("data", {}).get("submission", {}).get("status") == "pending"
                   and bool(e2e_sub_id), str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_submissions", {"status": "pending", "limit": 50}, rid=10)
        checks.add("mcp wiki_submissions", any(s.get("id") == e2e_sub_id for s in d.get("data", {}).get("submissions", [])),
                   str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_review", {"id": e2e_sub_id, "action": "approve",
                                                      "reviewer": "e2e-reviewer", "note": "ok"}, rid=11)
        checks.add("mcp wiki_review approve", d.get("ok") is True and d.get("data", {}).get("status") == "approved", str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_ingest", {"items": [
            {"title": "E2E 批量一", "content": "批量正文一"}, {"title": "E2E 批量二", "content": "批量正文二"},
        ], "source": "e2e-batch"}, rid=12)
        checks.add("mcp wiki_ingest", d.get("ok") is True and d.get("data", {}).get("accepted") == 2, str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_recent", {"limit": 20}, rid=13)
        checks.add("mcp wiki_recent", d.get("ok") is True and len(d.get("data", {}).get("items", [])) >= 3, str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "wiki_rag_status", {"probe": False}, rid=14)
        checks.add("mcp wiki_rag_status standalone", d.get("ok") is True and d.get("data", {}).get("configured") is False,
                   str(d)[:300])
        r, d = mcp_call(wiki_mcp_url, "no_such_tool", {}, rid=15)
        checks.add("mcp unknown tool isError", r.get("isError") is True
                   and d.get("error", {}).get("code") == "UNKNOWN_TOOL", str(d))
        r, d = mcp_call(wiki_mcp_url, "wiki_search", {}, rid=16)
        checks.add("mcp missing required arg isError", r.get("isError") is True
                   and d.get("error", {}).get("code") == "INVALID_ARGUMENT", str(d))

        # ---------------- 2. MCP over stdio ----------------
        stdio_lines = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                        "params": {"name": "wiki_search", "arguments": {"q": "导师", "limit": 2}}}),
        ]) + "\n"
        stdio_env = dict(os.environ)
        stdio_env["PYTHONIOENCODING"] = "utf-8"
        stdio_env["PYTHONUTF8"] = "1"
        stdio_env["ZWIKI_LF_SKIP_LOCAL"] = "1"
        stdio_proc = subprocess.run(
            [args.python, "-X", "utf8", str(ROOT / "wiki_mcp.py"), "--stdio", "--config", str(wiki_cfg_path)],
            cwd=str(ROOT), input=stdio_lines, capture_output=True, text=True, encoding="utf-8", timeout=40,
            env=stdio_env)
        stdio_out = [json.loads(x) for x in stdio_proc.stdout.splitlines() if x.strip()]
        stdio_payload: Dict[str, Any] = {}
        if len(stdio_out) >= 3:
            try:
                stdio_payload = json.loads(stdio_out[2]["result"]["content"][0]["text"])
            except Exception:  # noqa: BLE001
                stdio_payload = {}
        checks.add("mcp stdio initialize + tools + call", stdio_proc.returncode == 0 and len(stdio_out) == 3
                   and stdio_out[0].get("result", {}).get("protocolVersion") == "2025-06-18"
                   and len(stdio_out[1].get("result", {}).get("tools", [])) == 21
                   and stdio_payload.get("ok") is True and stdio_payload.get("data", {}).get("total", 0) >= 1,
                   "rc=%s out_lines=%d stderr=%s" % (stdio_proc.returncode, len(stdio_out), stdio_proc.stderr[-300:]))

        # ---------------- 3. real Z-AgentHub binding ----------------
        hub_proc, hub_fh = start_process(
            [args.python, "-X", "utf8", str(hub_server), "--config", str(hub_cfg_path), "--quiet"],
            hub_work, hub_log)
        hub_health = wait_http(hub_base + "/api/health", headers=hub_auth, timeout=40)
        if not checks.add("Z-AgentHub started", hub_health is not None, tail(hub_log)):
            return 1
        st, tools_json, _ = http_json("GET", hub_base + "/api/tools", headers=hub_auth)
        hub_tools = tools_json.get("tools", []) if isinstance(tools_json, dict) else []
        hub_names = [str(t.get("name") or "") for t in hub_tools]
        wiki_hub_names = [n for n in hub_names if n.startswith("mcp__zwiki__")]
        checks.add("Hub registers 21 mcp__zwiki__ tools", st == 200 and len(wiki_hub_names) == 21
                   and "mcp__zwiki__wiki_search" in hub_names and "mcp__zwiki__wiki_submit" in hub_names,
                   "count=%d sample=%s" % (len(wiki_hub_names), ",".join(wiki_hub_names[:6])))
        st, hub_init = mcp_rpc(hub_base + "/mcp", "initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "e2e", "version": "1"}},
            token=HUB_TOKEN, rid=1)
        checks.add("Hub /mcp initialize", st == 200 and isinstance(hub_init, dict)
                   and hub_init.get("result", {}).get("protocolVersion") == "2025-06-18", str(hub_init)[:300])
        st, hub_list = mcp_rpc(hub_base + "/mcp", "tools/list", {}, token=HUB_TOKEN, rid=2)
        hub_mcp_names = [t.get("name") for t in (hub_list.get("result", {}).get("tools", []) if isinstance(hub_list, dict) else [])]
        checks.add("Hub /mcp tools/list includes zwiki", "mcp__zwiki__wiki_search" in hub_mcp_names
                   and "mcp__zwiki__wiki_submit" in hub_mcp_names, "count=%d" % len(hub_mcp_names))
        st, hub_call = mcp_rpc(hub_base + "/mcp", "tools/call", {
            "name": "mcp__zwiki__wiki_search", "arguments": {"q": "导师", "limit": 3}}, token=HUB_TOKEN, rid=3)
        hub_result = hub_call.get("result", {}) if isinstance(hub_call, dict) else {}
        hub_payload = parse_hub_tool_text(hub_result)
        checks.add("Hub /mcp calls mcp__zwiki__wiki_search", st == 200 and hub_result.get("isError") is not True
                   and hub_payload.get("ok") is True and hub_payload.get("data", {}).get("total", 0) >= 1,
                   str(hub_call)[:400])
        st, hub_write = mcp_rpc(hub_base + "/mcp", "tools/call", {
            "name": "mcp__zwiki__wiki_submit", "arguments": {
                "title": "E2E 经 Hub 提交流", "content": "来自 Z-AgentHub MCP 的外部提交。",
                "source": "e2e-hub", "author": "e2e-hub", "url": "https://example.org/e2e-hub-submit"}},
            token=HUB_TOKEN, rid=4)
        hub_write_payload = parse_hub_tool_text(hub_write.get("result", {}) if isinstance(hub_write, dict) else {})
        checks.add("Hub /mcp calls mcp__zwiki__wiki_submit", st == 200
                   and hub_write_payload.get("ok") is True
                   and hub_write_payload.get("data", {}).get("submission", {}).get("status") == "pending",
                   str(hub_write)[:400])

        # ---------------- 4. front-end console MCP proxy ----------------
        st, mcp_status, _ = http_json("GET", wiki_base + "/api/mcp/status?force=1")
        ms_data = mcp_status.get("data", {}) if isinstance(mcp_status, dict) else {}
        checks.add("front-end /api/mcp/status", st == 200 and mcp_status.get("ok") is True
                   and ms_data.get("server", {}).get("tool_count") == 21
                   and ms_data.get("hub", {}).get("connected") is True
                   and ms_data.get("hub", {}).get("tool_count", 0) >= 21,
                   str(mcp_status)[:400])
        st, ah_tools, _ = http_json("GET", wiki_base + "/api/agenthub/tools")
        ah_names = [t.get("name") for t in (ah_tools.get("data", {}).get("tools", []) if isinstance(ah_tools, dict) else [])]
        checks.add("front-end /api/agenthub/tools via Hub", st == 200 and ah_tools.get("ok") is True
                   and "mcp__zwiki__wiki_search" in ah_names, "count=%d" % len(ah_names))
        st, ah_call, _ = http_json("POST", wiki_base + "/api/agenthub/call", {
            "name": "mcp__zwiki__wiki_search", "arguments": {"q": "导师", "limit": 3}})
        ah_res = ah_call.get("data", {}).get("result", {}) if isinstance(ah_call, dict) else {}
        checks.add("front-end /api/agenthub/call via Hub", st == 200 and ah_call.get("ok") is True
                   and ah_res.get("ok") is True and ah_res.get("parsed", {}).get("data", {}).get("total", 0) >= 1,
                   str(ah_call)[:400])
        st, local_call, _ = http_json("POST", wiki_base + "/api/mcp/local-call", {
            "name": "wiki_status", "arguments": {}})
        checks.add("front-end /api/mcp/local-call", st == 200 and local_call.get("ok") is True
                   and local_call.get("data", {}).get("result", {}).get("ok") is True, str(local_call)[:300])
        st, console_html, _ = http_json("GET", wiki_base + "/console", raw=True)
        checks.add("front-end /console shows MCP tools", st == 200
                   and "MCP 工具调用" in console_html and "mcp__zwiki__wiki_search" in console_html
                   and "已连接" in console_html and "本机 Wiki MCP" in console_html)
        st, submit_html, _ = http_json("GET", wiki_base + "/submit", raw=True)
        checks.add("front-end /submit page", st == 200 and "提交到审核队列" in submit_html
                   and "wiki_submit" in submit_html and "用 MCP 提交" in submit_html)

    finally:
        stop_process(wiki_proc, wiki_fh)
        stop_process(hub_proc, hub_fh)

    passed = checks.total - checks.failed
    print("=" * 60, flush=True)
    print("RESULT zwiki mcp + agenthub: %s (%d/%d)" % ("PASS" if checks.failed == 0 else "FAIL", passed, checks.total),
          flush=True)
    if checks.failed == 0 and not args.keep:
        print("[info] logs kept at %s" % workdir, flush=True)
    return 0 if checks.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())