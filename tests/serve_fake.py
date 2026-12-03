# -*- coding: utf-8 -*-
"""브라우저 확인용 가짜 BookOasis: / (플러그인 탭처럼 index.html을 넣고 script.js를 new Function으로 실행),
POST /api/media/context-menu/book/plugins/action, GET /covers/… . 사용: python3 tests/serve_fake.py 포트"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakecore  # noqa: E402

PROV, TMP = fakecore.setup()
ROOT = fakecore.ROOT


def _read(n):
    with open(os.path.join(ROOT, n), encoding="utf-8") as f:
        return f.read()


HOST = """<!doctype html><html><head><meta charset="utf-8"><title>fake BookOasis</title><style>%s</style></head>
<body style="margin:0;background:#222;color:#eee"><div style="height:56px">BookOasis 위쪽 바</div><div id="c"></div>
<script>var c=document.getElementById('c'); c.innerHTML=%s; new Function('pluginId','container',%s)('bookoasis_3d_plugin', c);</script>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            html = HOST % (_read("style.css"), json.dumps(_read("index.html")), json.dumps(_read("script.js")))
            return self._send(200, html.encode(), "text/html; charset=utf-8")
        if path.startswith("/covers/"):
            p = os.path.join(TMP, "covers", path[8:])
            if os.path.isfile(p):
                return self._send(200, open(p, "rb").read(), "image/png")
        return self._send(404, b"{}", "application/json")

    def do_POST(self):
        if self.path != "/api/media/context-menu/book/plugins/action":
            return self._send(404, b"{}", "application/json")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        res = PROV.run_context_menu_action(body.get("type"), body.get("action_id"), body.get("context") or {})
        return self._send(200 if res.get("success") else 400, json.dumps(res, ensure_ascii=False).encode(), "application/json")


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1] if len(sys.argv) > 1 else 8765)), H).serve_forever()
