# -*- coding: utf-8 -*-
"""독서도우미(yume-script/reading_doumi)를 BO3D 플러그인 안에서 쓰기

독서도우미는 별도 저장소에서 따로 개발한다. doumi/ 폴더에는 그 파일을 고치지 않고 그대로 넣고
(tools/sync_doumi.sh), 여기서만 BO3D에 맞게 잇는다.

- 서버: 독서도우미 Provider를 상속해 id만 BO3D 것으로 바꾼다 → 설정(LLM 키·캐릭터)과 대화 기록이
  BO3D 플러그인 설정에 저장되고, 홈 위젯 데이터 주소(/api/media/dashboard/widgets/<BO3D id>/data)로 답한다.
- 화면: 마스코트 script.js의 데이터 주소만 BO3D 것으로 바꿔 내려 준다 (RPC 'doumi_js').
"""
import copy
import os
import re
import threading

from . import config

DOUMI_DIR = os.path.join(config.PLUGIN_DIR, "doumi")
_DATA_URL = re.compile(r"(['\"])/api/media/dashboard/widgets/[A-Za-z0-9_]+/data\1")
_LOCK = threading.Lock()
_JS = {"sig": None, "js": ""}


def _module():
    from ..doumi import reading_doumi
    return reading_doumi


def provider_class():
    return _module().YM_ReadingDoumiMetadataProvider


def config_schema():
    """BO3D 플러그인 설정 화면에 보일 항목 = 독서도우미 설정 항목"""
    try:
        return copy.deepcopy(list(provider_class().config_schema))
    except Exception:  # noqa: BLE001 - 독서도우미를 못 읽어도 3D 서재는 뜨게
        return []


def version():
    try:
        import json
        with open(os.path.join(DOUMI_DIR, "VERSION"), encoding="utf-8") as f:
            text = f.read().strip()
        return json.loads(text if text.startswith("{") else "{" + text + "}").get("plugin version", "")
    except (OSError, ValueError):
        return ""


def make(plugin_id):
    """BO3D id로 동작하는 독서도우미 Provider 인스턴스"""
    base = provider_class()

    class Doumi(base):
        id = plugin_id

        def set_plugin_config(self, db_type, cfg):   # 코어 기반 클래스에 없을 때를 위해 (대화 기록·독서 상태 저장)
            parent = getattr(super(), "set_plugin_config", None)
            if parent:
                return parent(db_type, cfg)
            return self.get_db_gateway(db_type).set_plugin_config(self.id, cfg)

    return Doumi()


def script(plugin_id):
    """마스코트 script.js (데이터 주소를 BO3D 홈 위젯 주소로)"""
    path = os.path.join(DOUMI_DIR, "script.js")
    sig = (os.path.getmtime(path), plugin_id)
    with _LOCK:
        if _JS["sig"] == sig:
            return _JS["js"]
    with open(path, encoding="utf-8") as f:
        js = f.read()
    safe = re.sub(r"[^A-Za-z0-9_]", "", plugin_id)
    js, n = _DATA_URL.subn(lambda m: "%s/api/media/dashboard/widgets/%s/data%s" % (m.group(1), safe, m.group(1)), js, count=1)
    if not n:
        raise RuntimeError("독서도우미 script.js에서 데이터 주소를 찾지 못했습니다 (독서도우미가 바뀌었으면 boa3d/doumi_bridge.py를 맞추세요).")
    with _LOCK:
        _JS.update(sig=sig, js=js)
    return js


# ── 켜고 끄기: 관리자(플러그인 설정 DOUMI_ENABLED) + 사람마다(내 마스코트 켜기/끄기) ──
ENABLE_KEY = "DOUMI_ENABLED"
ENABLE_FIELD = {
    "key": ENABLE_KEY,
    "label": "독서도우미 쓰기 - 끄면 마스코트·홈 위젯 대화가 모두 꺼지고 3D 서재만 씁니다 (사람마다 끄는 것은 홈 위젯·3D 서재 탭의 [독서도우미] 단추)",
    "type": "select",
    "default": "1",
    "options": [{"value": "1", "label": "켬"}, {"value": "0", "label": "끔"}],
}
_PREF_LOCK = threading.Lock()


def enabled(cfg):
    return str((cfg or {}).get(ENABLE_KEY, "1")).strip().lower() not in ("0", "false", "off", "no")


def _prefs_path():
    return os.path.join(config.data_dir(), "doumi_users.json")


def _prefs():
    import json
    try:
        with open(_prefs_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def user_on(username):
    """이 사람이 마스코트를 쓰는지 (정하지 않았으면 켬)"""
    return _prefs().get(str(username), True) is not False


def set_user(username, on):
    import json
    with _PREF_LOCK:
        d = _prefs()
        d[str(username)] = bool(on)
        tmp = _prefs_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        config.replace_file(tmp, _prefs_path())
    return bool(on)


# 독서도우미 안내 문구는 '플러그인 > 독서도우미' 설정을 가리킨다. BO3D에 내장했을 때는 이 플러그인 설정이므로 바꿔 보여 준다.
SETTINGS_LABEL = "3D 서재 (BO3D) + 독서도우미"
_SETTING_RE = re.compile(r"(환경설정\s*>\s*플러그인)(\s*>\s*독서도우미)?")


def fix_texts(res):
    if not isinstance(res, dict):
        return res
    for k in ("reply", "error"):
        if isinstance(res.get(k), str):
            res[k] = _SETTING_RE.sub(r"\1 > " + SETTINGS_LABEL, res[k])
    return res
