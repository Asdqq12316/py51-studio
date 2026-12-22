"""查找工具：常量序列查找（编译期求值）。"""


def index(seq, value):
    """返回值在常量序列中的下标，找不到返回 -1。"""
    i = 0
    n = len(seq)
    while i < n:
        if seq[i] == value:
            return i
        i += 1
    return -1


def contains(seq, value):
    """值是否在常量序列中，返回 1/0。"""
    if index(seq, value) >= 0:
        return 1
    return 0


def count(seq, value):
    """值在常量序列中出现的次数。"""
    c = 0
    i = 0
    n = len(seq)
    while i < n:
        if seq[i] == value:
            c += 1
        i += 1
    return c


def max_of(seq):
    """常量序列最大值。"""
    best = seq[0]
    i = 1
    n = len(seq)
    while i < n:
        if seq[i] > best:
            best = seq[i]
        i += 1
    return best


def min_of(seq):
    """常量序列最小值。"""
    best = seq[0]
    i = 1
    n = len(seq)
    while i < n:
        if seq[i] < best:
            best = seq[i]
        i += 1
    return best
