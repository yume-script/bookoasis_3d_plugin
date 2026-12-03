# -*- coding: utf-8 -*-
import ast
import base64
import os

import pytest

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakecore  # noqa: E402

ROOT = fakecore.ROOT


@pytest.fixture()
def prov(tmp_path):
    fakecore.SESSION.clear()
    fakecore.SESSION.update(username="admin", role="admin")
    p, _ = fakecore.setup(str(tmp_path))
    return p


def test_no_subprocess_anywhere():
    """BookOasis는 subprocess·os.system을 쓰는 플러그인을 막는다 (metadata_factory의 AST 검사와 같은 규칙)"""
    hits = []
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("libs", ".git", "tests")]
        for n in files:
            if not n.endswith(".py"):
                continue
            path = os.path.join(root, n)
            tree = ast.parse(open(path, encoding="utf-8").read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "subprocess" for a in node.names):
                    hits.append(path)
                if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "subprocess":
                    hits.append(path)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
                        and node.func.value.id == "os" and node.func.attr in ("system", "popen", "spawnl", "spawnv", "execv", "execl", "fork"):
                    hits.append(path)
    assert not hits


def test_page_has_shim_and_app(prov):
    res = prov.run_context_menu_action("general", "page", {})
    html = res["html"]
    assert res["success"] and html.lower().startswith("<!doctype html>")
    assert html.index("__BO3D_PID") < html.index("three.min.js")
    assert "library3d/app.js" not in html and 'src="shell.js"' not in html and 'href="theme.css"' not in html
    assert "leaveLibrary" in html   # app.js 본문이 들어감


def test_data_admin_sees_adult(prov):
    r = fakecore.call(prov, "GET", "data")
    assert r["status"] == 200
    keys = [x["key"] for x in r["json"]["libraries"]]
    assert "general:1" in keys and "adult:1" in keys
    assert r["json"]["me"]["role"] == "admin" and r["json"]["brunch_on"] is False


def test_viewer_without_adult(prov):
    fakecore.SESSION.update(username="kim", role="user")
    r = fakecore.call(prov, "GET", "data")
    assert [x["key"] for x in r["json"]["libraries"]] == ["general:1"]
    assert fakecore.call(prov, "GET", "cover", {"k": "adult:1"})["status"] == 403
    assert fakecore.call(prov, "GET", "agents")["status"] == 403
    assert fakecore.call(prov, "POST", "settings", body={"libraries": None})["status"] == 403
    fakecore.SESSION["has_adult_access"] = 1
    r = fakecore.call(prov, "GET", "data")
    assert "adult:1" in [x["key"] for x in r["json"]["libraries"]]


def test_cover_from_core_covers_dir(prov):
    r = fakecore.call(prov, "GET", "cover", {"k": "general:1"})
    assert r["status"] == 200 and r["ctype"] == "image/jpeg"
    assert base64.b64decode(r["b64"])[:2] == b"\xff\xd8"


def test_reader_pages(prov):
    info = fakecore.call(prov, "GET", "book", {"b": "general:1"})["json"]
    assert info["kind"] == "images" and info["count"] == 3
    r = fakecore.call(prov, "GET", "page", {"b": "general:1", "i": "1"})
    assert r["status"] == 200 and base64.b64decode(r["b64"])[:4] == b"\x89PNG"
    vols = fakecore.call(prov, "GET", "volumes", {"k": "general:1"})["json"]["volumes"]
    assert vols and vols[0]["key"] == "general:1"
    kiosk = fakecore.call(prov, "GET", "kiosk", {"b": "general:1"})["json"]["url"]
    assert kiosk == "/?kiosk=1&book=1&type=general"


def test_pdf_goes_to_bookoasis_viewer(prov):
    info = fakecore.call(prov, "GET", "book", {"b": "general:2"})["json"]
    assert info["kind"] == "unsupported"


def test_presence_and_chat(prov):
    r = fakecore.call(prov, "POST", "presence", body={"cid": "abc", "floor": "general", "x": 1, "z": 2})
    assert r["status"] == 200
    r = fakecore.call(prov, "POST", "say", body={"cid": "abc", "floor": "general", "text": "안녕하세요"})
    assert r["status"] == 200
    fakecore.SESSION.update(username="lee", role="user")
    r = fakecore.call(prov, "POST", "presence", body={"cid": "zz", "floor": "general", "x": 0, "z": 0})
    names = [o.get("user") for o in r["json"].get("others", [])]
    assert "admin" in names
    assert any("안녕하세요" in str(c.get("text")) for c in r["json"].get("chat", []))
    assert fakecore.call(prov, "POST", "leave", body={"cid": "zz"})["status"] == 200


def test_settings_saved_in_data_dir(prov, tmp_path):
    r = fakecore.call(prov, "POST", "ai/settings", body={"provider": "openai", "base_url": "https://example.invalid/v1", "model": "m", "ask": True})
    assert r["status"] == 200, r
    assert os.path.isfile(os.path.join(str(tmp_path), "data", "settings.json"))
    assert fakecore.call(prov, "GET", "ai/settings")["json"]["model"] == "m"


def test_db_tools(prov):
    from importlib import import_module
    ai = import_module("plugins.metadata.%s.boa3d.lib3d_ai" % os.path.basename(ROOT))
    t = ai.DbTools()
    text, bad = t.call("search_books", {"query": "테스트"})
    assert not bad and "테스트 만화" in text
    text, bad = t.call("search_books", {"query": "성인"})
    assert not bad and "성인 시리즈" not in text
    text, bad = t.call("get_library_stats", {})
    assert not bad and "만화" in text
    assert fakecore.call(prov, "GET", "ai/test")["json"]["servers"][0]["name"] == "bookoasis"


def test_not_yet_features(prov):
    for p in ("jazz/stations", "brunch/today", "pixiv/list", "ym/sources", "arcade", "media", "pdf"):
        assert fakecore.call(prov, "GET", p)["status"] == 404


def test_layout_defaults_to_basic_library(prov):
    assert fakecore.call(prov, "GET", "data")["json"]["layout"] == "basic"
    r = fakecore.call(prov, "POST", "settings", body={"models": "basic", "layout": "maze"})
    assert r["json"]["layout"] == "maze"
    assert fakecore.call(prov, "GET", "data")["json"]["layout"] == "maze"
    fakecore.call(prov, "POST", "settings", body={"layout": "bogus"})
    assert fakecore.call(prov, "GET", "data")["json"]["layout"] == "basic"


def test_no_mcp_settings(prov):
    s = fakecore.call(prov, "GET", "ai/settings")["json"]
    assert "mcp_command" not in s and "mcp_servers" not in s
    t = fakecore.call(prov, "GET", "ai/test")["json"]
    assert [x["name"] for x in t["servers"]] == ["bookoasis", "기본 도구"]
    from importlib import import_module
    ai = import_module("plugins.metadata.%s.boa3d.lib3d_ai" % os.path.basename(ROOT))
    assert not hasattr(ai, "HttpMcpClient") and not hasattr(ai, "McpClient")


def test_doumi_vendored_unchanged():
    """doumi/는 독서도우미 저장소 파일 그대로 (BO3D 연결은 boa3d/doumi_bridge.py에서만)"""
    import json
    names = sorted(os.listdir(os.path.join(ROOT, "doumi")))
    assert "reading_doumi.py" in names and "script.js" in names and "UPSTREAM" in names
    text = open(os.path.join(ROOT, "doumi", "VERSION"), encoding="utf-8").read()
    assert json.loads(text if text.strip().startswith("{") else "{" + text + "}")["plugin version"]
    assert "'/api/media/dashboard/widgets/reading_doumi/data'" in open(os.path.join(ROOT, "doumi", "script.js"), encoding="utf-8").read()


def test_doumi_schema_and_home_widget(prov):
    keys = [x["key"] for x in prov.config_schema]
    assert "LLM_API_KEY" in keys and "CHARACTER_NAME" in keys
    assert prov.home_widget and prov.home_widget["sessions"] == "all"
    assert prov.category_tab["title"] == "3D 서재"


def test_doumi_js_points_to_bo3d(prov):
    res = prov.run_context_menu_action("general", "doumi_js", {})
    assert res["success"] and res["version"]
    assert "/api/media/dashboard/widgets/bookoasis_3d_plugin/data" in res["js"]
    assert "widgets/reading_doumi/data" not in res["js"]


def test_doumi_greeting_and_commands(prov):
    fakecore.REQUEST_ARGS.clear()
    fakecore.PLUGIN_CONFIG.clear()
    r = prov.get_dashboard_data("general")
    assert r["success"] and "LLM_API_KEY" in r["reply"]
    assert r["items"][0]["widget_type"] == "reading_doumi" and r["items"][0]["bo3d"] is True
    fakecore.PLUGIN_CONFIG["bookoasis_3d_plugin"] = {"LLM_API_KEY": "x", "CHARACTER_NAME": "북비"}
    fakecore.REQUEST_ARGS["message"] = "/통계"
    r = prov.get_dashboard_data("general")
    assert r["success"] and "2" in r["reply"], r
    fakecore.REQUEST_ARGS["message"] = "/읽는중 테스트 만화"
    r = prov.get_dashboard_data("general")
    assert r["success"], r
    cfg = fakecore.PLUGIN_CONFIG["bookoasis_3d_plugin"]
    assert cfg.get("_CHAT_HISTORY")   # 대화 기록이 BO3D 플러그인 설정에 저장됨
    fakecore.REQUEST_ARGS.clear()


def test_bundles_up_to_date():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_bundles
    for name, text in build_bundles.build().items():
        assert open(os.path.join(ROOT, name), encoding="utf-8").read() == text, name + " - python3 tools/build_bundles.py"


def test_doumi_on_off(prov):
    fakecore.REQUEST_ARGS.clear()
    fakecore.PLUGIN_CONFIG.clear()
    assert prov.config_schema[0]["key"] == "DOUMI_ENABLED"
    st = prov.run_context_menu_action("general", "doumi", {})
    assert st["enabled"] is True and st["on"] is True
    # 사람마다 끄기: 마스코트를 주지 않고, 홈 위젯은 카드만, 다른 사람은 그대로
    assert prov.run_context_menu_action("general", "doumi", {"on": False})["on"] is False
    assert prov.run_context_menu_action("general", "doumi_js", {})["success"] is False
    r = prov.get_dashboard_data("general")
    assert r["success"] and r["items"][0]["doumi_me"] is False and "reply" not in r
    fakecore.REQUEST_ARGS["message"] = "/통계"
    assert prov.get_dashboard_data("general")["success"] is False
    fakecore.REQUEST_ARGS.clear()
    fakecore.SESSION.update(username="other")
    assert prov.run_context_menu_action("general", "doumi_js", {})["success"] is True
    fakecore.SESSION.update(username="admin")
    assert prov.run_context_menu_action("general", "doumi", {"on": True})["on"] is True
    # 관리자가 끄기: 모두 꺼짐
    fakecore.PLUGIN_CONFIG["bookoasis_3d_plugin"] = {"DOUMI_ENABLED": "0"}
    assert prov.run_context_menu_action("general", "doumi", {})["enabled"] is False
    assert prov.run_context_menu_action("general", "doumi_js", {})["success"] is False
    r = prov.get_dashboard_data("general")
    assert r["success"] and r["items"][0]["doumi"] is False
    fakecore.PLUGIN_CONFIG.clear()


def test_doumi_works_without_standalone_plugin(prov):
    """독서도우미 플러그인(plugins/metadata/reading_doumi)을 따로 설치하지 않아도 내장본으로 동작"""
    fakecore.REQUEST_ARGS.clear()
    fakecore.PLUGIN_CONFIG.clear()
    assert not os.path.isdir(os.path.join(os.path.dirname(ROOT), "reading_doumi"))
    r = prov.get_dashboard_data("general")
    assert r["success"] and "플러그인 > 3D 서재 (BO3D) + 독서도우미" in r["reply"] and "> 독서도우미에서" not in r["reply"]
    assert prov.run_context_menu_action("general", "doumi_js", {})["success"]
    fakecore.REQUEST_ARGS["message"] = "안녕"
    r = prov.get_dashboard_data("general")
    assert r["success"] is False and "3D 서재 (BO3D) + 독서도우미" in r["error"]
    fakecore.REQUEST_ARGS.clear()
    assert "plugins.metadata.reading_doumi" not in sys.modules
