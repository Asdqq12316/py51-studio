"""Modbus RTU 辅助：CRC-16 校验与字节拆分（配合 crc 库）。"""
from crc import crc16_update, crc16 as _crc16_text


def crc16(text):
    """计算常量字符串（一帧）的 Modbus CRC-16。"""
    return _crc16_text(text)


def crc16_step(crc, byte):
    """逐字节更新 Modbus CRC-16（适合 UART 收到的运行时字节）。"""
    return crc16_update(crc, byte)


def crc_lo(crc):
    """CRC 低字节（RTU 帧中先发送）。"""
    return crc & 0xFF


def crc_hi(crc):
    """CRC 高字节（RTU 帧中后发送）。"""
    return (crc >> 8) & 0xFF


def check(text, lo, hi):
    """校验常量帧的 CRC 是否与给定的低/高字节一致，返回 0/1。"""
    c = _crc16_text(text)
    if (c & 0xFF) == lo and ((c >> 8) & 0xFF) == hi:
        return 1
    return 0
