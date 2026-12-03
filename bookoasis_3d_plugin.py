# -*- coding: utf-8 -*-
"""BookOasis 3D 서재 (BO3D) + 독서도우미 - BookOasis 플러그인판

독립형 BO3D(yume-script/bookoasis_3d)를 BookOasis 안에서 도는 카테고리 탭 플러그인으로 옮긴 것.

- 화면: category_tab 풀페이지. script.js가 RPC 'page'로 3D 서재 화면 전체(HTML)를 받아 iframe srcdoc에 넣는다.
- 서버: 화면이 부르는 'api/lib3d/…'를 iframe 안의 shim이 RPC 'api'로 바꿔 보내고, boa3d.rpc가 처리한다.
- 로그인·권한: BookOasis 세션을 그대로 쓴다 (관리자 = 설정 가능, 성인·오디오북·영상은 BookOasis 권한대로).
- DB: BookOasis 코어 DB (plugin_db_gateway) - 따로 주소를 넣지 않는다.
- 설정·표지 캐시: <BookOasis>/plugins/data/bookoasis_3d_plugin/
- 자식 프로세스·외부 MCP는 쓰지 않는다 (AI 직원은 코어 DB 읽기 전용 서재 도구만).
- 독서도우미(yume-script/reading_doumi)를 doumi/에 그대로 넣어 홈 위젯·마스코트로 쓴다 (boa3d/doumi_bridge.py).
"""
import logging

from flask import session

from plugins.metadata.base import BaseMetadataProvider

log = logging.getLogger(__name__)


def _rpc():
    from .boa3d import rpc
    return rpc


def _bridge():
    from .boa3d import doumi_bridge
    return doumi_bridge


def _doumi_schema():
    try:
        return [_bridge().ENABLE_FIELD] + _bridge().config_schema()
    except Exception:  # noqa: BLE001 - 독서도우미를 못 읽어도 3D 서재는 뜨게
        log.exception("독서도우미 설정 항목을 읽지 못했습니다")
        return []


class Bookoasis3dPluginMetadataProvider(BaseMetadataProvider):
    id = "bookoasis_3d_plugin"
    name = "3D 서재 (BO3D) + 독서도우미"
    is_searchable = False
    # 플러그인 설정 화면 = 독서도우미 설정 (LLM 키·모델·캐릭터). 3D 서재 설정은 3D 화면의 [설정]에서.
    config_schema = _doumi_schema()
    category_tab = {"title": "3D 서재", "icon": "fa-solid fa-building-columns", "order": 60, "sessions": "all"}
    # 홈 화면 위젯: 독서도우미 마스코트를 띄우고(다른 메뉴로 옮겨도 따라다님), 3D 서재로 바로 가는 단추
    home_widget = {
        "title": "독서도우미 · 3D 서재",
        "subtitle": "마스코트와 대화, 3D 서재 바로 가기",
        "icon": "fa-solid fa-comment-dots",
        "order": 95,
        "limit": 1,
        "sessions": "all",
        "layout": "grid",
        "size": 1,
    }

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

    def _doumi_state(self, db_type):
        """(관리자가 켰는지, 이 사람이 켰는지)"""
        cfg = self.get_plugin_config(db_type, default={}) or {}
        user = str(session.get("username") or "")
        return _bridge().enabled(cfg), _bridge().user_on(user)

    def get_dashboard_data(self, db_type, limit=10):
        """홈 위젯 카드 데이터 + 독서도우미 채팅 한 턴 (마스코트가 ?message=&history=로 부른다)"""
        admin_on, me_on = self._doumi_state(db_type)
        card = {"widget_type": "reading_doumi", "bo3d": True, "doumi": admin_on, "doumi_me": me_on}
        if not admin_on or not me_on:
            # 꺼져 있어도 카드는 그린다 (3D 서재 단추, 사람마다 다시 켜기). 채팅은 받지 않는다.
            try:
                from flask import request
                asked = bool((request.args.get("message") or "").strip())
            except Exception:  # noqa: BLE001
                asked = False
            if asked:
                return {"success": False, "error": "독서도우미가 꺼져 있습니다."}
            return {"success": True, "items": [card]}
        res = _bridge().fix_texts(_bridge().make(self.id).get_dashboard_data(db_type, limit=limit))
        if isinstance(res, dict) and isinstance(res.get("items"), list):
            for item in res["items"]:
                if isinstance(item, dict) and item.get("widget_type") == "reading_doumi":
                    item.update({k: v for k, v in card.items() if k != "widget_type"})
        return res

    def run_context_menu_action(self, db_type, action_id, context):
        rpc = _rpc()
        user = rpc.user_from_session(session)
        if action_id == "doumi":   # 독서도우미 켜짐 상태 / 이 사람의 켜기·끄기 ({on: true|false}를 주면 바꿈)
            if isinstance(context, dict) and "on" in context:
                _bridge().set_user(user["username"], bool(context.get("on")))
            admin_on, me_on = self._doumi_state(db_type)
            return {"success": True, "enabled": admin_on, "on": me_on}
        if action_id == "doumi_js":   # 독서도우미 마스코트 (홈 위젯·3D 서재 탭이 띄움)
            admin_on, me_on = self._doumi_state(db_type)
            if not admin_on:
                return {"success": False, "error": "관리자가 독서도우미를 꺼 두었습니다."}
            if not me_on:
                return {"success": False, "error": "독서도우미를 꺼 두었습니다.", "off": True}
            return {"success": True, "js": _bridge().script(self.id), "version": _bridge().version()}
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
