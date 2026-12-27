# -*- coding: utf-8 -*-
"""Server-side syntax highlighting for every code fence in zWiki-LF.

Pygments is the primary engine (500+ lexers, BSD-2-Clause).  Some languages
covered by LingoFuse / Notepad++ do not have an upstream lexer yet (Beef, C3,
Cangjie, MoonBit, V, legacy Basic, AviSynth, KiXtart, HEX/S-record ...), so
this module maps them to the nearest mature lexer or runs a dependency-free
tokenizer that still colours comments, strings, numbers and keywords.  As a
result no imported source file is ever rendered as an unhighlighted blob.
"""

from __future__ import annotations

import html
import re
import threading
from typing import Any, Dict, Optional, Tuple

from . import formats as fmt

try:  # Pygments is shipped in the embedded runtime and listed in requirements.
    import pygments
    from pygments import highlight as _pygments_highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.util import ClassNotFound
    PYGMENTS_VERSION = getattr(pygments, "__version__", "")
except Exception:  # noqa: BLE001 - service still works with the fallback tokenizer
    PYGMENTS_VERSION = ""
    _pygments_highlight = None
    HtmlFormatter = None
    get_lexer_by_name = None
    ClassNotFound = Exception

# Tokens that are not direct Pygments aliases or need explicit routing.
_LEXER_ALIASES: Dict[str, str] = {
    "v": "",                 # handled by the custom tokenizer below
    "beef": "csharp",
    "c3": "c",
    "cangjie": "cpp",
    "moonbit": "rust",
    "freebasic": "vbnet",
    "purebasic": "vbnet",
    "inno": "ini",
    "asp": "html",
    "aspx": "html",
    "rc": "c",
    "txt2tags": "markdown",
    "asciidoc": "markdown",
    "textile": "markdown",
    "nncrontab": "properties",
    "ini": "properties",
    "conf": "properties",
    "cfg": "properties",
    "verilog": "verilog",
    "vhd": "vhdl",
    "tcl": "tcl",
    "vb": "vbnet",
    "vba": "vbnet",
    "vbs": "vbnet",
    "objc": "objective-c",
    "objectivec": "objective-c",
    "postscript": "postscript",
    "visualprolog": "prolog",
    "tsql": "tsql",
    "mssql": "tsql",
    "cmake": "cmake",
    "dockerfile": "docker",
    "makefile": "makefile",
}

# Keyword sets for languages whose upstream Pygments lexer is missing or too
# permissive.  The tokenizer still highlights comments/strings/numbers even
# when a language is not listed here.
_KEYWORDS: Dict[str, set] = {
    "v": set("""
        module import pub fn struct interface type enum union const mut shared atomic
        go spawn chan select match return if else for in as is none or and not true false
        break continue defer assert unsafe lock rlock sizeof typeof isreftype dump
        string int i8 i16 i32 i64 i128 u8 u16 u32 u64 u128 f32 f64 bool rune voidptr
    """.split()),
    "beef": set("""
        namespace using class struct interface enum public private protected internal static
        const readonly virtual override abstract sealed partial extern unsafe fixed
        if else for foreach while do switch case default break continue return
        true false null this base new delete stackalloc params ref out in is as typeof sizeof
        int int8 int16 int32 int64 uint8 uint16 uint32 uint64 float double bool char void var let
    """.split()),
    "c3": set("""
        module import fn let var const return if else for foreach while do switch case default
        break continue defer struct enum union fault bitstruct interface alias typedef
        macro inline public private extern true false null void any int i8 i16 i32 i64
        i128 uint u8 u16 u32 u64 u128 float double bool char string assert foreach_r dist
    """.split()),
    "cangjie": set("""
        package import class interface struct enum func init let var const static public private
        protected open abstract sealed override extend implement where if else for while do
        match case return break continue try catch finally throw true false null this super
        Int8 Int16 Int32 Int64 UInt8 UInt16 UInt32 UInt64 Float32 Float64 Bool Char String
        Array ArrayList HashMap HashSet Option Some None async await spawn
    """.split()),
    "moonbit": set("""
        package import pub priv let mut fn type struct enum trait impl match if else for while
        return break continue true false this self new as in is test async guard raise
        Int Int64 Double Bool Char String Bytes Array Map Set Option Result Unit
    """.split()),
    "freebasic": set("""
        dim as redim if then else elseif end select case for to step next while wend do loop
        until exit continue function sub declare byval byref shared static const integer long
        string double single byte ubyte short ushort ulongint boolean true false and or xor
        not mod print input open close type union enum pointer len sizeof
    """.split()),
    "purebasic": set("""
        Procedure EndProcedure If Else ElseIf EndIf Select Case Default EndSelect For To Step Next
        While Wend Repeat Until ForEach Return Break Continue Structure EndStructure Prototype
        Declare Global Protected Shared Static Define Dim NewList NewMap Macro EndMacro
        Integer Long String Float Double Byte Word Quad True False And Or Not XOr
    """.split()),
    "avisynth": set("""
        function return if else for while try catch global local true false last
        clip int float string bool array ConvertToYUV420 Trim Spline36Resize
    """.split()),
    "baan": set("""
        function main domain declaration table select from where order by group by if then else
        endif for while endwhile case endcase return long string double boolean tccomo
    """.split()),
    "escript": set("""
        program function var const if else for while do return begin end and or not
        integer string real boolean true false
    """.split()),
    "gui4cli": set("""
        WIN LOAD LISTVIEW TREEVIEW TAB MENU BUTTON EDIT TEXT LABEL COMBO BOX EVENT
        IF ELSE ENDIF FOR ENDFOR WHILE ENDWHILE CALL FUNCTION ENDFUNCTION
    """.split()),
    "hollywood": set("""
        Function EndFunction If Else ElseIf EndIf For To Step Next In While Wend Repeat Until
        Switch Case Default EndSwitch Return Break Continue Local Global Const
        Do Begin End Table List String Number True False Nil And Or Not
    """.split()),
    "kix": set("""
        IF ELSE ENDIF SELECT CASE ENDSELECT FOR TO STEP NEXT EACH IN WHILE LOOP UNTIL
        DO FUNCTION ENDFUNCTION RETURN EXIT BREAK DIM GLOBAL REDIM
        AND OR NOT TRUE FALSE NULL
    """.split()),
    "mmixal": set("""
        LOC GREG IS SET PUT BYTE WYDE TETRA OCTA PREFIX END
        ADD SUB MUL DIV CMP NEG SL SR AND OR XOR
    """.split()),
    "oscript": set("""
        function end if else elseif endif for to step next while repeat until
        break continue return local var const true false null
        integer string real boolean list record object
    """.split()),
    "tehex": set("""
        BYTE WORD LONG DATA END RESET ORG
    """.split()),
    "text": set(),
    "textile": set("""
        h1 h2 h3 h4 h5 h6 p bq pre code note table div span
    """.split()),
    "asciidoc": set("""
        include image link table NOTE TIP IMPORTANT WARNING CAUTION
    """.split()),
    "rst": set("""
        toctree code include image note warning important tip
    """.split()),
}

# Languages that have no lexer and no custom keyword list still get tokenized
# by the generic scanner below.
_CUSTOM_FALLBACK_LANGS = {
    "v", "beef", "c3", "cangjie", "moonbit", "freebasic", "purebasic",
    "avisynth", "baan", "escript", "gui4cli", "hollywood", "kix", "mmixal",
    "oscript", "tehex", "ihex", "srec", "textile", "asciidoc",
}

_CACHE_LOCK = threading.RLock()
_LEXER_CACHE: Dict[str, Any] = {}

_ESCAPE_TOKEN = re.compile(
    r"(?P<comment>/\*[\s\S]*?\*/|//[^\n]*|#[^\n]*|--[^\n]*|;[^\n]*|\(\*[\s\S]*?\*\))"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)"
    r"|(?P<number>0x[0-9A-Fa-f_]+|0b[01_]+|0o[0-7_]+|\b\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?\b)"
    r"|(?P<ident>[A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff][\w]*|[$][A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def _safe_lang_token(lang: str) -> str:
    raw = (lang or "").strip().lower()
    raw = re.sub(r"^language-", "", raw)
    raw = raw.strip("{}").strip()
    raw = re.sub(r"[^a-z0-9_+#.-]+", "-", raw).strip("-.")
    return raw or "text"


def canonical_language(lang: str) -> str:
    token = _safe_lang_token(lang)
    if not token:
        return "text"
    # Direct extension form (.py) or catalog key.
    if token.startswith("."):
        info = fmt.format_info("x" + token)
        if info and info.get("language"):
            return str(info["language"])
    if token in fmt.LANGUAGE_ALIASES:
        return fmt.LANGUAGE_ALIASES[token]
    if token in fmt.LANGUAGE_LABELS:
        return token
    # Common Pygments aliases that are not in the catalog.
    pyg_aliases = {
        "c++": "cpp", "c#": "csharp", "f#": "fsharp", "vb.net": "vbnet",
        "js": "javascript", "ts": "typescript", "py": "python",
        "sh": "bash", "ps1": "powershell", "yml": "yaml", "md": "markdown",
        "objectivec": "objective-c", "systemverilog": "verilog",
        "text": "text", "plaintext": "text", "txt": "text",
    }
    return pyg_aliases.get(token, token)


def _get_lexer(lang: str):
    if not PYGMENTS_VERSION or get_lexer_by_name is None:
        return None
    canonical = canonical_language(lang)
    alias = _LEXER_ALIASES.get(canonical, fmt.LANGUAGE_PYGMENTS.get(canonical, canonical))
    if canonical in _CUSTOM_FALLBACK_LANGS and canonical != "beef":
        # Custom keyword tokenizer gives predictable highlighting for the
        # languages that upstream Pygments does not ship yet.
        if canonical in ("ihex", "srec", "tehex"):
            return None
        if canonical not in ("v", "beef", "c3", "cangjie", "moonbit", "freebasic", "purebasic"):
            return None
        if canonical in ("beef", "c3", "cangjie", "moonbit", "freebasic", "purebasic"):
            pass  # mapped to mature aliases above
        else:
            return None
    alias = _LEXER_ALIASES.get(canonical, alias)
    if not alias:
        return None
    with _CACHE_LOCK:
        if alias in _LEXER_CACHE:
            return _LEXER_CACHE[alias]
        try:
            lexer = get_lexer_by_name(alias, stripnl=False, ensurenl=False)
        except Exception:  # noqa: BLE001
            lexer = None
        _LEXER_CACHE[alias] = lexer
        return lexer


def _generic_highlight(code: str, lang: str) -> str:
    """Always-highlight fallback: comments, strings, numbers and keywords."""
    keywords = _KEYWORDS.get(canonical_language(lang), set())
    out = []
    pos = 0
    text = code or ""
    for m in _ESCAPE_TOKEN.finditer(text):
        if m.start() > pos:
            out.append(html.escape(text[pos:m.start()]))
        kind = m.lastgroup
        val = html.escape(m.group(0))
        if kind == "comment":
            out.append('<span class="c1">%s</span>' % val)
        elif kind == "string":
            out.append('<span class="s">%s</span>' % val)
        elif kind == "number":
            out.append('<span class="m">%s</span>' % val)
        elif kind == "ident":
            raw = m.group(0)
            stripped = raw[1:] if raw.startswith("$") else raw
            if stripped in keywords:
                out.append('<span class="k">%s</span>' % val)
            elif text[m.end():m.end() + 1] == "(":
                out.append('<span class="nf">%s</span>' % val)
            else:
                out.append(val)
        else:
            out.append(val)
        pos = m.end()
    if pos < len(text):
        out.append(html.escape(text[pos:]))
    return "".join(out)


def _pygments_html(code: str, lexer) -> str:
    formatter = HtmlFormatter(nowrap=True)
    rendered = _pygments_highlight(code or "", lexer, formatter)
    return rendered.rstrip("\n")


def _token_html(code: str, lang: str) -> Tuple[str, str]:
    """Return (html, engine) for code, guaranteeing highlighted output."""
    canonical = canonical_language(lang)
    lexer = _get_lexer(canonical)
    if lexer is not None:
        try:
            return _pygments_html(code, lexer), "pygments:" + lexer.aliases[0] if getattr(lexer, "aliases", None) else "pygments"
        except Exception:  # noqa: BLE001
            pass
    return _generic_highlight(code, canonical), "fallback"


def highlight_code(code: str, lang: str = "") -> str:
    """Return an accessible highlighted code block (header + pre/code)."""
    canonical = canonical_language(lang)
    body, engine = _token_html(code, canonical)
    safe_lang = _safe_lang_token(canonical)
    label = fmt.language_label(canonical)
    return (
        '<div class="code-block hljs" data-lang="%s" data-highlight="%s">'
        '<div class="code-head"><span class="code-lang">%s</span></div>'
        '<pre><code class="language-%s">%s</code></pre></div>'
    ) % (html.escape(safe_lang, quote=True), html.escape(engine, quote=True),
         html.escape(label), html.escape(safe_lang, quote=True), body)


def highlight_for_markdown(code: str, lang: str = "") -> str:
    """Convenience callback for markdown renderers (returns highlighted inner HTML)."""
    canonical = canonical_language(lang)
    body, _engine = _token_html(code, canonical)
    return body


def highlight_capabilities() -> Dict[str, Any]:
    supported = 0
    if PYGMENTS_VERSION and get_lexer_by_name is not None:
        for token in set(list(fmt.SOURCE_LANGUAGES) + list(_CUSTOM_FALLBACK_LANGS)):
            if _get_lexer(token) is not None:
                supported += 1
    return {
        "engine": "pygments" if PYGMENTS_VERSION else "builtin-fallback",
        "version": PYGMENTS_VERSION,
        "native_lexers": supported,
        "fallback_tokenizer": True,
        "guarantee": "every code fence is highlighted (Pygments alias or built-in tokenizer)",
    }


def supported_language_matrix() -> Dict[str, str]:
    """For tests/diagnostics: canonical language -> selected engine."""
    out: Dict[str, str] = {}
    for token in sorted(set(list(fmt.SOURCE_LANGUAGES) + list(_CUSTOM_FALLBACK_LANGS))):
        lexer = _get_lexer(token)
        out[token] = ("pygments:" + getattr(lexer, "name", "")) if lexer is not None else "fallback"
    return out