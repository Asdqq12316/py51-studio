"""MAX7219 LED 点阵 / 数码管驱动（三线接口）。"""
from machine import Pin
from time import sleep_us

_din = 0
_clk = 0
_cs = 0


def init(din, clk, cs):
    """初始化 DIN、CLK、CS 引脚。"""
    global _din, _clk, _cs
    _din = Pin(din)
    _clk = Pin(clk)
    _cs = Pin(cs)
    _cs.value(1)
    _clk.value(0)
    return 0


def _shift(b):
    i = 7
    while i >= 0:
        if (b >> i) & 1:
            _din.value(1)
        else:
            _din.value(0)
        _clk.value(1)
        sleep_us(2)
        _clk.value(0)
        sleep_us(2)
        i -= 1


def send(reg, val):
    """发送寄存器 reg 与数据 val。"""
    _cs.value(0)
    _shift(reg & 0xFF)
    _shift(val & 0xFF)
    _cs.value(1)
    return 0


def setup():
    """常用初始化：译码关闭、8 行扫描、正常显示。"""
    send(0x09, 0x00)
    send(0x0A, 0x03)
    send(0x0B, 0x07)
    send(0x0C, 0x01)
    send(0x0F, 0x00)
    return 0


def clear():
    """清空 8 行显示。"""
    i = 1
    while i <= 8:
        send(i, 0)
        i += 1
    return 0


def show_row(row, bits):
    """设置第 row 行（1~8）显示数据。"""
    if row < 1:
        row = 1
    if row > 8:
        row = 8
    send(row, bits & 0xFF)
    return 0


def shutdown(off):
    """关断（off=1）或恢复显示（off=0）。"""
    if off:
        send(0x0C, 0x00)
    else:
        send(0x0C, 0x01)
    return 0
