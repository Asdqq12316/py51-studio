"""定长整数队列（FIFO，容量 16 个 16 位有符号整数）。"""
SIZE = 16
_buf = bytearray(32)
_head = 0
_tail = 0
_count = 0


def clear():
    """清空队列。"""
    global _head, _tail, _count
    _head = 0
    _tail = 0
    _count = 0
    return 0


def push(v):
    """入队；队列满返回 0，成功返回 1。"""
    global _tail, _count
    if _count >= 16:
        return 0
    off = _tail << 1
    _buf[off] = v & 0xFF
    _buf[off + 1] = (v >> 8) & 0xFF
    _tail = (_tail + 1) & 15
    _count += 1
    return 1


def pop():
    """出队；队列空返回 -1。"""
    global _head, _count
    if _count == 0:
        return -1
    off = _head << 1
    v = _buf[off] | (_buf[off + 1] << 8)
    _head = (_head + 1) & 15
    _count -= 1
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def front():
    """查看队首元素（不出队）；空队列返回 -1。"""
    if _count == 0:
        return -1
    off = _head << 1
    v = _buf[off] | (_buf[off + 1] << 8)
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def size():
    """当前元素个数。"""
    return _count


def empty():
    """队列为空返回 1，否则返回 0。"""
    if _count == 0:
        return 1
    return 0


def capacity():
    """队列容量。"""
    return 16
