# -*- coding: utf-8 -*-
"""Web page mirror / crawler import into zWiki-LF.

Downloads a web page (and optionally linked pages up to a requested depth)
into a fully local copy stored under ``<data_dir>/media/webarchive/<job>/``:
images, videos, audio, stylesheets, icons and other media are fetched into
the local asset store, the HTML is rewritten to local URLs, and a Markdown
Wiki page is generated from the localized DOM.

Options:
  * ``include_links=False`` (default): every hyperlink is removed (anchor text
    kept, tag dropped); only local media links remain.
  * ``include_links=True, depth=N``: follow links up to N levels (1..3),
    download local copies of those pages and rewrite their links to local
    Wiki pages. Links that cannot be downloaded are stripped.
"""

from __future__ import annotations

import hashlib
import html as html_mod
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from .proto import ProtocolError, E_INVALID_ARGUMENT

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "param", "source", "track", "wbr"}
SKIP_TAGS = {"script", "noscript", "template"}
ASSET_TAGS = {
    "img": ["src", "data-src"],
    "source": ["src"],
    "video": ["src", "poster"],
    "audio": ["src"],
    "track": ["src"],
    "embed": ["src"],
    "object": ["data"],
    "input": ["src"],
}
DOWNLOADABLE_EXTS = (".pdf", ".zip", ".rar", ".7z", ".tar", ".gz", ".mp4", ".webm",
                     ".mkv", ".mp3", ".wav", ".ogg", ".m4a", ".doc", ".docx", ".xls",
                     ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".apk", ".exe")


class Node:
    __slots__ = ("tag", "attrs", "children", "text", "parent")

    def __init__(self, tag: str = "", attrs: Optional[Dict[str, str]] = None,
                 text: str = "", parent: Optional["Node"] = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: List["Node"] = []
        self.text = text
        self.parent = parent


class _DOMBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("__root__")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        node = Node(tag, {str(k).lower(): (" " if v is None else v) for k, v in attrs},
                    parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        node = Node(tag, {str(k).lower(): (" " if v is None else v) for k, v in attrs},
                    parent=self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(Node("#text", text=data, parent=self.stack[-1]))


def _parse_html(text: str) -> Node:
    b = _DOMBuilder()
    try:
        b.feed(text or "")
        b.close()
    except Exception:
        pass
    return b.root


def _esc_text(s: str) -> str:
    return html_mod.escape(s or "", quote=False)


def _esc_attr(s: str) -> str:
    return html_mod.escape(s or "", quote=True)


def _safe_name(name: str, default: str = "file") -> str:
    name = urllib.parse.unquote(str(name or "")).strip().replace("\\", "/")
    name = name.rsplit("/", 1)[-1].split("?", 1)[0].split("#", 1)[0]
    name = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", name).strip("._-")
    if not name:
        name = default
    if len(name) > 80:
        stem, ext = os.path.splitext(name)
        name = stem[:60] + (ext[:18] if ext else "")
    return name


def _is_http(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
        return p.scheme.lower() in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def _norm_url(base: str, href: str) -> str:
    try:
        href = (href or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            return ""
        u = urllib.parse.urljoin(base, href)
        u, _frag = urllib.parse.urldefrag(u)
        p = urllib.parse.urlparse(u)
        if p.scheme.lower() not in ("http", "https") or not p.netloc:
            return ""
        return urllib.parse.urlunparse(p)
    except Exception:
        return ""


class WebImportManager:
    def __init__(self, svc: Any, cfg: Dict[str, Any]):
        self.svc = svc
        self.cfg = cfg
        self.data_dir = cfg.get("data_dir") or os.path.join(cfg.get("root") or ".", "data")
        self.archive_root = os.path.join(self.data_dir, "media", "webarchive")
        os.makedirs(self.archive_root, exist_ok=True)

    # ------------------------------------------------------------- public
    def import_url(self, url: str, *, title: str = "", depth: int = 0,
                   include_links: bool = False, max_pages: int = 12,
                   category: str = "web", tags: Any = "", author: str = "zWiki WebImport",
                   review: bool = False, html: str = "", timeout_s: float = 20.0,
                   max_asset_mb: float = 80.0) -> Dict[str, Any]:
        url = (url or "").strip()
        if not url or not _is_http(url):
            raise ProtocolError(E_INVALID_ARGUMENT, "url must be an http(s) URL")
        if include_links:
            depth = max(1, min(3, int(depth or 1)))
        else:
            depth = 0
        max_pages = max(1, min(30, int(max_pages or 12)))
        job_id = time.strftime("%Y%m%d-%H%M%S-") + hashlib.sha1(
            (url + str(time.time())).encode("utf-8")).hexdigest()[:8]
        job_dir = os.path.join(self.archive_root, job_id)
        os.makedirs(os.path.join(job_dir, "assets"), exist_ok=True)
        ctx = {
            "job_id": job_id, "job_dir": job_dir, "timeout_s": max(3.0, min(90.0, float(timeout_s or 20))),
            "max_asset_bytes": int(max(1.0, min(1024.0, float(max_asset_mb or 80.0))) * 1024 * 1024),
            "include_links": bool(include_links), "depth": depth, "max_pages": max_pages,
            "assets": {}, "asset_bytes": 0, "errors": [], "pages": {}, "slugs": {},
            "queue": [], "fetched": 0, "deadline": time.time() + 180.0,
        }
        # breadth-first fetch of pages
        root_page = self._download_page(url, ctx, provided_html=html)
        if root_page is None:
            raise ProtocolError(E_INVALID_ARGUMENT, "failed to download page: %s" % url)
        pages_order: List[Dict[str, Any]] = [root_page]
        page_by_url = {url: root_page}
        root_page["level"] = 0

        # discover child pages up to depth
        frontier = [root_page]
        for level in range(1, depth + 1):
            if len(pages_order) >= max_pages:
                break
            next_frontier = []
            for pg in frontier:
                for link in pg["links"]:
                    if len(pages_order) >= max_pages:
                        break
                    child_url = _norm_url(pg["url"], link)
                    if not child_url or child_url in page_by_url:
                        continue
                    if self._looks_asset(child_url):
                        continue
                    child = self._download_page(child_url, ctx)
                    if child is None:
                        continue
                    child["level"] = level
                    page_by_url[child_url] = child
                    pages_order.append(child)
                    next_frontier.append(child)
            frontier = next_frontier
            if not frontier:
                break

        # localize pages & save to wiki (children first so parents can link to slugs)
        results = []
        used_titles = set()
        for pg in reversed(pages_order):
            slug_guess = self._title_for(pg, url, title, used_titles)
            res = self._localize_and_save(pg, ctx, page_by_url, slug_guess,
                                          category=category, tags=tags, author=author,
                                          review=review, title_override=title if pg["url"] == url else "")
            results.append(res)
        results.reverse()
        root_slug = results[0]["slug"] if results else ""
        meta = {
            "job_id": job_id, "source_url": url, "depth": depth,
            "include_links": bool(include_links), "pages": len(results),
            "assets": len(ctx["assets"]), "asset_bytes": ctx["asset_bytes"],
            "errors": ctx["errors"][:50], "pages_detail": results,
            "archive_url": "/media/webarchive/%s/index.html" % job_id,
        }
        try:
            with open(os.path.join(job_dir, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
        meta["ok"] = True
        meta["slug"] = root_slug
        meta["url"] = "/wiki/" + root_slug if root_slug else ""
        return meta

    # --------------------------------------------------------- downloading
    @staticmethod
    def _looks_asset(url: str) -> bool:
        path = urllib.parse.urlparse(url).path.lower()
        return path.endswith(DOWNLOADABLE_EXTS)

    def _fetch(self, url: str, timeout_s: float, max_bytes: int) -> Tuple[bytes, str, str]:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; zWiki-LF-WebImport/1.0)",
            "Accept": "*/*",
        })
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            ctype = resp.headers.get_content_type() or ""
            charset = resp.headers.get_content_charset() or ""
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError("file too large (> %d bytes)" % max_bytes)
            return data, ctype, charset

    def _download_page(self, url: str, ctx: Dict[str, Any], provided_html: str = "") -> Optional[Dict[str, Any]]:
        if time.time() > ctx["deadline"] or ctx["fetched"] >= ctx["max_pages"] * 2 + 5:
            return None
        if provided_html:
            raw = provided_html.encode("utf-8")
            ctype = "text/html"
            charset = "utf-8"
        else:
            try:
                raw, ctype, charset = self._fetch(url, ctx["timeout_s"], 16 * 1024 * 1024)
            except Exception as exc:  # noqa: BLE001
                ctx["errors"].append({"url": url, "error": "%s: %s" % (type(exc).__name__, exc)})
                return None
        if ctype and "html" not in ctype and "xml" not in ctype:
            ctx["errors"].append({"url": url, "error": "not html: " + ctype})
            return None
        enc = charset or self._sniff_charset(raw) or "utf-8"
        try:
            text = raw.decode(enc, errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")
        ctx["fetched"] += 1
        title_m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        page_title = html_mod.unescape(re.sub(r"\s+", " ", title_m.group(1)).strip()) if title_m else ""
        dom = _parse_html(text)
        links = self._collect_links(dom, url)
        return {"url": url, "html": text, "dom": dom, "title": page_title, "links": links}

    @staticmethod
    def _sniff_charset(raw: bytes) -> str:
        head = raw[:4096].decode("ascii", errors="ignore")
        m = re.search(r"charset=['\"]?([A-Za-z0-9_\-]+)", head, re.I)
        return m.group(1) if m else ""

    def _collect_links(self, dom: Node, base_url: str) -> List[str]:
        links: List[str] = []
        for n in self._walk(dom):
            if n.tag == "a" and n.attrs.get("href"):
                href = n.attrs.get("href", "").strip()
                if href and not href.startswith("#"):
                    links.append(href)
        return links

    @staticmethod
    def _walk(node: Node):
        for ch in node.children:
            if ch.tag == "#text":
                continue
            yield ch
            yield from WebImportManager._walk(ch)

    # -------------------------------------------------------- assets/css
    def _localize_asset(self, raw_url: str, base_url: str, ctx: Dict[str, Any],
                        referer: str = "") -> str:
        absu = _norm_url(base_url, raw_url)
        if not absu:
            return ""
        if absu in ctx["assets"]:
            return ctx["assets"][absu]
        try:
            data, ctype, _charset = self._fetch(absu, ctx["timeout_s"], ctx["max_asset_bytes"])
        except Exception as exc:  # noqa: BLE001
            ctx["errors"].append({"asset": absu, "error": "%s: %s" % (type(exc).__name__, exc)})
            return ""
        h = hashlib.sha1(absu.encode("utf-8")).hexdigest()[:12]
        name = _safe_name(urllib.parse.urlparse(absu).path)
        if "." not in name:
            ext = mimetypes.guess_extension(ctype or "") or ".bin"
            name += ext
        rel = "assets/%s_%s" % (h, name)
        dest = os.path.join(ctx["job_dir"], rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        # CSS: rewrite url(...) recursively
        if "css" in (ctype or "") or name.lower().endswith(".css"):
            css = data.decode("utf-8", errors="replace")
            css = self._rewrite_css(css, absu, ctx)
            data = css.encode("utf-8")
        with open(dest, "wb") as f:
            f.write(data)
        ctx["asset_bytes"] += len(data)
        local = "/media/webarchive/%s/%s" % (ctx["job_id"], rel)
        ctx["assets"][absu] = local
        return local

    def _rewrite_css(self, css: str, css_url: str, ctx: Dict[str, Any]) -> str:
        def repl(m):
            q = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            if not q or q.startswith("data:"):
                return m.group(0)
            local = self._localize_asset(q, css_url, ctx)
            return 'url("%s")' % local if local else "none"
        try:
            return re.sub(r"url\(\s*(?:'([^']+)'|\"([^\"]+)\"|([^)'\"]+))\s*\)",
                          repl, css, flags=re.I)
        except Exception:
            return css

    # ---------------------------------------------------- DOM processing
    def _process_dom(self, pg: Dict[str, Any], ctx: Dict[str, Any],
                     page_by_url: Dict[str, Dict[str, Any]]) -> Node:
        """Localize assets/links in-place and return processed DOM."""
        base_url = pg["url"]

        def process(node: Node):
            for child in list(node.children):
                if child.tag == "#text":
                    continue
                tag = child.tag
                if tag in SKIP_TAGS:
                    node.children.remove(child)
                    continue
                if tag == "base":
                    node.children.remove(child)
                    continue
                if tag == "meta" and str(child.attrs.get("http-equiv", "")).lower() == "refresh":
                    node.children.remove(child)
                    continue
                # assets
                if tag in ASSET_TAGS:
                    for attr in ASSET_TAGS[tag]:
                        val = child.attrs.get(attr)
                        if val:
                            local = self._localize_asset(val, base_url, ctx)
                            if local:
                                child.attrs[attr] = local
                            else:
                                child.attrs.pop(attr, None)
                if tag == "img" and child.attrs.get("srcset"):
                    parts = []
                    for item in child.attrs["srcset"].split(","):
                        seg = item.strip().split()
                        if not seg:
                            continue
                        local = self._localize_asset(seg[0], base_url, ctx)
                        if local:
                            parts.append(" ".join([local] + seg[1:]))
                    if parts:
                        child.attrs["srcset"] = ", ".join(parts)
                    else:
                        child.attrs.pop("srcset", None)
                if tag == "link":
                    rel = str(child.attrs.get("rel", "")).lower()
                    href = child.attrs.get("href")
                    if href and any(k in rel for k in ("stylesheet", "icon", "preload", "manifest")):
                        local = self._localize_asset(href, base_url, ctx)
                        if local:
                            child.attrs["href"] = local
                        else:
                            node.children.remove(child)
                            continue
                if tag == "style" and child.children:
                    for t in child.children:
                        if t.tag == "#text" and t.text:
                            t.text = self._rewrite_css(t.text, base_url, ctx)
                if child.attrs.get("style"):
                    child.attrs["style"] = self._rewrite_css(child.attrs["style"], base_url, ctx)
                if tag in ("iframe", "frame"):
                    # keep only local/embeddable empty frame or drop remote frames
                    src = child.attrs.get("src")
                    if src and _is_http(_norm_url(base_url, src)):
                        local = self._localize_asset(src, base_url, ctx) if self._looks_asset(_norm_url(base_url, src)) else ""
                        if local:
                            child.attrs["src"] = local
                        else:
                            child.attrs.pop("src", None)
                if tag == "a":
                    href = child.attrs.get("href", "")
                    absu = _norm_url(base_url, href)
                    if not href or href.strip().startswith("#"):
                        process(child)
                        continue
                    target = page_by_url.get(absu) if absu else None
                    if ctx["include_links"] and target is not None and target.get("slug"):
                        child.attrs["href"] = "/wiki/" + target["slug"]
                        child.attrs["data-webimport"] = "local-page"
                    elif absu and self._looks_asset(absu) and ctx["include_links"]:
                        local = self._localize_asset(absu, base_url, ctx)
                        if local:
                            child.attrs["href"] = local
                        else:
                            self._unwrap(child, node)
                    else:
                        # links not downloaded / link option disabled -> strip link, keep text
                        self._unwrap(child, node)
                        continue
                process(child)

        process(pg["dom"])
        return pg["dom"]

    @staticmethod
    def _unwrap(node: Node, parent: Node) -> None:
        try:
            idx = parent.children.index(node)
        except ValueError:
            return
        if node.children:
            for c in node.children:
                c.parent = parent
            parent.children[idx:idx + 1] = node.children
        else:
            parent.children.pop(idx)

    # --------------------------------------------------------- serialize
    @staticmethod
    def _serialize(node: Node) -> str:
        out: List[str] = []

        def emit(n: Node):
            if n.tag == "#text":
                out.append(_esc_text(n.text))
                return
            if n.tag == "__root__":
                for c in n.children:
                    emit(c)
                return
            attrs = "".join(' %s="%s"' % (k, _esc_attr(v)) for k, v in n.attrs.items())
            if n.tag in VOID_TAGS:
                out.append("<%s%s>" % (n.tag, attrs))
                return
            out.append("<%s%s>" % (n.tag, attrs))
            for c in n.children:
                emit(c)
            out.append("</%s>" % n.tag)

        emit(node)
        return "".join(out)

    # --------------------------------------------------------- markdown
    @staticmethod
    def _dom_to_markdown(dom: Node) -> str:
        lines: List[str] = []

        def text_of(n: Node) -> str:
            if n.tag == "#text":
                return n.text
            if n.tag in SKIP_TAGS or n.tag in ("style", "head"):
                return ""
            return "".join(text_of(c) for c in n.children)

        def inline(n: Node) -> str:
            if n.tag == "#text":
                return re.sub(r"\s+", " ", n.text)
            if n.tag in SKIP_TAGS or n.tag in ("style", "head"):
                return ""
            if n.tag == "br":
                return "\n"
            if n.tag == "img":
                alt = _esc_text(n.attrs.get("alt") or "image").replace("]", "\\]")
                src = n.attrs.get("src") or ""
                return "![%s](%s)" % (alt, src) if src else ""
            if n.tag in ("video", "audio"):
                src = n.attrs.get("src") or ""
                if not src:
                    for c in n.children:
                        if c.tag == "source" and c.attrs.get("src"):
                            src = c.attrs["src"]
                            break
                label = "视频" if n.tag == "video" else "音频"
                return ("[%s](%s)" % (label, src)) if src else ""
            if n.tag == "a":
                href = n.attrs.get("href") or ""
                inner = "".join(inline(c) for c in n.children).strip()
                if href and (href.startswith("/") or href.startswith("#")):
                    return "[%s](%s)" % (inner or href, href)
                return inner
            if n.tag == "code":
                return "`%s`" % text_of(n).strip()
            if n.tag in ("strong", "b"):
                inner = "".join(inline(c) for c in n.children).strip()
                return "**%s**" % inner if inner else ""
            if n.tag in ("em", "i"):
                inner = "".join(inline(c) for c in n.children).strip()
                return "*%s*" % inner if inner else ""
            return "".join(inline(c) for c in n.children)

        def block(n: Node, depth: int = 0):
            if n.tag == "#text":
                t = re.sub(r"\s+", " ", n.text).strip()
                if t:
                    lines.append(t)
                return
            tag = n.tag
            if tag in ("head", "script", "style", "noscript", "template", "svg", "nav", "footer"):
                return
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                lvl = int(tag[1])
                t = "".join(inline(c) for c in n.children).strip()
                if t:
                    lines.extend(["", ("#" * lvl) + " " + t, ""])
                return
            if tag == "p":
                t = "".join(inline(c) for c in n.children).strip()
                if t:
                    lines.extend([t, ""])
                return
            if tag == "img":
                t = inline(n).strip()
                if t:
                    lines.extend([t, ""])
                return
            if tag in ("video", "audio"):
                t = inline(n).strip()
                if t:
                    lines.extend([t, ""])
                return
            if tag == "li":
                t = "".join(inline(c) for c in n.children).strip()
                if t:
                    lines.append("%s- %s" % ("  " * depth, t))
                return
            if tag in ("ul", "ol"):
                for c in n.children:
                    block(c, depth + 1)
                lines.append("")
                return
            if tag == "pre":
                code = text_of(n).strip("\n")
                if code:
                    lines.extend(["", "```", code, "```", ""])
                return
            if tag == "blockquote":
                t = "".join(inline(c) for c in n.children).strip()
                if t:
                    lines.extend(["> " + t, ""])
                return
            if tag == "hr":
                lines.extend(["", "---", ""])
                return
            if tag == "table":
                rows = []
                for tr in WebImportManager._walk(n):
                    if tr.tag == "tr":
                        cells = [re.sub(r"\s+", " ", text_of(td)).strip()
                                 for td in tr.children if td.tag in ("td", "th")]
                        if cells:
                            rows.append(cells)
                if rows:
                    width = max(len(r) for r in rows)
                    rows = [r + [""] * (width - len(r)) for r in rows]
                    lines.append("")
                    lines.append("| " + " | ".join(rows[0]) + " |")
                    lines.append("| " + " | ".join(["---"] * width) + " |")
                    for r in rows[1:]:
                        lines.append("| " + " | ".join(r) + " |")
                    lines.append("")
                return
            if tag in ("div", "section", "article", "main", "header", "aside", "body", "html", "__root__", "center"):
                block_children = list(n.children)
                # if block contains only inline content, emit as paragraph
                block_tags = {"div", "section", "article", "main", "header", "aside",
                              "h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol",
                              "table", "pre", "blockquote", "hr", "body", "html", "__root__"}
                has_block = any(c.tag in block_tags for c in block_children)
                if not has_block:
                    t = "".join(inline(c) for c in block_children).strip()
                    if t:
                        lines.extend([t, ""])
                else:
                    for c in block_children:
                        block(c, depth)
                return
            t = "".join(inline(c) for c in n.children).strip()
            if t:
                lines.extend([t, ""])

        block(dom)
        text = "\n".join(lines)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        return text

    # ------------------------------------------------------- page saving
    @staticmethod
    def _title_for(pg: Dict[str, Any], root_url: str, root_title: str, used: set) -> str:
        t = (root_title if pg["url"] == root_url and root_title else pg.get("title") or "").strip()
        if not t:
            t = (pg.get("url") or "webpage").rstrip("/").rsplit("/", 1)[-1] or "webpage"
        t = re.sub(r"\s+", " ", t)[:80]
        base, i = t, 2
        while t in used:
            t = ("%s (%d)" % (base, i))[:80]
            i += 1
        used.add(t)
        return t

    def _localize_and_save(self, pg: Dict[str, Any], ctx: Dict[str, Any],
                           page_by_url: Dict[str, Dict[str, Any]], title: str,
                           *, category: str, tags: Any, author: str,
                           review: bool, title_override: str = "") -> Dict[str, Any]:
        dom = self._process_dom(pg, ctx, page_by_url)
        html_local = self._serialize(dom)
        src_url = pg["url"]
        hname = ("index.html" if pg.get("level") == 0
                 else "page-%s.html" % hashlib.sha1(src_url.encode("utf-8")).hexdigest()[:10])
        with open(os.path.join(ctx["job_dir"], hname), "w", encoding="utf-8") as f:
            f.write(html_local)
        md = self._dom_to_markdown(dom)
        archive_link = "/media/webarchive/%s/%s" % (ctx["job_id"], hname)
        header = "> 来源：[%s](%s) · 本地镜像：[%s](%s)\n\n" % (
            src_url, src_url, hname, archive_link)
        content = header + (md or "（页面无可提取的正文）")
        page_title = title_override.strip() if title_override else title
        slug = ""
        if review:
            sub = self.svc.submit(title=page_title, content=content, source="webimport",
                                  author=author, summary="网页镜像导入：%s" % src_url,
                                  category=category, tags=tags, url=src_url, kind="page")
            pg["slug"] = ""
            pg["submission"] = sub
            pg["title"] = page_title
            return {"title": page_title, "slug": "", "source_url": src_url,
                    "submission_id": sub.get("id") if isinstance(sub, dict) else None,
                    "review": True}
        saved = self.svc.save_page(title=page_title, content=content, summary="网页镜像导入：%s" % src_url,
                                   author=author, tags=tags, category=category,
                                   comment="webimport: %s" % src_url, source="webimport",
                                   force=True)
        page = saved.get("page") if isinstance(saved, dict) else None
        slug = str((page or {}).get("slug") or saved.get("slug") or "")
        ctx["slugs"][src_url] = slug
        pg["slug"] = slug
        pg["title"] = page_title
        return {"title": page_title, "slug": slug, "source_url": src_url, "review": False,
                "archive_url": archive_link}