# -*- coding: utf-8 -*-
"""Flask web UI + HTTP JSON API for zWiki-LF."""

from __future__ import annotations

import html as html_mod
import json as json_mod
import os
import time
from typing import Any, Dict, Optional
from urllib.parse import quote, urlencode

from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from markupsafe import Markup, escape

from . import __version__, config as cfgmod
from .i18n import (
    COOKIE_NAME,
    JS_MESSAGES,
    SUPPORTED_LOCALES,
    normalize_locale,
    pick_locale,
    translate,
)
from .agenthub_mcp import AgentHubMCPError, normalize_mcp_tool_result
from .library import LIBRARY_KINDS, iter_file_range, parse_range_header
from .markdown_view import render_markdown, slugify
from .mcp import (
    JSONRPC_INVALID_REQUEST,
    JSONRPC_PARSE_ERROR,
    JSONRPC_UNAUTHORIZED,
    WikiMCPCore,
)
from .proto import E_CONFLICT, ProtocolError
from .service import DEFAULT_CATEGORIES, WikiService

STATUS_LABELS = {"pending": "待审核", "approved": "已批准", "rejected": "已驳回"}
KIND_LABELS = {"create": "新建", "update": "编辑", "delete": "删除", "submit": "提交",
               "approve": "批准", "reject": "驳回", "revert": "回退", "ingest": "批量提交",
               "import": "导入", "demo": "演示数据", "rag_push": "RAG 同步",
               "doc_import": "文档转换导入", "library_add": "文件存档",
               "library_split": "媒体入库"}


def create_app(cfg: Dict[str, Any], service: Optional[WikiService] = None) -> Flask:
    cfg = dict(cfg)
    svc = service or WikiService(cfg)
    root = cfg.get("root") or cfgmod.find_root()
    app = Flask(__name__,
                template_folder=__import__("os").path.join(root, "web", "templates"),
                static_folder=__import__("os").path.join(root, "web", "static"))
    app.config["JSON_AS_ASCII"] = False
    app.json.ensure_ascii = False
    app.config["SERVICE"] = svc
    app.config["CFG"] = cfg
    mcp_core = WikiMCPCore(svc, cfg)
    app.config["MCP_CORE"] = mcp_core
    mcp_cfg = cfgmod.mcp_settings(cfg)
    _mcp_host = str(cfg.get("host") or "127.0.0.1")
    if _mcp_host in ("0.0.0.0", "::", ""):
        _mcp_host = "127.0.0.1"
    mcp_http_url = "http://%s:%s/mcp" % (_mcp_host, cfg.get("port", 8790))

    @app.before_request
    def _select_locale() -> None:
        g.locale = pick_locale(request)

    @app.after_request
    def _remember_locale(resp):
        try:
            explicit = normalize_locale(request.args.get("lang"))
            if explicit:
                resp.set_cookie(COOKIE_NAME, explicit, max_age=365 * 86400,
                                samesite="Lax", path="/")
            resp.headers["Content-Language"] = getattr(g, "locale", "zh-CN")
        except Exception:  # noqa: BLE001
            pass
        return resp

    def tr(key: str, **kwargs: Any) -> str:
        return translate(getattr(g, "locale", "zh-CN"), key, **kwargs)

    def lang_url(code: str) -> str:
        params: Dict[str, Any] = {}
        for k, v in request.args.items(multi=True):
            if k != "lang":
                params.setdefault(k, []).append(v)
        params["lang"] = code
        flat = []
        for k, values in params.items():
            if isinstance(values, list):
                for v in values:
                    flat.append((k, v))
            else:
                flat.append((k, values))
        return request.path + "?" + urlencode(flat)

    def _subtitle(locale: str) -> str:
        if locale == "en":
            return str(cfg.get("web_subtitle_en") or "Z-series Wiki information system · Desktop & mobile editing · Revision history · LingoFuse & standard MCP submissions · Z-AgentHub MCP / RAG ready")
        return str(cfg.get("web_subtitle") or "Z-series Wiki information system · Editable · Versioned · LingoFuse submissions · Mobile-friendly")

    def token_ok(expected_key: str) -> bool:
        expected = (cfg.get(expected_key) or "").strip()
        if not expected:
            return True
        return _supplied_token() == expected

    def _supplied_token() -> str:
        supplied = (request.headers.get("X-Wiki-Token") or request.headers.get("X-Wiki-Admin")
                    or request.args.get("token") or request.form.get("token") or "")
        if not supplied:
            try:
                body = request.get_json(silent=True) or {}
                supplied = str(body.get("token") or "")
            except Exception:  # noqa: BLE001
                supplied = ""
        return supplied

    def token_ok_any(*keys: str) -> bool:
        """Any configured token from *keys*; local-open (all empty) stays open."""
        expected = [(cfg.get(key) or "").strip() for key in keys]
        expected = [e for e in expected if e]
        if not expected:
            return True
        return _supplied_token() in expected

    def render(text: str) -> str:
        return render_markdown(text, resolver=svc.resolve_title)

    def highlight(text: str, q: str) -> Markup:
        if not q:
            return escape(text or "")
        low = (text or "").lower()
        ql = q.lower()
        out, pos = [], 0
        while True:
            idx = low.find(ql, pos)
            if idx < 0:
                out.append(escape(text[pos:]))
                break
            out.append(escape(text[pos:idx]))
            out.append(Markup("<mark>%s</mark>") % escape(text[idx:idx + len(q)]))
            pos = idx + len(q)
        return Markup("".join(out))

    CATEGORY_SOURCES = {
        "general": "综合", "media": "媒体", "web": "网页", "pascal": "Pascal", "lingofuse": "LingoFuse",
        "python": "Python", "ai": "AI", "devops": "DevOps", "code": "源代码",
        "docs": "文档", "research": "研究",
    }

    @app.context_processor
    def inject_globals() -> Dict[str, Any]:
        probe_hub = request.path.startswith("/console")
        hub = svc.agenthub_status(probe=probe_hub)
        locale = getattr(g, "locale", "zh-CN")
        demo_lang = "en" if locale == "en" else "zh-CN"
        cats = {c: tr(src) for c, src in CATEGORY_SOURCES.items()}
        return {
            "site": {
                "id": "zwiki-lf",
                "title": cfg.get("web_title") or "zWiki-LF",
                "subtitle": _subtitle(locale),
                "version": __version__,
                "app": cfg.get("app") or "Wiki",
                "endpoint": cfg.get("endpoint") or "ipc:wiki",
                "web_url": "http://%s:%s/" % (cfg.get("host", "127.0.0.1"), cfg.get("port", 8790)),
                "listen_host": cfg.get("host", "127.0.0.1"),
                "port": cfg.get("port", 8790),
                "lan_urls": cfgmod.lan_urls(cfg),
                "github_url": "https://github.com/PassByYou888/zWiki-LF",
                "gitee_url": "https://gitee.com/passbyyou888/zWiki-LF",
            },
            "categories": list(DEFAULT_CATEGORIES),
            "category_labels": cats,
            "status_labels": {k: tr(v) for k, v in STATUS_LABELS.items()},
            "kind_labels": {k: tr(v) for k, v in KIND_LABELS.items()},
            "stats": svc.stats(),
            "demo": svc.demo_status(lang=demo_lang),
            "rag": svc.rag_status(probe=True),
            "mcp": mcp_core.public_info(mcp_http_url),
            "mcp_http_url": mcp_http_url,
            "hub": hub,
            "current_path": request.path,
            "quote": quote,
            "t": tr,
            "lang": locale,
            "html_lang": locale,
            "is_en": locale == "en",
            "js_i18n": JS_MESSAGES.get(locale, {}),
            "lang_url": lang_url,
            "supported_locales": SUPPORTED_LOCALES,
        }

    # ------------------------------------------------------------- pages
    @app.get("/")
    def index():
        cat = (request.args.get("category") or "").strip()
        listing = svc.list_pages(category=cat, limit=60)
        recent_changes = svc.recent(limit=12)
        pending = svc.list_submissions("pending", limit=5)
        demo_notice = (request.args.get("demo") or "").strip()
        return render_template("index.html", listing=listing, active_category=cat,
                               recent_changes=recent_changes, pending=pending,
                               demo_notice=demo_notice)

    # ----------------------------------------------------------- demo data
    @app.post("/demo")
    def demo_action():
        action = (request.form.get("action") or "append").strip().lower()
        author = (request.form.get("author") or "web-demo").strip()[:120]
        demo_lang = "en" if getattr(g, "locale", "zh-CN") == "en" else "zh-CN"
        try:
            res = svc.load_demo(reset=(action == "reset"), actor=author, lang=demo_lang)
        except ProtocolError as exc:
            return render_template("error.html", code=exc.code, message=exc.message), 400
        flag = "reset" if res.get("reset") else ("appended" if res.get("pages_created") or res.get("submissions_created") else "unchanged")
        if demo_lang == "en":
            flag += "_en"
        return redirect(url_for("index") + "?demo=%s#demo-card" % flag)

    @app.get("/api/demo")
    def api_demo_get():
        dlang = normalize_locale(request.args.get("lang")) or getattr(g, "locale", "zh-CN")
        return jsonify({"ok": True, "data": svc.demo_status(lang="en" if dlang == "en" else "zh-CN")})

    @app.post("/api/demo")
    def api_demo_post():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        action = str(body.get("action") or "status").strip().lower()
        try:
            dlang = normalize_locale(body.get("lang")) or getattr(g, "locale", "zh-CN")
            dlang = "en" if dlang == "en" else "zh-CN"
            if action in ("status", "info", ""):
                return jsonify({"ok": True, "data": svc.demo_status(lang=dlang)})
            if action in ("load", "append", "add", "join"):
                res = svc.load_demo(reset=False, actor=str(body.get("actor") or "api-demo"), lang=dlang)
            elif action in ("reset", "use", "replace"):
                res = svc.load_demo(reset=True, actor=str(body.get("actor") or "api-demo"), lang=dlang)
            else:
                raise ProtocolError("INVALID_ARGUMENT", "action must be status, load (append) or reset (use demo data)")
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400

    def _sub_payload(body: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "title": body.get("title") or "",
            "content": body.get("content") or body.get("body") or body.get("text") or "",
            "source": body.get("source") or "http-api",
            "author": body.get("author") or "external-tool",
            "summary": body.get("summary") or "",
            "category": body.get("category") or "general",
            "tags": body.get("tags") or "",
            "url": body.get("url") or body.get("link") or "",
            "dedupe_key": body.get("dedupe_key") or "",
            "target_slug": body.get("target_slug") or "",
            "attach_mode": body.get("attach_mode") or "auto",
            "payload": body.get("payload") if isinstance(body.get("payload"), dict) else {},
        }

    # --------------------------------------------------- front-end workbench
    @app.get("/submit")
    def page_submit():
        form = {
            "title": (request.args.get("title") or "").strip(),
            "source": (request.args.get("source") or "web-submit").strip() or "web-submit",
            "author": "", "category": "general", "tags": "", "summary": "",
            "url": "", "dedupe_key": "", "target_slug": "", "attach_mode": "auto",
            "content": "",
        }
        return render_template("submit.html", form=form, error=None, submitted=False)

    @app.post("/submit")
    def page_submit_post():
        payload = _sub_payload(request.form)
        payload["source"] = payload.get("source") or "web-submit"
        payload["author"] = payload.get("author") or "web-submitter"
        form = {k: str(request.form.get(k) or "") for k in (
            "title", "source", "author", "category", "tags", "summary", "url",
            "dedupe_key", "target_slug", "attach_mode", "content")}
        try:
            res = svc.submit(**payload)
        except ProtocolError as exc:
            return render_template("submit.html", form=form, error=exc.message, submitted=False), 400
        sub = res.get("submission") or {}
        sid = int(sub.get("id") or 0)
        if sid:
            suffix = "&duplicate=1" if res.get("duplicate") else "&submitted=1"
            return redirect("/review/%d?%s" % (sid, suffix.lstrip("&")))
        return redirect("/review?submitted=1")

    @app.get("/console")
    def maintenance_console():
        force = (request.args.get("refresh") or "0").strip().lower() in ("1", "true", "yes")
        hub = svc.agenthub_status(probe=True, force=force)
        hub_tools = []
        hub_error = ""
        if hub.get("configured") and hub.get("connected"):
            try:
                hub_tools = svc.agenthub_client().list_tools(timeout=min(3.0, float(hub.get("timeout_s") or 3.0)))
            except AgentHubMCPError as exc:
                hub_error = exc.message
        locale = getattr(g, "locale", "zh-CN")
        local_tools = mcp_core.tools(lang=locale)
        console_data = {
            "local_tools": local_tools,
            "hub_tools": hub_tools,
            "hub_error": hub_error,
            "mcp_url": mcp_http_url,
            "lang": locale,
        }
        return render_template("console.html", tools=local_tools, hub=hub,
                               hub_tools=hub_tools, hub_error=hub_error,
                               console_data=console_data)

    def _strip_dup_title(content: str, title: str) -> str:
        """Drop a leading ``# Title`` when it repeats the page title shown above."""
        lines = (content or "").split("\n")
        for i, ln in enumerate(lines):
            if not ln.strip():
                continue
            m = __import__("re").match(r"^\s*#\s+(.+?)\s*#*\s*$", ln)
            if m and m.group(1).strip().lower() == (title or "").strip().lower():
                return "\n".join(lines[i + 1:]).lstrip("\n")
            break
        return content

    @app.get("/wiki/<path:slug>")
    def page_view(slug: str):
        try:
            page = svc.get_page(slug, with_history=True)
        except ProtocolError:
            return render_template("404.html", slug=slug), 404
        html = render(_strip_dup_title(page["content"], page["title"]))
        return render_template("page.html", page=page, content_html=Markup(html))

    @app.get("/new")
    def page_new():
        title = (request.args.get("title") or "").strip()
        return render_template("edit.html", page=None, title=title, content="",
                               summary="", author="", category="general", tags="",
                               is_new=True, base_rev=0, current_rev=0)

    @app.get("/edit/<path:slug>")
    def page_edit(slug: str):
        try:
            page = svc.get_page(slug)
        except ProtocolError:
            return render_template("404.html", slug=slug), 404
        return render_template("edit.html", page=page, title=page["title"], content=page["content"],
                               summary="", author="", category=page["category"],
                               tags=", ".join(page["tags"]), is_new=False,
                               base_rev=int(page["current_rev"]), current_rev=int(page["current_rev"]))

    @app.post("/save")
    def page_save():
        form = request.form
        title = (form.get("title") or "").strip()
        is_new = (form.get("is_new") or "") == "1"
        slug = (form.get("slug") or "").strip() if not is_new else ""
        force_overwrite = (form.get("force_overwrite") or "") == "1"
        raw_base = (form.get("base_rev") or "").strip()
        base_rev: Optional[int] = None
        if raw_base:
            try:
                base_rev = int(raw_base)
            except ValueError:
                base_rev = None
        payload = dict(
            title=title, content=form.get("content") or "",
            summary=form.get("summary") or "", author=form.get("author") or "anonymous",
            tags=form.get("tags") or "", category=form.get("category") or "general",
            comment=form.get("comment") or ("新建页面" if is_new else "网页编辑"),
            source="web", slug=slug, force=force_overwrite,
            base_rev=None if force_overwrite else base_rev)
        try:
            res = svc.save_page(**payload)
        except ProtocolError as exc:
            if exc.code == E_CONFLICT:
                target = slug or title
                try:
                    current = svc.get_page(target)
                except ProtocolError:
                    current = None
                if current is not None:
                    mine = {
                        "title": title, "content": payload["content"], "summary": payload["summary"],
                        "author": payload["author"], "tags": payload["tags"],
                        "category": payload["category"],
                    }
                    latest_html = Markup(render(_strip_dup_title(current["content"], current["title"])))
                    mine_html = Markup(render(payload["content"]))
                    return render_template("conflict.html", page=current, mine=mine,
                                           base_rev=base_rev or 0,
                                           latest_html=latest_html, mine_html=mine_html), 409
            return render_template("error.html", code=exc.code, message=exc.message), 400
        return redirect(url_for("page_view", slug=res["slug"]) + "?saved=1")

    @app.post("/revert/<path:slug>/<int:rev>")
    def page_revert(slug: str, rev: int):
        try:
            res = svc.revert_page(slug, rev, actor=(request.form.get("author") or "web-editor"), source="web")
        except ProtocolError as exc:
            return render_template("error.html", code=exc.code, message=exc.message), 400
        return redirect(url_for("page_view", slug=res["slug"]) + "?reverted=1")

    @app.post("/protect/<path:slug>")
    def page_protect(slug: str):
        try:
            page = svc.get_page(slug)
            flag = (request.form.get("protected") or "") == "1"
            svc.save_page(title=page["title"], content=page["content"], summary=page["summary"],
                          author=request.form.get("author") or "web-editor", tags=page["tags"],
                          category=page["category"],
                          comment="开启保护" if flag else "解除保护", source="web",
                          slug=page["slug"], protected=flag, force=True)
        except ProtocolError as exc:
            return render_template("error.html", code=exc.code, message=exc.message), 400
        return redirect(url_for("page_view", slug=slug))

    @app.post("/delete/<path:slug>")
    def page_delete(slug: str):
        try:
            svc.delete_page(slug, actor=request.form.get("author") or "web-editor", source="web")
        except ProtocolError as exc:
            return render_template("error.html", code=exc.code, message=exc.message), 400
        return redirect(url_for("index"))

    # ------------------------------------------------------- history/diff
    @app.get("/history/<path:slug>")
    def page_history(slug: str):
        try:
            page = svc.get_page(slug)
            hist = svc.history(slug)
        except ProtocolError:
            return render_template("404.html", slug=slug), 404
        return render_template("history.html", page=page, history=hist)

    @app.get("/diff/<path:slug>")
    def page_diff(slug: str):
        try:
            page = svc.get_page(slug)
            from_rev = request.args.get("from", type=int)
            to_rev = request.args.get("to", type=int)
            d = svc.diff(slug, from_rev, to_rev)
        except ProtocolError as exc:
            if exc.code == "NOT_FOUND" and not svc._find_page(slug):
                return render_template("404.html", slug=slug), 404
            return render_template("error.html", code=exc.code, message=exc.message), 400
        diff_lines = []
        for ln in d["diff"].splitlines():
            if ln.startswith("+++") or ln.startswith("---"):
                cls = "diff-meta"
            elif ln.startswith("@@"):
                cls = "diff-hunk"
            elif ln.startswith("+"):
                cls = "diff-add"
            elif ln.startswith("-"):
                cls = "diff-del"
            else:
                cls = "diff-ctx"
            diff_lines.append({"text": ln, "cls": cls})
        return render_template("diff.html", page=page, d=d, diff_lines=diff_lines)

    # -------------------------------------------------------------- search
    @app.get("/search")
    def search():
        q = (request.args.get("q") or "").strip()
        res = svc.search(q, limit=50)
        for r in res["results"]:
            r["snippet_html"] = highlight(r["snippet"], q)
        return render_template("search.html", q=q, res=res)

    @app.get("/recent")
    def recent():
        kind = (request.args.get("kind") or "").strip()
        items = svc.recent(limit=80, kind=kind)
        return render_template("recent.html", items=items, active_kind=kind)

    # ------------------------------------------------- media & file library
    def _library_page_payload(**extra: Any) -> Dict[str, Any]:
        q = (request.args.get("q") or "").strip()
        kind = (request.args.get("kind") or "").strip().lower()
        category = (request.args.get("category") or "").strip()
        tag = (request.args.get("tag") or "").strip()
        sort = (request.args.get("sort") or "newest").strip()
        limit = 24
        try:
            page_no = max(1, int(request.args.get("page") or 1))
        except (TypeError, ValueError):
            page_no = 1
        listing = svc.library.list_items(q=q, kind=kind, category=category, tag=tag,
                                         sort=sort, limit=limit, offset=(page_no - 1) * limit)
        payload = {
            "caps": svc.library.capabilities(),
            "listing": listing,
            "libstats": listing["stats"],
            "active_kind": kind,
            "active_category": category,
            "active_sort": sort,
            "library_kinds": list(LIBRARY_KINDS),
            "page_no": page_no,
            "page_count": max(1, (int(listing["total"]) + limit - 1) // limit),
        }
        payload.update(extra)
        return payload

    @app.get("/library")
    def page_library():
        payload = _library_page_payload()
        uploaded = request.args.get("uploaded", type=int) or 0
        failed_n = request.args.get("failed", type=int) or 0
        mode_done = (request.args.get("mode_done") or "").strip().lower()
        job_id = request.args.get("job", type=int) or 0
        return render_template("library.html", uploaded=uploaded, failed_n=failed_n,
                               mode_done=mode_done, done_job_id=job_id, error="",
                               upload_result=None, **payload)

    @app.post("/library/upload")
    def page_library_upload():
        files = request.files.getlist("files") + request.files.getlist("file")
        uploads = []
        for f in files:
            if f and f.filename:
                uploads.append({"filename": f.filename, "stream": f.stream, "mime": f.mimetype or ""})
        form = request.form
        mode = (form.get("mode") or "archive").strip().lower()
        if not uploads:
            payload = _library_page_payload()
            return render_template("library.html", error=tr("请先选择要上传的文件"),
                                   uploaded=0, failed_n=0, mode_done="", done_job_id=0,
                                   upload_result=None, **payload), 400
        try:
            res = svc.library.submit_uploads(
                uploads, mode=mode,
                title=form.get("title") or "",
                summary=form.get("summary") or "",
                tags=form.get("tags") or "",
                category=form.get("category") or "auto",
                author=form.get("author") or "zWiki Library",
                source="web", origin="upload")
        except ProtocolError as exc:
            payload = _library_page_payload()
            return render_template("library.html", error=exc.message, uploaded=0, failed_n=0,
                                   mode_done="", done_job_id=0, upload_result=None, **payload), 400
        if res.get("ok_count", 0) == 0:
            payload = _library_page_payload()
            first_err = (res.get("failed") or [{}])[0].get("error") or tr("上传失败")
            return render_template("library.html", error=first_err, uploaded=0,
                                   failed_n=res.get("failed_count", 0), mode_done="",
                                   done_job_id=0, upload_result=res, **payload), 400
        ok_items = [r for r in res["items"] if r.get("ok")]
        if len(uploads) == 1 and len(ok_items) == 1 and not res.get("failed"):
            r = ok_items[0]
            if r.get("target") == "page" and r.get("page"):
                return redirect(url_for("page_view", slug=r["page"]["slug"]) + "?from=library")
            if r.get("target") == "document_job" and r.get("job_id"):
                return redirect(url_for("page_import") + "?job=%d" % int(r["job_id"]))
            if r.get("item"):
                return redirect(r["item"]["detail_url"] + "?uploaded=1")
        job_id = int((res.get("job") or {}).get("id") or 0)
        return redirect(url_for("page_library") + "?uploaded=%d&failed=%d&mode_done=%s&job=%d" % (
            int(res.get("ok_count") or 0), int(res.get("failed_count") or 0), mode, job_id))

    @app.get("/library/item/<int:item_id>")
    def page_library_item(item_id: int):
        try:
            item = svc.library.get_item(item_id)
        except ProtocolError:
            return render_template("404.html", slug="library #%d" % item_id), 404
        linked_page = None
        if item.get("page_slug"):
            try:
                linked_page = svc.get_page(item["page_slug"])
            except ProtocolError:
                linked_page = None
        return render_template("library_item.html", item=item, linked_page=linked_page,
                               uploaded=(request.args.get("uploaded") or "") == "1", error="")

    @app.post("/library/item/<int:item_id>/split")
    def page_library_item_split(item_id: int):
        form = request.form
        try:
            res = svc.library.split_existing(
                item_id, author=form.get("author") or "zWiki Library",
                category=form.get("category") or "auto", tags=form.get("tags") or "",
                title=form.get("title") or "", summary=form.get("summary") or "")
        except ProtocolError as exc:
            try:
                item = svc.library.get_item(item_id)
            except ProtocolError:
                return render_template("404.html", slug="library #%d" % item_id), 404
            linked_page = None
            if item.get("page_slug"):
                try:
                    linked_page = svc.get_page(item["page_slug"])
                except ProtocolError:
                    linked_page = None
            return render_template("library_item.html", item=item, linked_page=linked_page,
                                   uploaded=False, error=exc.message), 400
        if res.get("target") == "page" and res.get("page"):
            return redirect(url_for("page_view", slug=res["page"]["slug"]) + "?from=library")
        job = res.get("job") or {}
        if job.get("id"):
            return redirect(url_for("page_import") + "?job=%d" % int(job["id"]))
        return redirect(url_for("page_library_item", item_id=item_id))

    @app.get("/media/library/<sha>")
    def media_library(sha: str):
        sha = (sha or "").lower()
        try:
            item = svc.library.get_item(sha)
        except ProtocolError:
            abort(404)
        try:
            path = svc.library.blob_path(sha)
        except ProtocolError:
            abort(404)
        if not os.path.isfile(path):
            abort(404)
        size = os.path.getsize(path)
        filename = item.get("filename") or (sha[:12] + ".bin")
        download = (request.args.get("download") or "").strip().lower() in ("1", "true", "yes", "dl")
        inline = (item.get("kind") in ("image", "video", "audio")) and not download
        mime = item.get("mime") or "application/octet-stream"
        ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "") or "download.bin"
        disposition = "inline" if inline else "attachment"
        headers = {
            "Content-Disposition": "%s; filename=\"%s\"; filename*=UTF-8''%s" % (
                disposition, ascii_name, quote(filename)),
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        }
        if mime == "image/svg+xml":
            headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        range_header = request.headers.get("Range")
        if range_header and not download:
            try:
                parsed = parse_range_header(range_header, size)
            except ValueError:
                return Response(status=416, headers={"Content-Range": "bytes */%d" % size,
                                                     "Accept-Ranges": "bytes"})
            if parsed is not None:
                start, end = parsed
                length = end - start + 1
                headers["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
                headers["Content-Length"] = str(length)
                if request.method == "HEAD":
                    return Response(status=206, headers={"Content-Type": mime, **headers})
                resp = Response(iter_file_range(path, start, end, int(svc.library.settings["chunk_bytes"])),
                                status=206, content_type=mime, direct_passthrough=True)
                for k, v in headers.items():
                    resp.headers[k] = v
                return resp
        headers["Content-Length"] = str(size)
        if request.method == "HEAD":
            return Response(status=200, headers={"Content-Type": mime, **headers})
        resp = Response(iter_file_range(path, 0, size - 1, int(svc.library.settings["chunk_bytes"])),
                        status=200, content_type=mime, direct_passthrough=True)
        for k, v in headers.items():
            resp.headers[k] = v
        return resp

    @app.get("/api/library/capabilities")
    def api_library_caps():
        return jsonify({"ok": True, "data": {**svc.library.capabilities(), "stats": svc.library.stats()}})

    @app.get("/api/library")
    def api_library_list():
        data = svc.library.list_items(
            q=request.args.get("q") or "",
            kind=request.args.get("kind") or "",
            category=request.args.get("category") or "",
            tag=request.args.get("tag") or "",
            page_slug=request.args.get("page_slug") or "",
            sort=request.args.get("sort") or "newest",
            limit=request.args.get("limit", 20, type=int) or 20,
            offset=request.args.get("offset", 0, type=int) or 0)
        return jsonify({"ok": True, "data": data})

    @app.get("/api/library/<item_ref>")
    def api_library_item(item_ref: str):
        try:
            return jsonify({"ok": True, "data": svc.library.get_item(item_ref)})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 404

    @app.post("/api/library/upload")
    def api_library_upload():
        if not token_ok_any("submit_token", "admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid token"}}), 403
        files = request.files.getlist("files") + request.files.getlist("file")
        if files:
            uploads = [{"filename": f.filename, "stream": f.stream, "mime": f.mimetype or ""}
                       for f in files if f and f.filename]
            form = request.form
            try:
                res = svc.library.submit_uploads(
                    uploads, mode=form.get("mode") or "archive",
                    title=form.get("title") or "", summary=form.get("summary") or "",
                    tags=form.get("tags") or "", category=form.get("category") or "auto",
                    author=form.get("author") or "api-upload", source="api", origin="upload")
            except ProtocolError as exc:
                return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400
            except Exception as exc:  # noqa: BLE001
                return jsonify({"ok": False, "error": {"code": "INTERNAL", "message": str(exc)}}), 500
            ok = bool(res.get("ok_count"))
            return jsonify({"ok": ok, "data": res}), (200 if ok else 400)
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = {}
        paths = body.get("paths") or ([body.get("path")] if body.get("path") else [])
        if not paths:
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT",
                                                   "message": "multipart 字段 files 或 JSON paths 至少提供一种"}}), 400
        return _api_library_submit_json(body, paths, source="api")

    def _api_library_submit_json(body: Dict[str, Any], paths: Any, source: str = "api"):
        if isinstance(paths, str):
            paths = [paths]
        if not isinstance(paths, list):
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": "paths must be a list"}}), 400
        try:
            res = svc.library.submit_paths(
                [str(p) for p in paths], mode=str(body.get("mode") or "archive"),
                title=str(body.get("title") or ""), summary=str(body.get("summary") or ""),
                tags=body.get("tags") or "", category=str(body.get("category") or "auto"),
                author=str(body.get("author") or "api-library"), source=source,
                recursive=bool(body.get("recursive", True)),
                max_files=int(body.get("max_files") or 0) or None,
                wait_seconds=float(body.get("wait_seconds") or 0))
            ok = bool(res.get("ok_count"))
            return jsonify({"ok": ok, "data": res}), (200 if ok else 400)
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "INTERNAL", "message": str(exc)}}), 500

    @app.post("/api/library/submit")
    def api_library_submit():
        if not token_ok_any("submit_token", "admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid token"}}), 403
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = request.form.to_dict()
        paths = body.get("paths") or ([body.get("path")] if body.get("path") else [])
        if not paths:
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT",
                                                   "message": "paths is required"}}), 400
        return _api_library_submit_json(body, paths, source="api")

    @app.post("/api/library/<int:item_id>/split")
    def api_library_split(item_id: int):
        if not token_ok_any("submit_token", "admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid token"}}), 403
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = request.form.to_dict()
        try:
            res = svc.library.split_existing(
                item_id, author=str(body.get("author") or "api-library"),
                category=str(body.get("category") or "auto"), tags=body.get("tags") or "",
                title=str(body.get("title") or ""), summary=str(body.get("summary") or ""))
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            status = 404 if exc.code == "NOT_FOUND" else 400
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), status

    # -------------------------------------------------------------- review
    @app.get("/review")
    def review():
        status = (request.args.get("status") or "pending").strip()
        listing = svc.list_submissions(status, limit=100)
        return render_template("review.html", listing=listing, active_status=status)

    @app.get("/review/<int:sid>")
    def review_detail(sid: int):
        try:
            sub = svc.get_submission(sid)
        except ProtocolError:
            return render_template("404.html", slug="submission #%d" % sid), 404
        preview = render(sub["content"])
        return render_template("review_detail.html", sub=sub, preview_html=Markup(preview))

    @app.post("/review/<int:sid>")
    def review_action(sid: int):
        action = request.form.get("action") or ""
        reviewer = request.form.get("reviewer") or "web-reviewer"
        note = request.form.get("note") or ""
        try:
            res = svc.review(sid, action, reviewer=reviewer, note=note)
        except ProtocolError as exc:
            return render_template("error.html", code=exc.code, message=exc.message), 400
        if res.get("status") == "approved" and res.get("slug"):
            return redirect(url_for("page_view", slug=res["slug"]) + "?approved=%d" % sid)
        return redirect(url_for("review"))

    # ------------------------------------------------------- doc import center
    def _import_page_payload() -> Dict[str, Any]:
        return {
            "caps": svc.docs.capabilities(),
            "jobs": svc.docs.list_jobs(limit=20),
            "sources": svc.docs.list_sources(limit=50),
            "doc_stats": svc.docs.stats(),
        }

    @app.get("/import")
    def page_import():
        payload = _import_page_payload()
        return render_template("import.html", **payload)

    @app.post("/import/start")
    def page_import_start():
        form = request.form
        roots_raw = form.get("roots") or form.get("root") or ""
        roots = [line.strip() for line in roots_raw.replace(";", "\n").splitlines() if line.strip()]
        exts = form.getlist("exts") or None
        try:
            job = svc.docs.create_job(
                roots=roots, mode=form.get("mode") or "publish",
                category=form.get("category") or "auto", tags=form.get("tags") or "",
                include_exts=exts, recursive=(form.get("recursive") or "1") == "1",
                max_files=int(form.get("max_files") or 2000),
                max_file_mb=float(form.get("max_file_mb") or 64),
                author=form.get("author") or "zWiki DocImport")
        except Exception as exc:  # noqa: BLE001
            payload = _import_page_payload()
            return render_template("import.html", error=str(exc), **payload), 400
        return redirect(url_for("page_import") + "?job=%d" % int(job["id"]))

    @app.post("/import/upload")
    def page_import_upload():
        uploads = []
        for f in request.files.getlist("files"):
            if f and f.filename:
                uploads.append((f.filename, f.read()))
        try:
            job = svc.docs.save_uploads(
                uploads, mode=request.form.get("mode") or "publish",
                category=request.form.get("category") or "auto",
                tags=request.form.get("tags") or "",
                author=request.form.get("author") or "zWiki DocImport",
                include_exts=request.form.getlist("exts") or None)
        except Exception as exc:  # noqa: BLE001
            payload = _import_page_payload()
            return render_template("import.html", error=str(exc), **payload), 400
        return redirect(url_for("page_import") + "?job=%d" % int(job["id"]))

    @app.get("/api/import/docs/capabilities")
    def api_import_caps():
        return jsonify({"ok": True, "data": svc.docs.capabilities()})

    @app.get("/api/convert/status")
    def api_convert_status():
        caps = svc.docs.capabilities()
        return jsonify({"ok": True, "data": {
            **caps, "stats": svc.docs.stats(), "jobs": svc.docs.list_jobs(limit=10),
            "sources": svc.docs.list_sources(limit=20),
        }})

    @app.get("/api/import/docs/jobs")
    def api_import_jobs():
        return jsonify({"ok": True, "data": {"jobs": svc.docs.list_jobs(
            limit=request.args.get("limit", 30, type=int) or 30)}})

    @app.get("/api/import/docs/jobs/<int:job_id>")
    def api_import_job(job_id: int):
        try:
            return jsonify({"ok": True, "data": svc.docs.get_job(job_id)})
        except KeyError:
            return jsonify({"ok": False, "error": {"code": "NOT_FOUND", "message": "job not found"}}), 404

    @app.post("/api/import/docs/jobs/<int:job_id>/cancel")
    def api_import_job_cancel(job_id: int):
        try:
            return jsonify({"ok": True, "data": svc.docs.cancel_job(job_id)})
        except KeyError:
            return jsonify({"ok": False, "error": {"code": "NOT_FOUND", "message": "job not found"}}), 404

    @app.get("/api/import/docs/sources")
    def api_import_sources():
        return jsonify({"ok": True, "data": svc.docs.list_sources(
            limit=request.args.get("limit", 100, type=int) or 100,
            status=request.args.get("status") or "", q=request.args.get("q") or "")})

    @app.post("/api/import/docs")
    def api_import_docs():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        roots_raw = body.get("roots") if body.get("roots") is not None else body.get("paths")
        if roots_raw is None and body.get("root"):
            roots_raw = [body.get("root")]
        if isinstance(roots_raw, str):
            roots = [line.strip() for line in roots_raw.replace(";", "\n").splitlines() if line.strip()]
        elif isinstance(roots_raw, list):
            roots = [str(x).strip() for x in roots_raw if str(x).strip()]
        else:
            roots = []
        try:
            job = svc.docs.create_job(
                roots=roots, mode=str(body.get("mode") or "publish"),
                category=str(body.get("category") or "docs"), tags=body.get("tags") or "",
                include_exts=body.get("exts") or body.get("include_exts") or body.get("groups") or None,
                recursive=bool(body.get("recursive", True)),
                max_files=int(body.get("max_files") or 2000),
                max_file_mb=float(body.get("max_file_mb") or 64),
                author=str(body.get("author") or "api-doc-import"))
            return jsonify({"ok": True, "data": job})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    @app.post("/api/import/upload")
    def api_import_upload():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        uploads = []
        for f in request.files.getlist("files") + request.files.getlist("file"):
            if f and f.filename:
                uploads.append((f.filename, f.read()))
        try:
            job = svc.docs.save_uploads(
                uploads, mode=request.form.get("mode") or "publish",
                category=request.form.get("category") or "docs",
                tags=request.form.get("tags") or "",
                author=request.form.get("author") or "api-upload",
                include_exts=request.form.getlist("exts") or None)
            return jsonify({"ok": True, "data": job})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    @app.post("/api/import/preview")
    def api_import_preview():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        try:
            if request.files.getlist("file"):
                f = request.files.getlist("file")[0]
                res = svc.docs.preview_bytes(f.filename or "document", f.read())
            else:
                res = svc.docs.preview(str(body.get("path") or ""))
            res = dict(res)
            res["html"] = render_markdown(res.get("markdown") or "", resolver=svc.resolve_title)
            return jsonify({"ok": True, "data": res})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    # ------------------------------------------------------- web page mirror import
    def _webimport_params(src: Dict[str, Any]) -> Dict[str, Any]:
        def _bool(key: str, default: bool = False) -> bool:
            v = src.get(key)
            if v is None:
                return default
            if isinstance(v, bool):
                return v
            s = str(v).strip().lower()
            return s not in ("", "0", "false", "no", "off", "none")

        def _int(key: str, default: int) -> int:
            try:
                return int(src.get(key) or default)
            except (TypeError, ValueError):
                return default

        include_links = _bool("include_links", False) or _bool("links", False)
        depth = _int("depth", 1 if include_links else 0)
        if not include_links:
            depth = 0
        mode = str(src.get("mode") or "publish").strip().lower()
        return {
            "url": str(src.get("url") or "").strip(),
            "title": str(src.get("title") or "").strip(),
            "depth": depth, "include_links": include_links,
            "max_pages": _int("max_pages", 12),
            "category": str(src.get("category") or "web").strip() or "web",
            "tags": src.get("tags") or "",
            "author": str(src.get("author") or "zWiki WebImport"),
            "review": _bool("review", False) or mode == "review",
            "html": str(src.get("html") or ""),
            "timeout_s": float(_int("timeout_s", 20) or 20),
            "max_asset_mb": float(_int("max_asset_mb", 80) or 80),
        }

    def _run_webimport(src: Dict[str, Any]) -> Dict[str, Any]:
        return svc.webimport.import_url(**_webimport_params(src))

    @app.post("/api/webimport")
    def api_webimport():
        if not token_ok("submit_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid submit token"}}), 403
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            body = request.form.to_dict()
        try:
            res = _run_webimport(body)
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "IMPORT_FAILED", "message": "%s: %s" % (type(exc).__name__, exc)}}), 500

    @app.get("/api/webimport")
    def api_webimport_get():
        """Browser bookmarklet / curl friendly trigger: /api/webimport?url=...&depth=1&include_links=1"""
        if not token_ok("submit_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid submit token"}}), 403
        try:
            res = _run_webimport(request.args.to_dict())
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": {"code": "IMPORT_FAILED", "message": "%s: %s" % (type(exc).__name__, exc)}}), 500

    @app.post("/webimport")
    def page_webimport_submit():
        if not token_ok("submit_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid submit token"}}), 403
        try:
            res = _run_webimport(request.form.to_dict())
        except Exception as exc:  # noqa: BLE001
            payload = _import_page_payload()
            return render_template("import.html", error="网页导入失败：%s" % exc, webimport_error=str(exc),
                                   webimport_url=request.form.get("url") or "", **payload), 400
        slug = res.get("slug") or ""
        if slug:
            return redirect(url_for("page_view", slug=slug))
        if res.get("submission_id"):
            return redirect(url_for("page_import") + "?submitted=%s" % res["submission_id"])
        return redirect(url_for("page_import"))

    @app.get("/media/webarchive/<path:relpath>")
    def media_webarchive(relpath: str):
        return send_from_directory(svc.webimport.archive_root, relpath)

    @app.get("/api/webimport/capabilities")
    def api_webimport_caps():
        return jsonify({"ok": True, "data": {
            "enabled": True, "archive_root": "/media/webarchive/",
            "endpoint": "/api/webimport", "mcp_tool": "wiki_import_web",
            "options": ["url", "title", "include_links", "depth (1-3)", "max_pages",
                        "category", "tags", "author", "review", "html", "timeout_s", "max_asset_mb"],
            "media": ["img", "video", "audio", "source", "track", "link[stylesheet/icon]", "css url()", "poster"],
        }})

    # ------------------------------------------------------------ HTTP API
    @app.get("/api/health")
    def api_health():
        return jsonify({"ok": True, "data": svc.health()})

    @app.get("/api/stats")
    def api_stats():
        return jsonify({"ok": True, "data": svc.stats()})

    @app.get("/api/pages")
    def api_pages():
        data = svc.list_pages(category=request.args.get("category") or "",
                              tag=request.args.get("tag") or "",
                              limit=request.args.get("limit", 50, type=int) or 50,
                              offset=request.args.get("offset", 0, type=int) or 0)
        return jsonify({"ok": True, "data": data})

    @app.get("/api/page/<path:slug>")
    def api_page(slug: str):
        try:
            return jsonify({"ok": True, "data": svc.get_page(slug, with_history=True)})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 404

    @app.get("/api/search")
    def api_search():
        q = request.args.get("q") or ""
        return jsonify({"ok": True, "data": svc.search(q, limit=request.args.get("limit", 20, type=int) or 20)})

    @app.post("/api/preview")
    def api_preview():
        body = request.get_json(silent=True) or {}
        html = render(str(body.get("content") or ""))
        stats = svc.search("", 1)
        _ = stats
        return jsonify({"ok": True, "html": html})

    @app.post("/api/submit")
    def api_submit():
        if not token_ok("submit_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid submit token"}}), 403
        body = request.get_json(silent=True) or {}
        try:
            items = body.get("items")
            if isinstance(items, list):
                res = svc.ingest(items, source=body.get("source") or "http-api",
                                 author=body.get("author") or "", default_category=body.get("category") or "general",
                                 default_tags=body.get("tags") or "")
                return jsonify({"ok": True, "data": res})
            res = svc.submit(**_sub_payload(body))
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            status = 409 if exc.code == "CONFLICT" else (403 if exc.code == "FORBIDDEN" else 400)
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), status

    @app.get("/api/submissions")
    def api_submissions():
        status = request.args.get("status") or "pending"
        return jsonify({"ok": True, "data": svc.list_submissions(status, limit=request.args.get("limit", 100, type=int) or 100)})

    @app.post("/api/review")
    def api_review():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        try:
            res = svc.review(int(body.get("id") or 0), str(body.get("action") or ""),
                             reviewer=str(body.get("reviewer") or "api-reviewer"),
                             note=str(body.get("note") or ""))
            return jsonify({"ok": True, "data": res})
        except (ProtocolError, ValueError) as exc:
            if isinstance(exc, ProtocolError):
                code, msg, status = exc.code, exc.message, (409 if exc.code == "CONFLICT" else 400)
            else:
                code, msg, status = "INVALID_ARGUMENT", str(exc), 400
            return jsonify({"ok": False, "error": {"code": code, "message": msg}}), status

    @app.get("/api/export")
    def api_export():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        return jsonify({"ok": True, "data": svc.export_all()})

    @app.post("/api/import")
    def api_import():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        try:
            return jsonify({"ok": True, "data": svc.import_data(body, actor=str(body.get("actor") or "import"))})
        except ProtocolError as exc:
            return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), 400

    # -------------------------------------------------- RAG collaboration API
    def _rag_error(exc: ProtocolError):
        status = 403 if exc.code == "FORBIDDEN" else (400 if exc.code in ("INVALID_ARGUMENT", "BAD_REQUEST") else 502)
        return jsonify({"ok": False, "error": {"code": exc.code, "message": exc.message}}), status

    @app.get("/api/rag")
    def api_rag_status():
        raw_probe = (request.args.get("probe") or "1").strip().lower()
        probe = raw_probe not in ("0", "false", "off", "no", "")
        raw_force = (request.args.get("force") or "0").strip().lower()
        force = raw_force in ("1", "true", "yes", "on")
        return jsonify({"ok": True, "data": svc.rag_status(probe=probe, force=force)})

    @app.post("/api/rag/sync")
    def api_rag_sync():
        if not token_ok("admin_token"):
            return jsonify({"ok": False, "error": {"code": "FORBIDDEN", "message": "invalid admin token"}}), 403
        body = request.get_json(silent=True) or {}
        try:
            res = svc.rag_sync(
                slug=str(body.get("slug") or ""),
                full=bool(body.get("full")),
                category=str(body.get("category") or ""),
                max_pages=int(body.get("max_pages") or 2000),
                actor=str(body.get("actor") or "http-api"),
            )
            return jsonify({"ok": True, "data": res})
        except (ProtocolError, ValueError) as exc:
            if isinstance(exc, ProtocolError):
                return _rag_error(exc)
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    @app.post("/api/rag/search")
    def api_rag_search():
        body = request.get_json(silent=True) or {}
        try:
            alpha = body.get("alpha")
            hybrid = body.get("hybrid")
            res = svc.rag_search(
                str(body.get("query") or body.get("q") or ""),
                top_k=int(body.get("top_k") or body.get("limit") or 5),
                alpha=float(alpha) if alpha is not None and str(alpha) != "" else None,
                hybrid=bool(hybrid) if hybrid is not None else None,
            )
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            return _rag_error(exc)
        except (TypeError, ValueError) as exc:
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    @app.post("/api/rag/ask")
    def api_rag_ask():
        body = request.get_json(silent=True) or {}
        try:
            res = svc.rag_ask(
                str(body.get("question") or body.get("query") or ""),
                top_k=int(body.get("top_k") or body.get("limit") or 5),
            )
            return jsonify({"ok": True, "data": res})
        except ProtocolError as exc:
            return _rag_error(exc)
        except (TypeError, ValueError) as exc:
            return jsonify({"ok": False, "error": {"code": "INVALID_ARGUMENT", "message": str(exc)}}), 400

    # ------------------------------------------------- MCP server + Hub console
    def _hub_proto_error(exc: AgentHubMCPError):
        if exc.status in (401, 403):
            code = "FORBIDDEN"
            status = 403
        elif exc.status == 400:
            code = "INVALID_ARGUMENT"
            status = 400
        elif exc.status == 404:
            code = "NOT_FOUND"
            status = 404
        else:
            code = "AGENTHUB_UNAVAILABLE"
            status = 502
        return jsonify({"ok": False, "error": {"code": code, "message": exc.message}}), status

    @app.route("/mcp", methods=["POST", "OPTIONS", "GET"])
    def mcp_endpoint():
        if request.method == "OPTIONS":
            return Response("", status=204, headers={"Allow": "POST, OPTIONS"})
        if request.method != "POST":
            payload = WikiMCPCore.rpc_error(None, JSONRPC_INVALID_REQUEST,
                                            "method not allowed: use POST /mcp")
            resp = jsonify(payload)
            resp.status_code = 405
            resp.headers["Allow"] = "POST, OPTIONS"
            return resp
        if not mcp_cfg.get("http_enabled", True):
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_INVALID_REQUEST,
                                                 "MCP HTTP endpoint is disabled (mcp.http_enabled=false)")), 404
        if not mcp_core.auth_ok(request.headers):
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_UNAUTHORIZED, "unauthorized")), 401
        max_body = int(mcp_cfg.get("max_body_bytes") or 8 * 1024 * 1024)
        if request.content_length and request.content_length > max_body:
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_INVALID_REQUEST,
                                                 "request body too large (max %d bytes)" % max_body)), 400
        raw = request.get_data(cache=False, as_text=False)
        if len(raw) > max_body:
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_INVALID_REQUEST,
                                                 "request body too large (max %d bytes)" % max_body)), 400
        try:
            message = json_mod.loads(raw.decode("utf-8-sig")) if raw.strip() else None
        except Exception as exc:  # noqa: BLE001
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_PARSE_ERROR,
                                                 "parse error: %s" % exc)), 200
        if message is None:
            return jsonify(WikiMCPCore.rpc_error(None, JSONRPC_INVALID_REQUEST,
                                                 "empty JSON-RPC request")), 200
        if isinstance(message, list):
            responses = []
            for item in message:
                out = mcp_core.handle(item)
                if out is not None:
                    responses.append(out)
            if not responses:
                return Response("", status=202)
            return jsonify(responses), 200
        response = mcp_core.handle(message)
        if response is None:
            return Response("", status=202)
        return jsonify(response), 200

    @app.get("/api/mcp/status")
    def api_mcp_status():
        probe = (request.args.get("probe") or "1").strip().lower() not in ("0", "false", "off", "no", "")
        force = (request.args.get("force") or "0").strip().lower() in ("1", "true", "yes", "on")
        return jsonify({"ok": True, "data": {
            "server": mcp_core.public_info(mcp_http_url),
            "hub": svc.agenthub_status(probe=probe, force=force),
            "web_url": "http://%s:%s/" % (
                "127.0.0.1" if str(cfg.get("host")) in ("0.0.0.0", "::", "") else cfg.get("host", "127.0.0.1"),
                cfg.get("port", 8790)),
        }})

    @app.get("/api/mcp/tools")
    def api_mcp_tools():
        return jsonify({"ok": True, "data": {"tools": mcp_core.tools(),
                                             "tool_count": len(mcp_core.tool_names())}})

    @app.post("/api/mcp/local-call")
    def api_mcp_local_call():
        body = request.get_json(silent=True) or {}
        name = str(body.get("name") or "").strip()
        arguments = body.get("arguments")
        if arguments is None:
            arguments = {}
        if not name or not isinstance(arguments, dict):
            return jsonify({"ok": False, "error": {
                "code": "INVALID_ARGUMENT", "message": "name 必填，arguments 必须是 JSON 对象"}}), 400
        started = time.time()
        raw = mcp_core.call_tool(name, arguments)
        envelope = normalize_mcp_tool_result(raw)
        return jsonify({"ok": True, "data": {
            "called_tool": name, "source": "local", "elapsed_ms": round((time.time() - started) * 1000.0, 1),
            "result": envelope,
        }})

    @app.get("/api/agenthub/status")
    def api_agenthub_status():
        probe = (request.args.get("probe") or "1").strip().lower() not in ("0", "false", "off", "no", "")
        force = (request.args.get("force") or "0").strip().lower() in ("1", "true", "yes", "on")
        return jsonify({"ok": True, "data": svc.agenthub_status(probe=probe, force=force)})

    @app.get("/api/agenthub/tools")
    def api_agenthub_tools():
        if not svc.agenthub_client().configured:
            return jsonify({"ok": False, "error": {
                "code": "INVALID_ARGUMENT",
                "message": "尚未配置 Z-AgentHub MCP（config/service.json 的 agenthub.base_url）"}}), 400
        try:
            tools = svc.agenthub_client().list_tools(timeout=min(5.0, float(svc.agenthub_client().timeout_s)))
        except AgentHubMCPError as exc:
            svc.agenthub_client().reset()
            return _hub_proto_error(exc)
        return jsonify({"ok": True, "data": {"tools": tools, "tool_count": len(tools)}})

    @app.post("/api/agenthub/call")
    def api_agenthub_call():
        body = request.get_json(silent=True) or {}
        name = str(body.get("name") or "").strip()
        arguments = body.get("arguments")
        if arguments is None:
            arguments = {}
        if not name or not isinstance(arguments, dict):
            return jsonify({"ok": False, "error": {
                "code": "INVALID_ARGUMENT", "message": "name 必填，arguments 必须是 JSON 对象"}}), 400
        if not svc.agenthub_client().configured:
            return jsonify({"ok": False, "error": {
                "code": "INVALID_ARGUMENT",
                "message": "尚未配置 Z-AgentHub MCP（config/service.json 的 agenthub.base_url）"}}), 400
        timeout_s = body.get("timeout_s")
        try:
            timeout = max(1.0, min(60.0, float(timeout_s))) if timeout_s is not None else None
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": {
                "code": "INVALID_ARGUMENT", "message": "timeout_s 必须是数字"}}), 400
        started = time.time()
        try:
            raw = svc.agenthub_client().call_tool(name, arguments, timeout=timeout)
        except AgentHubMCPError as exc:
            svc.agenthub_client().reset()
            return _hub_proto_error(exc)
        envelope = normalize_mcp_tool_result(raw)
        return jsonify({"ok": True, "data": {
            "called_tool": name, "source": "agenthub", "elapsed_ms": round((time.time() - started) * 1000.0, 1),
            "result": envelope,
        }})

    # -------------------------------------------- feed / llms.txt
    @app.get("/feed.xml")
    def feed_xml():
        pages = svc.list_pages(limit=30)["pages"]
        locale = getattr(g, "locale", "zh-CN")
        base = (cfg.get("web_title") or "zWiki-LF")
        items = []
        for p in pages:
            link = "/wiki/" + quote(p["slug"])
            items.append(
                "<item><title>%s</title><link>%s</link><guid>%s</guid><pubDate>%s</pubDate>"
                "<description>%s</description></item>" % (
                    html_mod.escape(p["title"]), html_mod.escape(link), html_mod.escape(link),
                    html_mod.escape(p["updated_at"]), html_mod.escape(p["summary"] or "")))
        xml = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
               "<title>%s</title><link>/</link><description>%s</description>%s</channel></rss>" % (
                   html_mod.escape(base), html_mod.escape(_subtitle(locale)), "".join(items)))
        return Response(xml, mimetype="application/rss+xml; charset=utf-8")

    @app.get("/llms.txt")
    def llms_txt():
        locale = getattr(g, "locale", "zh-CN")
        en = locale == "en"
        pages = svc.list_pages(limit=100)["pages"]
        title = cfg.get("web_title") or "zWiki-LF"
        lines = ["# %s" % title, "", "> %s" % (_subtitle(locale) or "Z-series Wiki information system"),
                 "", ("## Interfaces" if en else "## 接口"), "",
                 "- LingoFuse: App %s, endpoint %s (wiki.get/wiki.put/wiki.submit/wiki.ingest/wiki.review/wiki.search/wiki.demo/wiki.rag_status/wiki.rag_sync/wiki.rag_search/wiki.rag_ask)" % (
                     cfg.get("app") or "Wiki", cfg.get("endpoint") or "ipc:wiki"),
                 "- Native MCP (Streamable HTTP): POST %s (JSON-RPC 2.0; initialize, tools/list, tools/call, ping; %d tools)" % (
                     mcp_http_url, len(mcp_core.tool_names())),
                 "- Native MCP (stdio): python wiki_mcp.py --stdio",
                 "- HTTP API: /api/pages, /api/page/<slug>, /api/search, /api/import/docs, /api/import/docs/jobs, /api/import/upload, /api/import/preview, /api/convert/status, /api/submit, /api/submissions, /api/review, /api/demo, /api/rag, /api/mcp/status, /api/agenthub/*",
                 "- Document conversion: /import web center + `python wiki_cli.py import-docs <roots...>`; supports Word/PDF/PPT/Excel/HTML/Markdown/CSV/JSON/EPUB from local folders, whole drives, server folders and UNC network shares; MarkItDown preferred with built-in fallback. Search returns slug/title/snippet/url/category/tags via /api/search?q=... for ZSearch Studio / Z-AgentChat auto-discovery.",
                 "- Z-AgentHub: add %s as sources.mcp_servers (id=zwiki) to expose mcp__zwiki__* tools in the Hub; set agenthub.base_url/agenthub.token so the web workspace can call Hub MCP tools." % mcp_http_url,
                 "- Z-AgentHub RAG cooperation: set rag.base_url (and rag.token) in config/service.json; Z-AgentHub Weaver can pull Wiki pages via /api/pages + /api/page/<slug>, and Wiki can sync/search/ask RAG via /api/rag/* and wiki.rag_*. Both run standalone when rag.base_url is empty.",
                 "- Languages: the web UI, desktop tools, and control center ship in English and Simplified Chinese (zh-CN); add ?lang=en or ?lang=zh-CN to any page.",
                 "- Mobile: responsive web UI; run with host 0.0.0.0 to browse, search, and edit from a phone on the same network."]
        lines += ["", ("## Pages" if en else "## 页面"), ""]
        for p in pages:
            lines.append("- [%s](/wiki/%s): %s" % (p["title"], quote(p["slug"]), p["summary"] or ""))
        zh_demo = svc.demo_status(lang="zh-CN")
        en_demo = svc.demo_status(lang="en")
        zh_demo_label = "Chinese demo dataset (zh-CN)" if en else zh_demo["name"]
        en_demo_label = en_demo["name"]
        lines += ["", ("## Demo data" if en else "## 演示数据"), "",
                  "- Built-in Chinese demo dataset: %s (%d pages, %d external submissions)." % (
                      zh_demo_label, zh_demo["pages_total"], zh_demo["submissions_total"]),
                  "- Built-in English demo dataset: %s (%d pages, %d external submissions)." % (
                      en_demo_label, en_demo["pages_total"], en_demo["submissions_total"]),
                  "- Enable with `wiki.demo` (action=load|reset; lang=en|zh-CN), the web UI language switcher, or `python wiki_lf_service.py --demo --demo-lang en`."]
        return Response("\n".join(lines) + "\n", mimetype="text/plain; charset=utf-8")

    @app.get("/sitemap.xml")
    def sitemap_xml():
        pages = svc.list_pages(limit=500)["pages"]
        body = ['<?xml version="1.0" encoding="UTF-8"?>',
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for p in pages:
            body.append("<url><loc>/wiki/%s</loc><lastmod>%s</lastmod></url>" % (
                html_mod.escape(quote(p["slug"])), html_mod.escape((p["updated_at"] or "").replace(" ", "T"))))
        body.append("</urlset>")
        return Response("\n".join(body), mimetype="application/xml; charset=utf-8")

    @app.get("/manifest.webmanifest")
    def web_manifest():
        locale = getattr(g, "locale", "zh-CN")
        title = cfg.get("web_title") or "zWiki-LF"
        data = {
            "name": title,
            "short_name": title,
            "description": _subtitle(locale) or "zWiki-LF Wiki",
            "lang": locale,
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f6f7fb",
            "theme_color": "#4f46e5",
            "icons": [
                {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
                {"src": "/static/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
            ],
        }
        return Response(json_mod.dumps(data, ensure_ascii=False),
                        mimetype="application/manifest+json; charset=utf-8")

    @app.get("/robots.txt")
    def robots_txt():
        return Response("User-agent: *\nAllow: /\nDisallow: /review\nDisallow: /api/\n",
                        mimetype="text/plain; charset=utf-8")

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("404.html", slug=""), 404

    return app


def run_web(cfg: Dict[str, Any], host: Optional[str] = None, port: Optional[int] = None,
            debug: bool = False) -> None:
    app = create_app(cfg)
    app.run(host=host or cfg.get("host", "127.0.0.1"), port=int(port or cfg.get("port", 8790)),
            debug=debug, threaded=True, use_reloader=False)