"""py51 Studio —— MicroPython 风格 8051 (STC) 开发环境（PySide6）。"""
from __future__ import annotations

import html
import os
import re
import sys
import time
from typing import Dict, List, Optional

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QKeySequence, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSizePolicy, QSplitter, QStackedWidget, QStatusBar, QTabWidget,
                               QTextEdit, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from py51 import __version__
from py51.devices import DEFAULT_DEVICE, Device, all_devices, find as find_device, get as get_device

from . import paths, theme
from .chipdialog import ChipDialog
from .editor import CodeEditor

# 注意：pipeline / compiler / isp / workers 等较重的模块全部延迟到真正用到时再导入，
# 避免拖慢启动（它们会在首次编译/仿真/烧录时才加载）。
APP_DIR = paths.bundle_dir()
EXAMPLES_DIR = paths.examples_dir()


def default_baud(device: Device) -> int:
    """1T 芯片默认 115200，STC89/90（12T）默认 9600。"""
    return 9600 if device.mhz_12t else 115200

SYNTAX_HELP = """<h3 style="color:#4c9aff">py51 语法速查（MicroPython 风格子集）</h3>
<p><b>变量与类型</b>：运行时值为 16 位有符号整数（-32768 ~ 32767）与 bool；支持元组、列表、字典、字符串作为<b>编译期常量</b>（见下）；不支持 float / class / 递归。</p>
<p><b>运算符</b>：<code>+ - * // % &amp; | ^ &lt;&lt; &gt;&gt; ~</code>、比较、<code>and or not</code>；
<code>//</code> 与 <code>%</code> 与 Python 一致向下取整；不支持 <code>/</code> 与 <code>**</code>。</p>
<p><b>编译期常量</b>：只赋值一次的常量变量（如 <code>T = (1, 2, 3)</code>、<code>D = {"a": 1}</code>、<code>S = "abc"</code>）与常量表达式
由编译器在编译阶段算好，<b>不占用 XRAM</b>；支持下标 / 切片、<code>+ *</code>、<code>in / not in</code>、<code>len()</code>、
解包 <code>a, b = T</code>、f-string（如 <code>f"x={X:04X}"</code>）以及 <code>for x in T</code> 展开。
参数全为常量的纯函数也会在编译期直接求值，不再生成函数代码。这些常量不能在运行时修改（如 <code>T[0] = 5</code>、<code>L.append()</code>）。</p>
<p><b>语句</b>：<code>if / elif / else</code>、<code>while</code>、<code>for i in range(...)</code> 或 <code>for x in 常量序列</code>、<code>break / continue</code>、
<code>def</code>（不支持默认参数与递归）、<code>return</code>、<code>pass</code>。</p>
<p><b>输出</b>：<code>print(1, 2, "text")</code> 经 UART0 输出，支持 <code>sep=</code> / <code>end=</code> 常量字符串。</p>
<p><b>延时</b>：<code>time.sleep_ms(n)</code>、<code>time.sleep_us(n)</code>（近似，软件循环）。</p>
<p><b>引脚</b>：引脚号 = 端口 × 8 + 位。即 0~7 → P0.0~P0.7，8~15 → P1.0~P1.7，16~23 → P2，24~31 → P3，
32~39 → P4 …（STC15/8 支持 P4~P7）。<br>
<code>led = Pin(13, Pin.OUT)</code>；<code>led.value(1)</code> / <code>led.value()</code> / <code>led.on()</code> / <code>led.off()</code> / <code>led.toggle()</code>；
输入：<code>Pin(32, Pin.IN).value()</code>。构造 Pin 时引脚会被置高（准双向口要求）。</p>
<p><b>串口</b>：<code>u = UART(0, 115200)</code>；<code>u.write(65)</code> 发送一个字节，<code>u.read()</code> 阻塞读取一个字节。
波特率以工具栏“波特率”设置为准。</p>
<p><b>入口</b>：<code>if __name__ == "__main__":</code> 会被直接展开执行（模块顶层代码总是按顺序执行）。</p>
<p><b>内置库</b>：<code>import 库名</code> 或 <code>from 库名 import 函数</code> 即可直接调用，无需安装或拷贝文件；
左侧「内置库」面板可浏览全部库的说明与示例。例如：<br>
<code>import ssd1306</code> → <code>ssd1306.init(12, 14)</code> → <code>ssd1306.text(0, 0, "Hello")</code> → <code>ssd1306.show()</code><br>
<code>from math import gcd, map_range</code>、<code>from crc import crc16</code>、<code>import ds18b20</code>、<code>import lcd1602</code> 等均可直接使用。
库源码会按需内联进程序，只有实际调用的函数才会生成代码；纯函数在参数为常量时仍会在编译期求值。</p>
<p><b>资源</b>：内置运行时约占 1.8KB Flash；变量与表达式栈放在 XRAM，每个变量 2 字节；编译期常量不占 XRAM，编译器会自动消去未使用的纯函数，并在编译时校验是否超出所选芯片容量。</p>
"""


def _esc(text: str) -> str:
    t = html.escape(text)
    t = t.replace("\n", "<br>")
    return re.sub(r" {2,}", lambda m: "&nbsp;" * len(m.group(0)), t)


def fmt_mhz(v: float) -> str:
    return ("%g" % v)


class MainWindow(QMainWindow):
    def __init__(self, initial_file: Optional[str] = None, progress=None):
        super().__init__()
        self.setWindowTitle("py51 Studio")
        self.resize(1320, 840)
        self.setMinimumSize(980, 620)
        self._progress = progress or (lambda msg, pct: None)
        icon_file = paths.resource_path("assets", "py51.ico")
        if os.path.isfile(icon_file):
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(icon_file))

        self.settings = QSettings("py51", "Py51Studio")
        self.theme_name = str(self.settings.value("theme", "深色"))
        self.device: Device = get_device(DEFAULT_DEVICE)
        self.clock_mhz: float = self.device.clock_mhz
        self.baud: int = default_baud(self.device)
        self.workspace: Optional[str] = None
        self.tabs: List[Dict] = []
        self.untitled_seq = 0
        self.last_build = None
        self.last_error: Optional[Dict] = None

        self.build_worker: Optional[BuildWorker] = None
        self.sim_worker: Optional[SimWorker] = None
        self.flash_worker: Optional[FlashWorker] = None
        self.monitor: Optional[SerialMonitor] = None

        self._progress("正在创建编辑器与面板…", 58)
        self._build_ui()
        self._progress("正在初始化菜单与工具栏…", 72)
        self._build_menu()
        self._build_toolbar()
        self._build_statusbar()
        self._progress("正在恢复上次设置…", 80)
        self._restore_settings()
        self.set_theme(self.theme_name, persist=False)
        self._apply_device(self.device, keep_clock=True)
        self._progress("正在加载示例与文件列表…", 88)
        self.refresh_tree()
        self.refresh_ports()

        self._progress("正在打开文件…", 93)
        if initial_file and os.path.isfile(initial_file):
            self.open_file(os.path.abspath(initial_file))
        else:
            demo = os.path.join(EXAMPLES_DIR, "hello.py")
            if os.path.isfile(demo):
                self.open_file(demo)
            else:
                self.new_file()
        self.shell_log("py51 Studio %s · 已加载 %d 个 STC 型号。" % (__version__, len(all_devices())), theme.TEXT_MUTED)
        self.shell_log("选择芯片后，F5 运行仿真 / F6 生成 HEX / F7 串口烧录。", theme.TEXT_MUTED)

    # ==================================================================
    # 界面构建
    # ==================================================================
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # ---------- 活动栏 ----------
        activity_bar = QWidget()
        activity_bar.setObjectName("activityBar")
        activity_bar.setFixedWidth(44)
        av = QVBoxLayout(activity_bar)
        av.setContentsMargins(0, 4, 0, 0)
        av.setSpacing(0)
        self.act_buttons: Dict[str, QToolButton] = {}
        self.bottom_acts: Dict[int, QToolButton] = {}

        def activity(key: str, text: str, tip: str, slot) -> QToolButton:
            b = QToolButton()
            b.setObjectName("activityBtn")
            b.setText(text)
            b.setToolTip(tip)
            b.setCheckable(True)
            b.clicked.connect(slot)
            av.addWidget(b)
            self.act_buttons[key] = b
            return b

        activity("explorer", "▤", "资源管理器 (Ctrl+Shift+E)", lambda: self.show_side(0)).setChecked(True)
        activity("library", "▦", "内置库 (Ctrl+Shift+L)", lambda: self.show_side(1))
        body.addWidget(activity_bar)

        self.main_split = QSplitter(Qt.Orientation.Horizontal)
        body.addWidget(self.main_split, 1)
        root.addLayout(body, 1)

        # ---------- 左侧：资源管理器 / 内置库 ----------
        left = QWidget()
        left.setObjectName("sidePanel")
        left.setMinimumWidth(216)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)

        self.side_tabs = QTabWidget()
        self.side_tabs.setObjectName("sideTabs")
        self.side_tabs.setDocumentMode(True)
        self.side_tabs.currentChanged.connect(lambda _i: self._sync_activity_checks())
        lv.addWidget(self.side_tabs, 1)

        # --- 资源管理器页 ---
        explorer_page = QWidget()
        ev = QVBoxLayout(explorer_page)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(0)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setAnimated(True)
        self.tree.itemDoubleClicked.connect(self.on_tree_double_click)
        ev.addWidget(self.tree, 1)
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(8, 8, 8, 8)
        btn_row.setSpacing(6)
        b_open_dir = QPushButton("打开文件夹")
        b_open_dir.clicked.connect(self.choose_workspace)
        b_refresh = QPushButton("刷新")
        b_refresh.setFixedWidth(56)
        b_refresh.clicked.connect(self.refresh_tree)
        btn_row.addWidget(b_open_dir, 1)
        btn_row.addWidget(b_refresh)
        ev.addLayout(btn_row)
        self.side_tabs.addTab(explorer_page, "文件")

        # --- 内置库页 ---
        lib_page = QWidget()
        lb = QVBoxLayout(lib_page)
        lb.setContentsMargins(6, 6, 6, 6)
        lb.setSpacing(6)
        self.lib_search = QLineEdit()
        self.lib_search.setPlaceholderText("搜索内置库（名称 / 功能）")
        self.lib_search.setClearButtonEnabled(True)
        self.lib_search.textChanged.connect(self.filter_libraries)
        lb.addWidget(self.lib_search)
        self.lib_tree = QTreeWidget()
        self.lib_tree.setObjectName("libTree")
        self.lib_tree.setHeaderHidden(True)
        self.lib_tree.setIndentation(12)
        self.lib_tree.setAnimated(True)
        self.lib_tree.currentItemChanged.connect(self.on_library_selected)
        self.lib_tree.itemDoubleClicked.connect(self.on_library_double_click)
        lb.addWidget(self.lib_tree, 2)
        detail_box = QWidget()
        detail_box.setObjectName("libDetail")
        dv = QVBoxLayout(detail_box)
        dv.setContentsMargins(8, 8, 8, 8)
        dv.setSpacing(5)
        self.lib_title = QLabel("选择一个内置库查看说明")
        self.lib_title.setObjectName("libTitle")
        self.lib_title.setWordWrap(True)
        dv.addWidget(self.lib_title)
        self.lib_summary = QLabel("")
        self.lib_summary.setObjectName("mutedLabel")
        self.lib_summary.setWordWrap(True)
        dv.addWidget(self.lib_summary)
        self.lib_exports = QLabel("")
        self.lib_exports.setObjectName("libExports")
        self.lib_exports.setWordWrap(True)
        dv.addWidget(self.lib_exports)
        self.lib_example = QPlainTextEdit()
        self.lib_example.setObjectName("libExample")
        self.lib_example.setReadOnly(True)
        self.lib_example.setFont(QFont("Consolas", 9))
        self.lib_example.setFixedHeight(132)
        dv.addWidget(self.lib_example)
        lib_btns = QHBoxLayout()
        lib_btns.setSpacing(4)
        b_new = QPushButton("新建示例")
        b_new.setToolTip("用该库的示例代码新建一个未命名文件")
        b_new.clicked.connect(self.new_library_example)
        b_ins = QPushButton("插入")
        b_ins.setToolTip("把示例代码插入当前编辑器光标处")
        b_ins.clicked.connect(self.insert_library_example)
        b_copy = QPushButton("复制")
        b_copy.setToolTip("复制示例代码到剪贴板")
        b_copy.clicked.connect(self.copy_library_example)
        lib_btns.addWidget(b_new, 1)
        lib_btns.addWidget(b_ins)
        lib_btns.addWidget(b_copy)
        dv.addLayout(lib_btns)
        lb.addWidget(detail_box, 1)
        self.side_tabs.addTab(lib_page, "内置库")
        self._lib_items: List[Dict] = []
        self._lib_by_name: Dict[str, Dict] = {}
        self._lib_cache: Dict[str, Dict] = {}
        self._current_library: Optional[str] = None
        self.refresh_libraries()
        self.main_split.addWidget(left)

        # ---------- 右侧：编辑器 + 底部面板 ----------
        right_split = QSplitter(Qt.Orientation.Vertical)
        self.right_split = right_split
        self.main_split.addWidget(right_split)

        self.editor_stack = QStackedWidget()
        self.welcome = self._build_welcome()
        self.editor_stack.addWidget(self.welcome)
        self.tabwidget = QTabWidget()
        self.tabwidget.setTabsClosable(True)
        self.tabwidget.setMovable(True)
        self.tabwidget.setDocumentMode(True)
        self.tabwidget.tabCloseRequested.connect(self.close_tab)
        self.tabwidget.currentChanged.connect(self.on_tab_changed)
        self.editor_stack.addWidget(self.tabwidget)
        right_split.addWidget(self.editor_stack)

        self.bottom = QTabWidget()
        self.bottom.setDocumentMode(True)
        right_split.addWidget(self.bottom)

        # --- Shell ---
        shell_w = QWidget()
        sv = QVBoxLayout(shell_w)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(0)
        self.shell = QTextEdit()
        self.shell.setReadOnly(True)
        self.shell.setObjectName("shellOut")
        self.shell.setFont(QFont("Consolas", 10))
        sv.addWidget(self.shell, 1)
        in_row = QHBoxLayout()
        in_row.setContentsMargins(8, 6, 8, 8)
        in_row.setSpacing(6)
        prompt = QLabel(">>>")
        prompt.setObjectName("shellPrompt")
        self.shell_input = QLineEdit()
        self.shell_input.setPlaceholderText("输入一行 Python 在模拟器中运行（表达式会自动 print），回车执行；↑↓ 可翻历史")
        self.shell_input.setFont(QFont("Consolas", 10))
        self.shell_input.returnPressed.connect(self.on_shell_input)
        self.shell_input.installEventFilter(self)
        self.shell_history: List[str] = []
        self.shell_hist_idx = 0
        btn_clear = QPushButton("清空")
        btn_clear.clicked.connect(lambda: self.shell.clear())
        in_row.addWidget(prompt)
        in_row.addWidget(self.shell_input, 1)
        in_row.addWidget(btn_clear)
        sv.addLayout(in_row)
        self.shell_tab_index = self.bottom.addTab(shell_w, "输出")

        # --- 问题 ---
        prob_w = QWidget()
        pv = QVBoxLayout(prob_w)
        pv.setContentsMargins(4, 4, 4, 4)
        self.problem_tree = QTreeWidget()
        self.problem_tree.setColumnCount(3)
        self.problem_tree.setHeaderLabels(["说明", "行", "列"])
        self.problem_tree.setRootIsDecorated(False)
        self.problem_tree.setColumnWidth(0, 620)
        self.problem_tree.setColumnWidth(1, 60)
        self.problem_tree.setColumnWidth(2, 50)
        self.problem_tree.itemDoubleClicked.connect(self.on_problem_double_click)
        pv.addWidget(self.problem_tree)
        self.problem_tab_index = self.bottom.addTab(prob_w, "问题")

        # --- 串口监视器 ---
        mon_w = QWidget()
        mv = QVBoxLayout(mon_w)
        mv.setContentsMargins(8, 6, 8, 8)
        mv.setSpacing(6)
        mrow = QHBoxLayout()
        mrow.setSpacing(8)
        self.mon_toggle = QPushButton("打开串口")
        self.mon_toggle.setCheckable(True)
        self.mon_toggle.clicked.connect(self.toggle_monitor)
        self.mon_info = QLabel("未打开")
        self.mon_info.setObjectName("mutedLabel")
        self.mon_hex = QCheckBox("HEX 显示")
        self.mon_autoscroll = QCheckBox("自动滚动")
        self.mon_autoscroll.setChecked(True)
        btn_mon_clear = QPushButton("清空")
        btn_mon_clear.clicked.connect(lambda: self.mon_text.clear())
        mrow.addWidget(self.mon_toggle)
        mrow.addWidget(self.mon_info, 1)
        mrow.addWidget(self.mon_hex)
        mrow.addWidget(self.mon_autoscroll)
        mrow.addWidget(btn_mon_clear)
        mv.addLayout(mrow)
        self.mon_text = QPlainTextEdit()
        self.mon_text.setObjectName("serialText")
        self.mon_text.setReadOnly(True)
        self.mon_text.setFont(QFont("Consolas", 10))
        mv.addWidget(self.mon_text, 1)
        send_row = QHBoxLayout()
        send_row.setSpacing(6)
        self.mon_send_edit = QLineEdit()
        self.mon_send_edit.setPlaceholderText("输入要发送的文本，回车发送")
        self.mon_send_edit.setFont(QFont("Consolas", 10))
        self.mon_send_edit.returnPressed.connect(self.monitor_send)
        self.mon_newline = QCheckBox("追加换行")
        self.mon_newline.setChecked(True)
        btn_send = QPushButton("发送")
        btn_send.setObjectName("primary")
        btn_send.clicked.connect(self.monitor_send)
        send_row.addWidget(self.mon_send_edit, 1)
        send_row.addWidget(self.mon_newline)
        send_row.addWidget(btn_send)
        mv.addLayout(send_row)
        self.mon_tab_index = self.bottom.addTab(mon_w, "串口监视器")

        # --- 芯片信息 ---
        info_w = QWidget()
        iv = QVBoxLayout(info_w)
        iv.setContentsMargins(8, 8, 8, 8)
        self.info_text = QTextEdit()
        self.info_text.setObjectName("infoText")
        self.info_text.setReadOnly(True)
        iv.addWidget(self.info_text)
        self.info_tab_index = self.bottom.addTab(info_w, "芯片信息")

        for idx, key, glyph, tip in (
            (self.shell_tab_index, "output", "▷", "输出面板 (Ctrl+J)"),
            (self.problem_tab_index, "problems", "◇", "问题"),
            (self.mon_tab_index, "serial", "⇄", "串口监视器"),
            (self.info_tab_index, "device", "ⓘ", "芯片信息"),
        ):
            btn = activity(key, glyph, tip, lambda _checked=False, i=idx, k=key: self.show_bottom(i, k))
            self.bottom_acts[idx] = btn
        av.addStretch(1)
        activity("theme", "◐", "切换主题", self.cycle_theme)

        right_split.setStretchFactor(0, 5)
        right_split.setStretchFactor(1, 2)
        right_split.setSizes([560, 240])
        self.main_split.setStretchFactor(0, 0)
        self.main_split.setStretchFactor(1, 1)
        self.main_split.setSizes([250, 1070])

    def _build_welcome(self) -> QWidget:
        """无打开文件时显示的欢迎页。"""
        page = QWidget()
        page.setObjectName("welcomePage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(48, 40, 48, 40)
        outer.setSpacing(0)
        outer.addStretch(1)

        title = QLabel("py51 Studio")
        title.setObjectName("welcomeTitle")
        outer.addWidget(title)
        sub = QLabel("把 MicroPython 风格的 Python 编译为 STC 8051 单片机的 Intel HEX")
        sub.setObjectName("welcomeSub")
        outer.addWidget(sub)
        outer.addSpacing(24)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        for text, tip, slot, primary in (
            ("新建文件", "新建一个空白 Python 文件 (Ctrl+N)", self.new_file, True),
            ("打开文件…", "打开本地 .py 文件 (Ctrl+O)", self.open_file_dialog, False),
            ("打开示例", "打开内置示例程序", self.open_welcome_example, False),
            ("浏览内置库", "在左侧查看全部内置库与示例", lambda: self.show_side(1), False),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            if primary:
                b.setObjectName("primary")
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        btn_row.addStretch(1)
        outer.addLayout(btn_row)
        outer.addSpacing(28)

        from py51 import libraries as _libs
        lib_count = len(_libs.library_names())
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for head, body in (
            ("内置 %d 个常用库" % lib_count,
             "ssd1306、lcd1602、i2c、dht11、ds18b20、pid、crc 等\nimport 即可直接调用，无需安装"),
            ("内置 8051 模拟器",
             "F5 一键运行并查看串口输出\n无需连接硬件即可验证逻辑"),
            ("直出 Intel HEX",
             "F6 编译生成 HEX，F7 串口 ISP 烧录\n支持 150+ 款 STC 芯片型号"),
        ):
            card = QWidget()
            card.setObjectName("welcomeCard")
            cv = QVBoxLayout(card)
            cv.setContentsMargins(16, 14, 16, 14)
            cv.setSpacing(6)
            hl = QLabel(head)
            hl.setObjectName("cardTitle")
            cv.addWidget(hl)
            bl = QLabel(body)
            bl.setObjectName("cardBody")
            bl.setWordWrap(True)
            cv.addWidget(bl)
            cards.addWidget(card, 1)
        outer.addLayout(cards)
        outer.addStretch(2)
        return page

    def _sync_editor_area(self) -> None:
        if len(self.tabs) == 0:
            self.editor_stack.setCurrentWidget(self.welcome)
        else:
            self.editor_stack.setCurrentWidget(self.tabwidget)

    def open_welcome_example(self) -> None:
        demo = os.path.join(EXAMPLES_DIR, "hello.py")
        if os.path.isfile(demo):
            self.open_file(demo)
        else:
            self.new_file()

    # ==================================================================
    # 内置库浏览
    # ==================================================================
    def refresh_libraries(self) -> None:
        from py51 import libraries as libs
        self._lib_items = libs.list_libraries()
        self._lib_by_name = {x["name"]: x for x in self._lib_items}
        self.lib_tree.blockSignals(True)
        self.lib_tree.clear()
        cats: Dict[str, QTreeWidgetItem] = {}
        for item in self._lib_items:
            cat = item["category"]
            if cat not in cats:
                root = QTreeWidgetItem([cat])
                f = root.font(0)
                f.setBold(True)
                root.setFont(0, f)
                root.setFlags(root.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                self.lib_tree.addTopLevelItem(root)
                cats[cat] = root
            it = QTreeWidgetItem(["%s  ·  %s" % (item["name"], item["title"])])
            it.setData(0, Qt.ItemDataRole.UserRole, item["name"])
            it.setToolTip(0, item["summary"])
            cats[cat].addChild(it)
        for root in cats.values():
            root.setExpanded(True)
        self.lib_tree.blockSignals(False)
        self.filter_libraries(self.lib_search.text())

    def filter_libraries(self, text: str) -> None:
        q = (text or "").strip().lower()
        for i in range(self.lib_tree.topLevelItemCount()):
            root = self.lib_tree.topLevelItem(i)
            shown = 0
            for j in range(root.childCount()):
                child = root.child(j)
                name = child.data(0, Qt.ItemDataRole.UserRole) or ""
                meta = self._lib_by_name.get(name, {})
                hay = " ".join((name, meta.get("title", ""), meta.get("summary", ""), root.text(0))).lower()
                visible = (not q) or (q in hay)
                child.setHidden(not visible)
                if visible:
                    shown += 1
            root.setHidden(shown == 0)
            if q and shown:
                root.setExpanded(True)

    def _library_info(self, name: str) -> Dict:
        if name in self._lib_cache:
            return self._lib_cache[name]
        from py51 import libraries as libs
        src = libs.get_source(name)
        funcs: List[str] = []
        vars_: List[str] = []
        try:
            import ast
            tree = ast.parse(src)
            for n in tree.body:
                if isinstance(n, ast.FunctionDef) and not n.name.startswith("_"):
                    funcs.append(n.name)
                elif isinstance(n, ast.Assign):
                    for t in n.targets:
                        if isinstance(t, ast.Name) and not t.id.startswith("_"):
                            vars_.append(t.id)
        except SyntaxError:
            pass
        info = {"source": src, "funcs": funcs, "vars": vars_}
        self._lib_cache[name] = info
        return info

    def on_library_selected(self, current: Optional[QTreeWidgetItem], _previous=None) -> None:
        if current is None:
            return
        name = current.data(0, Qt.ItemDataRole.UserRole)
        if not name or name not in self._lib_by_name:
            return
        meta = self._lib_by_name[name]
        self._current_library = name
        info = self._library_info(name)
        self.lib_title.setText("%s · %s" % (name, meta["title"]))
        self.lib_summary.setText(meta["summary"])
        parts = []
        if info["funcs"]:
            parts.append("函数：" + ", ".join(info["funcs"]))
        if info["vars"]:
            parts.append("变量：" + ", ".join(info["vars"]))
        self.lib_exports.setText("\n".join(parts))
        self.lib_example.setPlainText(meta["example"])

    def on_library_double_click(self, item: QTreeWidgetItem, _col: int) -> None:
        name = item.data(0, Qt.ItemDataRole.UserRole)
        if name and name in self._lib_by_name:
            self.open_library_example(name)

    def open_library_example(self, name: str) -> None:
        meta = self._lib_by_name.get(name)
        if meta is None:
            return
        self.untitled_seq += 1
        self._add_tab("%s_示例.py" % name, meta["example"] + "\n", None)
        self._set_state("已载入内置库 %s 的示例代码" % name)

    def new_library_example(self) -> None:
        if self._current_library:
            self.open_library_example(self._current_library)
        else:
            self._set_state("请先在列表中选择一个内置库", theme.YELLOW)

    def insert_library_example(self) -> None:
        name = self._current_library
        if not name:
            self._set_state("请先在列表中选择一个内置库", theme.YELLOW)
            return
        ed = self.current_editor()
        if ed is None:
            self.open_library_example(name)
            return
        ed.insertPlainText(self._lib_by_name[name]["example"] + "\n")
        ed.setFocus()

    def copy_library_example(self) -> None:
        name = self._current_library
        if not name:
            self._set_state("请先在列表中选择一个内置库", theme.YELLOW)
            return
        QApplication.clipboard().setText(self._lib_by_name[name]["example"])
        self._set_state("已复制 %s 示例代码" % name)

    def _build_menu(self) -> None:
        mb = self.menuBar()
        m_file = mb.addMenu("文件")
        self._act(m_file, "新建", "Ctrl+N", self.new_file)
        self._act(m_file, "打开文件…", "Ctrl+O", self.open_file_dialog)
        self._act(m_file, "打开文件夹…", None, self.choose_workspace)
        m_file.addSeparator()
        self._act(m_file, "保存", "Ctrl+S", self.save_file)
        self._act(m_file, "另存为…", "Ctrl+Shift+S", self.save_file_as)
        m_file.addSeparator()
        self._act(m_file, "关闭当前标签", "Ctrl+W", lambda: self.close_tab(self.tabwidget.currentIndex()))
        self._act(m_file, "退出", "Alt+F4", self.close)

        m_edit = mb.addMenu("编辑")
        self._act(m_edit, "撤销", "Ctrl+Z", lambda: self._ed_call("undo"))
        self._act(m_edit, "重做", "Ctrl+Y", lambda: self._ed_call("redo"))
        m_edit.addSeparator()
        self._act(m_edit, "剪切", "Ctrl+X", lambda: self._ed_call("cut"))
        self._act(m_edit, "复制", "Ctrl+C", lambda: self._ed_call("copy"))
        self._act(m_edit, "粘贴", "Ctrl+V", lambda: self._ed_call("paste"))
        self._act(m_edit, "全选", "Ctrl+A", lambda: self._ed_call("selectAll"))
        m_edit.addSeparator()
        self._act(m_edit, "切换注释", "Ctrl+/", lambda: self.current_editor() and self.current_editor().toggle_comment())
        self._act(m_edit, "跳转到行…", "Ctrl+G", self.goto_line_dialog)

        m_view = mb.addMenu("视图")
        self._act(m_view, "资源管理器", "Ctrl+Shift+E", self.toggle_sidebar)
        self._act(m_view, "内置库", "Ctrl+Shift+L", lambda: self.show_side(1))
        self._act(m_view, "底部面板", "Ctrl+J", self.toggle_panel)
        m_view.addSeparator()
        m_theme = m_view.addMenu("主题")
        group = QActionGroup(self)
        group.setExclusive(True)
        self.theme_actions: Dict[str, QAction] = {}
        for name in theme.THEME_ORDER:
            act = QAction(name, self)
            act.setCheckable(True)
            act.triggered.connect(lambda _checked=False, n=name: self.set_theme(n))
            group.addAction(act)
            m_theme.addAction(act)
            self.theme_actions[name] = act

        m_run = mb.addMenu("运行")
        self._act(m_run, "运行（内置仿真）", "F5", self.run_sim)
        self._act(m_run, "编译生成 HEX", "F6", self.compile_only)
        self._act(m_run, "编译并烧录", "F7", self.flash)
        m_run.addSeparator()
        self._act(m_run, "停止", "Shift+F5", self.stop_all)

        m_tool = mb.addMenu("工具")
        self._act(m_tool, "选择芯片型号…", "Ctrl+Shift+C", self.choose_chip)
        self._act(m_tool, "内置库", None, lambda: self.show_side(1))
        self._act(m_tool, "串口监视器", None, lambda: self.show_bottom(self.mon_tab_index, "serial"))
        self._act(m_tool, "刷新串口列表", None, self.refresh_ports)
        m_tool.addSeparator()
        self._act(m_tool, "语法速查", "F1", self.show_syntax_help)

        m_help = mb.addMenu("帮助")
        self._act(m_help, "语法速查", None, self.show_syntax_help)
        self._act(m_help, "运行环境自检…", None, self.run_self_check)
        self._act(m_help, "关于 py51 Studio", None, self.show_about)

    def _act(self, menu: QMenu, text: str, shortcut: Optional[str], slot) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _build_toolbar(self) -> None:
        tb = QToolBar("主工具栏")
        tb.setMovable(False)
        tb.setIconSize(QSize(16, 16))
        self.addToolBar(tb)
        self.toolbar = tb

        def btn(text: str, tip: str, slot) -> QToolButton:
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            tb.addWidget(b)
            return b

        btn("新建", "新建文件 (Ctrl+N)", self.new_file)
        btn("打开", "打开文件 (Ctrl+O)", self.open_file_dialog)
        btn("保存", "保存文件 (Ctrl+S)", self.save_file)
        btn("内置库", "浏览内置库与示例 (Ctrl+Shift+L)", lambda: self.show_side(1))
        tb.addSeparator()

        self.chip_btn = QToolButton()
        self.chip_btn.setObjectName("chipButton")
        self.chip_btn.setToolTip("点击选择 STC 单片机型号（支持搜索）")
        self.chip_btn.clicked.connect(self.choose_chip)
        tb.addWidget(self.chip_btn)

        tb.addWidget(QLabel("时钟"))
        self.clock_combo = QComboBox()
        self.clock_combo.setEditable(True)
        self.clock_combo.addItems(["11.0592", "12", "22.1184", "24", "27", "30", "33.1776", "35", "36", "40"])
        self.clock_combo.setFixedWidth(84)
        self.clock_combo.setToolTip("IRC 时钟频率（MHz），用于计算串口波特率与延时")
        self.clock_combo.currentTextChanged.connect(self.on_clock_changed)
        tb.addWidget(self.clock_combo)
        tb.addWidget(QLabel("MHz"))

        tb.addWidget(QLabel("波特率"))
        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.addItems(["9600", "19200", "28800", "38400", "57600", "115200", "230400"])
        self.baud_combo.setFixedWidth(88)
        self.baud_combo.setToolTip("UART0 波特率（用于 print 与 ISP 烧录）")
        self.baud_combo.currentTextChanged.connect(self.on_baud_changed)
        tb.addWidget(self.baud_combo)

        tb.addWidget(QLabel("串口"))
        self.port_combo = QComboBox()
        self.port_combo.setFixedWidth(86)
        self.port_combo.setToolTip("烧录/串口监视使用的串口")
        tb.addWidget(self.port_combo)
        btn("刷新", "刷新串口列表", self.refresh_ports)
        tb.addSeparator()

        self.run_btn = QToolButton()
        self.run_btn.setObjectName("runBtn")
        self.run_btn.setText("运行")
        self.run_btn.setToolTip("在内置 8051 模拟器中运行当前代码 (F5)")
        self.run_btn.clicked.connect(self.run_sim)
        tb.addWidget(self.run_btn)

        self.build_btn = QToolButton()
        self.build_btn.setText("编译")
        self.build_btn.setToolTip("编译生成 Intel HEX 文件 (F6)")
        self.build_btn.clicked.connect(self.compile_only)
        tb.addWidget(self.build_btn)

        self.flash_btn = QToolButton()
        self.flash_btn.setObjectName("flashBtn")
        self.flash_btn.setText("烧录")
        self.flash_btn.setToolTip("编译并通过串口 ISP 烧录到单片机 (F7)：点击后请给目标板重新上电")
        self.flash_btn.clicked.connect(self.flash)
        tb.addWidget(self.flash_btn)

        self.stop_btn = QToolButton()
        self.stop_btn.setText("停止")
        self.stop_btn.setToolTip("停止当前仿真 / 烧录 (Shift+F5)")
        self.stop_btn.clicked.connect(self.stop_all)
        tb.addWidget(self.stop_btn)

    def _build_statusbar(self) -> None:
        sb = QStatusBar()
        sb.setObjectName("mainStatus")
        self.setStatusBar(sb)
        self.lbl_state = QLabel("就绪")
        self.lbl_state.setStyleSheet("color:%s;" % theme.STATUS_OK)
        sb.addWidget(self.lbl_state, 1)
        self.lbl_chip = QLabel("")
        self.lbl_flash = QLabel("")
        from py51 import libraries as _libs
        self.lbl_libs = QLabel("内置库 %d" % len(_libs.library_names()))
        self.lbl_libs.setToolTip("内置常用库数量，点击左侧 ▦ 或按 Ctrl+Shift+L 浏览")
        self.lbl_pos = QLabel("行 1, 列 1")
        self.progress = QProgressBar()
        self.progress.setFixedWidth(150)
        self.progress.setVisible(False)
        sb.addPermanentWidget(self.progress)
        sb.addPermanentWidget(self.lbl_libs)
        sb.addPermanentWidget(self.lbl_chip)
        sb.addPermanentWidget(self.lbl_flash)
        sb.addPermanentWidget(self.lbl_pos)

    # ---------- 视图与主题 ----------
    def show_side(self, index: int) -> None:
        panel = self.main_split.widget(0)
        if not panel.isVisible():
            panel.setVisible(True)
        self.side_tabs.setCurrentIndex(index)
        self._sync_activity_checks()

    def _sync_activity_checks(self) -> None:
        if not hasattr(self, "act_buttons") or not hasattr(self, "main_split"):
            return
        panel = self.main_split.widget(0)
        if panel is None:
            return
        visible = panel.isVisible()
        idx = self.side_tabs.currentIndex() if hasattr(self, "side_tabs") else 0
        if "explorer" in self.act_buttons:
            self.act_buttons["explorer"].setChecked(visible and idx == 0)
        if "library" in self.act_buttons:
            self.act_buttons["library"].setChecked(visible and idx == 1)

    def toggle_sidebar(self, tab=None) -> None:
        if isinstance(tab, bool):
            tab = None
        panel = self.main_split.widget(0)
        if tab is not None:
            panel.setVisible(True)
            self.side_tabs.setCurrentIndex(int(tab))
        else:
            panel.setVisible(not panel.isVisible())
        self._sync_activity_checks()

    def toggle_panel(self) -> None:
        visible = not self.bottom.isVisible()
        self.bottom.setVisible(visible)
        for idx, btn in self.bottom_acts.items():
            btn.setChecked(visible and self.bottom.currentIndex() == idx)

    def show_bottom(self, index: int, key: Optional[str] = None) -> None:
        self.bottom.setVisible(True)
        self.bottom.setCurrentIndex(index)
        for idx, btn in self.bottom_acts.items():
            btn.setChecked(idx == index)
        if key and key in self.act_buttons:
            self.act_buttons[key].setChecked(True)

    def set_theme(self, name: str, persist: bool = True) -> None:
        if name not in theme.THEMES:
            name = "深色"
        self.theme_name = name
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.apply_theme(name))
        for key, act in getattr(self, "theme_actions", {}).items():
            act.setChecked(key == name)
        for tab in self.tabs:
            editor = tab["editor"]
            if hasattr(editor, "apply_theme"):
                editor.apply_theme()
        self.lbl_state.setStyleSheet("color:%s;" % getattr(self, "_state_color", theme.STATUS_OK))
        if persist:
            self.settings.setValue("theme", name)

    def cycle_theme(self) -> None:
        names = theme.THEME_ORDER
        idx = names.index(self.theme_name) if self.theme_name in names else 0
        self.set_theme(names[(idx + 1) % len(names)])

    # ==================================================================
    # 设置持久化
    # ==================================================================
    def _restore_settings(self) -> None:
        s = self.settings
        chip = s.value("chip", DEFAULT_DEVICE)
        d = find_device(str(chip))
        if d is not None:
            self.device = d
        self.clock_mhz = float(s.value("clock", self.device.clock_mhz))
        self.baud = int(s.value("baud", default_baud(self.device)))
        geo = s.value("geometry")
        if geo is not None:
            try:
                self.restoreGeometry(geo)
            except Exception:
                pass
        ws = s.value("workspace")
        if ws and os.path.isdir(str(ws)):
            self.workspace = str(ws)

    def closeEvent(self, event) -> None:  # noqa: N802
        # 提示未保存的文件
        unsaved = [t["name"] for t in self.tabs if t["modified"]]
        if unsaved:
            ret = QMessageBox.question(self, "退出确认", "以下文件尚未保存：\n\n%s\n\n确定要退出吗？" % "\n".join(unsaved),
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.stop_all(silent=True)
        s = self.settings
        s.setValue("chip", self.device.name)
        s.setValue("clock", self.clock_mhz)
        s.setValue("baud", self.baud)
        s.setValue("geometry", self.saveGeometry())
        s.setValue("workspace", self.workspace or "")
        s.setValue("port", self.port_combo.currentText())
        super().closeEvent(event)

    # ==================================================================
    # 编辑器标签管理
    # ==================================================================
    def current_tab(self) -> Optional[Dict]:
        idx = self.tabwidget.currentIndex()
        if 0 <= idx < len(self.tabs):
            return self.tabs[idx]
        return None

    def current_editor(self) -> Optional[CodeEditor]:
        tab = self.current_tab()
        return tab["editor"] if tab else None

    def _ed_call(self, method: str) -> None:
        ed = self.current_editor()
        if ed is not None:
            getattr(ed, method)()

    def _add_tab(self, name: str, text: str, path: Optional[str]) -> Dict:
        editor = CodeEditor(text)
        wrapper = QWidget()
        lay = QVBoxLayout(wrapper)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(editor)
        tab = {"name": name, "editor": editor, "path": path, "modified": False, "widget": wrapper}
        editor.document().modificationChanged.connect(lambda mod, t=tab: self._on_modified(t, mod))
        editor.cursorPositionChanged.connect(self.update_cursor_pos)
        idx = self.tabwidget.addTab(wrapper, name)
        self.tabs.append(tab)
        self.tabwidget.setCurrentIndex(idx)
        self._sync_editor_area()
        editor.setFocus()
        return tab

    def new_file(self) -> None:
        self.untitled_seq += 1
        self._add_tab("未命名-%d.py" % self.untitled_seq, "", None)

    def open_file_dialog(self) -> None:
        start = self.workspace or (os.path.dirname(self.current_tab()["path"]) if self.current_tab() and self.current_tab()["path"] else EXAMPLES_DIR)
        path, _ = QFileDialog.getOpenFileName(self, "打开 Python 文件", start, "Python 文件 (*.py);;所有文件 (*.*)")
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> None:
        path = os.path.abspath(path)
        for i, t in enumerate(self.tabs):
            if t["path"] and os.path.normcase(t["path"]) == os.path.normcase(path):
                self.tabwidget.setCurrentIndex(i)
                return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            QMessageBox.warning(self, "打开失败", "无法打开文件：\n%s\n\n%s" % (path, exc))
            return
        self._add_tab(os.path.basename(path), text, path)
        self._set_state("已打开 %s" % os.path.basename(path))

    def save_file(self) -> bool:
        tab = self.current_tab()
        if tab is None:
            return False
        if tab["path"] is None:
            return self.save_file_as()
        return self._write_tab(tab, tab["path"])

    def save_file_as(self) -> bool:
        tab = self.current_tab()
        if tab is None:
            return False
        start = tab["path"] or os.path.join(self.workspace or EXAMPLES_DIR, tab["name"])
        path, _ = QFileDialog.getSaveFileName(self, "另存为", start, "Python 文件 (*.py)")
        if not path:
            return False
        if not path.lower().endswith(".py"):
            path += ".py"
        return self._write_tab(tab, path)

    def _write_tab(self, tab: Dict, path: str) -> bool:
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(tab["editor"].toPlainText())
        except OSError as exc:
            QMessageBox.warning(self, "保存失败", "无法保存文件：\n%s\n\n%s" % (path, exc))
            return False
        tab["path"] = path
        tab["name"] = os.path.basename(path)
        idx = self.tabs.index(tab)
        self.tabwidget.setTabText(idx, tab["name"])
        tab["editor"].document().setModified(False)
        tab["modified"] = False
        self._set_state("已保存 %s" % tab["name"])
        return True

    def _on_modified(self, tab: Dict, modified: bool) -> None:
        if tab.get("modified") == modified:
            return
        tab["modified"] = modified
        idx = self.tabs.index(tab)
        self.tabwidget.setTabText(idx, ("* " if modified else "") + tab["name"])

    def close_tab(self, index: int) -> None:
        if not (0 <= index < len(self.tabs)):
            return
        tab = self.tabs[index]
        if tab["modified"]:
            ret = QMessageBox.question(self, "关闭确认", "%s 尚未保存，是否保存？" % tab["name"],
                                       QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                       | QMessageBox.StandardButton.Cancel)
            if ret == QMessageBox.StandardButton.Cancel:
                return
            if ret == QMessageBox.StandardButton.Save:
                self.tabwidget.setCurrentIndex(index)
                if not self.save_file():
                    return
        self.tabs.pop(index)
        self.tabwidget.removeTab(index)
        tab["widget"].deleteLater()
        self._sync_editor_area()
        self.update_cursor_pos()

    def on_tab_changed(self, _idx: int) -> None:
        self.update_cursor_pos()

    def update_cursor_pos(self) -> None:
        ed = self.current_editor()
        if ed is None:
            self.lbl_pos.setText("")
            return
        c = ed.textCursor()
        self.lbl_pos.setText("行 %d, 列 %d" % (c.blockNumber() + 1, c.positionInBlock() + 1))

    def goto_line_dialog(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        ed = self.current_editor()
        if ed is None:
            return
        n, ok = QInputDialog.getInt(self, "跳转到行", "行号:", 1, 1, max(1, ed.blockCount()))
        if ok:
            ed.goto_line(n)

    def _set_state(self, text: str, color: Optional[str] = None) -> None:
        if color is None:
            color = theme.STATUS_TEXT
        elif color == theme.GREEN:
            color = theme.STATUS_OK
        elif color == theme.YELLOW:
            color = theme.STATUS_WARN
        elif color == theme.RED:
            color = theme.STATUS_ERR
        elif color in (theme.ACCENT, theme.TEXT_MUTED):
            color = theme.STATUS_TEXT
        self._state_color = color
        self.lbl_state.setText(text)
        self.lbl_state.setStyleSheet("color:%s;" % color)

    # ==================================================================
    # 资源管理器
    # ==================================================================
    def choose_workspace(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择工作文件夹", self.workspace or APP_DIR)
        if d:
            self.workspace = d
            self.refresh_tree()

    def refresh_tree(self) -> None:
        self.tree.clear()
        ex_root = QTreeWidgetItem(["示例"])
        ex_root.setData(0, Qt.ItemDataRole.UserRole, None)
        font = ex_root.font(0)
        font.setBold(True)
        ex_root.setFont(0, font)
        self.tree.addTopLevelItem(ex_root)
        if os.path.isdir(EXAMPLES_DIR):
            for fn in sorted(os.listdir(EXAMPLES_DIR)):
                if fn.lower().endswith(".py"):
                    it = QTreeWidgetItem([fn])
                    it.setData(0, Qt.ItemDataRole.UserRole, os.path.join(EXAMPLES_DIR, fn))
                    it.setToolTip(0, os.path.join(EXAMPLES_DIR, fn))
                    ex_root.addChild(it)
        ex_root.setExpanded(True)

        if self.workspace and os.path.isdir(self.workspace):
            ws_root = QTreeWidgetItem(["工作区 · %s" % os.path.basename(self.workspace)])
            ws_root.setData(0, Qt.ItemDataRole.UserRole, None)
            ws_root.setFont(0, font)
            self.tree.addTopLevelItem(ws_root)
            try:
                entries = sorted(os.listdir(self.workspace))
            except OSError:
                entries = []
            for fn in entries:
                full = os.path.join(self.workspace, fn)
                if os.path.isdir(full):
                    if fn.startswith(".") or fn == "__pycache__":
                        continue
                    sub = QTreeWidgetItem([fn])
                    sub.setData(0, Qt.ItemDataRole.UserRole, None)
                    ws_root.addChild(sub)
                    try:
                        for fn2 in sorted(os.listdir(full)):
                            if fn2.lower().endswith(".py"):
                                it = QTreeWidgetItem([fn2])
                                it.setData(0, Qt.ItemDataRole.UserRole, os.path.join(full, fn2))
                                sub.addChild(it)
                    except OSError:
                        pass
                elif fn.lower().endswith((".py", ".hex", ".txt", ".md")):
                    it = QTreeWidgetItem([fn])
                    it.setData(0, Qt.ItemDataRole.UserRole, full)
                    it.setToolTip(0, full)
                    ws_root.addChild(it)
            ws_root.setExpanded(True)

    def on_tree_double_click(self, item: QTreeWidgetItem, _col: int) -> None:
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if path and os.path.isfile(path):
            if path.lower().endswith(".py"):
                self.open_file(path)
            else:
                self.shell_log("文件: %s" % path, theme.TEXT_MUTED)

    # ==================================================================
    # 芯片 / 时钟 / 波特率 / 串口
    # ==================================================================
    def choose_chip(self) -> None:
        dlg = ChipDialog(self.device.name, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected is not None:
            self._apply_device(dlg.selected, keep_clock=False)

    def _apply_device(self, device: Device, keep_clock: bool = False) -> None:
        self.device = device
        self.chip_btn.setText("芯片: %s" % device.name)
        if not keep_clock:
            self.clock_mhz = device.clock_mhz
            self.baud = default_baud(device)
        self.clock_combo.blockSignals(True)
        self.clock_combo.setCurrentText(fmt_mhz(self.clock_mhz))
        self.clock_combo.blockSignals(False)
        self.baud_combo.blockSignals(True)
        self.baud_combo.setCurrentText(str(self.baud))
        self.baud_combo.blockSignals(False)
        enabled = device.supported
        for b in (self.run_btn, self.build_btn, self.flash_btn):
            b.setEnabled(enabled)
        if not device.supported:
            self.shell_log("[提示] %s 是 %s 内核（非 8051），无法编译；仅可查看参数。请选择 STC89/90/12/15/8 系列。"
                           % (device.name, device.core), theme.RED)
        self.lbl_chip.setText("%s · Flash %s · XRAM %d" % (
            device.name, ("%dK" % (device.flash // 1024)) if device.flash % 1024 == 0 else "%.1fK" % (device.flash / 1024.0),
            device.xram))
        self.lbl_flash.setText("")
        self.update_info_panel()
        self._set_state("当前芯片：%s（%s 内核，%s）" % (device.name, device.core, "12T" if device.mhz_12t else "1T"))

    def on_clock_changed(self, text: str) -> None:
        try:
            v = float(text)
            if v <= 0:
                raise ValueError
            self.clock_mhz = v
            self.update_info_panel()
        except ValueError:
            pass

    def on_baud_changed(self, text: str) -> None:
        try:
            v = int(text)
            if v > 0:
                self.baud = v
                self.update_info_panel()
        except ValueError:
            pass

    def refresh_ports(self) -> None:
        cur = self.port_combo.currentText() or str(self.settings.value("port", ""))
        from py51 import isp
        ports = isp.list_serial_ports()
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        self.port_combo.addItems(ports)
        if cur and cur in ports:
            self.port_combo.setCurrentText(cur)
        self.port_combo.blockSignals(False)

    def _clock_hz(self) -> float:
        return self.clock_mhz * 1e6

    # ==================================================================
    # 输出 / 问题 / 信息面板
    # ==================================================================
    def shell_log(self, text: str, color: Optional[str] = None) -> None:
        color = color or theme.TEXT
        self.shell.append('<span style="color:%s; white-space:pre-wrap;">%s</span>' % (color, _esc(text)))
        sb = self.shell.verticalScrollBar()
        sb.setValue(sb.maximum())

    def shell_log_raw(self, text: str, color: str = theme.TEXT) -> None:
        """原样输出（保留换行与空格，用于程序 stdout）。"""
        if not text:
            return
        self.shell.append('<span style="color:%s; white-space:pre-wrap;">%s</span>' % (color, _esc(text)))
        sb = self.shell.verticalScrollBar()
        sb.setValue(sb.maximum())

    def set_problems(self, error: Optional[Dict]) -> None:
        self.last_error = error
        self.problem_tree.clear()
        if error is None:
            return
        line = error.get("lineno") or ""
        col = error.get("col") or ""
        item = QTreeWidgetItem([error.get("msg", ""), str(line), str(col)])
        item.setForeground(0, QColor(theme.RED))
        item.setData(0, Qt.ItemDataRole.UserRole, error)
        self.problem_tree.addTopLevelItem(item)
        self.bottom.setTabText(self.problem_tab_index, "问题 (1)")
        self.bottom.setCurrentIndex(self.problem_tab_index)

    def clear_problems(self) -> None:
        self.last_error = None
        self.problem_tree.clear()
        self.bottom.setTabText(self.problem_tab_index, "问题")

    def on_problem_double_click(self, item: QTreeWidgetItem, _col: int) -> None:
        err = item.data(0, Qt.ItemDataRole.UserRole)
        if not err:
            return
        ed = self.current_editor()
        if ed is not None and err.get("lineno"):
            ed.goto_line(int(err["lineno"]), err.get("col"))

    def update_info_panel(self) -> None:
        d = self.device
        rows = [
            ("型号", d.name),
            ("系列", "%s 系列" % d.family),
            ("内核", "%s（%s）" % (d.core, "12T 经典时序" if d.mhz_12t else "1T 单周期")),
            ("Flash", "%s 字节" % format(d.flash, ",")),
            ("SRAM", "%d 字节 = idata 256 + XRAM %d" % (d.ram_total, d.xram)),
            ("串口", "%d 个（UART0 用于 print 与烧录）" % d.uarts),
            ("ADC / PWM", "%s / %s" % ("%d 通道" % d.adc if d.adc else "无", "%d 路" % d.pwm if d.pwm else "无")),
            ("时钟", "%.4g MHz（%s）" % (self.clock_mhz, "12T" if d.mhz_12t else "1T")),
            ("波特率", "%d bps" % self.baud),
            ("ISP 协议", "STC89 经典协议（8N1）" if d.protocol == "stc89" else "STC12 增强协议（8E1）"),
            ("型号 magic", "0x%04X" % d.magic if d.magic else "未收录（烧录时自动识别）"),
        ]
        html_rows = "".join(
            "<tr><td style='color:%s; padding:3px 14px 3px 0;'>%s</td><td style='padding:3px 0;'>%s</td></tr>"
            % (theme.TEXT_MUTED, k, html.escape(str(v))) for k, v in rows)
        usage = ""
        if self.last_build is not None and self.last_build.device.name == d.name:
            b = self.last_build
            usage = ("<h3 style='color:%s; margin-top:14px;'>上次编译资源占用（%s 后端）</h3>"
                     "<table>"
                     "<tr><td style='color:%s; padding:3px 14px 3px 0;'>Flash</td><td>%d / %d 字节（%.1f%%）%s</td></tr>"
                     "<tr><td style='color:%s; padding:3px 14px 3px 0;'>运行时</td><td>%d 字节</td></tr>"
                     "<tr><td style='color:%s; padding:3px 14px 3px 0;'>用户字节码</td><td>%d 字节</td></tr>"
                     "<tr><td style='color:%s; padding:3px 14px 3px 0;'>XRAM</td><td>%d / %d 字节（%.1f%%）</td></tr>"
                     "<tr><td style='color:%s; padding:3px 14px 3px 0;'>串口实际波特率</td><td>%.0f bps（误差 %.2f%%）</td></tr>"
                     "</table>") % (
                theme.ACCENT, html.escape(b.backend),
                theme.TEXT_MUTED, b.code_size, b.code_limit, b.flash_usage_pct,
                "" if b.code_size <= b.code_limit else " <span style='color:#e06c75'>超出容量！</span>",
                theme.TEXT_MUTED, b.runtime_size,
                theme.TEXT_MUTED, b.bytecode_size,
                theme.TEXT_MUTED, b.xram_used, b.xram_limit, b.ram_usage_pct,
                theme.TEXT_MUTED, b.actual_baud, b.baud_error * 100.0)
        self.info_text.setHtml(
            "<h3 style='color:%s; margin-top:0;'>%s</h3><table>%s</table>%s"
            "<p style='color:%s; margin-top:14px;'>引脚编号 = 端口 × 8 + 位：0~7 → P0，8~15 → P1，16~23 → P2，"
            "24~31 → P3，32~39 → P4 …；STC15/STC8 支持 P4~P7。</p>"
            % (theme.ACCENT, html.escape(d.name), html_rows, usage, theme.TEXT_MUTED))

    # ==================================================================
    # 运行 / 编译 / 烧录
    # ==================================================================
    def _check_runnable(self) -> Optional[Dict]:
        tab = self.current_tab()
        if tab is None:
            return None
        if not self.device.supported:
            self.shell_log("[错误] %s 是 %s 内核，无法编译（仅支持 8051 内核 STC 型号）" % (self.device.name, self.device.core), theme.RED)
            return None
        if self.sim_worker and self.sim_worker.isRunning():
            self.shell_log("当前有仿真正在运行，请先停止。", theme.YELLOW)
            return None
        return tab

    def _set_busy(self, busy: bool) -> None:
        for b in (self.run_btn, self.build_btn, self.flash_btn):
            b.setEnabled((not busy) and self.device.supported)

    def run_sim(self) -> None:
        tab = self._check_runnable()
        if tab is None:
            return
        self.bottom.setCurrentIndex(self.shell_tab_index)
        src = tab["editor"].toPlainText()
        name = tab["name"]
        self.shell_log("[运行] %s  [%s @ %.4g MHz, %d bps, 内置 8051 仿真]" % (name, self.device.name, self.clock_mhz, self.baud),
                       theme.ACCENT)
        self.clear_problems()
        self._set_busy(True)
        self._set_state("仿真运行中…", theme.YELLOW)
        from .workers import SimWorker
        self.sim_worker = SimWorker(src, self.device, self._clock_hz(), self.baud)
        self.sim_worker.done.connect(self.on_sim_done)
        self.sim_worker.start()

    def on_sim_done(self, data: Dict) -> None:
        self._set_busy(False)
        if not data.get("ok"):
            err = data["error"]
            self.shell_log("[错误] 编译失败：" + err["msg"], theme.RED)
            self.set_problems(err)
            self._set_state("编译失败", theme.RED)
            return
        res = data["result"]
        out = res.output
        if out:
            self.shell_log_raw(out.rstrip("\n"))
        b = res.build
        self.last_build = b
        tail = "[完成] 仿真结束：%s，机器周期 %d" % ("程序已停机" if res.halted else "达到最大仿真周期（可能是 while True 循环）", res.cycles)
        self.shell_log(tail, theme.TEXT_MUTED)
        self.shell_log("  资源占用：Flash %d/%d 字节（%.1f%%），XRAM %d/%d 字节，串口实际 %.0f bps"
                       % (b.code_size, b.code_limit, b.flash_usage_pct, b.xram_used, b.xram_limit, b.actual_baud),
                       theme.TEXT_MUTED)
        for w in b.warnings:
            self.shell_log("  提示：" + w, theme.YELLOW)
        self.lbl_flash.setText("Flash %.1f%% · XRAM %.1f%%" % (b.flash_usage_pct, b.ram_usage_pct))
        self.update_info_panel()
        self._set_state("仿真完成", theme.GREEN)

    def on_shell_input(self) -> None:
        text = self.shell_input.text().strip()
        if not text:
            return
        self.shell_input.clear()
        self.shell_history.append(text)
        self.shell_hist_idx = len(self.shell_history)
        self.shell_log(">>> " + text, theme.GREEN)
        if not self.device.supported:
            self.shell_log("当前芯片不支持编译", theme.RED)
            return
        # 表达式自动 print；语句直接执行
        stripped = text
        if "\n" not in stripped and not re.match(r"^(print|if|for|while|def|import|from|return|pass|break|continue)\b", stripped) \
                and "=" not in stripped.replace("==", "").replace("!=", "").replace("<=", "").replace(">=", ""):
            code = "print(%s)" % stripped
        else:
            code = stripped
        self._set_busy(True)
        from .workers import SimWorker
        self.sim_worker = SimWorker(code, self.device, self._clock_hz(), self.baud, max_cycles=3_000_000)
        self.sim_worker.done.connect(self.on_shell_done)
        self.sim_worker.start()

    def on_shell_done(self, data: Dict) -> None:
        self._set_busy(False)
        if not data.get("ok"):
            self.shell_log(data["error"]["msg"], theme.RED)
            return
        out = data["result"].output
        if out:
            self.shell_log_raw(out.rstrip("\n"))
        elif data["result"].stop_reason and "最大" in data["result"].stop_reason:
            self.shell_log("(没有输出，可能进入了死循环)", theme.TEXT_MUTED)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        from PySide6.QtCore import QEvent
        if obj is self.shell_input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Up and self.shell_history:
                self.shell_hist_idx = max(0, self.shell_hist_idx - 1)
                self.shell_input.setText(self.shell_history[self.shell_hist_idx])
                return True
            if key == Qt.Key.Key_Down and self.shell_history:
                self.shell_hist_idx = min(len(self.shell_history), self.shell_hist_idx + 1)
                self.shell_input.setText("" if self.shell_hist_idx >= len(self.shell_history)
                                         else self.shell_history[self.shell_hist_idx])
                return True
        return super().eventFilter(obj, event)

    # ---------------- 编译 ----------------
    def compile_only(self) -> None:
        tab = self._check_runnable()
        if tab is None:
            return
        if self.build_worker and self.build_worker.isRunning():
            return
        self.bottom.setCurrentIndex(self.shell_tab_index)
        self.shell_log("[编译] %s → %s" % (tab["name"], self.device.name), theme.ACCENT)
        self.clear_problems()
        self._set_busy(True)
        self._set_state("编译中…", theme.YELLOW)
        from .workers import BuildWorker
        self.build_worker = BuildWorker(tab["editor"].toPlainText(), self.device, self._clock_hz(), self.baud)
        self.build_worker.done.connect(self.on_build_done)
        self.build_worker.failed.connect(self.on_build_failed)
        self.build_worker.start()

    def on_build_failed(self, err: Dict) -> None:
        self._set_busy(False)
        self.shell_log("[错误] 编译失败：" + err["msg"], theme.RED)
        self.set_problems(err)
        self._set_state("编译失败", theme.RED)

    def on_build_done(self, res) -> None:
        self._set_busy(False)
        self.last_build = res
        tab = self.current_tab()
        base = None
        if tab and tab["path"]:
            base = os.path.splitext(tab["path"])[0]
        if base is None:
            out_dir = os.path.join(self.workspace, "build") if self.workspace else paths.work_dir()
            os.makedirs(out_dir, exist_ok=True)
            base = os.path.join(out_dir, os.path.splitext(tab["name"] if tab else "main")[0])
        hex_path = base + ".hex"
        try:
            with open(hex_path, "w", encoding="ascii", newline="\n") as fh:
                fh.write(res.hex_text)
        except OSError as exc:
            self.shell_log("[错误] 写入 HEX 失败：%s" % exc, theme.RED)
            self._set_state("写入失败", theme.RED)
            return
        self.shell_log("编译成功（%s 后端）" % res.backend, theme.GREEN)
        self.shell_log("  Flash：%d / %d 字节（%.1f%%） = 运行时 %d + 用户字节码 %d"
                       % (res.code_size, res.code_limit, res.flash_usage_pct, res.runtime_size, res.bytecode_size))
        self.shell_log("  XRAM ：%d / %d 字节（%.1f%%）" % (res.xram_used, res.xram_limit, res.ram_usage_pct))
        self.shell_log("  串口 ：%d bps（实际 %.0f bps，误差 %.2f%%）" % (res.baud, res.actual_baud, res.baud_error * 100))
        if res.globals:
            self.shell_log("  变量 ：" + ", ".join("%s@0x%04X" % (k, v) for k, v in sorted(res.globals.items(), key=lambda kv: kv[1])))
        if res.functions:
            self.shell_log("  函数 ：" + ", ".join(sorted(res.functions)))
        for w in res.warnings:
            self.shell_log("  提示：" + w, theme.YELLOW)
        self.shell_log("  HEX 已输出：%s" % hex_path, theme.GREEN)
        self.lbl_flash.setText("Flash %.1f%% · XRAM %.1f%%" % (res.flash_usage_pct, res.ram_usage_pct))
        self.update_info_panel()
        self._set_state("编译成功：%s" % os.path.basename(hex_path), theme.GREEN)

    # ---------------- 烧录 ----------------
    def flash(self) -> None:
        tab = self._check_runnable()
        if tab is None:
            return
        if self.flash_worker and self.flash_worker.isRunning():
            return
        port = self.port_combo.currentText().strip()
        if not port:
            self.bottom.setCurrentIndex(self.shell_tab_index)
            self.shell_log("[错误] 未选择串口：请先连接 USB 转串口模块，在工具栏“串口”下拉框选择端口后重试。", theme.RED)
            self.refresh_ports()
            return
        if self.monitor is not None and self.monitor.isRunning():
            self.mon_toggle.setChecked(False)
            self.toggle_monitor(False)
        self.bottom.setCurrentIndex(self.shell_tab_index)
        self.shell_log("[烧录] %s → %s @ %s（%d bps）" % (tab["name"], self.device.name, port, self.baud), theme.ACCENT)
        self.shell_log("  提示：点击后请立即给目标板断电再重新上电，单片机将在冷启动时进入 ISP 下载模式。", theme.YELLOW)
        self.clear_problems()
        self._set_busy(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self._set_state("烧录中…请给目标板重新上电", theme.YELLOW)
        from .workers import FlashWorker
        self.flash_worker = FlashWorker(tab["editor"].toPlainText(), self.device, self._clock_hz(), self.baud, port)
        self.flash_worker.log.connect(lambda s: self.shell_log("  " + s))
        self.flash_worker.progress.connect(self.on_flash_progress)
        self.flash_worker.finished_flash.connect(self.on_flash_finished)
        self.flash_worker.start()

    def on_flash_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setValue(int(done * 100 / total))

    def on_flash_finished(self, ok: bool, msg: str) -> None:
        self.progress.setVisible(False)
        self._set_busy(False)
        if ok:
            self.shell_log(msg, theme.GREEN)
            self._set_state("烧录完成", theme.GREEN)
        else:
            self.shell_log("[错误] 烧录失败：" + msg, theme.RED)
            self.shell_log("  如果握手失败：确认串口正确、TXD/RXD 交叉、目标板冷启动上电；也可用官方 STC-ISP 烧录 F6 生成的 HEX。",
                           theme.TEXT_MUTED)
            self._set_state("烧录失败", theme.RED)

    def stop_all(self, silent: bool = False) -> None:
        stopped = False
        if self.sim_worker is not None and self.sim_worker.isRunning():
            self.sim_worker.terminate()
            self.sim_worker.wait(1000)
            stopped = True
        if self.build_worker is not None and self.build_worker.isRunning():
            self.build_worker.terminate()
            self.build_worker.wait(1000)
            stopped = True
        if self.flash_worker is not None and self.flash_worker.isRunning():
            self.flash_worker.terminate()
            self.flash_worker.wait(1000)
            stopped = True
            self.progress.setVisible(False)
        if self.monitor is not None and self.monitor.isRunning():
            self.monitor.stop()
            self.monitor = None
            self.mon_toggle.setChecked(False)
            self.mon_toggle.setText("打开串口")
            self.mon_info.setText("未打开")
        if not silent:
            self._set_busy(False)
            if stopped:
                self.shell_log("已停止当前任务", theme.YELLOW)
                self._set_state("已停止")

    # ---------------- 串口监视器 ----------------
    def toggle_monitor(self, checked: Optional[bool] = None) -> None:
        if checked is None:
            checked = self.mon_toggle.isChecked()
        if checked:
            port = self.port_combo.currentText().strip()
            if not port:
                self.mon_toggle.setChecked(False)
                QMessageBox.information(self, "串口监视器", "没有可用串口，请先连接设备并点击“刷新”。")
                return
            if self.flash_worker is not None and self.flash_worker.isRunning():
                self.mon_toggle.setChecked(False)
                QMessageBox.information(self, "串口监视器", "烧录进行中，请稍后再打开串口监视器。")
                return
            from .workers import SerialMonitor
            self.monitor = SerialMonitor(port, self.baud)
            self.monitor.received.connect(self.on_monitor_data)
            self.monitor.failed.connect(self.on_monitor_failed)
            self.monitor.start()
            self.mon_toggle.setText("关闭串口")
            self.mon_info.setText("%s @ %d bps" % (port, self.baud))
        else:
            if self.monitor is not None:
                self.monitor.stop()
                self.monitor = None
            self.mon_toggle.setText("打开串口")
            self.mon_info.setText("未打开")

    def on_monitor_data(self, data: bytes) -> None:
        if self.mon_hex.isChecked():
            text = " ".join("%02X" % b for b in data) + " "
        else:
            text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        cursor = self.mon_text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        if self.mon_autoscroll.isChecked():
            sb = self.mon_text.verticalScrollBar()
            sb.setValue(sb.maximum())

    def on_monitor_failed(self, msg: str) -> None:
        self.mon_toggle.setChecked(False)
        self.mon_toggle.setText("打开串口")
        self.mon_info.setText("未打开")
        self.monitor = None
        self.shell_log("[错误] " + msg, theme.RED)

    def monitor_send(self) -> None:
        if self.monitor is None or not self.monitor.isRunning():
            self.shell_log("串口监视器未打开", theme.YELLOW)
            return
        text = self.mon_send_edit.text()
        data = text.encode("utf-8")
        if self.mon_newline.isChecked():
            data += b"\r\n"
        if self.monitor.send(data):
            self.mon_send_edit.clear()

    # ---------------- 帮助 ----------------
    def show_syntax_help(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("py51 语法速查")
        dlg.resize(720, 620)
        lay = QVBoxLayout(dlg)
        view = QTextEdit()
        view.setObjectName("helpText")
        view.setReadOnly(True)
        view.setHtml(SYNTAX_HELP)
        lay.addWidget(view)
        btn = QPushButton("知道了")
        btn.setObjectName("primary")
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignRight)
        dlg.exec()

    def run_self_check(self) -> None:
        """检查自带依赖（Qt/pyserial/芯片库/编译器/仿真/资源）是否完整可用。"""
        from .selftest import format_report, run_selftest
        report = run_selftest()
        text = format_report(report)
        color = theme.GREEN if report["ok"] else theme.RED
        self.shell_log("运行环境自检：%s" % ("全部通过" if report["ok"] else "存在问题"), color)
        for line in text.splitlines():
            self.shell_log(line, theme.TEXT_MUTED)
        box = QMessageBox(self)
        box.setWindowTitle("运行环境自检")
        box.setIcon(QMessageBox.Icon.Information if report["ok"] else QMessageBox.Icon.Warning)
        if report["ok"]:
            box.setText("全部 %d 项检查通过" % len(report["checks"]))
            box.setInformativeText("程序已自带 Python 解释器、Qt 图形界面、pyserial 串口库与编译器，"
                                   "无需安装任何运行环境即可离线使用。")
        else:
            box.setText("部分检查未通过")
            box.setInformativeText("请展开详细信息查看失败项，或重新安装 py51 Studio。")
        box.setDetailedText(text)
        box.exec()

    def show_about(self) -> None:
        from py51 import libraries as _libs
        QMessageBox.about(self, "关于 py51 Studio",
                          "<h3>py51 Studio %s</h3>"
                          "<p>把 MicroPython 风格的 Python 子集编译为 8051 内核 STC 单片机的 Intel HEX。</p>"
                          "<p>零依赖一体化：已自带 Python 解释器、Qt 图形界面与 pyserial，"
                          "无需安装任何运行环境；内置编译器 + 8051 汇编器 + 虚拟机运行时 + 模拟器直出 HEX；"
                          "支持 %d 个 STC 型号选择、%d 个内置常用库（可直接 import 调用）、"
                          "串口 ISP 烧录与串口监视器。</p>"
                          "<p style='color:#8a8f98'>协议参考：stcgal（MIT）。本工具为独立实现，与 STC 官方无关。</p>"
                          % (__version__, len(all_devices()), len(_libs.library_names())))


def main(initial_file: Optional[str] = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("py51 Studio")
    app.setOrganizationName("py51")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    font = QFont("Microsoft YaHei UI", 10)
    app.setFont(font)
    win = MainWindow(initial_file)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
