"""IDE 配色与主题（深色 / 浅色 / 高对比）。

三套主题共享同一组语义色板，保持克制、清晰的编辑器观感。
`apply_theme()` 会同时更新本模块的全局颜色常量与 QSS，这样已使用
`theme.ACCENT` 等颜色的代码在切换主题后也能自动跟随。
"""
from __future__ import annotations

from string import Template

DARK = {
    "BG": "#1e1e1e",
    "BG_PANEL": "#252526",
    "BG_ELEV": "#2d2d30",
    "BG_INPUT": "#1e1e1e",
    "BORDER": "#3e3e42",
    "TEXT": "#d4d4d4",
    "TEXT_MUTED": "#858585",
    "ACCENT": "#007acc",
    "ACCENT_DIM": "#005f9e",
    "GREEN": "#4ec9b0",
    "RED": "#f14c4c",
    "YELLOW": "#dcdcaa",
    "PURPLE": "#c586c0",
    "CYAN": "#4fc1ff",
    "ORANGE": "#ce9178",
    "STATUS_BG": "#007acc",
    "STATUS_TEXT": "#ffffff",
    "STATUS_OK": "#dff5e8",
    "STATUS_WARN": "#fff1c2",
    "STATUS_ERR": "#ffd9dc",
    "CURRENT_LINE": "#2a2d2e",
    "LINE_NUMBER_MUTED": "#6e7681",
    "SELECTION_BG": "#264f78",
}

LIGHT = {
    "BG": "#ffffff",
    "BG_PANEL": "#f3f3f3",
    "BG_ELEV": "#e8e8e8",
    "BG_INPUT": "#ffffff",
    "BORDER": "#d4d4d4",
    "TEXT": "#1f1f1f",
    "TEXT_MUTED": "#616161",
    "ACCENT": "#007acc",
    "ACCENT_DIM": "#005f9e",
    "GREEN": "#008000",
    "RED": "#e51400",
    "YELLOW": "#9a6700",
    "PURPLE": "#af00db",
    "CYAN": "#0000cd",
    "ORANGE": "#a31515",
    "STATUS_BG": "#007acc",
    "STATUS_TEXT": "#ffffff",
    "STATUS_OK": "#e8fff0",
    "STATUS_WARN": "#fff6da",
    "STATUS_ERR": "#ffe8e8",
    "CURRENT_LINE": "#f2f2f2",
    "LINE_NUMBER_MUTED": "#a0a0a0",
    "SELECTION_BG": "#add6ff",
}

HIGH_CONTRAST = {
    "BG": "#000000",
    "BG_PANEL": "#000000",
    "BG_ELEV": "#1a1a1a",
    "BG_INPUT": "#000000",
    "BORDER": "#569cd6",
    "TEXT": "#ffffff",
    "TEXT_MUTED": "#9cdcfe",
    "ACCENT": "#569cd6",
    "ACCENT_DIM": "#3a86b8",
    "GREEN": "#4ec9b0",
    "RED": "#ff6b6b",
    "YELLOW": "#dcdcaa",
    "PURPLE": "#c586c0",
    "CYAN": "#4fc1ff",
    "ORANGE": "#ce9178",
    "STATUS_BG": "#569cd6",
    "STATUS_TEXT": "#000000",
    "STATUS_OK": "#b5f5d0",
    "STATUS_WARN": "#ffe9a8",
    "STATUS_ERR": "#ffc0c0",
    "CURRENT_LINE": "#1a1a1a",
    "LINE_NUMBER_MUTED": "#9cdcfe",
    "SELECTION_BG": "#264f78",
}

THEMES = {"深色": DARK, "浅色": LIGHT, "高对比": HIGH_CONTRAST}
THEME_ORDER = ["深色", "浅色", "高对比"]

FONT_UI = '"Microsoft YaHei UI", "Segoe UI", sans-serif'
FONT_MONO = 'Consolas, "Cascadia Mono", "Courier New", monospace'

# 默认深色；全局常量供未走 QSS 的少量绘制代码（语法高亮、行号）使用
for _key, _value in DARK.items():
    globals()[_key] = _value

_QSS = Template("""
/* 不使用 `* { outline: none }` 通配选择器，避免 Qt 样式重算导致窗口构造变慢。 */
QMainWindow, QDialog { background: $BG; color: $TEXT; }
QWidget { color: $TEXT; font-family: $FONT_UI; font-size: 10pt; }

QMenuBar { background: $BG_PANEL; border-bottom: 1px solid $BORDER; padding: 2px; }
QMenuBar::item { padding: 5px 10px; background: transparent; }
QMenuBar::item:selected { background: $BG_ELEV; }
QMenu { background: $BG_PANEL; border: 1px solid $BORDER; padding: 4px; }
QMenu::item { padding: 6px 26px 6px 14px; }
QMenu::item:selected { background: $ACCENT_DIM; color: white; }
QMenu::separator { height: 1px; background: $BORDER; margin: 4px 8px; }

QToolBar { background: $BG_PANEL; border: none; border-bottom: 1px solid $BORDER; spacing: 2px; padding: 4px 8px; }
QToolBar::separator { width: 1px; background: $BORDER; margin: 3px 6px; }
QToolButton { background: transparent; color: $TEXT; border: 1px solid transparent; padding: 4px 9px; }
QToolButton:hover { background: $BG_ELEV; }
QToolButton:pressed { background: $ACCENT_DIM; }
QToolButton:disabled { color: $TEXT_MUTED; }
QToolButton#runBtn { color: $GREEN; font-weight: 600; }
QToolButton#flashBtn { color: $ACCENT; font-weight: 600; }
QToolButton#chipButton { font-weight: 600; padding: 4px 10px; }
QToolButton#activityBtn { width: 42px; padding: 10px 0; border: none; border-left: 2px solid transparent;
                          border-radius: 0; color: $TEXT_MUTED; font-size: 12pt; }
QToolButton#activityBtn:hover { background: $BG_ELEV; color: $TEXT; }
QToolButton#activityBtn:checked { color: $ACCENT; border-left-color: $ACCENT; background: $BG; }

QComboBox, QLineEdit, QSpinBox {
    background: $BG_INPUT; color: $TEXT; border: 1px solid $BORDER; border-radius: 3px;
    padding: 3px 8px; min-height: 22px; selection-background-color: $ACCENT_DIM;
}
QComboBox:hover, QLineEdit:hover { border-color: $ACCENT_DIM; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: $BG_PANEL; border: 1px solid $BORDER;
                              selection-background-color: $ACCENT_DIM; }

QSplitter::handle { background: $BORDER; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }

QTabWidget::pane { border: none; background: $BG; }
QTabBar { background: $BG_PANEL; }
QTabBar::tab { background: $BG_PANEL; color: $TEXT_MUTED; padding: 6px 14px;
               border: none; border-bottom: 2px solid transparent; min-width: 60px; }
QTabBar::tab:selected { background: $BG; color: $TEXT; border-bottom-color: $ACCENT; }
QTabBar::tab:hover:!selected { color: $TEXT; background: $BG_ELEV; }
QTabBar::close-button { subcontrol-position: right; }

QTreeWidget, QListWidget { background: $BG_PANEL; border: none; color: $TEXT; padding: 4px; }
QTreeWidget::item { padding: 3px 2px; }
QTreeWidget::item:selected, QListWidget::item:selected { background: $ACCENT_DIM; color: white; }
QTreeWidget::item:hover:!selected { background: $BG_ELEV; }
QHeaderView::section { background: $BG_PANEL; color: $TEXT_MUTED; border: none; padding: 4px; }

QPlainTextEdit, QTextEdit {
    background: $BG; color: $TEXT; border: none; font-family: $FONT_MONO; font-size: 11pt;
    selection-background-color: $SELECTION_BG; selection-color: $TEXT;
}
QPlainTextEdit#shellOut, QTextEdit#shellOut { background: $BG_INPUT; }
#sidePanel { background: $BG_PANEL; }
#sideHeader { color: $TEXT_MUTED; padding: 8px 12px; font-weight: 600;
              border-bottom: 1px solid $BORDER; }
#activityBar { background: $BG_PANEL; border-right: 1px solid $BORDER; }
#shellPrompt { color: $GREEN; font-family: Consolas; font-weight: bold; }
#mutedLabel { color: $TEXT_MUTED; }
#serialText, #infoText, #helpText { background: $BG_INPUT; border: 1px solid $BORDER; border-radius: 3px; }

QTabWidget#sideTabs::pane { border: none; background: $BG_PANEL; }
QTabWidget#sideTabs QTabBar { background: $BG_PANEL; }
QTabWidget#sideTabs QTabBar::tab { padding: 5px 10px; min-width: 40px; font-size: 9pt;
                                   background: $BG_PANEL; color: $TEXT_MUTED;
                                   border-bottom: 2px solid transparent; }
QTabWidget#sideTabs QTabBar::tab:selected { background: $BG_PANEL; color: $TEXT;
                                            border-bottom-color: $ACCENT; }
QTabWidget#sideTabs QTabBar::tab:hover:!selected { background: $BG_ELEV; color: $TEXT; }
#libDetail { background: $BG; border: 1px solid $BORDER; border-radius: 4px; }
#libTitle { color: $TEXT; font-weight: 600; }
#libExports { color: $CYAN; font-size: 9pt; }
#libExample { background: $BG_INPUT; color: $TEXT; border: 1px solid $BORDER; border-radius: 3px;
              font-family: $FONT_MONO; font-size: 9pt; }
QTreeWidget#libTree::item { padding: 3px 2px; }

#welcomePage { background: $BG; }
#welcomeTitle { color: $TEXT; font-size: 30pt; font-weight: 700; }
#welcomeSub { color: $TEXT_MUTED; font-size: 11pt; padding-top: 6px; }
#welcomeCard { background: $BG_PANEL; border: 1px solid $BORDER; border-radius: 6px; }
#cardTitle { color: $ACCENT; font-weight: 600; font-size: 10.5pt; }
#cardBody { color: $TEXT_MUTED; font-size: 9.5pt; }

QStatusBar { background: $STATUS_BG; border-top: none; color: $STATUS_TEXT; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $STATUS_TEXT; padding: 0 8px; }

QPushButton { background: $BG_ELEV; color: $TEXT; border: 1px solid $BORDER;
              border-radius: 3px; padding: 4px 12px; }
QPushButton:hover { border-color: $ACCENT_DIM; }
QPushButton#primary { background: $ACCENT_DIM; color: white; border: none; font-weight: 600; }
QPushButton#primary:hover { background: $ACCENT; }
QPushButton:disabled { color: $TEXT_MUTED; }

QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: $BORDER; border-radius: 5px; min-height: 30px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: $TEXT_MUTED; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; }
QScrollBar::handle:horizontal { background: $BORDER; border-radius: 5px; min-width: 30px; margin: 2px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QProgressBar { background: $BG_INPUT; border: 1px solid $BORDER; border-radius: 3px;
               text-align: center; height: 16px; }
QProgressBar::chunk { background: $ACCENT; border-radius: 2px; }
QCheckBox { spacing: 6px; }
QToolTip { background: $BG_ELEV; color: $TEXT; border: 1px solid $BORDER; padding: 4px; }
""")


def _build_qss(palette: dict) -> str:
    values = {key: palette[key] for key in DARK}
    values["FONT_UI"] = FONT_UI
    values["FONT_MONO"] = FONT_MONO
    return _QSS.substitute(values)


def apply_theme(name: str) -> str:
    """应用主题，更新全局颜色常量并返回新的 QSS。"""
    palette = THEMES.get(name, DARK)
    for key, value in palette.items():
        globals()[key] = value
    return _build_qss(palette)


QSS = _build_qss(DARK)
