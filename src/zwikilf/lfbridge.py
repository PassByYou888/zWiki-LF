# -*- coding: utf-8 -*-
"""LingoFuse transport for the zWiki-LF service (App "Wiki", endpoint ipc:wiki)."""

from __future__ import annotations

import inspect
import os
import threading
import time
import traceback
from typing import Any, Callable, Dict, Optional

from . import config as cfgmod
from . import proto
from .service import WikiService

try:  # diagnostics-only liveness probe; guarded for older bindings
    cfgmod.ensure_lingofuse_importable()
    from lingofuse import _lf_native as _native

    _UID_TYPE = _native.TP2P_UID
    _CHECK_UID = _native.LF_Check_UID

    def uid_alive(uid32: bytes) -> bool:
        if len(uid32) != 32:
            return False
        try:
            return bool(_CHECK_UID(_UID_TYPE(*uid32)))
        except Exception:  # noqa: BLE001
            return False

    LIVENESS_AVAILABLE = True
except Exception:  # noqa: BLE001
    LIVENESS_AVAILABLE = False

    def uid_alive(uid32: bytes) -> bool:  # type: ignore[misc]
        return False


def _accepts_with_input(expose: Callable[..., Any]) -> bool:
    try:
        return "with_input" in inspect.signature(expose).parameters
    except (TypeError, ValueError):
        return False


class WikiLFService:
    def __init__(self, cfg: Dict[str, Any], endpoint: Optional[str] = None,
                 logger: Optional[Callable[[str], None]] = None, verbose: bool = False,
                 service: Optional[WikiService] = None) -> None:
        self.cfg = cfg
        self.endpoint = endpoint or cfg.get("endpoint") or cfgmod.DEFAULT_ENDPOINT
        self.svc = service or WikiService(cfg)
        self.log = logger or (lambda msg: print(msg, flush=True))
        self.verbose = verbose
        self._server = None
        self._stop_event = threading.Event()
        self._callers: Dict[str, Dict[str, Any]] = {}
        self._caller_lock = threading.Lock()
        self._uid_local = threading.local()

    # ------------------------------------------------------------- handlers
    def _touch(self, inp: Any) -> str:
        uid_hex = ""
        if inp is not None:
            try:
                uid = inp.get_p2p_uid() or b""
                if len(uid) == 32:
                    uid_hex = bytes(uid).hex()
            except Exception:  # noqa: BLE001
                uid_hex = ""
        if uid_hex:
            self._uid_local.uid = uid_hex
            with self._caller_lock:
                item = self._callers.get(uid_hex)
                if item is None:
                    self._callers[uid_hex] = {"uid": uid_hex, "first_seen": time.time(),
                                              "last_seen": time.time(), "calls": 1}
                else:
                    item["last_seen"] = time.time()
                    item["calls"] += 1
        return uid_hex

    def _invoke(self, api: str, handler: Callable[[Dict[str, Any]], Any], data: Any, inp: Any) -> Dict[str, Any]:
        started = time.perf_counter()
        uid_hex = ""
        try:
            uid_hex = self._touch(inp)
            params, _seq = proto.parse_request(data)
            result = handler(params)
            if self.verbose or api not in (cfgmod.API_PING,):
                self.log("[%s] uid=%s ok in %.0f ms" % (api, uid_hex[:8] or "-", (time.perf_counter() - started) * 1000.0))
            return proto.ok(api, result, uid_hex, started)
        except proto.ProtocolError as exc:
            self.log("[%s] %s: %s" % (api, exc.code, exc.message))
            return proto.error(api, exc.code, exc.message, exc.detail, uid_hex, started)
        except Exception as exc:  # noqa: BLE001
            code, message, detail = proto.classify(exc)
            self.log("[%s] %s: %s" % (api, code, message))
            self.log(traceback.format_exc())
            return proto.error(api, code, message, detail, uid_hex, started)

    def _require_admin(self, p: Dict[str, Any]) -> None:
        expected = (self.cfg.get("admin_token") or "").strip()
        if expected and str(p.get("token") or "") != expected:
            raise proto.ProtocolError(proto.E_FORBIDDEN, "invalid admin token")

    def _require_submit(self, p: Dict[str, Any]) -> None:
        expected = (self.cfg.get("submit_token") or "").strip()
        if expected and str(p.get("token") or "") != expected:
            raise proto.ProtocolError(proto.E_FORBIDDEN, "invalid submit token")

    def _handle_info(self, _p: Dict[str, Any]) -> Dict[str, Any]:
        data = self.svc.info()
        with self._caller_lock:
            data["clients"] = len(self._callers)
        return data

    def _handle_health(self, _p: Dict[str, Any]) -> Dict[str, Any]:
        data = self.svc.health()
        with self._caller_lock:
            data["callers"] = len(self._callers)
        data["endpoint"] = self.endpoint
        data["liveness_probe"] = LIVENESS_AVAILABLE
        return data

    def _handle_ping(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return {"pong": True, "ts": int(time.time()), "note": p.get("note") or ""}

    def _handle_bye(self, p: Dict[str, Any]) -> Dict[str, Any]:
        uid = getattr(self._uid_local, "uid", "") or ""
        with self._caller_lock:
            removed = self._callers.pop(uid, None) is not None
            left = len(self._callers)
        self.log("[wiki.service] bye from uid=%s (%s), %d caller(s) left" % (uid[:8] or "-", p.get("reason") or "-", left))
        return {"bye": True, "removed": removed, "callers_left": left}

    def _handle_shutdown(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_admin(p)
        self.log("[wiki.service] shutdown requested (%s)" % (p.get("reason") or "manual"))
        threading.Timer(0.3, self.stop).start()
        return {"accepted": True}

    def _handle_get(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.get_page(str(p.get("slug") or p.get("title") or ""), with_history=bool(p.get("history")))

    def _handle_list(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.list_pages(category=str(p.get("category") or ""), tag=str(p.get("tag") or ""),
                                   limit=int(p.get("limit") or 50), offset=int(p.get("offset") or 0),
                                   sort=str(p.get("sort") or "updated"))

    def _handle_search(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.search(str(p.get("q") or p.get("query") or ""), limit=int(p.get("limit") or 20))

    def _handle_put(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_admin(p)
        return self.svc.save_page(
            title=str(p.get("title") or ""), content=p.get("content") or "",
            summary=str(p.get("summary") or ""), author=str(p.get("author") or "lingofuse"),
            tags=p.get("tags") or "", category=str(p.get("category") or "general"),
            comment=str(p.get("comment") or "wiki.put"), source=str(p.get("source") or "lingofuse"),
            slug=str(p.get("slug") or ""), force=bool(p.get("force")))

    def _handle_delete(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_admin(p)
        return self.svc.delete_page(str(p.get("slug") or p.get("title") or ""),
                                    actor=str(p.get("actor") or "lingofuse"), source="lingofuse")

    def _handle_submit(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_submit(p)
        return self.svc.submit(
            title=str(p.get("title") or ""), content=p.get("content") or p.get("body") or "",
            source=str(p.get("source") or "lingofuse"), author=str(p.get("author") or "external-tool"),
            summary=str(p.get("summary") or ""), category=str(p.get("category") or "general"),
            tags=p.get("tags") or "", url=str(p.get("url") or p.get("link") or ""),
            dedupe_key=str(p.get("dedupe_key") or ""), target_slug=str(p.get("target_slug") or ""),
            attach_mode=str(p.get("attach_mode") or "auto"),
            payload=p.get("payload") if isinstance(p.get("payload"), dict) else {})

    def _handle_ingest(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_submit(p)
        return self.svc.ingest(
            items=p.get("items") or [], source=str(p.get("source") or "crawler"),
            author=str(p.get("author") or ""), default_category=str(p.get("category") or "general"),
            default_tags=p.get("tags") or "")

    def _handle_submissions(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.list_submissions(str(p.get("status") or "pending"), limit=int(p.get("limit") or 100))

    def _handle_submission(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return {"submission": self.svc.get_submission(int(p.get("id") or 0))}

    def _handle_review(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_admin(p)
        return self.svc.review(int(p.get("id") or 0), str(p.get("action") or ""),
                               reviewer=str(p.get("reviewer") or "lingofuse-reviewer"),
                               note=str(p.get("note") or ""))

    def _handle_history(self, p: Dict[str, Any]) -> Dict[str, Any]:
        slug = str(p.get("slug") or p.get("title") or "")
        return {"slug": slug, "history": self.svc.history(slug)}

    def _handle_diff(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.diff(str(p.get("slug") or p.get("title") or ""),
                             p.get("from_rev"), p.get("to_rev"))

    def _handle_stats(self, _p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.stats()

    def _handle_recent(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return {"activities": self.svc.recent(limit=int(p.get("limit") or 30), kind=str(p.get("kind") or ""))}

    def _handle_demo(self, p: Dict[str, Any]) -> Dict[str, Any]:
        action = str(p.get("action") or "status").strip().lower()
        if action in ("status", "info", ""):
            return self.svc.demo_status()
        self._require_admin(p)
        if action in ("load", "append", "add", "join"):
            return self.svc.load_demo(reset=False, actor=str(p.get("actor") or "lingofuse-demo"))
        if action in ("reset", "use", "replace"):
            return self.svc.load_demo(reset=True, actor=str(p.get("actor") or "lingofuse-demo"))
        raise proto.ProtocolError(proto.E_INVALID_ARGUMENT,
                                  "action must be status, load (append) or reset (use demo data)")

    def _handle_rag_status(self, p: Dict[str, Any]) -> Dict[str, Any]:
        probe = p.get("probe", True)
        if isinstance(probe, str):
            probe = probe.strip().lower() not in ("", "0", "false", "off", "no")
        return self.svc.rag_status(probe=bool(probe), force=bool(p.get("force")))

    def _handle_rag_sync(self, p: Dict[str, Any]) -> Dict[str, Any]:
        self._require_admin(p)
        return self.svc.rag_sync(
            slug=str(p.get("slug") or ""),
            full=bool(p.get("full")),
            category=str(p.get("category") or ""),
            max_pages=int(p.get("max_pages") or 2000),
            actor=str(p.get("actor") or "lingofuse-rag"),
        )

    def _handle_rag_search(self, p: Dict[str, Any]) -> Dict[str, Any]:
        alpha = p.get("alpha")
        hybrid = p.get("hybrid")
        return self.svc.rag_search(
            str(p.get("query") or p.get("q") or ""),
            top_k=int(p.get("top_k") or p.get("limit") or 5),
            alpha=float(alpha) if alpha is not None and str(alpha) != "" else None,
            hybrid=bool(hybrid) if hybrid is not None else None,
        )

    def _handle_rag_ask(self, p: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.rag_ask(
            str(p.get("question") or p.get("query") or ""),
            top_k=int(p.get("top_k") or p.get("limit") or 5),
        )

    def _bind(self, server: Any) -> None:
        routes = (
            (cfgmod.API_INFO, self._handle_info),
            (cfgmod.API_HEALTH, self._handle_health),
            (cfgmod.API_PING, self._handle_ping),
            (cfgmod.API_BYE, self._handle_bye),
            (cfgmod.API_SHUTDOWN, self._handle_shutdown),
            (cfgmod.API_GET, self._handle_get),
            (cfgmod.API_LIST, self._handle_list),
            (cfgmod.API_SEARCH, self._handle_search),
            (cfgmod.API_PUT, self._handle_put),
            (cfgmod.API_DELETE, self._handle_delete),
            (cfgmod.API_SUBMIT, self._handle_submit),
            (cfgmod.API_INGEST, self._handle_ingest),
            (cfgmod.API_SUBMISSIONS, self._handle_submissions),
            (cfgmod.API_SUBMISSION, self._handle_submission),
            (cfgmod.API_REVIEW, self._handle_review),
            (cfgmod.API_HISTORY, self._handle_history),
            (cfgmod.API_DIFF, self._handle_diff),
            (cfgmod.API_STATS, self._handle_stats),
            (cfgmod.API_RECENT, self._handle_recent),
            (cfgmod.API_DEMO, self._handle_demo),
            (cfgmod.API_RAG_STATUS, self._handle_rag_status),
            (cfgmod.API_RAG_SYNC, self._handle_rag_sync),
            (cfgmod.API_RAG_SEARCH, self._handle_rag_search),
            (cfgmod.API_RAG_ASK, self._handle_rag_ask),
        )
        side_input = _accepts_with_input(server.expose)
        if not side_input:
            self.log("[wiki.service] lingofuse expose() has no with_input: caller tracking disabled")
        for api, handler in routes:
            if side_input:
                server.expose(api, with_input=True)(
                    (lambda h, a: (lambda data=None, *, _inp=None: self._invoke(a, h, data, _inp)))(handler, api)
                )
            else:
                server.expose(api)(
                    (lambda h, a: (lambda data=None: self._invoke(a, h, data, None)))(handler, api)
                )
            self.log("[wiki.service] exposed %s" % api)

    # ---------------------------------------------------------------- run
    def start(self) -> None:
        lf_dir = cfgmod.ensure_lingofuse_importable()
        self.log("[wiki.service] lingofuse deploy dir: %s" % lf_dir)
        from lingofuse import Server  # noqa: WPS433

        app_name = self.cfg.get("app") or cfgmod.SERVICE_APP_NAME
        self._server = Server(app_name, cfgmod.SERVICE_DESCRIPTION, debug=False)
        self._bind(self._server)
        self._server.start(self.endpoint)
        self.log("[wiki.service] listening on %s (app=%s)" % (self.endpoint, app_name))

    def stop(self) -> None:
        self._stop_event.set()
        if self._server is not None:
            try:
                self._server.stop(full_cleanup=True)
            except Exception:  # noqa: BLE001
                self.log(traceback.format_exc(limit=2))
            self._server = None
        os._exit(0)