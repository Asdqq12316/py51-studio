"""NEC 红外遥控接收（一体化接收头，低电平有效）。"""
from machine import Pin

_pin = 0


def init(pin):
    """初始化红外接收引脚。"""
    global _pin
    _pin = Pin(pin)
    _pin.value(1)
    return 0


def _pulse_in(level, limit):
    n = 0
    while _pin.value() != level:
        n += 1
        if n > limit:
            return limit + 1
    return n


def read_cmd():
    """阻塞读取一帧 NEC 遥控码，返回 8 位命令字；超时返回 -1。"""
    n = 0
    while _pin.value() == 1:
        n += 1
        if n > 60000:
            return -1
    n = 0
    while _pin.value() == 0:
        n += 1
        if n > 20000:
            return -1
    n = 0
    while _pin.value() == 1:
        n += 1
        if n > 20000:
            return -1
    cmd = 0
    i = 0
    while i < 32:
        _pulse_in(0, 3000)
        hi = _pulse_in(1, 3000)
        if hi > 3000:
            return -1
        b = 0
        if hi > 80:
            b = 1
        if i >= 16 and i < 24:
            cmd = (cmd >> 1) | (b << 7)
        i += 1
    return cmd & 0xFF
