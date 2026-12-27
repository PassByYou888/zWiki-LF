# -*- coding: utf-8 -*-
"""Markdown rendering for zWiki-LF pages.

Uses markdown-it-py (CommonMark + tables + strikethrough) with raw HTML
disabled, then resolves wiki links written as ``[[Page title]]`` or
``[[Page title|label]]``.  The resolver decides whether the target page
exists so missing links render as "create this page" links.
"""

from __future__ import annotations

import html
import re
from typing import Callable, Optional
from urllib.parse import quote

from markdown_it import MarkdownIt

from .highlight import highlight_code

_WIKILINK_RE = re.compile(r"\[\[([^\[\]\|\n]{1,160})(?:\|([^\[\]\n]{1,160}))?\]\]")
_TAG_RE = re.compile(r"<[^>]+>")


def _render_fence(tokens, idx, options, env):
    token = tokens[idx]
    info = (token.info or "").strip()
    lang = info.split()[0] if info else "text"
    code = token.content or ""
    if code.endswith("\n"):
        code = code[:-1]
    return highlight_code(code, lang) + "\n"


def _make_md() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.renderer.rules["fence"] = _render_fence
    return md


_MD = _make_md()


def slugify(title: str) -> str:
    """Turn a page title into a URL-safe slug (keeps CJK letters)."""
    import unicodedata

    s = unicodedata.normalize("NFKC", title or "").strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", s)
    s = re.sub(r"[\s_]+", "-", s).strip("-")
    return s or "page"


def extract_wikilinks(text: str):
    """Return the list of page titles referenced by ``[[...]]`` in *text*."""
    out = []
    for m in _WIKILINK_RE.finditer(text or ""):
        t = (m.group(1) or "").strip()
        if t and t not in out:
            out.append(t)
    return out


def strip_markdown(text: str, limit: int = 160) -> str:
    """Plain-text excerpt for search results and meta descriptions."""
    s = _WIKILINK_RE.sub(lambda m: (m.group(2) or m.group(1)), text or "")
    s = _TAG_RE.sub(" ", _MD.render(s))
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def render_markdown(text: str, resolver: Optional[Callable[[str], Optional[str]]] = None) -> str:
    """Render markdown to HTML with wiki links resolved.

    *resolver* receives a link target title and returns the existing slug or
    ``None`` when the page does not exist yet.
    """
    raw = _MD.render(text or "")

    def _link(m: re.Match) -> str:
        target = (m.group(1) or "").strip()
        label = (m.group(2) or target).strip()
        slug = slugify(target)
        exists = True
        if resolver is not None:
            try:
                exists = bool(resolver(target))
            except Exception:  # noqa: BLE001
                exists = False
        if exists:
            href = "/wiki/" + quote(slug)
            cls = "wikilink"
        else:
            href = "/new?title=" + quote(target)
            cls = "wikilink wikilink-missing"
        return '<a class="%s" href="%s">%s</a>' % (cls, html.escape(href, quote=True), html.escape(label))

    return _WIKILINK_RE.sub(_link, raw)