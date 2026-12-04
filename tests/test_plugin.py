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


def test_pdf_reads_in_library_via_core(prov):
    info = fakecore.call(prov, "GET", "book", {"b": "general:2"})["json"]
    assert info["kind"] == "pdf" and info["src"] == "/api/media/pdf?db_type=general&book_id=2"
    assert fakecore.call(prov, "GET", "pdf", {"b": "general:2"})["json"]["url"] == info["src"]


def test_single_file_video_uses_core_stream(prov):
    info = fakecore.call(prov, "GET", "book", {"b": "video:1"})["json"]
    assert info["kind"] == "video" and info["count"] == 1
    assert info["tracks"][0]["src"] == "/api/media/pdf?db_type=video&book_id=1"


def test_folder_audiobook_tracks_come_in_chunks(prov):
    info = fakecore.call(prov, "GET", "book", {"b": "audiobook:1"})["json"]
    assert info["kind"] == "audio" and info["count"] == 2
    assert info["tracks"][1]["src"] == "api/lib3d/media?b=audiobook%3A1&i=1"
    got, o = b"", 0
    while True:
        j = fakecore.call(prov, "GET", "media", {"b": "audiobook:1", "i": "1", "o": str(o)})["json"]
        assert j["ctype"] == "audio/mpeg"
        got += base64.b64decode(j["b64"])
        o = j["o"] + j["n"]
        if o >= j["size"] or not j["n"]:
            break
    assert got == bytes([1]) * (5 * 1024 * 1024 + 10)


def test_media_respects_session_access(prov):
    fakecore.SESSION.clear()
    fakecore.SESSION.update(username="lee", role="user")
    assert fakecore.call(prov, "GET", "media", {"b": "audiobook:1", "i": "0"})["status"] == 403
    fakecore.SESSION.update(has_audiobook_access=1)
    assert fakecore.call(prov, "GET", "media", {"b": "audiobook:1", "i": "0"})["status"] == 200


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


def test_buildings_absent_without_plugins(prov):
    d = fakecore.call(prov, "GET", "data")["json"]
    assert d["buildings"] == {"brunch": False, "pixiv": False, "arcade": False, "cinema": False, "jazz": True}
    assert d["brunch_on"] is False and d["arcade"] == [] and d["ymproxy"] is False and d["pixiv"]["enabled"] is False
    for p in ("brunch/today", "pixiv/list", "ym/sources", "arcade"):
        assert fakecore.call(prov, "GET", p)["status"] == 404, p
    assert fakecore.call(prov, "POST", "brunch/tts", body={"voice": "x", "text": "y"})["status"] == 404


def test_jazz_is_built_in(prov):
    st = fakecore.call(prov, "GET", "jazz/stations")["json"]["stations"]
    assert st and "url" not in st[0]
    r = fakecore.call(prov, "GET", "jazz/stream", {"s": st[0]["id"]})["json"]
    assert r["url"].startswith("https://")


def _brunch_module():
    import types
    m = types.ModuleType("fake_ym_brunch")
    m.fetch_list = lambda day, sort, next_url=None: {"items": [{"title": "회차", "book_title": "책", "author": "작가", "is_new": True}], "next": None}
    m.fetch_article = lambda u, n: {"title": "글 %s/%s" % (u, n), "html": "<p>본문</p>"}
    m.tts_voices = lambda: {"available": True, "voices": [{"id": "ko-KR-SunHiNeural"}]}
    m.tts_audio = lambda voice, text: b"ID3fake"
    return m


def test_buildings_follow_installed_plugins(prov, tmp_path):
    import sys
    import types
    plugins = os.environ["BO3D_PLUGINS_DIR"]
    # 브런치: 그 플러그인 모듈의 함수를 그대로
    bm = _brunch_module()
    sys.modules[bm.__name__] = bm
    Brunch = type("BrunchSerialProvider", (), {"__module__": bm.__name__, "id": "ym_brunch"})
    fakecore.add_sibling(plugins, "ym_brunch", Brunch())
    # 오락실: games/ 폴더
    game_js = "window.YmMiniGameHub.register('omok', {}, function (c, hub) { return { init: function () { hub.setStatusBadge('PLAYING', 'playing'); } }; });"
    fakecore.add_sibling(plugins, "ym_mini_game", types.SimpleNamespace(id="ym_mini_game"), {
        "games/omok/manifest.json": '{"id": "omok", "name": "⚫ 오목 (Omok)", "icon": "fa-solid fa-circle-dot", "order": 4}',
        "games/omok/template.html": "<div class='omok'></div>", "games/omok/game.js": game_js, "games/omok/style.css": ".omok{color:red}"})
    # 영화관: M3U 소스
    m3u = tmp_path / "list.m3u"
    m3u.write_text('#EXTM3U\n#EXTINF:-1 tvg-id="kbs" tvg-logo="https://l/k.png" group-title="지상파",KBS1\n'
                   '#EXTVLCOPT:http-user-agent=UA1\nhttps://example.invalid/kbs.m3u8\n# 주석\nhttps://example.invalid/bare.ts\n', encoding="utf-8")
    slots = [{"enabled": True, "name": "개인", "m3u": m3u.as_uri(), "epg": ""}, {"enabled": False, "name": "꺼짐", "m3u": "https://x", "epg": ""}]
    fakecore.add_sibling(plugins, "ym_m3u_player", types.SimpleNamespace(id="ym_m3u_player", get_dashboard_data=lambda db, limit=10: {"success": True, "slots": slots}))
    from importlib import import_module
    import_module("plugins.metadata.%s.boa3d.buildings" % os.path.basename(ROOT)).forget()

    d = fakecore.call(prov, "GET", "data")["json"]
    assert d["buildings"]["brunch"] and d["buildings"]["arcade"] and d["buildings"]["cinema"] and not d["buildings"]["pixiv"]
    assert d["brunch_on"] and d["ymproxy"] and d["ym_stream"] == "/api/webview/hls-proxy?url="
    assert d["arcade"] == [{"id": "omok", "name": "오목 (Omok)", "icon": "fa-solid fa-circle-dot"}]

    today = fakecore.call(prov, "GET", "brunch/today")["json"]
    assert today["fresh"] == 1 and today["items"][0]["title"] == "회차"
    assert fakecore.call(prov, "GET", "brunch/article", {"u": "a", "n": "3"})["json"]["title"] == "글 a/3"
    tts = fakecore.call(prov, "POST", "brunch/tts", body={"voice": "v", "text": "t"})
    assert tts["ctype"] == "audio/mpeg" and base64.b64decode(tts["b64"]) == b"ID3fake"

    page = fakecore.call(prov, "GET", "arcade", {"g": "omok"})["json"]["html"]
    assert "YmMiniGameHub" in page and ".omok{color:red}" in page and "l3d-arcade-close" in page

    # file:// 소스는 http(s)가 아니라 막힌다 - 파싱은 따로 확인
    assert fakecore.call(prov, "GET", "ym/sources")["json"]["sources"] == [{"type": "iptv", "id": "1", "name": "개인", "has_epg": False}]
    assert fakecore.call(prov, "GET", "ym/iptv/1/channels")["status"] == 404
    assert fakecore.call(prov, "GET", "ym/iptv/2/channels")["status"] == 404
    bmod = import_module("plugins.metadata.%s.boa3d.buildings" % os.path.basename(ROOT))
    ch = bmod.parse_m3u(m3u.read_text(encoding="utf-8"))
    assert ch[0] == {"name": "KBS1", "group": "지상파", "logo": "https://l/k.png", "tvg_id": "kbs", "ua": "UA1", "referer": "",
                     "url": "https://example.invalid/kbs.m3u8"}
    assert ch[1]["url"] == "https://example.invalid/bare.ts" and len(ch) == 2

    # 플러그인을 끄면 (PLUGIN_ENABLED_<id> = '0') 건물도 없어진다
    repo = types.ModuleType("repositories.metadata_repository")
    repo.MetadataRepository = types.SimpleNamespace(get_setting_value=lambda db, key: "0" if key == "PLUGIN_ENABLED_ym_brunch" else "1")
    sys.modules["repositories"] = types.ModuleType("repositories")
    sys.modules["repositories.metadata_repository"] = repo
    try:
        bmod.forget()
        d = fakecore.call(prov, "GET", "data")["json"]
        assert not d["brunch_on"] and d["buildings"]["arcade"]
    finally:
        del sys.modules["repositories.metadata_repository"], sys.modules["repositories"]
        bmod.forget()


def test_pixiv_uses_ranking_plugin_cookie(prov):
    import types
    from importlib import import_module
    px = import_module("plugins.metadata.%s.boa3d.lib3d_pixiv" % os.path.basename(ROOT))
    r = fakecore.call(prov, "POST", "settings", body={"pixiv": {"enabled": True, "building": "STUDIO"}})
    assert r["status"] == 200 and r["json"]["pixiv"]["installed"] is False and r["json"]["pixiv"]["enabled"] is False
    assert px.cookie() == ""
    fakecore.add_sibling(os.environ["BO3D_PLUGINS_DIR"], "pixiv_ranking", types.SimpleNamespace(id="pixiv_ranking", get_plugin_config=lambda db, default=None: {"PHPSESSID": "123_abcdefgh"}))
    import_module("plugins.metadata.%s.boa3d.buildings" % os.path.basename(ROOT)).forget()
    assert px.cookie() == "123_abcdefgh"
    d = fakecore.call(prov, "GET", "data")["json"]
    assert d["pixiv"]["enabled"] is True and d["pixiv"]["cookie_set"] is True
    fakecore.SESSION.clear()
    fakecore.SESSION.update(username="lee", role="user")
    assert fakecore.call(prov, "GET", "data")["json"]["pixiv"]["enabled"] is False   # 관람자에게는 (보이기 끔)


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


def test_doumi_shares_bo3d_ai_connection(prov):
    """독서도우미 LLM 칸이 비어 있으면 3D 서재 [AI 설정]의 연결(주소·키·모델)을 쓰고, 독서도우미 설정에는 저장하지 않는다"""
    from importlib import import_module
    bridge = import_module("plugins.metadata.%s.boa3d.doumi_bridge" % os.path.basename(ROOT))
    fakecore.REQUEST_ARGS.clear()
    fakecore.PLUGIN_CONFIG.clear()
    r = fakecore.call(prov, "POST", "ai/settings", body={"provider": "openai", "base_url": "http://192.168.0.26:4000/v1",
                                                        "model": "gemini-free3_1", "api_key": "sk-local"})
    assert r["status"] == 200, r
    d = bridge.make(prov.id)
    cfg = d.get_plugin_config("general", default={})
    assert cfg["LLM_BASE_URL"] == "http://192.168.0.26:4000/v1" and cfg["LLM_MODEL"] == "gemini-free3_1" and cfg["LLM_API_KEY"] == "sk-local"
    g = prov.get_dashboard_data("general")
    assert g["success"] and "LLM_API_KEY" not in g["reply"]   # 키 안내 대신 보통 인사
    fakecore.REQUEST_ARGS["message"] = "/통계"
    assert prov.get_dashboard_data("general")["success"]
    saved = fakecore.PLUGIN_CONFIG["bookoasis_3d_plugin"]
    assert saved.get("_CHAT_HISTORY") and not any(k in saved for k in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", bridge.FILLED))
    # 독서도우미 자체 키를 넣으면 그쪽 설정을 그대로
    fakecore.PLUGIN_CONFIG["bookoasis_3d_plugin"] = {"LLM_API_KEY": "own", "LLM_BASE_URL": "https://api.openai.com/v1", "LLM_MODEL": "m"}
    cfg = d.get_plugin_config("general", default={})
    assert cfg["LLM_API_KEY"] == "own" and cfg["LLM_BASE_URL"] == "https://api.openai.com/v1" and bridge.FILLED not in cfg
    # 키 없는 로컬 게이트웨이도
    fakecore.PLUGIN_CONFIG.clear()
    fakecore.call(prov, "POST", "ai/settings", body={"clear_key": True})
    assert d.get_plugin_config("general", default={})["LLM_API_KEY"] == "no-key"
    # anthropic이면 빌려 오지 않는다 (독서도우미는 OpenAI 호환만)
    fakecore.call(prov, "POST", "ai/settings", body={"provider": "anthropic"})
    assert not d.get_plugin_config("general", default={}).get("LLM_API_KEY")
    fakecore.REQUEST_ARGS.clear()
    schema = {f["key"]: f for f in prov.config_schema}
    assert schema["LLM_API_KEY"]["required"] is False and "3D 서재" in schema["LLM_API_KEY"]["label"]


def test_home_widget_does_not_show_mascot():
    src = open(os.path.join(ROOT, "dashboard.src.js"), encoding="utf-8").read()
    assert "BO3D_DOUMI.mount(" not in src and "BO3D_DOUMI.hideOnHome(card)" in src   # 홈에서는 마스코트를 띄우지 않고 숨김
    assert "hideOnHome" in open(os.path.join(ROOT, "doumi_mount.js"), encoding="utf-8").read()
    assert "__bo3dOpenDoumi" in open(os.path.join(ROOT, "script.src.js"), encoding="utf-8").read()
