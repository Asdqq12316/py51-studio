"""TM1637 四位七段数码管驱动（两线接口）。"""
from machine import Pin
from time import sleep_us

_clk = 0
_dio = 0
_bright = 0x88
SEG = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)


def init(clk, dio):
    """初始化 CLK、DIO 引脚。"""
    global _clk, _dio
    _clk = Pin(clk)
    _dio = Pin(dio)
    _clk.value(1)
    _dio.value(1)
    return 0


def _start():
    _clk.value(1)
    _dio.value(1)
    sleep_us(5)
    _dio.value(0)
    sleep_us(5)


def _stop():
    _clk.value(0)
    _dio.value(0)
    sleep_us(5)
    _clk.value(1)
    sleep_us(5)
    _dio.value(1)
    sleep_us(5)


def _write_byte(b):
    i = 0
    while i < 8:
        _clk.value(0)
        if b & 1:
            _dio.value(1)
        else:
            _dio.value(0)
        sleep_us(2)
        _clk.value(1)
        sleep_us(2)
        b = b >> 1
        i += 1
    _clk.value(0)
    _dio.value(1)
    sleep_us(2)
    _clk.value(1)
    sleep_us(2)
    _clk.value(0)


def brightness(level):
    """设置亮度 0~7。"""
    global _bright
    if level < 0:
        level = 0
    if level > 7:
        level = 7
    _bright = 0x88 | level
    return 0


def clear():
    """熄灭全部数码管。"""
    _start()
    _write_byte(0xC0)
    i = 0
    while i < 4:
        _write_byte(0x00)
        i += 1
    _stop()
    _start()
    _write_byte(_bright)
    _stop()
    return 0


def seg_of(n):
    """数字 0~9 对应的七段码。"""
    if n < 0 or n > 9:
        return 0
    return SEG[n]


def show_digits(a, b, c, d):
    """直接显示 4 位七段码（0x00~0xFF）。"""
    _start()
    _write_byte(0xC0)
    _write_byte(a & 0xFF)
    _write_byte(b & 0xFF)
    _write_byte(c & 0xFF)
    _write_byte(d & 0xFF)
    _stop()
    _start()
    _write_byte(_bright)
    _stop()
    return 0


def show_number(v):
    """显示 0~9999 的整数（不补零）。"""
    if v < 0:
        v = 0
    if v > 9999:
        v = 9999
    a = 0
    b = 0
    c = 0
    if v >= 1000:
        a = seg_of(v // 1000)
        v = v % 1000
    if v >= 100:
        b = seg_of(v // 100)
        v = v % 100
    if v >= 10:
        c = seg_of(v // 10)
        v = v % 10
    d = seg_of(v)
    return show_digits(a, b, c, d)
