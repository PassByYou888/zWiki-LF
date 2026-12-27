# -*- coding: utf-8 -*-
"""Document conversion and one-click bulk import for zWiki-LF.

The importer turns local / server / network-share documents into Markdown
pages.  Microsoft MarkItDown is preferred when available; built-in fallbacks
keep common text, Markdown, HTML, CSV, JSON, DOCX, PPTX, XLSX and EPUB files
working even without optional dependencies.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote
from xml.etree import ElementTree as ET

from .markdown_view import slugify
from . import formats as fmt
from .highlight import highlight_capabilities

MAX_CONTENT_CHARS = 480 * 1024
MAX_SOURCE_CHARS = 32 * 1024 * 1024   # larger text/source files are capped and reported
MAX_PAGE_PARTS = 80                   # a single source can span up to 80 Wiki pages (covers 32M chars)
DEFAULT_MAX_FILES = 2000
DEFAULT_MAX_FILE_MB = 64

SUPPORTED_FORMATS: Dict[str, Dict[str, Any]] = fmt.SUPPORTED_FORMATS
SUPPORTED_EXTS = tuple(sorted(SUPPORTED_FORMATS))

DEFAULT_IGNORE_DIRS = (
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", "target", ".idea", ".vscode", "site-packages", ".next",
    ".nuxt", ".cache", ".mypy_cache", ".pytest_cache", ".tox", ".gradle",
    "$RECYCLE.BIN", "System Volume Information", "Windows", "WinSxS",
    "Program Files", "Program Files (x86)", "AppData", "OneDriveTemp",
)


def now_iso() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "utf-16", "gb18030", "big5", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:  # noqa: BLE001
            continue
    return data.decode("utf-8", errors="replace")


def _read_text_file(path: str) -> str:
    with open(path, "rb") as f:
        return _decode_bytes(f.read())


def _strip_html(raw: str) -> str:
    """Small readability-oriented HTML -> Markdown fallback."""
    raw = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    title_m = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", raw)
    if title_m:
        title = re.sub(r"(?s)<[^>]+>", "", title_m.group(1))
        title = html.unescape(re.sub(r"\s+", " ", title)).strip()
        if title:
            raw = raw[:title_m.start()] + "\n\n# " + title + "\n\n" + raw[title_m.end():]
    raw = re.sub(r"(?i)</?(p|div|section|article|br|tr|li|h[1-6])[^>]*>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", "", raw)
    text = html.unescape(raw)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _docx_fallback(path: str) -> str:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    lines: List[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text or "" for t in p.findall(".//w:t", ns)]
        line = "".join(texts).strip()
        if not line:
            lines.append("")
            continue
        style = p.find("./w:pPr/w:pStyle", ns)
        val = ""
        if style is not None:
            val = (style.attrib.get("{%s}val" % ns["w"]) or "").lower()
        m = re.match(r"heading\s*([1-6])", val)
        if m:
            line = "#" * int(m.group(1)) + " " + line
        elif val.startswith("title"):
            line = "# " + line
        lines.append(line)
    return "\n".join(lines).strip()


def _pptx_fallback(path: str) -> str:
    parts: List[str] = []
    with zipfile.ZipFile(path) as z:
        slides = sorted(
            [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
            key=lambda n: int(re.search(r"slide(\d+)", n).group(1)) if re.search(r"slide(\d+)", n) else 0,
        )
        for idx, name in enumerate(slides, 1):
            root = ET.fromstring(z.read(name))
            texts = []
            for para in root.iter():
                if para.tag.endswith("}p"):
                    runs = [t.text or "" for t in para.iter() if t.tag.endswith("}t")]
                    line = "".join(runs).strip()
                    if line:
                        texts.append(line)
            if texts:
                parts.append("## 幻灯片 %d" % idx)
                parts.extend(texts)
    return "\n\n".join(parts).strip()


def _xlsx_fallback(path: str) -> str:
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.findall(".//m:t", ns)))
        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        out: List[str] = []
        for si, name in enumerate(sheets, 1):
            out.append("## Sheet %d" % si)
            root = ET.fromstring(z.read(name))
            rows: List[List[str]] = []
            for row in root.findall(".//m:row", ns)[:200]:
                vals: List[str] = []
                for c in row.findall("m:c", ns):
                    v = c.find("m:v", ns)
                    t = c.attrib.get("t")
                    if v is None:
                        inline = c.find("m:is", ns)
                        vals.append("".join(x.text or "" for x in inline.findall(".//m:t", ns)) if inline is not None else "")
                    elif t == "s":
                        try:
                            vals.append(shared[int(v.text)])
                        except Exception:  # noqa: BLE001
                            vals.append(v.text or "")
                    else:
                        vals.append(v.text or "")
                rows.append(vals)
            if rows:
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                out.append("| " + " | ".join(rows[0]) + " |")
                out.append("| " + " | ".join(["---"] * width) + " |")
                for r in rows[1:]:
                    out.append("| " + " | ".join(x.replace("|", "\\|") for x in r) + " |")
        return "\n\n".join(out).strip()


def _epub_fallback(path: str) -> str:
    texts: List[str] = []
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
        for name in names[:200]:
            try:
                texts.append(_strip_html(_decode_bytes(z.read(name))))
            except Exception:  # noqa: BLE001
                continue
    return "\n\n".join(t for t in texts if t).strip()


def _csv_fallback(path: str, delimiter: str = ",") -> str:
    text = _read_text_file(path)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))[:500]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(x.replace("|", "\\|") for x in rows[0]) + " |",
           "| " + " | ".join(["---"] * width) + " |"]
    for r in rows[1:]:
        out.append("| " + " | ".join(x.replace("|", "\\|") for x in r) + " |")
    return "\n".join(out)


def _fence_for_code(code: str, lang: str) -> str:
    """Wrap text in a Markdown fence long enough to contain any backticks."""
    body = (code or "").replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    fence = "```"
    while fence in body:
        fence += "`"
    lang = (lang or "text").strip() or "text"
    return "%s%s\n%s\n%s" % (fence, lang, body, fence)


def _rtf_to_text(raw: str) -> str:
    text = raw or ""
    text = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), text)

    def _hex_char(m: re.Match) -> str:
        try:
            return bytes([int(m.group(1), 16)]).decode("cp1252", errors="ignore")
        except Exception:  # noqa: BLE001
            return ""

    text = re.sub(r"\\'([0-9a-fA-F]{2})", _hex_char, text)
    repl = {
        r"\par": "\n", r"\line": "\n", r"\tab": "\t", r"\emdash": "—",
        r"\endash": "–", r"\lquote": "‘", r"\rquote": "’",
        r"\ldblquote": "“", r"\rdblquote": "”", r"\bullet": "•",
    }
    for k, v in repl.items():
        text = text.replace(k, v)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
    text = text.replace("{", "").replace("}", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _local_name(tag: str) -> str:
    try:
        return str(tag).rsplit("}", 1)[-1]
    except Exception:  # noqa: BLE001
        return str(tag)


def _node_text(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext() or [])).strip()


def _odf_fallback(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    with zipfile.ZipFile(path) as z:
        if "content.xml" not in z.namelist():
            raise RuntimeError("OpenDocument 包缺少 content.xml")
        root = ET.fromstring(z.read("content.xml"))

    if ext in (".ods", ".ots"):
        rows_out: List[str] = []
        for table in root.iter():
            if _local_name(table.tag) != "table":
                continue
            rows: List[List[str]] = []
            for row in table.iter():
                if _local_name(row.tag) != "table-row":
                    continue
                vals: List[str] = []
                for cell in list(row):
                    if _local_name(cell.tag) not in ("table-cell", "covered-table-cell"):
                        continue
                    try:
                        repeat = min(int(cell.attrib.get(
                            "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}number-columns-repeated") or 1), 100)
                    except Exception:  # noqa: BLE001
                        repeat = 1
                    vals.extend([_node_text(cell)] * repeat)
                if vals:
                    rows.append(vals)
                if len(rows) >= 500:
                    break
            if rows:
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                rows_out.append("| " + " | ".join(x.replace("|", "\\|") for x in rows[0]) + " |")
                rows_out.append("| " + " | ".join(["---"] * width) + " |")
                for r in rows[1:]:
                    rows_out.append("| " + " | ".join(x.replace("|", "\\|") for x in r) + " |")
        return "\n\n".join(rows_out).strip()

    if ext in (".odp", ".otp"):
        pages: List[str] = []
        for page in root.iter():
            if _local_name(page.tag) != "page":
                continue
            lines: List[str] = []
            for el in page.iter():
                if _local_name(el.tag) in ("p", "h"):
                    txt = _node_text(el)
                    if txt and (not lines or lines[-1] != txt):
                        lines.append(txt)
            if lines:
                pages.append("## Slide %d\n\n%s" % (len(pages) + 1, "\n\n".join(lines)))
        return "\n\n".join(pages).strip()

    # Writer (ODT/OTT): walk headings, paragraphs, lists and tables.
    out: List[str] = []

    def walk(el) -> None:
        for child in list(el):
            ln = _local_name(child.tag)
            if ln == "h":
                try:
                    level = max(1, min(6, int(child.attrib.get(
                        "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}outline-level") or 1)))
                except Exception:  # noqa: BLE001
                    level = 1
                txt = _node_text(child)
                if txt:
                    out.append("#" * level + " " + txt)
            elif ln == "p":
                txt = _node_text(child)
                if txt:
                    out.append(txt)
            elif ln == "table":
                rows: List[List[str]] = []
                for row in child.iter():
                    if _local_name(row.tag) != "table-row":
                        continue
                    vals = [_node_text(c) for c in list(row)
                            if _local_name(c.tag) in ("table-cell", "covered-table-cell")]
                    if any(vals):
                        rows.append(vals)
                if rows:
                    width = max(len(r) for r in rows)
                    rows = [r + [""] * (width - len(r)) for r in rows]
                    out.append("| " + " | ".join(x.replace("|", "\\|") for x in rows[0]) + " |")
                    out.append("| " + " | ".join(["---"] * width) + " |")
                    for r in rows[1:]:
                        out.append("| " + " | ".join(x.replace("|", "\\|") for x in r) + " |")
                    out.append("")
            else:
                walk(child)

    walk(root)
    return "\n\n".join(x for x in out if x is not None).strip()


def _xml_text_tags(path: str, wanted: Tuple[str, ...] = (), limit: int = 2000) -> List[str]:
    out: List[str] = []
    try:
        with open(path, "rb") as f:
            root = ET.fromstring(f.read())
    except Exception:  # noqa: BLE001
        return out
    for el in root.iter():
        if wanted and _local_name(el.tag) not in wanted:
            continue
        txt = re.sub(r"\s+", " ", el.text or "").strip()
        if txt and len(txt) >= 2 and (not out or out[-1] != txt):
            out.append(txt)
        if len(out) >= limit:
            break
    return out


def _ofd_fallback(path: str) -> str:
    texts: List[str] = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".xml")]
        for name in sorted(names):
            try:
                root = ET.fromstring(z.read(name))
            except Exception:  # noqa: BLE001
                continue
            for el in root.iter():
                ln = _local_name(el.tag)
                if ln in ("TextCode", "Text", "Content", "TextObject"):
                    txt = (el.text or "").strip()
                    if txt:
                        texts.append(txt)
    if not texts:
        with zipfile.ZipFile(path) as z:
            for name in sorted(n for n in z.namelist() if n.lower().endswith(".xml")):
                texts.extend(_node_text(ET.fromstring(z.read(name))).split("\n"))
    return "\n".join(t for t in texts if t.strip()).strip()


def _vsdx_fallback(path: str) -> str:
    pages: List[str] = []
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if re.match(r"visio/pages/page\d+\.xml$", n, re.I))
        for i, name in enumerate(names, 1):
            root = ET.fromstring(z.read(name))
            texts = []
            for el in root.iter():
                if _local_name(el.tag) == "Text":
                    txt = re.sub(r"\s+", " ", el.text or "").strip()
                    if txt:
                        texts.append(txt)
            if texts:
                pages.append("## Page %d\n\n%s" % (i, "\n\n".join(texts)))
        if not pages:
            for name in sorted(n for n in z.namelist() if n.endswith(".xml")):
                try:
                    root = ET.fromstring(z.read(name))
                    for el in root.iter():
                        if _local_name(el.tag) == "Text" and (el.text or "").strip():
                            pages.append(el.text.strip())
                except Exception:  # noqa: BLE001
                    continue
    return "\n\n".join(pages).strip()


def _fb2_fallback(path: str) -> str:
    out: List[str] = []
    try:
        with open(path, "rb") as f:
            root = ET.fromstring(f.read())
    except Exception:  # noqa: BLE001
        return _extract_binary_strings(open(path, "rb").read())
    for el in root.iter():
        ln = _local_name(el.tag)
        if ln in ("title", "subtitle", "p", "v", "cite", "text-author", "empty-line"):
            txt = _node_text(el)
            if txt:
                if ln == "title":
                    out.append("## " + txt)
                elif ln == "empty-line":
                    out.append("")
                else:
                    out.append(txt)
    return "\n\n".join(out).strip()


def _mhtml_fallback(path: str) -> str:
    raw = open(path, "rb").read()
    import email
    msg = email.message_from_bytes(raw)
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        try:
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                return _strip_html(payload.decode(charset, errors="replace"))
        except Exception:  # noqa: BLE001
            continue
    for part in parts:
        try:
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
        except Exception:  # noqa: BLE001
            continue
    return _strip_html(_decode_bytes(raw))


def _eml_fallback(path: str) -> str:
    import email
    from email import policy
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)
    header = []
    for key in ("From", "To", "Cc", "Date", "Subject"):
        val = msg.get(key)
        if val:
            header.append("- **%s:** %s" % (key, str(val).strip()))
    bodies: List[str] = []
    plain_part = None
    html_part = None
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get_content_disposition() or "")
            if "attachment" in disp:
                continue
            if ctype == "text/plain" and plain_part is None:
                plain_part = part
            elif ctype == "text/html" and html_part is None:
                html_part = part
    else:
        ctype = msg.get_content_type()
        if ctype == "text/plain":
            plain_part = msg
        elif ctype == "text/html":
            html_part = msg
    for part in (plain_part, html_part):
        if part is None:
            continue
        try:
            payload = part.get_payload(decode=True)
            if payload is None:
                text = str(part.get_payload() or "")
            else:
                text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if part is html_part:
            text = _strip_html(text)
        if text.strip():
            bodies.append(text.strip())
    if not bodies:
        bodies.append(_extract_binary_strings(open(path, "rb").read()))
    return (("\n".join(header) + "\n\n---\n\n") if header else "") + "\n\n".join(bodies)


def _extract_binary_strings(data: bytes, max_chars: int = 500000) -> str:
    """Best-effort text extraction from legacy OLE / proprietary Office files."""
    imports: List[str] = []

    def add(runs: Iterable[str]) -> None:
        for run in runs:
            s = re.sub(r"[\x00-\x1f\x7f]+", " ", run)
            s = re.sub(r"[ \t]{2,}", " ", s).strip()
            if len(s) < 4:
                continue
            good = sum(1 for ch in s if ch.isalnum() or ch.isspace() or ch in ".,;:!?()[]{}<>/%+=-_'\"“”‘’、，。；：？！（）【】《》")
            if good / max(1, len(s)) < 0.72:
                continue
            if s not in imports:
                imports.append(s)

    # UTF-16LE / UTF-16BE runs (Word, PowerPoint, MSG bodies)
    for enc in ("utf-16le", "utf-16be"):
        try:
            text = (data[: min(len(data), 24 * 1024 * 1024)]).decode(enc, errors="ignore")
            add(re.findall(r"[\u0020-\u007e\u00a0-\uffff\r\n\t]{4,}", text))
        except Exception:  # noqa: BLE001
            pass
    # Single-byte / GB18030 runs (Excel BIFF, legacy Word ANSI, Publisher)
    for enc in ("utf-8", "gb18030", "cp1252"):
        try:
            text = data[: min(len(data), 24 * 1024 * 1024)].decode(enc, errors="ignore")
            add(re.findall(r"[\u0020-\u007e\u4e00-\u9fff\r\n\t]{4,}", text))
        except Exception:  # noqa: BLE001
            pass
        if sum(len(x) for x in imports) > max_chars:
            break
    out: List[str] = []
    total = 0
    for s in imports:
        chunk = s.strip()
        if not chunk:
            continue
        out.append(chunk)
        total += len(chunk) + 1
        if total >= max_chars:
            break
    return "\n\n".join(out).strip()


def _iwork_fallback(path: str) -> str:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "QuickLook/Preview.pdf" in names:
            tmp = tempfile.mkdtemp(prefix="zwiki-iwork-")
            try:
                p = os.path.join(tmp, "preview.pdf")
                with open(p, "wb") as f:
                    f.write(z.read("QuickLook/Preview.pdf"))
                try:
                    return fallback_convert(p)[0]
                except Exception:  # noqa: BLE001
                    pass
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        texts: List[str] = []
        for name in sorted(names):
            if name.lower().endswith((".xml", ".plist", ".iwa")):
                raw = z.read(name)
                if name.lower().endswith(".iwa"):
                    texts.append(_extract_binary_strings(raw))
                else:
                    try:
                        root = ET.fromstring(raw)
                        t = _node_text(root)
                        if t:
                            texts.append(t)
                    except Exception:  # noqa: BLE001
                        texts.append(_extract_binary_strings(raw))
        return "\n\n".join(t for t in texts if t and t.strip()).strip()


def _ipynb_fallback(path: str) -> str:
    data = json.loads(_read_text_file(path))
    cells = data.get("cells") if isinstance(data, dict) else []
    if cells is None and isinstance(data, dict) and "worksheets" in data:
        cells = []
        for ws in data.get("worksheets") or []:
            cells.extend(ws.get("cells") or [])
    out: List[str] = []
    for cell in cells or []:
        ctype = cell.get("cell_type", "markdown")
        src = cell.get("source", "")
        if isinstance(src, list):
            src = "".join(str(x) for x in src)
        src = str(src).strip()
        if not src:
            continue
        if ctype == "code":
            out.append(_fence_for_code(src, "python"))
        elif ctype == "markdown":
            out.append(src)
        else:
            out.append(_fence_for_code(src, "text"))
    return "\n\n".join(out).strip()


def _xlsb_fallback(path: str) -> str:
    lines: List[str] = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            if name.lower().endswith("sharedstrings.bin") or name.lower().startswith("xl/worksheets/"):
                txt = _extract_binary_strings(z.read(name), max_chars=120000)
                if txt:
                    lines.append("### %s\n\n%s" % (name, txt))
    return "\n\n".join(lines).strip()


def _pdf_builtin(path: str) -> str:
    try:
        import pdfplumber  # type: ignore
        chunks: List[str] = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                chunks.append(page.extract_text() or "")
        return "\n\n".join(c for c in chunks if c.strip())
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("PDF 转换需要安装 MarkItDown 或 pdfplumber（%s）" % exc)


def fallback_convert(path: str) -> Tuple[str, str]:
    key = fmt.format_key_for_name(path) or os.path.splitext(path)[1].lower()
    info = SUPPORTED_FORMATS.get(key) or {}
    kind = info.get("kind") or ""
    group = info.get("group") or ""
    ext = os.path.splitext(path)[1].lower()

    if kind == "markdown":
        return _read_text_file(path), "builtin-markdown"

    if kind == "code":
        raw = _read_text_file(path)
        lang = fmt.detect_source_language(path, raw[:20000])
        return _fence_for_code(raw, lang), "builtin-code"

    if kind == "text":
        if ext == ".rtf":
            return _rtf_to_text(_decode_bytes(open(path, "rb").read())), "builtin-rtf"
        return _read_text_file(path), "builtin-text"

    if kind == "sheet":
        if ext == ".csv":
            return _csv_fallback(path, ","), "builtin-csv"
        if ext == ".tsv":
            return _csv_fallback(path, "\t"), "builtin-csv"
        if ext in (".xlsx", ".xlsm", ".xltx", ".xltm"):
            return _xlsx_fallback(path), "builtin-xlsx"
        if ext == ".xlsb":
            return _xlsb_fallback(path), "builtin-xlsb"
        if ext in (".ods", ".ots"):
            return _odf_fallback(path), "builtin-odf"
        if ext in (".xls", ".et"):
            return ("# %s\n\n%s" % (os.path.basename(path),
                                   _extract_binary_strings(open(path, "rb").read()))), "builtin-legacy-ole"
        raise RuntimeError("不支持的表格格式：%s" % ext)

    if kind == "word":
        if ext in (".docx", ".docm", ".dotx", ".dotm"):
            return _docx_fallback(path), "builtin-docx"
        if ext in (".odt", ".ott"):
            return _odf_fallback(path), "builtin-odf"
        if ext in (".doc", ".wps"):
            return ("# %s\n\n%s" % (os.path.basename(path),
                                   _extract_binary_strings(open(path, "rb").read()))), "builtin-legacy-ole"
        raise RuntimeError("不支持的 Word 格式：%s" % ext)

    if kind == "slides":
        if ext in (".pptx", ".pptm", ".potx", ".potm", ".ppsx", ".ppsm"):
            return _pptx_fallback(path), "builtin-pptx"
        if ext in (".odp", ".otp"):
            return _odf_fallback(path), "builtin-odf"
        if ext in (".ppt", ".dps"):
            return ("# %s\n\n%s" % (os.path.basename(path),
                                   _extract_binary_strings(open(path, "rb").read()))), "builtin-legacy-ole"
        raise RuntimeError("不支持的演示文稿格式：%s" % ext)

    if kind == "pdf":
        return _pdf_builtin(path), "builtin-pdfplumber"

    if kind == "web":
        if ext in (".mhtml", ".mht"):
            return _mhtml_fallback(path), "builtin-mhtml"
        return _strip_html(_read_text_file(path)), "builtin-html"

    if kind == "ebook":
        if ext == ".epub":
            return _epub_fallback(path), "builtin-epub"
        if ext == ".fb2":
            return _fb2_fallback(path), "builtin-fb2"
        if ext == ".eml":
            return _eml_fallback(path), "builtin-eml"
        if ext == ".msg":
            raw = open(path, "rb").read()
            return _extract_binary_strings(raw), "builtin-msg"
        if ext in (".mobi", ".azw3"):
            raw = open(path, "rb").read()
            return ("# %s\n\n%s" % (os.path.basename(path), _extract_binary_strings(raw))), "builtin-mobi"
        raise RuntimeError("不支持的电子书/邮件格式：%s" % ext)

    if kind == "office":
        if ext == ".ofd":
            return _ofd_fallback(path), "builtin-ofd"
        if ext in (".vsdx", ".vsdm", ".vstx", ".vstm"):
            return _vsdx_fallback(path), "builtin-vsdx"
        if ext in (".pages", ".numbers", ".key"):
            return _iwork_fallback(path), "builtin-iwork"
        if ext in (".vsd", ".one", ".onepkg", ".pub"):
            raw = open(path, "rb").read()
            return ("# %s\n\n%s" % (os.path.basename(path), _extract_binary_strings(raw))), "builtin-legacy-ole"
        raise RuntimeError("不支持的办公文档格式：%s" % ext)

    if group == "data":
        if ext == ".ipynb":
            return _ipynb_fallback(path), "builtin-ipynb"
        if ext in (".csv",):
            return _csv_fallback(path, ","), "builtin-csv"
        if ext in (".tsv",):
            return _csv_fallback(path, "\t"), "builtin-csv"
        if ext in (".json", ".jsonl", ".ndjson"):
            raw = _read_text_file(path)
            if ext == ".json":
                try:
                    data = json.loads(raw)
                    raw = json.dumps(data, ensure_ascii=False, indent=2)
                except Exception:  # noqa: BLE001
                    pass
            return _fence_for_code(raw, "json"), "builtin-json"
        if ext in (".json5", ".jsonc"):
            return _fence_for_code(_read_text_file(path), "json5"), "builtin-json5"
        if ext in (".yaml", ".yml"):
            return _fence_for_code(_read_text_file(path), "yaml"), "builtin-yaml"
        if ext == ".toml":
            return _fence_for_code(_read_text_file(path), "toml"), "builtin-toml"
        if ext in (".mf",):
            return _fence_for_code(_read_text_file(path), "properties"), "builtin-properties"
        if ext in (".xml", ".xsl", ".xslt", ".xsd", ".xaml", ".xul", ".kml", ".svg",
                   ".mxml", ".xsml", ".wsdl", ".xlf", ".xliff", ".xbl", ".sxbl",
                   ".sitemap", ".gml", ".gpx", ".plist", ".slnx", ".targets",
                   ".vcproj", ".vcxproj", ".csproj", ".csxproj", ".vbproj",
                   ".dbproj", ".dproj", ".wxs", ".wixproj", ".lpi", ".lps",
                   ".rss", ".atom"):
            return _fence_for_code(_read_text_file(path), "xml"), "builtin-xml"
        raw = _read_text_file(path)
        lang = fmt.language_for_name(path) or "properties"
        return _fence_for_code(raw, lang), "builtin-config"

    raise RuntimeError("不支持的文档格式：%s" % (ext or "(none)"))


class DocConverter:
    """Resolve MarkItDown (preferred) and fall back to built-in parsers."""

    def __init__(self, search_paths: Optional[List[str]] = None) -> None:
        self._extra_paths = [p for p in (search_paths or []) if p]
        self._lock = threading.RLock()
        self._markitdown = None
        self._markitdown_error = ""
        self._markitdown_tried = False

    def _candidate_paths(self) -> List[str]:
        paths: List[str] = []
        env = os.environ.get("ZWIKI_MARKITDOWN_PATH") or os.environ.get("MARKITDOWN_PATH") or ""
        for part in env.split(os.pathsep):
            if part.strip():
                paths.append(part.strip())
        paths.extend(self._extra_paths)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for rel in ("tools/markitdown", "vendor/markitdown", "markitdown-py"):
            paths.append(os.path.join(root, rel))
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        paths.append(os.path.join(local, "zWiki-LF", "markitdown"))
        out: List[str] = []
        for p in paths:
            ap = os.path.abspath(os.path.expanduser(p))
            if os.path.isdir(ap) and ap not in out:
                out.append(ap)
        return out

    def _get_markitdown(self):
        with self._lock:
            if self._markitdown is not None:
                return self._markitdown
            if self._markitdown_tried:
                return None
            self._markitdown_tried = True
            for p in self._candidate_paths():
                if p not in sys.path:
                    sys.path.append(p)
            try:
                from markitdown import MarkItDown  # type: ignore
                self._markitdown = MarkItDown(enable_plugins=False)
            except Exception as exc:  # noqa: BLE001
                self._markitdown_error = str(exc)
                self._markitdown = None
            return self._markitdown

    def capabilities(self) -> Dict[str, Any]:
        md = self._get_markitdown()
        return {
            "engine": "markitdown" if md is not None else "builtin",
            "markitdown": md is not None,
            "markitdown_error": self._markitdown_error if md is None else "",
            "search_paths": self._candidate_paths(),
            "supported_exts": list(SUPPORTED_EXTS),
            "formats": [{"ext": k, **v} for k, v in SUPPORTED_FORMATS.items()],
            "groups": fmt.format_groups(),
            "summary": fmt.all_format_summary(),
            "highlight": highlight_capabilities(),
        }

    # Formats where MarkItDown adds real value (layout, tables, PDF text).
    # Code/text/config formats stay on the deterministic built-in path so
    # fenced code blocks and syntax languages are never lost.
    _MARKITDOWN_PREFER = {
        ".pdf", ".docx", ".docm", ".dotx", ".dotm", ".pptx", ".pptm",
        ".potx", ".potm", ".ppsx", ".ppsm", ".xlsx", ".xlsm", ".xltx",
        ".xltm", ".html", ".htm", ".epub", ".msg", ".ipynb", ".rss", ".atom",
    }

    def convert(self, path: str) -> Dict[str, Any]:
        key = fmt.format_key_for_name(path)
        info = fmt.format_info(path)
        if not key or not info:
            raise RuntimeError("不支持的文档格式：%s" % (os.path.splitext(path)[1].lower() or "(none)"))
        ext = os.path.splitext(path)[1].lower() or key
        warnings: List[str] = []
        text = ""
        converter = ""
        md = self._get_markitdown()
        use_md = bool(md is not None and key in self._MARKITDOWN_PREFER)
        if use_md:
            try:
                res = md.convert(path)
                text = (getattr(res, "text_content", None) or "").strip()
                converter = "markitdown"
                if not text:
                    warnings.append("MarkItDown 返回空内容，尝试内置解析器")
            except Exception as exc:  # noqa: BLE001
                warnings.append("MarkItDown 转换失败：%s" % exc)
        if not text:
            text, converter = fallback_convert(path)
            text = (text or "").strip()
        if not text:
            raise RuntimeError("未能从文档中提取出文本内容")
        truncated = False
        if len(text) > MAX_SOURCE_CHARS:
            text = text[:MAX_SOURCE_CHARS].rstrip()
            truncated = True
            warnings.append("内容超过 %d 字符，已截断" % MAX_SOURCE_CHARS)
        language = fmt.detect_source_language(path, text[:20000]) if info.get("kind") == "code" else (info.get("language") or "")
        return {
            "text": text,
            "converter": converter,
            "chars": len(text),
            "warnings": warnings,
            "truncated": truncated,
            "ext": ext,
            "format_key": key,
            "kind": info.get("kind") or "",
            "group": info.get("group") or "",
            "label": info.get("label") or key,
            "language": language,
        }


def file_sha256(path: str, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def available_roots(extra_roots: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Return convenient import roots (drives, user folders, configured paths)."""
    out: List[Dict[str, str]] = []
    seen: set = set()

    def add(path: str, kind: str, label: str) -> None:
        try:
            ap = os.path.abspath(path)
        except Exception:  # noqa: BLE001
            ap = path
        key = ap.lower()
        if key in seen or not os.path.exists(ap):
            return
        seen.add(key)
        out.append({"path": ap, "kind": kind, "label": label})

    if os.name == "nt":
        import string
        for letter in string.ascii_uppercase:
            root = letter + ":\\"
            if os.path.isdir(root):
                add(root, "drive", "%s 盘" % letter)
    home = os.path.expanduser("~")
    for sub, label in (("Documents", "文档"), ("Desktop", "桌面"), ("Downloads", "下载")):
        p = os.path.join(home, sub)
        if os.path.isdir(p):
            add(p, "folder", label)
    for p in extra_roots or []:
        add(p, "custom", os.path.basename(str(p).rstrip("\\/")) or str(p))
    return out


def scan_documents(roots: Iterable[str], include_exts: Optional[Iterable[str]] = None,
                   recursive: bool = True, max_files: int = DEFAULT_MAX_FILES,
                   max_file_mb: float = DEFAULT_MAX_FILE_MB,
                   ignore_dirs: Optional[Iterable[str]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Scan files without modifying anything. Returns (candidates, warnings)."""
    exts = set(fmt.normalize_ext_filter(include_exts))
    ignored = {d.lower() for d in (ignore_dirs or DEFAULT_IGNORE_DIRS)}
    max_bytes = int(max_file_mb * 1024 * 1024)
    warnings: List[str] = []
    files: List[Dict[str, Any]] = []

    for raw_root in roots:
        root = os.path.abspath(os.path.expanduser(str(raw_root).strip()))
        if not root or not os.path.exists(root):
            warnings.append("路径不存在：%s" % raw_root)
            continue
        if os.path.isfile(root):
            candidates = [(root, os.path.dirname(root), os.path.basename(root))]
        else:
            candidates = []
            if recursive:
                scan_cap = max_files * 80 + 5000
                for cur, dirs, names in os.walk(root, followlinks=False):
                    dirs[:] = sorted(d for d in dirs
                                     if d.lower() not in ignored and not os.path.islink(os.path.join(cur, d)))
                    for name in sorted(names):
                        candidates.append((os.path.join(cur, name), cur, name))
                    if len(candidates) >= scan_cap:
                        warnings.append("扫描达到安全上限，已提前停止：%s" % root)
                        break
            else:
                try:
                    for name in sorted(os.listdir(root)):
                        p = os.path.join(root, name)
                        if os.path.isfile(p):
                            candidates.append((p, root, name))
                except OSError as exc:
                    warnings.append("无法读取目录 %s：%s" % (root, exc))
        for full, parent, name in candidates:
            if len(files) >= max_files:
                warnings.append("已达到本次文件数上限 %d，剩余文件未扫描" % max_files)
                return files, warnings
            format_key = fmt.format_key_for_name(name)
            if not format_key or format_key not in exts:
                continue
            if name.startswith("~$"):
                continue
            try:
                st = os.stat(full)
            except OSError:
                continue
            if not os.path.isfile(full):
                continue
            if st.st_size > max_bytes:
                warnings.append("文件超过大小上限，已跳过：%s" % name)
                continue
            if st.st_size == 0:
                continue
            files.append({
                "path": full,
                "root": root,
                "name": name,
                "ext": format_key,
                "size": int(st.st_size),
                "mtime": int(st.st_mtime),
            })
    return files, warnings


def split_markdown_chunks(markdown: str, max_chars: int = MAX_CONTENT_CHARS) -> List[str]:
    """Split Markdown into page-sized chunks without breaking fenced code fences.

    Very long single lines (minified JSON/JS, base64 payloads) are split into
    hard pieces first so every chunk always stays under the storage limit.
    """
    text = (markdown or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not text:
        return [""]
    if max_chars < 4096:
        max_chars = 4096
    if len(text) <= max_chars:
        return [text]
    hard = max(4096, int(max_chars * 0.8))
    lines: List[str] = []
    for line in text.split("\n"):
        if len(line) <= hard:
            lines.append(line)
        else:
            for i in range(0, len(line), hard):
                lines.append(line[i:i + hard])
    chunks: List[str] = []
    cur: List[str] = []
    cur_len = 0
    open_fence = ""
    open_fence_line = ""
    for line in lines:
        add_len = len(line) + 1
        if cur and cur_len + add_len > max_chars:
            if open_fence:
                cur.append(open_fence)
            chunks.append("\n".join(cur))
            cur = []
            cur_len = 0
            if open_fence:
                # Re-open with the original fence line so continuation chunks
                # keep the language info string for syntax highlighting.
                cur.append(open_fence_line)
                cur_len = len(open_fence_line) + 1
        m = re.match(r"^(\s*)(`{3,})(.*)$", line)
        if m:
            marker = m.group(2)
            rest = m.group(3)
            if not open_fence:
                open_fence = marker
                open_fence_line = line
            elif marker == open_fence and not rest.strip():
                open_fence = ""
                open_fence_line = ""
        cur.append(line)
        cur_len += add_len
    if cur:
        chunks.append("\n".join(cur))
    return chunks or [text]


def _part_nav(parts: List[Dict[str, str]], current: int) -> str:
    items: List[str] = []
    for i, p in enumerate(parts, 1):
        if i == current:
            items.append("**%d**" % i)
        else:
            items.append("[%d](/wiki/%s)" % (i, quote(str(p["slug"]))))
    return "> **Parts · 分卷（%d）**：%s" % (len(parts), " · ".join(items))


class DocImportManager:
    """Background import jobs + document source registry for WikiService."""

    def __init__(self, service) -> None:
        self.svc = service
        self.cfg = service.cfg
        conv = self.cfg.get("convert") if isinstance(self.cfg.get("convert"), dict) else {}
        self.conv_cfg: Dict[str, Any] = dict(conv or {})
        extra_paths = self.conv_cfg.get("markitdown_paths") or []
        if isinstance(extra_paths, str):
            extra_paths = [p for p in extra_paths.split(os.pathsep) if p]
        if not isinstance(extra_paths, list):
            extra_paths = []
        self.converter = DocConverter([str(p) for p in extra_paths])
        self._jobs_lock = threading.RLock()
        self._jobs: Dict[int, threading.Thread] = {}
        self._cancel: Dict[int, bool] = {}

    # ------------------------------------------------------------- store rows
    def _ensure_schema(self) -> None:
        # WikiStore.init_schema() already created doc_sources/import_jobs during startup.
        return

    def capabilities(self) -> Dict[str, Any]:
        caps = self.converter.capabilities()
        caps.update({
            "default_max_files": DEFAULT_MAX_FILES,
            "default_max_file_mb": DEFAULT_MAX_FILE_MB,
            "max_content_chars": MAX_CONTENT_CHARS,
            "max_source_chars": MAX_SOURCE_CHARS,
            "max_page_parts": MAX_PAGE_PARTS,
            "roots": self.available_roots(),
            "ignore_dirs": list(DEFAULT_IGNORE_DIRS),
            "format_summary": fmt.all_format_summary(),
            "source_languages": list(fmt.SOURCE_LANGUAGES),
            "lingofuse_extensions": len(fmt.LINGOFUSE_EXTENSIONS),
        })
        return caps

    def available_roots(self) -> List[Dict[str, str]]:
        extra = self.conv_cfg.get("roots") or []
        if isinstance(extra, str):
            extra = [p for p in extra.split(";") if p.strip()]
        if not isinstance(extra, list):
            extra = []
        return available_roots([str(p) for p in extra])

    def stats(self) -> Dict[str, Any]:
        self._ensure_schema()
        total = self.svc.store.query_one("SELECT COUNT(*) AS n FROM doc_sources") or {"n": 0}
        by_status = self.svc.store.query(
            "SELECT status, COUNT(*) AS n FROM doc_sources GROUP BY status")
        by_ext = self.svc.store.query(
            "SELECT ext, COUNT(*) AS n FROM doc_sources GROUP BY ext ORDER BY n DESC")
        active = self.svc.store.query_one(
            "SELECT COUNT(*) AS n FROM import_jobs WHERE status IN ('queued','running')") or {"n": 0}
        docs_pages = self.svc.store.query_one(
            "SELECT COUNT(*) AS n FROM pages WHERE source = 'document'") or {"n": 0}
        last = self.svc.store.query_one("SELECT * FROM import_jobs ORDER BY id DESC LIMIT 1")
        return {
            "sources": int(total["n"]),
            "imported_pages": int(docs_pages["n"]),
            "active_jobs": int(active["n"]),
            "by_status": {r["status"]: int(r["n"]) for r in by_status},
            "by_ext": {r["ext"]: int(r["n"]) for r in by_ext},
            "last_job": self._job_row(last) if last else None,
            "converter": self.converter.capabilities()["engine"],
        }

    @staticmethod
    def _job_row(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not row:
            return None
        out = dict(row)
        for key in ("roots_json", "options_json"):
            try:
                out[key[:-5]] = json.loads(out.get(key) or "[]" if key == "roots_json" else out.get(key) or "{}")
            except Exception:  # noqa: BLE001
                out[key[:-5]] = [] if key == "roots_json" else {}
        return out

    def list_jobs(self, limit: int = 30) -> List[Dict[str, Any]]:
        self._ensure_schema()
        limit = max(1, min(int(limit or 30), 200))
        rows = self.svc.store.query("SELECT * FROM import_jobs ORDER BY id DESC LIMIT ?", (limit,))
        return [self._job_row(r) for r in rows if r]

    def get_job(self, job_id: int) -> Dict[str, Any]:
        self._ensure_schema()
        row = self.svc.store.query_one("SELECT * FROM import_jobs WHERE id = ?", (int(job_id),))
        if not row:
            raise KeyError("job not found: %s" % job_id)
        return self._job_row(row) or {}

    def list_sources(self, limit: int = 100, status: str = "", q: str = "") -> Dict[str, Any]:
        self._ensure_schema()
        limit = max(1, min(int(limit or 100), 500))
        where: List[str] = []
        params: List[Any] = []
        if status:
            where.append("status = ?")
            params.append(status)
        if q:
            like = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(filename LIKE ? ESCAPE '\\' OR path LIKE ? ESCAPE '\\' OR COALESCE(page_title,'') LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        w = (" WHERE " + " AND ".join(where)) if where else ""
        rows = self.svc.store.query(
            "SELECT * FROM doc_sources" + w + " ORDER BY updated_at DESC, id DESC LIMIT ?",
            tuple(params) + (limit,))
        total = self.svc.store.query_one("SELECT COUNT(*) AS n FROM doc_sources" + w, tuple(params)) or {"n": 0}
        sources: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                parts = json.loads(item.get("parts_json") or "[]")
                if not isinstance(parts, list):
                    parts = []
            except Exception:  # noqa: BLE001
                parts = []
            item["parts"] = parts
            item["parts_count"] = len(parts) or (1 if item.get("page_slug") else 0)
            sources.append(item)
        return {"sources": sources, "total": int(total["n"]), "limit": limit}

    def _update_job(self, job_id: int, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join("%s=?" % k for k in fields)
        try:
            self.svc.store.execute("UPDATE import_jobs SET " + cols + " WHERE id=?",
                                   tuple(fields.values()) + (int(job_id),))
        except Exception:  # noqa: BLE001
            pass

    def _upsert_source(self, path: str, values: Dict[str, Any]) -> None:
        values = dict(values)
        values["path"] = path
        existing = self.svc.store.query_one("SELECT id FROM doc_sources WHERE path = ?", (path,))
        keys = ["root", "path", "filename", "ext", "size", "mtime", "sha256", "status",
                "converter", "error", "page_slug", "page_title", "page_rev", "job_id",
                "relative_path", "parts_json", "updated_at"]
        if not values.get("parts_json"):
            values["parts_json"] = "[]"
        vals = [values.get(k) for k in keys]
        vals[-1] = now_iso()
        if existing:
            self.svc.store.execute(
                "UPDATE doc_sources SET " + ", ".join("%s=?" % k for k in keys) + " WHERE id=?",
                tuple(vals) + (int(existing["id"]),))
        else:
            self.svc.store.execute(
                "INSERT INTO doc_sources(" + ", ".join(keys) + ") VALUES(" +
                ",".join(["?"] * len(keys)) + ")", tuple(vals))

    # --------------------------------------------------------------- preview
    def preview(self, path: str) -> Dict[str, Any]:
        ap = os.path.abspath(path)
        if not os.path.isfile(ap):
            raise FileNotFoundError("文件不存在：%s" % path)
        key = fmt.format_key_for_name(ap)
        info = fmt.format_info(ap)
        if not key or not info:
            raise ValueError("不支持的文档格式：%s" % (os.path.splitext(ap)[1].lower() or "(none)"))
        res = self.converter.convert(ap)
        return {
            "path": ap, "filename": os.path.basename(ap), "ext": key,
            "size": os.path.getsize(ap), "converter": res["converter"],
            "chars": res["chars"], "warnings": res["warnings"],
            "label": res.get("label") or info.get("label") or key,
            "group": res.get("group") or info.get("group") or "",
            "kind": res.get("kind") or info.get("kind") or "",
            "language": res.get("language") or "",
            "markdown": res["text"][:20000],
            "truncated_preview": res["chars"] > 20000,
        }

    def preview_bytes(self, filename: str, data: bytes) -> Dict[str, Any]:
        key = fmt.format_key_for_name(filename)
        if not key:
            raise ValueError("不支持的文档格式：%s" % (os.path.splitext(filename)[1].lower() or "(none)"))
        ext = os.path.splitext(filename)[1].lower() or key
        tmpdir = tempfile.mkdtemp(prefix="zwiki-preview-")
        try:
            p = os.path.join(tmpdir, os.path.basename(filename) or ("document" + ext))
            with open(p, "wb") as f:
                f.write(data)
            return self.preview(p)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    # ------------------------------------------------------------------ jobs
    def create_job(self, roots: List[str], mode: str = "publish", category: str = "docs",
                   tags: Any = "", include_exts: Optional[List[str]] = None,
                   recursive: bool = True, max_files: int = DEFAULT_MAX_FILES,
                   max_file_mb: float = DEFAULT_MAX_FILE_MB, author: str = "zWiki DocImport",
                   upload: bool = False) -> Dict[str, Any]:
        self._ensure_schema()
        clean_roots: List[str] = []
        for r in roots or []:
            r = str(r or "").strip().strip('"')
            if r and r not in clean_roots:
                clean_roots.append(os.path.abspath(os.path.expanduser(r)))
        if not clean_roots:
            raise ValueError("至少需要一个文档路径、目录或网络共享地址")
        mode = (mode or "publish").strip().lower()
        if mode not in ("publish", "review"):
            raise ValueError("mode 只能是 publish 或 review")
        options = {
            "mode": mode,
            "category": (category or "docs").strip() or "docs",
            "tags": tags if isinstance(tags, list) else [t.strip() for t in re.split(r"[,，;；|]", str(tags or "")) if t.strip()],
            "include_exts": [str(e).strip() for e in (include_exts or []) if str(e).strip()] or list(SUPPORTED_EXTS),
            "recursive": bool(recursive),
            "max_files": max(1, min(int(max_files or DEFAULT_MAX_FILES), 100000)),
            "max_file_mb": max(0.1, min(float(max_file_mb or DEFAULT_MAX_FILE_MB), 2048.0)),
            "author": (author or "zWiki DocImport").strip()[:120],
            "upload": bool(upload),
        }
        job_id = self.svc.store.execute(
            " INSERT INTO import_jobs(status, roots_json, options_json, total, scanned, imported, updated,"
            " skipped, failed, current, message, created_at, finished_at)"
            " VALUES('queued', ?, ?, 0, 0, 0, 0, 0, 0, '', '', ?, '')",
            (json.dumps(clean_roots, ensure_ascii=False), json.dumps(options, ensure_ascii=False), now_iso()))
        self._cancel[job_id] = False
        t = threading.Thread(target=self._run_job, args=(job_id, clean_roots, options),
                             name="zwiki-docimport-%d" % job_id, daemon=True)
        with self._jobs_lock:
            self._jobs[job_id] = t
        t.start()
        return self.get_job(job_id)

    def cancel_job(self, job_id: int) -> Dict[str, Any]:
        self._cancel[int(job_id)] = True
        self._update_job(int(job_id), message="收到取消请求，当前文件完成后停止")
        return self.get_job(int(job_id))

    def wait_job(self, job_id: int, timeout: float = 120.0) -> Dict[str, Any]:
        with self._jobs_lock:
            t = self._jobs.get(int(job_id))
        if t is not None:
            t.join(timeout=timeout)
        return self.get_job(int(job_id))

    def _choose_title_slug(self, stem: str, parent_name: str, rel: str, sha: str, existing_slug: str = "") -> Tuple[str, str]:
        title = (stem or "document").strip()[:280]
        base_slug = slugify(title) or "document"
        if existing_slug:
            p = self.svc.store.query_one("SELECT title FROM pages WHERE slug = ?", (existing_slug,))
            return (p["title"] if p else title), existing_slug
        def taken(t: str, s: str) -> bool:
            row = self.svc.store.query_one(
                "SELECT slug FROM pages WHERE slug = ? OR lower(title) = lower(?)", (s, t))
            return row is not None
        candidates = [title]
        if parent_name:
            candidates.append("%s · %s" % (title, parent_name))
        if rel and rel != title:
            candidates.append("%s · %s" % (title, os.path.dirname(rel) or parent_name))
        for c in candidates:
            cs = slugify(c) or base_slug
            if not taken(c, cs):
                return c[:280], cs
        for i in range(2, 1000):
            c = "%s (%d)" % (title, i)
            cs = slugify(c) or (base_slug + "-%d" % i)
            if not taken(c, cs):
                return c[:280], cs
        return (title + " " + sha[:6])[:280], (base_slug + "-" + sha[:6])[:200]

    def _run_job(self, job_id: int, roots: List[str], opts: Dict[str, Any]) -> None:
        started = now_iso()
        self._update_job(job_id, status="running", started_at=started, message="正在扫描文档…")
        summary = {"total": 0, "scanned": 0, "imported": 0, "updated": 0, "skipped": 0, "failed": 0}
        try:
            files, warnings = scan_documents(
                roots, include_exts=opts.get("include_exts"), recursive=opts.get("recursive", True),
                max_files=int(opts.get("max_files") or DEFAULT_MAX_FILES),
                max_file_mb=float(opts.get("max_file_mb") or DEFAULT_MAX_FILE_MB),
                ignore_dirs=opts.get("ignore_dirs"))
            summary["total"] = len(files)
            self._update_job(job_id, total=len(files), message="发现 %d 个可转换文件" % len(files))
            if warnings:
                self.svc._log("doc_import", opts.get("author") or "zWiki DocImport", "document", "",
                              "扫描提示", "；".join(warnings)[:400])
            mode = opts.get("mode") or "publish"
            base_tags = opts.get("tags") or []
            category = opts.get("category") or "docs"
            author = opts.get("author") or "zWiki DocImport"
            for idx, f in enumerate(files):
                if self._cancel.get(job_id):
                    self._update_job(job_id, status="cancelled", finished_at=now_iso(),
                                     message="已取消（已处理 %d / %d）" % (summary["scanned"], len(files)))
                    return
                path = f["path"]
                name = f["name"]
                ext = f["ext"]
                summary["scanned"] += 1
                rel = os.path.relpath(path, f["root"]) if os.path.isdir(f["root"]) else name
                prev = None
                prev_parts: List[Dict[str, Any]] = []
                try:
                    self._update_job(job_id, current=rel[:300], scanned=summary["scanned"],
                                     message="正在转换 %d / %d：%s" % (idx + 1, len(files), name[:80]))
                    sha = file_sha256(path)
                    prev = self.svc.store.query_one("SELECT * FROM doc_sources WHERE path = ?", (path,))
                    if prev:
                        try:
                            loaded = json.loads(prev.get("parts_json") or "[]")
                            if isinstance(loaded, list):
                                prev_parts = [p for p in loaded if isinstance(p, dict) and p.get("slug")]
                        except Exception:  # noqa: BLE001
                            prev_parts = []
                    if prev and prev.get("sha256") == sha and prev.get("status") in ("imported", "queued"):
                        page_ok = False
                        if prev.get("page_slug"):
                            page = self.svc.store.query_one(
                                "SELECT slug, current_rev FROM pages WHERE slug = ?", (prev["page_slug"],))
                            if page:
                                if prev_parts:
                                    page_ok = all(
                                        self.svc.store.query_one("SELECT id FROM pages WHERE slug = ?", (str(p["slug"]),))
                                        is not None for p in prev_parts)
                                else:
                                    page_ok = True
                        if mode == "review" and prev.get("status") == "queued":
                            page_ok = True
                        if page_ok:
                            summary["skipped"] += 1
                            self._upsert_source(path, {
                                "root": f["root"], "filename": name, "ext": ext,
                                "size": f["size"], "mtime": f["mtime"], "sha256": sha,
                                "status": prev.get("status") or "imported",
                                "converter": prev.get("converter") or "", "error": "",
                                "page_slug": prev.get("page_slug") or "",
                                "page_title": prev.get("page_title") or "",
                                "page_rev": prev.get("page_rev") or 0,
                                "job_id": job_id, "relative_path": rel,
                                "parts_json": prev.get("parts_json") or "[]",
                            })
                            continue
                    conv = self.converter.convert(path)
                    md = conv["text"]
                    chunks = split_markdown_chunks(md)
                    extra_warnings = list(conv.get("warnings") or [])
                    if len(chunks) > MAX_PAGE_PARTS:
                        chunks = chunks[:MAX_PAGE_PARTS]
                        extra_warnings.append("内容超过 %d 页上限，已在第 %d 部分截断" % (MAX_PAGE_PARTS, MAX_PAGE_PARTS))
                    n = max(1, len(chunks))
                    key = conv.get("format_key") or ext
                    info = fmt.format_info(path) or {}
                    label = conv.get("label") or info.get("label") or str(key).lstrip(".").upper()
                    group = conv.get("group") or info.get("group") or ""
                    language = conv.get("language") or info.get("language") or ""
                    ext_token = str(key).lstrip(".").lower() or "file"
                    ext_low = os.path.splitext(name)[1].lower()
                    stem = name[:-len(ext_low)] if ext_low and name.lower().endswith(ext_low) else name
                    stem = (stem or "document").strip()[:240]
                    parent = os.path.basename(os.path.dirname(path))
                    existing_first = ""
                    if prev and prev.get("page_slug"):
                        if self.svc.store.query_one("SELECT slug FROM pages WHERE slug = ?", (prev["page_slug"],)):
                            existing_first = prev["page_slug"]
                    title1, slug1 = self._choose_title_slug(stem, parent, rel, sha, existing_first)
                    titles_slugs: List[Tuple[str, str]] = [(title1, slug1)]
                    for i in range(2, n + 1):
                        reuse_slug = ""
                        reuse_title = ""
                        if i <= len(prev_parts):
                            cand = str(prev_parts[i - 1].get("slug") or "")
                            if cand:
                                prow = self.svc.store.query_one("SELECT title FROM pages WHERE slug = ?", (cand,))
                                if prow:
                                    reuse_slug = cand
                                    reuse_title = prow["title"]
                        if reuse_slug:
                            titles_slugs.append((reuse_title, reuse_slug))
                        else:
                            pt = ("%s · Part %d/%d" % (title1, i, n))[:280]
                            t_i, s_i = self._choose_title_slug(pt, "", "", sha + ("-%d" % i), "")
                            titles_slugs.append((t_i, s_i))
                    parts_meta = [{"slug": s, "title": t} for t, s in titles_slugs]
                    tags = ["imported", ext_token]
                    if group:
                        tags.append(str(group))
                    if language:
                        tags.append(str(language).lower().replace(" ", "-"))
                    tags.append(str(label).replace(" ", "-"))
                    tags += [str(t) for t in base_tags]
                    cat = category
                    if cat in ("auto", ""):
                        cat = "code" if group == "code" else "docs"
                    now = now_iso()
                    converter_name = conv["converter"]
                    created_any = False
                    changed_any = False
                    page_slug, page_title, page_rev = slug1, title1, 0
                    for i, chunk in enumerate(chunks, 1):
                        title_i, slug_i = titles_slugs[i - 1]
                        body = chunk.rstrip()
                        if n > 1:
                            nav = _part_nav(parts_meta, i)
                            body = nav + "\n\n" + body + "\n\n---\n\n" + nav
                        footer = ("\n\n---\n\n> 本文由 zWiki-LF 文档转换中心自动生成：`%s` · 转换引擎 %s · %s"
                                  % (name, converter_name, now))
                        body = (body + footer).rstrip()
                        if len(body) > 500 * 1024:
                            body = body[:500 * 1024]
                        summary_txt = "由 %s 转换的 %s 文档 · %s 字" % (name, label, conv["chars"])
                        if n > 1:
                            summary_txt += " · 第 %d/%d 部分" % (i, n)
                        if mode == "review":
                            dkey = "doc:" + path.lower() + ":" + sha + ("" if n == 1 else (":part%d" % i))
                            r = self.svc.submit(
                                title=title_i, content=body, source="document-import", author=author,
                                summary=summary_txt, category=cat, tags=tags, url="",
                                dedupe_key=dkey, target_slug=slug_i, attach_mode="replace",
                                payload={"document": True, "filename": name, "ext": key,
                                         "sha256": sha, "converter": converter_name,
                                         "part": i, "parts": n, "language": language,
                                         "format_group": group, "runtime_rel": rel})
                            if not r.get("duplicate"):
                                created_any = True
                        else:
                            r = self.svc.save_page(
                                title=title_i, content=body, summary=summary_txt, author=author,
                                tags=tags, category=cat,
                                comment="document import (%s, %s)" % (name, converter_name),
                                source="document", slug=slug_i, force=True)
                            if i == 1:
                                page_slug, page_title, page_rev = r["slug"], r["title"], int(r["rev"])
                            created_any = created_any or bool(r.get("created"))
                            changed_any = changed_any or bool(r.get("changed"))
                    if mode == "review":
                        if created_any:
                            summary["imported"] += 1
                        else:
                            summary["skipped"] += 1
                        status = "queued"
                    else:
                        if existing_first:
                            if created_any or changed_any:
                                summary["updated"] += 1
                            else:
                                summary["skipped"] += 1
                        elif created_any:
                            summary["imported"] += 1
                        elif changed_any:
                            summary["updated"] += 1
                        else:
                            summary["skipped"] += 1
                        status = "imported"
                    if extra_warnings:
                        self.svc._log("doc_import", author, "document", page_slug,
                                      "导入提示：" + name, "；".join(extra_warnings)[:400])
                    self._upsert_source(path, {
                        "root": f["root"], "filename": name, "ext": ext,
                        "size": f["size"], "mtime": f["mtime"], "sha256": sha,
                        "status": status, "converter": converter_name,
                        "error": "；".join(extra_warnings)[:500],
                        "page_slug": page_slug, "page_title": page_title,
                        "page_rev": page_rev, "job_id": job_id, "relative_path": rel,
                        "parts_json": json.dumps(parts_meta, ensure_ascii=False),
                    })
                except Exception as exc:  # noqa: BLE001
                    summary["failed"] += 1
                    try:
                        self._upsert_source(path, {
                            "root": f["root"], "filename": name, "ext": ext,
                            "size": f["size"], "mtime": f["mtime"], "sha256": "",
                            "status": "failed", "converter": "", "error": str(exc)[:500],
                            "page_slug": (prev or {}).get("page_slug") or "",
                            "page_title": (prev or {}).get("page_title") or "",
                            "page_rev": int((prev or {}).get("page_rev") or 0), "job_id": job_id,
                            "relative_path": rel, "parts_json": (prev or {}).get("parts_json") or "[]",
                        })
                    except Exception:  # noqa: BLE001
                        pass
                self._update_job(
                    job_id, scanned=summary["scanned"], imported=summary["imported"],
                    updated=summary["updated"], skipped=summary["skipped"], failed=summary["failed"],
                    message="已处理 %d / %d：导入 %d · 更新 %d · 跳过 %d · 失败 %d" % (
                        summary["scanned"], len(files), summary["imported"], summary["updated"],
                        summary["skipped"], summary["failed"]))
            self._update_job(
                job_id, status="done", finished_at=now_iso(),
                scanned=summary["scanned"], imported=summary["imported"], updated=summary["updated"],
                skipped=summary["skipped"], failed=summary["failed"],
                message="完成：发现 %d · 导入 %d · 更新 %d · 跳过 %d · 失败 %d" % (
                    summary["total"], summary["imported"], summary["updated"],
                    summary["skipped"], summary["failed"]))
            self.svc._log("doc_import", author, "document", "",
                          "文档转换导入", "job=%d total=%d imported=%d updated=%d skipped=%d failed=%d" % (
                              job_id, summary["total"], summary["imported"], summary["updated"],
                              summary["skipped"], summary["failed"]))
        except Exception as exc:  # noqa: BLE001
            self._update_job(job_id, status="failed", finished_at=now_iso(),
                             message="任务异常：%s" % str(exc)[:400])
            self.svc._log("doc_import", "zWiki DocImport", "document", "", "转换任务失败", str(exc)[:300])
        finally:
            with self._jobs_lock:
                self._jobs.pop(int(job_id), None)
            self._cancel.pop(int(job_id), None)

    def save_uploads(self, uploads: List[Tuple[str, bytes]], mode: str = "publish",
                     category: str = "docs", tags: Any = "", author: str = "zWiki DocImport",
                     include_exts: Optional[List[str]] = None) -> Dict[str, Any]:
        """Persist uploaded files into the data dir and start a normal import job."""
        if not uploads:
            raise ValueError("没有收到上传文件")
        base = os.path.join(self.cfg.get("data_dir") or ".", "import_uploads")
        dest = os.path.join(base, time.strftime("upload-%Y%m%d-%H%M%S") + "-" +
                            hashlib.sha1(str(time.time()).encode()).hexdigest()[:6])
        os.makedirs(dest, exist_ok=True)
        paths: List[str] = []
        for filename, data in uploads:
            # Folder uploads carry a relative path (webkitRelativePath).  Keep the
            # directory hierarchy inside the staging folder so imported page
            # titles can use file/folder context, while rejecting traversal.
            rel_parts: List[str] = []
            for part in re.split(r"[\\/]+", (filename or "").replace("\\", "/")):
                part = part.strip()
                if not part or part in (".", ".."):
                    continue
                clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", part).strip() or "_"
                rel_parts.append(clean)
            if not rel_parts:
                rel_parts = ["document"]
            rel_parts = rel_parts[:16]
            safe_rel = os.path.join(*rel_parts)
            p = os.path.join(dest, safe_rel)
            parent = os.path.dirname(p)
            os.makedirs(parent, exist_ok=True)
            stem, ext = os.path.splitext(p)
            n = 2
            while os.path.exists(p):
                p = "%s-%d%s" % (stem, n, ext)
                n += 1
            with open(p, "wb") as f:
                f.write(data)
            paths.append(p)
        job = self.create_job([dest], mode=mode, category=category, tags=tags,
                              include_exts=include_exts or list(SUPPORTED_EXTS), recursive=True,
                              max_files=len(paths) + 5, author=author, upload=True)
        return job
