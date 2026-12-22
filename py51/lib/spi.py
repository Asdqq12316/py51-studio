"""软件 SPI（GPIO 位模拟，模式 0：空闲低电平，上升沿采样）。"""
from machine import Pin
from time import sleep_us

_sck = 0
_mosi = 0
_miso = 0


def init(sck, mosi, miso):
    """初始化软件 SPI 引脚。"""
    global _sck, _mosi, _miso
    _sck = Pin(sck)
    _mosi = Pin(mosi)
    _miso = Pin(miso)
    _sck.value(0)
    _mosi.value(0)


def transfer(b):
    """全双工交换 1 字节，返回同时收到的字节。"""
    i = 7
    v = 0
    while i >= 0:
        if (b >> i) & 1:
            _mosi.value(1)
        else:
            _mosi.value(0)
        sleep_us(2)
        _sck.value(1)
        sleep_us(4)
        v = (v << 1) | _miso.value()
        _sck.value(0)
        sleep_us(2)
        i -= 1
    return v & 0xFF


def write(b):
    """只发送 1 字节。"""
    transfer(b)
    return 0


def read():
    """发送 0xFF 并读取 1 字节。"""
    return transfer(0xFF)
