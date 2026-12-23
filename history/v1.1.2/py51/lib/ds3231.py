"""DS3231 高精度实时时钟（I2C）。"""
import i2c

_addr = 0x68


def init(sda, scl, addr):
    """初始化 I2C（地址 0x68）。"""
    global _addr
    i2c.init(sda, scl)
    if addr != 0:
        _addr = addr
    return 0


def _bcd(v):
    return ((v >> 4) * 10) + (v & 0x0F)


def _to_bcd(v):
    return ((v // 10) << 4) | (v % 10)


def seconds():
    return _bcd(i2c.read_reg(_addr, 0x00) & 0x7F)


def minutes():
    return _bcd(i2c.read_reg(_addr, 0x01) & 0x7F)


def hours():
    return _bcd(i2c.read_reg(_addr, 0x02) & 0x3F)


def day():
    return i2c.read_reg(_addr, 0x04) & 0x3F


def month():
    return _bcd(i2c.read_reg(_addr, 0x05) & 0x1F)


def year():
    return _bcd(i2c.read_reg(_addr, 0x06)) + 2000


def set_time(h, m, s):
    """设置时、分、秒。"""
    i2c.write_reg(_addr, 0x00, _to_bcd(s))
    i2c.write_reg(_addr, 0x01, _to_bcd(m))
    i2c.write_reg(_addr, 0x02, _to_bcd(h))
    return 0


def set_date(y, mo, d, wd):
    """设置年（2000~2099）、月、日、星期（1~7）。"""
    i2c.write_reg(_addr, 0x04, wd & 0x07)
    i2c.write_reg(_addr, 0x05, _to_bcd(mo))
    i2c.write_reg(_addr, 0x06, _to_bcd(y - 2000))
    return 0


def temp_c10():
    """读取温度，单位 0.1 摄氏度。"""
    hi = i2c.read_reg(_addr, 0x11)
    lo = i2c.read_reg(_addr, 0x12)
    v = hi
    if v >= 128:
        v = v - 256
    frac = ((lo >> 6) * 25) // 10
    return v * 10 + frac
