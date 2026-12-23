"""24C02 / 24C08 / 24C16 等 I2C EEPROM。"""
import i2c
from time import sleep_ms

_addr = 0x50


def init(sda, scl, addr):
    """初始化 I2C 与 EEPROM 地址（默认 0x50）。"""
    global _addr
    i2c.init(sda, scl)
    _addr = addr
    return 0


def write_byte(addr, val):
    """向字节地址 addr 写入 val（内部等待 5ms 写周期）。"""
    i2c.start()
    i2c.write_byte(_addr << 1)
    i2c.write_byte(addr & 0xFF)
    i2c.write_byte(val & 0xFF)
    i2c.stop()
    sleep_ms(5)
    return 0


def read_byte(addr):
    """读取字节地址 addr 的内容。"""
    i2c.start()
    i2c.write_byte(_addr << 1)
    i2c.write_byte(addr & 0xFF)
    i2c.start()
    i2c.write_byte((_addr << 1) | 1)
    v = i2c.read_byte(0)
    i2c.stop()
    return v & 0xFF


def write_u16(addr, val):
    """写入 16 位整数（低字节在前）。"""
    write_byte(addr, val & 0xFF)
    write_byte(addr + 1, (val >> 8) & 0xFF)
    return 0


def read_u16(addr):
    """读取 16 位整数（低字节在前）。"""
    lo = read_byte(addr)
    hi = read_byte(addr + 1)
    return lo | (hi << 8)
