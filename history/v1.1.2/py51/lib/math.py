"""整数数学工具（py51 运行时为 16 位有符号整数，不提供浮点）。

所有函数都是纯函数：参数为常量时会在编译期直接算好，参数为变量时在运行时计算。
"""


def isqrt(n):
    """整数平方根（向下取整）。"""
    if n <= 0:
        return 0
    x = n
    y = (x + 1) // 2
    while y < x:
        x = y
        y = (x + n // x) // 2
    return x


def gcd(a, b):
    """最大公约数。"""
    if a < 0:
        a = -a
    if b < 0:
        b = -b
    while b != 0:
        t = a % b
        a = b
        b = t
    return a


def lcm(a, b):
    """最小公倍数。"""
    if a == 0 or b == 0:
        return 0
    if a < 0:
        a = -a
    if b < 0:
        b = -b
    return a // gcd(a, b) * b


def clamp(x, lo, hi):
    """把 x 限制在 [lo, hi] 范围内。"""
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


def sign(x):
    """符号函数：负数返回 -1，0 返回 0，正数返回 1。"""
    if x < 0:
        return -1
    if x > 0:
        return 1
    return 0


def muldiv(a, b, c):
    """计算 a*b//c（a、b 为非负整数，c>0），中间乘积按 32 位处理，避免 16 位溢出。"""
    if c <= 0 or a < 0 or b < 0:
        return 0
    a0 = a & 255
    a1 = (a >> 8) & 255
    b0 = b & 255
    b1 = (b >> 8) & 255
    lo = a0 * b0
    mid = a0 * b1 + a1 * b0 + (lo >> 8)
    hi = a1 * b1 + (mid >> 8)
    lo = (lo & 255) | ((mid & 255) << 8)
    q = 0
    r = 0
    for i in range(32):
        if i < 16:
            bit = (hi >> (15 - i)) & 1
        else:
            bit = (lo >> (31 - i)) & 1
        r = (r << 1) | bit
        q = q << 1
        if r >= c:
            r = r - c
            q = q | 1
    return q


def muldiv_s(a, b, c):
    """带符号的 a*b//c（c>0），中间乘积按 32 位处理。"""
    if c <= 0:
        return 0
    neg = 0
    if a < 0:
        a = -a
        neg = 1 - neg
    if b < 0:
        b = -b
        neg = 1 - neg
    r = muldiv(a, b, c)
    if neg:
        return -r
    return r


def map_range(x, in_min, in_max, out_min, out_max):
    """把 [in_min, in_max] 线性映射到 [out_min, out_max]（整数运算，向下取整）。"""
    if in_max == in_min:
        return out_min
    return out_min + muldiv_s(x - in_min, out_max - out_min, in_max - in_min)


def lerp(a, b, t):
    """按 Q8.8 权重 t（0..256）在 a、b 之间线性插值。"""
    d = b - a
    if d < 0:
        return a - muldiv(-d, t, 256)
    return a + muldiv(d, t, 256)


def abs_diff(a, b):
    """两数之差的绝对值。"""
    if a >= b:
        return a - b
    return b - a


def min3(a, b, c):
    """三个数中的最小值。"""
    m = a
    if b < m:
        m = b
    if c < m:
        m = c
    return m


def max3(a, b, c):
    """三个数中的最大值。"""
    m = a
    if b > m:
        m = b
    if c > m:
        m = c
    return m


def pow_mod(base, exp, mod):
    """快速幂取模：返回 base**exp % mod。"""
    if mod <= 0:
        return 0
    result = 1
    base = base % mod
    while exp > 0:
        if exp & 1:
            result = result * base % mod
        base = base * base % mod
        exp = exp >> 1
    return result
