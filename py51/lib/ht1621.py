"""HT1621 段码液晶驱动（三线接口）。"""
from machine import Pin
from time import sleep_us

_cs = 0
_wr = 0
_dat = 0


def init(cs, wr, dat):
    """初始化 CS、WR、DATA 引脚。"""
    global _cs, _wr, _dat
    _cs = Pin(cs)
    _wr = Pin(wr)
    _dat = Pin(dat)
    _cs.value(1)
    _wr.value(1)
    return 0


def _send_bits(val, n):
    i = 0
    while i < n:
        _wr.value(0)
        if (val >> i) & 1:
            _dat.value(1)
        else:
            _dat.value(0)
        sleep_us(2)
        _wr.value(1)
        sleep_us(2)
        i += 1


def command(c):
    """发送 9 位命令（如 0x02 系统使能、0x06 液晶开启、0x04 液晶关闭）。"""
    _cs.value(0)
    _send_bits(c & 0x1FF, 9)
    _cs.value(1)
    return 0


def write(addr, data):
    """向显示 RAM 地址 addr 写入 4 位数据。"""
    _cs.value(0)
    _send_bits(0x140 | (addr & 0x3F), 9)
    _send_bits(data & 0x0F, 4)
    _cs.value(1)
    return 0


def setup():
    """常用初始化：开启系统与液晶。"""
    command(0x02)
    command(0x06)
    return 0


def clear():
    """清空显示 RAM。"""
    a = 0
    while a < 32:
        write(a, 0)
        a += 1
    return 0


def all_on():
    """全亮（测试用）。"""
    a = 0
    while a < 32:
        write(a, 0x0F)
        a += 1
    return 0
