"""软件串口发送（任意 GPIO 引脚，8N1）。"""
from time import sleep_us
from math import muldiv

_pin = 0
_bit_us = 104


def init(pin, baud):
    """初始化软件串口发送引脚与波特率。"""
    global _pin, _bit_us
    _pin = pin
    if baud <= 0:
        baud = 9600
    _bit_us = muldiv(1000, 1000, baud)
    _pin.value(1)


def write_byte(b):
    """发送 1 字节。"""
    _pin.value(0)
    sleep_us(_bit_us)
    i = 0
    while i < 8:
        if (b >> i) & 1:
            _pin.value(1)
        else:
            _pin.value(0)
        sleep_us(_bit_us)
        i += 1
    _pin.value(1)
    sleep_us(_bit_us)
    return 0


def _putc(code):
    """发送 1 个字符编码（由 write("文本") 在编译期逐字符展开调用）。"""
    return write_byte(code)


def write(s):
    """发送常量字符串，例如 softuart.write("Hi")。"""
    return 0
