"""PCF8574 / PCF8574A I2C 8 位 IO 扩展芯片。"""
import i2c

_addr = 0x20
_val = 0xFF


def init(sda, scl, addr):
    """初始化 I2C 并设置芯片地址（PCF8574 默认 0x20，PCF8574A 为 0x38）。"""
    global _addr, _val
    i2c.init(sda, scl)
    _addr = addr
    _val = 0xFF
    write(_val)
    return 0


def write(v):
    """写 8 位端口值。"""
    global _val
    _val = v & 0xFF
    i2c.write_reg(_addr, 0, _val)
    return 0


def read():
    """读 8 位端口值。"""
    return i2c.read_reg(_addr, 0)


def set_bit(bit):
    """把第 bit 位置 1。"""
    global _val
    _val = _val | (1 << bit)
    return write(_val)


def clear_bit(bit):
    """把第 bit 位清 0。"""
    global _val
    _val = _val & (255 - (1 << bit))
    return write(_val)


def read_bit(bit):
    """读取第 bit 位。"""
    return (read() >> bit) & 1
