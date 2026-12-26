#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zWiki-LF control center for the Windows installer.

One window manages every bundled piece:

* zWiki-LF server (Flask Web UI + LingoFuse ``ipc:wiki`` + native MCP ``/mcp``)
* local llama.cpp model server and one-click Qwen3-0.6B model download
* bundled Z-AgentHub MCP server (exposes the Wiki MCP tools plus Hub tools)
* bundled Z-AgentHub OpenAI-compatible relay gateway
* the desktop tools: zWiki Studio / Submitter / Review (Lingofuse / LCL)

It also supports headless modes used by the installer and automated tests:
    zwiki_control_center.py --headless --setup [--download-model]
    zwiki_control_center.py --headless --status
    zwiki_control_center.py --headless --stop
    zwiki_control_center.py --headless --start-all
    zwiki_control_center.py --headless --download-model
    zwiki_control_center.py --open-web
    zwiki_control_center.py --open-tool studio|submitter|review
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import queue
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

APP_NAME = "zWiki-LF"
VERSION = "0.6.0"
MODEL_ID = "qwen3-0.6b"
MODEL_FILE = "Qwen3-0.6B-Q8_0.gguf"
MODEL_SIZE = 639446688
MODEL_URLS = [
    "https://www.modelscope.cn/models/Qwen/Qwen3-0.6B-GGUF/resolve/master/Qwen3-0.6B-Q8_0.gguf",
    "https://hf-mirror.com/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf",
]

SERVICE_LABELS = {
    "wiki": "zWiki-LF 服务",
    "hub": "Z-AgentHub MCP",
    "llama": "本地大语言模型",
    "relay": "OpenAI 兼容网关",
}

TOOL_FILES = {
    "studio": ("zWiki Studio.exe", "zwiki_studio.ico", "zWiki Studio（内置编辑器）"),
    "submitter": ("zWiki 提交台.exe", "zwiki_submitter.ico", "zWiki 提交台"),
    "review": ("zWiki 审核台.exe", "zwiki_review.ico", "zWiki 审核台"),
}


def _no_window() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _new_group() -> int:
    return getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _norm_path(value: Any) -> Path:
    """Absolute path that preserves mapped drive letters (do not resolve to UNC)."""
    return Path(os.path.abspath(os.path.expanduser(str(value))))


def resolve_install_root(explicit: str = "") -> Path:
    if explicit:
        return _norm_path(explicit)
    env = os.environ.get("ZWIKI_INSTALL_ROOT", "").strip()
    if env:
        return _norm_path(env)
    if _is_frozen():
        return _norm_path(Path(sys.executable).parent)
    # Running from the source checkout.
    return _norm_path(Path(__file__).parent.parent)


def resolve_user_dir(explicit: str = "", install_root: Optional[Path] = None) -> Path:
    if explicit:
        return _norm_path(explicit)
    env = os.environ.get("ZWIKI_USER_DIR", "").strip()
    if env:
        return _norm_path(env)
    if install_root is not None and (install_root / "portable.flag").is_file():
        return install_root / "userdata"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return _norm_path(Path(base) / "zWiki-LF")


def _safe_write_json(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _merge_defaults(target: dict, defaults: dict):
    for key, value in defaults.items():
        if key not in target:
            target[key] = value
        elif isinstance(value, dict) and isinstance(target.get(key), dict):
            _merge_defaults(target[key], value)


def _port_open(host: str, port: int, timeout: float = 0.45) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _http_json(url: str, headers: Optional[dict] = None, timeout: float = 4.0):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "zWiki-LF-Control/0.6"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(2048).decode("utf-8", "replace")
            try:
                body = json.loads(raw) if raw else {}
            except Exception:
                body = {}
            return int(getattr(resp, "status", 200)), body
    except urllib.error.HTTPError as exc:
        return int(exc.code), {}
    except Exception as exc:  # noqa: BLE001
        return 0, {"error": str(exc)}


def _http_ok(url: str, headers: Optional[dict] = None, timeout: float = 3.0) -> bool:
    code, _ = _http_json(url, headers=headers, timeout=timeout)
    return 200 <= code < 300


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        finally:
            s.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            k32 = ctypes.windll.kernel32
            handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong(0)
                if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == STILL_ACTIVE
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
    except Exception:
        return False


class InstallerEngine:
    """Config generator + process manager shared by the GUI and headless runs."""

    def __init__(self, install_root: Path, user_dir: Path):
        self.install_root = install_root
        self.user_dir = user_dir
        self.app_dir = install_root / "app"
        self.runtime_dir = install_root / "runtime"
        self.python = self.runtime_dir / "python" / "python.exe"
        self.llama_dir = self.runtime_dir / "llama"
        self.hub_dir = self.runtime_dir / "Z-AgentHub"
        self.config_dir = self.user_dir / "config"
        self.install_cfg_path = self.config_dir / "install.json"
        self.service_cfg_path = self.config_dir / "service.json"
        self.hub_cfg_path = self.config_dir / "z_agenthub.json"
        self.data_dir = self.user_dir / "data"
        self.log_dir = self.user_dir / "logs"
        self.models_dir = self.user_dir / "models"
        self.run_dir = self.user_dir / "run"
        self.hub_workspace = self.user_dir / "hub_workspace"
        self._lock = threading.RLock()
        for p in (self.config_dir, self.data_dir, self.log_dir, self.models_dir,
                  self.run_dir, self.hub_workspace, self.user_dir / "downloads"):
            p.mkdir(parents=True, exist_ok=True)
        self.install_cfg = self._load_install_cfg()
        self._write_configs()

    # ------------------------------------------------------------ config
    def _default_install_cfg(self) -> dict:
        return {
            "version": VERSION,
            "host": "0.0.0.0",
            "ports": {"wiki": 8790, "llama": 18081, "hub": 19261, "relay": 19161},
            "tokens": {
                "wiki_mcp": secrets.token_urlsafe(24),
                "hub_admin": secrets.token_urlsafe(24),
                "hub_operator": secrets.token_urlsafe(24),
                "hub_viewer": secrets.token_urlsafe(24),
            },
            "model": {
                "id": MODEL_ID,
                "file": MODEL_FILE,
                "alias": MODEL_ID,
                "expected_size": MODEL_SIZE,
                "urls": list(MODEL_URLS),
            },
            "demo_loaded": False,
            "first_run_completed": False,
        }

    def _load_install_cfg(self) -> dict:
        cfg = self._default_install_cfg()
        if self.install_cfg_path.is_file():
            try:
                loaded = json.loads(self.install_cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    _merge_defaults(loaded, cfg)
                    cfg = loaded
            except Exception:
                pass
        _safe_write_json(self.install_cfg_path, cfg)
        return cfg

    def save_install_cfg(self):
        with self._lock:
            _safe_write_json(self.install_cfg_path, self.install_cfg)

    @property
    def ports(self) -> dict:
        return self.install_cfg["ports"]

    @property
    def tokens(self) -> dict:
        return self.install_cfg["tokens"]

    @property
    def model_path(self) -> Path:
        return self.models_dir / str(self.install_cfg["model"]["file"])

    def model_ready(self) -> bool:
        try:
            return (self.model_path.is_file()
                    and self.model_path.stat().st_size == int(self.install_cfg["model"]["expected_size"]))
        except OSError:
            return False

    def _write_configs(self):
        with self._lock:
            self.ports["wiki"] = int(self.ports.get("wiki") or 8790)
            self.ports["llama"] = int(self.ports.get("llama") or 18081)
            self.ports["hub"] = int(self.ports.get("hub") or 19261)
            self.ports["relay"] = int(self.ports.get("relay") or 19161)
            self._write_service_config()
            self._write_hub_config()
            self.save_install_cfg()

    def _write_service_config(self):
        template = self.app_dir / "config" / "service.json"
        if not template.is_file():
            template = self.install_root / "config" / "service.json"
        base = json.loads(template.read_text(encoding="utf-8")) if template.is_file() else {}
        base.update({
            "version": VERSION,
            "host": str(self.install_cfg.get("host") or "0.0.0.0"),
            "port": int(self.ports["wiki"]),
            "data_dir": str(self.data_dir),
            "log_dir": str(self.log_dir),
            "demo_on_start": "",
            "admin_token": "",
            "submit_token": "",
            "mcp": dict(base.get("mcp") or {}, http_enabled=True,
                        token=self.tokens["wiki_mcp"], allow_writes=True),
            "agenthub": dict(base.get("agenthub") or {},
                             base_url=f"http://127.0.0.1:{int(self.ports['hub'])}",
                             token=self.tokens["hub_admin"], timeout_s=10),
        })
        _safe_write_json(self.service_cfg_path, base)

    def _write_hub_config(self):
        template = self.app_dir / "integrations" / "z-agenthub" / "z_agenthub.zwiki.json"
        if template.is_file():
            cfg = json.loads(template.read_text(encoding="utf-8"))
        else:
            cfg = {"version": 1, "workspace": ".", "agent": {}, "context": {}, "security": {},
                   "orchestration": {}, "deployment": {}, "sources": {}, "gpu": {}, "rag": {}, "llama": {}}
        cfg["workspace"] = str(self.hub_workspace)
        dep = dict(cfg.get("deployment") or {})
        dep.update({
            "host": "127.0.0.1",
            "port": int(self.ports["hub"]),
            "auth": {
                "enabled": True,
                "tokens": [
                    {"token": self.tokens["hub_admin"], "user": "admin", "role": "admin", "tenant": "default"},
                    {"token": self.tokens["hub_operator"], "user": "operator", "role": "operator", "tenant": "default"},
                    {"token": self.tokens["hub_viewer"], "user": "viewer", "role": "viewer", "tenant": "default"},
                ],
            },
            "tenants": {},
        })
        cfg["deployment"] = dep
        agent = dict(cfg.get("agent") or {})
        agent.update({"provider": "local", "model": MODEL_ID, "enable_tools": True})
        cfg["agent"] = agent
        sources = dict(cfg.get("sources") or {})
        sources["builtin"] = {"enabled": True, "allow_write": True, "allow_python": False, "allow_shell": False}
        sources["mcp_servers"] = [{
            "id": "zwiki",
            "language": "python",
            "transport": "http",
            "url": f"http://127.0.0.1:{int(self.ports['wiki'])}/mcp",
            "headers": {"Authorization": "Bearer " + self.tokens["wiki_mcp"]},
            "risk": "write",
            "timeout_s": 30,
            "enabled": True,
        }]
        cfg["sources"] = sources
        llama = dict(cfg.get("llama") or {})
        llama.update({
            "enabled": False,
            "binary": str(self.llama_dir / "llama-server.exe"),
            "model_dirs": [str(self.models_dir)],
            "host": "127.0.0.1",
            "port": int(self.ports["llama"]),
            "default_model": MODEL_ID,
            "models": {
                MODEL_ID: {
                    "model": str(self.model_path),
                    "profile": "cpu-only",
                    "args": {"ctx_size": 8192, "threads": min(8, os.cpu_count() or 4)},
                }
            },
            "log_dir": str(self.log_dir / "llama"),
            "startup_timeout_s": 180,
        })
        cfg["llama"] = llama
        cfg["gpu"] = dict(cfg.get("gpu") or {}, enabled=False)
        cfg["rag"] = dict(cfg.get("rag") or {}, enabled=False)
        _safe_write_json(self.hub_cfg_path, cfg)

    # ------------------------------------------------------------ env / spawn
    def _base_env(self) -> dict:
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        extra = [str(self.app_dir / "deploy"), str(self.python.parent), str(self.llama_dir),
                 str(self.runtime_dir)]
        env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
        return env

    def _pid_file(self, name: str) -> Path:
        return self.run_dir / f"{name}.pid"

    def _meta_file(self, name: str) -> Path:
        return self.run_dir / f"{name}.json"

    def pid_of(self, name: str) -> int:
        try:
            raw = self._pid_file(name).read_text(encoding="utf-8").strip()
            return int(raw.split()[0])
        except Exception:
            return 0

    def _spawn(self, name: str, args: List[str], cwd: Path, log_name: str,
               env: Optional[dict] = None) -> int:
        log_path = self.log_dir / log_name
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_fh = open(log_path, "ab", buffering=0)
        try:
            p = subprocess.Popen(
                args,
                cwd=str(cwd),
                env=env or self._base_env(),
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                creationflags=_no_window() | _new_group(),
                close_fds=True,
            )
        finally:
            log_fh.close()
        self._pid_file(name).write_text(str(p.pid), encoding="utf-8")
        _safe_write_json(self._meta_file(name), {
            "name": name, "pid": p.pid, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "args": args, "cwd": str(cwd), "log": str(log_path),
        })
        return p.pid

    def stop_one(self, name: str) -> bool:
        pid = self.pid_of(name)
        killed = False
        if pid > 0 and _pid_alive(pid):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=_no_window())
            else:
                try:
                    os.kill(pid, 15)
                except OSError:
                    pass
            killed = True
            for _ in range(20):
                if not _pid_alive(pid):
                    break
                time.sleep(0.15)
        for path in (self._pid_file(name), self._meta_file(name)):
            try:
                path.unlink()
            except OSError:
                pass
        return killed

    # ------------------------------------------------------------ health
    def service_url(self, name: str) -> str:
        p = self.ports
        if name == "wiki":
            return f"http://127.0.0.1:{int(p['wiki'])}"
        if name == "llama":
            return f"http://127.0.0.1:{int(p['llama'])}"
        if name == "hub":
            return f"http://127.0.0.1:{int(p['hub'])}"
        return f"http://127.0.0.1:{int(p['relay'])}"

    def healthy(self, name: str) -> bool:
        p = self.ports
        if name == "wiki":
            return _port_open("127.0.0.1", int(p["wiki"])) and _http_ok(
                f"http://127.0.0.1:{int(p['wiki'])}/api/health", timeout=1.5)
        if name == "llama":
            return _port_open("127.0.0.1", int(p["llama"])) and _http_ok(
                f"http://127.0.0.1:{int(p['llama'])}/health", timeout=1.5)
        if name == "hub":
            return _port_open("127.0.0.1", int(p["hub"])) and _http_ok(
                f"http://127.0.0.1:{int(p['hub'])}/healthz", timeout=1.5)
        return _port_open("127.0.0.1", int(p["relay"])) and _http_ok(
            f"http://127.0.0.1:{int(p['relay'])}/health", timeout=1.5)

    def wait_healthy(self, name: str, timeout: float, log_cb: Callable[[str], None]):
        deadline = time.time() + timeout
        last_note = 0.0
        while time.time() < deadline:
            if self.healthy(name):
                return True
            if time.time() - last_note >= 5:
                last_note = time.time()
                log_cb(f"等待 {SERVICE_LABELS.get(name, name)} 就绪 …")
            time.sleep(0.35)
        return False

    def _log_tail(self, log_name: str, lines: int = 12) -> str:
        path = self.log_dir / log_name
        try:
            data = path.read_text(encoding="utf-8", errors="replace").splitlines()
            return "\n".join(data[-lines:])
        except Exception:
            return ""

    def _docker_placeholder(self):  # pragma: no cover - keeps older doc tools happy
        return None

    # ------------------------------------------------------------ lifecycle
    def start_one(self, name: str, log_cb: Callable[[str], None], allow_demo: bool = False) -> bool:
        if self.healthy(name):
            log_cb(f"{SERVICE_LABELS[name]} 已在运行")
            return True
        # A stale pid may exist without being healthy; clean it up.
        if self.pid_of(name):
            self.stop_one(name)
        self._write_configs()
        env = self._base_env()
        p = self.ports
        if name == "wiki":
            args = [str(self.python), "-X", "utf8", str(self.app_dir / "wiki_lf_service.py"),
                    "--config", str(self.service_cfg_path)]
            if allow_demo and not self.install_cfg.get("demo_loaded"):
                args.append("--demo")
            env["PYTHONPATH"] = os.pathsep.join([str(self.app_dir / "src"), str(self.app_dir)])
            env["ZWIKI_LF_SKIP_LOCAL"] = "1"
            pid = self._spawn("wiki", args, self.app_dir, "wiki_service.log", env=env)
            log_cb(f"启动 zWiki-LF 服务 (pid {pid})，Web 端口 {p['wiki']} …")
            if not self.wait_healthy("wiki", 60, log_cb):
                tail = self._log_tail("wiki_service.log")
                raise RuntimeError("zWiki-LF 服务启动失败。\n" + tail)
            if allow_demo and not self.install_cfg.get("demo_loaded"):
                self.install_cfg["demo_loaded"] = True
                self.save_install_cfg()
            return True

        if name == "hub":
            args = [str(self.python), "-X", "utf8", str(self.hub_dir / "src" / "hub_server.py"),
                    "--config", str(self.hub_cfg_path), "--quiet"]
            env["PYTHONPATH"] = str(self.hub_dir / "src")
            pid = self._spawn("hub", args, self.hub_dir, "agenthub.log", env=env)
            log_cb(f"启动 Z-AgentHub MCP (pid {pid})，端口 {p['hub']} …")
            if not self.wait_healthy("hub", 45, log_cb):
                tail = self._log_tail("agenthub.log")
                raise RuntimeError("Z-AgentHub 启动失败。\n" + tail)
            return True

        if name == "llama":
            if not self.model_ready():
                log_cb("模型尚未下载，跳过本地大语言模型启动")
                return False
            args = [str(self.llama_dir / "llama-server.exe"),
                    "-m", str(self.model_path),
                    "--host", "127.0.0.1", "--port", str(int(p["llama"])),
                    "-c", "8192", "--alias", MODEL_ID, "--jinja", "-np", "1"]
            pid = self._spawn("llama", args, self.llama_dir, "llama_server.log", env=env)
            log_cb(f"加载本地模型 {MODEL_FILE} (pid {pid})，端口 {p['llama']} …")
            if not self.wait_healthy("llama", 180, log_cb):
                tail = self._log_tail("llama_server.log")
                raise RuntimeError("本地模型服务启动失败。\n" + tail)
            return True

        if name == "relay":
            if not self.healthy("llama"):
                log_cb("本地模型服务未就绪，跳过 OpenAI 兼容网关启动")
                return False
            args = [str(self.python), "-X", "utf8", str(self.hub_dir / "src" / "relay_server.py"),
                    "--hub-config", str(self.hub_cfg_path),
                    "--providers", "local", "--default-provider", "local",
                    "--backend-url", f"http://127.0.0.1:{int(p['llama'])}/v1",
                    "--model", MODEL_ID,
                    "--host", "127.0.0.1", "--port", str(int(p["relay"])),
                    "--mcp", "off"]
            env["PYTHONPATH"] = str(self.hub_dir / "src")
            pid = self._spawn("relay", args, self.hub_dir, "relay.log", env=env)
            log_cb(f"启动 OpenAI 兼容网关 (pid {pid})，端口 {p['relay']} …")
            if not self.wait_healthy("relay", 45, log_cb):
                tail = self._log_tail("relay.log")
                raise RuntimeError("OpenAI 兼容网关启动失败。\n" + tail)
            return True

        raise ValueError(f"unknown service: {name}")

    def start_all(self, log_cb: Callable[[str], None] = print) -> dict:
        result: Dict[str, Any] = {"ok": False, "services": {}, "errors": {}}
        allow_demo = not str(self.install_cfg.get("demo_mode") or "").lower() in ("off", "false", "0")
        try:
            result["services"]["wiki"] = self.start_one("wiki", log_cb, allow_demo=allow_demo)
            result["services"]["hub"] = self.start_one("hub", log_cb)
        except Exception as exc:  # noqa: BLE001
            result["errors"]["core"] = str(exc)
            log_cb("错误：" + str(exc))
            result["status"] = self.status()
            return result
        if self.model_ready():
            for name in ("llama", "relay"):
                try:
                    result["services"][name] = self.start_one(name, log_cb)
                except Exception as exc:  # noqa: BLE001
                    result["errors"][name] = str(exc)
                    log_cb("错误：" + str(exc))
        else:
            result["services"]["llama"] = False
            result["services"]["relay"] = False
            log_cb("模型尚未下载：Wiki 与 Z-AgentHub 已启动；下载模型后可启动本地大模型与 OpenAI 网关")
        result["ok"] = bool(result["services"].get("wiki") and result["services"].get("hub"))
        if result["ok"] and not self.install_cfg.get("first_run_completed"):
            self.install_cfg["first_run_completed"] = True
            self.save_install_cfg()
        result["status"] = self.status()
        return result

    def stop_all(self, log_cb: Callable[[str], None] = print) -> dict:
        stopped = {}
        for name in ("relay", "hub", "llama", "wiki"):
            was = self.stop_one(name)
            stopped[name] = was
            if was:
                log_cb(f"已停止 {SERVICE_LABELS[name]}")
        time.sleep(0.3)
        return {"ok": True, "stopped": stopped, "status": self.status()}

    def status(self) -> dict:
        self._load_install_cfg_into_memory()
        p = self.ports
        services = {}
        for name in ("wiki", "hub", "llama", "relay"):
            services[name] = {
                "ok": self.healthy(name),
                "pid": self.pid_of(name),
                "url": self.service_url(name),
            }
        return {
            "version": VERSION,
            "install_root": str(self.install_root),
            "user_dir": str(self.user_dir),
            "ports": dict(p),
            "model": {
                "ok": self.model_ready(),
                "id": MODEL_ID,
                "path": str(self.model_path),
                "size": self.model_path.stat().st_size if self.model_path.is_file() else 0,
                "expected_size": int(self.install_cfg["model"]["expected_size"]),
            },
            "services": services,
            "endpoints": {
                "wiki_web": f"http://127.0.0.1:{int(p['wiki'])}/",
                "wiki_editor": f"http://127.0.0.1:{int(p['wiki'])}/new",
                "wiki_mcp": f"http://127.0.0.1:{int(p['wiki'])}/mcp",
                "hub_web": f"http://127.0.0.1:{int(p['hub'])}/",
                "hub_mcp": f"http://127.0.0.1:{int(p['hub'])}/mcp",
                "relay_openai": f"http://127.0.0.1:{int(p['relay'])}/v1",
                "llama": f"http://127.0.0.1:{int(p['llama'])}/v1",
                "phone": f"http://{lan_ip()}:{int(p['wiki'])}/",
            },
            "tokens": dict(self.tokens),
            "logs_dir": str(self.log_dir),
            "data_dir": str(self.data_dir),
        }

    def _load_install_cfg_into_memory(self):
        try:
            if self.install_cfg_path.is_file():
                loaded = json.loads(self.install_cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    _merge_defaults(loaded, self._default_install_cfg())
                    self.install_cfg = loaded
        except Exception:
            pass

    # ------------------------------------------------------------ downloader
    def downloader_script(self) -> Path:
        for cand in (self.runtime_dir / "zwiki_model_dl.py", self.install_root / "installer" / "zwiki_model_dl.py"):
            if cand.is_file():
                return cand
        return self.runtime_dir / "zwiki_model_dl.py"

    def _ca_file(self) -> str:
        for cand in (self.python.parent / "Lib" / "site-packages" / "pip" / "_vendor" / "certifi" / "cacert.pem",
                     self.python.parent / "Lib" / "site-packages" / "certifi" / "cacert.pem"):
            if cand.is_file():
                return str(cand)
        return ""

    def download_model(self, progress_cb: Callable[[dict], None] | None = None,
                       log_cb: Callable[[str], None] = print) -> bool:
        if self.model_ready():
            log_cb("模型已下载并通过大小校验")
            if progress_cb:
                progress_cb({"event": "done", "path": str(self.model_path),
                             "size": int(self.install_cfg["model"]["expected_size"]), "cached": True})
            return True
        script = self.downloader_script()
        if not script.is_file():
            log_cb(f"找不到下载脚本：{script}")
            return False
        args = [str(self.python), "-X", "utf8", str(script),
                "--out", str(self.models_dir),
                "--name", str(self.install_cfg["model"]["file"]),
                "--expected-size", str(int(self.install_cfg["model"]["expected_size"])),
                "--json-lines"]
        ca = self._ca_file()
        if ca:
            args += ["--ca-file", ca]
        for url in self.install_cfg["model"].get("urls") or MODEL_URLS:
            args += ["--url", url]
        log_cb("开始下载模型 " + str(self.install_cfg["model"]["file"]) +
               "（约 610 MB，ModelScope 优先，HF 镜像兜底）…")
        proc = subprocess.Popen(args, cwd=str(self.user_dir), env=self._base_env(),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", creationflags=_no_window())
        ok = False
        last_error = ""
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                evt = json.loads(line)
            except Exception:
                log_cb(line)
                continue
            kind = evt.get("event")
            if kind == "progress":
                if progress_cb:
                    progress_cb(evt)
            elif kind == "retry":
                last_error = str(evt.get("reason") or "mirror failed")
                log_cb("当前下载源失败，切换下一个源：" + last_error)
            elif kind == "done":
                ok = True
                log_cb("模型下载完成：" + str(evt.get("path")))
                if progress_cb:
                    progress_cb(evt)
            elif kind == "error":
                last_error = str(evt.get("error") or "download failed")
                log_cb("模型下载失败：" + last_error)
                if progress_cb:
                    progress_cb(evt)
        code = proc.wait()
        stderr = (proc.stderr.read() if proc.stderr else "").strip()
        if code != 0:
            ok = False
            if stderr:
                log_cb("下载器错误：" + stderr.splitlines()[-1])
        if not ok and not last_error:
            last_error = "download failed"
        return ok and self.model_ready()

    # ------------------------------------------------------------ launch helpers
    def open_tool(self, key: str) -> bool:
        if key not in TOOL_FILES:
            return False
        exe_name, _, _ = TOOL_FILES[key]
        exe = self.install_root / exe_name
        if not exe.is_file():
            return False
        env = self._base_env()
        subprocess.Popen([str(exe)], cwd=str(self.install_root), env=env,
                         creationflags=_new_group(), close_fds=True)
        return True

    def open_web(self):
        webbrowser.open(f"http://127.0.0.1:{int(self.ports['wiki'])}/")


def compute_mcp_config(st: dict) -> str:
    tokens = st.get("tokens") or {}
    endpoints = st.get("endpoints") or {}
    hub_url = endpoints.get("hub_mcp")
    wiki_url = endpoints.get("wiki_mcp")
    data = {
        "mcpServers": {
            "zWiki-LF-Hub": {
                "type": "http",
                "url": hub_url,
                "headers": {"Authorization": "Bearer " + tokens.get("hub_admin", "")},
            },
            "zWiki-LF-Direct": {
                "type": "http",
                "url": wiki_url,
                "headers": {"Authorization": "Bearer " + tokens.get("wiki_mcp", "")},
            },
        }
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


# ====================================================================== GUI
def run_gui(engine: InstallerEngine, first_run: bool = False):
    import tkinter as tk
    from tkinter import messagebox, ttk
    ui = SimpleNamespace()

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    icons_dir = engine.install_root / "assets" / "icons"
    if not icons_dir.is_dir():
        icons_dir = engine.install_root / "installer" / "icons"

    BG = "#f1f5f9"
    CARD = "#ffffff"
    BORDER = "#dbe3ef"
    NAVY = "#0f172a"
    MUTED = "#64748b"
    PRIMARY = "#2563eb"
    GREEN = "#16a34a"
    AMBER = "#d97706"
    RED = "#dc2626"

    root = tk.Tk()
    root.title(f"zWiki-LF 控制中心  v{VERSION}")
    root.geometry("1220x900")
    root.minsize(1080, 760)
    root.configure(bg=BG)
    try:
        root.iconbitmap(default=str(icons_dir / "zwiki_control.ico"))
    except Exception:
        pass

    images: Dict[str, Any] = {}

    def load_icon(name: str, subsample: int = 4):
        key = f"{name}:{subsample}"
        if key in images:
            return images[key]
        try:
            img = tk.PhotoImage(file=str(icons_dir / f"{name}.png"))
            if subsample > 1:
                img = img.subsample(subsample, subsample)
            images[key] = img
            return img
        except Exception:
            return None

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("TProgressbar", troughcolor="#e2e8f0", background=PRIMARY, thickness=10)

    # ---------------- header
    header = tk.Frame(root, bg="#1d4ed8", height=86)
    header.pack(fill="x")
    header.pack_propagate(False)
    brand_icon = load_icon("zwiki_control", 4)
    if brand_icon:
        tk.Label(header, image=brand_icon, bg="#1d4ed8").pack(side="left", padx=(22, 10), pady=10)
    head_text = tk.Frame(header, bg="#1d4ed8")
    head_text.pack(side="left", fill="y", pady=11)
    tk.Label(head_text, text="zWiki-LF 控制中心", font=("Microsoft YaHei UI", 19, "bold"),
             fg="#ffffff", bg="#1d4ed8").pack(anchor="w")
    tk.Label(head_text, text=f"Wiki 信息系统 · 一键服务器 / 桌面内置编辑器 / Web UI 编辑 / MCP 外部智能体 · v{VERSION}",
             font=("Microsoft YaHei UI", 9), fg="#dbeafe", bg="#1d4ed8").pack(anchor="w", pady=(2, 0))
    ui.pill_var = tk.StringVar(value="● 正在检查服务状态")
    pill = tk.Label(header, textvariable=ui.pill_var, font=("Microsoft YaHei UI", 10, "bold"),
                    fg="#ffffff", bg="#1e40af", padx=14, pady=7)
    pill.pack(side="right", padx=22)

    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True, padx=16, pady=(12, 8))

    # ---------------- service status cards
    cards_row = tk.Frame(body, bg=BG)
    cards_row.pack(fill="x")
    cards: Dict[str, Dict[str, Any]] = {}
    service_meta = [
        ("wiki", "zWiki-LF 服务", "Web UI · LingoFuse · MCP", PRIMARY),
        ("llama", "本地大语言模型", "llama.cpp · Qwen3-0.6B", "#f43f5e"),
        ("hub", "Z-AgentHub MCP", "外部 AI 智能体入口", "#16a34a"),
        ("relay", "OpenAI 兼容网关", "本地对话 + Wiki 工具", "#7c3aed"),
    ]
    for idx, (key, title, sub, color) in enumerate(service_meta):
        card = tk.Frame(cards_row, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 10, 0))
        cards_row.grid_columnconfigure(idx, weight=1, uniform="cards")
        top = tk.Frame(card, bg=CARD)
        top.pack(fill="x", padx=14, pady=(12, 2))
        dot = tk.Label(top, text="●", font=("Segoe UI", 13), fg="#94a3b8", bg=CARD)
        dot.pack(side="left")
        tk.Label(top, text=title, font=("Microsoft YaHei UI", 10, "bold"), fg=NAVY, bg=CARD).pack(side="left", padx=(6, 0))
        status_lbl = tk.Label(card, text="检查中…", font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD, anchor="w")
        status_lbl.pack(fill="x", padx=14, pady=(0, 2))
        tk.Label(card, text=sub, font=("Microsoft YaHei UI", 8), fg=MUTED, bg=CARD, anchor="w").pack(fill="x", padx=14, pady=(0, 12))
        cards[key] = {"dot": dot, "status": status_lbl, "color": color}

    # ---------------- action bar
    bar = tk.Frame(body, bg=BG)
    bar.pack(fill="x", pady=(8, 8))
    ui.status_var = tk.StringVar(value="点击「一键启动全部服务」；首次运行会自动下载模型后启动全部组件。")

    def flat_btn(parent, text, command, bg, fg="#ffffff", **kw):
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=bg,
                         activeforeground=fg, relief="flat", bd=0, padx=16, pady=8,
                         font=("Microsoft YaHei UI", 10, "bold"), cursor="hand2", **kw)

    ui.btn_start = flat_btn(bar, "▶  一键启动全部服务", lambda: None, PRIMARY)
    ui.btn_start.pack(side="left")
    ui.btn_stop = flat_btn(bar, "■  停止全部服务", lambda: None, "#475569")
    ui.btn_stop.pack(side="left", padx=(10, 0))
    flat_btn(bar, "刷新状态", lambda: None, "#e2e8f0", fg=NAVY).pack(side="left", padx=(10, 0))
    flat_btn(bar, "打开数据目录", lambda: open_path(engine.user_dir), "#e2e8f0", fg=NAVY).pack(side="left", padx=(10, 0))
    flat_btn(bar, "打开日志目录", lambda: open_path(engine.log_dir), "#e2e8f0", fg=NAVY).pack(side="left", padx=(10, 0))

    # ---------------- main columns
    cols = tk.Frame(body, bg=BG)
    cols.pack(fill="both", expand=True)
    cols.grid_columnconfigure(0, weight=0, minsize=365)
    cols.grid_columnconfigure(1, weight=1)
    cols.grid_rowconfigure(0, weight=1)

    left = tk.Frame(cols, bg=BG)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
    right = tk.Frame(cols, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    right.grid(row=0, column=1, sticky="nsew")

    # model card
    model_card = tk.Frame(left, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    model_card.pack(fill="x")
    tk.Label(model_card, text="本地大语言模型", font=("Microsoft YaHei UI", 11, "bold"), fg=NAVY, bg=CARD).pack(anchor="w", padx=16, pady=(14, 2))
    tk.Label(model_card, text="Qwen3-0.6B · Q8_0 · 约 610 MB · 下载后即可本地对话与驱动外部智能体",
             font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD, wraplength=320, justify="left").pack(anchor="w", padx=16)
    ui.model_var = tk.StringVar(value="检查模型文件…")
    tk.Label(model_card, textvariable=ui.model_var, font=("Microsoft YaHei UI", 9, "bold"), fg=NAVY, bg=CARD, anchor="w").pack(fill="x", padx=16, pady=(10, 4))
    ui.model_bar = ttk.Progressbar(model_card, style="TProgressbar", maximum=100, mode="determinate")
    ui.model_bar.pack(fill="x", padx=16, pady=(0, 4))
    ui.model_detail = tk.StringVar(value="")
    tk.Label(model_card, textvariable=ui.model_detail, font=("Microsoft YaHei UI", 8), fg=MUTED, bg=CARD, anchor="w").pack(fill="x", padx=16)
    model_btns = tk.Frame(model_card, bg=CARD)
    model_btns.pack(fill="x", padx=16, pady=(8, 14))
    dl_icon = load_icon("zwiki_llama", 8)
    ui.btn_download = tk.Button(model_btns, text="下载 / 校验模型", image=dl_icon, compound="left",
                                  command=lambda: None, bg="#eff6ff", fg=PRIMARY,
                                  activebackground="#dbeafe", activeforeground=PRIMARY, relief="flat",
                                  bd=0, padx=12, pady=7, font=("Microsoft YaHei UI", 9, "bold"), cursor="hand2")
    ui.btn_download.pack(side="left")
    tk.Label(model_btns, text="支持断点续传与双源兜底", font=("Microsoft YaHei UI", 8), fg=MUTED, bg=CARD).pack(side="left", padx=(10, 0))

    # log card
    log_card = tk.Frame(left, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
    log_card.pack(fill="both", expand=True, pady=(10, 0))
    tk.Label(log_card, text="控制中心日志", font=("Microsoft YaHei UI", 11, "bold"), fg=NAVY, bg=CARD).pack(anchor="w", padx=16, pady=(14, 6))
    log_wrap = tk.Frame(log_card, bg=CARD)
    log_wrap.pack(fill="both", expand=True, padx=14, pady=(0, 12))
    ui.log_text = tk.Text(log_wrap, height=12, width=34, wrap="word", bg="#f8fafc", fg="#334155",
                            relief="flat", font=("Consolas", 9), padx=10, pady=8,
                            highlightbackground=BORDER, highlightthickness=1)
    ui.log_text.pack(side="left", fill="both", expand=True)
    log_sb = ttk.Scrollbar(log_wrap, command=ui.log_text.yview)
    log_sb.pack(side="right", fill="y")
    ui.log_text.configure(yscrollcommand=log_sb.set, state="disabled")

    # ---------------- right usage panel
    tk.Label(right, text="三种使用方式", font=("Microsoft YaHei UI", 13, "bold"), fg=NAVY, bg=CARD).pack(anchor="w", padx=20, pady=(10, 2))
    tk.Label(right, text="服务与工具共享同一个 Wiki 数据库和 LingoFuse / MCP 接口；可一起运行，也可分别启动。",
             font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD, wraplength=720, justify="left").pack(anchor="w", padx=20)

    def section(title: str, desc: str):
        box = tk.Frame(right, bg="#f8fafc", highlightbackground=BORDER, highlightthickness=1)
        box.pack(fill="x", padx=18, pady=(7, 0))
        tk.Label(box, text=title, font=("Microsoft YaHei UI", 10, "bold"), fg=NAVY, bg="#f8fafc").pack(anchor="w", padx=14, pady=(7, 1))
        tk.Label(box, text=desc, font=("Microsoft YaHei UI", 9), fg=MUTED, bg="#f8fafc",
                 wraplength=710, justify="left").pack(anchor="w", padx=14)
        row = tk.Frame(box, bg="#f8fafc")
        row.pack(anchor="w", padx=14, pady=(6, 7))
        return row

    def tool_btn(row, icon_name, text, command):
        icon = load_icon(icon_name, 8)
        b = tk.Button(row, text=text, image=icon, compound="left", command=command,
                      bg="#ffffff", fg=NAVY, activebackground="#eff6ff", activeforeground=PRIMARY,
                      relief="flat", bd=0, highlightbackground=BORDER, highlightthickness=1,
                      padx=10, pady=7, font=("Microsoft YaHei UI", 9, "bold"), cursor="hand2")
        b.pack(side="left", padx=(0, 8))
        return b

    row1 = section("① 图形界面 + 内置编辑器",
                   "启动桌面端 zWiki Studio 直接浏览、编辑 Markdown 并保存修订；提交台与审核台组成完整的离线创作流程。")
    tool_btn(row1, "zwiki_studio", "打开 Studio 编辑器", lambda: on_open_tool("studio"))
    tool_btn(row1, "zwiki_submitter", "提交台", lambda: on_open_tool("submitter"))
    tool_btn(row1, "zwiki_review", "审核台", lambda: on_open_tool("review"))

    row2 = section("② Web UI 编辑工具（桌面 & 手机）",
                   "浏览器打开即可搜索、新建、编辑、实时预览、草稿恢复与冲突保护；手机连同一 Wi-Fi 使用下方地址。")
    ui.phone_var = tk.StringVar(value="手机地址：启动服务后显示")
    tk.Label(right, textvariable=ui.phone_var, font=("Microsoft YaHei UI", 8), fg=MUTED, bg=CARD).pack(anchor="w", padx=34, pady=(2, 0))
    # buttons will be repacked inside row2 after the phone label area
    tool_btn(row2, "zwiki_web", "打开 Wiki 首页", lambda: on_open_web())
    tool_btn(row2, "zwiki_control", "在线新建页面", lambda: webbrowser.open(
        f"http://127.0.0.1:{int(engine.ports['wiki'])}/new"))
    tool_btn(row2, "zwiki_server", "维护台 /console", lambda: webbrowser.open(
        f"http://127.0.0.1:{int(engine.ports['wiki'])}/console"))
    tool_btn(row2, "zwiki_mcp", "复制手机地址", lambda: on_copy_phone())

    row3 = section("③ 外部 AI 智能体（Z-AgentHub MCP）",
                   "外部智能体连接 Z-AgentHub 的 /mcp，即可调用 21 个 Wiki MCP 工具；OpenAI 兼容网关让普通聊天客户端直接使用本地模型 + Wiki 工具。")
    ui.hub_line = tk.StringVar(value="Z-AgentHub MCP：等待配置")
    ui.relay_line = tk.StringVar(value="OpenAI 兼容网关：等待配置")
    ui.model_line = tk.StringVar(value="本地模型：qwen3-0.6b")
    for var in (ui.hub_line, ui.relay_line, ui.model_line):
        tk.Label(right, textvariable=var, font=("Consolas", 9), fg="#334155", bg=CARD, anchor="w").pack(fill="x", padx=34, pady=(1, 0))
    row3b = tk.Frame(right, bg=CARD)
    row3b.pack(anchor="w", padx=34, pady=(8, 0))
    tool_btn(row3b, "zwiki_mcp", "复制 MCP 配置 JSON", lambda: on_copy_mcp())
    tool_btn(row3b, "zwiki_agenthub", "打开 Z-AgentHub 控制台", lambda: webbrowser.open(
        f"http://127.0.0.1:{int(engine.ports['hub'])}/"))
    tool_btn(row3b, "zwiki_llama", "复制模型调用示例", lambda: on_copy_api())

    note = tk.Label(right, text="提示：首次运行会自动下载模型；下载完成后自动启动全部服务并打开 Wiki。关闭本窗口不会停止后台服务。",
                    font=("Microsoft YaHei UI", 8), fg="#64748b", bg=CARD, wraplength=720, justify="left")
    note.pack(anchor="w", padx=20, pady=(6, 1))
    footer = tk.Frame(right, bg=CARD)
    footer.pack(fill="x", padx=20, pady=(2, 8))
    tk.Label(footer, textvariable=ui.status_var, font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD,
             wraplength=560, justify="left").pack(side="left")
    tk.Button(footer, text="停止全部并退出", command=lambda: on_stop_exit(), bg="#fee2e2", fg=RED,
              activebackground="#fecaca", activeforeground=RED, relief="flat", bd=0,
              padx=12, pady=7, font=("Microsoft YaHei UI", 9, "bold"), cursor="hand2").pack(side="right")

    # ---------------- state & behavior
    ui.events: "queue.Queue[tuple]" = queue.Queue()
    ui._refreshing = False
    ui._starting = False
    ui._downloading = False
    ui._closing = False

    def log(msg: str):
        ts = time.strftime("%H:%M:%S")
        ui.events.put(("log", f"[{ts}] {msg}"))

    def append_log(line: str):
        ui.log_text.configure(state="normal")
        ui.log_text.insert("end", line + "\n")
        ui.log_text.see("end")
        ui.log_text.configure(state="disabled")

    def yview(*args):
        ui.log_text.yview(*args)

    # bind scrollbar properly
    log_sb.configure(command=yview)

    def update_status_view(st: dict):
        for key, data in cards.items():
            ok = bool(st["services"][key]["ok"])
            data["dot"].configure(fg=GREEN if ok else "#94a3b8")
            data["status"].configure(text="运行中" if ok else "未运行",
                                     fg=GREEN if ok else MUTED)
        model = st["model"]
        if model["ok"]:
            ui.model_var.set("✓ 模型已就绪（大小校验通过）")
            ui.model_detail.set(f"{Path(model['path']).name} · {model['size'] / (1024 * 1024):.1f} MB")
            ui.model_bar["value"] = 100
        else:
            if not ui._downloading:
                ui.model_var.set("模型尚未下载" if model["size"] == 0 else "模型文件不完整，需要重新下载")
                ui.model_detail.set(f"目标：{Path(model['path']).name}（约 610 MB）")
                ui.model_bar["value"] = 0 if model["size"] == 0 else min(99, 100 * model["size"] / max(1, model["expected_size"]))
        ep = st["endpoints"]
        ui.phone_var.set("手机访问（同一 Wi-Fi）：" + ep["phone"])
        ui.hub_line.set("Z-AgentHub MCP：" + ep["hub_mcp"] + "   （Bearer Token 可用「复制 MCP 配置」获取）")
        ui.relay_line.set("OpenAI 兼容网关：" + ep["relay_openai"] + "   ·   模型 " + MODEL_ID)
        ui.model_line.set("本地 llama：http://127.0.0.1:%d/v1   ·   别名 %s" % (int(st["ports"]["llama"]), MODEL_ID))
        running = sum(1 for v in st["services"].values() if v["ok"])
        ui.pill_var.set(f"● {running}/4 服务运行中" if running else "● 服务未启动")
        ui._last_status = st

    ui._last_status = engine.status()
    update_status_view(ui._last_status)

    def poll_events():
        try:
            while True:
                kind, payload = ui.events.get_nowait()
                if kind == "log":
                    append_log(payload)
                elif kind == "status":
                    update_status_view(payload)
                elif kind == "progress":
                    pct = float(payload.get("pct") or 0)
                    total = int(payload.get("total") or MODEL_SIZE)
                    done = int(payload.get("downloaded") or 0)
                    speed = float(payload.get("speed_bps") or 0)
                    ui.model_bar["value"] = max(0, min(100, pct))
                    ui.model_var.set(f"正在下载模型… {pct:.1f}%")
                    ui.model_detail.set(f"{done / 1048576:.1f} / {total / 1048576:.1f} MB · {speed / 1048576:.2f} MB/s")
                elif kind == "download_done":
                    ok, msg = payload
                    ui._downloading = False
                    ui.btn_download.configure(state="normal", text="下载 / 校验模型")
                    if ok:
                        append_log("✓ " + msg)
                        ui.status_var.set("模型下载完成，正在启动全部服务…")
                        root.after(200, lambda: start_all_bg(open_browser=True))
                    else:
                        append_log("✗ " + msg)
                        ui.status_var.set("模型下载失败，请检查网络后重试；Wiki 服务仍可单独启动。")
                        update_status_view(engine.status())
                elif kind == "start_done":
                    summary = payload
                    ui._starting = False
                    ui.btn_start.configure(state="normal")
                    update_status_view(summary.get("status") or engine.status())
                    if summary.get("ok"):
                        ui.status_var.set("✓ 服务已启动：可打开 Web UI、Studio 编辑器，或让外部智能体连接 Z-AgentHub MCP。")
                    else:
                        ui.status_var.set("部分服务未启动，请查看日志。")
                elif kind == "stop_done":
                    ui._starting = False
                    ui.btn_stop.configure(state="normal")
                    ui.btn_start.configure(state="normal")
                    st = engine.status()
                    update_status_view(st)
                    ui.status_var.set("全部服务已停止。")
                elif kind == "busy":
                    ui.status_var.set(str(payload))
        except queue.Empty:
            pass
        if not ui._closing:
            root.after(120, poll_events)

    ui._ui_log = log
    ui._append_log = append_log

    def start_all_bg(open_browser: bool = False):
        if ui._starting:
            return
        ui._starting = True
        ui.btn_start.configure(state="disabled")
        ui.status_var.set("正在启动服务，请稍候…")

        def worker():
            try:
                summary = engine.start_all(log_cb=log)
            except Exception as exc:  # noqa: BLE001
                log("启动异常：" + str(exc))
                summary = {"ok": False, "status": engine.status(), "errors": {"exception": str(exc)}}
            ui.events.put(("start_done", summary))
            if open_browser and summary.get("ok"):
                try:
                    engine.open_web()
                except Exception:
                    pass
        threading.Thread(target=worker, daemon=True).start()

    def kick_refresh():
        if ui._refreshing or ui._closing:
            root.after(3000, kick_refresh)
            return
        ui._refreshing = True

        def worker():
            try:
                st = engine.status()
                ui.events.put(("status", st))
            finally:
                ui._refreshing = False
            if not ui._closing:
                root.after(3000, kick_refresh)
        threading.Thread(target=worker, daemon=True).start()

    # attach actions
    def on_start_all():
        start_all_bg(open_browser=False)

    def on_stop_all():
        if ui._starting or ui._downloading:
            ui.status_var.set("当前有任务进行中，请稍候再停止。")
            return
        ui._starting = True
        ui.btn_stop.configure(state="disabled")
        ui.status_var.set("正在停止服务…")

        def worker():
            try:
                engine.stop_all(log_cb=log)
            except Exception as exc:  # noqa: BLE001
                log("停止异常：" + str(exc))
            ui.events.put(("stop_done", True))
            ui.events.put(("status", engine.status()))
        threading.Thread(target=worker, daemon=True).start()

    def on_stop_exit():
        if ui._downloading:
            if not messagebox.askyesno("模型正在下载", "模型仍在下载，确定停止下载并停止全部服务后退出？"):
                return
        ui.status_var.set("正在停止全部服务并退出…")
        try:
            engine.stop_all(log_cb=lambda s: None)
        finally:
            ui._closing = True
            root.destroy()

    def on_refresh():
        ui.status_var.set("正在刷新状态…")

        def worker():
            ui.events.put(("status", engine.status()))
            log("状态已刷新")
        threading.Thread(target=worker, daemon=True).start()

    def open_path(path: Path):
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            log("无法打开目录：" + str(exc))

    def on_download_model():
        if ui._downloading:
            return
        if engine.model_ready():
            log("模型已存在且大小校验通过，无需重复下载")
            ui.status_var.set("模型已就绪。")
            return
        ui._downloading = True
        ui.btn_download.configure(state="disabled", text="正在下载…")
        ui.model_var.set("准备下载模型…")
        ui.status_var.set("正在下载模型，请保持网络连接…")

        def worker():
            try:
                def pcb(evt):
                    if evt.get("event") == "progress":
                        ui.events.put(("progress", evt))
                ok = engine.download_model(progress_cb=pcb, log_cb=log)
                msg = "模型下载并校验完成" if ok else "模型下载未完成"
                ui.events.put(("download_done", (ok, msg)))
            except Exception as exc:  # noqa: BLE001
                log("下载异常：" + str(exc))
                ui.events.put(("download_done", (False, str(exc))))
        threading.Thread(target=worker, daemon=True).start()

    def on_open_tool(key: str):
        exe_name, _, label = TOOL_FILES[key]
        if not (engine.install_root / exe_name).is_file():
            messagebox.showerror("缺少工具", f"未找到 {exe_name}，请重新安装 zWiki-LF。")
            return

        def worker():
            if not engine.healthy("wiki"):
                ui.events.put(("busy", "Wiki 服务尚未启动，先启动服务再打开 " + label + "…"))
                engine.start_all(log_cb=log)
                ui.events.put(("status", engine.status()))
            if engine.open_tool(key):
                log("已打开 " + label)
        threading.Thread(target=worker, daemon=True).start()

    def on_open_web():
        if not engine.healthy("wiki"):
            ui.events.put(("busy", "Wiki 服务尚未启动，先启动服务…"))

            def worker():
                engine.start_all(log_cb=log)
                ui.events.put(("status", engine.status()))
                engine.open_web()
            threading.Thread(target=worker, daemon=True).start()
        else:
            engine.open_web()

    def copy_text(text: str, note: str):
        try:
            root.clipboard_clear()
            root.clipboard_append(text)
            root.update()
            log("已复制：" + note)
            ui.status_var.set("已复制：" + note)
        except Exception as exc:  # noqa: BLE001
            log("复制失败：" + str(exc))

    def on_copy_mcp():
        st = engine.status()
        copy_text(compute_mcp_config(st), "Z-AgentHub MCP 与 Wiki 直连 MCP 配置 JSON")

    def on_copy_api():
        st = engine.status()
        sample = {
            "base_url": st["endpoints"]["relay_openai"],
            "model": MODEL_ID,
            "chat_completions": st["endpoints"]["relay_openai"] + "/chat/completions",
            "hint": "发送 OpenAI Chat Completions 请求，带 z_agenthub_mcp=true 可让本地模型自动调用 Wiki MCP 工具",
        }
        copy_text(json.dumps(sample, ensure_ascii=False, indent=2), "OpenAI 兼容网关调用示例")

    def on_copy_phone():
        copy_text(engine.status()["endpoints"]["phone"], "手机访问地址")

    # Bind commands after definitions
    ui.btn_start.configure(command=on_start_all)
    ui.btn_stop.configure(command=on_stop_all)
    ui.btn_download.configure(command=on_download_model)

    # initial log
    append_log(f"[{time.strftime('%H:%M:%S')}] zWiki-LF 控制中心 v{VERSION} 已启动")
    append_log(f"[{time.strftime('%H:%M:%S')}] 安装目录：{engine.install_root}")
    append_log(f"[{time.strftime('%H:%M:%S')}] 数据目录：{engine.user_dir}")
    if engine.model_ready():
        append_log("检测到本地模型已就绪；点击「一键启动全部服务」即可使用。")
    else:
        append_log("未检测到模型。首次运行将自动下载 Qwen3-0.6B（约 610 MB），完成后自动启动全部服务。")

    def on_close():
        if ui._downloading:
            if not messagebox.askyesno("模型正在下载", "模型正在下载，关闭窗口不会中断后台下载。确定关闭控制中心？"):
                return
        ui._closing = True
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.after(120, poll_events)
    root.after(1500, kick_refresh)

    if first_run:
        root.after(600, lambda: on_download_model() if not engine.model_ready() else start_all_bg(open_browser=True))
    root.mainloop()


# ====================================================================== main
def _tail(msg: str):
    print(msg, flush=True)


def _hide_own_console() -> None:
    """Hide the console only when it belongs to the control center alone.

    The control center is built as a console-subsystem EXE so that
    ``--headless --status --json`` works from scripts and captures stdout.
    When double-clicked (or launched from a shortcut) Windows gives us a
    private console; PyInstaller onefile may have both the bootloader parent
    and the child attached, so hide when every other attached process is our
    own executable (or the console host). If launched from a terminal
    (cmd / PowerShell), leave the user's terminal untouched.
    """
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        u32 = ctypes.windll.user32
        hwnd = k32.GetConsoleWindow()
        if not hwnd:
            return
        arr = (ctypes.c_uint32 * 16)()
        count = k32.GetConsoleProcessList(arr, 16)
        if count <= 0:
            return

        def image_name(pid: int) -> str:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                    return ""
                return os.path.basename(buf.value).lower()
            finally:
                k32.CloseHandle(h)

        own = set()
        try:
            own.add(os.path.basename(sys.executable).lower())
        except Exception:
            pass
        own.update({"conhost.exe", "openconsole.exe"})
        me = os.getpid()
        others = [int(arr[i]) for i in range(count) if int(arr[i]) != me]
        for pid in others:
            name = image_name(pid)
            if name and name not in own:
                return  # a real shell or another app shares this console
            if name and name.endswith(".exe") and name not in own:
                return
        # Also accept our own PyInstaller parent explicitly (same exe name).
        u32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="zWiki 控制中心", description="zWiki-LF installer control center")
    ap.add_argument("--install-root", default="")
    ap.add_argument("--user-dir", default="")
    ap.add_argument("--first-run", action="store_true", help="GUI: auto download model, start all, open Wiki")
    ap.add_argument("--headless", action="store_true", help="run without GUI")
    ap.add_argument("--setup", action="store_true", help="headless: optional model download + start all")
    ap.add_argument("--download-model", action="store_true")
    ap.add_argument("--start-all", action="store_true")
    ap.add_argument("--stop", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--open-web", action="store_true")
    ap.add_argument("--open-tool", choices=list(TOOL_FILES.keys()), default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    headless_action = args.headless or any([
        args.setup, args.download_model and args.headless, args.start_all, args.stop, args.status,
    ])
    if headless_action and _is_frozen() and os.name == "nt":
        # zWiki 控制中心.exe is a windowed GUI binary (no console). Delegate
        # headless CLI calls to the console twin so stdout/JSON works and the
        # command blocks until completion.
        try:
            root_hint = resolve_install_root(args.install_root)
            helper = root_hint / "zWiki-ctl.exe"
            current = Path(sys.executable)
            if helper.is_file() and helper.name.lower() != current.name.lower():
                child_args = list(argv) if argv is not None else list(sys.argv[1:])
                # Forward our stdout/stderr explicitly: callers that capture the
                # windowed GUI's output (pipes/files) must receive the twin's JSON.
                io_kwargs = {}
                try:
                    if sys.stdout is not None and sys.stdout.fileno() not in (None, -1):
                        io_kwargs["stdout"] = sys.stdout.fileno()
                except Exception:
                    pass
                try:
                    if sys.stderr is not None and sys.stderr.fileno() not in (None, -1):
                        io_kwargs["stderr"] = sys.stderr.fileno()
                except Exception:
                    pass
                return int(subprocess.call([str(helper)] + child_args, **io_kwargs))
        except Exception:
            pass

    install_root = resolve_install_root(args.install_root)
    user_dir = resolve_user_dir(args.user_dir, install_root)
    engine = InstallerEngine(install_root, user_dir)
    if args.headless is False and (args.open_web or args.open_tool):
        # Shortcut entry: make sure the local stack is up, then act.
        def log(msg):
            if args.json:
                print(msg, file=sys.stderr, flush=True)
        st = engine.status()
        if not (st["services"]["wiki"]["ok"] and st["services"]["hub"]["ok"]):
            engine.start_all(log_cb=log)
        if args.open_web:
            engine.open_web()
        if args.open_tool:
            engine.open_tool(args.open_tool)
        if args.json:
            print(json.dumps(engine.status(), ensure_ascii=False, indent=2))
        return 0

    if headless_action:
        if args.stop:
            res = engine.stop_all(log_cb=lambda s: print(s, file=sys.stderr, flush=True) if args.json else _tail(s))
            if args.json or args.status:
                print(json.dumps(res["status"], ensure_ascii=False, indent=2))
            return 0
        if args.status and not (args.setup or args.download_model or args.start_all):
            print(json.dumps(engine.status(), ensure_ascii=False, indent=2))
            return 0
        want_download = bool(args.setup or args.download_model)
        if want_download and not engine.model_ready():
            ok = engine.download_model(
                progress_cb=(lambda e: None),
                log_cb=(lambda s: print(s, file=sys.stderr, flush=True)) if args.json else _tail,
            )
            if not ok:
                if args.json:
                    print(json.dumps({"ok": False, "error": "model download failed",
                                      "status": engine.status()}, ensure_ascii=False, indent=2))
                return 2
        if args.start_all or args.setup:
            res = engine.start_all(log_cb=(lambda s: print(s, file=sys.stderr, flush=True)) if args.json else _tail)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res.get("ok") else 1
        if args.status:
            print(json.dumps(engine.status(), ensure_ascii=False, indent=2))
        return 0

    run_gui(engine, first_run=args.first_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())