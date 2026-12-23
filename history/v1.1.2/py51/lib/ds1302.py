"""DS1302 实时时钟（三线接口）。"""
from machine import Pin
from time import sleep_us

_clk = 0
_dat = 0
_rst = 0


def init(clk, dat, rst):
    """初始化 CLK、DAT、RST 引脚。"""
    global _clk, _dat, _rst
    _clk = Pin(clk)
    _dat = Pin(dat)
    _rst = Pin(rst)
    _clk.value(0)
    _rst.value(0)
    return 0


def _write_byte(b):
    i = 0
    while i < 8:
        if b & 1:
            _dat.value(1)
        else:
            _dat.value(0)
        sleep_us(2)
        _clk.value(1)
        sleep_us(2)
        _clk.value(0)
        b = b >> 1
        i += 1


def _read_byte():
    v = 0
    i = 0
    while i < 8:
        v = v >> 1
        if _dat.value():
            v = v | 0x80
        _clk.value(1)
        sleep_us(2)
        _clk.value(0)
        sleep_us(2)
        i += 1
    return v & 0xFF


def write_reg(reg, val):
    """写寄存器 reg（0x80~0x8D 为写地址）。"""
    _rst.value(1)
    sleep_us(2)
    _write_byte((reg & 0x7F) | 0x80)
    _write_byte(val & 0xFF)
    _rst.value(0)
    sleep_us(2)
    return 0


def read_reg(reg):
    """读寄存器 reg（0x81~0x8D 为读地址）。"""
    _rst.value(1)
    sleep_us(2)
    _write_byte((reg & 0x7F) | 0x81)
    v = _read_byte()
    _rst.value(0)
    sleep_us(2)
    return v & 0xFF


def _bcd(v):
    return ((v >> 4) * 10) + (v & 0x0F)


def _to_bcd(v):
    return ((v // 10) << 4) | (v % 10)


def seconds():
    return _bcd(read_reg(0x80) & 0x7F)


def minutes():
    return _bcd(read_reg(0x82) & 0x7F)


def hours():
    return _bcd(read_reg(0x84) & 0x3F)


def day():
    return _bcd(read_reg(0x86) & 0x3F)


def month():
    return _bcd(read_reg(0x88) & 0x1F)


def year():
    return _bcd(read_reg(0x8C)) + 2000


def set_time(h, m, s):
    write_reg(0x8C, _to_bcd(h))
    write_reg(0x8A, _to_bcd(m))
    write_reg(0x88, _to_bcd(s))
    return 0
