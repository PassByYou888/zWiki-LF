# -*- coding: utf-8 -*-
"""Z-AgentHub MCP client used by the zWiki-LF web maintenance console.

This is the *front-end -> Z-AgentHub* half of the v0.4 MCP support:

* zWiki-LF's backend exposes a native MCP server (``src/zwikilf/mcp.py``,
  HTTP ``POST /mcp`` + stdio ``wiki_mcp.py --stdio``).
* The front-end maintenance console connects to Z-AgentHub's ``POST /mcp``
  endpoint through this stdlib-only Streamable HTTP client (the Flask backend
  proxies browser requests so tokens never reach the browser).

No third-party dependency is required. Z-AgentHub is optional: when
``agenthub.base_url`` is empty, the console still works against the local
Wiki MCP tools.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from . import __version__, config as cfgmod


class AgentHubMCPError(Exception):
    """Raised when Z-AgentHub MCP cannot fulfil a call."""

    def __init__(self, message: str, status: int = 502, code: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.status = int(status or 502)
        self.code = int(code or 0)


def _error_text(body: Any) -> str:
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")
        if err:
            return str(err)
        if body.get("message"):
            return str(body.get("message"))
    return ""


class AgentHubMCPClient:
    """Minimal MCP Streamable HTTP client for Z-AgentHub (``POST /mcp``)."""

    PROTOCOL_VERSION = "2025-06-18"

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg or {}
        self.settings = cfgmod.agenthub_settings(self.cfg)
        self._lock = threading.RLock()
        self._next_id = 0
        self._initialized = False
        self._session_id = ""
        self._init_result: Dict[str, Any] = {}

    @property
    def configured(self) -> bool:
        return bool(self.settings.get("base_url"))

    @property
    def base_url(self) -> str:
        return str(self.settings.get("base_url") or "")

    @property
    def mcp_url(self) -> str:
        return self.base_url.rstrip("/") + "/mcp" if self.base_url else ""

    @property
    def timeout_s(self) -> float:
        return float(self.settings.get("timeout_s") or 8.0)

    # ------------------------------------------------------------ transport
    def _headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        token = str(self.settings.get("token") or "")
        if token:
            headers["Authorization"] = "Bearer " + token
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    @staticmethod
    def _pick_response(message: Any, request_id: int) -> Optional[Dict[str, Any]]:
        if isinstance(message, list):
            for item in message:
                found = AgentHubMCPClient._pick_response(item, request_id)
                if found is not None:
                    return found
            return None
        if isinstance(message, dict) and message.get("id") == request_id:
            return message
        return None

    def _extract_response(self, body: str, content_type: str, request_id: int) -> Optional[Dict[str, Any]]:
        if "text/event-stream" in (content_type or "").lower():
            for block in re.split(r"\r?\n\r?\n", body):
                data_lines = [line[5:].strip() for line in block.splitlines() if line.startswith("data:")]
                if not data_lines:
                    continue
                try:
                    parsed = json.loads("\n".join(data_lines))
                except json.JSONDecodeError:
                    continue
                found = self._pick_response(parsed, request_id)
                if found is not None:
                    return found
            return None
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as exc:
            raise AgentHubMCPError("Z-AgentHub MCP 响应不是合法 JSON：%s" % exc, status=502) from exc
        return self._pick_response(parsed, request_id)

    def _post(self, payload: Dict[str, Any], *, request_id: Optional[int],
              timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        if not self.configured:
            raise AgentHubMCPError(
                "尚未配置 Z-AgentHub MCP（config/service.json 的 agenthub.base_url）", status=400)
        url = self.mcp_url
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers=self._headers(), method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        limit = max(0.2, float(timeout) if timeout is not None else self.timeout_s)
        try:
            with opener.open(request, timeout=limit) as response:
                session_id = response.headers.get("Mcp-Session-Id") or response.headers.get("mcp-session-id")
                if session_id:
                    self._session_id = session_id
                body = response.read().decode("utf-8", errors="replace")
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            try:
                detail_raw = exc.read().decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                detail_raw = ""
            detail = ""
            try:
                detail = _error_text(json.loads(detail_raw)) or detail_raw[:300]
            except Exception:  # noqa: BLE001
                detail = detail_raw[:300]
            status = exc.code if exc.code in (400, 401, 403, 404) else 502
            raise AgentHubMCPError(
                "Z-AgentHub MCP 请求失败（HTTP %s）%s" % (exc.code, ("：" + detail) if detail else ""),
                status=status,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AgentHubMCPError("无法连接 Z-AgentHub MCP（%s）：%s" % (self.base_url, exc), status=502) from exc
        if request_id is None:
            return None
        if not body.strip():
            raise AgentHubMCPError("Z-AgentHub MCP 返回空响应", status=502)
        message = self._extract_response(body, content_type, request_id)
        if message is None:
            raise AgentHubMCPError("Z-AgentHub MCP 响应没有匹配当前请求 ID", status=502)
        if "error" in message:
            error = message.get("error") or {}
            if isinstance(error, dict):
                raise AgentHubMCPError(
                    "Z-AgentHub MCP 错误 %s：%s" % (error.get("code"), error.get("message")),
                    status=502, code=int(error.get("code") or 0),
                )
            raise AgentHubMCPError("Z-AgentHub MCP 错误：%s" % error, status=502)
        return message

    def _request(self, method: str, params: Optional[Dict[str, Any]] = None,
                 timeout: Optional[float] = None) -> Any:
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
            message = self._post({
                "jsonrpc": "2.0", "id": request_id, "method": method,
                "params": params or {},
            }, request_id=request_id, timeout=timeout)
            return message.get("result") if isinstance(message, dict) else None

    def _notify(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        with self._lock:
            self._post({
                "jsonrpc": "2.0", "method": method, "params": params or {},
            }, request_id=None)

    # ------------------------------------------------------------ MCP calls
    def initialize(self, force: bool = False, timeout: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            if self._initialized and not force:
                return dict(self._init_result)
            result = self._request("initialize", {
                "protocolVersion": self.PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "zwiki-lf-console", "version": __version__},
            }, timeout=timeout)
            self._init_result = result if isinstance(result, dict) else {}
            self._initialized = True
            try:
                self._notify("notifications/initialized", {})
            except AgentHubMCPError:
                # Some gateways answer notifications with 204/empty; a strict
                # error here should not break tools/list.
                pass
            return dict(self._init_result)

    def reset(self) -> None:
        with self._lock:
            self._initialized = False
            self._session_id = ""
            self._init_result = {}

    def list_tools(self, timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        self.initialize()
        result = self._request("tools/list", {}, timeout=timeout)
        tools = result.get("tools") if isinstance(result, dict) else []
        return [t for t in (tools or []) if isinstance(t, dict)]

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None,
                  timeout: Optional[float] = None) -> Dict[str, Any]:
        self.initialize()
        result = self._request("tools/call", {
            "name": str(name or ""),
            "arguments": arguments if isinstance(arguments, dict) else {},
        }, timeout=timeout)
        return result if isinstance(result, dict) else {"content": result}

    def status(self, probe: bool = True) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "configured": self.configured,
            "connected": None,
            "base_url": self.base_url,
            "mcp_url": self.mcp_url,
            "token_set": bool(self.settings.get("token")),
            "mode": "agenthub" if self.configured else "local-only",
            "tool_count": 0,
            "wiki_tools": [],
            "server": {},
        }
        if not self.configured:
            info["message"] = "未配置 Z-AgentHub MCP；前台维护台仍可直接调用本机 Wiki MCP 工具。"
            return info
        if not probe:
            return info
        started = time.time()
        try:
            probe_timeout = min(2.0, self.timeout_s)
            init = self.initialize(timeout=probe_timeout)
            tools = self.list_tools(timeout=probe_timeout)
            names = [str(t.get("name") or "") for t in tools if str(t.get("name") or "")]
            info.update({
                "connected": True,
                "tool_count": len(names),
                "tool_names": names,
                "wiki_tools": [n for n in names if "zwiki" in n.lower()],
                "server": init.get("serverInfo") if isinstance(init.get("serverInfo"), dict) else {},
                "protocol_version": init.get("protocolVersion") or "",
                "elapsed_ms": round((time.time() - started) * 1000.0, 1),
                "message": "已连接 Z-AgentHub MCP（前台可列出并经 Hub 调用工具）",
            })
        except AgentHubMCPError as exc:
            self.reset()
            info["connected"] = False
            info["error"] = exc.message
            info["elapsed_ms"] = round((time.time() - started) * 1000.0, 1)
            info["message"] = "Z-AgentHub MCP 不可用：" + exc.message
        return info


def normalize_mcp_tool_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """Convert an MCP tools/call result into a front-end friendly envelope."""
    content = result.get("content") if isinstance(result, dict) else None
    texts: List[str] = []
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(str(item.get("text") or ""))
    text = "\n".join(t for t in texts if t)
    parsed: Any = None
    if text:
        try:
            parsed = json.loads(text)
        except Exception:  # noqa: BLE001
            parsed = None
    is_error = bool(result.get("isError")) if isinstance(result, dict) else True
    envelope: Dict[str, Any] = {
        "ok": not is_error,
        "is_error": is_error,
        "text": text,
        "parsed": parsed,
        "raw": result if parsed is None else None,
    }
    if isinstance(parsed, dict):
        # Z-AgentHub wraps external MCP tool results as {"ok": true, "result": "<text>"}.
        # Unwrap that single string payload so the console shows zWiki's real JSON.
        if (isinstance(parsed.get("result"), str) and "data" not in parsed
                and set(parsed.keys()).issubset({"ok", "result", "raw", "error"})):
            try:
                inner = json.loads(parsed["result"])
            except Exception:  # noqa: BLE001
                inner = None
            if isinstance(inner, dict):
                parsed = inner
        if parsed.get("ok") is False:
            envelope["ok"] = False
        error = parsed.get("error")
        if isinstance(error, str):
            error = {"code": "TOOL_ERROR", "message": error}
        envelope["error"] = error
        envelope["parsed"] = parsed
    return envelope