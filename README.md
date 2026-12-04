# BookOasis 3D 서재 플러그인 (bookoasis_3d_plugin)

3D 서재(BO3D)와 독서도우미(reading_doumi)를 한 플러그인으로 묶었습니다.
- **[3D 서재] 탭**: 3D 건물·층·책장, 서재 안에서 읽기, 함께 보기·채팅, AI 직원.
- **홈 위젯 [독서도우미 · 3D 서재]**: 오른쪽 아래 마스코트와 대화(책 추천·서재 검색·독서 기록·명령어), 3D 서재 바로 가기.
  내 설정 > 홈 화면 플러그인 배치 모드를 켜고 홈의 + 위젯 추가에서 고릅니다.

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
- 자식 프로세스·외부 MCP는 쓰지 않습니다. AI 직원은 코어 DB를 읽는 서재 도구(`search_books`, `get_random_book`,
  `get_library_stats`, 읽기 전용)와 기본 도구(시각·날씨·웹 페이지)만 씁니다. 외부 AI 연동은 BookOasis 자체 MCP를 쓰세요.

## 독서도우미 (doumi/)
- **독서도우미 플러그인을 따로 설치할 필요가 없습니다.** BO3D 안에 들어 있어 이 플러그인 하나로 마스코트·홈 위젯·대화가 모두 됩니다.
- 독서도우미는 별도 저장소(yume-script/reading_doumi)에서 계속 개발합니다. `doumi/`에는 그 파일을 **고치지 않고** 그대로 넣습니다.
- 연결은 `boa3d/doumi_bridge.py`에서만: Provider의 id를 이 플러그인 것으로 바꿔 설정·대화 기록을 이 플러그인에 저장하고,
  마스코트 `script.js`의 데이터 주소를 이 플러그인 홈 위젯 주소로 바꿔 내려 줍니다.
- 갱신: `tools/sync_doumi.sh ../reading_doumi` 후 `python3 -m pytest`. 가져온 커밋은 `doumi/UPSTREAM`.
- **LLM 연결은 3D 서재 [설정 > AI 설정]과 함께 씁니다**: 독서도우미 LLM 키 칸이 비어 있으면 3D 서재 AI 설정의 OpenAI 호환 연결(주소·키·모델)을 그대로 씁니다.
  독서도우미만 다른 LLM을 쓰려면 아래 플러그인 설정에 키·주소·모델을 넣으세요 (anthropic 연결은 독서도우미가 못 씀).
- 설정: BookOasis 환경설정 > 플러그인 > **3D 서재 (BO3D) + 독서도우미**의 LLM 키·모델·캐릭터 항목
  (독서도우미 안내 문구의 '플러그인 > 독서도우미'는 이 플러그인 설정을 말합니다).
- **켜고 끄기**: 독서도우미를 안 쓰는 사람도 있으니 끌 수 있습니다.
  - 관리자: 플러그인 설정의 `독서도우미 쓰기`를 끔으로 하면 모두에게 꺼집니다 (3D 서재만 씀).
  - 사람마다: 홈 위젯이나 3D 서재 탭 위쪽의 [독서도우미 끄기/켜기]. 계정별로 기억합니다 (기본 켬, `doumi_users.json`).
- 독서도우미 플러그인을 따로 설치해 둔 경우 마스코트는 먼저 뜬 쪽 하나만 보입니다.
- **3D 서재 안의 독서도우미**: 켜져 있으면 1층 로비 오른쪽에 분홍 이름표 '독서도우미 · 말 걸기' 인물이 서 있습니다.
  누르면 독서도우미 대화창이 열립니다. 관리자나 그 사람이 독서도우미를 끄면 인물도 사라집니다.

## 설정·데이터
- 서재 화면 설정과 AI 설정은 화면의 [설정]에서 (관리자만). 값은 `<BookOasis>/plugins/data/bookoasis_3d_plugin/`
  (`settings.json`, `lib3d_settings.json`, 표지 캐시 등)에 저장됩니다. 경로는 환경변수 `BO3D_DATA_DIR`로 바꿀 수 있습니다.
- 서가 배치: 기본은 **기본 라이브러리**(열린 서가). [설정 > 3D 모형 > 서가 배치]에서 미로 서가로 바꿀 수 있습니다.
- 3D 서재 AI(손님 대화·AI 직원): 3D 화면 [설정 > AI 설정]. OpenAI 호환 주소(기본)로 쓰는 것을 권합니다. `anthropic` 공급자는 BookOasis 파이썬에 `anthropic` 패키지가 있어야 합니다.

## 범위
되는 것: 3D 건물·층·책장, 표지, 서재 안에서 읽기(만화·웹툰 그림, epub, **PDF**)·듣기·보기(**오디오북·영상**),
BookOasis 뷰어로 열기, 함께 보기·채팅, AI 직원 대화·자율 업무, 서재 설정.

### 서재 안 오디오북·영상·PDF
- 파일 하나짜리 책(PDF, 영상·오디오 파일 하나): 코어의 `/api/media/pdf?db_type=…&book_id=…`(Range 지원)로 바로 받습니다.
- 폴더 안 여러 트랙: 플러그인 RPC로 4MB씩 받아 이어 붙여 재생합니다 (트랙 하나 700MB까지, 다 받은 뒤 재생).
  큰 영상 폴더는 [BookOasis 뷰어]가 낫습니다. mkv·avi·HEVC처럼 브라우저가 못 여는 형식도 BookOasis 뷰어로 보세요.

### 바깥 건물 (해당 플러그인이 설치·활성화돼 있을 때만)
| 건물 | 필요한 플러그인 | 비고 |
|---|---|---|
| 브런치 낭독 코너 (1층) | `ym_brunch` | 그 플러그인의 목록·글·낭독(TTS)을 그대로 씀 |
| 픽시브 전시관 (길 건너) | `pixiv_ranking` | [설정 > 창밖 풍경 > 픽시브]에서 켬. 쿠키를 비워 두면 그 플러그인의 PHPSESSID를 씀 |
| 오락실 (1층 입구 왼쪽) | `ym_mini_game` | 그 플러그인의 `games/` 게임을 오락기마다 하나씩 |
| 영화관 (맨 위층) | `ym_m3u_player` | 그 플러그인의 M3U 소스(IPTV)를 스크린에 상영. 재생은 코어 `/api/webview/hls-proxy` (허용 도메인 설정을 따름) |
| 재즈 청음실 (길 건너) | 없음 (내장) | 인터넷 재즈 라디오를 브라우저가 직접 받음 (스펙트럼 막대 없음). [설정 > 창밖 풍경 > 거리]에서 청음실 건물을 비우면 없앰 |

플러그인을 끄거나 지우면(15초 안에) 그 건물도 사라집니다. 텔레그램 영상(YMPlayer)은 플러그인판에서 지원하지 않습니다.

## 개발
- `script.js`·`dashboard.js`는 만든 파일입니다. `script.src.js`·`dashboard.src.js`·`doumi_mount.js`를 고친 뒤
  `python3 tools/build_bundles.py` (코어가 번들을 파일 하나씩만 실행해서 공통 코드를 앞에 붙임).

## 테스트
```bash
python3 -m pytest
python3 tests/serve_fake.py 8765   # 가짜 BookOasis: http://127.0.0.1:8765/ (3D 탭), /home (홈 위젯)
BO3D_FAKE_DEMO=1 python3 tests/serve_fake.py 8765   # + 소리 나는 오디오북, 가짜 미니게임·M3U 플러그인
```
