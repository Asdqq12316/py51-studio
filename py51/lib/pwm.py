"""软件 PWM：在任意 GPIO 引脚上输出占空比可调的方波。"""
from time import sleep_us, sleep_ms


def pulse(pin, level, cycles):
    """输出 cycles 个周期（周期 1000us，即 1kHz），level 为占空比 0..100（%）。"""
    if level < 0:
        level = 0
    if level > 100:
        level = 100
    hi = level * 10
    lo = 1000 - hi
    i = 0
    while i < cycles:
        if hi > 0:
            pin.value(1)
            sleep_us(hi)
        if lo > 0:
            pin.value(0)
            sleep_us(lo)
        i += 1
    return 0


def blink(pin, times, ms):
    """以 50% 占空比闪烁 times 次，每次亮/灭各 ms 毫秒。"""
    i = 0
    while i < times:
        pin.value(1)
        sleep_ms(ms)
        pin.value(0)
        sleep_ms(ms)
        i += 1
    return 0
