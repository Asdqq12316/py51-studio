"""生成应用图标 assets/py51.ico（多尺寸 PNG 压缩 ICO）与 assets/py51.png。

运行： python tools/make_icon.py
"""
from __future__ import annotations

import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "assets")
SIZES = [16, 24, 32, 48, 64, 128, 256]


def render(size: int = 256) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    s = size / 256.0

    # 圆角渐变底板
    rect = QRectF(10 * s, 10 * s, 236 * s, 236 * s)
    path = QPainterPath()
    path.addRoundedRect(rect, 52 * s, 52 * s)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#3574f0"))
    grad.setColorAt(0.55, QColor("#4c9aff"))
    grad.setColorAt(1.0, QColor("#56b6c2"))
    p.fillPath(path, grad)

    # 内侧高光描边
    p.setPen(QPen(QColor(255, 255, 255, 46), max(1.0, 4 * s)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    inner = QPainterPath()
    inner.addRoundedRect(QRectF(20 * s, 20 * s, 216 * s, 216 * s), 44 * s, 44 * s)
    p.drawPath(inner)

    # 芯片引脚装饰（左右各 3 条）
    p.setPen(QPen(QColor(255, 255, 255, 210), max(1.5, 11 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for i in range(3):
        y = (92 + i * 36) * s
        p.drawLine(QPointF(6 * s, y), QPointF(34 * s, y))
        p.drawLine(QPointF(222 * s, y), QPointF(250 * s, y))

    # "51" 字样
    font = QFont("Microsoft YaHei UI")
    font.setBold(True)
    font.setPixelSize(int(118 * s))
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(0, 8 * s, 256 * s, 220 * s), int(Qt.AlignmentFlag.AlignCenter), "51")

    # 底部 "PY" 小标
    font2 = QFont("Consolas")
    font2.setBold(True)
    font2.setPixelSize(int(40 * s))
    p.setFont(font2)
    p.setPen(QColor(255, 255, 255, 215))
    p.drawText(QRectF(0, 172 * s, 256 * s, 44 * s), int(Qt.AlignmentFlag.AlignCenter), "PY")
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def write_ico(path: str, images) -> None:
    """images: [(size, png_bytes)]，生成 PNG 压缩条目的 ICO 文件。"""
    n = len(images)
    header = struct.pack("<HHH", 0, 1, n)
    entries = b""
    data = b""
    offset = 6 + 16 * n
    for size, png in images:
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        data += png
    with open(path, "wb") as fh:
        fh.write(header + entries + data)


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    master = render(256)
    png_path = os.path.join(OUT_DIR, "py51.png")
    master.save(png_path, "PNG")
    images = []
    for size in SIZES:
        scaled = master if size == 256 else master.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                                           Qt.TransformationMode.SmoothTransformation)
        images.append((size, png_bytes(scaled)))
    ico_path = os.path.join(OUT_DIR, "py51.ico")
    write_ico(ico_path, images)
    print("已生成:", png_path, "(%d bytes)" % os.path.getsize(png_path))
    print("已生成:", ico_path, "(%d bytes, 尺寸 %s)" % (os.path.getsize(ico_path), SIZES))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
