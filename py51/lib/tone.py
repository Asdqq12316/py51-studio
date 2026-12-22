"""蜂鸣器 / 无源喇叭发声（软件方波）。"""
from time import sleep_us
from math import muldiv


def play(pin, freq, ms):
    """在 pin 上以 freq Hz 发声 ms 毫秒。"""
    if freq <= 0 or ms <= 0:
        return 0
    half = muldiv(500, 1000, freq)
    if half < 1:
        half = 1
    n = muldiv(ms, 1000, half * 2)
    if n < 1:
        n = 1
    i = 0
    while i < n:
        pin.value(1)
        sleep_us(half)
        pin.value(0)
        sleep_us(half)
        i += 1
    return 0


def beep(pin, ms):
    """以 2kHz 短鸣 ms 毫秒。"""
    return play(pin, 2000, ms)


def siren(pin, rounds):
    """报警音：从低到高循环 rounds 次。"""
    r = 0
    while r < rounds:
        f = 500
        while f <= 2500:
            play(pin, f, 60)
            f += 250
        r += 1
    return 0
