# -*- coding: utf-8 -*-
"""플러그인 RPC → BO3D 기능 연결 (독립형 web.py의 /api/lib3d/… 라우트를 그대로 옮긴 것)

3D 화면(app.js)은 예전처럼 fetch('api/lib3d/…')·img.src='api/lib3d/…'를 쓰고, 화면 안의 shim이 이를
BookOasis 플러그인 RPC(POST /api/media/context-menu/book/plugins/action, action_id='api')로 바꿔 보낸다.
여기서는 {method, path, query, body}를 받아 {status, json} 또는 {status, b64, ctype}(그림)을 돌려준다.

범위: 3D 건물·층·책장, 표지, 서재 안에서 읽기(만화·웹툰 그림, epub, PDF)·듣기·보기(오디오북·영상),
BookOasis 뷰어로 열기, 함께 보기·채팅, AI 직원 대화·자율 업무, 설정.
바깥 건물(브런치 낭독·픽시브 전시관·오락실·영화관)은 해당 플러그인이 있을 때만 (buildings), 재즈 청음실은 내장.

파일 하나짜리 책(PDF, 영상·오디오 파일 하나)은 코어 /api/media/pdf(Range 지원)로 바로 받고,
폴더 안의 여러 트랙은 'media'로 조각(CHUNK)씩 받아 화면(shim)이 이어 붙인다.
"""
import base64
import logging
import os
import zipfile

from urllib.parse import quote

from . import buildings, config, lib3d, lib3d_agents, lib3d_ai, lib3d_jazz, lib3d_pixiv, lib3d_presence

log = logging.getLogger(__name__)

ADMIN_ONLY_GET = {"libraries", "ai/settings", "ai/test", "agents"}
VIEWER_POST = {"presence", "say", "leave", "brunch/tts"}
POSTS = {"settings", "ai/settings", "ai/ask", "presence", "say", "agents", "leave", "brunch/tts"}
MAX_B64 = 30 * 1024 * 1024
CHUNK = 4 * 1024 * 1024          # 폴더 트랙 조각 크기
CORE_FILE = "/api/media/pdf?db_type=%s&book_id=%s"   # 코어: 책 파일 하나를 Range로 (로그인 세션 그대로)


class User(dict):
    """{username, role(admin|viewer), types(볼 수 있는 세션)} - BookOasis 로그인 세션에서 만든다"""

    @property
    def admin(self):
        return self.get("role") == "admin"

    def can(self, db_type):
        return db_type in self.get("types", ())


def user_from_session(sess):
    """flask session → User. BookOasis 권한 규칙(api/auth.py check_adult_permission)과 같게."""
    admin = sess.get("role") == "admin"
    types = []
    for t in config.db_types():
        flag = {"adult": "has_adult_access", "audiobook": "has_audiobook_access", "video": "has_video_access"}.get(t)
        if admin or not flag or sess.get(flag) == 1:
            types.append(t)
    return User(username=str(sess.get("username") or "user"), role="admin" if admin else "viewer", types=types)


def _ok(data, status=200):
    return {"status": status, "json": dict(data, success=True) if isinstance(data, dict) else data}


def _err(status, msg):
    return {"status": status, "json": {"success": False, "error": msg}}


def _bin(raw, ctype):
    if raw is None:
        return _err(404, ctype or "없음")
    if len(raw) > MAX_B64:
        return _err(413, "파일이 너무 큽니다.")
    return {"status": 200, "ctype": ctype, "b64": base64.b64encode(raw).decode("ascii")}


def _keys_ok(user, *keys):
    for k in keys:
        t = str(k or "").split(":", 1)[0]
        if ":" in str(k or "") and t in config.db_types() and not user.can(t):
            return False
    return True


def _ident(user, body):
    """함께 보기에서의 나: BookOasis 계정 이름 그대로 (손님 별명은 쓰지 않는다)"""
    return lib3d_presence.ident(user["username"], body or {}, False)


def _q(query, name, default=""):
    v = (query or {}).get(name)
    if isinstance(v, list):
        v = v[0] if v else default
    return default if v is None else str(v)


def handle(user, ctx):
    """ctx {method, path('data' 등 api/lib3d/ 뒤), query{}, body{}} → 응답 dict"""
    ctx = ctx if isinstance(ctx, dict) else {}
    method = str(ctx.get("method") or "GET").upper()
    path = str(ctx.get("path") or "").strip("/")
    query = ctx.get("query") if isinstance(ctx.get("query"), dict) else {}
    body = ctx.get("body") if isinstance(ctx.get("body"), dict) else {}
    try:
        if method == "POST":
            if path not in POSTS:
                return _err(404, "없는 주소입니다.")
            if not user.admin and path not in VIEWER_POST:
                return _err(403, "관리자만 할 수 있는 일입니다.")
            return _post(user, path, body)
        if not user.admin and path in ADMIN_ONLY_GET:
            return _err(403, "관리자만 볼 수 있습니다.")
        return _get(user, path, query)
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        return _err(404, str(e))
    except RuntimeError as e:   # AI 호출 실패 (안내 문구)
        log.warning("BO3D AI: %s", e)
        return _err(502, str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("BO3D 요청 실패: %s", path)
        return _err(500, str(e))


def _data(user, force):
    d = lib3d.data(force=force)
    d = dict(d, libraries=[x for x in d.get("libraries", []) if user.can(x.get("db_type"))])
    st = lib3d.load_settings()
    me = {"username": user["username"], "role": user["role"], "adult": user.can("adult")}
    staff_on = lib3d_ai.configured() and bool(lib3d_agents.agents())
    bf = buildings.flags()
    return dict(d, ai=lib3d_ai.flags(), me=me, staff_on=staff_on, brunch_on=bf["brunch"], jazz_on=bf["jazz"],
                people=st.get("people") or {}, outside=st.get("outside") or {},
                pixiv=lib3d_pixiv.public(user.admin), buildings=bf,
                models=st.get("models") or "basic", layout="maze" if st.get("layout") == "maze" else "basic", banner=lib3d.banner_info(), street=lib3d.street(),
                ymplayer="", ymproxy=bf["cinema"], ym_stream="/api/webview/hls-proxy?url=", arcade=buildings.arcade_menu(),
                ymplayer_embed="auto", plugin=True)


def _book_info(b):
    """뷰어용 책 정보 + 받을 주소 (파일 하나면 코어 주소, 폴더 트랙이면 'api/lib3d/media' 조각 받기)"""
    info = lib3d.book_info(b)
    path = lib3d.file_path(b)
    single = "%s" % (CORE_FILE % (quote(info["db_type"]), info["id"]))
    if info.get("kind") == "pdf":
        info["src"] = single
    if info.get("kind") in ("audio", "video"):
        one = os.path.isfile(path)
        for t in info.get("tracks") or []:
            t["src"] = single if one else "api/lib3d/media?b=%s&i=%d" % (quote(b), t["i"])
    return info


def _media_chunk(b, i, o):
    """폴더 트랙 하나의 o바이트부터 CHUNK만큼 {size, o, n, ctype, b64}"""
    full, ctype = lib3d.media_file(b, i)
    size = os.path.getsize(full)
    o = max(0, int(o or 0))
    with open(full, "rb") as f:
        f.seek(o)
        raw = f.read(CHUNK)
    return {"status": 200, "json": {"success": True, "size": size, "o": o, "n": len(raw), "ctype": ctype,
                                    "b64": base64.b64encode(raw).decode("ascii")}}


def _jazz(path, q):
    if not buildings.jazz_on():
        return _err(404, "재즈 청음실이 꺼져 있습니다.")
    if path == "jazz/stations":
        return _ok({"stations": lib3d_jazz.stations()})
    if path == "jazz/now":
        return _ok(lib3d_jazz.now_playing(_q(q, "s")))
    if path == "jazz/art":
        raw, ctype = lib3d_jazz.art_bytes(_q(q, "u"))
        return _bin(raw, ctype)
    if path == "jazz/stream":   # 방송 주소를 그대로 (브라우저가 직접 받는다)
        return _ok({"url": lib3d_jazz.station(_q(q, "s"))["url"]})
    return _err(404, "없는 주소입니다.")


def _brunch(path, q):
    if not buildings.available(buildings.BRUNCH):
        return _err(404, "브런치 연재 플러그인(ym_brunch)이 설치돼 있지 않거나 꺼져 있습니다.")
    if path == "brunch/today":
        return _ok(buildings.brunch_today())
    if path == "brunch/list":
        day = _q(q, "day") or buildings.brunch_today_key()
        return _ok(dict(buildings.brunch_list(day, _q(q, "sort"), _q(q, "next") or None), today=buildings.brunch_today_key()))
    if path == "brunch/article":
        return _ok(buildings.brunch_article(_q(q, "u"), _q(q, "n")))
    if path == "brunch/voices":
        return _ok(buildings.brunch_voices())
    return _err(404, "없는 주소입니다.")


def _pixiv(user, path, q):
    if not lib3d_pixiv.allowed(user.admin):
        return _err(404, "픽시브 전시관이 꺼져 있습니다.")
    if path == "pixiv/list":
        try:
            return _ok(dict(lib3d_pixiv.public(user.admin), items=lib3d_pixiv.ranking()))
        except ValueError as e:
            return _ok(dict(lib3d_pixiv.public(user.admin), items=[], error=str(e)))
    if path == "pixiv/img":
        raw, ctype = lib3d_pixiv.image(_q(q, "u"))
        return _bin(raw, ctype)
    return _err(404, "없는 주소입니다.")


def _cinema(path):
    if not buildings.available(buildings.CINEMA):
        return _err(404, "M3U 플레이어 플러그인(ym_m3u_player)이 설치돼 있지 않거나 꺼져 있습니다.")
    if path == "ym/sources":
        return _ok({"sources": buildings.cinema_sources(), "newtab": ""})
    parts = path.split("/")
    if len(parts) == 4 and parts[1] == "iptv" and parts[3] == "channels":
        return _ok({"channels": buildings.cinema_channels(parts[2])})
    return _err(404, "영화관에서는 IPTV(M3U) 채널만 볼 수 있습니다.")


def _get(user, path, q):
    key, b = _q(q, "k"), _q(q, "b")
    if not _keys_ok(user, key, b):
        return _err(403, "볼 수 없는 세션입니다.")
    if path == "libraries":
        d = lib3d.all_libraries()
        return _ok(dict(d, libraries=[x for x in d["libraries"] if user.can(x["db_type"])]))
    if path == "data":
        return _ok(_data(user, bool(_q(q, "refresh")) and user.admin))
    if path == "banner_pick":
        pick = lib3d.banner_pick()
        if pick.get("db") and not user.can(pick.get("db")):
            return _err(404, "현수막 보관함을 볼 수 없는 계정입니다.")
        return _ok(pick)
    if path == "banner":
        raw, ctype = lib3d.banner_image(force=bool(_q(q, "force")) and user.admin)
        return _bin(raw, ctype)
    if path == "ai/settings":
        return _ok(lib3d_ai.settings())
    if path == "weather":
        return _ok(lib3d_ai.city_weather())
    if path == "agents":
        return _ok(lib3d_agents.admin_info())
    if path == "ai/chat":
        libs = [x for x in _q(q, "libs").split(",") if x and _keys_ok(user, x)]
        return _ok(lib3d_ai.chat(libs))
    if path == "ai/test":
        return _ok(lib3d_ai.test_tools())
    if path == "cover":
        raw, why = lib3d.cover(key)
        return _bin(raw, why) if raw is not None else _err(404, why)
    if path == "open":
        url, file_path = lib3d.open_url(key)
        return _ok({"url": url, "path": file_path if user.admin else ""})
    if path == "volumes":
        return _ok({"volumes": lib3d.volumes(key or b)})
    if path == "kiosk":
        return _ok({"url": lib3d.kiosk_url(b)})
    if path == "book":
        return _ok(_book_info(b))
    if path == "media":
        return _media_chunk(b, _q(q, "i", "0"), _q(q, "o", "0"))
    if path == "pdf":
        info = lib3d.book_info(b)
        return _ok({"url": CORE_FILE % (quote(info["db_type"]), info["id"])})
    if path.startswith("jazz/"):
        return _jazz(path, q)
    if path.startswith("brunch/"):
        return _brunch(path, q)
    if path.startswith("pixiv/"):
        return _pixiv(user, path, q)
    if path.startswith("ym/"):
        return _cinema(path)
    if path == "arcade":   # 오락기 한 대의 화면 (화면이 srcdoc으로 띄운다)
        if not buildings.available(buildings.ARCADE):
            return _err(404, "미니게임 플러그인(ym_mini_game)이 설치돼 있지 않거나 꺼져 있습니다.")
        return _ok({"html": buildings.arcade_page(_q(q, "g"))})
    if path == "page":
        raw, ctype = lib3d.page(b, _q(q, "i", "0"))
        return _bin(raw, ctype)
    if path == "chapter":
        return _ok({"html": lib3d.chapter(b, _q(q, "i", "0"))})
    if path == "res":
        raw, ctype = lib3d.resource(b, _q(q, "p"))
        return _bin(raw, ctype)
    return _err(404, "없는 주소입니다.")


def _post(user, path, context):
    if path == "brunch/tts":   # 낭독 코너: 한 문장 → mp3
        if not buildings.available(buildings.BRUNCH):
            return _err(404, "브런치 연재 플러그인(ym_brunch)이 설치돼 있지 않거나 꺼져 있습니다.")
        return _bin(buildings.brunch_tts(context.get("voice"), context.get("text")), "audio/mpeg")
    if path == "leave":
        lib3d_presence.leave(_ident(user, context)[0])
        return _ok({})
    if path in ("presence", "say"):
        if str(context.get("floor") or "") == "adult" and not user.can("adult"):
            context["floor"] = ""
        key, name = _ident(user, context)
        if path == "presence":
            return _ok(dict(lib3d_presence.update(key, context, name),
                            staff=lib3d_agents.public(str(context.get("floor") or ""))))
        ag, question = lib3d_agents.match_call(context.get("text"))
        if ag:
            if not lib3d_ai.flags()["ask"]:
                return _err(400, "AI 직원과의 대화가 꺼져 있습니다 - 3D 서재 설정 > AI 설정의 'AI 직원'.")
            lib3d_agents.talk(ag, key, question, context.get("floor"), user.admin, user.can("adult"), display=name)
            return _ok({"ask": True})
        msg = lib3d_presence.say(key, context.get("text"), context.get("floor"), name)
        lib3d_agents.name_call(context.get("text"), key, name, context.get("floor"), user.admin, user.can("adult"))
        return _ok({"msg": msg})
    if path == "settings":
        return _settings(context)
    if path == "agents":
        act = context.get("action")
        if act == "save":
            lib3d_agents.save_config(context)
        elif act == "reset":
            lib3d_agents.reset_config()
        elif act == "run":
            lib3d_agents.run_now(context.get("agent"), context.get("task"))
        else:
            return _err(400, "action은 save·reset·run 중 하나입니다.")
        return _ok(lib3d_agents.admin_info())
    if path == "ai/settings":
        return _ok(lib3d_ai.save(context))
    if path == "ai/ask":
        hist = context.get("history")
        return _ok(lib3d_ai.ask(context.get("question"), hist if isinstance(hist, list) else []))
    return _err(404, "없는 주소입니다.")


def _settings(context):
    only = "libraries" not in context
    if only and "banner_lib" in context:
        try:
            lib3d.save_banner_library(context.get("banner_lib"), context.get("banner_sec"))
            if context.get("banner_lib"):
                lib3d.banner_pick()
            return _ok({"banner": lib3d.banner_info()})
        except Exception as e:  # noqa: BLE001
            return {"status": 400, "json": {"success": False, "error": str(e), "banner": lib3d.banner_info()}}
    if only and "banner" in context:
        try:
            if lib3d.save_banner(context.get("banner")):
                lib3d.banner_image(force=True)
            return _ok({"banner": lib3d.banner_info()})
        except ValueError as e:
            return {"status": 400, "json": {"success": False, "error": str(e), "banner": lib3d.banner_info()}}
    if only and "street" in context:
        return _ok({"street": lib3d.save_street(context["street"] if isinstance(context["street"], dict) else {})})
    if only and "pixiv" in context:   # 픽시브 전시관 설정 (건물·랭킹·보일 사람·쿠키)
        try:
            return _ok({"pixiv": lib3d_pixiv.save(context["pixiv"] if isinstance(context["pixiv"], dict) else {})})
        except ValueError as e:
            return _err(400, str(e))
    if only and ("models" in context or "layout" in context):
        out = {}
        if "models" in context:
            out["models"] = lib3d.save_models(context.get("models"))
        if "layout" in context:
            out["layout"] = lib3d.save_layout(context.get("layout"))
        return _ok(out)
    if only and "outside" in context:
        if not isinstance(context["outside"], dict):
            return _err(400, "outside는 {time, season, weather, city} 형식이어야 합니다.")
        return _ok({"outside": lib3d.save_outside(context["outside"])})
    if only and "people" in context:
        if not isinstance(context["people"], dict):
            return _err(400, "people은 {층: {종류: 수}} 형식이어야 합니다.")
        return _ok({"people": lib3d.save_people(context["people"])})
    libs = context.get("libraries")
    if libs is not None and not isinstance(libs, list):
        return _err(400, "libraries는 목록이나 null이어야 합니다.")
    return _ok(lib3d.save_settings(libs))


# ── 백그라운드 (BookOasis가 시작할 때 한 번) ──
_STARTED = {"v": False}


def start_background():
    if _STARTED["v"]:
        return
    _STARTED["v"] = True
    from . import lib3d_activity, lib3d_discord
    lib3d_discord.start()
    lib3d_presence.add_seen_hook(lib3d_activity.on_presence)
    lib3d_activity.start()
    lib3d_agents.start()
