# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：把 Python 解释器、PySide6、pyserial 全部打进 exe（用户无需安装任何依赖）。

构建命令：  python -m PyInstaller --noconfirm --clean py51Studio.spec
产物：      dist/py51Studio/py51Studio.exe   （目录版，启动快，推荐；整个文件夹一起分发）
"""
import os

project_dir = os.path.abspath(SPECPATH)
icon_path = os.path.join(project_dir, "assets", "py51.ico")

a = Analysis(
    ["run.py"],
    pathex=[project_dir],
    binaries=[],
    datas=[
        ("examples", "examples"),
        ("assets", "assets"),
        ("py51/lib", "py51/lib"),
    ],
    hiddenimports=[
        "serial.tools.list_ports",
        "serial.tools.list_ports_windows",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "doctest",
        "pydoc",
        "pdb",
        "lib2to3",
        "test",
        "distutils",
        "setuptools",
        "pip",
        # 纯 Widgets 应用用不到的网络 / SVG / 打印支持模块
        "PySide6.QtNetwork",
        "PySide6.QtSvg",
        "PySide6.QtPrintSupport",
    ],
    noarchive=False,
    optimize=0,
)

# 过滤掉用不到的大文件（软件 OpenGL 回退库 20MB、QtNetwork/QtSvg 及其插件等）
_DROP_PATTERNS = (
    "opengl32sw",
    "qt6network",
    "qtnetwork",
    "qt6svg",
    "qt6printsupport",
    "qt6dbus",
    "networkinformation",
    "plugins\\tls",
    "plugins/tls",
    "qsvgicon",
    "imageformats\\qsvg",
    "imageformats/qsvg",
    "imageformats\\qpdf",
    "imageformats/qpdf",
    "iconengines\\qsvgicon",
    "iconengines/qsvgicon",
)


def _keep(entry):
    name = entry[0].replace("\\", "/").lower()
    return not any(pat.replace("\\\\", "/").lower() in name for pat in _DROP_PATTERNS)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="py51Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="py51Studio",
)
