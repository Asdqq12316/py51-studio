"""运行路径适配：源码运行与 PyInstaller 打包（frozen）运行共用。"""
from __future__ import annotations

import os
import shutil
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> str:
    """打包后的资源根目录（PyInstaller 解包目录）或源码项目根目录。"""
    if is_frozen():
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def user_data_dir() -> str:
    """用户可写目录：%LOCALAPPDATA%/py51Studio（非 Windows 回退到 ~/.py51Studio）。"""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        path = os.path.join(base, "py51Studio")
    else:
        path = os.path.join(os.path.expanduser("~"), ".py51Studio")
    os.makedirs(path, exist_ok=True)
    return path


def work_dir() -> str:
    """默认输出目录（未保存文件编译出的 HEX 等）。"""
    if is_frozen():
        d = os.path.join(user_data_dir(), "build")
        os.makedirs(d, exist_ok=True)
        return d
    return bundle_dir()


def examples_dir() -> str:
    """示例目录。打包运行时把内置示例复制到用户目录，保证可读可改可保存。"""
    if not is_frozen():
        return os.path.join(bundle_dir(), "examples")
    src = os.path.join(bundle_dir(), "examples")
    dst = os.path.join(user_data_dir(), "examples")
    os.makedirs(dst, exist_ok=True)
    if os.path.isdir(src):
        for fn in os.listdir(src):
            if not fn.lower().endswith(".py"):
                continue
            s_path = os.path.join(src, fn)
            d_path = os.path.join(dst, fn)
            try:
                if (not os.path.exists(d_path)) or os.path.getmtime(s_path) > os.path.getmtime(d_path):
                    shutil.copy2(s_path, d_path)
            except OSError:
                pass
    return dst


def resource_path(*parts: str) -> str:
    return os.path.join(bundle_dir(), *parts)
