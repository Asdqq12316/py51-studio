"""十六进制工具：整数与十六进制字符串互转（字符串在编译期求值）。"""
DIGITS = "0123456789ABCDEF"


def to_hex(v, width):
    """把整数格式化为 width 位大写十六进制字符串。"""
    v = v & 0xFFFF
    out = ""
    i = 0
    while i < width:
        shift = (width - 1 - i) * 4
        out = out + DIGITS[(v >> shift) & 0x0F]
        i += 1
    return out


def hex_byte(b):
    """1 字节 → 2 位十六进制字符串。"""
    return to_hex(b & 0xFF, 2)


def hex16(v):
    """16 位整数 → 4 位十六进制字符串。"""
    return to_hex(v & 0xFFFF, 4)


def from_hex(text):
    """十六进制字符串 → 整数。"""
    v = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        d = DIGITS.find(ch.upper())
        if d < 0:
            d = 0
        v = (v << 4) | d
        i += 1
    return v & 0xFFFF


def nibble(ch):
    """单个十六进制字符 → 0..15，非法返回 -1。"""
    return DIGITS.find(ch.upper())


def char_of(d):
    """0..15 → 对应十六进制字符。"""
    if d < 0 or d > 15:
        return "0"
    return DIGITS[d]
