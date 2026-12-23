"""MPU6050 六轴传感器（I2C，读取加速度/陀螺仪/温度原始值）。"""
import i2c

_addr = 0x68


def init(sda, scl, addr):
    """初始化 I2C 并唤醒 MPU6050（地址 0x68 或 0x69）。"""
    global _addr
    i2c.init(sda, scl)
    if addr != 0:
        _addr = addr
    i2c.write_reg(_addr, 0x6B, 0x00)
    return 0


def _read16(reg):
    hi = i2c.read_reg(_addr, reg)
    lo = i2c.read_reg(_addr, reg + 1)
    v = (hi << 8) | lo
    if v >= 32768:
        v = v - 32768 - 32768
    return v


def accel_x():
    return _read16(0x3B)


def accel_y():
    return _read16(0x3D)


def accel_z():
    return _read16(0x3F)


def temp_raw():
    return _read16(0x41)


def gyro_x():
    return _read16(0x43)


def gyro_y():
    return _read16(0x45)


def gyro_z():
    return _read16(0x47)


def who_am_i():
    return i2c.read_reg(_addr, 0x75)
