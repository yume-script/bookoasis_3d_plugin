# -*- coding: utf-8 -*-
"""길 건너·1층 바깥 건물 - 다른 BookOasis 플러그인이 설치·활성화돼 있을 때만 짓는다 (플러그인판 3단계)

  브런치 낭독 코너  ← ym_brunch      (그 플러그인의 fetch_list·fetch_article·tts_voices·tts_audio를 그대로 부른다)
  픽시브 전시관     ← pixiv_ranking  (그 플러그인 설정의 PHPSESSID를 쓴다 - lib3d_pixiv)
  오락실            ← ym_mini_game   (그 플러그인의 games/ 폴더 게임을 하나씩 띄운다)
  영화관            ← ym_m3u_player  (그 플러그인의 M3U 소스·채널, 재생은 코어 /api/webview/hls-proxy)
  재즈 청음실       ← 따로 플러그인이 없어 BO3D에 들어 있다 (관리자 설정 LIB3D_JAZZ, 기본 켜짐)

다른 플러그인은 같은 BookOasis 프로세스 안에서 코어 MetadataFactory로 불러 쓴다 (따로 띄우는 프로세스 없음).
꺼져 있거나(PLUGIN_ENABLED_<id> = '0') 폴더가 없으면 그 건물은 짓지 않는다.
"""
import html
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

from . import config

log = logging.getLogger("boa3d.buildings")

BRUNCH, PIXIV, ARCADE, CINEMA = "ym_brunch", "pixiv_ranking", "ym_mini_game", "ym_m3u_player"
SIBLINGS = (BRUNCH, PIXIV, ARCADE, CINEMA)
CHECK_TTL = 15
_LOCK = threading.Lock()
_AVAIL = {}      # id → (시각, bool)
_PROV = {}       # id → 인스턴스


# ── 다른 플러그인 찾기 ──
def plugins_dir():
    """<BookOasis>/plugins/metadata (BO3D_PLUGINS_DIR로 바꿀 수 있다)"""
    return os.environ.get("BO3D_PLUGINS_DIR") or os.path.dirname(config.PLUGIN_DIR)


def _installed(pid):
    base = plugins_dir()
    return os.path.isfile(os.path.join(base, pid, pid + ".py")) or os.path.isfile(os.path.join(base, pid + ".py"))


def _switched_on(pid):
    try:
        from repositories.metadata_repository import MetadataRepository
        return MetadataRepository.get_setting_value("general", "PLUGIN_ENABLED_%s" % pid) != "0"
    except Exception:  # noqa: BLE001 - 코어 밖(시험)에서는 켜진 것으로
        return True


def available(pid):
    """그 플러그인이 설치돼 있고 꺼져 있지 않은가 (15초 보관)"""
    now = time.time()
    with _LOCK:
        hit = _AVAIL.get(pid)
        if hit and now - hit[0] < CHECK_TTL:
            return hit[1]
    ok = _installed(pid) and _switched_on(pid)
    with _LOCK:
        _AVAIL[pid] = (now, ok)
        if not ok:
            _PROV.pop(pid, None)
    return ok


def forget():
    with _LOCK:
        _AVAIL.clear()
        _PROV.clear()


def provider(pid):
    """그 플러그인의 제공자 인스턴스 (없거나 꺼져 있으면 ValueError)"""
    if not available(pid):
        raise ValueError("'%s' 플러그인이 설치돼 있지 않거나 꺼져 있습니다." % pid)
    with _LOCK:
        if pid in _PROV:
            return _PROV[pid]
    from services.metadata_factory import MetadataFactory
    inst = MetadataFactory.get_provider_by_id(pid)
    with _LOCK:
        _PROV[pid] = inst
    return inst


def module(pid):
    """제공자 클래스가 들어 있는 모듈 (그 플러그인의 함수를 바로 부를 때)"""
    return sys.modules[type(provider(pid)).__module__]


def sibling_config(pid):
    """그 플러그인의 관리자 설정 (환경설정 > 플러그인) - 못 읽으면 {}"""
    try:
        cfg = provider(pid).get_plugin_config("general", default={})
        return cfg if isinstance(cfg, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def jazz_on():
    return config.env_bool("LIB3D_JAZZ", True)


def flags():
    """화면(data)에 줄 건물 켜짐 상태"""
    return {"brunch": available(BRUNCH), "pixiv": available(PIXIV), "arcade": available(ARCADE),
            "cinema": available(CINEMA), "jazz": jazz_on()}


# ── 브런치 낭독 (ym_brunch) ──
NEW_HOURS = 36
DAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")


def _mark_new(items):
    now_ms = time.time() * 1000
    for it in items:
        pt = it.get("publish_time") or 0
        it["fresh"] = bool(it.get("is_new")) or bool(pt and now_ms - pt < NEW_HOURS * 3600 * 1000)
    return items


def brunch_today_key():
    return DAYS[time.localtime().tm_wday]


def brunch_list(day, sort, next_url=None):
    out = module(BRUNCH).fetch_list(day, sort, next_url)
    _mark_new(out.get("items") or [])
    return out


def brunch_today():
    """1층 낭독 코너 안내판: 오늘 요일 연재 중 새 글"""
    day = brunch_today_key()
    out = brunch_list(day, "PUBLISH_TIME")
    items = out.get("items") or []
    fresh = [x for x in items if x.get("fresh")]
    return {"day": day, "fresh": len(fresh), "total": len(items),
            "items": [{"title": x.get("title"), "book_title": x.get("book_title"), "author": x.get("author"), "fresh": x.get("fresh")}
                      for x in (fresh or items)[:6]]}


def brunch_article(user_id, article_no):
    return module(BRUNCH).fetch_article(user_id, article_no)


def brunch_voices():
    return module(BRUNCH).tts_voices()


def brunch_tts(voice, text):
    return module(BRUNCH).tts_audio(voice, text)


# ── 오락실 (ym_mini_game의 games/) ──
_GAMES = {"key": None, "games": None}


def games_dir():
    return os.path.join(plugins_dir(), ARCADE, "games")


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return default


def _games_sig():
    sig = []
    gd = games_dir()
    try:
        for item in sorted(os.listdir(gd)):
            for name in ("manifest.json", "template.html", "style.css", "game.js"):
                try:
                    sig.append((item, name, os.path.getmtime(os.path.join(gd, item, name))))
                except OSError:
                    pass
    except OSError:
        pass
    return tuple(sig)


def load_games():
    """[{id, name, label, icon, order, html, css, js}] - 파일이 바뀌었을 때만 다시 읽는다"""
    key = _games_sig()
    with _LOCK:
        if _GAMES["key"] == key and _GAMES["games"] is not None:
            return _GAMES["games"]
    games, gd = [], games_dir()
    for item in sorted(os.listdir(gd)) if os.path.isdir(gd) else []:
        folder = os.path.join(gd, item)
        m_file, t_file, g_file = (os.path.join(folder, n) for n in ("manifest.json", "template.html", "game.js"))
        if not (os.path.isfile(m_file) and os.path.isfile(t_file) and os.path.isfile(g_file)):
            continue
        try:
            meta = json.loads(_read(m_file, "{}"))
        except ValueError as e:
            log.warning("미니게임 manifest 읽기 실패 (%s): %s", item, e)
            continue
        name = str(meta.get("name") or item)
        games.append({"id": str(meta.get("id") or item), "name": name,
                      "label": re.sub(r"^[^\w가-힣(]+", "", name).strip() or name,
                      "icon": str(meta.get("icon") or "fa-solid fa-gamepad"), "order": meta.get("order", 99),
                      "html": _read(t_file), "css": _read(os.path.join(folder, "style.css")), "js": _read(g_file)})
    games.sort(key=lambda g: (g["order"] if isinstance(g["order"], (int, float)) else 99, g["id"]))
    with _LOCK:
        _GAMES.update(key=key, games=games)
    return games


def arcade_menu():
    if not available(ARCADE):
        return []
    try:
        return [{"id": g["id"], "name": g["label"], "icon": g["icon"]} for g in load_games()]
    except Exception:  # noqa: BLE001
        log.exception("오락실 게임 목록")
        return []


ARCADE_CSS = """
:root { --app-bg-main: #141517; --app-bg-card: #1d1f23; --app-bg-card-hover: #262a30; --app-border: #33373e;
  --app-text-primary: #f5f2ec; --app-text-muted: #a9a49a; --app-accent: #e0a93b; --app-input-bg: #1d1f23;
  --accent: #e0a93b; --accent-ink: #1c1300; --bg: #141517; --text: #f5f2ec; --border: #33373e; --radius: 8px; }
body { margin: 0; padding: 14px; background: var(--app-bg-main); color: var(--app-text-primary); font-family: 'Noto Sans KR', sans-serif; }
.mini-top-banner { display: flex; align-items: center; gap: 1rem; padding: 0.7rem 1rem; margin-bottom: 1rem; background: var(--app-bg-card);
  border: 1px solid var(--app-border); border-radius: 12px; }
.banner-icon-box { width: 40px; height: 40px; background: var(--app-accent); color: #fff; border-radius: 10px; display: flex; justify-content: center; align-items: center; font-size: 1.2rem; }
.banner-title { margin: 0; font-size: 1.15rem; font-weight: 800; }
.mini-badge { background: var(--app-border); color: var(--app-text-muted); font-size: 0.72rem; padding: 0.2rem 0.6rem; border-radius: 999px; font-weight: 700; text-transform: uppercase; }
.mini-badge.playing { background: var(--app-accent); color: #fff; } .mini-badge.paused { background: #f59e0b; color: #fff; }
.mini-badge.won { background: #10b981; color: #fff; } .mini-badge.lost { background: #ef4444; color: #fff; }
.game-viewport { width: 100%; }
.btn-banner { padding: 0.6rem 1.1rem; border-radius: 8px; border: 1px solid transparent; font-size: 0.88rem; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 0.45rem; }
.btn-banner:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-banner.primary { background: var(--app-accent); color: #fff; }
.btn-banner.secondary { background: var(--app-bg-card-hover); border-color: var(--app-border); color: var(--app-text-primary); }
.btn-banner.secondary.active-flag, .btn-banner.danger { background: #ef4444; color: #fff; }
"""


def _no_close(text):
    return re.sub(r"</(script|style)", r"<\\/\1", text, flags=re.I)


def arcade_page(game_id):
    """오락기 한 대의 화면: 게임 하나만 (3D 서재 안 창의 srcdoc). 같은 게임 스크립트·CSS를 그대로 쓴다"""
    games = load_games() if available(ARCADE) else []
    game = next((g for g in games if g["id"] == game_id), None) or (games[0] if games else None)
    if not game:
        raise ValueError("오락실 게임이 없습니다 (미니게임 아케이드 플러그인을 확인하세요).")
    data = {k: game[k] for k in ("id", "name", "icon", "html")}
    js = ("(function () {\n  var G = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ", R = {};\n"
          "  window.YmMiniGameHub = { current: G.id, register: function (id, meta, fn) { R[id] = fn; } };\n"
          + _no_close(game["js"]) + "\n"
          "  var vp = document.getElementById('game-viewport'), badge = document.getElementById('app-status-badge');\n"
          "  function setStatusBadge(t, c) { badge.textContent = t; badge.className = 'mini-badge ' + (c || ''); }\n"
          "  document.getElementById('banner-main-icon').className = G.icon;\n"
          "  vp.innerHTML = G.html;\n"
          "  if (typeof R[G.id] === 'function') { var inst = R[G.id](vp, { setStatusBadge: setStatusBadge }); if (inst && inst.init) inst.init(); }\n"
          "  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && window.parent !== window) window.parent.postMessage('l3d-arcade-close', '*'); });\n"
          "})();\n")
    base = "/plugins/metadata/%s/games/%s/" % (ARCADE, game["id"])
    return """<!doctype html>
<html lang="ko" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<base href="%s">
<title>%s</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css" referrerpolicy="no-referrer">
<style>%s
/* === [Game: %s] === */
%s</style>
</head>
<body>
<div class="mini-top-banner"><div class="banner-icon-box"><i id="banner-main-icon" class="fa-solid fa-gamepad"></i></div>
<h2 class="banner-title">%s</h2><span id="app-status-badge" class="mini-badge">READY</span></div>
<div id="game-viewport" class="game-viewport"></div>
<script>
%s</script>
</body>
</html>
""" % (html.escape(base), html.escape(game["label"]), ARCADE_CSS, html.escape(game["id"]), _no_close(game["css"]),
       html.escape(game["name"]), js)


# ── 영화관 (ym_m3u_player의 M3U 소스) ──
M3U_MAX = 8 * 1024 * 1024
M3U_TTL = 600
UA = "Mozilla/5.0 (BookOasis 3D library cinema)"
_M3U = {}    # 주소 → (시각, 채널 목록)
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def cinema_sources():
    """[{type:'iptv', id:'1'…, name, has_epg:False}] - 그 플러그인의 켜 둔 소스 (최대 5)"""
    d = provider(CINEMA).get_dashboard_data("general")
    out = []
    for i, s in enumerate((d or {}).get("slots") or []):
        if isinstance(s, dict) and s.get("enabled") and str(s.get("m3u") or "").strip():
            out.append({"type": "iptv", "id": str(i + 1), "name": str(s.get("name") or "소스 %d" % (i + 1)), "has_epg": False})
    return out


def _slot_url(sid):
    d = provider(CINEMA).get_dashboard_data("general")
    slots = (d or {}).get("slots") or []
    try:
        s = slots[int(sid) - 1]
    except (ValueError, IndexError):
        raise ValueError("없는 소스입니다.")
    url = str((s or {}).get("m3u") or "").strip()
    if not (s or {}).get("enabled") or not url:
        raise ValueError("꺼져 있는 소스입니다.")
    return url


def parse_m3u(text):
    """#EXTINF 목록 → [{name, url, group, logo, tvg_id, ua, referer}]"""
    out, cur = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF"):
            attrs = dict(_ATTR.findall(line))
            name = line.rsplit(",", 1)[-1].strip() if "," in line else ""
            cur = {"name": name or attrs.get("tvg-name") or "", "group": attrs.get("group-title") or "",
                   "logo": attrs.get("tvg-logo") or "", "tvg_id": attrs.get("tvg-id") or "", "ua": "", "referer": ""}
        elif line.startswith("#EXTVLCOPT:") and cur is not None:
            k, _, v = line[len("#EXTVLCOPT:"):].partition("=")
            if k.strip().lower() == "http-user-agent":
                cur["ua"] = v.strip()
            elif k.strip().lower() == "http-referrer":
                cur["referer"] = v.strip()
        elif not line.startswith("#"):
            if re.match(r"^https?://", line, re.I):
                item = cur or {"name": line, "group": "", "logo": "", "tvg_id": "", "ua": "", "referer": ""}
                item["url"] = line
                if not item["name"]:
                    item["name"] = line
                out.append(item)
            cur = None
    return out


def cinema_channels(sid):
    url = _slot_url(sid)
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("http/https M3U 주소만 읽을 수 있습니다.")
    with _LOCK:
        hit = _M3U.get(url)
    if hit and time.time() - hit[0] < M3U_TTL:
        return hit[1]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=15) as r:
            raw = r.read(M3U_MAX + 1)
    except Exception as e:  # noqa: BLE001
        raise ValueError("M3U 목록을 받지 못했습니다: %s" % str(e)[:120])
    if len(raw) > M3U_MAX:
        raise ValueError("M3U 목록이 너무 큽니다.")
    chans = parse_m3u(raw.decode("utf-8", "replace"))
    with _LOCK:
        _M3U[url] = (time.time(), chans)
    return chans
