# -*- coding: utf-8 -*-
"""Tests for zWiki-LF v0.9 multi-format catalog import + syntax highlighting."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from zwikilf import config as cfgmod
from zwikilf import formats as fmt
from zwikilf.docimport import DocImportManager, scan_documents, split_markdown_chunks
from zwikilf.highlight import highlight_code, highlight_capabilities
from zwikilf.markdown_view import render_markdown
from zwikilf.mcp import WikiMCPCore
from zwikilf.service import WikiService
from zwikilf.web import create_app


class FormatCatalogTests(unittest.TestCase):
    def test_catalog_size_and_groups(self):
        summary = fmt.all_format_summary()
        self.assertGreaterEqual(summary["total"], 400)
        self.assertGreaterEqual(summary["code_extensions"], 280)
        self.assertGreaterEqual(summary["languages"], 100)
        self.assertGreaterEqual(summary["lingofuse_extensions"], 100)
        groups = {g["group"] for g in summary["groups"]}
        self.assertEqual(groups, {"office", "ebook", "text", "data", "web", "code"})

    def test_special_filenames_are_recognized(self):
        self.assertEqual(fmt.format_key_for_name("Makefile"), "makefile")
        self.assertEqual(fmt.format_key_for_name("Dockerfile"), "dockerfile")
        self.assertEqual(fmt.format_key_for_name("CMakeLists.txt"), "cmakelists.txt")
        self.assertEqual(fmt.format_key_for_name(".editorconfig"), ".editorconfig")
        self.assertEqual(fmt.format_key_for_name(".env"), ".env")
        self.assertEqual(fmt.format_info("demo.pas")["language"], "pascal")
        self.assertEqual(fmt.format_info("main.rs")["language"], "rust")
        self.assertEqual(fmt.format_info("App.vue")["language"], "vue")

    def test_notepadpp_and_lingofuse_coverage_when_available(self):
        npp = os.path.join(os.environ.get("ProgramFiles", ""), "Notepad++", "langs.model.xml")
        if os.path.isfile(npp):
            from xml.etree import ElementTree as ET
            root = ET.parse(npp).getroot()
            exts = set()
            for lang in root.iter("Language"):
                for e in (lang.get("ext") or "").split():
                    exts.add("." + e.lstrip(".").lower())
            missing = sorted(exts - set(fmt.FORMAT_KEYS))
            self.assertEqual(missing, [], "Notepad++ extensions missing: %s" % missing)
        lingo = os.environ.get("ZWIKI_LINGOFUSE_DIR", "")
        if lingo and os.path.isdir(lingo):
            dirs = {d.lower() for d in os.listdir(lingo) if os.path.isdir(os.path.join(lingo, d))}
            aliases = {d for d in dirs}
            langs = set(fmt.SOURCE_LANGUAGES)
            expected = {"beef", "c3", "cangjie", "cpp", "crystal", "csharp", "d", "dart",
                        "elixir", "erlang", "fortran", "fsharp", "gleam", "go", "haskell",
                        "java", "js", "julia", "kotlin", "lua", "nim", "ocaml", "odin",
                        "pascal", "perl", "php", "py", "r", "ruby", "rust", "scala",
                        "swift", "tcl", "ts", "v", "zig"}
            # map well-known directory names to canonical language ids
            alias = {"py": "python", "js": "javascript", "ts": "typescript", "cpp": "cpp",
                     "csharp": "csharp", "fsharp": "fsharp", "visualbasic": "vbnet",
                     "kotlinc": "kotlin", "lean4": "lean"}
            for d in sorted(expected & aliases):
                self.assertIn(alias.get(d, d), langs, "LingoFuse language missing: %s" % d)

    def test_highlight_fallback_guarantees_spans(self):
        caps = highlight_capabilities()
        self.assertTrue(caps["fallback_tokenizer"])
        sample = highlight_code("fn main() { let mut x = 42; println!(\"hi\"); }", "beef")
        self.assertIn('class="code-block', sample)
        self.assertIn("<span", sample)
        for lang in ("pascal", "cangjie", "v", "zig", "koka", "moonbit", "unknown-new-lang"):
            out = highlight_code("x = 1 // demo", lang)
            self.assertIn("<span", out, lang)

    def test_split_chunks_keeps_fences(self):
        code = "```python\n" + "\n".join("x = %d  # line" % i for i in range(60000)) + "\n```"
        chunks = split_markdown_chunks(code, 20000)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertLessEqual(len(c), 21000)
            self.assertTrue(c.lstrip().startswith("```python"))
            self.assertTrue(c.rstrip().endswith("```"))


class ImportAndHighlightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="zwiki-v09-test-")
        self.src = os.path.join(self.tmp, "corpus")
        os.makedirs(self.src)
        cfg = dict(cfgmod.load_config(None))
        cfg["data_dir"] = self.tmp
        cfg["log_dir"] = os.path.join(self.tmp, "logs")
        cfg["db_path"] = os.path.join(self.tmp, "wiki.db")
        cfg["root"] = ROOT
        os.makedirs(cfg["log_dir"], exist_ok=True)
        self.cfg = cfg
        self.svc = WikiService(cfg)
        self.docs = self.svc.docs

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _wait(self, job_id, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            job = self.docs.get_job(job_id)
            if job["status"] not in ("queued", "running"):
                return job
            time.sleep(0.1)
        self.fail("import job did not finish")

    def _write(self, rel, text):
        p = os.path.join(self.src, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def test_import_directory_with_code_and_large_text(self):
        self._write("hello.py", "# 中文注释\ndef greet(name: str) -> str:\n    return f'你好 {name}'\n")
        self._write("Makefile", "all:\n\t@echo build-ok\n")
        self._write("demo.pas", "program Demo;\nbegin\n  WriteLn('Hello Pascal');\nend.\n")
        self._write("data.json", json.dumps({"wiki": "zWiki-LF", "中文": "导入"}, ensure_ascii=False))
        self._write("config/settings.toml", "[wiki]\nname = \"zWiki\"\n")
        self._write("huge.txt", "".join("第%05d行 中文大文本测试 The quick brown fox jumps over lazy dog.\n" % i for i in range(16000)))
        files, warnings = scan_documents([self.src], include_exts=["@code", ".txt", ".json", ".toml"], max_files=50)
        self.assertGreaterEqual(len(files), 6, warnings)
        job = self.docs.create_job([self.src], mode="publish", category="auto",
                                   tags="v09", include_exts=["@code", ".txt", ".json", ".toml"],
                                   max_files=50)
        done = self._wait(job["id"])
        self.assertEqual(done["status"], "done", done)
        self.assertEqual(done["failed"], 0, done)
        self.assertGreaterEqual(done["imported"], 5)
        py = self.svc.get_page("hello")
        self.assertEqual(py["category"], "code")
        html = render_markdown(py["content"])
        self.assertIn("code-block", html)
        self.assertIn("language-python", html)
        self.assertIn("<span", html)
        mk = self.svc.get_page("makefile")
        self.assertEqual(mk["category"], "code")
        self.assertIn("code-block", render_markdown(mk["content"]))
        huge = [s for s in self.docs.list_sources()["sources"] if s["filename"] == "huge.txt"][0]
        self.assertGreaterEqual(huge["parts_count"], 2)
        part2 = self.svc.get_page(json.loads(huge["parts_json"])[1]["slug"])
        self.assertIn("Parts", part2["content"])
        # Idempotent second run skips unchanged files.
        job2 = self.docs.create_job([self.src], mode="publish", category="auto", tags="v09",
                                    include_exts=["@code", ".txt", ".json", ".toml"], max_files=50)
        done2 = self._wait(job2["id"])
        self.assertEqual(done2["imported"], 0)
        self.assertEqual(done2["skipped"], done2["total"])

    def test_preview_and_mcp_import_tools(self):
        p = os.path.join(self.src, "demo.rs")
        with open(p, "w", encoding="utf-8") as f:
            f.write("fn main() { println!(\"你好 zWiki\"); }\n")
        prev = self.docs.preview(p)
        self.assertEqual(prev["language"], "rust")
        self.assertIn("code-block", render_markdown(prev["markdown"]))
        core = WikiMCPCore(self.svc, self.cfg)
        names = core.tool_names()
        for name in ("wiki_import_capabilities", "wiki_import_docs", "wiki_import_job"):
            self.assertIn(name, names)
        res = core.call_tool("wiki_import_capabilities", {})
        payload = json.loads(res["content"][0]["text"])
        self.assertTrue(payload.get("ok"), payload)
        self.assertGreaterEqual(payload["data"]["format_summary"]["total"], 400)
        res = core.call_tool("wiki_import_docs", {"roots": [self.src], "wait_seconds": 20,
                                                  "category": "auto", "exts": ["@code"]})
        payload = json.loads(res["content"][0]["text"])
        self.assertTrue(payload.get("ok"), payload)
        self.assertEqual(payload["data"]["status"], "done")
        self.assertGreaterEqual(payload["data"]["imported"], 1)
        app = create_app(self.cfg, self.svc)
        client = app.test_client()
        r = client.get("/import?lang=en")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("format-group-card", html)
        self.assertIn("folderInput", html)
        self.assertIn("previewForm", html)
        self.assertIn("One-click upload a whole folder", html)


if __name__ == "__main__":
    unittest.main()