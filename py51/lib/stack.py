"""定长整数栈（LIFO，容量 16 个 16 位有符号整数）。"""
SIZE = 16
_buf = bytearray(32)
_sp = 0


def clear():
    """清空栈。"""
    global _sp
    _sp = 0
    return 0


def push(v):
    """入栈；栈满返回 0，成功返回 1。"""
    global _sp
    if _sp >= 16:
        return 0
    off = _sp << 1
    _buf[off] = v & 0xFF
    _buf[off + 1] = (v >> 8) & 0xFF
    _sp += 1
    return 1


def pop():
    """出栈；栈空返回 -1。"""
    global _sp
    if _sp == 0:
        return -1
    _sp -= 1
    off = _sp << 1
    v = _buf[off] | (_buf[off + 1] << 8)
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def peek():
    """查看栈顶元素（不出栈）；空栈返回 -1。"""
    if _sp == 0:
        return -1
    off = (_sp - 1) << 1
    v = _buf[off] | (_buf[off + 1] << 8)
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def size():
    """当前元素个数。"""
    return _sp


def empty():
    """栈为空返回 1，否则返回 0。"""
    if _sp == 0:
        return 1
    return 0
