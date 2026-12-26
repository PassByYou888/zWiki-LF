#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stdlib-only model downloader for the zWiki-LF installer / control center.

Usage:
    python zwiki_model_dl.py --out <models-dir> --name Qwen3-0.6B-Q8_0.gguf \
        --expected-size 639446688 --url <primary> --url <fallback> --json-lines

Progress is emitted as JSON lines:
    {"event":"progress","pct":12.3,"downloaded":...,"total":...,"speed_bps":...,"url":"..."}
    {"event":"retry","reason":"...","url":"..."}
    {"event":"done","path":"...","size":639446688}
    {"event":"error","error":"..."}
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.request

CHUNK = 1024 * 1024


def emit(obj, json_lines: bool):
    if json_lines:
        print(json.dumps(obj, ensure_ascii=False), flush=True)
    elif obj.get("event") == "progress":
        print(f"PROGRESS {obj.get('pct', 0):5.1f}% {obj.get('downloaded', 0)}/{obj.get('total', 0)}", flush=True)
    else:
        print(json.dumps(obj, ensure_ascii=False), flush=True)


def _ssl_context_for(embedded_python: str | None):
    # Some Windows Python builds miss the system root store for a few CDNs.
    # Try the default first; callers can pass --ca-file (pip's certifi bundle).
    if embedded_python and os.path.isfile(embedded_python):
        try:
            return ssl.create_default_context(cafile=embedded_python)
        except Exception:
            pass
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()


def _open(url: str, headers: dict, timeout: int, ctx):
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def download(urls, out_dir: str, name: str, expected_size: int, timeout: int,
             json_lines: bool, ca_file: str | None = None) -> int:
    os.makedirs(out_dir, exist_ok=True)
    final_path = os.path.join(out_dir, name)
    if expected_size and os.path.isfile(final_path) and os.path.getsize(final_path) == expected_size:
        emit({"event": "done", "path": final_path, "size": expected_size, "cached": True}, json_lines)
        return 0
    part_path = final_path + ".part"
    if os.path.isfile(final_path) and expected_size and os.path.getsize(final_path) != expected_size:
        try:
            os.remove(final_path)
        except OSError:
            pass

    ctx = _ssl_context_for(ca_file)
    headers_base = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) zWiki-LF-Installer/0.6",
        "Accept": "*/*",
    }
    last_error = ""
    for url_index, url in enumerate(urls):
        offset = os.path.getsize(part_path) if os.path.isfile(part_path) else 0
        if expected_size and offset > expected_size:
            offset = 0
            try:
                os.remove(part_path)
            except OSError:
                pass
        if expected_size and offset == expected_size and os.path.isfile(part_path):
            os.replace(part_path, final_path)
            emit({"event": "done", "path": final_path, "size": expected_size, "cached": True}, json_lines)
            return 0
        headers = dict(headers_base)
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            resp = _open(url, headers, timeout, ctx)
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            emit({"event": "retry", "reason": last_error, "url": url}, json_lines)
            continue

        with resp:
            status = getattr(resp, "status", 200)
            if offset and status == 206:
                mode = "ab"
                content_range = resp.headers.get("Content-Range") or ""
                total = int(content_range.rsplit("/", 1)[-1]) if "/" in content_range else (expected_size or 0)
            else:
                mode = "wb"
                offset = 0
                try:
                    total = int(resp.headers.get("Content-Length") or 0)
                except ValueError:
                    total = 0
                if not total:
                    total = expected_size or 0
            start = time.time()
            downloaded = offset
            last_emit = 0.0
            try:
                with open(part_path, mode) as fh:
                    while True:
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        fh.write(chunk)
                        downloaded += len(chunk)
                        now = time.time()
                        if now - last_emit >= 0.4:
                            elapsed = max(0.001, now - start)
                            speed = int((downloaded - offset) / elapsed) if downloaded > offset else 0
                            pct = round(100.0 * downloaded / total, 1) if total else 0.0
                            emit({"event": "progress", "pct": pct, "downloaded": downloaded,
                                  "total": total, "speed_bps": speed, "url": url}, json_lines)
                            last_emit = now
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
                emit({"event": "retry", "reason": last_error, "url": url}, json_lines)
                continue

        size = os.path.getsize(part_path) if os.path.isfile(part_path) else 0
        if expected_size and size != expected_size:
            last_error = f"size mismatch from {url}: got {size}, expected {expected_size}"
            emit({"event": "retry", "reason": last_error, "url": url}, json_lines)
            # Keep a partial file only if it is shorter (another mirror may resume).
            continue
        if size <= 0:
            last_error = f"empty download from {url}"
            emit({"event": "retry", "reason": last_error, "url": url}, json_lines)
            continue
        os.replace(part_path, final_path)
        emit({"event": "done", "path": final_path, "size": size,
              "mirror_index": url_index, "url": url}, json_lines)
        return 0

    emit({"event": "error", "error": last_error or "no mirror succeeded"}, json_lines)
    return 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="zWiki-LF model downloader")
    ap.add_argument("--url", action="append", default=[], help="download URL (repeat for mirrors)")
    ap.add_argument("--out", required=True, help="target directory")
    ap.add_argument("--name", required=True, help="target file name")
    ap.add_argument("--expected-size", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--ca-file", default="")
    ap.add_argument("--json-lines", action="store_true")
    args = ap.parse_args(argv)
    if not args.url:
        emit({"event": "error", "error": "no --url provided"}, args.json_lines)
        return 2
    return download(args.url, args.out, args.name, args.expected_size, args.timeout,
                    args.json_lines, args.ca_file or None)


if __name__ == "__main__":
    raise SystemExit(main())