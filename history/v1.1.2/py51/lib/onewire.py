"""单总线（1-Wire）位模拟驱动，用于 DS18B20 等器件。"""
from machine import Pin
from time import sleep_us

_pin = 0


def init(pin):
    """初始化单总线引脚。"""
    global _pin
    _pin = Pin(pin)
    _pin.value(1)


def reset():
    """复位总线并检测存在脉冲，返回 1 表示有器件应答。"""
    _pin.value(0)
    sleep_us(480)
    _pin.value(1)
    sleep_us(70)
    v = _pin.value()
    sleep_us(410)
    if v == 0:
        return 1
    return 0


def write_bit(bit):
    """写 1 位。"""
    _pin.value(0)
    if bit:
        sleep_us(6)
        _pin.value(1)
        sleep_us(64)
    else:
        sleep_us(60)
        _pin.value(1)
        sleep_us(10)


def read_bit():
    """读 1 位。"""
    _pin.value(0)
    sleep_us(6)
    _pin.value(1)
    sleep_us(9)
    v = _pin.value()
    sleep_us(55)
    return v


def write_byte(b):
    """写 1 字节（低位在前）。"""
    i = 0
    while i < 8:
        write_bit((b >> i) & 1)
        i += 1
    return 0


def read_byte():
    """读 1 字节（低位在前）。"""
    v = 0
    i = 0
    while i < 8:
        v = v | (read_bit() << i)
        i += 1
    return v & 0xFF
