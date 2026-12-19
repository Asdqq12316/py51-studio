"""芯片型号选择对话框：支持搜索、按系列分组、查看参数。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QVBoxLayout, QWidget)

from py51.devices import Device, all_devices, families, get as get_device


class ChipDialog(QDialog):
    def __init__(self, current: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("选择单片机型号")
        self.resize(760, 560)
        self.devices = all_devices()
        self.current_name = current
        self.selected: Optional[Device] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索型号或系列，例如：STC8H、STC89C52、8K64 …")
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.listw = QListWidget()
        self.listw.setSpacing(1)
        body.addWidget(self.listw, 5)

        right = QVBoxLayout()
        right.setSpacing(8)
        self.detail = QLabel("请选择左侧型号")
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.detail.setStyleSheet(
            "background:#1b1c1f; border:1px solid #3c3f41; border-radius:6px; padding:12px;"
            "font-family:Consolas,'Microsoft YaHei UI'; line-height:150%;")
        self.detail.setMinimumWidth(300)
        right.addWidget(self.detail, 1)
        body.addLayout(right, 3)
        root.addLayout(body, 1)

        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color:#8a8f98;")
        root.addWidget(self.count_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("选择")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.search.textChanged.connect(self.refresh)
        self.listw.currentItemChanged.connect(self.on_item_changed)
        self.listw.itemDoubleClicked.connect(lambda _i: self.accept())
        self.refresh()
        self._select_current()

    def _select_current(self) -> None:
        for i in range(self.listw.count()):
            item = self.listw.item(i)
            d = item.data(Qt.ItemDataRole.UserRole)
            if d is not None and d.name == self.current_name:
                self.listw.setCurrentItem(item)
                return

    def refresh(self) -> None:
        kw = self.search.text().strip().upper()
        self.selected = None
        self.listw.blockSignals(True)
        self.listw.clear()
        shown = 0
        for fam in families():
            items = [d for d in self.devices
                     if d.family == fam and (not kw or kw in d.name.upper() or kw in fam.upper())]
            if not items:
                continue
            header = QListWidgetItem("%s  ·  %d 个型号" % (fam, len(items)))
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setForeground(QColor("#6b7078"))
            header.setData(Qt.ItemDataRole.UserRole, None)
            self.listw.addItem(header)
            for d in items:
                suffix = ""
                if not d.supported:
                    suffix = "   [非8051内核]"
                elif d.uarts == 0:
                    suffix = "   [无串口]"
                text = "    %-20s  Flash %-5s  XRAM %d%s" % (
                    d.name, ("%dK" % (d.flash // 1024)) if d.flash % 1024 == 0 else "%.1fK" % (d.flash / 1024.0),
                    d.xram, suffix)
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, d)
                self.listw.addItem(item)
                shown += 1
        self.listw.blockSignals(False)
        self.count_label.setText("共 %d 个型号（其中 8051 内核可编译型号 %d 个）"
                                 % (len(self.devices), sum(1 for d in self.devices if d.supported)))
        if shown == 0:
            self.detail.setText("没有匹配的型号")
        self._select_current() if not kw else None

    def on_item_changed(self, current, _prev) -> None:
        if current is None:
            return
        d = current.data(Qt.ItemDataRole.UserRole)
        if d is None:
            return
        self.selected = d
        lines = [
            "<b style='font-size:13pt;color:#4c9aff'>%s</b>" % d.name,
            "<span style='color:#8a8f98'>%s 系列 · %s 内核</span>" % (d.family, d.core),
            "",
            "Flash：%s 字节" % format(d.flash, ","),
            "SRAM：%d 字节（idata 256 + XRAM %d）" % (d.ram_total, d.xram),
            "EEPROM：%s" % (format(d.eeprom, ",") + " 字节" if d.eeprom else "无/未标注"),
            "串口：%d 个" % d.uarts,
            "ADC：%s" % ("%d 通道" % d.adc if d.adc else "无"),
            "PWM：%s" % ("%d 路" % d.pwm if d.pwm else "无"),
            "定时器：%d 个" % d.timers,
            "默认时钟：%.4g MHz（%s）" % (d.clock_mhz, "12T" if d.mhz_12t else "1T"),
            "ISP 协议：%s" % ("STC89 经典协议（8N1）" if d.protocol == "stc89" else "STC12 增强协议（8E1）"),
            "型号 magic：%s" % ("0x%04X" % d.magic if d.magic else "未收录（烧录时自动识别）"),
        ]
        if d.note:
            lines += ["", "备注：%s" % d.note]
        if not d.supported:
            lines += ["", "<span style='color:#e06c75'><b>该型号为 80251 内核，不能用 8051 指令集编译，仅支持查看参数与串口烧录已有 HEX。</b></span>"]
        elif d.uarts == 0:
            lines += ["", "<span style='color:#e5c07b'>该型号没有硬件串口，print() 不可用。</span>"]
        self.detail.setText("<br>".join(lines))

    def accept(self) -> None:
        if self.selected is None:
            item = self.listw.currentItem()
            if item is not None:
                self.selected = item.data(Qt.ItemDataRole.UserRole)
        if self.selected is not None:
            super().accept()
