"""字符串工具（全部是纯函数，参数为常量时在编译期求值）。

py51 的字符串只存在于编译期，因此这些函数用于生成常量文本、查表键等。
"""


def reverse(s):
    """反转字符串。"""
    return s[::-1]


def upper(s):
    """转大写。"""
    return s.upper()


def lower(s):
    """转小写。"""
    return s.lower()


def strip(s):
    """去掉首尾空白。"""
    return s.strip()


def starts(s, prefix):
    """s 是否以 prefix 开头，返回 0/1。"""
    if s.startswith(prefix):
        return 1
    return 0


def ends(s, suffix):
    """s 是否以 suffix 结尾，返回 0/1。"""
    if s.endswith(suffix):
        return 1
    return 0


def contains(s, sub):
    """s 是否包含子串 sub，返回 0/1。"""
    if sub in s:
        return 1
    return 0


def count(s, sub):
    """子串出现次数。"""
    return s.count(sub)


def replace(s, old, new):
    """把 old 替换为 new。"""
    return s.replace(old, new)


def repeat(s, n):
    """重复字符串 n 次。"""
    return s * n


def join(sep, items):
    """用 sep 连接字符串元组 items。"""
    return sep.join(items)


def is_digit(s):
    """s 是否全部为数字字符，返回 0/1。"""
    if s.isdigit():
        return 1
    return 0


def ascii_code(ch):
    """取单字符的 ASCII 码。"""
    return ord(ch)


def char_at(s, i):
    """取字符串第 i 个字符的 ASCII 码（编译期下标）。"""
    return ord(s[i])
