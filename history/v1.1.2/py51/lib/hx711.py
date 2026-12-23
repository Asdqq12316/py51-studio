"""HX711 称重传感器 24 位 ADC（两线接口）。"""
from machine import Pin
from time import sleep_us
from math import muldiv_s

_dt = 0
_sck = 0
_offset = 0
_scale = 1


def init(dt, sck):
    """初始化数据脚 DT 与时钟脚 SCK。"""
    global _dt, _sck
    _dt = Pin(dt)
    _sck = Pin(sck)
    _sck.value(0)
    return 0


def _wait_ready(limit):
    n = 0
    while _dt.value() != 0:
        n += 1
        if n > limit:
            return 0
    return 1


def read_raw():
    """读取 24 位原始值（截断为 16 位有符号）；未就绪返回 0。"""
    if _wait_ready(30000) == 0:
        return 0
    v = 0
    i = 0
    while i < 24:
        _sck.value(1)
        sleep_us(1)
        v = v << 1
        if _dt.value():
            v = v | 1
        _sck.value(0)
        sleep_us(1)
        i += 1
    _sck.value(1)
    sleep_us(1)
    _sck.value(0)
    v = v & 0xFFFF
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def set_offset(v):
    """设置零点偏移。"""
    global _offset
    _offset = v
    return 0


def set_scale(v):
    """设置比例系数（每单位对应的原始值）。"""
    global _scale
    _scale = v
    return 0


def read():
    """返回 (原始值 - 零点) * 100 / 比例 的整数结果。"""
    raw = read_raw() - _offset
    if _scale == 0:
        return 0
    return muldiv_s(raw, 100, _scale)
