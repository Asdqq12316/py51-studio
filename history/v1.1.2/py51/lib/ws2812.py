"""WS2812 / WS2812B 可寻址 RGB 灯珠（单线位模拟，最多 32 颗）。"""
from machine import Pin
from time import sleep_us

_pin = 0
_n = 0
_buf = bytearray(96)


def init(pin, count):
    """初始化数据引脚与灯珠数量（最多 32）。"""
    global _pin, _n
    _pin = Pin(pin)
    _pin.value(0)
    if count > 32:
        count = 32
    if count < 0:
        count = 0
    _n = count
    return 0


def set_pixel(i, r, g, b):
    """设置第 i 颗灯珠的 RGB 颜色（0~255）。"""
    if i < 0 or i >= _n:
        return 0
    off = i * 3
    _buf[off] = g & 0xFF
    _buf[off + 1] = r & 0xFF
    _buf[off + 2] = b & 0xFF
    return 0


def fill(r, g, b):
    """所有灯珠填充同一颜色。"""
    i = 0
    while i < _n:
        set_pixel(i, r, g, b)
        i += 1
    return 0


def _send_byte(v):
    i = 7
    while i >= 0:
        if (v >> i) & 1:
            _pin.value(1)
            sleep_us(1)
            _pin.value(0)
            sleep_us(2)
        else:
            _pin.value(1)
            sleep_us(1)
            _pin.value(0)
            sleep_us(1)
        i -= 1


def show():
    """把颜色缓冲发送到灯珠。"""
    i = 0
    total = _n * 3
    while i < total:
        _send_byte(_buf[i])
        i += 1
    _pin.value(0)
    sleep_us(80)
    return 0
