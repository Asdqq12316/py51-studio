"""GUI 启动器：先显示带进度的启动窗口，再分阶段加载主题、芯片库、主窗口。

启动阶段：
    15%  加载主题样式
    35%  加载芯片型号库
    55%  构建界面与编辑器
    97%  显示主窗口
环境变量：
    PY51_SERVER=1               以内网 Web 服务模式启动（不加载 Qt）
    PY51_TIMING=1 或 文件路径   输出各阶段耗时
    PY51_SHOT=文件路径          窗口显示后自动截图并退出（自动化验证用）
    PY51_SHOT_SIM=1             截图前先执行一次仿真
命令行：
    --server [--host IP] [--port 端口] [--token 口令]   内网 Web 服务模式
"""
from __future__ import annotations

import os
import sys
import time
import traceback


def _log_crash(text: str) -> str:
    try:
        from .paths import user_data_dir
        path = os.path.join(user_data_dir(), "error.log")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
        return path
    except Exception:
        return ""


def _report_crash(message: str) -> None:
    path = _log_crash(message)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "py51 Studio 启动失败",
                             "程序启动时发生错误：\n\n%s\n\n详细信息已写入：\n%s" % (message[-1200:], path))
    except Exception:
        pass


def _selftest_target():
    """检测是否以自检模式启动：环境变量 PY51_SELFTEST 或命令行 --selftest [报告路径]。"""
    env = os.environ.get("PY51_SELFTEST")
    if env is not None:
        return env or "1"
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--selftest":
            nxt = argv[i + 1] if i + 1 < len(argv) else ""
            return nxt if nxt and not nxt.startswith("-") else "1"
    return None


def _server_mode() -> bool:
    """--server 或 PY51_SERVER=1：内网 Web 服务模式（不加载 Qt，纯标准库 + py51 核心）。"""
    if os.environ.get("PY51_SERVER", "") == "1":
        return True
    return "--server" in sys.argv[1:]


def main(initial_file=None) -> int:
    if _server_mode():
        from py51.webserver import main as server_main
        return server_main(sys.argv[1:])

    target = _selftest_target()
    if target is not None:
        # 自检模式：不创建窗口，验证自带依赖与核心链路后写报告退出（供安装/打包自动化验证）
        from .selftest import format_report, run_selftest, write_report
        report = run_selftest()
        path = write_report(report, target)
        text = format_report(report) + "\n报告文件：" + path
        if sys.stdout is not None:
            try:
                print(text)
            except Exception:  # noqa: BLE001
                pass
        return 0 if report["ok"] else 2

    t_start = time.perf_counter()
    timings = []

    def mark(name: str) -> None:
        timings.append((name, (time.perf_counter() - t_start) * 1000.0))

    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QFont, QIcon
        from PySide6.QtWidgets import QApplication
        mark("import Qt")

        app = QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName("py51 Studio")
        app.setOrganizationName("py51")
        app.setStyle("Fusion")
        mark("QApplication")

        from py51 import __version__
        from .splash import Splash
        splash = Splash(__version__)
        splash.show()
        app.processEvents()

        def stage(msg: str, pct: float) -> None:
            splash.set_progress(pct, msg)

        stage("正在加载主题样式…", 15)
        from . import paths, theme
        app.setStyleSheet(theme.QSS)
        app.setFont(QFont("Microsoft YaHei UI", 10))
        icon_file = paths.resource_path("assets", "py51.ico")
        if os.path.isfile(icon_file):
            app.setWindowIcon(QIcon(icon_file))
        mark("theme")

        stage("正在加载芯片型号库…", 35)
        import py51.devices as _devices  # noqa: F401
        _devices.all_devices()
        mark("devices")

        stage("正在构建界面与编辑器…", 55)
        from .app import MainWindow
        mark("import app")

        win = MainWindow(initial_file, progress=stage)
        mark("MainWindow")

        stage("正在完成启动…", 97)
        win.show()
        app.processEvents()
        splash.close()
        mark("shown")

        # ---- 启动耗时日志（可选） ----
        timing_target = os.environ.get("PY51_TIMING")
        if timing_target:
            lines = ["py51 Studio 启动耗时（毫秒）:"] + [
                "  %-16s %7.1f" % (n, ms) for n, ms in timings
            ] + ["  %-16s %7.1f" % ("合计", timings[-1][1])]
            text = "\n".join(lines) + "\n"
            if timing_target not in ("1", ""):
                try:
                    with open(timing_target, "w", encoding="utf-8") as fh:
                        fh.write(text)
                except OSError:
                    pass
            elif sys.stdout is not None:
                print(text)

        # ---- 自动化验证钩子：截图 / 仿真后退出 ----
        shot = os.environ.get("PY51_SHOT")
        if shot:
            if os.environ.get("PY51_SHOT_SIM", "") == "1":
                QTimer.singleShot(150, win.run_sim)

            def _grab() -> None:
                try:
                    win.grab().save(shot)
                finally:
                    if os.environ.get("PY51_KEEP_OPEN", "") != "1":
                        app.quit()

            QTimer.singleShot(int(os.environ.get("PY51_SHOT_DELAY", "2000")), _grab)

        return app.exec()
    except Exception:  # noqa: BLE001
        tb = traceback.format_exc()
        if sys.stderr is not None:
            sys.stderr.write(tb)
        _report_crash(tb)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
