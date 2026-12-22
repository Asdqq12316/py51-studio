"""STC 单片机型号数据库。

字段说明（数据来自 STC 官方数据手册与 stcgal 型号表，Flash/XRAM 以数据手册为准；
若个别型号参数与手册有出入，直接修改本文件即可）：

    flash      程序 Flash 大小（字节）
    xram       内部扩展 RAM（XDATA，字节）；idata 固定按 256 字节计算
    uarts      串口数量（0 表示无串口，print 不可用）
    clock_mhz  默认内部 IRC 时钟（MHz）
    mhz_12t    True 表示 12T 内核（STC89/90），False 表示 1T 内核
    protocol   串口 ISP 协议族："stc89" 或 "stc12"
    supported  False 表示非 8051 内核（STC32 为 80251），仅可查看参数
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Device:
    name: str
    family: str
    core: str = "8051"
    flash: int = 8192
    xram: int = 256
    eeprom: int = 0
    uarts: int = 1
    adc: int = 0
    pwm: int = 0
    timers: int = 3
    clock_mhz: float = 11.0592
    mhz_12t: bool = False
    protocol: str = "stc12"
    magic: int = 0
    supported: bool = True
    note: str = ""

    @property
    def code_limit(self) -> int:
        return self.flash

    @property
    def ram_total(self) -> int:
        return 256 + self.xram

    def describe(self) -> str:
        bits = [
            "%s 内核" % self.core,
            "Flash %s" % _k(self.flash),
            "SRAM %dB (idata 256 + xram %d)" % (self.ram_total, self.xram),
            "%d 串口" % self.uarts,
            "默认 %.4g MHz" % self.clock_mhz,
            "%s" % ("12T" if self.mhz_12t else "1T"),
        ]
        if self.adc:
            bits.append("ADC %d 通道" % self.adc)
        if self.pwm:
            bits.append("PWM %d 路" % self.pwm)
        if self.eeprom:
            bits.append("EEPROM %s" % _k(self.eeprom))
        if not self.supported:
            bits.append("非 8051 内核，仅支持查看参数")
        return " | ".join(bits)


def _k(n: int) -> str:
    if n >= 1024 and n % 1024 == 0:
        return "%dK" % (n // 1024)
    if n >= 1024:
        return "%.1fK" % (n / 1024.0)
    return "%dB" % n


_DEVICES: List[Device] = []


def _add(name: str, family: str, flash: int, xram: int = 256, *, magic: int = 0, **kw) -> None:
    _DEVICES.append(Device(name=name, family=family, flash=flash, xram=xram, magic=magic, **kw))


# ----------------------------------------------------------------------------
# STC89 / STC90 系列（12T 经典 8051，512B RAM = 256 idata + 256 xram）
# ----------------------------------------------------------------------------
_STC89 = dict(family="STC89", mhz_12t=True, protocol="stc89", clock_mhz=11.0592, uarts=1)
for _suffix, _flash in (("51RC", 4), ("52RC", 8), ("54RD+", 16), ("58RD+", 32), ("516RD+", 64)):
    _add("STC89C" + _suffix, flash=_flash * 1024, xram=256, adc=0, timers=3, **_STC89)
for _suffix, _flash in (("51RC", 4), ("52RC", 8), ("54RD+", 16), ("58RD+", 32), ("516RD+", 64)):
    _add("STC89LE" + _suffix, flash=_flash * 1024, xram=256, adc=0, timers=3, **_STC89)

_STC90 = dict(family="STC90", mhz_12t=True, protocol="stc89", clock_mhz=11.0592, uarts=1)
for _suffix, _flash in (("51RC", 4), ("52RC", 8), ("54RD+", 16), ("58RD+", 32), ("516RD+", 64)):
    _add("STC90C" + _suffix, flash=_flash * 1024, xram=256, adc=0, timers=3, **_STC90)
for _suffix, _flash in (("51RC", 4), ("52RC", 8), ("54RD+", 16), ("58RD+", 32), ("516RD+", 64)):
    _add("STC90LE" + _suffix, flash=_flash * 1024, xram=256, adc=0, timers=3, **_STC90)

# ----------------------------------------------------------------------------
# STC12 系列（1T 8051）
# ----------------------------------------------------------------------------
_STC12 = dict(family="STC12", clock_mhz=11.0592, timers=3)
for _kb in (8, 16, 32, 60):
    _add("STC12C5A%02dS2" % _kb, flash=_kb * 1024, xram=1024, adc=8, uarts=2, **_STC12)
for _name, _kb in (("STC12C2052AD", 2), ("STC12C4052AD", 4), ("STC12C5201AD", 1),
                   ("STC12C5202AD", 2), ("STC12C5204AD", 4), ("STC12C5410AD", 10),
                   ("STC12C5608AD", 8), ("STC12C5616AD", 16), ("STC12C5628AD", 28)):
    _note = "Flash 仅 1KB，小于内置运行时(约 1.8KB)，无法容纳 vm 后端程序" if _kb <= 1 else ""
    _add(_name, flash=_kb * 1024, xram=256, adc=8, note=_note, **_STC12)

# ----------------------------------------------------------------------------
# STC15 系列（1T 8051，宽电压/高速）
# ----------------------------------------------------------------------------
_STC15 = dict(family="STC15", clock_mhz=11.0592)
_add("STC15F104E", flash=4 * 1024, xram=256, uarts=0, adc=0, **_STC15)
_add("STC15F104W", flash=4 * 1024, xram=256, uarts=1, adc=0, **_STC15)
_add("STC15W104", flash=4 * 1024, xram=256, uarts=1, adc=0, **_STC15)
_add("STC15W100", flash=2 * 1024, xram=256, uarts=0, adc=0, **_STC15)
_add("STC15F204EA", flash=4 * 1024, xram=256, uarts=1, adc=8, **_STC15)
_add("STC15F2K60S2", flash=60 * 1024, xram=1792, uarts=2, adc=8, pwm=3, timers=3, family="STC15", clock_mhz=11.0592)
_add("STC15L2K60S2", flash=60 * 1024, xram=1792, uarts=2, adc=8, pwm=3, timers=3, family="STC15", clock_mhz=11.0592)
_add("STC15W408AS", flash=8 * 1024, xram=256, uarts=1, adc=8, **_STC15)
_add("STC15W404AS", flash=4 * 1024, xram=256, uarts=1, adc=8, **_STC15)
for _kb in (32, 48, 56):
    _add("STC15W4K%dS4" % _kb, flash=_kb * 1024, xram=3840, uarts=4, adc=8, pwm=6, timers=4, **_STC15)

# ----------------------------------------------------------------------------
# STC8A 系列（1T，8K/4K SRAM，12 位 ADC）
# ----------------------------------------------------------------------------
_STC8A = dict(family="STC8A", clock_mhz=24.0, timers=4, adc=16, pwm=8)
for _flash_kb in (64, 32, 16):
    _add("STC8A8K%dS4A12" % _flash_kb, flash=_flash_kb * 1024, xram=7936, uarts=4, **_STC8A)
for _flash_kb in (64, 32, 16):
    _add("STC8A4K%dS2A12" % _flash_kb, flash=_flash_kb * 1024, xram=3840, uarts=2, **_STC8A)

# ----------------------------------------------------------------------------
# STC8G 系列
# ----------------------------------------------------------------------------
_STC8G = dict(family="STC8G", clock_mhz=24.0, timers=3, adc=12)
for _core_kb, _uarts in ((2, 4), (2, 2)):
    for _flash_kb in (16, 32, 48, 60, 64):
        _add("STC8G%dK%dS%d" % (_core_kb, _flash_kb, _uarts),
             flash=_flash_kb * 1024, xram=1792, uarts=_uarts, pwm=8, **_STC8G)
for _flash_kb, _magic in ((2, 0xF771), (4, 0xF772), (6, 0xF773), (8, 0xF774), (10, 0xF775),
                          (12, 0xF776), (17, 0xF777)):
    _add("STC8G1K%02dT" % _flash_kb, flash=_flash_kb * 1024, xram=768, uarts=1, magic=_magic, **_STC8G)
for _flash_kb, _magic in ((2, 0xF791), (4, 0xF792), (6, 0xF793), (8, 0xF794), (10, 0xF795),
                          (12, 0xF796), (17, 0xF797)):
    _add("STC8G1K%02dA-8PIN" % _flash_kb, flash=_flash_kb * 1024, xram=768, uarts=1, magic=_magic, **_STC8G)
for _flash_kb, _magic in ((2, 0xF7A1), (4, 0xF7A2), (6, 0xF7A3), (8, 0xF7A4), (10, 0xF7A5),
                          (12, 0xF7A6), (17, 0xF7A7)):
    _add("STC8G1K%02d-8PIN" % _flash_kb, flash=_flash_kb * 1024, xram=768, uarts=1, magic=_magic, **_STC8G)
for _name, _flash_kb in (("STC8G1K08", 8), ("STC8G1K08A", 8), ("STC8G1K17", 17), ("STC8G1K17A", 17),
                         ("STC8G1K02", 2), ("STC8G1K04", 4)):
    _add(_name, flash=_flash_kb * 1024, xram=768, uarts=1, adc=12, pwm=3, family="STC8G",
         clock_mhz=24.0, timers=3)

# ----------------------------------------------------------------------------
# STC8H 系列（1T，带 12 位 ADC、高级 PWM、USB 等）
# ----------------------------------------------------------------------------
_STC8H = dict(family="STC8H", clock_mhz=24.0, timers=4, adc=16, pwm=8)
for _flash_kb, _magic in ((16, 0xF781), (32, 0xF782), (48, 0xF785), (60, 0xF783), (64, 0xF784)):
    _add("STC8H8K%02dU" % _flash_kb, flash=_flash_kb * 1024, xram=7936, uarts=4,
         magic=_magic, note="带 USB", **_STC8H)
for _sram_kb, _xram in ((4, 3840), (2, 1792)):
    for _variant in ("TLCD", "TL", "TLR", "LCD"):
        if _sram_kb == 2 and _variant == "LCD":
            continue
        table = {
            ("TLCD", 16): 0xF811, ("TLCD", 32): 0xF812, ("TLCD", 48): 0xF815, ("TLCD", 60): 0xF813, ("TLCD", 64): 0xF814,
            ("TL", 16): 0xF831, ("TL", 32): 0xF832, ("TL", 48): 0xF835, ("TL", 60): 0xF833, ("TL", 64): 0xF834,
            ("TLR", 16): 0xF7C9, ("TLR", 32): 0xF7CA, ("TLR", 48): 0xF7CD, ("TLR", 60): 0xF7CB, ("TLR", 64): 0xF7CC,
            ("LCD", 16): 0xF821, ("LCD", 32): 0xF822, ("LCD", 48): 0xF825, ("LCD", 60): 0xF823, ("LCD", 64): 0xF824,
        }
        base = {("TLCD", 2): 0xF819, ("TLCD", 4): 0xF811}
        for _flash_kb in (16, 32, 48, 60, 64):
            _magic = table[(_variant, _flash_kb)]
            if _sram_kb == 2:
                # STC8H2K 系列 magic 以 0xF81x / 0xF83x / 0xF7Cx 区分，未知型号置 0 由上位机自动识别
                _magic = {("TLCD", 16): 0xF819, ("TLCD", 32): 0xF81A, ("TLCD", 48): 0xF81D,
                          ("TLCD", 60): 0xF81B, ("TLCD", 64): 0xF81C,
                          ("TL", 16): 0xF839, ("TL", 32): 0xF83A, ("TL", 48): 0xF83D,
                          ("TL", 60): 0xF83B, ("TL", 64): 0xF83C,
                          ("TLR", 16): 0xF7C9, ("TLR", 32): 0xF7CA, ("TLR", 48): 0xF7CD,
                          ("TLR", 60): 0xF7CB, ("TLR", 64): 0xF7CC}.get((_variant, _flash_kb), 0)
            _add("STC8H%dK%02d%s" % (_sram_kb, _flash_kb, _variant), flash=_flash_kb * 1024,
                 xram=_xram, uarts=4, magic=_magic, note="段码 LCD 驱动", **_STC8H)
for _sram_kb, _xram in ((3, 2816),):
    for _uarts, _tag in ((4, "S4"), (2, "S2")):
        for _flash_kb, _magic in ((16, 0xF741), (32, 0xF742), (48, 0xF745), (60, 0xF743), (64, 0xF744)):
            _magic = {16: 0xF741 if _uarts == 4 else 0xF749, 32: 0xF742 if _uarts == 4 else 0xF74A,
                      48: 0xF745 if _uarts == 4 else 0xF74D, 60: 0xF743 if _uarts == 4 else 0xF74B,
                      64: 0xF744 if _uarts == 4 else 0xF74C}[_flash_kb]
            _add("STC8H%dK%02d%s" % (_sram_kb, _flash_kb, _tag), flash=_flash_kb * 1024,
                 xram=_xram, uarts=_uarts, magic=_magic, **_STC8H)
for _flash_kb, _magic in ((2, 0xF731), (4, 0xF732), (6, 0xF733), (8, 0xF734), (10, 0xF735),
                          (12, 0xF736), (16, 0xF721), (17, 0xF737), (20, 0xF722), (24, 0xF723),
                          (28, 0xF724), (33, 0xF725)):
    _add("STC8H1K%02d" % _flash_kb, flash=_flash_kb * 1024, xram=768, uarts=1, magic=_magic, **_STC8H)
for _flash_kb, _magic in ((2, 0xF841), (4, 0xF842), (6, 0xF843), (8, 0xF844), (10, 0xF845),
                          (12, 0xF846), (17, 0xF847)):
    _add("STC8H1K%02dT" % _flash_kb, flash=_flash_kb * 1024, xram=768, uarts=1, magic=_magic, **_STC8H)
_add("STC8H1K08T-Beta", flash=8 * 1024, xram=768, uarts=1, magic=0xF840, **_STC8H)
_add("STC8H1K17T-Beta", flash=17 * 1024, xram=768, uarts=1, magic=0xF848, **_STC8H)

# STC8C 系列
for _flash_kb in (16, 32, 64):
    _add("STC8C2K%02dS4" % _flash_kb, flash=_flash_kb * 1024, xram=1792, uarts=4, adc=12, pwm=8,
         family="STC8C", clock_mhz=24.0, timers=4)

# ----------------------------------------------------------------------------
# STC32 系列（80251 内核，本工具仅展示参数，不支持编译）
# ----------------------------------------------------------------------------
_STC32 = dict(family="STC32", core="251", supported=False, protocol="stc12", clock_mhz=24.0,
              uarts=4, adc=16, pwm=8, timers=5, note="80251 内核，无法用 8051 指令集编译")
for _name, _flash, _xram, _magic in (
    ("STC32F12K16", 16384, 12032, 0xF871), ("STC32F12K32", 32768, 12032, 0xF872),
    ("STC32F12K48", 49152, 12032, 0xF873), ("STC32F12K54", 55296, 12032, 0xF874),
    ("STC32F12K59", 60416, 12032, 0xF875),
    ("STC32G12K128", 131072, 12032, 0xF7E3), ("STC32G12K128-Beta", 131072, 12032, 0xF7E1),
    ("STC32G8K16", 16384, 7936, 0xF851), ("STC32G8K32", 32768, 7936, 0xF852),
    ("STC32G8K48", 49152, 7936, 0xF855), ("STC32G8K60", 61440, 7936, 0xF853),
    ("STC32G8K64", 65536, 7936, 0xF854), ("STC32G8K64-Beta", 65536, 7936, 0xF850),
):
    _add(_name, flash=_flash, xram=_xram, magic=_magic, **_STC32)

# ----------------------------------------------------------------------------
# 索引
# ----------------------------------------------------------------------------
_BY_NAME: Dict[str, Device] = {d.name: d for d in _DEVICES}
_BY_MAGIC: Dict[int, Device] = {d.magic: d for d in _DEVICES if d.magic}


def all_devices() -> List[Device]:
    return list(_DEVICES)


def families() -> List[str]:
    seen: List[str] = []
    for d in _DEVICES:
        if d.family not in seen:
            seen.append(d.family)
    return seen


def find(name: str) -> Optional[Device]:
    """按名称精确查找，忽略大小写与连字符差异。"""
    if not name:
        return None
    key = name.strip().upper().replace("-", "").replace("_", "")
    for d in _DEVICES:
        if d.name.upper().replace("-", "") == key:
            return d
    return None


def get(name: str) -> Device:
    dev = find(name)
    if dev is None:
        raise KeyError("未知型号: %s（运行 `python -m py51 devices` 查看全部型号）" % name)
    return dev


def by_magic(magic: int) -> Optional[Device]:
    return _BY_MAGIC.get(magic)


def search(keyword: str = "", family: str = "", supported_only: bool = False) -> List[Device]:
    kw = keyword.strip().upper()
    out = []
    for d in _DEVICES:
        if family and d.family != family:
            continue
        if supported_only and not d.supported:
            continue
        if kw and kw not in d.name.upper() and kw not in d.family.upper():
            continue
        out.append(d)
    return out


DEFAULT_DEVICE = "STC8H8K64U"
