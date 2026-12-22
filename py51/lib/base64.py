"""Base64 编解码（字符串在编译期求值）。"""
ABC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def encode(text):
    """把常量字符串编码为 Base64 字符串。"""
    out = ""
    i = 0
    n = len(text)
    while i + 2 < n:
        a = ord(text[i])
        b = ord(text[i + 1])
        c = ord(text[i + 2])
        out = out + ABC[a >> 2]
        out = out + ABC[((a & 3) << 4) | (b >> 4)]
        out = out + ABC[((b & 15) << 2) | (c >> 6)]
        out = out + ABC[c & 63]
        i += 3
    if i < n:
        a = ord(text[i])
        out = out + ABC[a >> 2]
        if i + 1 < n:
            b = ord(text[i + 1])
            out = out + ABC[((a & 3) << 4) | (b >> 4)]
            out = out + ABC[(b & 15) << 2]
            out = out + "="
        else:
            out = out + ABC[(a & 3) << 4]
            out = out + "=="
    return out


def decode(text):
    """把 Base64 常量字符串解码为原字符串。"""
    out = ""
    i = 0
    n = len(text)
    while i + 3 < n:
        a = ABC.find(text[i])
        b = ABC.find(text[i + 1])
        c = ABC.find(text[i + 2])
        d = ABC.find(text[i + 3])
        if a < 0 or b < 0:
            i += 4
        else:
            out = out + chr((a << 2) | (b >> 4))
            if c >= 0:
                out = out + chr(((b & 15) << 4) | (c >> 2))
            if d >= 0:
                out = out + chr(((c & 3) << 6) | d)
            i += 4
    return out
