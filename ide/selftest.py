"""运行环境自检：确认程序（尤其是打包后的 exe）自带全部运行依赖，无需用户安装任何环境。

用法：
    python -m ide.launcher --selftest [报告.json]
    set PY51_SELFTEST=报告.json && py51Studio.exe
IDE 菜单：帮助 → 运行环境自检…
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time

from . import paths


def _check_qt() -> str:
    import PySide6
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401

    return "PySide6 %s / Qt %s" % (PySide6.__version__, QtCore.qVersion())


def _check_serial() -> str:
    import serial

    from py51 import isp

    ports = isp.list_serial_ports()
    suffix = ("（%s）" % ", ".join(ports)) if ports else ""
    return "pyserial %s，当前可用串口 %d 个%s" % (serial.__version__, len(ports), suffix)


def _check_devices() -> str:
    from py51.devices import DEFAULT_DEVICE, all_devices, get

    devices = all_devices()
    if len(devices) < 150:
        raise RuntimeError("芯片型号库数量异常：%d" % len(devices))
    dev = get(DEFAULT_DEVICE)
    return "%d 个 STC 型号，默认 %s（%s 内核，Flash %dKB）" % (
        len(devices), dev.name, dev.core, dev.flash // 1024)


def _check_resources() -> str:
    icon = paths.resource_path("assets", "py51.ico")
    examples = paths.examples_dir()
    hello = os.path.join(examples, "hello.py")
    for path in (icon, hello):
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
    return "图标与示例资源就绪：%s" % examples


def _read_example() -> str:
    with open(os.path.join(paths.examples_dir(), "hello.py"), encoding="utf-8") as fh:
        return fh.read()


def _check_build() -> str:
    from py51.devices import DEFAULT_DEVICE, get
    from py51.pipeline import build

    res = build(_read_example(), get(DEFAULT_DEVICE), backend="vm")
    text = res.hex_text.strip()
    if not text.startswith(":") or not text.endswith(":00000001FF"):
        raise RuntimeError("生成的 HEX 格式不正确")
    if res.code_size > res.code_limit:
        raise RuntimeError("代码超出 Flash 容量")
    return "内置编译器直出 Intel HEX：Flash %d/%d 字节，XRAM %d/%d 字节，串口 %d bps" % (
        res.code_size, res.code_limit, res.xram_used, res.xram_limit, res.baud)


def _check_simulate() -> str:
    from py51.devices import DEFAULT_DEVICE, get
    from py51.pipeline import simulate

    # 用一段短程序验证“编译 → 8051 机器码 → 仿真执行 → 串口输出”整条链路
    src = "total = 0\nfor i in range(1, 6):\n    total += i\nprint('selftest', total)\n"
    res = simulate(src, get(DEFAULT_DEVICE), max_cycles=4_000_000)
    out = res.output.strip()
    if out != "selftest 15":
        raise RuntimeError("仿真输出不符合预期：%r" % out[-200:])
    return "内置 8051 仿真运行正常：%d 个机器周期，输出 %r" % (res.cycles, out)


def _check_isp() -> str:
    from py51 import isp

    for name in ("StcIsp", "flash_device", "hex_to_flash_image", "list_serial_ports"):
        if not hasattr(isp, name):
            raise AttributeError("py51.isp 缺少 %s" % name)
    return "串口 ISP 烧录模块与 HEX 解析器已加载"


def _check_libraries() -> str:
    from py51 import libraries
    from py51.devices import DEFAULT_DEVICE, get
    from py51.pipeline import simulate

    names = libraries.library_names()
    if len(names) < 50:
        raise RuntimeError("内置库数量不足：%d" % len(names))
    catalog = libraries.list_libraries()
    if len(catalog) != len(names) or not all(x["summary"] for x in catalog):
        raise RuntimeError("内置库目录信息不完整")
    if not libraries.is_library("ssd1306"):
        raise RuntimeError("缺少 ssd1306 库")
    # 验证内置库能直接 import 并在模拟器中运行
    src = "from math import gcd\nimport crc\nprint(gcd(12, 18), crc.crc8('123456789'))\n"
    res = simulate(src, get(DEFAULT_DEVICE), max_cycles=2_000_000)
    out = res.output.strip()
    if out != "6 161":
        raise RuntimeError("内置库仿真输出不符合预期：%r" % out)
    return "内置 %d 个常用库可直接 import 调用（含 ssd1306、lcd1602、i2c、dht11、ds18b20 等）" % len(names)


def _check_webserver() -> str:
    """本地回环启动内置 Web 服务，验证静态前端、口令鉴权、编译/仿真/库 API。"""
    import json
    import threading
    import urllib.error
    import urllib.request

    from py51 import webserver as W

    for fn in ("index.html", "app.css", "app.js"):
        if not os.path.isfile(os.path.join(W.web_dir(), fn)):
            raise FileNotFoundError("缺少 Web 前端资源: %s" % fn)
    cfg = W.ServerConfig(host="127.0.0.1", port=0, token="py51_selftest", web_dir=W.web_dir())
    httpd = W.create_server(cfg)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % port

    def req(path: str, payload=None, token: str = "py51_selftest"):
        data = None
        headers = {}
        if token:
            headers["X-Py51-Token"] = token
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(base + path, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8")

    try:
        code, html = req("/")
        if code != 200 or "py51 Studio" not in html:
            raise RuntimeError("Web 首页不可用")
        try:
            req("/api/health", token="")
            raise RuntimeError("访问口令未生效")
        except urllib.error.HTTPError as exc:
            if exc.code != 401:
                raise RuntimeError("访问口令返回码异常: %d" % exc.code) from exc
        _, meta = req("/api/meta")
        if json.loads(meta)["library_count"] < 50:
            raise RuntimeError("Web 元数据缺少内置库")
        _, built = req("/api/build", {"source": "print(1 + 2)\n"})
        if not json.loads(built)["hex_text"].startswith(":"):
            raise RuntimeError("Web 编译接口输出异常")
        _, sim = req("/api/simulate", {"source": "from math import gcd\nprint(gcd(12, 18))\n"})
        if json.loads(sim)["output"].strip() != "6":
            raise RuntimeError("Web 仿真接口输出异常")
        _, lib = req("/api/library?name=ssd1306.py")
        if "def " not in lib:
            raise RuntimeError("Web 内置库源码接口异常")
    finally:
        httpd.shutdown()
        httpd.server_close()
    return "内网 Web 服务与离线前端就绪（HTTP API / 口令鉴权 / 编译 / 仿真 / 内置库全部通过）"


_CHECKS = (
    ("Qt 图形界面库", _check_qt),
    ("串口库 (pyserial)", _check_serial),
    ("STC 芯片型号库", _check_devices),
    ("示例与图标资源", _check_resources),
    ("编译器直出 HEX", _check_build),
    ("内置 8051 仿真", _check_simulate),
    ("内置常用库", _check_libraries),
    ("串口烧录模块", _check_isp),
    ("内网 Web 服务", _check_webserver),
)


def run_selftest() -> dict:
    """依次执行全部自检项，返回可序列化的报告。任何一项失败都不会抛出异常。"""
    from py51 import __version__

    started = time.perf_counter()
    checks = []
    for name, fn in _CHECKS:
        t0 = time.perf_counter()
        try:
            detail = fn()
            ok = True
        except Exception as exc:  # noqa: BLE001
            ok = False
            detail = "%s: %s" % (type(exc).__name__, exc)
        checks.append({
            "name": name,
            "ok": ok,
            "detail": str(detail),
            "ms": round((time.perf_counter() - t0) * 1000.0, 1),
        })
    return {
        "app": "py51 Studio",
        "version": __version__,
        "ok": all(c["ok"] for c in checks),
        "frozen": paths.is_frozen(),
        "executable": sys.executable,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
        "checks": checks,
    }


def format_report(report: dict) -> str:
    lines = [
        "%s %s 运行环境自检" % (report["app"], report["version"]),
        "运行方式：%s    可执行文件：%s" % ("打包 exe（自带依赖）" if report["frozen"] else "源码运行", report["executable"]),
        "环境：Python %s | %s" % (report["python"], report["platform"]),
        "",
    ]
    for item in report["checks"]:
        mark = "通过" if item["ok"] else "失败"
        lines.append("[%s] %s：%s" % (mark, item["name"], item["detail"]))
    passed = sum(1 for c in report["checks"] if c["ok"])
    lines += ["", "结论：%d/%d 项通过，耗时 %.0f ms%s" % (
        passed, len(report["checks"]), report["elapsed_ms"],
        "——程序自带全部运行依赖，可离线直接使用。" if report["ok"] else "——请检查失败项。")]
    return "\n".join(lines)


def write_report(report: dict, target: str = "1") -> str:
    """把自检报告写入文件；target 为 1 或空时写入用户数据目录下的 selftest.json。"""
    if not target or target == "1":
        path = os.path.join(paths.user_data_dir(), "selftest.json")
    else:
        path = os.path.abspath(target)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path
