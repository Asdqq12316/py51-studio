"""排序工具：运行时字节缓冲排序 + 编译期常量序列排序。"""
_buf = bytearray(32)
_n = 0


def clear():
    """清空缓冲。"""
    global _n
    _n = 0
    return 0


def add(v):
    """向缓冲追加一个 0~255 的数；缓冲满（32 个）返回 0。"""
    global _n
    if _n >= 32:
        return 0
    _buf[_n] = v & 0xFF
    _n += 1
    return 1


def set(i, v):
    """修改缓冲第 i 个元素。"""
    if i < 0 or i >= _n:
        return 0
    _buf[i] = v & 0xFF
    return 1


def get(i):
    """读取缓冲第 i 个元素；越界返回 -1。"""
    if i < 0 or i >= _n:
        return -1
    return _buf[i]


def count():
    """缓冲内元素个数。"""
    return _n


def run():
    """对缓冲执行插入排序（升序）。"""
    i = 1
    while i < _n:
        key = _buf[i]
        j = i - 1
        while j >= 0 and _buf[j] > key:
            _buf[j + 1] = _buf[j]
            j -= 1
        _buf[j + 1] = key
        i += 1
    return 0


def asc(seq):
    """返回升序排序后的列表（常量序列在编译期完成）。"""
    return sorted(seq)


def desc(seq):
    """返回降序排序后的列表（常量序列在编译期完成）。"""
    r = sorted(seq)
    out = []
    i = len(r) - 1
    while i >= 0:
        out = out + [r[i]]
        i -= 1
    return out
