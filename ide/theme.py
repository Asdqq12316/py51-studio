"""IDE 深色主题配色与全局样式表。"""

BG = "#1e1f22"
BG_PANEL = "#2b2d30"
BG_ELEV = "#35373b"
BG_INPUT = "#1b1c1f"
BORDER = "#3c3f41"
TEXT = "#d7dae0"
TEXT_MUTED = "#8a8f98"
ACCENT = "#4c9aff"
ACCENT_DIM = "#3574f0"
GREEN = "#57b87a"
RED = "#e06c75"
YELLOW = "#e5c07b"
PURPLE = "#c678dd"
CYAN = "#56b6c2"
ORANGE = "#d19a66"

FONT_UI = '"Microsoft YaHei UI", "Segoe UI", sans-serif'
FONT_MONO = 'Consolas, "Cascadia Mono", "Courier New", monospace'

QSS = f"""
/* 注意：不要使用 `* {{ outline: none; }}` 这类通配选择器，
   它会让 Qt 样式表引擎在每次添加控件时重复计算样式，窗口构造从 0.15s 退化到 8s+ */
QMainWindow, QDialog {{ background: {BG}; color: {TEXT}; }}
QWidget {{ color: {TEXT}; font-family: {FONT_UI}; font-size: 10pt; }}
QMenuBar {{ background: {BG}; border-bottom: 1px solid {BORDER}; padding: 2px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 4px; background: transparent; }}
QMenuBar::item:selected {{ background: {BG_ELEV}; }}
QMenu {{ background: {BG_PANEL}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 26px 6px 14px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT_DIM}; color: white; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}

QToolBar {{ background: {BG_PANEL}; border: none; border-bottom: 1px solid {BORDER}; spacing: 4px; padding: 5px 8px; }}
QToolBar::separator {{ width: 1px; background: {BORDER}; margin: 4px 6px; }}
QToolButton {{ background: transparent; color: {TEXT}; border: 1px solid transparent; border-radius: 5px; padding: 4px 9px; }}
QToolButton:hover {{ background: {BG_ELEV}; }}
QToolButton:pressed {{ background: {ACCENT_DIM}; }}
QToolButton:disabled {{ color: {TEXT_MUTED}; }}
QToolButton#runBtn {{ background: {GREEN}; color: #10231a; font-weight: bold; }}
QToolButton#runBtn:hover {{ background: #6bcb8e; }}
QToolButton#runBtn:disabled {{ background: {BG_ELEV}; color: {TEXT_MUTED}; }}
QToolButton#flashBtn {{ background: {ACCENT_DIM}; color: white; font-weight: bold; }}
QToolButton#flashBtn:hover {{ background: {ACCENT}; }}
QToolButton#flashBtn:disabled {{ background: {BG_ELEV}; color: {TEXT_MUTED}; }}

QComboBox, QLineEdit, QSpinBox {{
    background: {BG_INPUT}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px;
    padding: 3px 8px; min-height: 22px; selection-background-color: {ACCENT_DIM};
}}
QComboBox:hover, QLineEdit:hover {{ border-color: {ACCENT_DIM}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: {BG_PANEL}; border: 1px solid {BORDER}; selection-background-color: {ACCENT_DIM}; }}

QSplitter::handle {{ background: {BORDER}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

QTabWidget::pane {{ border: none; background: {BG}; }}
QTabBar {{ background: {BG_PANEL}; }}
QTabBar::tab {{
    background: {BG_PANEL}; color: {TEXT_MUTED}; padding: 6px 14px; border: none;
    border-right: 1px solid {BORDER}; min-width: 60px;
}}
QTabBar::tab:selected {{ background: {BG}; color: {TEXT}; border-top: 2px solid {ACCENT}; padding-top: 4px; }}
QTabBar::tab:hover:!selected {{ color: {TEXT}; background: {BG_ELEV}; }}
QTabBar::close-button {{ subcontrol-position: right; }}

QTreeWidget, QListWidget {{
    background: {BG_PANEL}; border: none; color: {TEXT}; padding: 4px;
}}
QTreeWidget::item {{ padding: 4px 2px; border-radius: 3px; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {ACCENT_DIM}; color: white; }}
QTreeWidget::item:hover:!selected {{ background: {BG_ELEV}; }}
QHeaderView::section {{ background: {BG_PANEL}; color: {TEXT_MUTED}; border: none; padding: 4px; }}

QPlainTextEdit, QTextEdit {{
    background: {BG}; color: {TEXT}; border: none; font-family: {FONT_MONO}; font-size: 11pt;
    selection-background-color: #264f78; selection-color: #ffffff;
}}
QPlainTextEdit#shellOut {{ background: {BG_INPUT}; }}

QStatusBar {{ background: {BG_PANEL}; border-top: 1px solid {BORDER}; color: {TEXT_MUTED}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ padding: 0 8px; }}

QPushButton {{
    background: {BG_ELEV}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 4px; padding: 4px 12px;
}}
QPushButton:hover {{ border-color: {ACCENT_DIM}; }}
QPushButton#primary {{ background: {ACCENT_DIM}; color: white; border: none; font-weight: bold; }}
QPushButton#primary:hover {{ background: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_MUTED}; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #4a4d52; border-radius: 5px; min-height: 30px; margin: 2px; }}
QScrollBar::handle:vertical:hover {{ background: #5c6066; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: #4a4d52; border-radius: 5px; min-width: 30px; margin: 2px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QProgressBar {{ background: {BG_INPUT}; border: 1px solid {BORDER}; border-radius: 4px; text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {ACCENT_DIM}; border-radius: 3px; }}

QCheckBox {{ spacing: 6px; }}
QToolTip {{ background: {BG_ELEV}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
"""
