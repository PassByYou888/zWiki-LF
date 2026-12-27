# -*- coding: utf-8 -*-
"""Media & file library for zWiki-LF (images, arbitrary videos, whole-file archive).

Storage follows the Z-series database/file-store principles (ZDB / ZDB2):
metadata lives in the SQLite dataset (``library_items`` + trigram ``library_fts``),
while file bytes are immutable, SHA-256 content-addressed blobs written through
a temp file + fsync + atomic ``os.replace`` (crash-safe, deduplicated, streamed
in fixed-size chunks).  Large objects (videos) are served with HTTP Range so a
phone or desktop browser can seek without loading the whole file into memory.

Two ingestion modes, chosen explicitly by the user at upload time:

* ``archive`` — 整文件存档: bytes are stored unchanged in the server library and
  can be browsed/previewed/downloaded from web, mobile, API and MCP.
* ``split`` — 拆分为知识库: images / videos / audio become a Wiki page that
  embeds the media; convertible documents, text and source code go through the
  existing conversion + chunking pipeline and become Wiki pages.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import time
import uuid
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from . import config as cfgmod
from .docimport import DEFAULT_MAX_FILE_MB as DOC_SPLIT_DEFAULT_MB
from .docimport import SUPPORTED_EXTS, SUPPORTED_FORMATS
from .formats import format_info
from .markdown_view import slugify, strip_markdown
from .proto import (
    E_INVALID_ARGUMENT,
    E_NOT_FOUND,
    E_PAYLOAD_TOO_LARGE,
    ProtocolError,
)

LIBRARY_KINDS = ("image", "video", "audio", "document", "archive", "other")

SERVE_KINDS_INLINE = ("image", "video", "audio")

# Extensions that browsers can play/preview directly; anything else is still
# stored losslessly and offered as a download.
IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".tif", ".tiff",
    ".ico", ".avif", ".heic", ".heif", ".jfif",
}
VIDEO_EXTS = {
    ".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".flv", ".wmv",
    ".mpg", ".mpeg", ".m2ts", ".ogv", ".3gp", ".vob", ".rmvb",
}
AUDIO_EXTS = {
    ".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".oga", ".opus",
    ".wma", ".aiff", ".aif", ".ape", ".mid", ".midi", ".amr",
}
ARCHIVE_EXTS = {
    ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst", ".tgz",
    ".tbz2", ".txz", ".iso", ".cab", ".apk", ".jar", ".war", ".whl",
}

MIME_OVERRIDES = {
    ".mp4": "video/mp4", ".m4v": "video/x-m4v", ".mov": "video/quicktime",
    ".webm": "video/webm", ".mkv": "video/x-matroska", ".avi": "video/x-msvideo",
    ".flv": "video/x-flv", ".wmv": "video/x-ms-wmv", ".mpg": "video/mpeg",
    ".mpeg": "video/mpeg", ".m2ts": "video/mp2t", ".ogv": "video/ogg",
    ".3gp": "video/3gpp", ".rmvb": "application/vnd.rn-realmedia-vbr",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac",
    ".aac": "audio/aac", ".m4a": "audio/mp4", ".ogg": "audio/ogg",
    ".oga": "audio/ogg", ".opus": "audio/opus", ".wma": "audio/x-ms-wma",
    ".webp": "image/webp", ".avif": "image/avif", ".heic": "image/heic",
    ".heif": "image/heif", ".svg": "image/svg+xml", ".ico": "image/x-icon",
    ".md": "text/markdown; charset=utf-8", ".json": "application/json",
    ".txt": "text/plain; charset=utf-8", ".log": "text/plain; charset=utf-8",
    ".7z": "application/x-7z-compressed", ".rar": "application/vnd.rar",
    ".zst": "application/zstd",
}

_SAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def now_iso() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def human_size(num: Any) -> str:
    try:
        n = float(num or 0)
    except (TypeError, ValueError):
        n = 0.0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0 or unit == "TB":
            if unit == "B":
                return "%d B" % int(n)
            return ("%.2f" if n < 10 else "%.1f") % n + " " + unit
        n /= 1024.0
    return "0 B"


def norm_tags(tags: Any) -> str:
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
    return ", ".join(seen[:30])


def tags_list(tags: Any) -> List[str]:
    if isinstance(tags, (list, tuple)):
        return [str(t).strip() for t in tags if str(t).strip()]
    return [t.strip() for t in re.split(r"[,，;；|]", str(tags or "")) if t.strip()]


def clean_filename(name: str) -> str:
    raw = str(name or "").replace("\\", "/").split("/")[-1].strip()
    raw = _SAFE_FILENAME_RE.sub("_", raw).strip(" .")
    if not raw:
        raw = "file-" + time.strftime("%Y%m%d-%H%M%S")
    if len(raw) > 180:
        stem, ext = os.path.splitext(raw)
        raw = stem[: 180 - len(ext)] + ext
    return raw


def default_title(filename: str) -> str:
    base = os.path.basename(filename or "")
    stem = os.path.splitext(base)[0].strip()
    return (stem or base or "未命名文件")[:200]


def guess_mime(filename: str, hint: str = "") -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in MIME_OVERRIDES:
        return MIME_OVERRIDES[ext]
    guessed, _ = mimetypes.guess_type(filename or "")
    if guessed:
        return guessed
    hint = (hint or "").split(";")[0].strip()
    if hint and hint != "application/octet-stream":
        return hint
    return "application/octet-stream"


def kind_for(filename: str, mime: str = "") -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    base = os.path.basename(filename or "").lower()
    mime = (mime or "").lower()
    if ext in IMAGE_EXTS or mime.startswith("image/"):
        return "image"
    if ext in VIDEO_EXTS or mime.startswith("video/"):
        return "video"
    if ext in AUDIO_EXTS or mime.startswith("audio/"):
        return "audio"
    if ext in ARCHIVE_EXTS:
        return "archive"
    if format_info(base) is not None:
        return "document"
    return "other"


def is_convertible(filename: str) -> bool:
    base = os.path.basename(filename or "")
    if format_info(base) is not None:
        return True
    return os.path.splitext(base)[1].lower() in SUPPORTED_FORMATS


def embed_markdown(kind: str, title: str, sha: str) -> str:
    safe_title = (title or "media").replace("[", "（").replace("]", "）")
    url = "/media/library/" + sha
    if kind == "image":
        return "![%s](%s)" % (safe_title, url)
    if kind == "video":
        return "!video[%s](%s)" % (safe_title, url)
    if kind == "audio":
        return "!audio[%s](%s)" % (safe_title, url)
    return "[%s](%s)" % (safe_title, url)


def parse_range_header(header: str, size: int) -> Optional[Tuple[int, int]]:
    """Parse a single HTTP Range header into inclusive (start, end).

    Returns None when no usable Range header was supplied.  Raises ValueError
    when the requested range is unsatisfiable (caller responds 416).
    """
    if not header:
        return None
    m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", header)
    if not m:
        return None
    if size <= 0:
        raise ValueError("empty file")
    a, b = m.group(1), m.group(2)
    if a == "" and b == "":
        raise ValueError("invalid range")
    if a == "":
        # suffix range: last N bytes
        n = int(b)
        if n <= 0:
            raise ValueError("invalid suffix range")
        start = max(0, size - n)
        end = size - 1
    else:
        start = int(a)
        end = int(b) if b != "" else size - 1
        if start >= size or end < start:
            raise ValueError("range not satisfiable")
        end = min(end, size - 1)
    return start, end


def iter_file_range(path: str, start: int, end: int, chunk_size: int = 256 * 1024) -> Iterator[bytes]:
    """Yield inclusive byte range [start, end] from *path* in bounded chunks."""
    remaining = end - start + 1
    with open(path, "rb") as fh:
        fh.seek(start)
        while remaining > 0:
            data = fh.read(min(chunk_size, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


class LibraryManager:
    """Content-addressed media & whole-file library (metadata + filesystem)."""

    def __init__(self, svc: Any, cfg: Dict[str, Any]) -> None:
        self.svc = svc
        self.store = svc.store
        self.cfg = cfg
        self.settings = cfgmod.library_settings(cfg)
        self.root = os.path.join(cfg.get("data_dir") or ".", "library")
        self.blobs_dir = os.path.join(self.root, "blobs")
        self.tmp_dir = os.path.join(self.root, "tmp")
        os.makedirs(self.blobs_dir, exist_ok=True)
        os.makedirs(self.tmp_dir, exist_ok=True)

    # ------------------------------------------------------------ paths
    def blob_path(self, sha: str) -> str:
        sha = (sha or "").lower()
        if not _SHA_RE.match(sha):
            raise ProtocolError(E_INVALID_ARGUMENT, "invalid sha256")
        return os.path.join(self.blobs_dir, sha[:2], sha[2:4], sha)

    def blob_exists(self, sha: str) -> bool:
        try:
            return os.path.isfile(self.blob_path(sha))
        except ProtocolError:
            return False

    # ------------------------------------------------------------ streaming write
    def save_stream(self, stream: Any, filename: str, *, mime: str = "",
                    max_bytes: Optional[int] = None) -> Dict[str, Any]:
        """Stream *stream* to a content-addressed blob (atomic + SHA-256).

        The bytes are copied in fixed-size chunks to a temp file, fsynced and
        atomically renamed into ``blobs/aa/bb/<sha256>``.  Duplicate content is
        detected by hash and the temp file is discarded.
        """
        filename = clean_filename(filename)
        ext = os.path.splitext(filename)[1].lower()
        resolved_mime = guess_mime(filename, mime)
        kind = kind_for(filename, resolved_mime)
        limit = int(max_bytes if max_bytes is not None else self.settings["max_file_bytes"])
        chunk_size = int(self.settings["chunk_bytes"])
        os.makedirs(self.tmp_dir, exist_ok=True)
        tmp_path = os.path.join(self.tmp_dir, "upload-%s.part" % uuid.uuid4().hex)
        h = hashlib.sha256()
        total = 0
        try:
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        break
                    if isinstance(chunk, str):
                        chunk = chunk.encode("utf-8")
                    total += len(chunk)
                    if total > limit:
                        raise ProtocolError(
                            E_PAYLOAD_TOO_LARGE,
                            "file too large: %s exceeds limit %s MB" % (
                                filename, self.settings["max_file_mb"]))
                    h.update(chunk)
                    out.write(chunk)
                out.flush()
                try:
                    os.fsync(out.fileno())
                except OSError:
                    pass
            if total == 0:
                raise ProtocolError(E_INVALID_ARGUMENT, "empty file: %s" % filename)
            sha = h.hexdigest()
            dest = self.blob_path(sha)
            deduped = os.path.isfile(dest) and os.path.getsize(dest) == total
            if not deduped:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                os.replace(tmp_path, dest)
                try:
                    if os.path.getsize(dest) != total:
                        raise ProtocolError(E_INVALID_ARGUMENT, "blob size mismatch after write")
                except OSError:
                    pass
            else:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return {
                "sha256": sha,
                "size": total,
                "kind": kind,
                "mime": resolved_mime,
                "ext": ext,
                "filename": filename,
                "deduped_blob": deduped,
            }
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            raise

    # ------------------------------------------------------------ metadata
    def _row(self, row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not row:
            return None
        out = dict(row)
        try:
            meta = json.loads(out.get("meta_json") or "{}")
            out["meta"] = meta if isinstance(meta, dict) else {}
        except Exception:  # noqa: BLE001
            out["meta"] = {}
        out["tags"] = tags_list(out.get("tags"))
        out["size"] = int(out.get("size") or 0)
        out["size_human"] = human_size(out["size"])
        sha = out.get("sha256") or ""
        out["url"] = "/media/library/" + sha
        out["download_url"] = "/media/library/" + sha + "?download=1"
        out["detail_url"] = "/library/item/%s" % out.get("id")
        out["api_url"] = "/api/library/%s" % out.get("id")
        out["is_media"] = out.get("kind") in SERVE_KINDS_INLINE
        out["convertible"] = is_convertible(out.get("filename") or "")
        out["can_split"] = bool(out["is_media"] or out["convertible"])
        out["embed_markdown"] = embed_markdown(out.get("kind") or "other", out.get("title") or "", sha)
        return out

    def register_blob(self, blob: Dict[str, Any], *, title: str = "", summary: str = "",
                      tags: Any = "", category: str = "", author: str = "",
                      source: str = "web", original_mode: str = "archive",
                      origin: str = "", meta: Optional[Dict[str, Any]] = None,
                      page_slug: str = "") -> Tuple[Dict[str, Any], bool]:
        """Insert or update library metadata for an already stored blob."""
        sha = str(blob["sha256"]).lower()
        filename = clean_filename(str(blob.get("filename") or ""))
        title = (str(title or "").strip() or default_title(filename))[:300]
        category = (str(category or "").strip() or "media")[:60]
        if category == "auto":
            category = "media"
        summary = (str(summary or "").strip())[:1000]
        tags_s = norm_tags(tags)
        author = (str(author or "").strip() or "anonymous")[:120]
        source = (str(source or "").strip() or "web")[:40]
        origin = (str(origin or "").strip())[:500]
        original_mode = "split" if str(original_mode).lower() == "split" else "archive"
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        ts = now_iso()
        existing = self.store.query_one("SELECT * FROM library_items WHERE sha256 = ?", (sha,))
        if existing:
            # Duplicate content: keep the existing row, enrich empty fields only
            # so re-uploading the same video never duplicates storage.
            new_summary = summary or existing.get("summary") or ""
            new_tags = norm_tags(tags_list(existing.get("tags")) + tags_list(tags_s))
            new_title = existing.get("title") or title
            new_category = existing.get("category") or category
            new_author = existing.get("author") or author
            new_page = existing.get("page_slug") or page_slug
            new_mode = existing.get("original_mode") or original_mode
            if new_mode != "split" and original_mode == "split":
                new_mode = "split"
            new_origin = existing.get("origin") or origin
            changed = any([
                new_summary != (existing.get("summary") or ""),
                new_tags != (existing.get("tags") or ""),
                new_title != existing.get("title"),
                new_category != existing.get("category"),
                new_author != existing.get("author"),
                new_page != (existing.get("page_slug") or ""),
                new_mode != existing.get("original_mode"),
                new_origin != (existing.get("origin") or ""),
            ])
            if changed:
                self.store.execute(
                    "UPDATE library_items SET title=?, summary=?, category=?, tags=?, author=?,"
                    " page_slug=?, original_mode=?, origin=?, updated_at=? WHERE id=?",
                    (new_title, new_summary, new_category, new_tags, new_author,
                     new_page, new_mode, new_origin, ts, existing["id"]))
            row = self.store.query_one("SELECT * FROM library_items WHERE id = ?", (existing["id"],))
            return self._row(row) or {}, True
        try:
            item_id = self.store.execute(
                "INSERT INTO library_items(sha256, kind, title, filename, ext, mime, size, summary,"
                " category, tags, author, source, page_slug, origin, original_mode, meta_json,"
                " created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sha, blob.get("kind") or kind_for(filename, blob.get("mime") or ""), title,
                 filename, blob.get("ext") or os.path.splitext(filename)[1].lower(),
                 blob.get("mime") or guess_mime(filename), int(blob.get("size") or 0),
                 summary, category, tags_s, author, source, page_slug, origin,
                 original_mode, meta_json, ts, ts))
        except Exception:
            # Concurrent upload race: another request inserted the same sha first.
            existing = self.store.query_one("SELECT * FROM library_items WHERE sha256 = ?", (sha,))
            if existing:
                return self._row(existing) or {}, True
            raise
        row = self.store.query_one("SELECT * FROM library_items WHERE id = ?", (item_id,))
        return self._row(row) or {}, False

    def get_item(self, item_id_or_sha: Any) -> Dict[str, Any]:
        key = str(item_id_or_sha or "").strip()
        row = None
        if key.isdigit():
            row = self.store.query_one("SELECT * FROM library_items WHERE id = ?", (int(key),))
        else:
            sha = key.lower()
            if _SHA_RE.match(sha):
                row = self.store.query_one("SELECT * FROM library_items WHERE sha256 = ?", (sha,))
        if not row:
            raise ProtocolError(E_NOT_FOUND, "library item not found: %s" % key)
        if not (row.get("page_slug") or "") and (row.get("original_mode") or "") == "split":
            self.sync_document_links()
            if key.isdigit():
                row = self.store.query_one("SELECT * FROM library_items WHERE id = ?", (int(key),)) or row
            else:
                row = self.store.query_one("SELECT * FROM library_items WHERE sha256 = ?", (key.lower(),)) or row
        return self._row(row) or {}

    def get_item_by_page(self, slug: str) -> Optional[Dict[str, Any]]:
        row = self.store.query_one("SELECT * FROM library_items WHERE page_slug = ? ORDER BY id LIMIT 1", (slug,))
        return self._row(row)

    def _update_item(self, item_id: int, **fields: Any) -> Dict[str, Any]:
        allowed = {"title", "summary", "tags", "category", "page_slug", "original_mode", "origin", "meta_json"}
        sets: List[str] = []
        params: List[Any] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k == "tags":
                v = norm_tags(v)
            if k == "meta_json" and not isinstance(v, str):
                v = json.dumps(v, ensure_ascii=False)
            sets.append("%s = ?" % k)
            params.append(v)
        if not sets:
            return self.get_item(item_id)
        sets.append("updated_at = ?")
        params.append(now_iso())
        params.append(int(item_id))
        self.store.execute("UPDATE library_items SET " + ", ".join(sets) + " WHERE id = ?", tuple(params))
        return self.get_item(item_id)

    # ------------------------------------------------------------ stats / capabilities
    def stats(self) -> Dict[str, Any]:
        total = self.store.query_one("SELECT COUNT(*) AS n, COALESCE(SUM(size),0) AS bytes FROM library_items") or {}
        by_kind = self.store.query(
            "SELECT kind, COUNT(*) AS n, COALESCE(SUM(size),0) AS bytes FROM library_items GROUP BY kind")
        kinds = {k: 0 for k in LIBRARY_KINDS}
        kind_bytes = {k: 0 for k in LIBRARY_KINDS}
        for r in by_kind:
            kinds[r["kind"]] = int(r["n"] or 0)
            kind_bytes[r["kind"]] = int(r["bytes"] or 0)
        pages = self.store.query_one(
            "SELECT COUNT(*) AS n FROM pages WHERE source = 'media-library'") or {"n": 0}
        blobs = 0
        blob_bytes = 0
        for dirpath, _dirs, files in os.walk(self.blobs_dir):
            for name in files:
                if _SHA_RE.match(name):
                    blobs += 1
                    try:
                        blob_bytes += os.path.getsize(os.path.join(dirpath, name))
                    except OSError:
                        pass
        return {
            "items": int(total.get("n") or 0),
            "total_bytes": int(total.get("bytes") or 0),
            "total_bytes_human": human_size(total.get("bytes") or 0),
            "images": kinds["image"],
            "videos": kinds["video"],
            "audios": kinds["audio"],
            "documents": kinds["document"],
            "archives": kinds["archive"],
            "other": kinds["other"],
            "by_kind": kinds,
            "kind_bytes": kind_bytes,
            "media_pages": int(pages["n"] or 0),
            "blob_files": blobs,
            "blob_bytes": blob_bytes,
            "blob_bytes_human": human_size(blob_bytes),
            "storage": "sqlite-metadata+sha256-content-addressed-blobs",
            "range_support": True,
        }

    def capabilities(self) -> Dict[str, Any]:
        return {
            "storage": "sqlite-metadata+sha256-content-addressed-blobs",
            "zdb_inspired": True,
            "modes": [
                {"id": "archive", "label": "整文件存档", "label_en": "Whole-file archive",
                 "desc": "原样保存任意文件（含任意视频），可在线预览、搜索、下载。"},
                {"id": "split", "label": "拆分为知识库", "label_en": "Split into wiki pages",
                 "desc": "图片/视频/音频生成嵌入式 Wiki 页面；文档、文本与源代码转换分卷为 Wiki 页面。"},
            ],
            "kinds": list(LIBRARY_KINDS),
            "inline_preview_kinds": list(SERVE_KINDS_INLINE),
            "max_file_mb": self.settings["max_file_mb"],
            "max_batch": self.settings["max_batch"],
            "split_max_mb": self.settings["split_max_mb"],
            "chunk_bytes": self.settings["chunk_bytes"],
            "range_support": True,
            "any_format": True,
            "convertible_formats": len(SUPPORTED_FORMATS),
            "video_exts": sorted(VIDEO_EXTS),
            "image_exts": sorted(IMAGE_EXTS),
            "audio_exts": sorted(AUDIO_EXTS),
            "media_types": {
                "image/*": "inline preview + markdown image",
                "video/*": "inline HTML5 video with HTTP Range seeking + !video[] embed",
                "audio/*": "inline HTML5 audio + !audio[] embed",
            },
            "directories": {
                "blobs": "data_dir/library/blobs/<2>/<2>/<sha256>",
                "tmp": "data_dir/library/tmp",
                "metadata": "wiki.db :: library_items + library_fts",
            },
        }

    # ------------------------------------------------------------ listing / search
    def sync_document_links(self) -> int:
        """Attach converted document pages back to their library items.

        Document/text/source-code uploads are converted asynchronously by the
        document import worker.  This maps finished doc_sources rows back to
        library_items.page_slug (by SHA-256, falling back to filename) so detail
        pages, lists and search reflect the linked Wiki page.
        """
        try:
            rows = self.store.query(
                "SELECT id, filename, sha256 FROM library_items "
                "WHERE COALESCE(page_slug,'')='' AND original_mode='split'")
        except Exception:  # noqa: BLE001
            return 0
        linked = 0
        for row in rows:
            ds = None
            try:
                ds = self.store.query_one(
                    "SELECT page_slug FROM doc_sources WHERE filename = ? AND COALESCE(page_slug,'')<>'' "
                    "AND sha256 = ? ORDER BY updated_at DESC LIMIT 1",
                    (row.get("filename") or "", row.get("sha256") or ""))
                if not ds:
                    ds = self.store.query_one(
                        "SELECT page_slug FROM doc_sources WHERE filename = ? AND COALESCE(page_slug,'')<>'' "
                        "ORDER BY updated_at DESC LIMIT 1", (row.get("filename") or "",))
            except Exception:  # noqa: BLE001
                ds = None
            if not ds or not ds.get("page_slug"):
                continue
            if not self.store.query_one("SELECT slug FROM pages WHERE slug = ?", (ds["page_slug"],)):
                continue
            self._update_item(int(row["id"]), page_slug=ds["page_slug"])
            linked += 1
        return linked

    def list_items(self, q: str = "", kind: str = "", category: str = "", tag: str = "",
                   page_slug: str = "", limit: int = 60, offset: int = 0,
                   sort: str = "newest") -> Dict[str, Any]:
        limit = max(1, min(int(limit or 60), 500))
        self.sync_document_links()
        offset = max(0, int(offset or 0))
        q = (q or "").strip()
        kind = (kind or "").strip().lower()
        where: List[str] = []
        params: List[Any] = []
        if kind and kind in LIBRARY_KINDS:
            where.append("kind = ?")
            params.append(kind)
        if category:
            where.append("category = ?")
            params.append(category)
        if page_slug:
            where.append("page_slug = ?")
            params.append(page_slug)
        if tag:
            where.append("(',' || tags || ',') LIKE ?")
            params.append("%" + tag + "%")
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append(
                "(title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\'"
                " OR filename LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\'"
                " OR category LIKE ? ESCAPE '\\')")
            params.extend([like, like, like, like, like])
        w = (" WHERE " + " AND ".join(where)) if where else ""
        order = "id DESC"
        if sort == "title":
            order = "title COLLATE NOCASE ASC, id DESC"
        elif sort == "oldest":
            order = "id ASC"
        elif sort == "largest":
            order = "size DESC, id DESC"
        rows = self.store.query(
            "SELECT * FROM library_items" + w + " ORDER BY " + order + " LIMIT ? OFFSET ?",
            tuple(params) + (limit, offset))
        total = self.store.query_one("SELECT COUNT(*) AS n FROM library_items" + w, tuple(params))
        return {
            "items": [self._row(r) or {} for r in rows],
            "total": int(total["n"]) if total else 0,
            "limit": limit,
            "offset": offset,
            "kind": kind,
            "query": q,
            "stats": self.stats(),
        }

    def search(self, q: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search library items; returns page-search-compatible result dicts."""
        q = (q or "").strip()
        if not q:
            return []
        limit = max(1, min(int(limit or 10), 50))
        rows: List[Dict[str, Any]] = []
        if self.store.library_fts_enabled and len(q) >= 3:
            phrase = '"' + q.replace('"', '""') + '"'
            try:
                rows = self.store.query(
                    "SELECT l.*, bm25(library_fts, 8.0, 2.0, 6.0, 2.0) AS rank"
                    " FROM library_fts JOIN library_items l ON l.id = library_fts.rowid"
                    " WHERE library_fts MATCH ? ORDER BY rank LIMIT ?", (phrase, limit))
            except Exception:  # noqa: BLE001 - fall back to LIKE
                rows = []
        if not rows:
            terms = [t for t in re.split(r"[\s,，。.;；:：/\\|()（）\[\]\"']+", q) if len(t) >= 1][:8]
            scored: Dict[int, Tuple[int, Dict[str, Any]]] = {}
            for term in terms:
                like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                part = self.store.query(
                    "SELECT * FROM library_items WHERE title LIKE ? ESCAPE '\\' OR filename LIKE ? ESCAPE '\\'"
                    " OR summary LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT ?",
                    (like, like, like, like, limit * 3))
                tl = term.lower()
                for r in part:
                    score = 0
                    if tl in (r.get("title") or "").lower():
                        score += 4
                    if tl in (r.get("filename") or "").lower():
                        score += 3
                    if tl in (r.get("tags") or "").lower():
                        score += 2
                    if tl in (r.get("summary") or "").lower():
                        score += 1
                    prev = scored.get(r["id"])
                    if prev:
                        scored[r["id"]] = (prev[0] + max(1, score), prev[1])
                    else:
                        scored[r["id"]] = (max(1, score), r)
            ordered = sorted(scored.values(), key=lambda x: (-x[0], -(x[1].get("id") or 0)))
            rows = [r for _s, r in ordered[:limit]]
        out: List[Dict[str, Any]] = []
        ql = q.lower()
        for row in rows[:limit]:
            item = self._row(row) or {}
            hay = " ".join([item.get("title") or "", item.get("summary") or "",
                            item.get("filename") or "", ", ".join(item.get("tags") or [])])
            idx = hay.lower().find(ql)
            if idx >= 0:
                start = max(0, idx - 30)
                snippet = ("…" if start else "") + hay[start:start + 120] + ("…" if start + 120 < len(hay) else "")
            else:
                snippet = (item.get("summary") or ("%s · %s" % (item.get("filename") or "", item.get("size_human") or "")))[:120]
            out.append({
                "slug": "library-%s" % item["id"],
                "title": item["title"],
                "snippet": snippet,
                "url": item["detail_url"],
                "category": item.get("category") or "media",
                "tags": item.get("tags") or [],
                "updated_at": item.get("updated_at") or "",
                "current_rev": 0,
                "source": "zWiki-LF",
                "type": "file",
                "id": item["id"],
                "kind": item.get("kind"),
                "mime": item.get("mime"),
                "filename": item.get("filename"),
                "size": item.get("size"),
                "size_human": item.get("size_human"),
                "sha256": item.get("sha256"),
                "media_url": item.get("url"),
                "download_url": item.get("download_url"),
                "page_slug": item.get("page_slug") or "",
            })
        return out

    # ------------------------------------------------------------ media wiki pages
    def _page_body(self, item: Dict[str, Any]) -> str:
        kind = item.get("kind") or "other"
        sha = item.get("sha256") or ""
        title = (item.get("title") or "").replace("[", "（").replace("]", "）")
        url = "/media/library/" + sha
        if kind == "image":
            embed = "![%s](%s)" % (title, url)
            kind_label = "图片"
        elif kind == "video":
            embed = "!video[%s](%s)" % (title, url)
            kind_label = "视频"
        else:
            embed = "!audio[%s](%s)" % (title, url)
            kind_label = "音频"
        lines = [
            embed,
            "",
            "> 媒体文件 · %s · %s · `%s` · [下载原文件](%s?download=1)" % (
                kind_label, item.get("size_human") or human_size(item.get("size")), item.get("filename") or "", url),
            "",
            "## 文件信息",
            "",
            "| 项目 | 内容 |",
            "| --- | --- |",
            "| 文件名 | `%s` |" % (item.get("filename") or ""),
            "| 类型 | %s (`%s`) |" % (kind_label, kind),
            "| MIME | `%s` |" % (item.get("mime") or ""),
            "| 大小 | %s |" % (item.get("size_human") or human_size(item.get("size"))),
            "| SHA-256 | `%s` |" % sha,
            "| 上传者 | %s |" % (item.get("author") or "anonymous"),
            "| 上传时间 | %s |" % (item.get("created_at") or ""),
            "",
        ]
        if item.get("summary"):
            lines.extend([item["summary"], ""])
        lines.append("相关入口：[媒体与文件库](/library) · [文件详情](/library/item/%s)" % item.get("id"))
        lines.append("")
        return "\n".join(lines)

    def _create_media_page(self, item: Dict[str, Any], *, title: str = "", author: str = "",
                           category: str = "", tags: Any = "", summary: str = "") -> Dict[str, Any]:
        kind = item.get("kind") or "other"
        sha = item.get("sha256") or ""
        page_title = (str(title or "").strip() or item.get("title") or default_title(item.get("filename") or ""))[:300]
        page_category = (str(category or "").strip() or "media")
        if page_category == "auto":
            page_category = "media"
        base_tags = ["媒体库", {"image": "图片", "video": "视频", "audio": "音频"}.get(kind, kind)]
        all_tags = norm_tags(tags_list(tags) + base_tags)
        page_summary = (str(summary or "").strip() or (
            "%s %s · %s" % ({"image": "图片", "video": "视频", "audio": "音频"}.get(kind, "媒体"),
                            item.get("filename") or "", item.get("size_human") or "")))[:500]
        body = self._page_body(item)
        base_slug = slugify(page_title) or ("media-" + sha[:8])
        slug = base_slug
        existing = self.store.query_one("SELECT slug, title, source, content, current_rev FROM pages WHERE slug = ?", (slug,))
        if existing and existing.get("source") == "media-library" and "/media/library/" + sha in (existing.get("content") or ""):
            # Already split into this exact media page: stay idempotent (no new revision).
            if str(item.get("page_slug") or "") == slug:
                return {"slug": slug, "title": existing.get("title") or page_title,
                        "rev": existing.get("current_rev"), "created": False, "changed": False,
                        "unchanged": True}
        if existing and not (existing.get("source") == "media-library"
                             and "/media/library/" + sha in (existing.get("content") or "")):
            slug = "%s-%s" % (base_slug, sha[:6])
            n = 2
            while self.store.query_one("SELECT id FROM pages WHERE slug = ?", (slug,)):
                slug = "%s-%s-%d" % (base_slug, sha[:6], n)
                n += 1
        saved = self.svc.save_page(
            title=page_title, content=body, summary=page_summary, author=author or item.get("author") or "zWiki Library",
            tags=all_tags, category=page_category, comment="media library split: " + (item.get("filename") or ""),
            source="media-library", slug=slug, force=True)
        return {"slug": saved["slug"], "title": page_title, "rev": saved.get("rev"),
                "created": saved.get("created"), "changed": saved.get("changed")}

    # ------------------------------------------------------------ upload entry
    def submit_uploads(self, uploads: List[Dict[str, Any]], *, mode: str = "archive",
                       title: str = "", summary: str = "", tags: Any = "", category: str = "",
                       author: str = "", source: str = "web", origin: str = "") -> Dict[str, Any]:
        """Store uploaded files in archive mode or split them into wiki pages.

        Each upload is ``{"filename": str, "stream": file-like, "mime"? : str}``.
        """
        mode = (mode or "archive").strip().lower()
        if mode not in ("archive", "split"):
            raise ProtocolError(E_INVALID_ARGUMENT, "mode 只能是 archive（整文件存档）或 split（拆分为知识库）")
        if not uploads:
            raise ProtocolError(E_INVALID_ARGUMENT, "没有收到上传文件")
        if len(uploads) > int(self.settings["max_batch"]):
            raise ProtocolError(E_INVALID_ARGUMENT, "too many files in one batch (max %d)" % self.settings["max_batch"])
        single = len(uploads) == 1
        results: List[Dict[str, Any]] = []
        doc_uploads: List[Tuple[str, bytes, Dict[str, Any]]] = []
        doc_exts: List[str] = []

        for up in uploads:
            filename = clean_filename(str(up.get("filename") or ""))
            stream = up.get("stream")
            mime_hint = str(up.get("mime") or "")
            if stream is None:
                results.append({"ok": False, "filename": filename, "error": "missing file stream"})
                continue
            kind_pre = kind_for(filename, guess_mime(filename, mime_hint))
            convertible = is_convertible(filename)
            if mode == "split" and kind_pre not in SERVE_KINDS_INLINE and not convertible:
                results.append({
                    "ok": False, "filename": filename,
                    "error": "该格式不支持拆分为知识库，请改用「整文件存档」",
                })
                continue
            try:
                blob = self.save_stream(stream, filename, mime=mime_hint)
            except ProtocolError as exc:
                results.append({"ok": False, "filename": filename, "error": exc.message})
                continue
            except Exception as exc:  # noqa: BLE001
                results.append({"ok": False, "filename": filename, "error": str(exc)})
                continue

            item_title = (str(title or "").strip() if single else "") or default_title(filename)
            if mode == "archive":
                item, deduped = self.register_blob(
                    blob, title=item_title, summary=summary, tags=tags, category=category or "media",
                    author=author, source=source, original_mode="archive", origin=origin)
                self.svc._log("library_add", author or "anonymous", source, item["sha256"], item["title"],
                              "整文件存档 · %s · %s" % (item["kind"], item["size_human"]))
                results.append({"ok": True, "mode": "archive", "deduped": deduped, "item": item,
                                "target": "library"})
                continue

            # ---- split mode
            if blob["kind"] in SERVE_KINDS_INLINE:
                item, deduped = self.register_blob(
                    blob, title=item_title, summary=summary, tags=tags,
                    category=category if category and category != "auto" else "media",
                    author=author, source=source, original_mode="split", origin=origin)
                page = self._create_media_page(item, title=item_title, author=author,
                                               category=category if category and category != "auto" else "media",
                                               tags=tags, summary=summary)
                item = self._update_item(item["id"], page_slug=page["slug"], original_mode="split")
                self.svc._log("library_split", author or "anonymous", source, page["slug"], page["title"],
                              "媒体拆分为 Wiki 页面 · %s · %s" % (item["kind"], item["filename"]))
                results.append({"ok": True, "mode": "split", "target": "page", "deduped": deduped,
                                "item": item, "page": page})
                continue

            # convertible document / text / source code
            if blob["size"] > int(self.settings["split_max_bytes"]):
                item, deduped = self.register_blob(
                    blob, title=item_title, summary=summary, tags=tags, category=category or "media",
                    author=author, source=source, original_mode="archive", origin=origin)
                results.append({
                    "ok": False, "filename": filename,
                    "error": "文档过大（%s），拆分上限为 %s MB；已按整文件存档保存" % (
                        human_size(blob["size"]), self.settings["split_max_mb"]),
                    "archive_item": item,
                })
                continue
            try:
                with open(self.blob_path(blob["sha256"]), "rb") as fh:
                    data = fh.read()
            except OSError as exc:
                results.append({"ok": False, "filename": filename, "error": "无法读取暂存文件：%s" % exc})
                continue
            item, deduped = self.register_blob(
                blob, title=item_title, summary=summary, tags=tags,
                category=category if category and category != "auto" else "docs",
                author=author, source=source, original_mode="split", origin=origin)
            doc_uploads.append((filename, data, item))
            doc_exts.append(os.path.splitext(filename)[1].lower())

        job = None
        if doc_uploads:
            cat = (str(category or "").strip() if category and category != "auto" else "")
            if not cat:
                groups = []
                for fn, _data, _item in doc_uploads:
                    info = format_info(fn)
                    groups.append((info or {}).get("group") or "")
                cat = "code" if groups and all(g == "code" for g in groups) else "docs"
            job = self.svc.docs.save_uploads(
                [(fn, data) for fn, data, _item in doc_uploads], mode="publish",
                category=cat, tags=tags, author=author or "zWiki Library")
            for _fn, _data, item in doc_uploads:
                results.append({
                    "ok": True, "mode": "split", "target": "document_job", "deduped": False,
                    "item": item, "job_id": job.get("id")})
                self.svc._log("library_split", author or "anonymous", source, item["sha256"], item["title"],
                              "文档交给转换引擎拆分入库 · job=%s" % job.get("id"))

        ok_results = [r for r in results if r.get("ok")]
        failed = [r for r in results if not r.get("ok")]
        return {
            "mode": mode,
            "uploaded": len(uploads),
            "ok_count": len(ok_results),
            "failed_count": len(failed),
            "created": sum(1 for r in ok_results if not r.get("deduped")),
            "deduped": sum(1 for r in ok_results if r.get("deduped")),
            "media_pages": sum(1 for r in ok_results if r.get("target") == "page"),
            "document_jobs": len(doc_uploads),
            "job": job,
            "items": results,
            "failed": failed,
        }

    # ------------------------------------------------------------ local paths (MCP / CLI)
    def collect_paths(self, paths: Iterable[str], recursive: bool = True,
                      max_files: Optional[int] = None) -> Tuple[List[str], List[Dict[str, Any]]]:
        limit = int(max_files or self.settings["max_batch"])
        files: List[str] = []
        failed: List[Dict[str, Any]] = []
        for raw in paths or []:
            p = os.path.abspath(os.path.expanduser(str(raw or "").strip().strip('"')))
            if not p:
                continue
            if os.path.isfile(p):
                files.append(p)
            elif os.path.isdir(p):
                for dirpath, dirnames, filenames in os.walk(p):
                    dirnames.sort()
                    if not recursive:
                        dirnames[:] = []
                    for name in sorted(filenames):
                        files.append(os.path.join(dirpath, name))
                        if len(files) >= limit * 4:
                            break
                    if len(files) >= limit * 4:
                        break
            else:
                failed.append({"filename": p, "error": "路径不存在"})
            if len(files) >= limit * 4:
                break
        return files[:limit], failed

    def submit_paths(self, paths: Iterable[str], *, mode: str = "archive", title: str = "",
                     summary: str = "", tags: Any = "", category: str = "", author: str = "",
                     source: str = "mcp", origin: str = "", recursive: bool = True,
                     max_files: Optional[int] = None, wait_seconds: float = 0.0) -> Dict[str, Any]:
        limit = int(max_files or self.settings["max_batch"])
        files, failed = self.collect_paths(paths, recursive=recursive, max_files=limit)
        if not files:
            return {"mode": mode, "uploaded": 0, "ok_count": 0, "failed_count": len(failed),
                    "created": 0, "deduped": 0, "media_pages": 0, "document_jobs": 0,
                    "job": None, "items": [], "failed": failed or [{"filename": "", "error": "没有找到文件"}]}
        handles: List[Any] = []
        uploads: List[Dict[str, Any]] = []
        try:
            for p in files:
                try:
                    fh = open(p, "rb")
                except OSError as exc:
                    failed.append({"filename": os.path.basename(p), "error": "无法打开：%s" % exc})
                    continue
                handles.append(fh)
                uploads.append({"filename": os.path.basename(p), "stream": fh,
                                "mime": guess_mime(p)})
            res = self.submit_uploads(uploads, mode=mode, title=title, summary=summary, tags=tags,
                                      category=category, author=author, source=source, origin=origin)
        finally:
            for fh in handles:
                try:
                    fh.close()
                except Exception:  # noqa: BLE001
                    pass
        if failed:
            res["failed"] = list(res.get("failed") or []) + failed
            res["failed_count"] = len(res["failed"])
        job = res.get("job")
        if job and wait_seconds and wait_seconds > 0:
            try:
                job = self.svc.docs.wait_job(job["id"], timeout=float(wait_seconds))
                res["job"] = job
            except Exception:  # noqa: BLE001
                pass
        return res

    # ------------------------------------------------------------ split an existing archive
    def split_existing(self, item_id_or_sha: Any, *, author: str = "", category: str = "",
                       tags: Any = "", title: str = "", summary: str = "") -> Dict[str, Any]:
        item = self.get_item(item_id_or_sha)
        sha = item["sha256"]
        filename = item.get("filename") or (sha[:12] + ".bin")
        if not self.blob_exists(sha):
            raise ProtocolError(E_NOT_FOUND, "blob missing for item: %s" % item["id"])
        page_title = (str(title or "").strip() or item.get("title") or default_title(filename))
        all_tags = tags_list(item.get("tags")) + tags_list(tags)
        if item["kind"] in SERVE_KINDS_INLINE:
            page = self._create_media_page(item, title=page_title, author=author or item.get("author") or "",
                                           category=category or item.get("category") or "media",
                                           tags=all_tags, summary=summary or item.get("summary") or "")
            updated = self._update_item(item["id"], page_slug=page["slug"], original_mode="split")
            self.svc._log("library_split", author or "anonymous", "web", page["slug"], page["title"],
                          "已存档媒体拆分为 Wiki 页面 · %s" % filename)
            return {"target": "page", "item": updated, "page": page, "job": None}
        if not is_convertible(filename):
            raise ProtocolError(E_INVALID_ARGUMENT, "该格式不支持拆分为知识库：%s" % filename)
        if int(item.get("size") or 0) > int(self.settings["split_max_bytes"]):
            raise ProtocolError(E_INVALID_ARGUMENT, "文件过大，拆分上限为 %s MB" % self.settings["split_max_mb"])
        with open(self.blob_path(sha), "rb") as fh:
            data = fh.read()
        cat = (str(category or "").strip() if category and category != "auto" else "")
        if not cat:
            info = format_info(filename)
            cat = "code" if (info or {}).get("group") == "code" else "docs"
        job = self.svc.docs.save_uploads([(filename, data)], mode="publish", category=cat,
                                         tags=all_tags, author=author or item.get("author") or "zWiki Library")
        updated = self._update_item(item["id"], original_mode="split")
        self.svc._log("library_split", author or "anonymous", "web", sha, item.get("title") or filename,
                      "已存档文档交给转换引擎拆分入库 · job=%s" % job.get("id"))
        return {"target": "document_job", "item": updated, "page": None, "job": job}