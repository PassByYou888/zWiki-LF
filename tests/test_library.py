# -*- coding: utf-8 -*-
"""Tests for zWiki-LF v0.10 media & file library (archive / split / Range / MCP / CLI)."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from zwikilf import config as cfgmod
from zwikilf.library import human_size, kind_for, parse_range_header
from zwikilf.markdown_view import render_markdown
from zwikilf.mcp import WikiMCPCore
from zwikilf.service import WikiService
from zwikilf.web import create_app

PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 128)
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 400  # 102,400+ bytes for Range checks
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><rect width="4" height="4"/></svg>'


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="zwiki_lib_test_")
        self.cfg = cfgmod.default_config()
        self.cfg["root"] = ROOT
        self.cfg["data_dir"] = self.tmp
        self.cfg["db_path"] = os.path.join(self.tmp, "wiki.db")
        self.svc = WikiService(self.cfg)
        self.app = create_app(self.cfg, service=self.svc)
        self.cl = self.app.test_client()
        self.core = WikiMCPCore(self.svc, self.cfg)

    # ------------------------------------------------------------ helpers
    def upload(self, filename, data, mode="archive", **fields):
        payload = {"mode": mode, "files": (io.BytesIO(data), filename)}
        payload.update(fields)
        return self.cl.post("/api/library/upload", data=payload, content_type="multipart/form-data")

    def wait_job(self, job_id, timeout=30.0):
        end = time.time() + timeout
        job = None
        while time.time() < end:
            job = self.svc.docs.get_job(int(job_id))
            if job.get("status") not in ("queued", "running"):
                return job
            time.sleep(0.15)
        return job

    def mcp_call(self, name, arguments):
        resp = self.core.handle({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })
        result = resp["result"]
        payload = json.loads(result["content"][0]["text"])
        return result, payload

    # ------------------------------------------------------------ archive
    def test_archive_image_dedup_and_stats(self):
        r = self.upload("测试图片.png", PNG, mode="archive", tags="照片, 测试", summary="一张测试图片")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()["data"]
        self.assertEqual(data["ok_count"], 1)
        item = data["items"][0]["item"]
        self.assertEqual(item["kind"], "image")
        self.assertEqual(item["mime"], "image/png")
        self.assertEqual(item["size"], len(PNG))
        self.assertEqual(len(item["sha256"]), 64)
        self.assertEqual(item["embed_markdown"], "![测试图片](/media/library/%s)" % item["sha256"])
        self.assertTrue(os.path.isfile(self.svc.library.blob_path(item["sha256"])))
        # SHA-256 content addressed path: blobs/<2>/<2>/<sha>
        self.assertTrue(self.svc.library.blob_path(item["sha256"]).endswith(
            os.path.join("blobs", item["sha256"][:2], item["sha256"][2:4], item["sha256"])))
        # duplicate upload -> same item id, deduped, no second DB row
        r2 = self.upload("别名.png", PNG, mode="archive")
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()["data"]
        self.assertEqual(d2["deduped"], 1)
        self.assertEqual(d2["items"][0]["item"]["id"], item["id"])
        stats = self.svc.library.stats()
        self.assertEqual(stats["items"], 1)
        self.assertEqual(stats["images"], 1)
        self.assertEqual(stats["blob_files"], 1)
        self.assertEqual(stats["total_bytes"], len(PNG))
        self.assertEqual(self.svc.stats()["library_items"], 1)
        self.assertEqual(self.cl.get("/api/health").get_json()["data"]["library_items"], 1)

    def test_video_range_download_head(self):
        r = self.upload("演示视频.mp4", MP4, mode="archive", title="产品演示视频", summary="演示视频内容")
        self.assertEqual(r.status_code, 200)
        item = r.get_json()["data"]["items"][0]["item"]
        self.assertEqual(item["kind"], "video")
        self.assertEqual(item["mime"], "video/mp4")
        self.assertEqual(item["embed_markdown"], "!video[产品演示视频](/media/library/%s)" % item["sha256"])
        url = "/media/library/" + item["sha256"]
        full = self.cl.get(url)
        self.assertEqual(full.status_code, 200)
        self.assertEqual(full.headers["Content-Type"], "video/mp4")
        self.assertEqual(full.headers["Accept-Ranges"], "bytes")
        self.assertIn("inline", full.headers["Content-Disposition"])
        self.assertEqual(len(full.data), len(MP4))
        part = self.cl.get(url, headers={"Range": "bytes=10-19"})
        self.assertEqual(part.status_code, 206)
        self.assertEqual(part.headers["Content-Range"], "bytes 10-19/%d" % len(MP4))
        self.assertEqual(part.headers["Content-Length"], "10")
        self.assertEqual(part.data, MP4[10:20])
        tail = self.cl.get(url, headers={"Range": "bytes=-5"})
        self.assertEqual(tail.status_code, 206)
        self.assertEqual(tail.data, MP4[-5:])
        bad = self.cl.get(url, headers={"Range": "bytes=999999999-"})
        self.assertEqual(bad.status_code, 416)
        self.assertEqual(bad.headers["Content-Range"], "bytes */%d" % len(MP4))
        dl = self.cl.get(url + "?download=1")
        self.assertEqual(dl.status_code, 200)
        self.assertIn("attachment", dl.headers["Content-Disposition"])
        head = self.cl.head(url)
        self.assertEqual(head.status_code, 200)
        self.assertEqual(head.headers["Content-Length"], str(len(MP4)))
        # helpers
        self.assertEqual(parse_range_header("bytes=0-", 10), (0, 9))
        self.assertEqual(parse_range_header("bytes=-3", 10), (7, 9))
        self.assertIsNone(parse_range_header("", 10))
        self.assertEqual(human_size(1536), "1.50 KB")
        self.assertEqual(kind_for("a.mkv"), "video")

    def test_non_media_archive_forces_download(self):
        html = b"<html><body><script>alert(1)</script>hi</body></html>"
        r = self.upload("report.html", html, mode="archive")
        self.assertEqual(r.status_code, 200)
        item = r.get_json()["data"]["items"][0]["item"]
        resp = self.cl.get("/media/library/" + item["sha256"])
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp.headers["Content-Disposition"])
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        detail = self.cl.get(item["detail_url"])
        self.assertEqual(detail.status_code, 200)
        self.assertIn("该格式不支持浏览器在线预览".encode("utf-8"), detail.data)
        # SVG is served inline but sandboxed with CSP
        r2 = self.upload("图.svg", SVG, mode="archive")
        self.assertEqual(r2.status_code, 200)
        svg_item = r2.get_json()["data"]["items"][0]["item"]
        svg_resp = self.cl.get("/media/library/" + svg_item["sha256"])
        self.assertEqual(svg_resp.status_code, 200)
        self.assertEqual(svg_resp.headers["Content-Type"], "image/svg+xml")
        self.assertIn("default-src 'none'", svg_resp.headers.get("Content-Security-Policy", ""))

    # ------------------------------------------------------------ split
    def test_split_video_creates_playable_page(self):
        r = self.upload("demo.mp4", MP4, mode="split", title="演示视频", summary="分拆测试")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()["data"]
        self.assertEqual(data["media_pages"], 1)
        entry = data["items"][0]
        self.assertEqual(entry["target"], "page")
        self.assertEqual(entry["page"]["slug"], "演示视频")
        item = entry["item"]
        self.assertEqual(item["page_slug"], "演示视频")
        self.assertEqual(item["original_mode"], "split")
        page = self.svc.get_page("演示视频")
        self.assertIn("!video[演示视频](/media/library/%s)" % item["sha256"], page["content"])
        html = self.cl.get("/wiki/演示视频").get_data(as_text=True)
        self.assertIn("<video", html)
        self.assertIn("/media/library/" + item["sha256"], html)
        self.assertIn("controls", html)
        # media route still works from split upload
        self.assertEqual(self.cl.get("/media/library/" + item["sha256"]).status_code, 200)
        # global search merges the library item and page
        sr = self.cl.get("/api/search?q=演示视频").get_json()["data"]
        types = [x.get("type", "page") for x in sr["results"]]
        self.assertIn("file", types)
        self.assertIn("page", types)
        self.assertGreaterEqual(sr["file_hits"], 1)
        # split again same blob -> same page, no duplicate page
        r2 = self.upload("demo-copy.mp4", MP4, mode="split", title="演示视频")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["data"]["items"][0]["page"]["slug"], "演示视频")
        self.assertEqual(self.svc.get_page("演示视频")["current_rev"], 1)

    def test_split_document_and_source_code(self):
        md = "# 项目说明\n\n这是一个用于测试拆分为知识库的中文文档。\n\n- 第一条\n- 第二条\n".encode("utf-8")
        r = self.upload("项目说明.md", md, mode="split", tags="文档")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()["data"]
        self.assertEqual(data["document_jobs"], 1)
        job = data["job"]
        self.assertIsNotNone(job)
        job2 = self.wait_job(job["id"])
        self.assertIn(job2["status"], ("done", "completed", "partial"), job2)
        self.assertEqual(job2["imported"], 1)
        page = self.svc.get_page("项目说明")
        self.assertEqual(page["category"], "docs")
        self.assertIn("用于测试拆分为知识库", page["content"])
        # source code -> auto category code and highlighted fence
        code = b"def hello(name):\n    return f'hello {name}'\n"
        r2 = self.upload("demo_hello.py", code, mode="split")
        self.assertEqual(r2.status_code, 200)
        job3 = self.wait_job(r2.get_json()["data"]["job"]["id"])
        self.assertEqual(job3["status"] in ("done", "completed", "partial"), True, job3)
        linked = self.svc.library.list_items(kind="document", q="demo_hello.py")["items"] + \
            self.svc.library.list_items(kind="document", q="项目说明")["items"]
        self.assertTrue(any(it.get("page_slug") for it in linked), linked)
        page2 = self.svc.get_page("demo-hello") if self.svc._find_page("demo-hello") else None
        if page2 is None:
            # title detection depends on converter; find newest document page
            rows = self.svc.store.query("SELECT slug FROM pages WHERE source='document' ORDER BY id DESC LIMIT 1")
            page2 = self.svc.get_page(rows[0]["slug"])
        self.assertEqual(page2["category"], "code")
        self.assertIn("```", page2["content"])
        html = self.cl.get("/wiki/" + page2["slug"]).get_data(as_text=True)
        self.assertIn("code-block", html)

    def test_split_unsupported_and_oversize(self):
        r = self.upload("blob.bin", b"\x00\x01\x02binary", mode="split")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertFalse(j["ok"])
        self.assertEqual(j["data"]["ok_count"], 0)
        self.assertIn("整文件存档", j["data"]["failed"][0]["error"])
        # same file archive works
        r2 = self.upload("blob.bin", b"\x00\x01\x02binary", mode="archive")
        self.assertEqual(r2.status_code, 200)
        # oversize doc split -> fails split but safely archived
        self.svc.library.settings["split_max_bytes"] = 10
        r3 = self.upload("big.txt", b"0123456789ABCDEF", mode="split")
        self.assertEqual(r3.status_code, 400)
        d3 = r3.get_json()["data"]
        self.assertEqual(d3["failed_count"], 1)
        self.assertIn("archive_item", d3["failed"][0])
        self.assertIsNotNone(self.svc.library.get_item(d3["failed"][0]["archive_item"]["id"]))

    def test_split_existing_archive_item(self):
        r = self.upload("archived.png", PNG, mode="archive", title="存档图片")
        item = r.get_json()["data"]["items"][0]["item"]
        self.assertEqual(item["page_slug"], "")
        s = self.cl.post("/api/library/%d/split" % item["id"], json={"author": "tester"})
        self.assertEqual(s.status_code, 200)
        d = s.get_json()["data"]
        self.assertEqual(d["target"], "page")
        self.assertEqual(d["item"]["page_slug"], "存档图片")
        html = self.cl.get("/library/item/%d" % item["id"]).get_data(as_text=True)
        self.assertIn("打开 Wiki 页面", html)
        # second split is idempotent
        s2 = self.cl.post("/api/library/%d/split" % item["id"], json={})
        self.assertEqual(s2.status_code, 200)
        self.assertEqual(s2.get_json()["data"]["page"]["slug"], "存档图片")
        # unsupported binary split via detail API -> 400
        rb = self.upload("x.bin", b"binary-data", mode="archive")
        bid = rb.get_json()["data"]["items"][0]["item"]["id"]
        sb = self.cl.post("/api/library/%d/split" % bid, json={})
        self.assertEqual(sb.status_code, 400)

    # ------------------------------------------------------------ search / UI
    def test_library_list_search_and_bilingual_ui(self):
        self.upload("风景.jpg", PNG, mode="archive", title="风景照片", tags="旅行, 风景", summary="山间的风景")
        self.upload("clip.mp4", MP4, mode="archive", title="操作视频", tags="教程", summary="操作演示")
        listing = self.cl.get("/api/library?q=风景").get_json()["data"]
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["items"][0]["title"], "风景照片")
        self.assertEqual(listing["items"][0]["tags"], ["旅行", "风景"])
        videos = self.cl.get("/api/library?kind=video").get_json()["data"]
        self.assertEqual(videos["total"], 1)
        self.assertEqual(videos["items"][0]["kind"], "video")
        # global page search finds library files too
        sr = self.cl.get("/api/search?q=操作演示").get_json()["data"]
        self.assertTrue(any(r.get("type") == "file" and r["title"] == "操作视频" for r in sr["results"]))
        page = self.cl.get("/library").get_data(as_text=True)
        self.assertIn("媒体与文件库", page)
        self.assertIn("/library/upload", page)
        self.assertIn("整文件存档", page)
        self.assertIn("拆分为知识库", page)
        self.assertIn("风景照片", page)
        self.assertIn("viewport", page)
        en = self.cl.get("/library?lang=en").get_data(as_text=True)
        self.assertIn("Media &amp; File Library", en)
        self.assertIn("Whole-file archive", en)
        self.assertIn("Split into wiki pages", en)
        self.assertIn("Upload &amp; import", en)
        self.assertIn("Browse &amp; search media files", en)
        # search page renders file card
        sp = self.cl.get("/search?q=风景").get_data(as_text=True)
        self.assertIn("风景照片", sp)
        self.assertIn("/library/item/", sp)
        detail_en = self.cl.get("/library/item/1?lang=en").get_data(as_text=True)
        self.assertIn("File information", detail_en)
        self.assertIn("Download original", detail_en)

    def test_web_form_upload_archive_and_split(self):
        r = self.cl.post("/library/upload", data={
            "mode": "archive", "files": (io.BytesIO(PNG), "表单图片.png"),
            "title": "表单上传", "tags": "form", "author": "web-tester",
        }, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/library/item/", r.headers["Location"])
        item = self.svc.library.list_items(q="表单上传")["items"][0]
        self.assertEqual(item["title"], "表单上传")
        # single media split redirects to created page
        r2 = self.cl.post("/library/upload", data={
            "mode": "split", "files": (io.BytesIO(MP4), "表单视频.mp4"),
            "title": "表单视频拆分",
        }, content_type="multipart/form-data")
        self.assertEqual(r2.status_code, 302)
        self.assertIn("/wiki/", r2.headers["Location"])
        # unsupported split renders error page with 400
        r3 = self.cl.post("/library/upload", data={
            "mode": "split", "files": (io.BytesIO(b"raw-binary"), "bad.bin"),
        }, content_type="multipart/form-data")
        self.assertEqual(r3.status_code, 400)
        self.assertIn("整文件存档", r3.get_data(as_text=True))

    def test_markdown_media_embeds_and_preview(self):
        html = render_markdown("!video[演示](/media/library/abc)\n\n!audio[音频](/media/library/def)")
        self.assertIn('<video class="md-video-player"', html)
        self.assertIn('src="/media/library/abc"', html)
        self.assertIn('<audio class="md-audio-player"', html)
        bad = render_markdown("!video[x](javascript:alert(1))")
        self.assertNotIn("<video", bad)
        preview = self.cl.post("/api/preview", json={"content": "![图](/media/library/a.png)\n\n!video[v](/media/library/v.mp4)"})
        self.assertEqual(preview.status_code, 200)
        self.assertIn("<video", preview.get_json()["html"])
        # editor includes media library picker and toolbar button
        edit = self.cl.get("/new").get_data(as_text=True)
        self.assertIn('data-md="media"', edit)
        self.assertIn('id="mediaPicker"', edit)
        js = self.cl.get("/static/wiki.js").get_data(as_text=True)
        self.assertIn("openMediaPicker", js)

    # ------------------------------------------------------------ MCP / API paths / CLI
    def test_api_submit_paths_and_mcp_tools(self):
        src_dir = os.path.join(self.tmp, "incoming")
        os.makedirs(src_dir)
        img_path = os.path.join(src_dir, "本地图片.png")
        vid_path = os.path.join(src_dir, "本地视频.mp4")
        with open(img_path, "wb") as f:
            f.write(PNG)
        with open(vid_path, "wb") as f:
            f.write(MP4)
        # JSON paths API (whole-file archive)
        r = self.cl.post("/api/library/submit", json={
            "paths": [img_path], "mode": "archive", "title": "路径图片", "tags": ["api", "路径"],
        })
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["data"]["ok_count"], 1)
        # MCP tools/list exposes the 5 library tools + en localization
        init = self.core.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        listed = self.core.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"lang": "en"}})
        names = [t["name"] for t in listed["result"]["tools"]]
        for name in ("wiki_library_capabilities", "wiki_library_list", "wiki_library_get",
                     "wiki_library_submit", "wiki_library_split"):
            self.assertIn(name, names)
        tool = [t for t in listed["result"]["tools"] if t["name"] == "wiki_library_submit"][0]
        self.assertIn("whole-file archive", tool["description"])
        # MCP call capabilities
        res, cap = self.mcp_call("wiki_library_capabilities", {})
        self.assertFalse(res["isError"])
        self.assertTrue(cap["ok"])
        self.assertIn("archive", [m["id"] for m in cap["data"]["modes"]])
        # MCP submit split video path
        res, sub = self.mcp_call("wiki_library_submit", {
            "paths": [vid_path], "mode": "split", "title": "MCP视频", "tags": "mcp, video",
        })
        self.assertFalse(res["isError"])
        self.assertTrue(sub["ok"])
        self.assertEqual(sub["data"]["media_pages"], 1)
        vid_item = sub["data"]["items"][0]["item"]
        self.assertEqual(vid_item["page_slug"], "mcp视频")
        # MCP list & get
        res, lst = self.mcp_call("wiki_library_list", {"q": "MCP视频", "kind": "video"})
        self.assertFalse(res["isError"])
        self.assertEqual(lst["data"]["total"], 1)
        res, got = self.mcp_call("wiki_library_get", {"id": vid_item["sha256"]})
        self.assertFalse(res["isError"])
        self.assertEqual(got["data"]["id"], vid_item["id"])
        # split archived item via MCP (image -> page)
        res, spl = self.mcp_call("wiki_library_split", {"id": got["data"]["id"]})
        self.assertFalse(res["isError"])
        self.assertEqual(spl["data"]["target"], "page")
        # missing id -> error envelope
        res, err = self.mcp_call("wiki_library_get", {"id": "does-not-exist"})
        self.assertTrue(res["isError"])
        self.assertEqual(err["error"]["code"], "NOT_FOUND")
        # archive a binary via MCP
        bin_path = os.path.join(src_dir, "资料.bin")
        with open(bin_path, "wb") as f:
            f.write(b"\x01\x02\x03\x04")
        res, arc = self.mcp_call("wiki_library_submit", {"path": bin_path, "mode": "archive"})
        self.assertFalse(res["isError"])
        self.assertEqual(arc["data"]["items"][0]["item"]["kind"], "other")
        # invalid mode -> error
        res, bad = self.mcp_call("wiki_library_submit", {"paths": [bin_path], "mode": "bogus"})
        self.assertTrue(res["isError"])
        self.assertEqual(bad["error"]["code"], "INVALID_ARGUMENT")

    def test_cli_library_commands(self):
        cfg_path = os.path.join(self.tmp, "cli_config.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"data_dir": self.tmp, "db_path": os.path.join(self.tmp, "wiki.db")}, f)
        sample = os.path.join(self.tmp, "视频样本.mp4")
        with open(sample, "wb") as f:
            f.write(MP4)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["ZWIKI_LF_SKIP_LOCAL"] = "1"
        exe = sys.executable
        p = subprocess.run([exe, os.path.join(ROOT, "wiki_cli.py"), "--config", cfg_path,
                            "library", "submit", sample, "--mode", "split", "--title", "CLI视频", "--json"],
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        data = json.loads(p.stdout)
        self.assertEqual(data["ok_count"], 1)
        self.assertEqual(data["items"][0]["page"]["slug"], "cli视频")
        p2 = subprocess.run([exe, os.path.join(ROOT, "wiki_cli.py"), "--config", cfg_path,
                             "library", "list", "--kind", "video", "--json"],
                            capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(p2.returncode, 0, p2.stderr + p2.stdout)
        listing = json.loads(p2.stdout)
        self.assertTrue(any(it["title"] == "CLI视频" for it in listing["items"]))
        p3 = subprocess.run([exe, os.path.join(ROOT, "wiki_cli.py"), "--config", cfg_path,
                             "library", "get", str(listing["items"][0]["id"]), "--json"],
                            capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(p3.returncode, 0, p3.stderr + p3.stdout)
        self.assertEqual(json.loads(p3.stdout)["title"], "CLI视频")


if __name__ == "__main__":
    unittest.main(verbosity=2)