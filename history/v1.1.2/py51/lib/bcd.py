"""BCD（二进制编码十进制）转换工具。"""


def to_bcd(n):
    """0..99 的整数转 BCD 字节。"""
    if n < 0:
        n = 0
    return ((n // 10) << 4) | (n % 10)


def from_bcd(b):
    """BCD 字节转整数（忽略高 4 位中的非法位）。"""
    return ((b >> 4) & 15) * 10 + (b & 15)


def bcd_add(a, b):
    """两个 BCD 字节相加（结果按 0..99 回绕）。"""
    s = from_bcd(a) + from_bcd(b)
    if s > 99:
        s = s - 100
    return to_bcd(s)


def to_bcd16(n):
    """0..9999 的整数转 16 位压缩 BCD。"""
    if n < 0:
        n = 0
    if n > 9999:
        n = n % 10000
    return (to_bcd(n // 100) << 8) | to_bcd(n % 100)


def from_bcd16(v):
    """16 位压缩 BCD 转整数。"""
    return from_bcd((v >> 8) & 0xFF) * 100 + from_bcd(v & 0xFF)
