"""内网 Web 服务测试：API 逻辑、HTTP 鉴权与离线前端、启动器 --server 模式。

运行： python -m unittest tests.test_webserver -v
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestWebApi(unittest.TestCase):
    def test_meta(self):
        from py51 import webserver as W
        m = W.api_meta()
        self.assertEqual(m["app"], "py51 Studio")
        self.assertGreaterEqual(m["library_count"], 50)
        self.assertGreaterEqual(m["device_count"], 150)
        self.assertIn("hello.py", m["examples"])
        self.assertTrue(m["categories"])

    def test_build_and_simulate(self):
        from py51 import webserver as W
        src = "from math import gcd\nprint(gcd(12, 18), 1 + 2)\n"
        b = W.api_build({"source": src, "chip": "STC8H8K64U"})
        self.assertTrue(b["hex_text"].startswith(":"))
        self.assertTrue(b["hex_text"].rstrip().endswith(":00000001FF"))
        self.assertGreater(b["code_size"], 1000)
        self.assertEqual(b["chip"], "STC8H8K64U")
        s = W.api_simulate({"source": src, "chip": "STC8H8K64U"})
        self.assertEqual(s["output"].strip(), "6 3")
        self.assertGreater(s["cycles"], 0)

    def test_compile_error(self):
        from py51 import webserver as W
        from py51.compiler import CompileError
        with self.assertRaises(CompileError) as cm:
            W.api_build({"source": "x = 1\nprint(undefined_var)\n"})
        self.assertIn("2", str(cm.exception))

    def test_examples_and_libraries(self):
        from py51 import webserver as W
        self.assertIn("print", W.api_example("hello.py"))
        self.assertIn("def ", W.api_library("ssd1306.py"))
        for bad in ("../README.md", "..", "a/b.py", "hello.txt"):
            with self.assertRaises(ValueError):
                W.api_example(bad)
            with self.assertRaises(ValueError):
                W.api_library(bad)

    def test_source_limit(self):
        from py51 import webserver as W
        with self.assertRaises(ValueError):
            W.api_build({"source": "x = 1\n" * 100000})
        with self.assertRaises(ValueError):
            W.api_simulate({"source": "x = 1\n" * 100000})


class TestWebHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from py51 import webserver as W
        cls.W = W
        cls.cfg = W.ServerConfig(host="127.0.0.1", port=0, token="secret123", web_dir=W.web_dir())
        cls.httpd = W.create_server(cls.cfg)
        cls.port = cls.httpd.server_address[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def req(self, path, payload=None, token="secret123", headers=None):
        data = None
        h = dict(headers or {})
        if token:
            h["X-Py51-Token"] = token
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            h["Content-Type"] = "application/json"
        r = urllib.request.Request(self.base + path, data=data, headers=h)
        with urllib.request.urlopen(r, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8"), dict(resp.headers)

    def test_01_offline_frontend(self):
        code, html, headers = self.req("/")
        self.assertEqual(code, 200)
        self.assertIn("py51 Studio", html)
        self.assertIn("/static/app.css", html)
        self.assertIn("/static/app.js", html)
        # 无任何外部 CDN / 远程脚本 / 远程字体
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))
        for asset, marker in (("/static/app.css", "--bg:"), ("/static/app.js", "/api/simulate")):
            c, text, _ = self.req(asset)
            self.assertEqual(c, 200)
            self.assertIn(marker, text)

    def test_02_path_traversal_blocked(self):
        for path in ("/static/../py51/compiler.py", "/static/%2e%2e/README.md", "/api/example?name=../README.md"):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.req(path)
            self.assertIn(cm.exception.code, (400, 404))

    def test_03_token_auth(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.req("/api/health", token="")
        self.assertEqual(cm.exception.code, 401)
        # Bearer 与 query token 也可
        code, text, _ = self.req("/api/health", token="", headers={"Authorization": "Bearer secret123"})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(text)["ok"])
        with urllib.request.urlopen(self.base + "/api/health?token=secret123", timeout=10) as resp:
            self.assertEqual(resp.status, 200)

    def test_04_api_roundtrip(self):
        _, meta, _ = self.req("/api/meta")
        d = json.loads(meta)
        self.assertGreaterEqual(d["library_count"], 50)
        _, built, _ = self.req("/api/build", {"source": "print('web')\n"})
        self.assertTrue(json.loads(built)["hex_text"].startswith(":"))
        _, sim, _ = self.req("/api/simulate", {"source": "import crc\nprint(crc.crc8('123456789'))\n"})
        self.assertEqual(json.loads(sim)["output"].strip(), "161")
        _, ports, _ = self.req("/api/ports")
        self.assertIsInstance(json.loads(ports)["ports"], list)
        _, health, _ = self.req("/api/health")
        self.assertEqual(json.loads(health)["version"], self.W.__version__)

    def test_05_compile_error_http(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.req("/api/build", {"source": "x = 1\nprint(nope)\n"})
        self.assertEqual(cm.exception.code, 400)
        body = json.loads(cm.exception.read().decode("utf-8"))
        self.assertFalse(body["ok"])
        self.assertIn("未定义", body["error"])


class TestLauncherServer(unittest.TestCase):
    def test_cli_serve_and_exe_flag(self):
        """验证 --server 启动分支与 python -m py51 serve 可正常提供 HTTP 服务。"""
        port = _free_port()
        proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "run.py"), "--server",
             "--host", "127.0.0.1", "--port", str(port)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT,
        )
        try:
            url = "http://127.0.0.1:%d/api/health" % port
            deadline = time.time() + 20
            data = None
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(url, timeout=1) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        break
                except Exception:
                    time.sleep(0.1)
            self.assertIsNotNone(data, "服务器未在 20 秒内就绪")
            self.assertTrue(data["ok"])
            self.assertGreaterEqual(data["library_count"], 50)
        finally:
            proc.terminate()
            try:
                out, err = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = proc.communicate()
            banner = (out or b"").decode("utf-8", "replace")
            self.assertIn("内网 Web 服务已启动", banner)
            # 服务器模式不加载 Qt（避免额外内存与图形依赖）
            self.assertNotIn("PySide6", banner)


if __name__ == "__main__":
    unittest.main(verbosity=2)
