# -*- coding: utf-8 -*-
"""설정 단일 진입점 (플러그인판)

독립형 BO3D는 .env를 읽고 썼지만 플러그인은 BookOasis 프로세스 안에서 돈다.
- 설정 값: 플러그인 데이터 폴더의 settings.json (화면의 [AI 설정 저장] 등이 여기에 쓴다)
  없으면 실제 환경변수(os.environ) → 기본값 순서.
- DB: BookOasis 코어 DB를 그대로 쓴다 (bookoasis_db가 코어 게이트웨이를 감싼다) - 주소 설정이 필요 없다.
- 데이터 폴더: <BookOasis>/plugins/data/bookoasis_3d_plugin (도커에서 ./plugins가 보존되는 자리)
  BO3D_DATA_DIR 환경변수로 바꿀 수 있다.
"""
import json
import os
import threading

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = PLUGIN_DIR
PLUGIN_ID = os.path.basename(PLUGIN_DIR) or "bookoasis_3d_plugin"
_LOCK = threading.Lock()
_CACHE = {"mtime": None, "values": {}}


def replace_file(src, dst, tries=40):
    for i in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if os.name != "nt" or i == tries - 1:
                raise
            import time
            time.sleep(0.05)


def data_dir():
    path = os.environ.get("BO3D_DATA_DIR") or ""
    if not path:
        plugins_root = os.path.dirname(os.path.dirname(PLUGIN_DIR))   # <BookOasis>/plugins
        if os.path.basename(os.path.dirname(PLUGIN_DIR)) == "metadata":
            path = os.path.join(plugins_root, "data", PLUGIN_ID)
        else:
            path = os.path.join(PLUGIN_DIR, "data")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.join(PLUGIN_DIR, "data")
        os.makedirs(path, exist_ok=True)
    return os.path.abspath(path)


def _settings_file():
    return os.path.join(data_dir(), "settings.json")


def _values():
    path = _settings_file()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    with _LOCK:
        if _CACHE["mtime"] != mtime:
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                _CACHE.update(mtime=mtime, values=data if isinstance(data, dict) else {})
            except (OSError, ValueError):
                _CACHE.update(mtime=mtime, values={})
        return dict(_CACHE["values"])


def read_env_file(path=None):
    return _values()


def load_env(path=None):
    """독립형 호환용 (플러그인은 읽을 때마다 settings.json을 본다)"""


def save_env(values, path=None):
    """주어진 키만 settings.json에 바꿔 쓴다 (파일 권한 0600)"""
    path = _settings_file()
    with _LOCK:
        cur = {}
        try:
            with open(path, encoding="utf-8") as f:
                cur = json.load(f) or {}
        except (OSError, ValueError):
            cur = {}
        for k, v in values.items():
            cur[str(k)] = "" if v is None else str(v)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
        replace_file(tmp, path)
        _CACHE.update(mtime=None)


def overridden(keys):
    """settings.json에 없고 실제 환경변수로만 정해진 키 (화면에 '환경변수로 고정됨' 안내용)"""
    vals = _values()
    return [k for k in keys if k not in vals and k in os.environ]


def env(key, default=""):
    vals = _values()
    if key in vals and vals[key] is not None:
        return str(vals[key]).strip()
    value = os.environ.get(key)
    return default if value is None else value.strip()


def env_bool(key, default=False):
    value = env(key, "")
    if value == "":
        return default
    return value.lower() not in ("0", "false", "off", "no")


def env_int(key, default):
    try:
        return int(env(key, str(default)))
    except ValueError:
        return default


def utf8_console():
    pass


def settings():
    """BookOasis 주소: 플러그인은 BookOasis 화면과 같은 출처라 빈 값(= /covers/…, /?kiosk=… 상대 주소)"""
    return {"bookoasis_url": ""}


def db_types():
    return [t.strip() for t in env("BOOKOASIS_DB_TYPES", "general,adult,audiobook,video").split(",") if t.strip()]


def db_url(db_type):
    """플러그인은 코어 DB를 쓰므로 언제나 '있음'"""
    return "bookoasis://" + db_type
