#!/usr/bin/env bash
# 독서도우미(yume-script/reading_doumi)를 doumi/에 그대로 다시 가져온다.
# 독서도우미는 따로 개발하므로 doumi/ 안의 파일은 고치지 않는다 - 연결은 boa3d/doumi_bridge.py에서만.
# 사용: tools/sync_doumi.sh [reading_doumi 체크아웃 경로 (기본: ../reading_doumi)]
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="${1:-../reading_doumi}"
FILES="reading_doumi.py __init__.py VERSION README.md script.js style.css index.html dashboard.html dashboard.css dashboard.js"
for f in $FILES; do cp "$SRC/$f" "doumi/$f"; done
rev=$(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)
printf '%s\n' "$rev" > doumi/UPSTREAM
echo "doumi/ ← $SRC ($rev)"
echo "확인: python3 -m pytest"
