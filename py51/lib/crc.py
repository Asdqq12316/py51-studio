"""校验算法：CRC-8、CRC-16/MODBUS、累加和、异或和、LRC。

字节流可用 crc8_update / crc16_update 逐字节更新；
编译期常量字符串可直接用 crc8("123456789") 这类纯函数一次算好。
"""


def crc8_update(crc, byte):
    """CRC-8（多项式 0x07，反射 0x8C，初值 0）逐字节更新。"""
    crc = crc ^ (byte & 0xFF)
    i = 0
    while i < 8:
        if crc & 1:
            crc = (crc >> 1) ^ 0x8C
        else:
            crc = crc >> 1
        i += 1
    return crc & 0xFF


def crc16_update(crc, byte):
    """CRC-16/MODBUS（多项式 0xA001，初值 0xFFFF）逐字节更新。"""
    crc = crc ^ (byte & 0xFF)
    i = 0
    while i < 8:
        if crc & 1:
            crc = (crc >> 1) ^ 0xA001
        else:
            crc = crc >> 1
        i += 1
    return crc & 0xFFFF


def crc8(text):
    """计算常量字符串的 CRC-8（编译期求值）。"""
    crc = 0
    for ch in text:
        crc = crc8_update(crc, ord(ch))
    return crc


def crc16(text):
    """计算常量字符串的 CRC-16/MODBUS（编译期求值）。"""
    crc = 0xFFFF
    for ch in text:
        crc = crc16_update(crc, ord(ch))
    return crc


def sum8(text):
    """常量字符串的字节累加和（取低 8 位）。"""
    total = 0
    for ch in text:
        total = total + ord(ch)
    return total & 0xFF


def xor8(text):
    """常量字符串的字节异或和。"""
    total = 0
    for ch in text:
        total = total ^ ord(ch)
    return total & 0xFF


def lrc(text):
    """Modbus ASCII 的 LRC 校验（字节和的二进制补码）。"""
    return (-sum8(text)) & 0xFF
