"""LCD1602 字符液晶（4 位并行接口，16x2）。

用法：
    import lcd1602
    lcd1602.init(7, 8, 9, 10, 11, 12)   # RS, EN, D4, D5, D6, D7
    lcd1602.print("Hello")
    lcd1602.print_at(1, 0, "World")
"""
from machine import Pin
from time import sleep_ms, sleep_us

_rs = 0
_en = 0
_d4 = 0
_d5 = 0
_d6 = 0
_d7 = 0


def init(rs, en, d4, d5, d6, d7):
    """初始化 4 位并行接口（RS、EN、D4~D7 引脚号）。"""
    global _rs, _en, _d4, _d5, _d6, _d7
    _rs = Pin(rs)
    _en = Pin(en)
    _d4 = Pin(d4)
    _d5 = Pin(d5)
    _d6 = Pin(d6)
    _d7 = Pin(d7)
    _rs.value(0)
    _en.value(0)
    sleep_ms(20)
    _write4(0x03)
    sleep_ms(5)
    _write4(0x03)
    sleep_us(150)
    _write4(0x03)
    _write4(0x02)
    command(0x28)
    command(0x0C)
    command(0x06)
    clear()
    return 0


def _pulse():
    _en.value(1)
    sleep_us(2)
    _en.value(0)
    sleep_us(50)


def _write4(nib):
    if nib & 1:
        _d4.value(1)
    else:
        _d4.value(0)
    if nib & 2:
        _d5.value(1)
    else:
        _d5.value(0)
    if nib & 4:
        _d6.value(1)
    else:
        _d6.value(0)
    if nib & 8:
        _d7.value(1)
    else:
        _d7.value(0)
    _pulse()


def command(c):
    """发送控制命令。"""
    _rs.value(0)
    _write4((c >> 4) & 0x0F)
    _write4(c & 0x0F)
    sleep_us(50)
    return 0


def data_byte(b):
    """发送 1 字节显示数据。"""
    _rs.value(1)
    _write4((b >> 4) & 0x0F)
    _write4(b & 0x0F)
    sleep_us(50)
    return 0


def clear():
    """清屏。"""
    command(0x01)
    sleep_ms(2)
    return 0


def home():
    """光标回到左上角。"""
    command(0x02)
    sleep_ms(2)
    return 0


def cursor(row, col):
    """移动光标到指定行/列（行 0~1，列 0~15）。"""
    if row == 0:
        addr = col
    else:
        addr = 0x40 + col
    command(0x80 | (addr & 0x7F))
    return 0


def display(on):
    """开/关显示。"""
    if on:
        command(0x0C)
    else:
        command(0x08)
    return 0


def _putc(code):
    """输出 1 个字符编码（由 print() 逐字符展开调用）。"""
    data_byte(code)
    return 0


def _putc_at(row, col, code):
    """在指定位置输出 1 个字符编码（由 print_at() 展开调用）。"""
    cursor(row, col)
    data_byte(code)
    return 0


def print(s):
    """在当前光标处显示常量字符串。"""
    return 0


def print_at(row, col, s):
    """在 (row, col) 处显示常量字符串。"""
    return 0
