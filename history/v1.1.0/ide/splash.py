"""启动进度窗口（无边框、圆角、带进度条与阶段文字）。

只依赖 QtCore/QtGui/QtWidgets，保证能在其它模块加载前立刻显示。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from . import theme

WIDTH = 500
HEIGHT = 290


class Splash(QWidget):
    def __init__(self, version: str = ""):
        # 注意：不要加 WindowStaysOnTopHint，也不要开 WA_TranslucentBackground——
        # 在 Windows 上“置顶/分层窗口 + 自绘”的首次绘制可能慢数秒；不透明无边框窗口最快最稳。
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAutoFillBackground(False)
        self.setFixedSize(WIDTH, HEIGHT)
        self._pct = 0.0
        self._msg = "正在启动…"
        self._version = version
        self._t0 = time.perf_counter()
        self._center()

    def _center(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.center().x() - WIDTH // 2, geo.center().y() - HEIGHT // 2)

    # ------------------------------------------------------------------
    def set_progress(self, pct: float, msg: str) -> None:
        """更新进度与阶段文字并立即重绘（不阻塞）。"""
        self._pct = max(0.0, min(100.0, float(pct)))
        self._msg = msg
        self.repaint()
        QApplication.processEvents()

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self._t0) * 1000.0

    # ------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 背景（不透明整窗填充）+ 1px 边框 + 顶部渐变装饰条
        p.fillRect(self.rect(), QColor("#1e1f22"))
        p.setPen(QPen(QColor("#3c3f41"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, WIDTH - 1, HEIGHT - 1))
        grad_top = QLinearGradient(0, 0, WIDTH, 0)
        grad_top.setColorAt(0.0, QColor("#3574f0"))
        grad_top.setColorAt(0.6, QColor("#4c9aff"))
        grad_top.setColorAt(1.0, QColor("#56b6c2"))
        p.fillRect(QRectF(0, 0, WIDTH, 5), grad_top)

        # 应用图标（绘制一个圆角方块 + "51"）
        icon_rect = QRectF(38, 40, 58, 58)
        icon_path = QPainterPath()
        icon_path.addRoundedRect(icon_rect, 13, 13)
        grad_icon = QLinearGradient(icon_rect.topLeft(), icon_rect.bottomRight())
        grad_icon.setColorAt(0.0, QColor("#3574f0"))
        grad_icon.setColorAt(1.0, QColor("#56b6c2"))
        p.fillPath(icon_path, grad_icon)
        p.setPen(QColor("#ffffff"))
        f_icon = QFont("Consolas", 20)
        f_icon.setBold(True)
        p.setFont(f_icon)
        p.drawText(icon_rect, int(Qt.AlignmentFlag.AlignCenter), "51")

        # 标题
        p.setPen(QColor(theme.TEXT))
        f_title = QFont("Microsoft YaHei UI", 20)
        f_title.setBold(True)
        p.setFont(f_title)
        p.drawText(QRectF(112, 42, WIDTH - 140, 34), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   "py51 Studio")
        p.setPen(QColor(theme.TEXT_MUTED))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        sub = "Python → STC 8051 单片机开发环境"
        if self._version:
            sub += "   v" + self._version
        p.drawText(QRectF(114, 78, WIDTH - 140, 22), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), sub)

        # 功能标签
        p.setPen(QColor(theme.TEXT_MUTED))
        p.setFont(QFont("Consolas", 9))
        p.drawText(QRectF(40, 128, WIDTH - 80, 20), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   "编辑 · 编译 HEX · 内置仿真 · 串口烧录 · 芯片库 175 型号")

        # 进度条
        bar = QRectF(40, 196, WIDTH - 80, 8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2b2d30"))
        p.drawRoundedRect(bar, 4, 4)
        fill_w = bar.width() * self._pct / 100.0
        if fill_w > 0.5:
            fill = QRectF(bar.x(), bar.y(), max(fill_w, 8.0), bar.height())
            grad = QLinearGradient(bar.topLeft(), bar.topRight())
            grad.setColorAt(0.0, QColor("#3574f0"))
            grad.setColorAt(1.0, QColor("#56b6c2"))
            p.setBrush(grad)
            p.drawRoundedRect(fill, 4, 4)

        # 状态文字 + 百分比
        p.setPen(QColor(theme.TEXT))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        p.drawText(QRectF(40, 214, WIDTH - 130, 24), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   self._msg)
        p.setPen(QColor(theme.ACCENT))
        p.setFont(QFont("Consolas", 10))
        p.drawText(QRectF(WIDTH - 130, 214, 90, 24), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   "%d%%" % int(self._pct))

        # 底部提示
        p.setPen(QColor("#6b7078"))
        p.setFont(QFont("Microsoft YaHei UI", 8))
        p.drawText(QRectF(40, 250, WIDTH - 80, 20), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   "首次启动需要加载 Qt 图形库与芯片库，请稍候…")
        p.end()
