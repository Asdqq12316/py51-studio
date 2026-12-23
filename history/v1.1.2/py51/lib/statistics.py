"""统计工具：对常量整数序列求总和、均值、极差、中位数（编译期求值）。"""


def total(seq):
    """求和。"""
    s = 0
    i = 0
    n = len(seq)
    while i < n:
        s = s + seq[i]
        i += 1
    return s


def mean(seq):
    """平均值（整数，向下取整）。"""
    n = len(seq)
    if n == 0:
        return 0
    return total(seq) // n


def min_of(seq):
    """最小值。"""
    best = seq[0]
    i = 1
    n = len(seq)
    while i < n:
        if seq[i] < best:
            best = seq[i]
        i += 1
    return best


def max_of(seq):
    """最大值。"""
    best = seq[0]
    i = 1
    n = len(seq)
    while i < n:
        if seq[i] > best:
            best = seq[i]
        i += 1
    return best


def span(seq):
    """极差（最大值 - 最小值）。"""
    return max_of(seq) - min_of(seq)


def median(seq):
    """中位数（整数）。"""
    r = sorted(seq)
    n = len(r)
    if n == 0:
        return 0
    if n % 2 == 1:
        return r[n // 2]
    return (r[n // 2 - 1] + r[n // 2]) // 2


def clamp_mean(seq, lo, hi):
    """平均值并限制在 [lo, hi]。"""
    v = mean(seq)
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v
