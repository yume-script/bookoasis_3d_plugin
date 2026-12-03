# -*- coding: utf-8 -*-
"""BookOasis DB (플러그인판): 코어의 플러그인 DB 게이트웨이(services.plugin_db_gateway)를 감싼다.

BO3D 코드는 %s 자리표시자로 쓰여 있다. 코어 게이트웨이는 ?로 받아 MariaDB면 %s로 바꾸므로
여기서 %s → ?로 바꿔 넘긴다 (쿼리 문자열 안에 ? 글자를 직접 쓰지 말 것).
"""
import datetime
import decimal
import threading


class DBError(RuntimeError):
    pass


def _plain(value):
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, datetime.timedelta):
        return value.total_seconds()
    if isinstance(value, decimal.Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return value


def _row(row):
    try:
        items = dict(row).items()
    except (TypeError, ValueError):
        items = zip(row.keys(), tuple(row))
    return {k: _plain(v) for k, v in items}


def _core_gateway(db_type):
    """코어 게이트웨이 (테스트에서 바꿔 끼울 수 있게 함수로)"""
    from services.plugin_db_gateway import PluginDatabaseGateway
    return PluginDatabaseGateway(db_type)


class Gateway:
    def __init__(self, db_type):
        self.db_type = db_type
        self.url = "bookoasis://" + db_type
        self.core = _core_gateway(db_type)

    @staticmethod
    def _sql(sql):
        return sql.replace("%s", "?")

    def fetch_all(self, sql, params=()):
        return [_row(r) for r in (self.core.fetch_all(self._sql(sql), tuple(params or ())) or [])]

    def fetch_one(self, sql, params=()):
        r = self.core.fetch_one(self._sql(sql), tuple(params or ()))
        return _row(r) if r is not None else None

    def execute(self, sql, params=()):
        return self.core.execute(self._sql(sql), tuple(params or ()))

    def fetch_in(self, sql, values, chunk=200):
        values = list(values)
        out = []
        for i in range(0, len(values), chunk):
            part = values[i:i + chunk]
            out.extend(self.fetch_all(sql.replace("{marks}", ",".join(["?"] * len(part))), part))
        return out


_CACHE = {}
_LOCK = threading.Lock()


def configured():
    return True


def gateway(db_type):
    with _LOCK:
        gw = _CACHE.get(db_type)
        if gw is None:
            gw = _CACHE[db_type] = Gateway(db_type)
        return gw


def describe(url):
    return "BookOasis DB (%s)" % str(url or "").replace("bookoasis://", "")
