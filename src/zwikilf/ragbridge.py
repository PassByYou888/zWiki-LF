# -*- coding: utf-8 -*-
"""Optional bridge from zWiki-LF to the Z-AgentHub RAG / Weaver subsystem.

Design goals
------------
* **Standalone by default**: when ``rag.base_url`` is empty every method is a
  harmless no-op/``configured=False`` response and the Wiki keeps working
  exactly as before.
* **Zero new dependencies**: only the Python standard library (urllib).
* **Symmetric cooperation**: Z-AgentHub's Weaver can pull Wiki pages through
  the public HTTP API, while this bridge lets the Wiki push pages into RAG,
  search/ask RAG, and trigger the Weaver sync from LingoFuse / CLI / HTTP API.

Z-AgentHub HTTP responses are plain JSON objects with ``ok`` at the top level
(unlike zWiki's ``{"ok": true, "data": ...}`` envelope).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from . import config as cfgmod


class RagBridgeError(Exception):
    """Raised when the optional Z-AgentHub RAG bridge cannot fulfil a call."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status = int(status or 502)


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


class RagBridge:
    """Thin stdlib client for the Z-AgentHub HTTP API (RAG + Weaver)."""

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg or {}
        self.settings = cfgmod.rag_settings(self.cfg)

    # ------------------------------------------------------------ settings
    @property
    def configured(self) -> bool:
        return bool(self.settings.get("base_url"))

    @property
    def base_url(self) -> str:
        return str(self.settings.get("base_url") or "")

    @property
    def auto_push(self) -> bool:
        return bool(self.settings.get("auto_push"))

    def wiki_url(self) -> str:
        explicit = str(self.settings.get("wiki_url") or "").strip().rstrip("/")
        if explicit:
            return explicit
        public = str(self.cfg.get("public_url") or "").strip().rstrip("/")
        if public:
            return public
        host = str(self.cfg.get("host") or "127.0.0.1")
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"
        port = self.cfg.get("port", 8790)
        return "http://%s:%s" % (host, port)

    # ------------------------------------------------------------- transport
    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        base = self.base_url
        if not base:
            raise RagBridgeError(
                "尚未配置 Z-AgentHub RAG 地址（config/service.json 的 rag.base_url）", status=400)
        if not path.startswith("/"):
            path = "/" + path
        url = base + path
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        token = str(self.settings.get("token") or "")
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        # Never route loopback/LAN RAG calls through a system proxy.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        limit = float(timeout) if timeout is not None else float(self.settings.get("timeout_s") or 8.0)
        try:
            with opener.open(request, timeout=max(0.2, limit)) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            try:
                err_body = json.loads(exc.read().decode("utf-8", errors="replace"))
            except Exception:  # noqa: BLE001
                err_body = None
            detail = _error_text(err_body)
            status = exc.code if exc.code in (400, 401, 403, 404) else 502
            raise RagBridgeError(
                "Z-AgentHub RAG 请求失败（HTTP %s）%s" % (exc.code, ("：" + detail) if detail else ""),
                status=status,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RagBridgeError("无法连接 Z-AgentHub RAG（%s）：%s" % (base, exc), status=502) from exc
        try:
            body = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RagBridgeError("Z-AgentHub RAG 返回的不是合法 JSON", status=502) from exc
        if not isinstance(body, dict):
            raise RagBridgeError("Z-AgentHub RAG 返回了意外的 JSON 类型", status=502)
        if body.get("ok") is False:
            detail = _error_text(body) or "未知错误"
            if body.get("enabled") is False:
                detail = detail or "Z-AgentHub RAG 未启用（配置段 rag）"
            raise RagBridgeError("Z-AgentHub RAG 返回错误：%s" % detail, status=400)
        return body

    # --------------------------------------------------------------- status
    def status(self, probe: bool = True, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "configured": self.configured,
            "connected": None,
            "base_url": self.base_url,
            "auto_push": self.auto_push,
            "category": self.settings.get("category") or "",
            "wiki_url": self.wiki_url(),
        }
        if not self.configured:
            info["mode"] = "standalone"
            info["message"] = "未配置 Z-AgentHub RAG，Wiki 独立运行；配置 rag.base_url 后可与 RAG 协同。"
            return info
        info["mode"] = "cooperate"
        if not probe:
            return info
        try:
            body = self._request(
                "GET", "/api/weaver/status?probe=1",
                timeout=timeout if timeout is not None else min(3.0, float(self.settings.get("timeout_s") or 8.0)))
            rag = body.get("rag") if isinstance(body.get("rag"), dict) else {}
            stats = rag.get("stats") if isinstance(rag.get("stats"), dict) else {}
            weaver = body.get("weaver") if isinstance(body.get("weaver"), dict) else {}
            wiki = weaver.get("wiki") if isinstance(weaver.get("wiki"), dict) else {}
            info.update({
                "connected": True,
                "rag_enabled": bool(body.get("enabled", True)),
                "rag_documents": int(stats.get("documents") or 0),
                "rag_chunks": int(stats.get("chunks") or 0),
                "rag_chars": int(stats.get("chars") or 0),
                "embedding_mode": str((rag.get("embedding") or {}).get("mode") or ""),
                "rag_top_k": rag.get("top_k"),
                "rag_alpha": rag.get("alpha"),
                "wiki_bridge": {
                    "enabled": bool(wiki.get("enabled")),
                    "connected": bool(wiki.get("connected")),
                    "base_url": wiki.get("base_url") or "",
                    "category": wiki.get("category") or "",
                    "stats": wiki.get("stats") or {},
                },
                "message": "已连接 Z-AgentHub RAG（Weaver 协同）",
            })
        except RagBridgeError as exc:
            info["connected"] = False
            info["error"] = exc.message
            info["message"] = "Z-AgentHub RAG 不可用：" + exc.message
        return info

    # ------------------------------------------------------------ operations
    def sync(
        self,
        *,
        full: bool = False,
        category: Optional[str] = None,
        max_pages: int = 2000,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Ask Z-AgentHub Weaver to pull Wiki pages into RAG (incremental by hash)."""
        payload: Dict[str, Any] = {
            "full": bool(full),
            "max_pages": max(1, min(int(max_pages or 2000), 2000)),
        }
        if category:
            payload["category"] = str(category)
        return self._request("POST", "/api/weaver/wiki/sync", payload, timeout=timeout)

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        alpha: Optional[float] = None,
        hybrid: Optional[bool] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        q = str(query or "").strip()
        if not q:
            raise RagBridgeError("query 不能为空", status=400)
        payload: Dict[str, Any] = {"query": q, "top_k": max(1, min(int(top_k or 5), 50))}
        if alpha is not None:
            payload["alpha"] = float(alpha)
        if hybrid is not None:
            payload["hybrid"] = bool(hybrid)
        return self._request("POST", "/api/rag/search", payload, timeout=timeout)

    def ask(
        self,
        question: str,
        *,
        top_k: int = 5,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        q = str(question or "").strip()
        if not q:
            raise RagBridgeError("question 不能为空", status=400)
        payload: Dict[str, Any] = {"question": q, "top_k": max(1, min(int(top_k or 5), 50))}
        # Ask calls the Hub's configured chat model; allow a longer timeout.
        wait = timeout if timeout is not None else max(30.0, float(self.settings.get("timeout_s") or 8.0))
        return self._request("POST", "/api/rag/ask", payload, timeout=wait)

    def ingest_text(
        self,
        title: str,
        text: str,
        *,
        source: str,
        tags: Optional[List[str]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "title": str(title or "").strip(),
            "text": str(text or ""),
            "source": str(source or "wiki"),
        }
        if tags:
            payload["tags"] = [str(t).strip() for t in tags if str(t).strip()]
        return self._request("POST", "/api/rag/ingest", payload, timeout=timeout)

    # ---------------------------------------------------------------- pages
    def page_markdown(self, page: Dict[str, Any]) -> str:
        """Render a Wiki page as Markdown aligned with Weaver's wiki_markdown()."""
        title = str(page.get("title") or page.get("slug") or "未命名 Wiki 页面").strip()
        slug = str(page.get("slug") or "").strip()
        lines: List[str] = ["# %s" % title, ""]
        meta: List[str] = []
        if slug:
            meta.append("- Wiki 页面：`%s`" % slug)
            base = self.wiki_url()
            if base:
                meta.append("- 链接：%s/wiki/%s" % (base.rstrip("/"), urllib.parse.quote(slug)))
        if page.get("category"):
            meta.append("- 分类：%s" % page.get("category"))
        if page.get("updated_at"):
            meta.append("- 更新时间：%s" % page.get("updated_at"))
        if page.get("author"):
            meta.append("- 作者：%s" % page.get("author"))
        if meta:
            lines.extend(meta)
            lines.append("")
        summary = str(page.get("summary") or "").strip()
        if summary:
            lines.extend(["> 摘要：%s" % summary, ""])
        body = str(page.get("content") or "").strip()
        body_lines = body.splitlines()
        if body_lines and re.match(r"^#\s+", body_lines[0]):
            heading = body_lines[0].lstrip("#").strip()
            if heading == title or heading.lower() == title.lower():
                body = "\n".join(body_lines[1:]).lstrip("\n")
        if body:
            lines.append(body)
        return "\n".join(lines).rstrip() + "\n"

    def page_tags(self, page: Dict[str, Any]) -> List[str]:
        raw = page.get("tags") or []
        if isinstance(raw, str):
            raw = [t.strip() for t in raw.split(",") if t.strip()]
        tags: List[str] = ["wiki"]
        for extra in list(raw) + ([page.get("category")] if page.get("category") else []):
            tag = str(extra).strip()
            if tag and tag not in tags:
                tags.append(tag)
        return tags

    def push_page(self, page: Dict[str, Any], *, timeout: Optional[float] = None) -> Dict[str, Any]:
        """Push one Wiki page into RAG with a stable source ``wiki:<slug>``."""
        slug = str(page.get("slug") or "").strip()
        if not slug:
            raise RagBridgeError("页面缺少 slug，无法同步到 RAG", status=400)
        markdown = self.page_markdown(page)
        return self.ingest_text(
            str(page.get("title") or slug),
            markdown,
            source="wiki:%s" % slug,
            tags=self.page_tags(page),
            timeout=timeout,
        )