"""舵机控制（软件 PWM 脉冲，标准 50Hz 舵机）。"""
from machine import Pin
from time import sleep_ms, sleep_us
from math import muldiv

_pin = 0


def init(pin):
    """初始化舵机信号引脚。"""
    global _pin
    _pin = Pin(pin)
    _pin.value(0)


def write_us(us):
    """输出一个高电平宽度为 us 微秒的脉冲。"""
    _pin.value(1)
    sleep_us(us)
    _pin.value(0)


def write_deg(deg):
    """输出一个对应角度（0..180 度）的脉冲。"""
    if deg < 0:
        deg = 0
    if deg > 180:
        deg = 180
    us = 500 + muldiv(deg, 2000, 180)
    write_us(us)


def hold(deg, ms):
    """保持指定角度 ms 毫秒（每 20ms 发送一次脉冲）。"""
    n = ms // 20
    if n < 1:
        n = 1
    i = 0
    while i < n:
        write_deg(deg)
        sleep_ms(20)
        i += 1
    return 0
