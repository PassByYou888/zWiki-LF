# -*- coding: utf-8 -*-
"""Configuration for the zWiki-LF service (App "Wiki", endpoint ipc:wiki)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

SERVICE_APP_NAME = "Wiki"
SERVICE_DESCRIPTION = "zWiki-LF wiki system (web UI + revisions + external submission queue)"
DEFAULT_ENDPOINT = "ipc:wiki"
DEFAULT_VERSION = "0.1.0"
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
)


def find_root() -> str:
    """Repository root = directory that contains this src/ package."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def default_config() -> Dict[str, Any]:
    return {
        "app": SERVICE_APP_NAME,
        "endpoint": DEFAULT_ENDPOINT,
        "version": DEFAULT_VERSION,
        "host": "127.0.0.1",
        "port": 8790,
        "data_dir": "",
        "log_dir": "",
        "web_title": "zWiki-LF",
        "web_subtitle": "Z 系 Wiki 信息系统 · 可编辑 · 可回溯 · 支持 LingoFuse 外部提交流",
        "submit_token": "",
        "admin_token": "",
        "allow_direct_put": True,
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


def ensure_runtime_dirs(cfg: Dict[str, Any]) -> None:
    for key in ("data_dir", "log_dir"):
        p = cfg.get(key)
        if p:
            os.makedirs(p, exist_ok=True)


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