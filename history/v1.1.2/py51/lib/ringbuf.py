"""固定 64 字节环形缓冲区（基于 bytearray，可在运行时读写）。"""

SIZE = 64
_buf = bytearray(64)
_head = 0
_tail = 0
_count = 0


def clear():
    """清空缓冲区。"""
    global _head, _tail, _count
    _head = 0
    _tail = 0
    _count = 0


def push(value):
    """写入一个字节（0..255）；缓冲区满返回 0，成功返回 1。"""
    global _head, _count
    if _count >= SIZE:
        return 0
    _buf[_head] = value & 0xFF
    _head = (_head + 1) % SIZE
    _count += 1
    return 1


def pop():
    """取出最早写入的字节；缓冲区空返回 -1。"""
    global _tail, _count
    if _count <= 0:
        return -1
    v = _buf[_tail]
    _tail = (_tail + 1) % SIZE
    _count -= 1
    return v


def peek():
    """查看最早写入的字节但不出队；空返回 -1。"""
    if _count <= 0:
        return -1
    return _buf[_tail]


def count():
    """当前元素个数。"""
    return _count


def capacity():
    """缓冲区容量（字节）。"""
    return SIZE


def free():
    """剩余可写空间（字节）。"""
    return SIZE - _count
