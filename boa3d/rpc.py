# -*- coding: utf-8 -*-
"""플러그인 RPC → BO3D 기능 연결 (독립형 web.py의 /api/lib3d/… 라우트를 그대로 옮긴 것)

3D 화면(app.js)은 예전처럼 fetch('api/lib3d/…')·img.src='api/lib3d/…'를 쓰고, 화면 안의 shim이 이를
BookOasis 플러그인 RPC(POST /api/media/context-menu/book/plugins/action, action_id='api')로 바꿔 보낸다.
여기서는 {method, path, query, body}를 받아 {status, json} 또는 {status, b64, ctype}(그림)을 돌려준다.

1단계 범위: 3D 건물·층·책장, 표지, 서재 안에서 읽기(만화·웹툰 그림, epub), BookOasis 뷰어로 열기,
함께 보기·채팅, AI 직원 대화·자율 업무, 설정. 오디오북·영상·PDF는 BookOasis 뷰어로 연다.
재즈 청음실·브런치 낭독·픽시브 전시관·영화관(YMPlayer)·오락실은 아직 지원하지 않는다.
"""
import base64
import logging
import zipfile

from . import config, lib3d, lib3d_agents, lib3d_ai, lib3d_presence

log = logging.getLogger(__name__)

ADMIN_ONLY_GET = {"libraries", "ai/settings", "ai/test", "agents"}
VIEWER_POST = {"presence", "say", "leave"}
POSTS = {"settings", "ai/settings", "ai/ask", "presence", "say", "agents", "leave"}
NOT_YET = ("jazz/", "brunch/", "pixiv/", "ym/", "arcade", "media", "pdf")
OFF_KINDS = ("audio", "video", "pdf")   # 1단계: BookOasis 뷰어로
MAX_B64 = 30 * 1024 * 1024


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
    if path.startswith(NOT_YET) or path in NOT_YET:
        return _err(404, "플러그인판 BO3D에서는 아직 지원하지 않는 기능입니다.")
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
    return dict(d, ai=lib3d_ai.flags(), me=me, staff_on=staff_on, brunch_on=False,
                people=st.get("people") or {}, outside=st.get("outside") or {},
                pixiv={"enabled": False, "building": "", "mode": "", "content": "", "label": "", "limit": 0},
                models=st.get("models") or "basic", layout="maze" if st.get("layout") == "maze" else "basic", banner=lib3d.banner_info(), street=lib3d.street(),
                ymplayer="", ymproxy=False, arcade=[], ymplayer_embed="auto", plugin=True)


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
        info = lib3d.book_info(b)
        if info.get("kind") in OFF_KINDS:   # 오디오북·영상·PDF: 화면이 [BookOasis 뷰어]로 읽으라고 안내한다
            info = dict(info, kind="unsupported", tracks=[], count=0)
        return _ok(info)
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
    if only and "pixiv" in context:
        return _err(404, "플러그인판 BO3D에서는 아직 지원하지 않는 기능입니다.")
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
