"""Q8.8 定点数工具（256 表示 1.0，支持 16 位整数范围内的定点乘除与三角函数）。

py51 没有浮点，需要小数运算时可用 Q8.8：例如 1.5 写作 384，0.25 写作 64。
"""
from math import muldiv, muldiv_s

ONE = 256
HALF = 128
PI = 804
HALF_PI = 402
TWO_PI = 1608
E = 696

# 0..90 度的 sin 值（Q8.8，四舍五入）
SIN_TABLE = (
    0, 4, 9, 13, 18, 22, 27, 31, 36, 40, 45, 49, 54, 58, 62, 67,
    71, 75, 80, 84, 88, 93, 97, 101, 105, 109, 113, 117, 121, 125, 129, 133,
    137, 141, 145, 149, 152, 156, 160, 163, 167, 170, 174, 177, 180, 184, 187, 190,
    193, 196, 199, 202, 205, 208, 211, 214, 217, 219, 222, 224, 227, 229, 232, 234,
    236, 238, 240, 242, 244, 246, 248, 250, 251, 253, 254, 255, 256, 256, 256, 256,
    256, 256, 256, 256, 256, 255, 254, 253, 251, 250, 248, 246, 244
)


def from_int(n):
    """整数转 Q8.8。"""
    return n * 256


def to_int(x):
    """Q8.8 转整数（向下取整）。"""
    return x // 256


def frac(x):
    """取 Q8.8 的小数部分（0..255）。"""
    return x & 255


def mul(a, b):
    """定点乘法：(a * b) / 256。"""
    neg = 0
    if a < 0:
        a = -a
        neg = 1
    if b < 0:
        b = -b
        neg = 1 - neg
    r = muldiv(a, b, 256)
    if neg:
        return -r
    return r


def div(a, b):
    """定点除法：(a * 256) / b；b 为 0 返回 0。"""
    if b == 0:
        return 0
    neg = 0
    if a < 0:
        a = -a
        neg = 1
    if b < 0:
        b = -b
        neg = 1 - neg
    r = muldiv(a, 256, b)
    if neg:
        return -r
    return r


def sqrt(x):
    """定点平方根（输入、输出均为 Q8.8）。"""
    if x <= 0:
        return 0
    # sqrt(x/256)*256 = sqrt(x*256)，用 32 位 muldiv 避免溢出
    return _isqrt32(x)


def _isqrt32(x):
    """计算 floor(sqrt(x * 256))，x 为 Q8.8。"""
    # 二分查找：结果在 0..4096 之间（对应 0..16.0）
    lo = 0
    hi = 4096
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if muldiv(mid, mid, 256) <= x:
            lo = mid
        else:
            hi = mid - 1
    return lo


def sin_deg(deg):
    """角度制正弦，返回 Q8.8（-256..256）。"""
    d = deg % 360
    if d <= 90:
        return SIN_TABLE[d]
    if d <= 180:
        return SIN_TABLE[180 - d]
    if d <= 270:
        return -SIN_TABLE[d - 180]
    return -SIN_TABLE[360 - d]


def cos_deg(deg):
    """角度制余弦，返回 Q8.8（-256..256）。"""
    return sin_deg(deg + 90)
