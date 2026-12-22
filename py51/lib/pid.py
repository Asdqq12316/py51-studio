"""增量式/位置式整数 PID 控制器（增益按 Q8.8 定点，256 表示 1.0）。

用法：
    pid.init(kp, ki, kd)   # 例如 kp=512 表示 2.0
    pid.set_target(500)
    out = pid.update(measured)
"""
from math import muldiv_s, clamp

_kp = 256
_ki = 0
_kd = 0
_target = 0
_integral = 0
_prev_err = 0
_first = 1
_out_min = -32768
_out_max = 32767


def init(kp, ki, kd):
    """设置比例/积分/微分增益（Q8.8）并复位状态。"""
    global _kp, _ki, _kd, _integral, _prev_err, _first
    _kp = kp
    _ki = ki
    _kd = kd
    _integral = 0
    _prev_err = 0
    _first = 1


def set_target(target):
    """设置目标值。"""
    global _target
    _target = target


def set_limits(lo, hi):
    """设置输出限幅。"""
    global _out_min, _out_max
    _out_min = lo
    _out_max = hi


def reset():
    """清空积分与微分历史。"""
    global _integral, _prev_err, _first
    _integral = 0
    _prev_err = 0
    _first = 1


def update(measured):
    """输入测量值，返回控制量（已限幅）。"""
    global _integral, _prev_err, _first
    err = _target - measured
    _integral = clamp(_integral + err, -10000, 10000)
    d = 0
    if _first:
        _first = 0
    else:
        d = err - _prev_err
    _prev_err = err
    p_term = muldiv_s(_kp, err, 256)
    i_term = muldiv_s(_ki, _integral, 256)
    d_term = muldiv_s(_kd, d, 256)
    out = p_term + i_term + d_term
    return clamp(out, _out_min, _out_max)
