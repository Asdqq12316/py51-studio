"""BH1750 光照强度传感器（I2C，输出单位 0.1 lx）。"""
import i2c
from time import sleep_ms
from math import muldiv

_addr = 0x23


def cmd(c):
    i2c.start()
    i2c.write_byte(_addr << 1)
    i2c.write_byte(c)
    i2c.stop()
    return 0


def init(sda, scl):
    """初始化 I2C 并启动连续高分辨率测量（默认地址 0x23）。"""
    i2c.init(sda, scl)
    cmd(0x01)
    cmd(0x10)
    sleep_ms(180)
    return 0


def set_addr(addr):
    global _addr
    _addr = addr
    return 0


def read_lux10():
    """读取光照强度，单位 0.1 lx；未连接时返回 0。"""
    i2c.start()
    i2c.write_byte((_addr << 1) | 1)
    hi = i2c.read_byte(1)
    lo = i2c.read_byte(0)
    i2c.stop()
    raw = (hi << 8) | lo
    return muldiv(raw, 10, 12)


def read_lux():
    """读取光照强度整数 lx。"""
    return read_lux10() // 10
