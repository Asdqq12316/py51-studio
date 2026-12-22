"""位运算辅助函数（16 位整数）。"""


def set_bit(value, bit):
    """把第 bit 位置 1。"""
    return value | (1 << bit)


def clear_bit(value, bit):
    """把第 bit 位清 0。"""
    return value & (0xFFFF ^ (1 << bit))


def toggle_bit(value, bit):
    """翻转第 bit 位。"""
    return value ^ (1 << bit)


def test_bit(value, bit):
    """测试第 bit 位，返回 0 或 1。"""
    if value & (1 << bit):
        return 1
    return 0


def get_bits(value, start, width):
    """取出从 start 开始的 width 位（无符号）。"""
    if width <= 0:
        return 0
    mask = (1 << width) - 1
    return (value >> start) & mask


def set_bits(value, start, width, field):
    """把从 start 开始的 width 位替换为 field。"""
    if width <= 0:
        return value
    mask = ((1 << width) - 1) << start
    return (value & (0xFFFF ^ mask)) | ((field << start) & mask)


def popcount(value):
    """统计 16 位二进制中 1 的个数。"""
    v = value & 0xFFFF
    n = 0
    while v:
        n += v & 1
        v = v >> 1
    return n


def reverse8(value):
    """8 位位序反转。"""
    v = value & 0xFF
    r = 0
    i = 0
    while i < 8:
        r = (r << 1) | (v & 1)
        v = v >> 1
        i += 1
    return r


def swap_nibbles(value):
    """交换一个字节的高 4 位与低 4 位。"""
    v = value & 0xFF
    return ((v & 0x0F) << 4) | (v >> 4)


def parity(value):
    """奇偶校验位（使 1 的总数为偶数）。"""
    return popcount(value) & 1


def low_byte(value):
    """取低 8 位。"""
    return value & 0xFF


def high_byte(value):
    """取高 8 位（无符号）。"""
    return (value >> 8) & 0xFF


def make_word(hi, lo):
    """由高、低字节组合成 16 位字。"""
    return ((hi & 0xFF) << 8) | (lo & 0xFF)
