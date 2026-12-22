"""DS18B20 单总线温度传感器。"""
import onewire
from time import sleep_ms


def init(pin):
    """初始化数据引脚。"""
    onewire.init(pin)


def read_c10():
    """读取温度，单位 0.1 摄氏度；未检测到传感器返回 -32768。"""
    if onewire.reset() == 0:
        return -32768
    onewire.write_byte(0xCC)
    onewire.write_byte(0x44)
    sleep_ms(750)
    if onewire.reset() == 0:
        return -32768
    onewire.write_byte(0xCC)
    onewire.write_byte(0xBE)
    lo = onewire.read_byte()
    hi = onewire.read_byte()
    raw = lo | (hi << 8)
    if raw >= 32768:
        raw = raw - 32768 - 32768
    if raw < 0:
        return -((-raw * 10) // 16)
    return (raw * 10) // 16


def read_c():
    """读取温度并四舍五入到整数摄氏度；失败返回 -32768。"""
    t = read_c10()
    if t == -32768:
        return -32768
    if t >= 0:
        return (t + 5) // 10
    return -((-t + 5) // 10)
