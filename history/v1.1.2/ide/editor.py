"""代码编辑器控件：行号、当前行高亮、Python 语法高亮、自动缩进、注释切换。"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QRect, QSize, Qt, QRegularExpression
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QKeyEvent, QPainter, QSyntaxHighlighter,
                           QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from . import theme


class PythonHighlighter(QSyntaxHighlighter):
    KEYWORDS = [
        "False", "None", "True", "and", "as", "assert", "async", "await", "break", "class",
        "continue", "def", "del", "elif", "else", "except", "finally", "for", "from", "global",
        "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return",
        "try", "while", "with", "yield",
    ]
    BUILTINS = ["print", "range", "abs", "int", "bool", "min", "max", "len", "str", "float",
                "True", "False", "None", "round", "sum"]
    MODULES = ["machine", "time", "Pin", "UART", "sleep_ms", "sleep_us", "ticks_ms", "OUT", "IN",
               "value", "on", "off", "toggle", "write", "read"]

    def __init__(self, document):
        super().__init__(document)
        self.rules: List[tuple] = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        kw = fmt(theme.PURPLE, bold=True)
        for word in self.KEYWORDS:
            self.rules.append((QRegularExpression(r"\b%s\b" % word), kw))
        builtin = fmt(theme.CYAN)
        for word in self.BUILTINS:
            self.rules.append((QRegularExpression(r"\b%s\b" % word), builtin))
        module = fmt(theme.YELLOW)
        for word in self.MODULES:
            self.rules.append((QRegularExpression(r"\b%s\b" % word), module))
        # 函数定义名
        self.rules.append((QRegularExpression(r"(?<=\bdef\s)\w+"), fmt(theme.ACCENT, bold=True)))
        # 数字
        self.rules.append((QRegularExpression(r"\b(0[xX][0-9a-fA-F]+|0[bB][01]+|\d+)\b"), fmt(theme.ORANGE)))
        # 字符串
        self.rules.append((QRegularExpression(r"'[^'\\]*(\\.[^'\\]*)*'"), fmt(theme.GREEN)))
        self.rules.append((QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"'), fmt(theme.GREEN)))
        # 注释（最后应用，优先级最高）
        self.rules.append((QRegularExpression(r"#[^\n]*"), fmt(theme.TEXT_MUTED, italic=True)))
        # 装饰器/魔法变量
        self.rules.append((QRegularExpression(r"\b__name__\b"), fmt(theme.CYAN, italic=True)))

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        for pattern, fmt in self.rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)


class LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    INDENT = "    "

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setFont(QFont("Consolas", 11))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(False)
        fm = QFontMetrics(self.font())
        self.setTabStopDistance(fm.horizontalAdvance(" ") * 4)
        self.line_number_area = LineNumberArea(self)
        self.highlighter = PythonHighlighter(self.document())
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.update_line_number_area_width(0)
        self.highlight_current_line()
        if text:
            self.setPlainText(text)

    def apply_theme(self) -> None:
        """主题切换后刷新语法高亮、行号区与当前行底色。"""
        self.highlighter = PythonHighlighter(self.document())
        self.line_number_area.update()
        self.highlight_current_line()

    # ---- 行号区 ----
    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_area_width(self, _count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height()))

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor(theme.BG_PANEL))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        current_line = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = QColor(theme.TEXT) if number == current_line else QColor(theme.LINE_NUMBER_MUTED)
                painter.setPen(color)
                painter.setFont(self.font())
                painter.drawText(0, top, self.line_number_area.width() - 8, self.fontMetrics().height(),
                                 int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                                 str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1

    def highlight_current_line(self) -> None:
        extra = []
        if not self.isReadOnly():
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor(theme.CURRENT_LINE))
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = self.textCursor()
            sel.cursor.clearSelection()
            extra.append(sel)
        self.setExtraSelections(extra)

    # ---- 编辑行为 ----
    def _leading_ws(self, line: str) -> str:
        return line[:len(line) - len(line.lstrip(" \t"))]

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        mods = event.modifiers()
        cursor = self.textCursor()

        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ControlModifier):
            if cursor.hasSelection():
                self._indent_selection(dedent=False)
            else:
                cursor.insertText(self.INDENT)
            return
        if key == Qt.Key.Key_Backtab:
            self._indent_selection(dedent=True)
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            line = cursor.block().text()
            before = line[:cursor.positionInBlock()]
            ws = self._leading_ws(before)
            if before.rstrip().endswith(":"):
                ws += self.INDENT
            cursor.insertText("\n" + ws)
            self.setTextCursor(cursor)
            self.ensureCursorVisible()
            return
        if key == Qt.Key.Key_Slash and (mods & Qt.KeyboardModifier.ControlModifier):
            self.toggle_comment()
            return
        if key == Qt.Key.Key_Backspace and not cursor.hasSelection():
            line = cursor.block().text()
            col = cursor.positionInBlock()
            ws = self._leading_ws(line)
            if 0 < col <= len(ws) and ws[:col].strip() == "":
                # 按 4 空格对齐回退
                remove = (col - 1) % 4 + 1
                for _ in range(remove):
                    cursor.deletePreviousChar()
                return
        super().keyPressEvent(event)

    def _indent_selection(self, dedent: bool) -> None:
        cursor = self.textCursor()
        doc = self.document()
        start = doc.findBlock(cursor.selectionStart()).blockNumber()
        end = doc.findBlock(cursor.selectionEnd()).blockNumber()
        cursor.beginEditBlock()
        for n in range(start, end + 1):
            block = doc.findBlockByNumber(n)
            c = QTextCursor(block)
            if dedent:
                text = block.text()
                if text.startswith(self.INDENT):
                    c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, len(self.INDENT))
                    c.removeSelectedText()
                elif text.startswith("\t") or text.startswith(" "):
                    c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 1)
                    c.removeSelectedText()
            else:
                c.insertText(self.INDENT)
        cursor.endEditBlock()

    def toggle_comment(self) -> None:
        cursor = self.textCursor()
        doc = self.document()
        start = doc.findBlock(cursor.selectionStart()).blockNumber()
        end = doc.findBlock(cursor.selectionEnd()).blockNumber()
        blocks = [doc.findBlockByNumber(n) for n in range(start, end + 1)]
        non_empty = [b for b in blocks if b.text().strip()]
        if not non_empty:
            return
        all_commented = all(b.text().lstrip().startswith("#") for b in non_empty)
        cursor.beginEditBlock()
        for block in non_empty:
            c = QTextCursor(block)
            text = block.text()
            ws_len = len(self._leading_ws(text))
            if all_commented:
                # 去掉 "# " 或 "#"
                c.setPosition(block.position() + ws_len)
                c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 1)
                if text[ws_len:ws_len + 1] == "#":
                    if text[ws_len + 1:ws_len + 2] == " ":
                        c.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 1)
                    c.removeSelectedText()
            else:
                c.setPosition(block.position() + ws_len)
                c.insertText("# ")
        cursor.endEditBlock()

    def goto_line(self, lineno: int, col: Optional[int] = None) -> None:
        block = self.document().findBlockByNumber(max(0, lineno - 1))
        if not block.isValid():
            return
        cursor = QTextCursor(block)
        if col and col > 1:
            cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.MoveAnchor,
                                min(col - 1, len(block.text())))
        self.setTextCursor(cursor)
        self.centerCursor()
        self.setFocus()
