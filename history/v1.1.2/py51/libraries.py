"""内置库：源码读取、AST 内联变换与目录信息。

py51 的“库”是写在 ``py51/lib/*.py`` 里的 py51 子集模块。编译器在遇到
``import 库名`` / ``from 库名 import ...`` 时会把库源码按名字前缀展开进当前程序
（只编译真正被运行时调用的函数），因此不需要多文件打包，也不占用额外运行环境。
"""
from __future__ import annotations

import ast
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

LIB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
BUILTIN_MODULES = ("time", "machine", "micropython")

# 带字符串参数的显示类函数：编译器在调用点按常量字符串逐字符展开
# {"target": 库内目标函数, "fixed": 位置参数下标, "s": 字符串参数下标,
#  "advance": 每字符递增的像素/列数, "advance_arg": fixed 中的哪一个参数递增}
STRING_MACROS: Dict[Tuple[str, str], Dict[str, Any]] = {
    ("ssd1306", "text"): {"target": "_text_char", "fixed": (0, 1), "s": 2, "advance": 6, "advance_arg": 0},
    ("lcd1602", "print"): {"target": "_putc", "fixed": (), "s": 0, "advance": 0, "advance_arg": 0},
    ("lcd1602", "print_at"): {"target": "_putc_at", "fixed": (0, 1), "s": 2, "advance": 1, "advance_arg": 1},
    ("lcd2004", "print"): {"target": "_putc", "fixed": (), "s": 0, "advance": 0, "advance_arg": 0},
    ("lcd2004", "print_at"): {"target": "_putc_at", "fixed": (0, 1), "s": 2, "advance": 1, "advance_arg": 1},
    ("softuart", "write"): {"target": "_putc", "fixed": (), "s": 0, "advance": 0, "advance_arg": 0},
}


def fn_name(mod: str, name: str) -> str:
    return "__lfn_%s__%s" % (mod, name)


def var_name(mod: str, name: str) -> str:
    return "__lg_%s__%s" % (mod, name)


def local_name(mod: str, fn: str, name: str) -> str:
    return "__lv_%s__%s__%s" % (mod, fn, name)


def builtin_alias(mod: str, name: str) -> str:
    return "__lm_%s__%s" % (mod, name)


def lib_module_alias(mod: str, name: str) -> str:
    return "__lmod_%s__%s" % (mod, name)


def lib_path(name: str) -> str:
    return os.path.join(LIB_DIR, name + ".py")


def is_library(name: str) -> bool:
    return os.path.isfile(lib_path(name))


def library_names() -> List[str]:
    if not os.path.isdir(LIB_DIR):
        return []
    return sorted(fn[:-3] for fn in os.listdir(LIB_DIR) if fn.endswith(".py") and not fn.startswith("_"))


def get_source(name: str) -> str:
    path = lib_path(name)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def get_string_macro(mod: str, func: str) -> Optional[Dict[str, Any]]:
    return STRING_MACROS.get((mod, func))


def _target_names(target: ast.AST, out: set) -> None:
    if isinstance(target, ast.Name):
        out.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for e in target.elts:
            _target_names(e, out)
    elif isinstance(target, ast.Starred):
        _target_names(target.value, out)


def _assigned_names(stmts: List[ast.stmt]) -> set:
    names: set = set()

    def walk_stmt(s: ast.AST) -> None:
        if isinstance(s, ast.Assign):
            for t in s.targets:
                _target_names(t, names)
        elif isinstance(s, ast.AnnAssign):
            if s.value is not None:
                _target_names(s.target, names)
        elif isinstance(s, ast.AugAssign):
            _target_names(s.target, names)
        elif isinstance(s, ast.For):
            _target_names(s.target, names)
            for x in s.body + s.orelse:
                walk_stmt(x)
        elif isinstance(s, (ast.If, ast.While)):
            for x in s.body + s.orelse:
                walk_stmt(x)
        elif isinstance(s, ast.With):
            for item in s.items:
                if item.optional_vars is not None:
                    _target_names(item.optional_vars, names)
            for x in s.body:
                walk_stmt(x)

    for s in stmts:
        walk_stmt(s)
    return names


def _global_decls(stmts: List[ast.stmt]) -> set:
    out: set = set()

    def walk(n: ast.AST) -> None:
        if isinstance(n, ast.Global):
            out.update(n.names)
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        for c in ast.iter_child_nodes(n):
            walk(c)

    for s in stmts:
        walk(s)
    return out


class _Renamer(ast.NodeTransformer):
    """按名字映射重写 Name / Global；遇到嵌套函数直接报错（py51 不支持）。"""

    def __init__(self, mapping: Dict[str, str]):
        self.mapping = mapping

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in self.mapping:
            node.id = self.mapping[node.id]
        return node

    def visit_Global(self, node: ast.Global) -> ast.AST:
        node.names = [self.mapping.get(n, n) for n in node.names]
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        raise ValueError("库内不支持嵌套函数: %s" % node.name)


def transform_library(mod: str, source: str,
                      get_exports: Callable[[str], Dict[str, Tuple[str, str]]]) -> Dict[str, Any]:
    """把库源码变换为带前缀的 AST 片段。

    返回 dict：top_stmts / fn_stmts / exports / builtin_imports / lib_module_imports。
    """
    tree = ast.parse(source, filename="%s.py" % mod)
    module_map: Dict[str, str] = {}
    exports: Dict[str, Tuple[str, str]] = {}
    builtin_imports: Dict[str, Tuple[str, Optional[str]]] = {}
    lib_module_imports: Dict[str, str] = {}
    fn_names: List[str] = []
    var_names: List[str] = []

    def add_var(name: str) -> None:
        if name not in module_map:
            module_map[name] = var_name(mod, name)
            var_names.append(name)
            exports.setdefault(name, ("var", module_map[name]))

    # 第一遍：收集顶层函数 / 变量 / 导入
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.name in module_map:
                raise ValueError("库 %s 内重复定义: %s" % (mod, node.name))
            module_map[node.name] = fn_name(mod, node.name)
            fn_names.append(node.name)
            exports[node.name] = ("fn", module_map[node.name])
        elif isinstance(node, ast.AsyncFunctionDef):
            raise ValueError("库 %s 不支持 async 函数" % mod)
        elif isinstance(node, ast.ClassDef):
            raise ValueError("库 %s 不支持 class" % mod)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                dep = alias.name
                local = alias.asname or dep
                if dep in BUILTIN_MODULES:
                    pa = builtin_alias(mod, local)
                    module_map[local] = pa
                    builtin_imports[pa] = (dep, None)
                elif is_library(dep):
                    get_exports(dep)  # 触发加载并校验
                    pa = lib_module_alias(mod, local)
                    module_map[local] = pa
                    lib_module_imports[pa] = dep
                else:
                    raise ValueError("库 %s 导入了不支持的模块: %s" % (mod, dep))
        elif isinstance(node, ast.ImportFrom):
            dep = node.module or ""
            if node.level:
                raise ValueError("库 %s 不支持相对导入" % mod)
            if dep in BUILTIN_MODULES:
                for alias in node.names:
                    local = alias.asname or alias.name
                    pa = builtin_alias(mod, local)
                    module_map[local] = pa
                    builtin_imports[pa] = (dep, alias.name)
            elif is_library(dep):
                dep_exports = get_exports(dep)
                for alias in node.names:
                    if alias.name == "*":
                        for nm, pair in dep_exports.items():
                            if nm.startswith("_"):
                                continue
                            module_map.setdefault(nm, pair[1])
                            exports.setdefault(nm, pair)
                    else:
                        if alias.name not in dep_exports:
                            raise ValueError("库 %s 从 %s 导入的名字不存在: %s（可用: %s）"
                                             % (mod, dep, alias.name, ", ".join(sorted(dep_exports))))
                        kind, mangled = dep_exports[alias.name]
                        module_map[alias.asname or alias.name] = mangled
            else:
                raise ValueError("库 %s 导入了不支持的模块: %s" % (mod, dep))
        else:
            for nm in _assigned_names([node]):
                add_var(nm)

    # 第二遍：重命名并拆分
    top_stmts: List[ast.stmt] = []
    fn_stmts: List[ast.FunctionDef] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.FunctionDef):
            params = [a.arg for a in node.args.args]
            gdecls = _global_decls(node.body)
            assigned = _assigned_names(node.body)
            locals_ = (set(params) | assigned) - gdecls
            local_map = {n: local_name(mod, node.name, n) for n in locals_}
            for g in gdecls:
                if g not in module_map:
                    add_var(g)
            body_map = dict(module_map)
            body_map.update(local_map)
            for a in node.args.args:
                if a.arg in local_map:
                    a.arg = local_map[a.arg]
            node.name = fn_name(mod, node.name)
            ren = _Renamer(body_map)
            node.body = [ren.visit(s) for s in node.body]
            fn_stmts.append(node)
        else:
            ren = _Renamer(module_map)
            top_stmts.append(ren.visit(node))

    return {
        "name": mod,
        "top_stmts": top_stmts,
        "fn_stmts": fn_stmts,
        "exports": exports,
        "builtin_imports": builtin_imports,
        "lib_module_imports": lib_module_imports,
        "fn_names": fn_names,
        "var_names": var_names,
    }


# ---------------------------------------------------------------------------
# 库目录信息（IDE 库浏览器与文档使用；按名称排序展示）
# 字段：category / title / summary / example；summary 缺省时从库源码首行文档字符串提取
# ---------------------------------------------------------------------------
_CATALOG_META: Dict[str, Tuple[str, str, str]] = {
    "math": ("数学", "整数数学", "from math import gcd, isqrt, map_range\nprint(gcd(12, 18), isqrt(50), map_range(512, 0, 1023, 0, 100))"),
    "fixed": ("数学", "定点数运算", "import fixed\na = fixed.from_int(3)\nb = fixed.from_int(2)\nprint(fixed.to_int(fixed.mul(a, b)), fixed.sin_deg(30))"),
    "bits": ("数学", "位运算", "from bits import set_bit, test_bit, popcount\nprint(set_bit(0, 3), test_bit(8, 3), popcount(0x55))"),
    "bcd": ("数学", "BCD 码转换", "from bcd import to_bcd, from_bcd\nprint(to_bcd(59), from_bcd(0x59))"),
    "random": ("数学", "随机数", "import random\nrandom.seed(1)\nprint(random.randint(1, 6), random.randrange(100))"),
    "units": ("数学", "单位换算", "from units import c_to_f10, adc_to_mv\nprint(c_to_f10(25), adc_to_mv(512, 5000, 12))"),
    "vector": ("数学", "向量运算", "import vector\nprint(vector.dot2(1, 2, 3, 4), vector.dist2_sq(0, 0, 3, 4))"),
    "calendar": ("数学", "日期计算", "import calendar\nprint(calendar.is_leap(2024), calendar.day_of_week(2024, 5, 1))"),
    "filter": ("算法", "数字滤波", "import filter\nprint(filter.ema(100, 200, 128), filter.median3(9, 2, 7))"),
    "pid": ("算法", "PID 控制", "import pid\npid.init(100, 10, 0)\npid.set_target(500)\nprint(pid.update(400))"),
    "crc": ("算法", "CRC 校验", "from crc import crc8, crc16\nprint(crc8(\"123456789\"), crc16(\"123456789\"))"),
    "checksum": ("算法", "校验和", "import checksum\nprint(checksum.xor8(\"123\"), checksum.sum8(\"ABC\"), checksum.lrc(\"ABC\"))"),
    "modbus": ("算法", "Modbus 校验", "from modbus import crc16, crc_lo, crc_hi\nc = crc16(\"123456789\")\nprint(c, crc_lo(c), crc_hi(c))"),
    "base64": ("算法", "Base64 编解码", "import base64\nprint(base64.encode(\"hello\"), base64.decode(\"aGVsbG8=\"))"),
    "hexutil": ("算法", "十六进制工具", "import hexutil\nprint(hexutil.hex16(48879), hexutil.from_hex(\"BEEF\"))"),
    "sort": ("算法", "排序", "import sort\nprint(sort.asc((5, 1, 9, 3)), sort.desc((5, 1, 9, 3)))"),
    "search": ("算法", "查找", "import search\nT = (10, 20, 30)\nprint(search.index(T, 20), search.max_of(T))"),
    "statistics": ("算法", "统计", "import statistics\nT = (2, 4, 6, 8)\nprint(statistics.mean(T), statistics.median(T), statistics.span(T))"),
    "strutil": ("算法", "字符串工具", "from strutil import reverse, upper\nprint(reverse(\"abc\"), upper(\"aBc\"))"),
    "font": ("显示", "5x7 ASCII 字库", "import font\nprint(font.glyph_width(65), font.glyph_col(65, 0))"),
    "ssd1306": ("显示", "OLED 128x64", "import ssd1306\nssd1306.init(12, 14)\nssd1306.clear()\nssd1306.text(0, 0, \"Hello\")\nssd1306.show()"),
    "lcd1602": ("显示", "LCD 1602 字符屏", "import lcd1602\nlcd1602.init(7, 8, 9, 10, 11, 12)\nlcd1602.print(\"Hello\")\nlcd1602.print_at(1, 0, \"World\")"),
    "lcd2004": ("显示", "LCD 2004 字符屏", "import lcd2004\nlcd2004.init(7, 8, 9, 10, 11, 12)\nlcd2004.print_at(0, 0, \"Line 1\")"),
    "max7219": ("显示", "LED 点阵驱动", "import max7219\nmax7219.init(1, 2, 3)\nmax7219.setup()\nmax7219.show_row(1, 0x81)"),
    "ht1621": ("显示", "段码 LCD 驱动", "import ht1621\nht1621.init(1, 2, 3)\nht1621.setup()\nht1621.write(0, 0x0F)"),
    "tm1637": ("显示", "四位数码管", "import tm1637\ntm1637.init(1, 2)\ntm1637.show_number(1234)"),
    "i2c": ("通信", "软件 I2C", "import i2c\ni2c.init(12, 14)\ni2c.write_reg(0x3C, 0x00, 0xAF)"),
    "spi": ("通信", "软件 SPI", "import spi\nspi.init(1, 2, 3)\nv = spi.transfer(0xFF)"),
    "onewire": ("通信", "单总线驱动", "import onewire\nonewire.init(5)\nprint(onewire.reset())"),
    "softuart": ("通信", "软件串口发送", "import softuart\nsoftuart.init(5, 9600)\nsoftuart.write(\"Hi\")"),
    "pcf8574": ("通信", "I2C IO 扩展", "import pcf8574\npcf8574.init(12, 14, 0x20)\npcf8574.set_bit(0)"),
    "ds18b20": ("传感器", "DS18B20 温度", "import ds18b20\nds18b20.init(5)\nprint(ds18b20.read_c10())"),
    "dht11": ("传感器", "DHT11 温湿度", "import dht11\ndht11.init(6)\nif dht11.read():\n    print(dht11.temp, dht11.humi)"),
    "dht22": ("传感器", "DHT22 温湿度", "import dht22\ndht22.init(6)\nif dht22.read():\n    print(dht22.temp10, dht22.humi10)"),
    "hcsr04": ("传感器", "超声波测距", "import hcsr04\nhcsr04.init(3, 4)\nprint(hcsr04.read_cm())"),
    "bh1750": ("传感器", "BH1750 光照", "import bh1750\nbh1750.init(12, 14)\nprint(bh1750.read_lux())"),
    "mpu6050": ("传感器", "MPU6050 六轴", "import mpu6050\nmpu6050.init(12, 14, 0)\nprint(mpu6050.accel_x())"),
    "hx711": ("传感器", "HX711 称重", "import hx711\nhx711.init(3, 4)\nprint(hx711.read_raw())"),
    "ir": ("传感器", "红外遥控", "import ir\nir.init(5)\nprint(ir.read_cmd())"),
    "encoder": ("传感器", "旋转编码器", "import encoder\nencoder.init(2, 3)\nprint(encoder.update(), encoder.position())"),
    "keypad": ("传感器", "4x4 矩阵键盘", "import keypad\nkeypad.init(1, 2, 3, 4, 5, 6, 7, 8)\nprint(keypad.scan())"),
    "servo": ("执行器", "舵机控制", "import servo\nservo.init(4)\nservo.write_deg(90)"),
    "stepper": ("执行器", "步进电机", "import stepper\nstepper.init(4, 5, 6, 7)\nstepper.step(100, 1, 2)"),
    "ws2812": ("执行器", "RGB 灯珠", "import ws2812\nws2812.init(3, 8)\nws2812.fill(255, 0, 0)\nws2812.show()"),
    "pwm": ("执行器", "软件 PWM", "from machine import Pin\nimport pwm\np = Pin(5, Pin.OUT)\npwm.pulse(p, 50, 100)"),
    "tone": ("执行器", "蜂鸣器发声", "from machine import Pin\nimport tone\nb = Pin(3, Pin.OUT)\ntone.beep(b, 100)"),
    "gpio": ("执行器", "GPIO 快捷操作", "from machine import Pin\nimport gpio\nled = Pin(13, Pin.OUT)\ngpio.toggle(led)"),
    "eeprom": ("存储", "I2C EEPROM", "import eeprom\neeprom.init(12, 14, 0x50)\neeprom.write_byte(0, 42)\nprint(eeprom.read_byte(0))"),
    "ds3231": ("存储", "DS3231 时钟", "import ds3231\nds3231.init(12, 14, 0)\nprint(ds3231.hours(), ds3231.minutes(), ds3231.seconds())"),
    "ds1302": ("存储", "DS1302 时钟", "import ds1302\nds1302.init(5, 6, 7)\nprint(ds1302.seconds())"),
    "ringbuf": ("数据结构", "环形缓冲", "import ringbuf\nringbuf.clear()\nringbuf.push(11)\nprint(ringbuf.pop())"),
    "queue": ("数据结构", "队列", "import queue\nqueue.clear()\nqueue.push(100)\nprint(queue.pop())"),
    "stack": ("数据结构", "栈", "import stack\nstack.clear()\nstack.push(5)\nprint(stack.pop())"),
    "fmt": ("系统", "串口格式化输出", "import fmt\nfmt.write_hex_byte(171)\nfmt.newline()\nfmt.write_uint(1234)"),
}


def _first_doc_line(name: str) -> str:
    try:
        src = get_source(name)
    except OSError:
        return ""
    text = src.lstrip()
    if not text.startswith('"""'):
        return ""
    end = text.find('"""', 3)
    if end < 0:
        return ""
    doc = text[3:end].strip()
    return doc.splitlines()[0].strip() if doc else ""


def _build_catalog() -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    for name in library_names():
        meta = _CATALOG_META.get(name)
        if meta is not None:
            cat, title, example = meta
            summary = _first_doc_line(name)
        else:
            cat, title, example, summary = "其他", name, "import %s" % name, _first_doc_line(name)
        out[name] = {"category": cat, "title": title, "summary": summary, "example": example}
    return out


CATALOG: Dict[str, Dict[str, str]] = _build_catalog()


def list_libraries() -> List[Dict[str, str]]:
    """返回所有内置库的目录信息（name / title / category / summary / example）。"""
    out: List[Dict[str, str]] = []
    for name in library_names():
        meta = CATALOG.get(name, {})
        out.append({
            "name": name,
            "title": meta.get("title", name),
            "category": meta.get("category", "其他"),
            "summary": meta.get("summary", ""),
            "example": meta.get("example", "import %s" % name),
        })
    return out


def library_categories() -> List[str]:
    """按目录中首次出现的顺序返回所有分类名。"""
    cats: List[str] = []
    for item in list_libraries():
        if item["category"] not in cats:
            cats.append(item["category"])
    return cats
