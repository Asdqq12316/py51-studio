"""常用单位换算（整数 / 定点输出，避免浮点）。"""
from math import muldiv, muldiv_s


def c_to_f10(c):
    """摄氏度 → 华氏度 ×10（例如 25 → 770 表示 77.0°F）。"""
    return muldiv_s(c, 18, 10) + 320


def f10_to_c(f10):
    """华氏度 ×10 → 摄氏度（向下取整）。"""
    return muldiv_s(f10 - 320, 10, 18)


def adc_to_mv(adc, vref_mv, bits):
    """ADC 原始值 → 毫伏。vref_mv 为参考电压（mV），bits 为分辨率位数。"""
    if bits <= 0:
        return 0
    full = (1 << bits) - 1
    return muldiv(adc, vref_mv, full)


def adc_to_pct(adc, bits):
    """ADC 原始值 → 百分比 0..100。"""
    if bits <= 0:
        return 0
    full = (1 << bits) - 1
    return muldiv(adc, 100, full)


def us_to_cm(us):
    """超声波回波时间（微秒）→ 距离（厘米）。"""
    return us // 58


def cm_to_us(cm):
    """距离（厘米）→ 超声波回波时间（微秒）。"""
    return cm * 58


def pulses_to_rpm(pulses, window_ms):
    """在 window_ms 毫秒内测得 pulses 个脉冲 → 每分钟转速。"""
    if window_ms <= 0:
        return 0
    return muldiv(pulses, 60000, window_ms)


def ms_to_hz(period_ms):
    """周期（毫秒）→ 频率（Hz）。"""
    if period_ms <= 0:
        return 0
    return 1000 // period_ms
