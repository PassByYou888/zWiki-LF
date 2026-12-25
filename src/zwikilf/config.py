# -*- coding: utf-8 -*-
"""Configuration for the zWiki-LF service (App "Wiki", endpoint ipc:wiki)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

SERVICE_APP_NAME = "Wiki"
SERVICE_DESCRIPTION = "zWiki-LF wiki system (web UI + revisions + external submission queue)"
DEFAULT_ENDPOINT = "ipc:wiki"
DEFAULT_VERSION = "0.3.0"
SERVICE_NAME = "zWiki-LF"

API_INFO = "wiki.info"
API_HEALTH = "wiki.health"
API_PING = "wiki.ping"
API_BYE = "wiki.bye"
API_SHUTDOWN = "wiki.shutdown"
API_GET = "wiki.get"
API_LIST = "wiki.list"
API_SEARCH = "wiki.search"
API_PUT = "wiki.put"
API_DELETE = "wiki.delete"
API_SUBMIT = "wiki.submit"
API_INGEST = "wiki.ingest"
API_SUBMISSIONS = "wiki.submissions"
API_SUBMISSION = "wiki.submission"
API_REVIEW = "wiki.review"
API_HISTORY = "wiki.history"
API_DIFF = "wiki.diff"
API_STATS = "wiki.stats"
API_RECENT = "wiki.recent"
API_DEMO = "wiki.demo"
# Z-AgentHub RAG collaboration (optional; Wiki runs standalone when rag.base_url is empty)
API_RAG_STATUS = "wiki.rag_status"
API_RAG_SYNC = "wiki.rag_sync"
API_RAG_SEARCH = "wiki.rag_search"
API_RAG_ASK = "wiki.rag_ask"

ALL_APIS = (
    API_INFO,
    API_HEALTH,
    API_PING,
    API_BYE,
    API_SHUTDOWN,
    API_GET,
    API_LIST,
    API_SEARCH,
    API_PUT,
    API_DELETE,
    API_SUBMIT,
    API_INGEST,
    API_SUBMISSIONS,
    API_SUBMISSION,
    API_REVIEW,
    API_HISTORY,
    API_DIFF,
    API_STATS,
    API_RECENT,
    API_DEMO,
    API_RAG_STATUS,
    API_RAG_SYNC,
    API_RAG_SEARCH,
    API_RAG_ASK,
)

DEFAULT_RAG = {
    # Empty base_url = standalone Wiki (no RAG required). When set, e.g.
    # "http://127.0.0.1:19200", the Wiki can cooperate with Z-AgentHub RAG/Weaver.
    "base_url": "",
    # Z-AgentHub HTTP bearer token (or "env:Z_AGENTHUB_TOKEN"). Operator/admin role
    # is needed for sync/ask; viewer is enough for status/search.
    "token": "",
    "timeout_s": 8,
    # When true, every created/updated Wiki page is best-effort pushed to RAG
    # (never blocks or fails the Wiki save). Off by default.
    "auto_push": False,
    # URL written into the page metadata block sent to RAG (for traceability).
    "wiki_url": "",
    # Default category used when Wiki submits text back to the Wiki queue via RAG.
    "category": "z-agenthub",
}


def find_root() -> str:
    """Repository root = directory that contains this src/ package."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def default_config() -> Dict[str, Any]:
    return {
        "app": SERVICE_APP_NAME,
        "endpoint": DEFAULT_ENDPOINT,
        "version": DEFAULT_VERSION,
        # 0.0.0.0 = listen on all IPv4 interfaces so phones on the same Wi-Fi/LAN can browse it.
        "host": "0.0.0.0",
        "port": 8790,
        "data_dir": "",
        "log_dir": "",
        "web_title": "zWiki-LF",
        "web_subtitle": "Z 系 Wiki 信息系统 · 可编辑 · 可回溯 · 支持 LingoFuse 外部提交流 · 手机可浏览搜索",
        "submit_token": "",
        "admin_token": "",
        "allow_direct_put": True,
        # "" = off, "append" = add demo data when the service starts, "reset" = use demo data only
        "demo_on_start": "",
        # Optional Z-AgentHub RAG collaboration; see DEFAULT_RAG
        "rag": dict(DEFAULT_RAG),
    }


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    cfg = default_config()
    root = find_root()
    cfg["root"] = root
    cand = path or os.environ.get("ZWIKI_LF_CONFIG") or os.path.join(root, "config", "service.json")
    if cand and os.path.isfile(cand):
        with open(cand, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    local = os.path.join(root, "config", "service.local.json")
    if os.path.isfile(local):
        try:
            with open(local, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:  # noqa: BLE001
            pass
    cfg["data_dir"] = cfg.get("data_dir") or os.path.join(root, "data")
    cfg["log_dir"] = cfg.get("log_dir") or os.path.join(root, "logs")
    cfg["db_path"] = os.path.join(cfg["data_dir"], "wiki.db")
    cfg["root"] = root
    return cfg


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in ("1", "true", "yes", "on", "y")


def resolve_token(value: Any) -> str:
    """Allow a plain token or an "env:NAME" reference."""
    text = str(value or "").strip()
    if text.startswith("env:"):
        return os.environ.get(text[4:].strip(), "").strip()
    return text


def rag_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize the optional `rag` section used for Z-AgentHub cooperation."""
    raw = cfg.get("rag") if isinstance(cfg, dict) else None
    section: Dict[str, Any] = raw if isinstance(raw, dict) else {}
    merged = dict(DEFAULT_RAG)
    merged.update(section)
    try:
        timeout = float(merged.get("timeout_s") or DEFAULT_RAG["timeout_s"])
    except (TypeError, ValueError):
        timeout = float(DEFAULT_RAG["timeout_s"])
    timeout = max(0.5, min(60.0, timeout))
    category = str(merged.get("category") or DEFAULT_RAG["category"]).strip() or DEFAULT_RAG["category"]
    return {
        "base_url": str(merged.get("base_url") or "").strip().rstrip("/"),
        "token": resolve_token(merged.get("token")),
        "timeout_s": timeout,
        "auto_push": _as_bool(merged.get("auto_push"), False),
        "wiki_url": str(merged.get("wiki_url") or "").strip().rstrip("/"),
        "category": category,
    }


def ensure_runtime_dirs(cfg: Dict[str, Any]) -> None:
    for key in ("data_dir", "log_dir"):
        p = cfg.get(key)
        if p:
            os.makedirs(p, exist_ok=True)


def lan_ipv4_list() -> list:
    """Best-effort list of this machine's LAN IPv4 addresses (for phone access hints)."""
    import socket

    found = []

    def _add(ip: str) -> None:
        ip = (ip or "").strip()
        if not ip or ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
            return
        if ip not in found:
            found.append(ip)

    # Primary route address (UDP connect does not send any packet).
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            _add(s.getsockname()[0])
        finally:
            s.close()
    except Exception:  # noqa: BLE001
        pass
    try:
        host = socket.gethostname()
        for info in socket.getaddrinfo(host, None, socket.AF_INET):
            _add(info[4][0])
    except Exception:  # noqa: BLE001
        pass
    return found


def lan_urls(cfg: Dict[str, Any]) -> list:
    """URLs a phone/another device can open when the service listens on 0.0.0.0."""
    host = str(cfg.get("host") or "127.0.0.1")
    port = cfg.get("port", 8790)
    if host in ("0.0.0.0", "::", ""):
        return ["http://%s:%s/" % (ip, port) for ip in lan_ipv4_list()]
    return ["http://%s:%s/" % (host, port)]


def ensure_lingofuse_importable() -> str:
    """Put deploy/ on the DLL search path and return the directory used."""
    root = find_root()
    deploy = os.path.join(root, "deploy")
    if os.name == "nt" and os.path.isdir(deploy):
        try:
            os.add_dll_directory(deploy)
        except Exception:  # noqa: BLE001
            pass
        os.environ["PATH"] = deploy + os.pathsep + os.environ.get("PATH", "")
    return deploy