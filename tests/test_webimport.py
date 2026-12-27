# -*- coding: utf-8 -*-
"""Tests for zWiki-LF web page mirror import (webimport + HTTP API + MCP)."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from zwikilf import config as cfgmod
from zwikilf.service import WikiService
from zwikilf.mcp import WikiMCPCore
from zwikilf.web import create_app

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"0" * 64


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/index.html":
            self._send(200, """<!doctype html><html><head><title>根页面 Root</title>
<link rel="stylesheet" href="/style.css"></head><body>
<article><h1>主标题</h1><p>正文内容 <a href="/child.html">子页面链接</a> 以及
<a href="/missing.html">坏链接</a>。</p>
<img src="/img/a.png" alt="图A"><video src="/vid/v.mp4"></video>
<a href="/doc.pdf">文档</a></article></body></html>""".encode("utf-8"), "text/html; charset=utf-8")
        elif p == "/child.html":
            self._send(200, """<html><head><title>子页面 Child</title></head><body>
<h2>子页正文</h2><p><a href="/grand.html">孙页面</a></p><img src="/img/a.png"></body></html>""".encode("utf-8"), "text/html; charset=utf-8")
        elif p == "/grand.html":
            self._send(200, """<html><head><title>孙页面 Grand</title></head><body>
<h3>孙页正文</h3><p><img src="/img/b.png"></p></body></html>""".encode("utf-8"), "text/html; charset=utf-8")
        elif p == "/style.css":
            self._send(200, b"body{background:url('/img/bg.png')}", "text/css")
        elif p == "/img/a.png":
            self._send(200, PNG, "image/png")
        elif p == "/img/b.png":
            self._send(200, PNG, "image/png")
        elif p == "/img/bg.png":
            self._send(200, PNG, "image/png")
        elif p == "/vid/v.mp4":
            self._send(200, MP4, "video/mp4")
        elif p == "/doc.pdf":
            self._send(200, b"%PDF-1.4 test", "application/pdf")
        else:
            self._send(404, b"not found", "text/plain")


class WebImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def _svc(self):
        tmp = tempfile.mkdtemp(prefix="zwiki-webimport-")
        cfg = cfgmod.load_config(None)
        cfg = dict(cfg)
        cfg["data_dir"] = tmp
        cfg["log_dir"] = os.path.join(tmp, "logs")
        cfg["db_path"] = os.path.join(tmp, "wiki.db")
        cfg["root"] = ROOT
        os.makedirs(cfg["log_dir"], exist_ok=True)
        return WikiService(cfg), cfg

    def test_mirror_without_links_downloads_media_and_strips_links(self):
        svc, _cfg = self._svc()
        res = svc.webimport.import_url(self.base + "/index.html", include_links=False,
                                       title="", tags="web,test")
        self.assertTrue(res["ok"])
        self.assertEqual(res["pages"], 1)
        self.assertGreaterEqual(res["assets"], 4)
        slug = res["slug"]
        page = svc.get_page(slug)
        content = page["content"]
        self.assertIn("/media/webarchive/", content)
        self.assertIn("主标题", content)
        self.assertNotIn("child.html", content)
        self.assertNotIn("missing.html", content)
        job_dir = os.path.join(svc.webimport.archive_root, res["job_id"])
        raw = open(os.path.join(job_dir, "index.html"), encoding="utf-8").read()
        self.assertNotIn("<a ", raw)
        self.assertNotIn("child.html", raw)
        self.assertIn("/media/webarchive/%s/assets/" % res["job_id"], raw)
        # stylesheet CSS url() localized
        css_files = [f for f in os.listdir(os.path.join(job_dir, "assets")) if f.endswith(".css")]
        self.assertTrue(css_files)
        css_text = open(os.path.join(job_dir, "assets", css_files[0]), encoding="utf-8").read()
        self.assertIn("/media/webarchive/", css_text)
        self.assertNotIn("url('/img/bg.png')", css_text)

    def test_mirror_with_links_depth_and_strip_broken(self):
        svc, _cfg = self._svc()
        res = svc.webimport.import_url(self.base + "/index.html", include_links=True,
                                       depth=1, title="链接镜像")
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["pages"], 2)
        root = svc.get_page(res["slug"])["content"]
        child = svc.get_page("子页面 Child")
        self.assertIn("/wiki/", root)
        self.assertNotIn("missing.html", root)
        self.assertIn("子页正文", child["content"])
        self.assertIn("/media/webarchive/", child["content"])
        # depth 2 should include grandchild
        svc2, _cfg2 = self._svc()
        res2 = svc2.webimport.import_url(self.base + "/index.html", include_links=True, depth=2)
        self.assertGreaterEqual(res2["pages"], 3)
        self.assertTrue(svc2.get_page("孙页面 Grand")["content"])

    def test_http_api_curl_style_form_and_media_route(self):
        svc, cfg = self._svc()
        app = create_app(cfg, svc)
        client = app.test_client()
        r = client.get("/api/webimport?url=" + self.base + "/index.html")
        self.assertEqual(r.status_code, 200, r.data[:300])
        data = r.get_json()["data"]
        self.assertTrue(data["ok"])
        r2 = client.get("/media/webarchive/%s/index.html" % data["job_id"])
        self.assertEqual(r2.status_code, 200)
        self.assertIn("主标题", r2.get_data(as_text=True))
        r3 = client.post("/api/webimport", json={"url": self.base + "/child.html",
                                                 "include_links": False, "title": "API 子页"})
        self.assertEqual(r3.status_code, 200, r3.data[:300])
        page = svc.get_page("API 子页")
        self.assertIn("子页正文", page["content"])
        page_html = client.get("/import").get_data(as_text=True)
        self.assertIn("网页整页搬到 Wiki", page_html)

    def test_mcp_tool_import_web(self):
        svc, cfg = self._svc()
        core = WikiMCPCore(svc, cfg)
        self.assertIn("wiki_import_web", core.tool_names())
        res = core.call_tool("wiki_import_web", {"url": self.base + "/grand.html",
                                                 "title": "MCP 网页"})
        payload = json.loads(res["content"][0]["text"])
        self.assertTrue(payload.get("ok"), payload)
        self.assertIn("孙页正文", svc.get_page("MCP 网页")["content"])

    def test_crawler_supplied_html_uses_same_pipeline(self):
        svc, _cfg = self._svc()
        html = ("<html><head><title>爬虫页面</title></head><body><h1>爬虫抓到的内容</h1>"
                "<img src='%s/img/a.png'><a href='%s/child.html'>外链</a></body></html>"
                % (self.base, self.base))
        res = svc.webimport.import_url(self.base + "/crawled.html", html=html,
                                       include_links=False, title="爬虫入库")
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["assets"], 1)
        content = svc.get_page("爬虫入库")["content"]
        self.assertIn("爬虫抓到的内容", content)
        self.assertIn("/media/webarchive/", content)
        self.assertNotIn("child.html", content)


if __name__ == "__main__":
    unittest.main(verbosity=2)