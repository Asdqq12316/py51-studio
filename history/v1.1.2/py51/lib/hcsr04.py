"""HC-SR04 超声波测距模块。"""
from machine import Pin
from time import sleep_us

_trig = 0
_echo = 0


def init(trig, echo):
    """初始化触发与回波引脚。"""
    global _trig, _echo
    _trig = Pin(trig)
    _echo = Pin(echo)
    _trig.value(0)
    _echo.value(0)
    return 0


def read_cm():
    """测距，返回厘米；超时返回 -1。"""
    _trig.value(1)
    sleep_us(10)
    _trig.value(0)
    n = 0
    while _echo.value() == 0:
        n += 1
        if n > 20000:
            return -1
    n = 0
    while _echo.value() == 1:
        n += 1
        if n > 20000:
            return -1
    return n // 58
