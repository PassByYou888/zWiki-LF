# -*- coding: utf-8 -*-
"""WikiService - the single business core behind the web UI and LingoFuse API.

Every mutation records a revision (full snapshot) and an activity entry.
External tool flows (crawlers, remote systems, other agents) submit through
``submit()`` / ``ingest()`` and land in the review queue; a reviewer approves
or rejects them through the web UI, ``wiki.review`` or HTTP ``/api/review``.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from typing import Any, Dict, List, Optional

from . import __version__, config as cfgmod
from .demo_data import DEMO_NAME, DEMO_PAGES, DEMO_SUBMISSIONS, DEMO_VERSION
from .demo_data_en import (
    DEMO_NAME as DEMO_NAME_EN,
    DEMO_PAGES as DEMO_PAGES_EN,
    DEMO_SUBMISSIONS as DEMO_SUBMISSIONS_EN,
    DEMO_VERSION as DEMO_VERSION_EN,
)
from .agenthub_mcp import AgentHubMCPClient, AgentHubMCPError
from .docimport import DocImportManager
from .library import LibraryManager
from .markdown_view import extract_wikilinks, slugify, strip_markdown
from .ragbridge import RagBridge, RagBridgeError
from .proto import (
    E_CONFLICT,
    E_FORBIDDEN,
    E_INTERNAL,
    E_INVALID_ARGUMENT,
    E_NOT_FOUND,
    E_PAYLOAD_TOO_LARGE,
    ProtocolError,
)
from .store import WikiStore

MAX_TITLE = 300
MAX_CONTENT = 512 * 1024
MAX_SUBMISSION_CONTENT = 256 * 1024
DEFAULT_CATEGORIES = ("general", "media", "web", "pascal", "lingofuse", "python", "ai", "devops", "code", "docs", "research")


def now_iso() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _norm_tags(tags: Any) -> str:
    if tags is None:
        return ""
    if isinstance(tags, (list, tuple)):
        parts = [str(t).strip() for t in tags]
    else:
        parts = [p.strip() for p in re.split(r"[,，;；|]", str(tags))]
    seen: List[str] = []
    for p in parts:
        if p and p not in seen:
            seen.append(p)
    return ", ".join(seen[:20])


class WikiService:
    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.cfg = cfg
        self.started_at = time.time()
        self.store = WikiStore(cfg["db_path"])
        # Optional Z-AgentHub RAG bridge (standalone / no-op when rag.base_url is empty).
        self._rag = RagBridge(cfg)
        self._rag_cache: Dict[str, Any] = {"ts": 0.0, "data": None}
        # Optional Z-AgentHub MCP connection for the front-end maintenance console.
        self._hub = AgentHubMCPClient(cfg)
        self._hub_cache: Dict[str, Any] = {"ts": 0.0, "data": None}
        # Document conversion / one-click import center.
        self.docs = DocImportManager(self)
        # Media & whole-file library (images, arbitrary videos, archive vs split).
        self.library = LibraryManager(self, cfg)
        # Web page mirror / crawler import into the wiki (assets + localized HTML + Markdown page).
        from .webimport import WebImportManager
        self.webimport = WebImportManager(self, cfg)
        self._seed_if_empty()

    # ---------------------------------------------------- Z-AgentHub MCP client
    def agenthub_client(self) -> AgentHubMCPClient:
        return self._hub

    def agenthub_status(self, probe: bool = True, force: bool = False, ttl: float = 5.0) -> Dict[str, Any]:
        """Cached status of the Z-AgentHub MCP connection used by the web console."""
        if not self._hub.configured or not probe:
            return self._hub.status(probe=False)
        now = time.time()
        cached = self._hub_cache.get("data")
        if (not force) and isinstance(cached, dict) and (now - float(self._hub_cache.get("ts") or 0.0)) < ttl:
            return dict(cached)
        data = self._hub.status(probe=True)
        self._hub_cache = {"ts": time.time(), "data": data}
        return dict(data)

    # --------------------------------------------------------- RAG bridge
    def rag_client(self) -> RagBridge:
        return self._rag

    def rag_status(self, probe: bool = True, force: bool = False, ttl: float = 5.0) -> Dict[str, Any]:
        """Cached status of the optional Z-AgentHub RAG connection."""
        if not self._rag.configured or not probe:
            return self._rag.status(probe=False)
        now = time.time()
        cached = self._rag_cache.get("data")
        if (not force) and isinstance(cached, dict) and (now - float(self._rag_cache.get("ts") or 0.0)) < ttl:
            return dict(cached)
        data = self._rag.status(probe=True, timeout=min(2.0, float(self._rag.settings.get("timeout_s") or 2.0)))
        self._rag_cache = {"ts": time.time(), "data": data}
        return dict(data)

    @staticmethod
    def _rag_proto_error(exc: RagBridgeError) -> ProtocolError:
        if exc.status in (401, 403):
            code = E_FORBIDDEN
        elif exc.status == 400:
            code = E_INVALID_ARGUMENT
        else:
            code = E_INTERNAL
        return ProtocolError(code, exc.message)

    def rag_sync(self, slug: str = "", full: bool = False, category: str = "",
                 max_pages: int = 2000, actor: str = "service") -> Dict[str, Any]:
        """Push one page or trigger Weaver's Wiki -> RAG sync."""
        if not self._rag.configured:
            raise ProtocolError(E_INVALID_ARGUMENT,
                                "尚未配置 Z-AgentHub RAG（config/service.json 的 rag.base_url）；Wiki 可独立运行")
        try:
            if slug:
                page = self.get_page(slug)
                res = self._rag.push_page(page)
                self._log("rag_push", actor, "rag", page["slug"], page["title"], "同步页面到 RAG")
                self._rag_cache["ts"] = 0.0
                return {"mode": "page", "slug": page["slug"], "title": page["title"], "result": res}
            res = self._rag.sync(full=bool(full), category=(category or None), max_pages=int(max_pages or 2000))
            detail = "Weaver 同步：total=%s ingested=%s unchanged=%s failed=%s" % (
                res.get("total"), res.get("ingested"), res.get("unchanged"), res.get("failed"))
            self._log("rag_push", actor, "rag", "", "zWiki-LF", detail)
            self._rag_cache["ts"] = 0.0
            return {"mode": "weaver_sync", "result": res}
        except RagBridgeError as exc:
            raise self._rag_proto_error(exc) from exc

    def rag_search(self, query: str, top_k: int = 5, alpha: Optional[float] = None,
                   hybrid: Optional[bool] = None) -> Dict[str, Any]:
        if not self._rag.configured:
            raise ProtocolError(E_INVALID_ARGUMENT,
                                "尚未配置 Z-AgentHub RAG（config/service.json 的 rag.base_url）")
        try:
            return self._rag.search(query, top_k=top_k, alpha=alpha, hybrid=hybrid)
        except RagBridgeError as exc:
            raise self._rag_proto_error(exc) from exc

    def rag_ask(self, question: str, top_k: int = 5) -> Dict[str, Any]:
        if not self._rag.configured:
            raise ProtocolError(E_INVALID_ARGUMENT,
                                "尚未配置 Z-AgentHub RAG（config/service.json 的 rag.base_url）")
        try:
            return self._rag.ask(question, top_k=top_k)
        except RagBridgeError as exc:
            raise self._rag_proto_error(exc) from exc

    def _auto_push_rag(self, slug: str) -> Optional[Dict[str, Any]]:
        """Best-effort push after a page write; never breaks or blocks the save."""
        if not (self._rag.configured and self._rag.auto_push):
            return None
        try:
            page = self.get_page(slug)
            timeout = min(2.0, float(self._rag.settings.get("timeout_s") or 2.0))
            res = self._rag.push_page(page, timeout=timeout)
            self._log("rag_push", "zWiki-LF", "rag", slug, page["title"], "自动同步页面到 RAG")
            self._rag_cache["ts"] = 0.0
            return {"pushed": True, "result": res}
        except Exception as exc:  # noqa: BLE001 - RAG must never break a Wiki write
            msg = getattr(exc, "message", str(exc))
            self._log("rag_push", "zWiki-LF", "rag", slug, slug, "自动同步失败：" + msg)
            return {"pushed": False, "error": msg}

    # ------------------------------------------------------------ plumbing
    def _log(self, kind: str, actor: str = "", source: str = "", slug: str = "",
             title: str = "", detail: str = "") -> None:
        try:
            self.store.execute(
                "INSERT INTO activity(ts, kind, actor, source, slug, title, detail) VALUES(?,?,?,?,?,?,?)",
                (now_iso(), kind, actor or "", source or "", slug or "", title or "", detail or ""),
            )
        except Exception:  # noqa: BLE001
            pass

    def _seed_if_empty(self) -> None:
        n = self.count_pages()
        if n > 0:
            return
        home_title = "首页"
        content = (
            "# 欢迎使用 zWiki-LF\n\n"
            "这是 Z 系 Wiki 信息系统的默认首页。\n\n"
            "- 直接在网页上 **新建 / 编辑 / 回退** 页面，每次保存都会生成一条可对比的修订记录。\n"
            "- 其他工具流（爬虫、脚本、远程系统、Pascal 客户端）通过 LingoFuse 的 `wiki.submit` 或 HTTP `/api/submit` 提交内容，进入 **审核队列**，批准后自动入库。\n"
            "- 站内链接使用 `[[页面标题]]` 语法，例如 [[使用指南]]、[[外部提交流]]。\n\n"
            "```text\n"
            "LingoFuse  App: Wiki   端点: ipc:wiki\n"
            "wiki.get / wiki.put / wiki.submit / wiki.ingest / wiki.review / wiki.search\n"
            "```\n"
        )
        for title, body, cat, tags in (
            (home_title, content, "general", "首页, 入门"),
            ("使用指南", self._guide_content(), "docs", "指南, 编辑"),
            ("外部提交流", self._flow_content(), "docs", "LingoFuse, 提交流, 爬虫"),
        ):
            self.save_page(title=title, content=body, summary="默认初始化页面", author="system",
                           category=cat, tags=tags, comment="seed", source="system")

    @staticmethod
    def _guide_content() -> str:
        return (
            "# 使用指南\n\n"
            "## 一、网页编辑\n\n"
            "1. 点右上角 **新建页面**，填写标题与正文（Markdown）。\n"
            "2. 编辑页右侧实时预览；保存时填写修改摘要与作者名。\n"
            "3. 每次保存生成一条修订（r1, r2, ...），可在 **历史** 中查看差异并回退。\n\n"
            "## 二、站内链接\n\n"
            "用 `[[页面标题]]` 引用其它页面，用 `[[页面标题|显示文字]]` 自定义文字。\n"
            "不存在的页面会显示为红色链接，点击即可创建。\n\n"
            "## 三、分类与标签\n\n"
            "页面可设置分类与逗号分隔的标签，用于首页筛选与搜索。\n\n"
            "## 四、文档转换与一键导入\n\n"
            "- 打开 **文档转换中心**（`/import`），把 Word / PDF / PPT / Excel / HTML / Markdown 等文档转换为 Markdown 页面。\n"
            "- 支持上传文件、单个/多个目录、整盘与网络共享（UNC）；重复文件按 SHA-256 跳过，变更文件自动生成新修订。\n"
            "- 命令行：`python wiki_cli.py import-docs <文档目录> --mode publish`。\n\n"
            "## 五、ZSearch / Z-AgentChat 联动\n\n"
            "- 本机默认地址 `http://127.0.0.1:8790`，检索接口 `GET /api/search?q=关键词&limit=10`。\n"
            "- ZSearch Studio 启动搜索时会自动探测 Wiki 在线并优先检索；Z-AgentChat 可直接访问本 Wiki。\n\n"
            "## 六、保护页面\n\n"
            "受保护页面拒绝来自外部提交流的直接写入，只能由网页编辑修改或经审核队列批准。\n\n"
            "回到 [[首页]]。\n"
        )

    @staticmethod
    def _flow_content() -> str:
        return (
            "# 外部提交流（LingoFuse 范式）\n\n"
            "外部工具不必直接改网页：只要实现 LingoFuse 客户端，调用 App `Wiki`（端点 `ipc:wiki`）的提交接口即可。\n\n"
            "## 提交流 API\n\n"
            "- `wiki.submit`：提交单条内容（标题 + 正文 + 来源 + 作者 + 标签 + 原链接），返回 `submission_id`，状态 `pending`。\n"
            "- `wiki.ingest`：批量提交（爬虫一次回传多条），返回 accepted / duplicate / rejected 计数。\n"
            "- `wiki.submissions`：查看队列（pending / approved / rejected）。\n"
            "- `wiki.review`：审核（approve / reject），批准后自动建页或追加到已有页面。\n\n"
            "## 去重与溯源\n\n"
            "- `dedupe_key`：同一来源对同一内容的稳定标识，重复提交返回已存在的记录。\n"
            "- `source` / `author` / `url` 会随页面修订保存，审核入站的修订带 `submission` 来源标记。\n\n"
            "## 等价 HTTP 接口\n\n"
            "`POST /api/submit`、`GET /api/submissions`、`POST /api/review`，字段与 LingoFuse 接口一致，方便远程或非 LingoFuse 系统接入。\n"
        )

    # --------------------------------------------------------------- stats
    def count_pages(self) -> int:
        r = self.store.query_one("SELECT COUNT(*) AS n FROM pages")
        return int(r["n"]) if r else 0

    def stats(self) -> Dict[str, Any]:
        p = self.store.query_one("SELECT COUNT(*) AS n FROM pages") or {"n": 0}
        r = self.store.query_one("SELECT COUNT(*) AS n FROM revisions") or {"n": 0}
        s = self.store.query_one(
            "SELECT SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,"
            " SUM(CASE WHEN status='approved' THEN 1 ELSE 0 END) AS approved,"
            " SUM(CASE WHEN status='rejected' THEN 1 ELSE 0 END) AS rejected FROM submissions"
        ) or {}
        a = self.store.query_one("SELECT COUNT(*) AS n FROM activity") or {"n": 0}
        cats = self.store.query(
            "SELECT category, COUNT(*) AS n FROM pages GROUP BY category ORDER BY n DESC")
        docs = self.docs.stats()
        lib = self.library.stats()
        return {
            "pages": int(p["n"]),
            "revisions": int(r["n"]),
            "pending": int(s.get("pending") or 0),
            "approved": int(s.get("approved") or 0),
            "rejected": int(s.get("rejected") or 0),
            "activity": int(a["n"]),
            "categories": cats,
            "documents": docs.get("sources", 0),
            "documents_imported": docs.get("imported_pages", 0),
            "import_jobs_active": docs.get("active_jobs", 0),
            "library_items": lib.get("items", 0),
            "library_images": lib.get("images", 0),
            "library_videos": lib.get("videos", 0),
            "library_bytes": lib.get("total_bytes", 0),
            "library_bytes_human": lib.get("total_bytes_human", "0 B"),
            "search_engine": "fts5-trigram" if self.store.fts_enabled else "like",
            "version": __version__,
        }

    def info(self) -> Dict[str, Any]:
        st = self.stats()
        from .mcp import MCP_PROTOCOL_VERSION, build_tool_specs
        mcp_cfg = cfgmod.mcp_settings(self.cfg)
        host = str(self.cfg.get("host") or "127.0.0.1")
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"
        port = self.cfg.get("port", 8790)
        return {
            "service": cfgmod.SERVICE_NAME,
            "version": self.cfg.get("version") or __version__,
            "app": self.cfg.get("app") or cfgmod.SERVICE_APP_NAME,
            "endpoint": self.cfg.get("endpoint") or cfgmod.DEFAULT_ENDPOINT,
            "backend": "Flask + SQLite",
            "web_url": "http://%s:%s/" % (host, port),
            "db_path": self.cfg["db_path"],
            "apis": list(cfgmod.ALL_APIS),
            "stats": {k: st[k] for k in ("pages", "revisions", "pending", "approved", "rejected")},
            "demo": self.demo_status(),
            "rag": {
                "configured": self._rag.configured,
                "base_url": self._rag.base_url,
                "auto_push": self._rag.auto_push,
                "category": self._rag.settings.get("category") or "",
            },
            "mcp": {
                "http_enabled": bool(mcp_cfg.get("http_enabled", True)),
                "endpoint": "http://%s:%s/mcp" % (host, port),
                "stdio_command": "python wiki_mcp.py --stdio",
                "protocol_version": MCP_PROTOCOL_VERSION,
                "token_required": bool(mcp_cfg.get("token")),
                "allow_writes": bool(mcp_cfg.get("allow_writes", True)),
                "tool_count": len(build_tool_specs()),
            },
            "agenthub": {
                "configured": self._hub.configured,
                "mcp_url": self._hub.mcp_url,
                "token_set": bool(self._hub.settings.get("token")),
            },
            "clients": 0,
        }

    def health(self) -> Dict[str, Any]:
        st = self.stats()
        c = self.store.conn()
        try:
            c.execute("SELECT 1")
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        finally:
            c.close()
        mcp_cfg = cfgmod.mcp_settings(self.cfg)
        return {
            "status": "ok" if db_ok else "degraded",
            "version": __version__,
            "db_ok": db_ok,
            "pages": st["pages"],
            "revisions": st["revisions"],
            "pending": st["pending"],
            "documents": st["documents"],
            "documents_imported": st["documents_imported"],
            "library_items": st["library_items"],
            "library_videos": st["library_videos"],
            "library_api": "/api/library?q={query}&limit=20",
            "search_engine": st["search_engine"],
            "wiki_role": "knowledge_source",
            "search_api": "/api/search?q={query}&limit=10",
            "demo_mode": self.demo_status()["mode"],
            "rag_configured": self._rag.configured,
            "mcp_http": bool(mcp_cfg.get("http_enabled", True)),
            "mcp_token_required": bool(mcp_cfg.get("token")),
            "agenthub_configured": self._hub.configured,
            "uptime_s": round(time.time() - self.started_at, 1),
        }

    # --------------------------------------------------------------- pages
    def _find_page(self, slug_or_title: str) -> Optional[Dict[str, Any]]:
        key = (slug_or_title or "").strip()
        if not key:
            return None
        p = self.store.query_one("SELECT * FROM pages WHERE slug = ?", (key,))
        if p:
            return p
        p = self.store.query_one("SELECT * FROM pages WHERE slug = ?", (slugify(key),))
        if p:
            return p
        p = self.store.query_one("SELECT * FROM pages WHERE lower(title) = lower(?)", (key,))
        return p

    def resolve_title(self, title: str) -> Optional[str]:
        p = self._find_page(title)
        return p["slug"] if p else None

    def get_page(self, slug_or_title: str, with_history: bool = False) -> Dict[str, Any]:
        p = self._find_page(slug_or_title)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug_or_title)
        out = dict(p)
        out["tags"] = [t.strip() for t in (p["tags"] or "").split(",") if t.strip()]
        out["excerpt"] = strip_markdown(p["content"], 240)
        out["wikilinks"] = extract_wikilinks(p["content"])
        out["backlinks"] = self.backlinks(p["slug"])
        if with_history:
            out["history"] = self.history(p["slug"])
        return out

    def list_pages(self, category: str = "", tag: str = "", limit: int = 50,
                   offset: int = 0, sort: str = "updated") -> Dict[str, Any]:
        limit = max(1, min(int(limit or 50), 500))
        offset = max(0, int(offset or 0))
        where = []
        params: List[Any] = []
        if category:
            where.append("category = ?")
            params.append(category)
        if tag:
            where.append("(',' || tags || ',') LIKE ?")
            params.append("%, " + tag + ",%")
        w = (" WHERE " + " AND ".join(where)) if where else ""
        order = "updated_at DESC, id DESC" if sort != "title" else "title COLLATE NOCASE ASC"
        rows = self.store.query(
            "SELECT slug, title, summary, category, tags, author, source, protected,"
            " created_at, updated_at, current_rev FROM pages" + w + " ORDER BY " + order +
            " LIMIT ? OFFSET ?", tuple(params) + (limit, offset))
        total = self.store.query_one("SELECT COUNT(*) AS n FROM pages" + w, tuple(params))
        for r in rows:
            r["tags"] = [t.strip() for t in (r["tags"] or "").split(",") if t.strip()]
        return {"pages": rows, "total": int(total["n"]) if total else 0, "limit": limit, "offset": offset}

    def save_page(self, title: str, content: str, summary: str = "", author: str = "",
                  tags: Any = "", category: str = "general", comment: str = "",
                  source: str = "web", slug: str = "", protected: Optional[bool] = None,
                  force: bool = False, base_rev: Optional[int] = None) -> Dict[str, Any]:
        title = (title or "").strip()
        if not title:
            raise ProtocolError(E_INVALID_ARGUMENT, "title is required")
        if len(title) > MAX_TITLE:
            raise ProtocolError(E_INVALID_ARGUMENT, "title too long (max %d)" % MAX_TITLE)
        content = content if isinstance(content, str) else ("" if content is None else str(content))
        if len(content) > MAX_CONTENT:
            raise ProtocolError(E_PAYLOAD_TOO_LARGE, "content too large (max %d chars)" % MAX_CONTENT)
        category = (category or "general").strip() or "general"
        tags_s = _norm_tags(tags)
        summary = (summary or "").strip()[:500]
        author = (author or "anonymous").strip()[:120]
        comment = (comment or "").strip()[:300]
        source = (source or "web").strip()[:40]
        slug = (slug or "").strip() or slugify(title)

        existing = self.store.query_one("SELECT * FROM pages WHERE slug = ?", (slug,))
        if existing is None:
            existing = self.store.query_one("SELECT * FROM pages WHERE lower(title) = lower(?)", (title,))
        if existing is not None:
            slug = existing["slug"]
            if base_rev is not None and not force:
                try:
                    expected = int(base_rev)
                except (TypeError, ValueError):
                    expected = None
                if expected is not None and expected != int(existing["current_rev"]):
                    raise ProtocolError(
                        E_CONFLICT,
                        "page was modified: based on r%d, current is r%d"
                        % (expected, int(existing["current_rev"])))
            if source in ("lingofuse", "api", "cli", "submission", "mcp") and existing["protected"] and not force:
                raise ProtocolError(E_FORBIDDEN, "page is protected: %s" % slug)
            same = (existing["title"] == title and existing["content"] == content
                    and existing["summary"] == summary and existing["category"] == category
                    and existing["tags"] == tags_s)
            if same and protected is None:
                return {"slug": slug, "rev": existing["current_rev"], "created": False,
                        "changed": False, "title": existing["title"]}
            rev = int(existing["current_rev"]) + 1
            prot = existing["protected"] if protected is None else (1 if protected else 0)
            ts = now_iso()
            c = self.store.transaction()
            try:
                c.execute(
                    "UPDATE pages SET title=?, content=?, summary=?, category=?, tags=?, author=?,"
                    " source=?, protected=?, updated_at=?, current_rev=? WHERE id=?",
                    (title, content, summary, category, tags_s, author, source, prot, ts, rev, existing["id"]))
                c.execute(
                    "INSERT INTO revisions(page_id, slug, rev, title, content, summary, category, tags,"
                    " author, source, comment, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (existing["id"], slug, rev, title, content, summary, category, tags_s, author,
                     source, comment, ts))
                c.commit()
            finally:
                c.close()
            self._log("update", author, source, slug, title, comment or summary)
            out = {"slug": slug, "rev": rev, "created": False, "changed": True, "title": title}
            rag_info = self._auto_push_rag(slug) if source != "system" else None
            if rag_info is not None:
                out["rag"] = rag_info
            return out

        ts = now_iso()
        prot = 1 if protected else 0
        c = self.store.transaction()
        try:
            cur = c.execute(
                "INSERT INTO pages(slug, title, content, summary, category, tags, author, source,"
                " protected, created_at, updated_at, current_rev) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
                (slug, title, content, summary, category, tags_s, author, source, prot, ts, ts))
            page_id = cur.lastrowid
            c.execute(
                "INSERT INTO revisions(page_id, slug, rev, title, content, summary, category, tags,"
                " author, source, comment, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (page_id, slug, 1, title, content, summary, category, tags_s, author, source,
                 comment or "create", ts))
            c.commit()
        finally:
            c.close()
        self._log("create", author, source, slug, title, comment or summary)
        out = {"slug": slug, "rev": 1, "created": True, "changed": True, "title": title}
        rag_info = self._auto_push_rag(slug) if source != "system" else None
        if rag_info is not None:
            out["rag"] = rag_info
        return out

    def delete_page(self, slug: str, actor: str = "admin", source: str = "web") -> Dict[str, Any]:
        p = self._find_page(slug)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug)
        c = self.store.transaction()
        try:
            c.execute("DELETE FROM revisions WHERE page_id=?", (p["id"],))
            c.execute("DELETE FROM pages WHERE id=?", (p["id"],))
            c.commit()
        finally:
            c.close()
        self._log("delete", actor, source, p["slug"], p["title"], "page deleted")
        return {"slug": p["slug"], "deleted": True}

    def revert_page(self, slug: str, rev: int, actor: str = "admin", source: str = "web") -> Dict[str, Any]:
        p = self._find_page(slug)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug)
        r = self.store.query_one("SELECT * FROM revisions WHERE page_id=? AND rev=?", (p["id"], int(rev)))
        if not r:
            raise ProtocolError(E_NOT_FOUND, "revision not found: r%s" % rev)
        return self.save_page(title=r["title"], content=r["content"], summary=r["summary"],
                              author=actor, tags=r["tags"], category=r["category"],
                              comment="revert to r%d" % int(rev), source=source,
                              slug=p["slug"], protected=bool(p["protected"]), force=True)

    def history(self, slug: str) -> List[Dict[str, Any]]:
        p = self._find_page(slug)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug)
        rows = self.store.query(
            "SELECT rev, title, summary, author, source, comment, created_at, length(content) AS size"
            " FROM revisions WHERE page_id=? ORDER BY rev DESC", (p["id"],))
        return rows

    def get_revision(self, slug: str, rev: int) -> Dict[str, Any]:
        p = self._find_page(slug)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug)
        r = self.store.query_one("SELECT * FROM revisions WHERE page_id=? AND rev=?", (p["id"], int(rev)))
        if not r:
            raise ProtocolError(E_NOT_FOUND, "revision not found: r%s" % rev)
        return dict(r)

    def diff(self, slug: str, from_rev: Optional[int] = None, to_rev: Optional[int] = None) -> Dict[str, Any]:
        p = self._find_page(slug)
        if not p:
            raise ProtocolError(E_NOT_FOUND, "page not found: %s" % slug)
        to_rev = int(to_rev) if to_rev else int(p["current_rev"])
        if from_rev is None:
            from_rev = max(1, to_rev - 1)
        a = self.get_revision(p["slug"], int(from_rev))
        b = self.get_revision(p["slug"], to_rev)
        lines_a = (a["content"] or "").splitlines()
        lines_b = (b["content"] or "").splitlines()
        diff_lines = list(difflib.unified_diff(
            lines_a, lines_b, fromfile="r%d" % a["rev"], tofile="r%d" % b["rev"], lineterm=""))
        stat = {"added": 0, "removed": 0}
        for ln in diff_lines:
            if ln.startswith("+++") or ln.startswith("---"):
                continue
            if ln.startswith("+"):
                stat["added"] += 1
            elif ln.startswith("-"):
                stat["removed"] += 1
        return {
            "slug": p["slug"], "title": b["title"],
            "from_rev": int(a["rev"]), "to_rev": int(b["rev"]),
            "from_meta": {"author": a["author"], "created_at": a["created_at"], "comment": a["comment"]},
            "to_meta": {"author": b["author"], "created_at": b["created_at"], "comment": b["comment"]},
            "diff": "\n".join(diff_lines) if diff_lines else "(no changes)",
            "identical": not diff_lines,
            "added": stat["added"], "removed": stat["removed"],
        }

    def backlinks(self, slug: str) -> List[Dict[str, Any]]:
        p = self._find_page(slug)
        if not p:
            return []
        target = p["title"]
        rows = self.store.query("SELECT slug, title, content FROM pages WHERE id <> ? AND content LIKE '%[[%'", (p["id"],))
        out = []
        for r in rows:
            links = extract_wikilinks(r["content"])
            if any(slugify(t) == p["slug"] or t.lower() == target.lower() for t in links):
                out.append({"slug": r["slug"], "title": r["title"]})
        return out

    # -------------------------------------------------------------- search
    def search(self, q: str, limit: int = 20) -> Dict[str, Any]:
        q = (q or "").strip()
        limit = max(1, min(int(limit or 20), 100))
        if not q:
            return {"query": q, "results": [], "total": 0,
                    "mode": "fts5" if self.store.fts_enabled else "like",
                    "source": "zWiki-LF"}
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows: List[Dict[str, Any]] = []
        mode = "like"
        tokens: List[str] = []
        for part in re.split(r"[\s,，。.;；:：/\\|()（）\[\]\"']+", q):
            part = part.strip()
            if len(part) >= 2 and part.lower() not in [t.lower() for t in tokens]:
                tokens.append(part)
        matched_term = q
        if self.store.fts_enabled and len(q) >= 3:
            candidates = ['"' + q.replace('"', '""') + '"']
            if len(tokens) > 1:
                fts_parts = []
                for t in tokens:
                    if len(t) >= 3 or (len(t) >= 2 and any(ord(ch) > 127 for ch in t)):
                        fts_parts.append('"' + t.replace('"', '""') + '"')
                if fts_parts:
                    candidates.append(" OR ".join(fts_parts))
            for match in candidates:
                try:
                    rows = self.store.query(
                        "SELECT p.slug, p.title, p.content, p.summary, p.category, p.tags,"
                        " p.author, p.updated_at, p.current_rev,"
                        " bm25(pages_fts, 8.0, 1.0, 2.5, 2.0) AS rank"
                        " FROM pages_fts JOIN pages p ON p.id = pages_fts.rowid"
                        " WHERE pages_fts MATCH ? ORDER BY rank LIMIT ?",
                        (match, limit))
                except Exception:  # noqa: BLE001 - degrade gracefully if FTS table is unavailable
                    rows = []
                if rows:
                    mode = "fts5"
                    break
        if not rows:
            rows = self.store.query(
                "SELECT slug, title, content, summary, category, tags, author, updated_at, current_rev"
                " FROM pages WHERE title LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\'"
                " OR tags LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\'"
                " ORDER BY (CASE WHEN title LIKE ? ESCAPE '\\' THEN 0 ELSE 1 END), updated_at DESC LIMIT ?",
                (like, like, like, like, like, limit))
            mode = "like"
        if not rows and len(tokens) > 1:
            # Multi-word natural-language queries: OR the terms so a long prompt still
            # finds the pages that best overlap it, ranked by the number of term hits.
            scored = {}
            base_rows = {}
            for term in tokens[:8]:
                tl = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                part_rows = self.store.query(
                    "SELECT slug, title, content, summary, category, tags, author, updated_at, current_rev"
                    " FROM pages WHERE title LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\'"
                    " OR tags LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\' LIMIT ?",
                    (tl, tl, tl, tl, limit * 2))
                for r in part_rows:
                    slug = r["slug"]
                    base_rows[slug] = r
                    scored[slug] = scored.get(slug, 0) + (3 if term.lower() in (r["title"] or "").lower() else 1)
            ordered = sorted(scored.keys(), key=lambda s: (-scored[s], base_rows[s]["updated_at"] or ""))
            rows = [base_rows[s] for s in ordered[:limit]]
            if rows:
                mode = "like"
                matched_term = ""
                for term in tokens:
                    if any(term.lower() in (r["title"] or "").lower() or term.lower() in (r["content"] or "").lower()
                           for r in rows[:1]):
                        matched_term = term
                        break
        if len(tokens) > 1 and rows:
            # Long natural-language queries: keep the pages that best overlap the
            # prompt instead of returning every page that matched one stop word.
            cov = []
            for idx_r, r in enumerate(rows):
                hay = ((r.get("title") or "") + " " + (r.get("content") or "") + " " +
                       (r.get("summary") or "") + " " + (r.get("tags") or "")).lower()
                hits = sum(1 for t in tokens[:8] if t.lower() in hay)
                cov.append((hits, -idx_r, r))
            best_hits = max(c[0] for c in cov) if cov else 0
            if best_hits >= 2:
                cutoff = max(2, (best_hits + 1) // 2)
                cov = sorted([c for c in cov if c[0] >= cutoff], key=lambda c: (-c[0], -c[1]))
                rows = [c[2] for c in cov[:limit]]
        results = []
        ql = q.lower()
        for r in rows:
            plain = strip_markdown(r["content"], 0)
            idx = plain.lower().find(ql)
            if idx < 0 and ql not in (r["title"] or "").lower():
                probe = matched_term if matched_term and matched_term.lower() != ql else ""
                if not probe:
                    for term in tokens:
                        if term.lower() in plain.lower() or term.lower() in (r["title"] or "").lower():
                            probe = term
                            break
                if probe:
                    idx = plain.lower().find(probe.lower())
            if idx < 0:
                snippet = plain[:120] + ("…" if len(plain) > 120 else "")
            else:
                start = max(0, idx - 40)
                snippet = ("…" if start else "") + plain[start:start + 140] + ("…" if start + 140 < len(plain) else "")
            results.append({
                "slug": r["slug"], "title": r["title"], "snippet": snippet,
                "url": "/wiki/" + r["slug"],
                "category": r["category"], "tags": [t.strip() for t in (r["tags"] or "").split(",") if t.strip()],
                "updated_at": r["updated_at"], "current_rev": r["current_rev"],
                "source": "zWiki-LF",
            })
        # Merge media/file library hits with page hits.  Reserve a few slots so
        # an uploaded video / image is discoverable from the same search box.
        file_cap = max(1, min(max(limit // 3, 1), 20))
        file_results: List[Dict[str, Any]] = []
        try:
            file_results = self.library.search(q, limit=file_cap)
        except Exception:  # noqa: BLE001 - library search must never break page search
            file_results = []
        if file_results:
            keep = max(0, limit - len(file_results))
            results = results[:keep] + file_results
        return {"query": q, "results": results, "total": len(results),
                "mode": mode, "source": "zWiki-LF",
                "page_hits": len(results) - len(file_results),
                "file_hits": len(file_results)}

    # --------------------------------------------------------- submissions
    def submit(self, title: str, content: str, source: str = "lingofuse", author: str = "",
               summary: str = "", category: str = "general", tags: Any = "",
               url: str = "", dedupe_key: str = "", target_slug: str = "",
               attach_mode: str = "auto", payload: Optional[Dict[str, Any]] = None,
               kind: str = "page") -> Dict[str, Any]:
        title = (title or "").strip()
        content = content if isinstance(content, str) else ("" if content is None else str(content))
        if not title:
            raise ProtocolError(E_INVALID_ARGUMENT, "title is required")
        if len(title) > MAX_TITLE:
            raise ProtocolError(E_INVALID_ARGUMENT, "title too long (max %d)" % MAX_TITLE)
        if not content.strip():
            raise ProtocolError(E_INVALID_ARGUMENT, "content is required")
        if len(content) > MAX_SUBMISSION_CONTENT:
            raise ProtocolError(E_PAYLOAD_TOO_LARGE, "content too large for submission (max %d chars)" % MAX_SUBMISSION_CONTENT)
        source = (source or "lingofuse").strip()[:80]
        author = (author or "external-tool").strip()[:120]
        slug = (target_slug or "").strip() or slugify(title)
        dedupe_key = (dedupe_key or "").strip()[:300]
        url = (url or "").strip()[:800]
        if not dedupe_key and url:
            dedupe_key = "url:" + url.lower()
        if dedupe_key:
            existing = self.store.query_one(
                "SELECT * FROM submissions WHERE dedupe_key = ? AND status IN ('pending','approved')"
                " ORDER BY id DESC LIMIT 1", (dedupe_key,))
            if existing:
                return {"duplicate": True, "submission": self._sub_row(existing)}
        payload = payload if isinstance(payload, dict) else {}
        sid = self.store.execute(
            "INSERT INTO submissions(kind, source, author, title, target_slug, content, summary,"
            " category, tags, url, dedupe_key, attach_mode, payload, status, created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?)",
            (kind or "page", source, author, title, slug, content, (summary or "").strip()[:500],
             (category or "general").strip() or "general", _norm_tags(tags), url, dedupe_key,
             attach_mode or "auto", json.dumps(payload, ensure_ascii=False), now_iso()))
        self._log("submit", author, source, slug, title, url or dedupe_key)
        return {"duplicate": False, "submission": self.get_submission(sid)}

    @staticmethod
    def _sub_row(r: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(r)
        out["tags"] = [t.strip() for t in (r.get("tags") or "").split(",") if t.strip()]
        try:
            out["payload"] = json.loads(r.get("payload") or "{}")
        except Exception:  # noqa: BLE001
            out["payload"] = {}
        return out

    def get_submission(self, sid: int) -> Dict[str, Any]:
        r = self.store.query_one("SELECT * FROM submissions WHERE id = ?", (int(sid),))
        if not r:
            raise ProtocolError(E_NOT_FOUND, "submission not found: %s" % sid)
        return self._sub_row(r)

    def list_submissions(self, status: str = "pending", limit: int = 100) -> Dict[str, Any]:
        limit = max(1, min(int(limit or 100), 500))
        if status and status != "all":
            rows = self.store.query(
                "SELECT id, kind, source, author, title, target_slug, summary, category, tags, url,"
                " dedupe_key, status, created_at, reviewed_at, reviewer, review_note, result_slug,"
                " result_rev FROM submissions WHERE status = ? ORDER BY id DESC LIMIT ?", (status, limit))
        else:
            rows = self.store.query(
                "SELECT id, kind, source, author, title, target_slug, summary, category, tags, url,"
                " dedupe_key, status, created_at, reviewed_at, reviewer, review_note, result_slug,"
                " result_rev FROM submissions ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["tags"] = [t.strip() for t in (r["tags"] or "").split(",") if t.strip()]
        counts = self.store.query_one(
            "SELECT SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,"
            " SUM(CASE WHEN status='approved' THEN 1 ELSE 0 END) AS approved,"
            " SUM(CASE WHEN status='rejected' THEN 1 ELSE 0 END) AS rejected FROM submissions") or {}
        return {
            "status": status, "submissions": rows,
            "counts": {"pending": int(counts.get("pending") or 0),
                       "approved": int(counts.get("approved") or 0),
                       "rejected": int(counts.get("rejected") or 0)},
        }

    def review(self, submission_id: int, action: str, reviewer: str = "admin",
               note: str = "") -> Dict[str, Any]:
        action = (action or "").strip().lower()
        if action not in ("approve", "reject"):
            raise ProtocolError(E_INVALID_ARGUMENT, "action must be approve or reject")
        sub = self.get_submission(submission_id)
        if sub["status"] != "pending":
            raise ProtocolError(E_CONFLICT, "submission %s is already %s" % (submission_id, sub["status"]))
        reviewer = (reviewer or "admin").strip()[:120]
        note = (note or "").strip()[:500]
        if action == "reject":
            self.store.execute(
                "UPDATE submissions SET status='rejected', reviewed_at=?, reviewer=?, review_note=?"
                " WHERE id=?", (now_iso(), reviewer, note, sub["id"]))
            self._log("reject", reviewer, "review", sub["target_slug"], sub["title"], note)
            return {"id": sub["id"], "status": "rejected", "reviewer": reviewer}
        # approve -> create or attach to a page
        slug = sub["target_slug"] or slugify(sub["title"])
        existing = self.store.query_one("SELECT * FROM pages WHERE slug = ?", (slug,))
        if existing is None:
            existing = self.store.query_one("SELECT * FROM pages WHERE lower(title)=lower(?)", (sub["title"],))
        if existing is not None:
            mode = (sub.get("attach_mode") or "auto").lower()
            if mode == "replace":
                content = sub["content"]
            else:  # auto / append -> append a dated section to keep existing content
                block = "\n\n---\n\n## 外部提交补充（%s · %s）\n\n%s\n" % (
                    sub["source"], now_iso()[:10], sub["content"].strip())
                content = (existing["content"] or "").rstrip() + block
            res = self.save_page(
                title=existing["title"], content=content,
                summary=sub["summary"] or existing["summary"], author=sub["author"] or "external-tool",
                tags=(existing["tags"] + ", " + sub["tags"]) if sub["tags"] else existing["tags"],
                category=existing["category"] or sub["category"],
                comment="approved submission #%d (%s)" % (sub["id"], sub["source"]),
                source="submission", slug=existing["slug"], force=True)
        else:
            res = self.save_page(
                title=sub["title"], content=sub["content"], summary=sub["summary"],
                author=sub["author"] or "external-tool", tags=sub["tags"],
                category=sub["category"] or "general",
                comment="approved submission #%d (%s)" % (sub["id"], sub["source"]),
                source="submission", slug=slug, force=True)
        self.store.execute(
            "UPDATE submissions SET status='approved', reviewed_at=?, reviewer=?, review_note=?,"
            " result_slug=?, result_rev=? WHERE id=?",
            (now_iso(), reviewer, note, res["slug"], res["rev"], sub["id"]))
        self._log("approve", reviewer, "review", res["slug"], res["title"], note)
        return {"id": sub["id"], "status": "approved", "reviewer": reviewer,
                "slug": res["slug"], "rev": res["rev"], "created": res["created"]}

    def ingest(self, items: List[Dict[str, Any]], source: str = "crawler",
               author: str = "", default_category: str = "general",
               default_tags: Any = "") -> Dict[str, Any]:
        if not isinstance(items, list):
            raise ProtocolError(E_INVALID_ARGUMENT, "items must be a list")
        if len(items) > 200:
            raise ProtocolError(E_PAYLOAD_TOO_LARGE, "too many items in one ingest call (max 200)")
        accepted, duplicates, rejected = [], [], []
        for i, it in enumerate(items):
            if not isinstance(it, dict):
                rejected.append({"index": i, "reason": "item is not an object"})
                continue
            try:
                r = self.submit(
                    title=it.get("title") or it.get("name") or "",
                    content=it.get("content") or it.get("body") or it.get("text") or "",
                    source=it.get("source") or source or "crawler",
                    author=it.get("author") or author or "crawler",
                    summary=it.get("summary") or "",
                    category=it.get("category") or default_category,
                    tags=it.get("tags") or default_tags,
                    url=it.get("url") or it.get("link") or "",
                    dedupe_key=it.get("dedupe_key") or "",
                    target_slug=it.get("target_slug") or "",
                    attach_mode=it.get("attach_mode") or "auto",
                    payload={"ingest_index": i},
                )
                sid = r["submission"]["id"]
                if r["duplicate"]:
                    duplicates.append(sid)
                else:
                    accepted.append(sid)
            except ProtocolError as exc:
                rejected.append({"index": i, "reason": exc.message})
        self._log("ingest", author or "crawler", source, "", "",
                  "accepted=%d duplicate=%d rejected=%d" % (len(accepted), len(duplicates), len(rejected)))
        return {"accepted": len(accepted), "duplicate": len(duplicates), "rejected": len(rejected),
                "accepted_ids": accepted, "duplicate_ids": duplicates, "rejected_items": rejected}

    # ------------------------------------------------------------- activity
    def recent(self, limit: int = 30, kind: str = "") -> List[Dict[str, Any]]:
        limit = max(1, min(int(limit or 30), 200))
        if kind:
            return self.store.query(
                "SELECT * FROM activity WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, limit))
        return self.store.query("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,))

    # ---------------------------------------------------------- import/export
    def export_all(self) -> Dict[str, Any]:
        pages = self.store.query("SELECT * FROM pages ORDER BY id")
        revs = self.store.query("SELECT * FROM revisions ORDER BY page_id, rev")
        return {"format": "zwiki-lf-export", "version": 1, "exported_at": now_iso(),
                "pages": pages, "revisions": revs}

    def import_data(self, data: Dict[str, Any], actor: str = "import") -> Dict[str, Any]:
        pages = data.get("pages") if isinstance(data, dict) else None
        if not isinstance(pages, list):
            raise ProtocolError(E_INVALID_ARGUMENT, "export data must contain a 'pages' list")
        created = updated = skipped = 0
        for p in pages:
            if not isinstance(p, dict) or not p.get("title"):
                skipped += 1
                continue
            existing = self.store.query_one("SELECT id, slug FROM pages WHERE slug=?", (p.get("slug") or slugify(p["title"]),))
            r = self.save_page(title=p["title"], content=p.get("content") or "",
                               summary=p.get("summary") or "", author=p.get("author") or actor,
                               tags=p.get("tags") or "", category=p.get("category") or "general",
                               comment="import", source="import", slug=p.get("slug") or "",
                               force=True)
            if r["created"]:
                created += 1
            elif r["changed"]:
                updated += 1
            else:
                skipped += 1
        return {"created": created, "updated": updated, "skipped": skipped}

    # ------------------------------------------------------------ demo data
    @staticmethod
    def _demo_pack(lang: str = "zh-CN"):
        """Return (name, version, pages, submissions) for a demo language."""
        raw = str(lang or "").strip().lower()
        if raw.startswith("en"):
            return DEMO_NAME_EN, DEMO_VERSION_EN, DEMO_PAGES_EN, DEMO_SUBMISSIONS_EN
        return DEMO_NAME, DEMO_VERSION, DEMO_PAGES, DEMO_SUBMISSIONS

    def demo_status(self, lang: str = "zh-CN") -> Dict[str, Any]:
        """Report whether the built-in demo dataset for ``lang`` is loaded."""
        pack_name, pack_version, pages, submissions = self._demo_pack(lang)
        demo_slugs = [slugify(p["title"]) for p in pages]
        present = 0
        if demo_slugs:
            marks = ",".join("?" * len(demo_slugs))
            row = self.store.query_one(
                "SELECT COUNT(*) AS n FROM pages WHERE slug IN (%s)" % marks, tuple(demo_slugs))
            present = int((row or {}).get("n") or 0)
        demo_keys = [s["dedupe_key"] for s in submissions if s.get("dedupe_key")]
        sub_present = 0
        if demo_keys:
            marks = ",".join("?" * len(demo_keys))
            row = self.store.query_one(
                "SELECT COUNT(*) AS n FROM submissions WHERE dedupe_key IN (%s)" % marks, tuple(demo_keys))
            sub_present = int((row or {}).get("n") or 0)
        pages_total = len(pages)
        if present == 0:
            mode = "off"
        elif present >= pages_total:
            mode = "demo"
        else:
            mode = "partial"
        return {
            "name": pack_name,
            "version": pack_version,
            "lang": "en" if str(lang or "").strip().lower().startswith("en") else "zh-CN",
            "pages_total": pages_total,
            "pages_present": present,
            "submissions_total": len(submissions),
            "submissions_present": sub_present,
            "loaded": present >= pages_total,
            "mode": mode,
        }

    def load_demo(self, reset: bool = False, actor: str = "demo-loader", lang: str = "zh-CN") -> Dict[str, Any]:
        """Load the built-in demo dataset (Chinese or English).

        ``reset=True``  ("use demo data"): wipe all wiki content first, then load the demo.
        ``reset=False`` ("add demo data"): keep existing content and only add what is missing.
        Both modes are idempotent for pages/submissions that already exist.
        """
        pack_name, pack_version, pages, submissions = self._demo_pack(lang)
        demo_lang = "en" if str(lang or "").strip().lower().startswith("en") else "zh-CN"
        default_author = "Demo Loader" if demo_lang == "en" else "演示数据"
        default_reviewer = "Demo Reviewer" if demo_lang == "en" else "演示审核员"

        if reset:
            for table in ("activity", "submissions", "revisions", "pages", "doc_sources", "import_jobs"):
                try:
                    self.store.execute("DELETE FROM %s" % table)
                except Exception:  # noqa: BLE001
                    pass
            try:
                self.store.execute("DELETE FROM sqlite_sequence")
            except Exception:  # noqa: BLE001
                pass

        pages_created = pages_skipped = revisions_added = 0
        for spec in pages:
            title = spec["title"]
            slug = slugify(title)
            existing = self.store.query_one("SELECT id FROM pages WHERE slug=?", (slug,))
            if existing is not None:
                pages_skipped += 1
                continue
            content = spec["content"]
            self.save_page(
                title=title, content=content, summary=spec.get("summary") or "",
                author=spec.get("author") or default_author, tags=spec.get("tags") or "",
                category=spec.get("category") or "general",
                comment="Demo data · initial revision" if demo_lang == "en" else "演示数据 · 初始版本",
                source="demo", slug=slug, force=True)
            pages_created += 1
            revisions_added += 1
            for ed in spec.get("edits") or []:
                if isinstance(ed.get("content"), str):
                    content = ed["content"]
                elif ed.get("append"):
                    content = content.rstrip() + "\n\n" + ed["append"].strip() + "\n"
                else:
                    continue
                self.save_page(
                    title=title, content=content, summary=ed.get("summary") or spec.get("summary") or "",
                    author=ed.get("author") or spec.get("author") or default_author,
                    tags=spec.get("tags") or "", category=spec.get("category") or "general",
                    comment=ed.get("comment") or ("Demo data · revision" if demo_lang == "en" else "演示数据 · 修订"),
                    source="demo", slug=slug, force=True)
                revisions_added += 1

        subs_created = subs_duplicate = subs_reviewed = 0
        for s in submissions:
            existing_sub = None
            if s.get("dedupe_key"):
                existing_sub = self.store.query_one(
                    "SELECT id FROM submissions WHERE dedupe_key=? ORDER BY id DESC LIMIT 1",
                    (s["dedupe_key"],))
            if existing_sub is not None:
                subs_duplicate += 1
                continue
            r = self.submit(
                title=s["title"], content=s["content"], source=s.get("source") or "demo-crawler",
                author=s.get("author") or ("Demo Crawler" if demo_lang == "en" else "演示爬虫"),
                summary=s.get("summary") or "", category=s.get("category") or "general",
                tags=s.get("tags") or "", url=s.get("url") or "", dedupe_key=s.get("dedupe_key") or "",
                target_slug=s.get("target_slug") or "", attach_mode=s.get("attach_mode") or "auto")
            if r.get("duplicate"):
                subs_duplicate += 1
                continue
            subs_created += 1
            review = s.get("review")
            if isinstance(review, dict) and review.get("action") in ("approve", "reject"):
                self.review(int(r["submission"]["id"]), review["action"],
                            reviewer=review.get("reviewer") or default_reviewer,
                            note=review.get("note") or "")
                subs_reviewed += 1

        self._log("demo", actor, "demo", "", pack_name,
                  ("reset=1" if reset else "reset=0") + " lang=" + demo_lang)
        return {
            "name": pack_name,
            "version": pack_version,
            "lang": demo_lang,
            "reset": bool(reset),
            "pages_created": pages_created,
            "pages_skipped": pages_skipped,
            "revisions_added": revisions_added,
            "submissions_created": subs_created,
            "submissions_duplicate": subs_duplicate,
            "submissions_reviewed": subs_reviewed,
            "demo": self.demo_status(lang=demo_lang),
            "stats": self.stats(),
        }
