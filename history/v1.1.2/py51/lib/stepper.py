"""步进电机（28BYJ-48 + ULN2003 四相驱动）。"""
from machine import Pin
from time import sleep_ms

_p0 = 0
_p1 = 0
_p2 = 0
_p3 = 0
_phase = 0


def init(in1, in2, in3, in4):
    """初始化四相控制引脚。"""
    global _p0, _p1, _p2, _p3
    _p0 = Pin(in1)
    _p1 = Pin(in2)
    _p2 = Pin(in3)
    _p3 = Pin(in4)
    release()
    return 0


def _out(a, b, c, d):
    _p0.value(a)
    _p1.value(b)
    _p2.value(c)
    _p3.value(d)


def release():
    """释放线圈（停止供电）。"""
    _out(0, 0, 0, 0)
    return 0


def step_once(direction):
    """走半步（direction=1 正转，-1 反转）。"""
    global _phase
    if direction >= 0:
        _phase = (_phase + 1) & 7
    else:
        _phase = (_phase - 1) & 7
    p = _phase >> 1
    if p == 0:
        _out(1, 0, 0, 1)
    elif p == 1:
        _out(1, 0, 0, 0)
    elif p == 2:
        _out(1, 1, 0, 0)
    elif p == 3:
        _out(0, 1, 0, 0)
    elif p == 4:
        _out(0, 1, 1, 0)
    elif p == 5:
        _out(0, 0, 1, 0)
    elif p == 6:
        _out(0, 0, 1, 1)
    else:
        _out(0, 0, 0, 1)
    return 0


def step(steps, direction, delay_ms):
    """走 steps 步，每步间隔 delay_ms 毫秒。"""
    i = 0
    while i < steps:
        step_once(direction)
        sleep_ms(delay_ms)
        i += 1
    return 0
