"""运行时格式化输出（经 UART0 发送字符，不依赖字符串变量）。"""

from machine import UART

HEX = "0123456789ABCDEF"
_u = UART(0, 115200)


def write_hex_byte(b):
    """输出一个字节的两位十六进制（如 0A）。"""
    b = b & 0xFF
    _u.write(HEX[(b >> 4) & 15])
    _u.write(HEX[b & 15])


def write_hex16(v):
    """输出 16 位无符号十六进制（4 位，如 1A2B）。"""
    write_hex_byte((v >> 8) & 0xFF)
    write_hex_byte(v & 0xFF)


def write_bin8(b):
    """输出一个字节的 8 位二进制文本。"""
    b = b & 0xFF
    i = 7
    while i >= 0:
        if b & (1 << i):
            _u.write(49)
        else:
            _u.write(48)
        i -= 1


def write_uint(v):
    """输出 0..65535 的无符号十进制（以 16 位二补码解释 v）。"""
    if v < 0:
        # 16 位无符号值 = 65536 + v；用 65535 + v + 1 避免 65536 字面量溢出
        v = 65535 + v + 1
    if v >= 10000:
        _u.write(48 + v // 10000)
        v = v % 10000
        _u.write(48 + v // 1000)
        v = v % 1000
        _u.write(48 + v // 100)
        v = v % 100
        _u.write(48 + v // 10)
        _u.write(48 + v % 10)
    elif v >= 1000:
        _u.write(48 + v // 1000)
        v = v % 1000
        _u.write(48 + v // 100)
        v = v % 100
        _u.write(48 + v // 10)
        _u.write(48 + v % 10)
    elif v >= 100:
        _u.write(48 + v // 100)
        v = v % 100
        _u.write(48 + v // 10)
        _u.write(48 + v % 10)
    elif v >= 10:
        _u.write(48 + v // 10)
        _u.write(48 + v % 10)
    else:
        _u.write(48 + v)


def write_fixed(v, digits):
    """输出 Q8.8 定点数（digits 为小数位数 1..3），如 384 → 1.500。"""
    if v < 0:
        _u.write(45)
        v = -v
    ip = v >> 8
    fr = v & 255
    write_uint(ip)
    if digits <= 0:
        return
    _u.write(46)
    # 把小数部分换算为 3 位十进制：fr * 1000 / 256
    f = fr * 1000 // 256
    if digits == 1:
        _u.write(48 + f // 100)
    elif digits == 2:
        _u.write(48 + f // 100)
        _u.write(48 + (f // 10) % 10)
    else:
        _u.write(48 + f // 100)
        _u.write(48 + (f // 10) % 10)
        _u.write(48 + f % 10)


def newline():
    """输出换行。"""
    print()
