# -*- coding: utf-8 -*-
"""Configuration for the zWiki-LF service (App "Wiki", endpoint ipc:wiki)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

SERVICE_APP_NAME = "Wiki"
SERVICE_DESCRIPTION = "zWiki-LF wiki system (web UI + revisions + external submission queue)"
DEFAULT_ENDPOINT = "ipc:wiki"
DEFAULT_VERSION = "0.10.0"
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

# Native MCP server (Streamable HTTP at POST /mcp + stdio via wiki_mcp.py).
DEFAULT_MCP = {
    # Mount POST /mcp on the Flask HTTP server.
    "http_enabled": True,
    # Token for Authorization: Bearer / X-MCP-Token. Empty = local open mode.
    "token": "",
    "server_name": "zwiki-lf-mcp",
    # When false, write tools return isError=true with FORBIDDEN.
    "allow_writes": True,
    # Request body cap for /mcp (bytes).
    "max_body_bytes": 8 * 1024 * 1024,
}

# Z-AgentHub MCP connection used by the web maintenance console (front-end MCP panel).
DEFAULT_AGENTHUB = {
    # Example: http://127.0.0.1:19200. Empty = front-end MCP panel uses local Wiki MCP only.
    "base_url": "",
    # Z-AgentHub HTTP bearer token (or "env:Z_AGENTHUB_TOKEN").
    "token": "",
    "timeout_s": 8,
}

# Document conversion / one-click import (Word, PDF, PPT, Excel, HTML, ... -> Markdown).
DEFAULT_CONVERT = {
    # Extra Python package paths that contain MarkItDown (env ZWIKI_MARKITDOWN_PATH also works).
    "markitdown_paths": [],
    # Extra server / network-share roots offered as one-click presets in the import center.
    "roots": [],
}

# Media & file library (images, arbitrary videos, documents stored as whole files).
# Storage = SQLite/ZDB2-style metadata + SHA-256 content-addressed blobs under data_dir/library.
DEFAULT_LIBRARY = {
    # Maximum size of a single uploaded/archived file (MB). Applies to video too.
    "max_file_mb": 2048,
    # Maximum number of files in one upload / submit call.
    "max_batch": 100,
    # Streaming copy buffer when writing blobs / serving Range responses (KB).
    "chunk_kb": 1024,
    # When split mode converts documents, max document size handled by the importer (MB).
    "split_max_mb": 64,
}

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
        "web_subtitle_en": "Z-series Wiki information system · Desktop & mobile editing · Revision history · LingoFuse & standard MCP submissions · Z-AgentHub MCP / RAG ready",
        "submit_token": "",
        "admin_token": "",
        "allow_direct_put": True,
        # "" = off, "append" = add demo data when the service starts, "reset" = use demo data only
        "demo_on_start": "",
        # Optional Z-AgentHub RAG collaboration; see DEFAULT_RAG
        "rag": dict(DEFAULT_RAG),
        # Native MCP server (HTTP /mcp + stdio CLI)
        "mcp": dict(DEFAULT_MCP),
        # Z-AgentHub MCP endpoint for the front-end maintenance console
        "agenthub": dict(DEFAULT_AGENTHUB),
        # Document conversion / bulk import settings
        "convert": dict(DEFAULT_CONVERT),
        # Media & file library settings (whole-file archive + split-to-wiki)
        "library": dict(DEFAULT_LIBRARY),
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
    skip_local = os.environ.get("ZWIKI_LF_SKIP_LOCAL", "").strip().lower() in ("1", "true", "yes", "on")
    if (not skip_local) and os.path.isfile(local):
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


def mcp_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize the native MCP server section (``mcp``)."""
    raw = cfg.get("mcp") if isinstance(cfg, dict) else None
    section: Dict[str, Any] = raw if isinstance(raw, dict) else {}
    merged = dict(DEFAULT_MCP)
    merged.update(section)
    try:
        max_body = int(merged.get("max_body_bytes") or DEFAULT_MCP["max_body_bytes"])
    except (TypeError, ValueError):
        max_body = DEFAULT_MCP["max_body_bytes"]
    max_body = max(64 * 1024, min(64 * 1024 * 1024, max_body))
    name = str(merged.get("server_name") or DEFAULT_MCP["server_name"]).strip() or DEFAULT_MCP["server_name"]
    return {
        "http_enabled": _as_bool(merged.get("http_enabled"), True),
        "token": resolve_token(merged.get("token")),
        "server_name": name,
        "allow_writes": _as_bool(merged.get("allow_writes"), True),
        "max_body_bytes": max_body,
    }


def agenthub_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize the Z-AgentHub MCP client section (``agenthub``)."""
    raw = cfg.get("agenthub") if isinstance(cfg, dict) else None
    section: Dict[str, Any] = raw if isinstance(raw, dict) else {}
    merged = dict(DEFAULT_AGENTHUB)
    merged.update(section)
    # Convenience: if only rag.base_url/token is configured, reuse it for Hub MCP.
    if not str(merged.get("base_url") or "").strip():
        rag = cfg.get("rag") if isinstance(cfg, dict) and isinstance(cfg.get("rag"), dict) else {}
        if str(rag.get("base_url") or "").strip():
            merged["base_url"] = rag.get("base_url")
            if not str(merged.get("token") or "").strip():
                merged["token"] = rag.get("token") or ""
    try:
        timeout = float(merged.get("timeout_s") or DEFAULT_AGENTHUB["timeout_s"])
    except (TypeError, ValueError):
        timeout = float(DEFAULT_AGENTHUB["timeout_s"])
    timeout = max(0.5, min(60.0, timeout))
    return {
        "base_url": str(merged.get("base_url") or "").strip().rstrip("/"),
        "token": resolve_token(merged.get("token")),
        "timeout_s": timeout,
    }


def library_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize the ``library`` section (media & file library)."""
    raw = cfg.get("library") if isinstance(cfg, dict) else None
    section: Dict[str, Any] = raw if isinstance(raw, dict) else {}
    merged = dict(DEFAULT_LIBRARY)
    merged.update(section)
    try:
        max_mb = float(merged.get("max_file_mb") or DEFAULT_LIBRARY["max_file_mb"])
    except (TypeError, ValueError):
        max_mb = float(DEFAULT_LIBRARY["max_file_mb"])
    max_mb = max(1.0, min(max_mb, 65536.0))
    try:
        max_batch = int(merged.get("max_batch") or DEFAULT_LIBRARY["max_batch"])
    except (TypeError, ValueError):
        max_batch = int(DEFAULT_LIBRARY["max_batch"])
    max_batch = max(1, min(max_batch, 2000))
    try:
        chunk_kb = int(merged.get("chunk_kb") or DEFAULT_LIBRARY["chunk_kb"])
    except (TypeError, ValueError):
        chunk_kb = int(DEFAULT_LIBRARY["chunk_kb"])
    chunk_kb = max(4, min(chunk_kb, 8192))
    try:
        split_max_mb = float(merged.get("split_max_mb") or DEFAULT_LIBRARY["split_max_mb"])
    except (TypeError, ValueError):
        split_max_mb = float(DEFAULT_LIBRARY["split_max_mb"])
    split_max_mb = max(1.0, min(split_max_mb, 2048.0))
    return {
        "max_file_mb": max_mb,
        "max_file_bytes": int(max_mb * 1024 * 1024),
        "max_batch": max_batch,
        "chunk_bytes": int(chunk_kb * 1024),
        "split_max_mb": split_max_mb,
        "split_max_bytes": int(split_max_mb * 1024 * 1024),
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