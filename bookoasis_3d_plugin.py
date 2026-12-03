# -*- coding: utf-8 -*-
"""BookOasis 3D 서재 (BO3D) - BookOasis 플러그인판

독립형 BO3D(yume-script/bookoasis_3d)를 BookOasis 안에서 도는 카테고리 탭 플러그인으로 옮긴 것.

- 화면: category_tab 풀페이지. script.js가 RPC 'page'로 3D 서재 화면 전체(HTML)를 받아 iframe srcdoc에 넣는다.
- 서버: 화면이 부르는 'api/lib3d/…'를 iframe 안의 shim이 RPC 'api'로 바꿔 보내고, boa3d.rpc가 처리한다.
- 로그인·권한: BookOasis 세션을 그대로 쓴다 (관리자 = 설정 가능, 성인·오디오북·영상은 BookOasis 권한대로).
- DB: BookOasis 코어 DB (plugin_db_gateway) - 따로 주소를 넣지 않는다.
- 설정·표지 캐시: <BookOasis>/plugins/data/bookoasis_3d_plugin/
- 자식 프로세스는 쓰지 않는다 (BookOasis MCP는 DB 직접 조회 도구로 바꿈).
"""
import logging

from flask import session

from plugins.metadata.base import BaseMetadataProvider

log = logging.getLogger(__name__)


def _rpc():
    from .boa3d import rpc
    return rpc


class Bookoasis3dPluginMetadataProvider(BaseMetadataProvider):
    id = "bookoasis_3d_plugin"
    name = "3D 서재 (BO3D)"
    is_searchable = False
    config_schema = []
    category_tab = {"title": "3D 서재", "icon": "fa-solid fa-building-columns", "order": 60, "sessions": "all"}

    # 검색용 플러그인이 아니다
    def search(self, db_type, query):
        return []

    def apply(self, db_type, book_id, item_data):
        return False

    def start_background_service(self, db_type):
        """BookOasis가 켜질 때: 함께 보기 소식·AI 직원 자율 업무 (설정돼 있을 때만 실제로 일함)"""
        try:
            _rpc().start_background()
        except Exception:  # noqa: BLE001 - 서재가 안 떠도 BookOasis는 그대로
            log.exception("BO3D 백그라운드 시작 실패")

    def run_context_menu_action(self, db_type, action_id, context):
        rpc = _rpc()
        user = rpc.user_from_session(session)
        if action_id == "page":
            from .boa3d import page
            return {"success": True, "html": page.build(self.id), "version": _version()}
        if action_id == "api":
            # 코어는 success가 아니면 400으로 돌려주므로, 안쪽 결과는 r에 싸서 언제나 success로 보낸다
            return {"success": True, "r": rpc.handle(user, context if isinstance(context, dict) else {})}
        return {"success": False, "error": "알 수 없는 동작입니다: %s" % action_id}


def _version():
    import json
    import os
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION"), encoding="utf-8") as f:
            return json.loads("{" + f.read().strip().strip("{}") + "}").get("plugin version", "")
    except (OSError, ValueError):
        return ""
