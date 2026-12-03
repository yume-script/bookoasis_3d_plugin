# BookOasis 3D 서재 플러그인 (bookoasis_3d_plugin)

독립형 BO3D(yume-script/bookoasis_3d)를 BookOasis 안에서 도는 **카테고리 탭 플러그인**으로 옮긴 것입니다.
별도 서버·포트·로그인 없이 BookOasis 화면의 [3D 서재] 탭에서 바로 엽니다.

## 설치
BookOasis의 `plugins/metadata/` 아래에 이 저장소를 **`bookoasis_3d_plugin`** 폴더 이름으로 넣습니다.

```bash
cd <BookOasis>/plugins/metadata
git clone https://github.com/yume-script/bookoasis_3d_plugin.git bookoasis_3d_plugin
```

BookOasis 환경설정 > 플러그인에서 켜면 [3D 서재] 탭이 생깁니다. 업데이트는 폴더에서 `git pull` 후 BookOasis를 다시 시작하거나 플러그인 다시 불러오기.

## 동작 방식
- `script.js`가 RPC `page`로 3D 서재 화면 전체(HTML)를 받아 같은 출처의 iframe(srcdoc)에 띄웁니다.
- 화면 안의 `web/shim.js`가 `fetch('api/lib3d/…')`와 `img.src='api/lib3d/…'`를 BookOasis 플러그인 RPC
  (`/api/media/context-menu/book/plugins/action`, `action_id: "api"`)로 바꿔 보냅니다. 그림은 base64 → blob 주소.
- 서버 쪽은 `boa3d/rpc.py`가 독립형 `web.py`의 `/api/lib3d/…` 라우트를 그대로 처리합니다.
- DB는 BookOasis 코어 DB(`services.plugin_db_gateway`), 표지는 코어 표지 폴더에서 바로 읽습니다.
- 자식 프로세스는 쓰지 않습니다 (BookOasis 플러그인 보안 검사). BookOasis MCP 대신 DB를 직접 읽는 읽기 전용 AI 도구
  (`search_books`, `get_random_book`, `get_library_stats`)를 씁니다. 추가 MCP는 http(s) 주소만 됩니다.

## 설정·데이터
- 서재 화면 설정과 AI 설정은 화면의 [설정]에서 (관리자만). 값은 `<BookOasis>/plugins/data/bookoasis_3d_plugin/`
  (`settings.json`, `lib3d_settings.json`, 표지 캐시 등)에 저장됩니다. 경로는 환경변수 `BO3D_DATA_DIR`로 바꿀 수 있습니다.
- 서가 배치: 기본은 **기본 라이브러리**(열린 서가). [설정 > 3D 모형 > 서가 배치]에서 미로 서가로 바꿀 수 있습니다.
- AI: OpenAI 호환 주소(기본)로 쓰는 것을 권합니다. `anthropic` 공급자는 BookOasis 파이썬에 `anthropic` 패키지가 있어야 합니다.

## 1단계 범위
되는 것: 3D 건물·층·책장, 표지, 서재 안에서 읽기(만화·웹툰 그림, epub), BookOasis 뷰어로 열기, 함께 보기·채팅,
AI 직원 대화·자율 업무, 서재 설정.
아직 없는 것: 재즈 청음실, 브런치 낭독, 픽시브 전시관, 영화관(YMPlayer), 오락실. 오디오북·영상·PDF는 BookOasis 뷰어로 엽니다.

## 테스트
```bash
python3 -m pytest
python3 tests/serve_fake.py 8765   # 가짜 BookOasis로 브라우저에서 확인 (http://127.0.0.1:8765/)
```
