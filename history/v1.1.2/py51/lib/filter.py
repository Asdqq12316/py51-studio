"""传感器数据滤波：一阶低通、三点平均、中值、死区、带状态平滑器。"""
from math import lerp, min3, max3, abs_diff

_alpha = 128
_value = 0
_first = 1


def ema(prev, sample, alpha_q8):
    """一阶低通滤波：alpha_q8 为 0..256（越大越跟随新值）。"""
    return lerp(prev, sample, alpha_q8)


def avg3(a, b, c):
    """三点算术平均。"""
    return (a + b + c) // 3


def median3(a, b, c):
    """三点中值（可滤掉单个尖峰）。"""
    return a + b + c - min3(a, b, c) - max3(a, b, c)


def deadband(prev, sample, band):
    """死区：变化不超过 band 时保持旧值。"""
    if abs_diff(sample, prev) <= band:
        return prev
    return sample


def init(alpha_q8):
    """初始化带状态的平滑器。"""
    global _alpha, _first
    _alpha = alpha_q8
    _first = 1


def update(sample):
    """输入新采样值，返回滤波结果（首次直接输出采样值）。"""
    global _value, _first
    if _first:
        _value = sample
        _first = 0
    else:
        _value = lerp(_value, sample, _alpha)
    return _value


def reset():
    """重置平滑器状态。"""
    global _first
    _first = 1
