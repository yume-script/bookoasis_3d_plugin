# -*- coding: utf-8 -*-
"""3D 서재 화면 한 장 만들기: web/index.html에 theme.css·shim·app.js를 끼워 넣은 HTML (iframe srcdoc용)

플러그인 UI는 innerHTML로 들어가 <script src>가 돌지 않고, 플러그인 정적 파일 주소도 없다.
그래서 화면 전체를 문자열로 만들어 RPC 'page'로 내려 주고, script.js가 iframe srcdoc에 넣는다.
srcdoc iframe은 BookOasis와 같은 출처라 로그인 쿠키·localStorage를 그대로 쓴다.
"""
import os
import re
import threading

from . import config

WEB = os.path.join(config.PLUGIN_DIR, "web")
_CACHE = {"sig": None, "html": ""}
_LOCK = threading.Lock()

# 플러그인 안에서 달라지는 모양: BookOasis 화면 위쪽 바가 없으니 서재를 창 높이에 맞추고, 로그아웃 단추는 숨긴다
PLUGIN_CSS = """
html, body { height: 100%; }
body { overflow: hidden; padding: 0 !important; }
main.gdw-page { padding: 0 !important; }
.l3d-wrap { height: 100vh !important; min-height: 320px; border-radius: 0 !important; }
#l3d-left-out { display: none !important; }
"""


def _read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def _inline_js(text):
    """<script> 안에 넣어도 끝나지 않게"""
    return text.replace("</script", "<\\/script").replace("<!--", "<\\!--")


def _sig():
    out = []
    for n in ("index.html", "app.js", "theme.css", "shim.js"):
        try:
            out.append(os.path.getmtime(os.path.join(WEB, n)))
        except OSError:
            out.append(0)
    return tuple(out)


def build(plugin_id="bookoasis_3d_plugin"):
    sig = _sig() + (plugin_id,)
    with _LOCK:
        if _CACHE["sig"] == sig:
            return _CACHE["html"]
    html = _read("index.html")
    html = re.sub(r'\s*<link rel="(?:apple-touch-icon|manifest)"[^>]*>', "", html)
    html = html.replace('<link rel="stylesheet" href="theme.css">',
                        "<style>\n" + _read("theme.css") + "\n" + PLUGIN_CSS + "</style>")
    shim = "<script>window.__BO3D_PID = %s;\n%s</script>" % (
        '"' + re.sub(r"[^A-Za-z0-9_]", "", plugin_id) + '"', _inline_js(_read("shim.js")))
    # shim은 다른 어떤 스크립트보다 먼저 (fetch·img.src를 바꿔 두어야 한다)
    html = html.replace("<head>", "<head>\n" + shim, 1)
    html = html.replace('<script src="library3d/app.js"></script>', "<script>\n" + _inline_js(_read("app.js")) + "\n</script>")
    html = html.replace('<script src="shell.js"></script>', "")
    with _LOCK:
        _CACHE.update(sig=sig, html=html)
    return html
