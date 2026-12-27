# -*- coding: utf-8 -*-
"""Format and source-language catalog for zWiki-LF document import.

The catalog intentionally covers three overlapping worlds:

* everyday and office documents (OOXML, OpenDocument, legacy Office, WPS,
  iWork, OFD, Visio, email, ebooks, PDF, plain text and config files);
* every source extension known to the Notepad++ language model
  (``langs.model.xml`` in standard Notepad++ installations, 95 languages);
* every language binding shipped by LingoFuse (native and JSON ABI targets,
  from Ada-style classics to C3, Beef, Cangjie, Koka, MoonBit and Zig).

The module is dependency-free so it can be used by the service, importer,
CLI and tests without optional conversion packages installed.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

GROUP_LABELS: Dict[str, str] = {
    "office": "Office 与办公文档",
    "ebook": "电子书与邮件",
    "text": "文本与 Markdown",
    "data": "数据、配置与标记",
    "web": "网页",
    "code": "源代码",
}
GROUP_ORDER = ("office", "ebook", "text", "data", "web", "code")

# (language id, display label, pygments alias or "", extensions, lingofuse)
# Every extension listed by Notepad++ langs.model.xml is represented here or
# in one of the non-code groups below.
_SOURCE_LANGUAGE_SPECS: List[Tuple[str, str, str, List[str], bool]] = [
    ("actionscript", "ActionScript", "actionscript", ["as", "mx"], False),
    ("ada", "Ada", "ada", ["ada", "ads", "adb"], False),
    ("asm", "Assembly (NASM/YASM/FASM/MASM)", "nasm", ["asm", "s", "nasm", "yasm", "fasm"], False),
    ("asn1", "ASN.1", "asn1", ["mib", "asn", "asn1"], False),
    ("asp", "ASP / ASP.NET", "html", ["asp", "aspx"], False),
    ("autoit", "AutoIt", "autoit", ["au3"], False),
    ("avisynth", "AviSynth", "", ["avs", "avsi"], False),
    ("baan", "Baan / Infor LN 4GL", "", ["bc", "cln"], False),
    ("bash", "Bash / Shell", "bash", ["bash", "sh", "bsh", "csh", "zsh", "fish", "ksh"], False),
    ("bash", "Bash / Shell", "bash", ["bash_profile", "bashrc", "profile"], False),
    ("batch", "Windows Batch", "batch", ["bat", "cmd", "nt"], False),
    ("beef", "Beef", "csharp", ["bf"], True),
    ("blitzbasic", "BlitzBasic", "blitzbasic", ["bb"], False),
    ("c", "C", "c", ["c", "h", "lex"], True),
    ("c3", "C3", "c", ["c3", "c3i", "c3t"], True),
    ("cmake", "CMake", "cmake", ["cmake"], False),
    ("cangjie", "Cangjie", "cpp", ["cj"], True),
    ("cobol", "COBOL", "cobol", ["cbl", "cbd", "cdb", "cdc", "cob", "cpy", "copy", "lst"], False),
    ("coffeescript", "CoffeeScript", "coffeescript", ["coffee", "litcoffee"], False),
    ("cpp", "C++", "cpp", ["cpp", "cxx", "cc", "hh", "hpp", "hxx", "ino", "ipp", "tpp"], True),
    ("crystal", "Crystal", "crystal", ["cr"], True),
    ("csharp", "C#", "csharp", ["cs", "csx"], True),
    ("csound", "Csound", "csound", ["orc", "sco", "csd"], False),
    ("css", "CSS", "css", ["css", "scss", "sass", "less"], False),
    ("d", "D", "d", ["d", "di"], True),
    ("dart", "Dart", "dart", ["dart"], True),
    ("diff", "Diff / Patch", "diff", ["diff", "patch"], False),
    ("docker", "Dockerfile", "docker", ["dockerfile"], False),
    ("elixir", "Elixir", "elixir", ["ex", "exs"], True),
    ("elm", "Elm", "elm", ["elm"], False),
    ("erlang", "Erlang", "erlang", ["erl", "hrl"], True),
    ("escript", "EScript", "", ["src", "em"], False),
    ("forth", "Forth", "forth", ["forth", "fth"], False),
    ("fortran", "Fortran", "fortran", ["f", "for", "f77", "f90", "f95", "f2k", "f23"], True),
    ("freebasic", "FreeBASIC", "vbnet", ["bas", "bi"], False),
    ("fsharp", "F#", "fsharp", ["fs", "fsi", "fsx"], True),
    ("gdscript", "GDScript", "gdscript", ["gd"], False),
    ("gleam", "Gleam", "gleam", ["gleam"], True),
    ("go", "Go", "go", ["go"], True),
    ("groovy", "Groovy / Gradle", "groovy", ["groovy", "gradle", "gvy"], False),
    ("gui4cli", "GUI4Cli", "", ["gui"], False),
    ("haskell", "Haskell", "haskell", ["hs", "lhs", "las"], True),
    ("hollywood", "Hollywood", "", ["hws"], False),
    ("haxe", "Haxe", "haxe", ["hx", "hxml"], False),
    ("inno", "Inno Setup", "ini", ["iss"], False),
    ("java", "Java", "java", ["java"], True),
    ("javascript", "JavaScript", "javascript", ["js", "mjs", "cjs", "jsm", "jsx", "es6"], True),
    ("julia", "Julia", "julia", ["jl"], True),
    ("jsp", "JSP", "jsp", ["jsp"], False),
    ("kix", "KiXtart", "", ["kix"], False),
    ("koka", "Koka", "koka", ["kk", "kki"], True),
    ("kotlin", "Kotlin", "kotlin", ["kt", "kts"], True),
    ("latex", "LaTeX / TeX", "latex", ["tex", "sty", "cls"], False),
    ("lean", "Lean 4", "lean", ["lean"], True),
    ("lisp", "Common Lisp", "lisp", ["lsp", "lisp", "el"], False),
    ("lua", "Lua / Luau", "lua", ["lua", "luau"], True),
    ("makefile", "Makefile", "makefile", ["mak", "mk"], False),
    ("matlab", "MATLAB", "matlab", ["m"], False),
    ("moonbit", "MoonBit", "rust", ["mbt"], True),
    ("mmixal", "MMIXAL", "", ["mms"], False),
    ("nim", "Nim", "nim", ["nim", "nims", "nimble"], True),
    ("nncrontab", "nnCron Tab", "properties", ["tab", "spf"], False),
    ("nsis", "NSIS", "nsis", ["nsi", "nsh"], False),
    ("objective-c", "Objective-C", "objective-c", ["mm"], False),
    ("ocaml", "OCaml", "ocaml", ["ml", "mli"], True),
    ("odin", "Odin", "odin", ["odin"], True),
    ("oscript", "OScript", "", ["osx"], False),
    ("pascal", "Pascal / Delphi / Lazarus", "pascal", ["pas", "pp", "p", "inc", "lpr", "dpr", "dpk", "lfm", "dfm", "fmx"], True),
    ("perl", "Perl", "perl", ["pl", "pm", "plx", "t"], True),
    ("php", "PHP", "php", ["php", "php3", "php4", "php5", "phps", "phpt", "phtml"], True),
    ("powershell", "PowerShell", "powershell", ["ps1", "psm1", "psd1"], False),
    ("prolog", "Prolog / Visual Prolog", "prolog", ["pro", "cl", "i", "pack", "ph"], False),
    ("protobuf", "Protocol Buffers", "protobuf", ["proto"], False),
    ("purebasic", "PureBasic", "vbnet", ["pb", "pbi"], False),
    ("python", "Python", "python", ["py", "pyw", "pyx", "pxd", "pxi", "pyi"], True),
    ("r", "R", "r", ["r", "rmd", "splus"], True),
    ("raku", "Raku", "raku", ["raku", "rakumod", "rakudoc", "rakutest", "p6", "pm6", "pod6", "t6"], False),
    ("rebol", "REBOL", "rebol", ["r2", "r3", "reb"], False),
    ("rc", "Windows Resource Script", "c", ["rc"], False),
    ("ruby", "Ruby", "ruby", ["rb", "rbw"], True),
    ("rust", "Rust", "rust", ["rs"], True),
    ("sas", "SAS", "sas", ["sas"], False),
    ("scala", "Scala", "scala", ["scala", "sc"], True),
    ("scheme", "Scheme", "scheme", ["scm", "smd", "ss"], False),
    ("smalltalk", "Smalltalk", "smalltalk", ["st"], False),
    ("sml", "Standard ML / Isabelle", "sml", ["sml", "thy"], False),
    ("spice", "SPICE", "spice", ["scp", "out"], False),
    ("sql", "SQL", "sql", ["sql"], False),
    ("tsql", "T-SQL", "tsql", ["tsql"], False),
    ("swift", "Swift", "swift", ["swift"], True),
    ("tcl", "Tcl", "tcl", ["tcl", "itcl", "tm"], True),
    ("tehex", "Tektronix HEX", "", ["tek"], False),
    ("typescript", "TypeScript", "typescript", ["ts", "tsx", "mts", "cts"], True),
    ("v", "V / Verilog", "", ["v"], True),
    ("verilog", "Verilog / SystemVerilog", "verilog", ["sv", "vh", "svh"], False),
    ("vhdl", "VHDL", "vhdl", ["vhd", "vhdl"], False),
    ("vbnet", "Visual Basic / VBA", "vbnet", ["vb", "vba", "vbs"], True),
    ("vue", "Vue SFC", "html", ["vue"], False),
    ("svelte", "Svelte", "html", ["svelte"], False),
    ("zig", "Zig", "zig", ["zig"], True),
    ("clojure", "Clojure", "clojure", ["clj", "cljs", "cljc", "edn"], False),
    ("graphql", "GraphQL", "graphql", ["graphql", "gql"], False),
    ("hcl", "HCL / Terraform", "hcl", ["tf", "tfvars", "hcl"], False),
    ("nix", "Nix", "nix", ["nix"], False),
    ("postscript", "PostScript", "postscript", ["ps"], False),
    ("registry", "Windows Registry", "registry", ["reg"], False),
    ("txt2tags", "txt2tags", "markdown", ["t2t"], False),
    ("ihex", "Intel HEX", "", ["hex"], False),
    ("srec", "Motorola S-record", "", ["mot", "srec"], False),
    ("properties", "Properties / INI / Config", "properties", ["properties", "conf", "cf", "cfg", "ini", "inf", "url", "wer"], False),
]

# Non-code formats.  Keys are lowercase extensions (with the leading dot).
_DOCUMENT_FORMATS: List[Tuple[str, str, str, str, str]] = [
    # ext, kind, label, group, language
    (".docx", "word", "Word (DOCX)", "office", ""),
    (".docm", "word", "Word Macro-enabled (DOCM)", "office", ""),
    (".dotx", "word", "Word Template (DOTX)", "office", ""),
    (".dotm", "word", "Word Template (DOTM)", "office", ""),
    (".doc", "word", "Word 97-2003 (DOC)", "office", ""),
    (".wps", "word", "WPS Writer (WPS)", "office", ""),
    (".odt", "word", "OpenDocument Text (ODT)", "office", ""),
    (".ott", "word", "OpenDocument Text Template (OTT)", "office", ""),
    (".rtf", "text", "Rich Text Format (RTF)", "office", ""),
    (".pptx", "slides", "PowerPoint (PPTX)", "office", ""),
    (".pptm", "slides", "PowerPoint Macro-enabled (PPTM)", "office", ""),
    (".potx", "slides", "PowerPoint Template (POTX)", "office", ""),
    (".potm", "slides", "PowerPoint Template (POTM)", "office", ""),
    (".ppsx", "slides", "PowerPoint Show (PPSX)", "office", ""),
    (".ppsm", "slides", "PowerPoint Show (PPSM)", "office", ""),
    (".ppt", "slides", "PowerPoint 97-2003 (PPT)", "office", ""),
    (".dps", "slides", "WPS Presentation (DPS)", "office", ""),
    (".odp", "slides", "OpenDocument Presentation (ODP)", "office", ""),
    (".otp", "slides", "OpenDocument Presentation Template (OTP)", "office", ""),
    (".xlsx", "sheet", "Excel (XLSX)", "office", ""),
    (".xlsm", "sheet", "Excel Macro-enabled (XLSM)", "office", ""),
    (".xlsb", "sheet", "Excel Binary (XLSB)", "office", ""),
    (".xltx", "sheet", "Excel Template (XLTX)", "office", ""),
    (".xltm", "sheet", "Excel Template (XLTM)", "office", ""),
    (".xls", "sheet", "Excel 97-2003 (XLS)", "office", ""),
    (".et", "sheet", "WPS Spreadsheets (ET)", "office", ""),
    (".ods", "sheet", "OpenDocument Spreadsheet (ODS)", "office", ""),
    (".ots", "sheet", "OpenDocument Spreadsheet Template (OTS)", "office", ""),
    (".csv", "sheet", "CSV", "data", ""),
    (".tsv", "sheet", "TSV", "data", ""),
    (".pdf", "pdf", "PDF", "office", ""),
    (".vsdx", "office", "Visio Drawing (VSDX)", "office", ""),
    (".vsdm", "office", "Visio Macro-enabled Drawing (VSDM)", "office", ""),
    (".vstx", "office", "Visio Template (VSTX)", "office", ""),
    (".vstm", "office", "Visio Template (VSTM)", "office", ""),
    (".vsd", "office", "Visio 97-2003 (VSD)", "office", ""),
    (".one", "office", "OneNote (ONE)", "office", ""),
    (".onepkg", "office", "OneNote Package (ONEPKG)", "office", ""),
    (".pub", "office", "Publisher (PUB)", "office", ""),
    (".ofd", "office", "OFD Document (OFD)", "office", ""),
    (".pages", "office", "Apple Pages", "office", ""),
    (".numbers", "office", "Apple Numbers", "office", ""),
    (".key", "office", "Apple Keynote", "office", ""),
    (".eml", "email", "Email (EML)", "ebook", ""),
    (".msg", "email", "Outlook Message (MSG)", "ebook", ""),
    (".epub", "ebook", "EPUB", "ebook", ""),
    (".mobi", "ebook", "MobiPocket (MOBI)", "ebook", ""),
    (".azw3", "ebook", "Kindle (AZW3)", "ebook", ""),
    (".fb2", "ebook", "FictionBook (FB2)", "ebook", ""),
    (".md", "markdown", "Markdown", "text", "markdown"),
    (".markdown", "markdown", "Markdown", "text", "markdown"),
    (".mdx", "markdown", "MDX", "text", "markdown"),
    (".txt", "text", "Plain Text", "text", "text"),
    (".text", "text", "Plain Text", "text", "text"),
    (".log", "text", "Log File", "text", "text"),
    (".nfo", "text", "NFO", "text", "text"),
    (".err", "text", "Error List", "text", "text"),
    (".ans", "text", "ANSI / Escape Text", "text", "text"),
    (".rst", "text", "reStructuredText", "text", "rst"),
    (".adoc", "text", "AsciiDoc", "text", "asciidoc"),
    (".asciidoc", "text", "AsciiDoc", "text", "asciidoc"),
    (".org", "text", "Org Mode", "text", "org"),
    (".wiki", "text", "Wiki Text", "text", "text"),
    (".mediawiki", "text", "MediaWiki", "text", "text"),
    (".textile", "text", "Textile", "text", "textile"),
    (".pod", "text", "Perl POD", "text", "perl"),
    (".srt", "text", "SubRip Subtitle", "text", "text"),
    (".vtt", "text", "WebVTT Subtitle", "text", "text"),
    (".ass", "text", "ASS Subtitle", "text", "text"),
    (".ssa", "text", "SSA Subtitle", "text", "text"),
    (".json", "data", "JSON", "data", "json"),
    (".jsonl", "data", "JSON Lines", "data", "json"),
    (".ndjson", "data", "Newline-delimited JSON", "data", "json"),
    (".json5", "data", "JSON5", "data", "json5"),
    (".jsonc", "data", "JSON with Comments", "data", "json"),
    (".yaml", "data", "YAML", "data", "yaml"),
    (".yml", "data", "YAML", "data", "yaml"),
    (".toml", "data", "TOML", "data", "toml"),
    (".gitconfig", "data", "Git Configuration", "data", "properties"),
    (".xml", "data", "XML", "data", "xml"),
    (".xsl", "data", "XSLT Stylesheet", "data", "xml"),
    (".xslt", "data", "XSLT Stylesheet", "data", "xml"),
    (".xsd", "data", "XML Schema", "data", "xml"),
    (".xaml", "data", "XAML", "data", "xml"),
    (".xul", "data", "XUL", "data", "xml"),
    (".kml", "data", "KML", "data", "xml"),
    (".svg", "data", "SVG", "data", "xml"),
    (".mxml", "data", "MXML", "data", "xml"),
    (".xsml", "data", "XSML", "data", "xml"),
    (".wsdl", "data", "WSDL", "data", "xml"),
    (".xlf", "data", "XLIFF", "data", "xml"),
    (".xliff", "data", "XLIFF", "data", "xml"),
    (".xbl", "data", "XBL", "data", "xml"),
    (".sxbl", "data", "SXBL", "data", "xml"),
    (".sitemap", "data", "Sitemap XML", "data", "xml"),
    (".gml", "data", "GML", "data", "xml"),
    (".gpx", "data", "GPX", "data", "xml"),
    (".plist", "data", "Property List", "data", "xml"),
    (".slnx", "data", "Visual Studio Solution", "data", "xml"),
    (".targets", "data", "MSBuild Targets", "data", "xml"),
    (".vcproj", "data", "Visual C++ Project", "data", "xml"),
    (".vcxproj", "data", "Visual C++ Project", "data", "xml"),
    (".csproj", "data", "C# Project", "data", "xml"),
    (".csxproj", "data", "C# Script Project", "data", "xml"),
    (".vbproj", "data", "VB Project", "data", "xml"),
    (".dbproj", "data", "Database Project", "data", "xml"),
    (".dproj", "data", "Delphi Project", "data", "xml"),
    (".wxs", "data", "WiX Source", "data", "xml"),
    (".wixproj", "data", "WiX Project", "data", "xml"),
    (".lpi", "data", "Lazarus Project", "data", "xml"),
    (".lps", "data", "Lazarus Session", "data", "xml"),
    (".ipynb", "data", "Jupyter Notebook", "data", "json"),
    (".html", "web", "HTML", "web", ""),
    (".htm", "web", "HTML", "web", ""),
    (".h5", "web", "HTML5", "web", ""),
    (".shtml", "web", "Server-side HTML", "web", ""),
    (".shtm", "web", "Server-side HTML", "web", ""),
    (".xhtml", "web", "XHTML", "web", ""),
    (".xht", "web", "XHTML", "web", ""),
    (".hta", "web", "HTML Application", "web", ""),
    (".mhtml", "web", "MIME HTML Archive", "web", ""),
    (".mht", "web", "MIME HTML Archive", "web", ""),
    (".rss", "data", "RSS Feed", "data", "xml"),
    (".atom", "data", "Atom Feed", "data", "xml"),
]

# Extensionless / dotfile names that behave like documents or code.
_SPECIAL_BASENAMES: Dict[str, Tuple[str, str, str, str]] = {
    # basename (lower): (kind, label, group, language)
    "makefile": ("code", "Makefile", "code", "makefile"),
    "gnumakefile": ("code", "GNU Makefile", "code", "makefile"),
    "dockerfile": ("code", "Dockerfile", "code", "docker"),
    "containerfile": ("code", "Containerfile", "code", "docker"),
    "cmakelists.txt": ("code", "CMakeLists.txt", "code", "cmake"),
    "jenkinsfile": ("code", "Jenkinsfile", "code", "groovy"),
    "gemfile": ("code", "Gemfile", "code", "ruby"),
    "rakefile": ("code", "Rakefile", "code", "ruby"),
    "podfile": ("code", "Podfile", "code", "ruby"),
    "vagrantfile": ("code", "Vagrantfile", "code", "ruby"),
    "brewfile": ("code", "Brewfile", "code", "ruby"),
    "justfile": ("code", "Justfile", "code", "makefile"),
    "procfile": ("data", "Procfile", "data", "text"),
    "meson.build": ("code", "Meson Build", "code", "text"),
    ".gitignore": ("data", "Git Ignore", "data", "properties"),
    ".gitattributes": ("data", "Git Attributes", "data", "properties"),
    ".gitmodules": ("data", "Git Modules", "data", "properties"),
    ".editorconfig": ("data", "EditorConfig", "data", "properties"),
    ".env": ("data", "Environment File", "data", "properties"),
    ".dockerignore": ("data", "Docker Ignore", "data", "properties"),
    ".npmrc": ("data", "npm Configuration", "data", "properties"),
    ".yarnrc": ("data", "Yarn Configuration", "data", "properties"),
    ".babelrc": ("data", "Babel Configuration", "data", "json"),
    ".eslintrc": ("data", "ESLint Configuration", "data", "json"),
    ".prettierrc": ("data", "Prettier Configuration", "data", "json"),
    ".stylelintrc": ("data", "Stylelint Configuration", "data", "json"),
    ".bashrc": ("code", "Bash Profile", "code", "bash"),
    ".bash_profile": ("code", "Bash Profile", "code", "bash"),
    ".profile": ("code", "Shell Profile", "code", "bash"),
    ".zshrc": ("code", "Zsh Configuration", "code", "bash"),
    "package.json": ("data", "npm Package Manifest", "data", "json"),
    "tsconfig.json": ("data", "TypeScript Configuration", "data", "json"),
    "composer.json": ("data", "Composer Manifest", "data", "json"),
    "go.mod": ("code", "Go Module File", "code", "go"),
    "go.sum": ("code", "Go Checksum File", "code", "go"),
}

# Build the catalog once at import time.
SUPPORTED_FORMATS: Dict[str, Dict[str, Any]] = {}
LANGUAGE_LABELS: Dict[str, str] = {"text": "Plain Text", "markdown": "Markdown"}
LANGUAGE_PYGMENTS: Dict[str, str] = {}
LANGUAGE_EXTENSIONS: Dict[str, List[str]] = {}

for _ext, _kind, _label, _group, _lang in _DOCUMENT_FORMATS:
    SUPPORTED_FORMATS[_ext] = {
        "kind": _kind, "label": _label, "group": _group, "language": _lang,
    }
    if _lang and _lang not in LANGUAGE_LABELS:
        LANGUAGE_LABELS[_lang] = _label

for _lang, _label, _pyg, _exts, _lf in _SOURCE_LANGUAGE_SPECS:
    LANGUAGE_LABELS[_lang] = _label
    if _pyg:
        LANGUAGE_PYGMENTS[_lang] = _pyg
    for _raw_ext in _exts:
        _ext = "." + _raw_ext.lower()
        if _ext in SUPPORTED_FORMATS:
            continue
        # Existing non-code entry keeps its document semantics; language label
        # metadata remains available for highlighting fences.
        SUPPORTED_FORMATS[_ext] = {
            "kind": "code", "label": _label, "group": "code",
            "language": _lang, "pygments": _pyg, "lingofuse": _lf,
        }
        LANGUAGE_EXTENSIONS.setdefault(_lang, []).append(_ext)
    else:
        # extend even when some extensions were claimed earlier
        for _raw_ext in _exts:
            _ext = "." + _raw_ext.lower()
            if _ext in SUPPORTED_FORMATS and SUPPORTED_FORMATS[_ext].get("language") == _lang:
                if _ext not in LANGUAGE_EXTENSIONS.setdefault(_lang, []):
                    LANGUAGE_EXTENSIONS[_lang].append(_ext)

for _name, (_kind, _label, _group, _lang) in _SPECIAL_BASENAMES.items():
    SUPPORTED_FORMATS[_name] = {
        "kind": _kind, "label": _label, "group": _group, "language": _lang,
    }
    if _lang and _lang not in LANGUAGE_LABELS:
        LANGUAGE_LABELS[_lang] = _label

# Data/highlighting aliases for special keys.
_CUSTOM_LANG_LABELS = {
    "ini": "INI / Config",
    "properties": "Properties / Config",
    "cmake": "CMake",
    "verilog": "Verilog / SystemVerilog",
    "vlang": "V",
    "json": "JSON",
    "json5": "JSON5",
    "yaml": "YAML",
    "toml": "TOML",
    "xml": "XML",
}
for _k, _v in _CUSTOM_LANG_LABELS.items():
    LANGUAGE_LABELS.setdefault(_k, _v)

# Language tokens commonly used in hand-written Markdown fences and API calls.
LANGUAGE_ALIASES: Dict[str, str] = {
    "js": "javascript", "node": "javascript", "jsx": "javascript",
    "ts": "typescript", "tsx": "typescript",
    "py": "python", "python3": "python",
    "sh": "bash", "shell": "bash", "zsh": "bash",
    "bat": "batch", "cmd": "batch",
    "ps": "powershell", "pwsh": "powershell",
    "cs": "csharp", "c#": "csharp", "csharp": "csharp",
    "c++": "cpp", "cc": "cpp", "cxx": "cpp",
    "objc": "objective-c", "obj-c": "objective-c",
    "fs": "fsharp", "f#": "fsharp",
    "vb": "vbnet", "vba": "vbnet", "visualbasic": "vbnet", "visual-basic": "vbnet",
    "kt": "kotlin", "kts": "kotlin",
    "rs": "rust",
    "hs": "haskell",
    "lua": "lua", "luau": "lua",
    "pl": "perl", "pm": "perl",
    "rb": "ruby",
    "r": "r", "s": "r",
    "yml": "yaml",
    "md": "markdown",
    "pas": "pascal", "delphi": "pascal", "lazarus": "pascal", "p": "pascal",
    "asm": "asm", "nasm": "asm", "masm": "asm",
    "vhd": "vhdl",
    "sv": "verilog", "systemverilog": "verilog", "vlog": "verilog",
    "text": "text", "txt": "text", "plaintext": "text", "plain": "text",
    "vlang": "v", "v-lang": "v", "v_lang": "v",
    "moonbit": "moonbit", "mbt": "moonbit",
    "cangjie": "cangjie", "cj": "cangjie",
    "c3lang": "c3", "c3-lang": "c3",
    "objectivec": "objective-c", "objc++": "objective-c",
    "properties": "properties", "ini": "properties", "cfg": "properties",
    "conf": "properties", "config": "properties",
    "dockerfile": "docker",
    "textile": "textile",
    "postscript": "postscript", "ps": "postscript",
    "prolog": "prolog", "visualprolog": "prolog",
    "tsql": "tsql", "mssql": "tsql",
    "tsx": "typescript",
    "asciidoc": "asciidoc", "adoc": "asciidoc",
    "rst": "rst", "org": "org",
}

# Aliases that are not in Notepad++'s extension list but are common in repos.
_EXTRA_ALIAS_EXTS: Dict[str, str] = {
    ".ts": "typescript", ".tsx": "typescript", ".js": "javascript",
    ".py": "python", ".rb": "ruby", ".rs": "rust", ".go": "go",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin",
    ".swift": "swift", ".zig": "zig", ".nim": "nim", ".odin": "odin",
    ".ex": "elixir", ".exs": "elixir", ".cr": "crystal",
    ".fs": "fsharp", ".ml": "ocaml", ".mli": "ocaml",
    ".hs": "haskell", ".jl": "julia", ".lua": "lua", ".pl": "perl",
    ".php": "php", ".cs": "csharp", ".fsx": "fsharp",
    ".dart": "dart", ".r": "r", ".scala": "scala", ".sc": "scala",
    ".sv": "verilog", ".vhd": "vhdl", ".ahk": "autoit",
    ".clj": "clojure", ".groovy": "groovy", ".gradle": "groovy",
    ".proto": "protobuf", ".graphql": "graphql", ".gql": "graphql",
    ".tf": "hcl", ".hcl": "hcl", ".nix": "nix", ".elm": "elm",
    ".hx": "haxe", ".d": "d", ".di": "d", ".bb": "blitzbasic",
    ".pas": "pascal", ".pp": "pascal", ".inc": "pascal", ".lpr": "pascal",
    ".dpr": "pascal", ".lfm": "pascal", ".dfm": "pascal", ".fmx": "pascal",
}
for _ext, _lang in _EXTRA_ALIAS_EXTS.items():
    if _ext not in SUPPORTED_FORMATS and _lang in LANGUAGE_LABELS:
        SUPPORTED_FORMATS[_ext] = {
            "kind": "code", "label": LANGUAGE_LABELS[_lang], "group": "code",
            "language": _lang,
        }
        if _ext not in LANGUAGE_EXTENSIONS.setdefault(_lang, []):
            LANGUAGE_EXTENSIONS[_lang].append(_ext)

# Convenience tuples / sorted views.
SUPPORTED_EXTS = tuple(sorted(SUPPORTED_FORMATS))
FORMAT_KEYS = tuple(sorted(SUPPORTED_FORMATS))
SOURCE_LANGUAGES = tuple(sorted({v.get("language") for v in SUPPORTED_FORMATS.values()
                                 if v.get("kind") == "code" and v.get("language")}))
LINGOFUSE_EXTENSIONS = frozenset(
    ext for ext, info in SUPPORTED_FORMATS.items()
    if info.get("lingofuse") or ext in {".lfm", ".dfm", ".fmx", ".lpi"}
)


def display_name(key: str) -> str:
    """Human-facing display for an extension or special basename key."""
    if key.startswith("."):
        return key
    return key


def format_key_for_name(name_or_path: str) -> Optional[str]:
    """Resolve a filename/path to a catalog key, including special basenames."""
    base = os.path.basename(str(name_or_path).replace("\\", "/").rstrip("/")).strip()
    if not base:
        return None
    low = base.lower()
    if low in SUPPORTED_FORMATS and not low.startswith("."):
        # Special basename keys (makefile, dockerfile, package.json, ...).
        return low
    if low in _SPECIAL_BASENAMES:
        return low
    if low.startswith(".env.") or low.startswith(".gitignore") or low.startswith(".gitattributes"):
        return ".env" if low.startswith(".env.") else (".gitignore" if low.startswith(".gitignore") else ".gitattributes")
    ext = os.path.splitext(low)[1]
    if ext and ext in SUPPORTED_FORMATS:
        return ext
    if low in SUPPORTED_FORMATS:
        return low
    return None


def format_info(key_or_name: str) -> Optional[Dict[str, Any]]:
    key = format_key_for_name(key_or_name)
    if not key:
        return None
    info = SUPPORTED_FORMATS.get(key)
    if info is None:
        return None
    out = dict(info)
    out["key"] = key
    out["display"] = display_name(key)
    return out


def normalize_ext_filter(values: Optional[Iterable[str]]) -> List[str]:
    """Normalize CLI/API/UI extension filters.

    Accepts ``.py``, ``py``, ``group:code`` or ``@code`` and bare group names
    such as ``office``.  An empty/None input means all catalog formats.
    """
    if not values:
        return list(FORMAT_KEYS)
    if isinstance(values, str):
        values = re.split(r"[,，;；\s]+", values)
    out: List[str] = []
    for raw in values:
        token = str(raw or "").strip().lower()
        if not token:
            continue
        if token in ("all", "*"):
            return list(FORMAT_KEYS)
        group = token[1:] if token.startswith(("@", "group:")) else token
        if group in GROUP_LABELS:
            for k, info in SUPPORTED_FORMATS.items():
                if info.get("group") == group and k not in out:
                    out.append(k)
            continue
        key = None
        if token in SUPPORTED_FORMATS:
            key = token
        elif token.startswith(".") and token in SUPPORTED_FORMATS:
            key = token
        elif ("." + token) in SUPPORTED_FORMATS:
            key = "." + token
        elif token.lstrip(".") in SUPPORTED_FORMATS:
            key = token.lstrip(".")
        if key and key not in out:
            out.append(key)
    return out or list(FORMAT_KEYS)


def formats_by_group(include_exts: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    allowed = set(normalize_ext_filter(include_exts))
    groups: List[Dict[str, Any]] = []
    for g in GROUP_ORDER:
        items = []
        for key in sorted(k for k in allowed if SUPPORTED_FORMATS.get(k, {}).get("group") == g):
            info = SUPPORTED_FORMATS[key]
            items.append({"ext": key, "display": display_name(key), **info})
        if items:
            groups.append({"group": g, "label": GROUP_LABELS[g], "count": len(items), "formats": items})
    return groups


def format_groups() -> List[Dict[str, Any]]:
    return formats_by_group(None)


def language_for_name(name_or_path: str) -> str:
    info = format_info(name_or_path)
    return str((info or {}).get("language") or "")


def language_label(lang: str) -> str:
    token = (lang or "").strip().lower().lstrip("{").rstrip("}")
    token = LANGUAGE_ALIASES.get(token, token)
    if token in LANGUAGE_LABELS:
        return LANGUAGE_LABELS[token]
    info = SUPPORTED_FORMATS.get("." + token)
    if info:
        return str(info.get("label") or token)
    return token or "Text"


def detect_source_language(name_or_path: str, text: str = "") -> str:
    """Pick a fence/highlighter language for a source file.

    Most extensions map directly.  The only ambiguous common case is ``.v``
    (V language vs Verilog): inspect a small head of the file to decide.
    """
    info = format_info(name_or_path) or {}
    lang = str(info.get("language") or "")
    key = str(info.get("key") or "")
    if key == ".v":
        sample = (text or "")[:20000]
        verilog_pat = re.search(
            r"(?m)^\s*(?:endmodule|always(?:_ff|_comb|_latch)?\b|assign\b|wire\b|reg\b|logic\b|"
            r"module\s+\w+\s*(?:\(|#|;))|`timescale|<=|\.sv\b", sample)
        v_pat = re.search(r"(?m)^\s*(?:fn\s+main\s*\(|import\s+\w+|module\s+\w+\s*$|struct\s+\w+|pub\s+fn\b|\$\w+)", sample)
        if verilog_pat and not v_pat:
            return "verilog"
        if v_pat and not verilog_pat:
            return "v"
        return "verilog" if ("endmodule" in sample or "always @" in sample) else "v"
    return lang or "text"


def all_format_summary() -> Dict[str, Any]:
    """Compact catalog summary for capabilities/UI/tests."""
    groups = []
    for g in GROUP_ORDER:
        keys = [k for k, v in SUPPORTED_FORMATS.items() if v.get("group") == g]
        groups.append({"group": g, "label": GROUP_LABELS[g], "count": len(keys)})
    return {
        "total": len(SUPPORTED_FORMATS),
        "code_extensions": sum(1 for v in SUPPORTED_FORMATS.values() if v.get("kind") == "code"),
        "lingofuse_extensions": len([k for k in LINGOFUSE_EXTENSIONS if k in SUPPORTED_FORMATS]),
        "languages": len(SOURCE_LANGUAGES),
        "groups": groups,
    }