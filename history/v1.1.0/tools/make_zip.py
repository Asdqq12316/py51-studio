"""把 dist/py51Studio 目录打包成便携版 zip：dist/py51Studio-win64.zip。"""
from __future__ import annotations

import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "dist", "py51Studio")
OUT = os.path.join(ROOT, "dist", "py51Studio-win64.zip")


def main() -> int:
    if not os.path.isfile(os.path.join(SRC, "py51Studio.exe")):
        print("未找到 dist\\py51Studio\\py51Studio.exe，请先运行 PyInstaller 打包")
        return 1
    if os.path.exists(OUT):
        os.remove(OUT)
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for dp, _dn, fn in os.walk(SRC):
            for f in fn:
                full = os.path.join(dp, f)
                arc = os.path.join("py51Studio", os.path.relpath(full, SRC))
                zf.write(full, arc)
                count += 1
    print("便携版 zip 已生成：%s（%d 个文件，%.1f MB）" % (OUT, count, os.path.getsize(OUT) / 1024 / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
