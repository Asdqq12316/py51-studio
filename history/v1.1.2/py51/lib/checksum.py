"""校验和工具：XOR / 累加和 / Fletcher-16 / LRC。"""


def xor8_step(acc, byte):
    """逐字节更新 XOR 校验。"""
    return (acc ^ byte) & 0xFF


def sum8_step(acc, byte):
    """逐字节更新累加和校验。"""
    return (acc + byte) & 0xFF


def xor8(text):
    """常量字符串的 XOR 校验（8 位）。"""
    v = 0
    i = 0
    n = len(text)
    while i < n:
        v = (v ^ ord(text[i])) & 0xFF
        i += 1
    return v


def sum8(text):
    """常量字符串的累加和校验（8 位）。"""
    v = 0
    i = 0
    n = len(text)
    while i < n:
        v = (v + ord(text[i])) & 0xFF
        i += 1
    return v


def lrc(text):
    """LRC 纵向冗余校验（累加和取反加一）。"""
    v = 0
    i = 0
    n = len(text)
    while i < n:
        v = (v + ord(text[i])) & 0xFF
        i += 1
    return (256 - v) & 0xFF


def fletcher16(text):
    """常量字符串的 Fletcher-16 校验。"""
    a = 0
    b = 0
    i = 0
    n = len(text)
    while i < n:
        a = (a + ord(text[i])) % 255
        b = (b + a) % 255
        i += 1
    return (b << 8) | a
