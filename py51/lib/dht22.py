"""DHT22 / AM2302 温湿度传感器（读取结果存入 temp10 / humi10，单位 0.1）。"""
from machine import Pin
from time import sleep_ms, sleep_us

_pin = 0
temp10 = 0
humi10 = 0


def init(pin):
    """初始化数据引脚。"""
    global _pin
    _pin = Pin(pin)
    _pin.value(1)


def _wait(level, limit):
    n = 0
    while _pin.value() != level:
        n += 1
        if n > limit:
            return limit + 1
    return n


def read():
    """读取一次温湿度；成功返回 1 并更新 dht22.temp10 / dht22.humi10，失败返回 0。"""
    global temp10, humi10
    _pin.value(0)
    sleep_ms(2)
    _pin.value(1)
    sleep_us(30)
    if _pin.value() != 0:
        return 0
    _wait(1, 200)
    _wait(0, 200)
    d = bytearray(5)
    i = 0
    while i < 5:
        b = 0
        k = 0
        while k < 8:
            _wait(1, 300)
            hi = _wait(0, 300)
            b = b << 1
            if hi > 50:
                b = b | 1
            k += 1
        d[i] = b
        i += 1
    s = (d[0] + d[1] + d[2] + d[3]) & 0xFF
    if s != d[4]:
        return 0
    humi10 = (d[0] << 8) | d[1]
    t = (d[2] << 8) | d[3]
    if t >= 32768:
        t = t - 32768 - 32768
    temp10 = t
    return 1
