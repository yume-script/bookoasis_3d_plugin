# -*- coding: utf-8 -*-
"""코어는 플러그인 번들을 파일 하나(script.js / dashboard.js)씩 실행하므로, 같이 쓰는 doumi_mount.js를 앞에 붙여 만든다.
고친 뒤: python3 tools/build_bundles.py (테스트가 결과가 최신인지 확인한다)"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAIRS = (("script.src.js", "script.js"), ("dashboard.src.js", "dashboard.js"))
HEAD = "// 만든 파일 - 고치지 말고 {src}·doumi_mount.js를 고친 뒤 python3 tools/build_bundles.py\n"


def build():
    out = {}
    with open(os.path.join(ROOT, "doumi_mount.js"), encoding="utf-8") as f:
        common = f.read()
    for src, dst in PAIRS:
        with open(os.path.join(ROOT, src), encoding="utf-8") as f:
            out[dst] = HEAD.format(src=src) + common + "\n" + f.read()
    return out


if __name__ == "__main__":
    for name, text in build().items():
        with open(os.path.join(ROOT, name), "w", encoding="utf-8") as f:
            f.write(text)
        print("만듦:", name)
