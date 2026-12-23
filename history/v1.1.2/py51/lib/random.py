"""伪随机数（16 位线性同余发生器，可设种子复现）。"""

_seed = 1


def seed(s):
    """设置随机种子（0 会被替换为 1）。"""
    global _seed
    _seed = s & 0xFFFF
    if _seed == 0:
        _seed = 1


def _next():
    global _seed
    _seed = (_seed * 25173 + 13849) & 0xFFFF
    return _seed


def randint(a, b):
    """返回 [a, b] 内的随机整数（含端点）。"""
    if b <= a:
        return a
    return a + _next() % (b - a + 1)


def randrange(n):
    """返回 [0, n-1] 内的随机整数。"""
    if n <= 1:
        return 0
    return _next() % n


def getrandbits(n):
    """返回 n 位随机无符号整数（n 为 1..15）。"""
    if n <= 0:
        return 0
    if n > 15:
        n = 15
    return _next() & ((1 << n) - 1)


def randbool():
    """随机返回 0 或 1。"""
    return _next() & 1
