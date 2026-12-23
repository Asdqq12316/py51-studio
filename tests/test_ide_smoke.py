"""IDE 冒烟测试（无界面/离屏模式）：启动窗口、打开示例、编译、仿真、芯片选择对话框、截图。

运行： python -m unittest tests.test_ide_smoke -v
"""
from __future__ import annotations

import os
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    HAS_QT = True
except Exception:  # pragma: no cover
    HAS_QT = False


def pump(app, seconds: float = 0.0, until=None, timeout: float = 60.0) -> bool:
    """处理事件循环：未指定 until 时等待 seconds 秒；指定 until 时等到条件为真或超时。"""
    deadline = time.time() + (timeout if until is not None else seconds)
    while True:
        app.processEvents()
        if until is not None and until():
            return True
        if time.time() >= deadline:
            return until is None
        time.sleep(0.01)


@unittest.skipUnless(HAS_QT, "PySide6 未安装")
class TestIdeSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ide import theme
        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(theme.QSS)

    def make_window(self):
        from ide.app import MainWindow
        win = MainWindow(os.path.join(ROOT, "examples", "hello.py"))
        win.show()
        pump(self.app, 0.2)
        return win

    def test_01_window_and_compile(self):
        win = self.make_window()
        try:
            self.assertEqual(len(win.tabs), 1)
            tab = win.current_tab()
            self.assertEqual(tab["name"], "hello.py")
            # 使用临时目录作为输出位置，避免污染 examples
            import tempfile
            tmp = tempfile.mkdtemp(prefix="py51_ide_")
            hex_path = os.path.join(tmp, "hello.hex")
            win.compile_only()
            ok = pump(self.app, until=lambda: win.build_worker is not None and not win.build_worker.isRunning(),
                      timeout=60)
            pump(self.app, 0.2)
            self.assertTrue(ok)
            shell = win.shell.toPlainText()
            self.assertIn("编译成功", shell)
            self.assertIn("Flash", shell)
            self.assertIsNotNone(win.last_build)
            self.assertGreater(win.last_build.code_size, 1000)
            # 状态栏与信息面板已更新
            self.assertIn("Flash", win.lbl_flash.text())
            self.assertIn("上次编译资源占用", win.info_text.toPlainText())
        finally:
            win.stop_all(silent=True)
            win.close()

    def test_02_simulate(self):
        win = self.make_window()
        try:
            win.run_sim()
            ok = pump(self.app, until=lambda: win.sim_worker is not None and not win.sim_worker.isRunning(),
                      timeout=90)
            pump(self.app, 0.2)
            self.assertTrue(ok)
            shell = win.shell.toPlainText()
            self.assertIn("Hello STC8051!", shell)
            self.assertIn("sum = 15", shell)
            self.assertIn("仿真结束", shell)
        finally:
            win.stop_all(silent=True)
            win.close()

    def test_03_compile_error_reported(self):
        win = self.make_window()
        try:
            ed = win.current_editor()
            ed.setPlainText("x = 1\nprint(undefined_var)\n")
            win.compile_only()
            pump(self.app, until=lambda: win.build_worker is not None and not win.build_worker.isRunning(), timeout=30)
            pump(self.app, 0.2)
            shell = win.shell.toPlainText()
            self.assertIn("编译失败", shell)
            self.assertEqual(win.problem_tree.topLevelItemCount(), 1)
            item = win.problem_tree.topLevelItem(0)
            self.assertIn("未定义", item.text(0))
            self.assertEqual(item.text(1), "2")
        finally:
            win.stop_all(silent=True)
            win.close()

    def test_04_shell_input_eval(self):
        win = self.make_window()
        try:
            win.shell_input.setText("2 + 3 * 4")
            win.on_shell_input()
            pump(self.app, until=lambda: win.sim_worker is not None and not win.sim_worker.isRunning(), timeout=30)
            pump(self.app, 0.2)
            self.assertIn("14", win.shell.toPlainText())
        finally:
            win.stop_all(silent=True)
            win.close()

    def test_05_chip_dialog(self):
        from ide.chipdialog import ChipDialog
        dlg = ChipDialog("STC8H8K64U")
        dlg.show()
        pump(self.app, 0.1)
        self.assertIsNotNone(dlg.selected)
        self.assertEqual(dlg.selected.name, "STC8H8K64U")
        # 搜索
        dlg.search.setText("STC89C52")
        pump(self.app, 0.1)
        names = [dlg.listw.item(i).text().strip() for i in range(dlg.listw.count())
                 if dlg.listw.item(i).data(Qt.ItemDataRole.UserRole) is not None]
        self.assertTrue(any("STC89C52RC" in n for n in names), names)
        # 选中 STC89C52RC 并确认
        for i in range(dlg.listw.count()):
            d = dlg.listw.item(i).data(Qt.ItemDataRole.UserRole)
            if d is not None and d.name == "STC89C52RC":
                dlg.listw.setCurrentRow(i)
                break
        pump(self.app, 0.1)
        dlg.accept()
        self.assertEqual(dlg.selected.name, "STC89C52RC")
        dlg.close()

        # 切换芯片后工具栏/状态栏/默认参数同步
        win = self.make_window()
        try:
            from py51.devices import get
            win._apply_device(get("STC89C52RC"))
            self.assertIn("STC89C52RC", win.chip_btn.text())
            self.assertEqual(win.clock_combo.currentText(), "11.0592")
            self.assertEqual(win.baud_combo.currentText(), "9600")
            win._apply_device(get("STC32G12K128"))
            self.assertFalse(win.run_btn.isEnabled())
            self.assertFalse(win.flash_btn.isEnabled())
        finally:
            win.close()
            win.settings.clear()   # 不污染用户保存的默认芯片设置

    def test_06_editor_features(self):
        from ide.editor import CodeEditor
        ed = CodeEditor("def f():\n    pass\n")
        ed.show()
        pump(self.app, 0.05)
        # 自动缩进：在冒号行末回车
        cursor = ed.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.setPosition(len("def f():"))
        ed.setTextCursor(cursor)
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        ed.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\n"))
        text = ed.toPlainText()
        self.assertIn("def f():\n    \n", text)
        # 切换注释
        ed.setPlainText("a = 1\nb = 2\n")
        ed.selectAll()
        ed.toggle_comment()
        self.assertEqual(ed.toPlainText(), "# a = 1\n# b = 2\n")
        ed.toggle_comment()
        self.assertEqual(ed.toPlainText(), "a = 1\nb = 2\n")
        ed.close()

    def test_07_selftest(self):
        from ide.selftest import format_report, run_selftest, write_report
        report = run_selftest()
        self.assertTrue(report["ok"], format_report(report))
        names = [c["name"] for c in report["checks"]]
        self.assertIn("Qt 图形界面库", names)
        self.assertIn("串口库 (pyserial)", names)
        self.assertIn("编译器直出 HEX", names)
        self.assertIn("内置 8051 仿真", names)
        self.assertIn("内置常用库", names)
        self.assertIn("内网 Web 服务", names)
        self.assertEqual(len(report["checks"]), 9)
        import tempfile
        path = os.path.join(tempfile.mkdtemp(prefix="py51_selftest_"), "report.json")
        self.assertEqual(write_report(report, path), path)
        self.assertIn("结论：9/9 项通过", format_report(report))
        with open(path, encoding="utf-8") as fh:
            import json
            self.assertTrue(json.load(fh)["ok"])
        # 帮助菜单中应有“运行环境自检…”入口
        win = self.make_window()
        try:
            texts = []
            for act in win.menuBar().actions():
                menu = act.menu()
                if menu:
                    texts += [a.text() for a in menu.actions()]
            self.assertIn("运行环境自检…", texts)
        finally:
            win.settings.clear()
            win.close()

    def test_08_splash_and_progress(self):
        from ide.splash import Splash
        sp = Splash("test")
        sp.show()
        pump(self.app, 0.05)
        sp.set_progress(40, "正在加载芯片型号库…")
        pump(self.app, 0.05)
        pix = sp.grab()
        self.assertFalse(pix.isNull())
        self.assertEqual((pix.width(), pix.height()), (500, 290))
        sp.close()
        # MainWindow 应按阶段回调进度（数值单调递增）
        from ide.app import MainWindow
        stages = []
        win = MainWindow(os.path.join(ROOT, "examples", "hello.py"), progress=lambda msg, pct: stages.append((pct, msg)))
        try:
            self.assertGreaterEqual(len(stages), 5)
            pcts = [p for p, _ in stages]
            self.assertEqual(pcts, sorted(pcts))
            self.assertGreaterEqual(pcts[-1], 90)
            self.assertEqual(len(win.tabs), 1)
        finally:
            win.settings.clear()
            win.close()

    def test_09_screenshot(self):
        win = self.make_window()
        try:
            win.resize(1360, 860)
            pump(self.app, 0.3)
            win.compile_only()
            pump(self.app, until=lambda: win.build_worker is not None and not win.build_worker.isRunning(), timeout=60)
            pump(self.app, 0.3)
            # 写到临时目录，避免离屏模式下用“方框字体”的截图覆盖 docs 下的正式截图
            import tempfile
            out_dir = tempfile.mkdtemp(prefix="py51_shot_")
            path = os.path.join(out_dir, "screenshot_main.png")
            pix = win.grab()
            self.assertFalse(pix.isNull())
            self.assertTrue(pix.save(path))
            self.assertGreater(os.path.getsize(path), 5000)
        finally:
            win.stop_all(silent=True)
            win.close()

    def test_10_theme_and_view(self):
        from ide import theme
        win = self.make_window()
        try:
            for name in ("浅色", "高对比", "深色"):
                win.set_theme(name)
                self.assertEqual(win.theme_name, name)
                self.assertTrue(win.theme_actions[name].isChecked())
                self.assertGreater(len(self.app.styleSheet()), 1000)
            before = win.main_split.widget(0).isVisible()
            win.toggle_sidebar()
            self.assertNotEqual(win.main_split.widget(0).isVisible(), before)
            win.toggle_sidebar()
            self.assertEqual(win.main_split.widget(0).isVisible(), before)
            win.show_bottom(win.mon_tab_index, "serial")
            self.assertTrue(win.bottom.isVisible())
            self.assertEqual(win.bottom.currentIndex(), win.mon_tab_index)
            win.set_theme("深色")
        finally:
            win.settings.clear()
            win.close()


    def test_11_library_browser(self):
        win = self.make_window()
        try:
            win.show_side(1)
            self.assertEqual(win.side_tabs.currentIndex(), 1)
            self.assertGreaterEqual(len(win._lib_items), 50)
            self.assertIn("ssd1306", win._lib_by_name)
            # 搜索过滤
            win.lib_search.setText("ssd1306")
            pump(self.app, 0.05)
            visible = []
            for i in range(win.lib_tree.topLevelItemCount()):
                root = win.lib_tree.topLevelItem(i)
                if root.isHidden():
                    continue
                for j in range(root.childCount()):
                    ch = root.child(j)
                    if not ch.isHidden():
                        visible.append(ch.data(0, Qt.ItemDataRole.UserRole))
            self.assertEqual(visible, ["ssd1306"])
            # 选中后显示详情与示例
            for i in range(win.lib_tree.topLevelItemCount()):
                root = win.lib_tree.topLevelItem(i)
                for j in range(root.childCount()):
                    ch = root.child(j)
                    if ch.data(0, Qt.ItemDataRole.UserRole) == "ssd1306":
                        win.lib_tree.setCurrentItem(ch)
            pump(self.app, 0.05)
            self.assertIn("ssd1306", win.lib_title.text())
            self.assertIn("ssd1306.init", win.lib_example.toPlainText())
            self.assertIn("text", win.lib_exports.text())
            # 新建示例并编译
            win.lib_search.setText("")
            win.new_library_example()
            pump(self.app, 0.1)
            tab = win.current_tab()
            self.assertIn("ssd1306", tab["name"])
            self.assertIn("ssd1306.show()", tab["editor"].toPlainText())
            win.compile_only()
            ok = pump(self.app, until=lambda: win.build_worker is not None and not win.build_worker.isRunning(),
                      timeout=60)
            pump(self.app, 0.2)
            self.assertTrue(ok)
            self.assertIn("编译成功", win.shell.toPlainText())
        finally:
            win.stop_all(silent=True)
            win.settings.clear()
            win.close()

    def test_12_welcome_and_empty_state(self):
        win = self.make_window()
        try:
            self.assertEqual(len(win.tabs), 1)
            self.assertIs(win.editor_stack.currentWidget(), win.tabwidget)
            win.close_tab(0)
            pump(self.app, 0.1)
            self.assertEqual(len(win.tabs), 0)
            self.assertIs(win.editor_stack.currentWidget(), win.welcome)
            win.open_welcome_example()
            pump(self.app, 0.1)
            self.assertEqual(len(win.tabs), 1)
            self.assertIs(win.editor_stack.currentWidget(), win.tabwidget)
        finally:
            win.settings.clear()
            win.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
