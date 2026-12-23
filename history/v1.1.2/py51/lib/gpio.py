"""GPIO 便捷函数（直接对引脚号操作，无需先创建 Pin 对象）。"""
from time import sleep_us


def write(pin, val):
    """输出高低电平。"""
    pin.value(val)
    return 0


def read(pin):
    """读取引脚电平（0/1）。"""
    return pin.value()


def toggle(pin):
    """翻转引脚电平。"""
    pin.value(1 - pin.value())
    return 0


def pulse(pin, val, us):
    """输出一个宽度为 us 微秒的脉冲。"""
    pin.value(val)
    sleep_us(us)
    pin.value(1 - val)
    return 0
