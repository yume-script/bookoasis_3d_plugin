# -*- coding: utf-8 -*-
"""테스트용 가짜 BookOasis 코어: flask.session, plugins.metadata.base, services.plugin_db_gateway(SQLite),
services.cover_storage_service를 흉내 내고, 플러그인을 plugins.metadata.bookoasis_3d_plugin으로 불러온다."""
import importlib
import io
import os
import sqlite3
import sys
import tempfile
import types
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSION = {"username": "admin", "role": "admin"}
REQUEST_ARGS = {}     # 가짜 flask.request.args (독서도우미 채팅 메시지)
PLUGIN_CONFIG = {}    # 가짜 플러그인 설정 저장소 {plugin_id: cfg}
SIBLINGS = {}         # 가짜 다른 플러그인 {plugin_id: 제공자 인스턴스} (services.metadata_factory가 돌려줌)


def add_sibling(plugins_dir, pid, instance, files=None):
    """다른 플러그인 하나를 '설치'한다: plugins_dir/<pid>/<pid>.py + files, 제공자는 instance"""
    folder = os.path.join(plugins_dir, pid)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, pid + ".py"), "w", encoding="utf-8") as f:
        f.write("# fake\n")
    for rel, text in (files or {}).items():
        path = os.path.join(folder, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    SIBLINGS[pid] = instance


def _png(color=(200, 50, 50)):
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("RGB", (40, 60), color)
    for i in range(0, 40 * 60, 7):   # 무늬 (200바이트보다 크게)
        im.putpixel((i % 40, i // 40), ((i * 13) % 256, (i * 7) % 256, (i * 3) % 256))
    im.save(buf, "PNG")
    return buf.getvalue()


def install_stubs(gateway=None, covers=None):
    flask = types.ModuleType("flask")
    flask.session = SESSION
    flask.request = types.SimpleNamespace(args=REQUEST_ARGS)
    sys.modules["flask"] = flask

    base = types.ModuleType("plugins.metadata.base")

    class BaseMetadataProvider:
        id = "base"
        config_schema = []

        def get_db_gateway(self, db_type):
            return gateway(db_type) if gateway else None

        def get_plugin_config(self, db_type, default=None):
            return dict(PLUGIN_CONFIG.get(self.id) or (default or {}))

    base.BaseMetadataProvider = BaseMetadataProvider
    pkgs = {"plugins": types.ModuleType("plugins"), "plugins.metadata": types.ModuleType("plugins.metadata")}
    pkgs["plugins"].__path__ = []
    pkgs["plugins.metadata"].__path__ = [os.path.dirname(ROOT)]
    sys.modules.update(pkgs)
    sys.modules["plugins.metadata.base"] = base

    services = types.ModuleType("services")
    services.__path__ = []
    gwmod = types.ModuleType("services.plugin_db_gateway")
    gwmod.PluginDatabaseGateway = gateway
    cov = types.ModuleType("services.cover_storage_service")
    cov.get_covers_dir = lambda: covers or tempfile.gettempdir()
    fac = types.ModuleType("services.metadata_factory")

    class MetadataFactory:
        @classmethod
        def get_provider_by_id(cls, pid):
            if pid not in SIBLINGS:
                raise ValueError("'%s' 메타데이터 플러그인을 찾을 수 없습니다." % pid)
            return SIBLINGS[pid]

    fac.MetadataFactory = MetadataFactory
    sys.modules.update({"services": services, "services.plugin_db_gateway": gwmod, "services.cover_storage_service": cov,
                        "services.metadata_factory": fac})


def setup(tmp=None):
    tmp = tmp or tempfile.mkdtemp(prefix="bo3d_")
    covers = os.path.join(tmp, "covers")
    os.makedirs(covers, exist_ok=True)
    os.environ["BO3D_DATA_DIR"] = os.path.join(tmp, "data")
    os.environ["BO3D_PLUGINS_DIR"] = os.path.join(tmp, "plugins")   # 다른 플러그인은 add_sibling으로만
    os.makedirs(os.environ["BO3D_PLUGINS_DIR"], exist_ok=True)
    SIBLINGS.clear()

    dbs = {}
    for t in ("general", "adult", "audiobook", "video"):
        conn = sqlite3.connect(os.path.join(tmp, t + ".db"), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE libraries (id INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE books (id INTEGER PRIMARY KEY, library_id INTEGER, title TEXT, series_name TEXT, author TEXT,
              file_path TEXT, file_format TEXT, cover_image TEXT, genre TEXT, summary TEXT, is_deleted INTEGER DEFAULT 0);
        """)
        dbs[t] = conn
    # 일반: 만화 한 권(zip 3쪽) + 표지 파일
    comic = os.path.join(tmp, "comic_v1.zip")
    with zipfile.ZipFile(comic, "w") as z:
        for i in range(3):
            z.writestr("%03d.png" % i, _png((50 * i, 100, 200)))
    g = dbs["general"]
    g.execute("INSERT INTO libraries VALUES (1, '만화')")
    g.execute("INSERT INTO books VALUES (1, 1, '테스트 만화 1권', '테스트 만화', '작가', ?, 'zip', 'c1.png', '액션', '줄거리', 0)", (comic,))
    g.execute("INSERT INTO books VALUES (2, 1, '다른 책', '다른 시리즈', '누군가', ?, 'pdf', '', '', '', 0)", (os.path.join(tmp, "x.pdf"),))
    g.commit()
    with open(os.path.join(covers, "c1.png"), "wb") as f:
        f.write(_png())
    with open(os.path.join(tmp, "x.pdf"), "wb") as f:
        f.write(b"%PDF-1.4\n%fake\n")
    # 오디오북: 폴더 안 트랙 둘 (조각 받기) / 영상: 파일 하나 (코어 주소)
    abook = os.path.join(tmp, "audio_book")
    os.makedirs(abook, exist_ok=True)
    for i in range(2):
        with open(os.path.join(abook, "%02d.mp3" % (i + 1)), "wb") as f:
            f.write(bytes([i]) * (5 * 1024 * 1024 + 10))
    au = dbs["audiobook"]
    au.execute("INSERT INTO libraries VALUES (1, '오디오북')")
    au.execute("INSERT INTO books VALUES (1, 1, '들을 책', '들을 책', '', ?, 'mp3', '', '', '', 0)", (abook,))
    au.commit()
    vfile = os.path.join(tmp, "movie.mp4")
    with open(vfile, "wb") as f:
        f.write(b"\x00" * 100)
    vd = dbs["video"]
    vd.execute("INSERT INTO libraries VALUES (1, '영상')")
    vd.execute("INSERT INTO books VALUES (1, 1, '영화', '영화', '', ?, 'mp4', '', '', '', 0)", (vfile,))
    vd.commit()
    a = dbs["adult"]
    a.execute("INSERT INTO libraries VALUES (1, '성인')")
    a.execute("INSERT INTO books VALUES (1, 1, '성인 책', '성인 시리즈', '', ?, 'zip', '', '', '', 0)", (comic,))
    a.commit()

    class Gateway:
        def __init__(self, db_type):
            self.conn = dbs[db_type]

        def fetch_all(self, q, params=()):
            assert "%s" not in q, q
            return [dict(r) for r in self.conn.execute(q, params).fetchall()]

        def fetch_one(self, q, params=()):
            rows = self.fetch_all(q, params)
            return rows[0] if rows else None

        def set_plugin_config(self, plugin_id, cfg):
            PLUGIN_CONFIG[plugin_id] = dict(cfg)

        def execute(self, q, params=()):
            cur = self.conn.execute(q, params)
            self.conn.commit()
            return cur.rowcount

    install_stubs(Gateway, covers)

    name = "plugins.metadata." + os.path.basename(ROOT)
    for k in list(sys.modules):
        if k.startswith(name):
            del sys.modules[k]
    mod = importlib.import_module(name)
    provider = mod.Bookoasis3dPluginMetadataProvider()
    return provider, tmp


def call(provider, method, path, query=None, body=None):
    res = provider.run_context_menu_action("general", "api", {"method": method, "path": path, "query": query or {}, "body": body or {}})
    assert res["success"], res
    return res["r"]
