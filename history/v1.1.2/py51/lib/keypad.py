"""4x4 矩阵键盘扫描（8 个 GPIO）。"""
from machine import Pin

_r0 = 0
_r1 = 0
_r2 = 0
_r3 = 0
_c0 = 0
_c1 = 0
_c2 = 0
_c3 = 0


def init(r1, r2, r3, r4, c1, c2, c3, c4):
    """初始化 4 行 + 4 列引脚。"""
    global _r0, _r1, _r2, _r3, _c0, _c1, _c2, _c3
    _r0 = Pin(r1)
    _r1 = Pin(r2)
    _r2 = Pin(r3)
    _r3 = Pin(r4)
    _c0 = Pin(c1)
    _c1 = Pin(c2)
    _c2 = Pin(c3)
    _c3 = Pin(c4)
    _r0.value(1)
    _r1.value(1)
    _r2.value(1)
    _r3.value(1)
    _c0.value(1)
    _c1.value(1)
    _c2.value(1)
    _c3.value(1)
    return 0


def _set_row(i, v):
    if i == 0:
        _r0.value(v)
    elif i == 1:
        _r1.value(v)
    elif i == 2:
        _r2.value(v)
    else:
        _r3.value(v)


def _read_col(j):
    if j == 0:
        return _c0.value()
    if j == 1:
        return _c1.value()
    if j == 2:
        return _c2.value()
    return _c3.value()


def scan():
    """扫描一次，返回按键编号 0..15（行*4+列），无按键返回 -1。"""
    r = 0
    while r < 4:
        _set_row(r, 0)
        c = 0
        while c < 4:
            if _read_col(c) == 0:
                _set_row(r, 1)
                return r * 4 + c
            c += 1
        _set_row(r, 1)
        r += 1
    return -1
