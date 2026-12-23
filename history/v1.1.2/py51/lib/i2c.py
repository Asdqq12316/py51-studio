"""软件 I2C（GPIO 位模拟，无需硬件 I2C 外设）。

用法：
    import i2c
    i2c.init(12, 14)              # SDA, SCL 引脚号
    i2c.write_reg(0x3C, 0x00, 0xAF)
    v = i2c.read_reg(0x3C, 0x00)
"""
from machine import Pin
from time import sleep_us

_sda = 0
_scl = 0


def init(sda, scl):
    """初始化软件 I2C 总线（SDA、SCL 引脚号）。"""
    global _sda, _scl
    _sda = Pin(sda)
    _scl = Pin(scl)
    _sda.value(1)
    _scl.value(1)


def start():
    """产生起始条件（START）。"""
    _sda.value(1)
    sleep_us(4)
    _scl.value(1)
    sleep_us(4)
    _sda.value(0)
    sleep_us(4)
    _scl.value(0)
    sleep_us(2)


def stop():
    """产生停止条件（STOP）。"""
    _sda.value(0)
    sleep_us(4)
    _scl.value(1)
    sleep_us(4)
    _sda.value(1)
    sleep_us(4)


def write_byte(b):
    """发送 1 字节，返回 1 表示收到 ACK，0 表示 NACK。"""
    i = 7
    while i >= 0:
        if (b >> i) & 1:
            _sda.value(1)
        else:
            _sda.value(0)
        sleep_us(2)
        _scl.value(1)
        sleep_us(4)
        _scl.value(0)
        i -= 1
    _sda.value(1)
    sleep_us(2)
    _scl.value(1)
    sleep_us(4)
    ack = _sda.value()
    _scl.value(0)
    if ack == 0:
        return 1
    return 0


def read_byte(ack):
    """读取 1 字节；ack=1 表示读完后回复 ACK，0 表示 NACK。"""
    v = 0
    i = 0
    while i < 8:
        _sda.value(1)
        sleep_us(2)
        _scl.value(1)
        sleep_us(2)
        v = (v << 1) | _sda.value()
        _scl.value(0)
        i += 1
    if ack:
        _sda.value(0)
    else:
        _sda.value(1)
    sleep_us(2)
    _scl.value(1)
    sleep_us(4)
    _scl.value(0)
    _sda.value(1)
    return v & 0xFF


def write_reg(addr, reg, val):
    """向 7 位地址设备的寄存器 reg 写入 val。"""
    start()
    write_byte(addr << 1)
    write_byte(reg)
    write_byte(val)
    stop()
    return 0


def read_reg(addr, reg):
    """读取 7 位地址设备的寄存器 reg。"""
    start()
    write_byte(addr << 1)
    write_byte(reg)
    start()
    write_byte((addr << 1) | 1)
    v = read_byte(0)
    stop()
    return v & 0xFF


def probe(addr):
    """检测地址上是否有设备应答，返回 1/0。"""
    start()
    ok = write_byte(addr << 1)
    stop()
    return ok
