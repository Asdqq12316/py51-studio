"""旋转编码器（A/B 相）读取。"""
from machine import Pin

_a = 0
_b = 0
_last = 0
_pos = 0


def init(pa, pb):
    """初始化 A、B 相引脚。"""
    global _a, _b, _last, _pos
    _a = Pin(pa)
    _b = Pin(pb)
    _last = (_a.value() << 1) | _b.value()
    _pos = 0
    return 0


def update():
    """扫描一次，返回位置增量（-1 / 0 / 1）。"""
    global _last, _pos
    cur = (_a.value() << 1) | _b.value()
    delta = 0
    if cur != _last:
        if _last == 0 and cur == 2:
            delta = 1
        elif _last == 2 and cur == 3:
            delta = 1
        elif _last == 3 and cur == 1:
            delta = 1
        elif _last == 1 and cur == 0:
            delta = 1
        elif _last == 0 and cur == 1:
            delta = -1
        elif _last == 1 and cur == 3:
            delta = -1
        elif _last == 3 and cur == 2:
            delta = -1
        elif _last == 2 and cur == 0:
            delta = -1
        _last = cur
        _pos += delta
    return delta


def position():
    """当前位置计数。"""
    return _pos


def reset():
    """位置清零。"""
    global _pos
    _pos = 0
    return 0
