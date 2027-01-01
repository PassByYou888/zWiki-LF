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


_WIKILINK_RE = re.compile(r"\[\[([^\[\]\|\n]{1,160})(?:\|([^\[\]\n]{1,160}))?\]\]")
_MEDIA_RE = re.compile(r"!(video|audio)\[([^\]\n]*)\]\(([^)\n]+)\)")
_TAG_RE = re.compile(r"<[^>]+>")


def _render_fence(tokens, idx, options, env):
    token = tokens[idx]
    info = (token.info or "").strip()
    lang = info.split()[0] if info else "text"
    cls = ' class="language-%s"' % html.escape(lang, quote=True) if lang and lang != "text" else ""
    code = token.content or ""
    if code.endswith("\n"):
        code = code[:-1]
    return "<pre><code%s>%s</code></pre>\n" % (cls, html.escape(code))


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
    s = _MEDIA_RE.sub(lambda m: (m.group(2) or ""), text or "")
    s = _WIKILINK_RE.sub(lambda m: (m.group(2) or m.group(1)), s)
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
    # Media embeds: !video[title](url) / !audio[title](url) become native HTML5
    # players (raw HTML stays disabled for everything else).
    placeholders = {}

    def _stash_media(m: re.Match) -> str:
        kind = m.group(1)
        label = (m.group(2) or "").strip()
        src = (m.group(3) or "").strip()
        if not (src.startswith("/") or src.startswith("http://") or src.startswith("https://")):
            return m.group(0)
        token = "ZWIKILIBMEDIA%dTOKEN" % len(placeholders)
        if kind == "video":
            player = ('<video class="md-video-player" controls playsinline preload="metadata" '
                      'src="%s" title="%s"></video>') % (
                          html.escape(src, quote=True), html.escape(label, quote=True))
            cap = label or "视频"
        else:
            player = ('<audio class="md-audio-player" controls preload="metadata" '
                      'src="%s" title="%s"></audio>') % (
                          html.escape(src, quote=True), html.escape(label, quote=True))
            cap = label or "音频"
        caption = ("<figcaption>%s</figcaption>" % html.escape(cap)) if cap else ""
        placeholders[token] = '<figure class="md-media md-%s">%s%s</figure>' % (kind, player, caption)
        return "\n\n" + token + "\n\n"

    pre = _MEDIA_RE.sub(_stash_media, text or "")
    raw = _MD.render(pre)
    for token, snippet in placeholders.items():
        raw = raw.replace("<p>" + token + "</p>", snippet)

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