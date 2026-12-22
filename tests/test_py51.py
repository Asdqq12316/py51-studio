"""py51 自动化测试：汇编器、编译器、运行时、模拟器、HEX、设备库、ISP 帧、C 后端。"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from py51 import bytecode as bc  # noqa: E402
from py51.asm8051 import AsmError, assemble  # noqa: E402
from py51.cbackend import generate_c  # noqa: E402
from py51.compiler import CompileError, compile_source  # noqa: E402
from py51.devices import DEFAULT_DEVICE, all_devices, families, get, search  # noqa: E402
from py51.hexfile import HexError, from_ihex, ihex_to_bytes, to_ihex  # noqa: E402
from py51.pipeline import BuildError, build, build_vm, default_baud, simulate  # noqa: E402

DEV = "STC8H8K64U"
DEV89 = "STC89C52RC"


def run_py(src: str, chip: str = DEV, clock=None, baud=None, uart_input: bytes = b"", max_cycles=8_000_000):
    dev = get(chip)
    return simulate(src, dev, clock, baud, max_cycles=max_cycles, uart_input=uart_input)


def run_out(src: str, chip: str = DEV, **kw) -> str:
    return run_py(src, chip, **kw).output


class TestAssembler(unittest.TestCase):
    def test_basic_encodings(self):
        r = assemble("""
            ORG 0x0000
            LJMP start
            ORG 0x0030
        start:
            MOV  SP, #0x7F
            MOV  A, #0x12
            MOV  R0, A
            MOV  DPTR, #0x1234
            MOVX @DPTR, A
            INC  DPTR
            CLR  A
            MOVC A, @A+DPTR
            SJMP start
            NOP
        """)
        code = bytes(r.image)
        self.assertEqual(code[0:3], bytes([0x02, 0x00, 0x30]))
        self.assertEqual(code[0x30:0x33], bytes([0x75, 0x81, 0x7F]))
        self.assertEqual(code[0x33:0x35], bytes([0x74, 0x12]))
        self.assertEqual(code[0x35], 0xF8)
        self.assertEqual(code[0x36:0x39], bytes([0x90, 0x12, 0x34]))
        self.assertEqual(code[0x39], 0xF0)
        self.assertEqual(code[0x3A], 0xA3)
        self.assertEqual(code[0x3B], 0xE4)
        self.assertEqual(code[0x3C], 0x93)
        self.assertEqual(code[0x3D:0x3F], bytes([0x80, 0xF1]))   # SJMP 0x30
        self.assertEqual(code[0x3F], 0x00)

    def test_expressions_and_equ(self):
        r = assemble("""
            ORG 0x0000
        VAL EQU 0x20 + 4
            MOV A, #LOW(0x1234)
            MOV B, #HIGH(0x1234)
            MOV R0, #(1 << 3) | 1
            MOV R1, #VAL * 2
            MOV R2, #'A'
        """)
        self.assertEqual(list(r.image[0:2]), [0x74, 0x34])          # MOV A, #LOW(0x1234)
        self.assertEqual(list(r.image[2:5]), [0x75, 0xF0, 0x12])    # MOV B, #HIGH(0x1234)
        self.assertEqual(list(r.image[5:7]), [0x78, 0x09])          # MOV R0, #(1<<3)|1
        self.assertEqual(list(r.image[7:9]), [0x79, 0x48])          # MOV R1, #(0x24)*2
        self.assertEqual(list(r.image[9:11]), [0x7A, 0x41])         # MOV R2, #'A'

    def test_jump_range_error(self):
        with self.assertRaises(AsmError):
            assemble("""
                ORG 0x0000
                SJMP far
                DS 200
            far: NOP
            """)

    def test_unknown_mnemonic(self):
        with self.assertRaises(AsmError):
            assemble("FOO A, #1")

    def test_db_dw(self):
        r = assemble('ORG 0\n DB 1, 2, "ab", \'x\'\n DW 0x1234, 0xABCD\n')
        self.assertEqual(bytes(r.image), bytes([1, 2, 97, 98, 120, 0x12, 0x34, 0xAB, 0xCD]))


class TestDevices(unittest.TestCase):
    def test_database(self):
        ds = all_devices()
        self.assertGreater(len(ds), 120)
        self.assertIn("STC8H", families())
        self.assertIn("STC89", families())
        self.assertIn("STC32", families())
        self.assertEqual(get("stc8h8k64u").name, "STC8H8K64U")
        self.assertEqual(get("STC89C52RC").flash, 8192)
        self.assertFalse(get("STC32G12K128").supported)
        self.assertTrue(get(DEV).supported)
        self.assertEqual(len(search("STC8H", "STC8H")), len(search("", "STC8H")))
        with self.assertRaises(KeyError):
            get("NOT_A_CHIP")

    def test_default_baud(self):
        self.assertEqual(default_baud(get(DEV89)), 9600)
        self.assertEqual(default_baud(get(DEV)), 115200)


class TestHex(unittest.TestCase):
    def test_roundtrip(self):
        data = bytes(range(256)) * 3
        text = to_ihex(data)
        self.assertTrue(text.strip().endswith(":00000001FF"))
        mem = from_ihex(text)
        self.assertEqual(bytes(mem[i] for i in range(len(data))), data)
        base, raw = ihex_to_bytes(text)
        self.assertEqual(base, 0)
        self.assertEqual(raw, data)

    def test_checksum_error(self):
        text = to_ihex(b"\x01\x02\x03")
        bad = text.replace(":03000000010203F7", ":03000000010203F8")
        with self.assertRaises(HexError):
            from_ihex(bad)


class TestCompilerErrors(unittest.TestCase):
    def check_error(self, src: str, keyword: str):
        with self.assertRaises(CompileError) as ctx:
            compile_source(src, xram_limit=256)
        self.assertIn(keyword, str(ctx.exception))

    def test_errors(self):
        self.check_error("x = 1.5\n", "字面量")
        self.check_error("x = 7 / 2\n", "整除")
        self.check_error("print(undefined_var)\n", "未定义")
        self.check_error("foo()\n", "未定义")
        self.check_error("x = {1, 2}\n", "集合")
        self.check_error("def f(n):\n    return f(n - 1)\n", "递归")
        self.check_error("x = 1\nx = 'abc'\n", "字符串")
        self.check_error("x = 1\nfor i in x:\n    pass\n", "range")
        self.check_error("x = 1\nif x < 2 < 3:\n    pass\n", "连续比较")
        self.check_error("class A:\n    pass\n", "class")
        self.check_error("import os\n", "不支持的模块")
        self.check_error("x = 1\ny = x ** 2\n", "幂运算")

    def test_too_many_vars(self):
        # x 被赋值两次，是运行时变量；其余变量从 x 取值，同样无法在编译期折叠
        src = "x = 1\nx = x\n" + "\n".join("v%d = x" % i for i in range(200)) + "\n"
        with self.assertRaises(CompileError) as ctx:
            compile_source(src, xram_limit=256)
        self.assertIn("XRAM", str(ctx.exception))

    def test_syntax_error_has_line(self):
        with self.assertRaises(CompileError) as ctx:
            compile_source("x = 1\nif x\n    pass\n", xram_limit=256)
        self.assertEqual(ctx.exception.lineno, 2)


class TestRuntimeSemantics(unittest.TestCase):
    def test_arithmetic(self):
        out = run_out("""
a = -7
b = 2
print(a // b, a % b, 7 // -2, 7 % -2, -7 // -2, -7 % -2)
print(17 // 5, 17 % 5, -17 // 5, -17 % 5)
p = 300
q = 300
m = -32768
n = 32767
print(p * q, m - 1, n + 1)
print((0x55 & 0x0F), (0x50 | 0x0F), (0xFF ^ 0x0F), (1 << 7), (256 >> 3), (~0 & 0xFF), -(-5))
z = 0
print(7 // z, 7 % z)
""")
        self.assertEqual(out, "-4 1 -4 -1 3 -1\n3 2 -4 3\n24464 32767 -32768\n5 95 240 128 32 255 5\n32767 0\n")

    def test_bool_logic(self):
        out = run_out("""
print(0 or 5, 0 and 5, 3 and 4, 3 or 4, not 0, not 7)
print(1 < 2, 2 <= 2, 3 > 4, 3 >= 3, 5 == 5, 5 != 5)
print(-1 < 0, -32768 < 32767, 32767 > -1)
print(abs(-5), abs(7), bool(0), bool(9), int(9))
""")
        self.assertEqual(out, "5 0 4 3 1 0\n1 1 0 1 1 0\n1 1 1\n5 7 0 1 9\n")

    def test_control_flow(self):
        out = run_out("""
i = 0
s = 0
while i < 10:
    i += 1
    if i % 2 == 0:
        continue
    if i > 7:
        break
    s += i
print('while', s, i)
for k in range(3):
    print('a', k)
for k in range(10, 0, -3):
    print('b', k)
step = 2
for k in range(1, 8, step):
    print('c', k)
for k in range(5, 0, -step):
    print('d', k)
""")
        self.assertEqual(out, "while 16 9\na 0\na 1\na 2\nb 10\nb 7\nb 4\nb 1\nc 1\nc 3\nc 5\nc 7\nd 5\nd 3\nd 1\n")

    def test_functions(self):
        out = run_out("""
def square(x):
    return x * x
def add(a, b):
    return a + b
def classify(n):
    if n < 0:
        return -1
    elif n == 0:
        return 0
    return 1
total = 0
for n in range(1, 6):
    total = add(total, square(n))
print(total, classify(-5), classify(0), classify(9))
def noret(x):
    x += 1
print(noret(1), add(add(1, 2), square(3)))
""")
        self.assertEqual(out, "55 -1 0 1\n0 12\n")

    def test_print_options(self):
        out = run_out("""
print()
print("a", "b", sep="-")
print("no newline", end="")
print("|done")
print("x" + "y", 1, -2)
""")
        self.assertEqual(out, "\na-b\nno newline|done\nxy 1 -2\n")

    def test_main_guard(self):
        out = run_out("""
if __name__ == "__main__":
    print("main")
""")
        self.assertEqual(out, "main\n")

    def test_globals_shared_with_functions(self):
        out = run_out("""
counter = 0
def bump():
    global counter
    counter += 2
    return counter
bump()
bump()
print(counter, bump())
""")
        self.assertEqual(out, "4 6\n")

    def test_global_requires_declaration(self):
        with self.assertRaises(CompileError) as ctx:
            compile_source("x = 1\ndef f():\n    x += 1\n", xram_limit=256)
        self.assertIn("global", str(ctx.exception))

    def test_pin_write_read(self):
        res = run_py("""
from machine import Pin
led = Pin(13, Pin.OUT)
led.value(1)
a = led.value()
led.value(0)
b = led.value()
led.toggle()
c = led.value()
led.on()
d = led.value()
led.off()
e = led.value()
print(a, b, c, d, e)
""")
        self.assertEqual(res.output, "1 0 1 1 0\n")
        p1_writes = [v for a, v in res.port_writes if a == 0x90]
        self.assertIn(0xDF, p1_writes)   # P1.5 拉低
        self.assertIn(0xFF, p1_writes)   # P1.5 拉高

    def test_uart(self):
        res = run_py("""
from machine import UART
u = UART(0, 115200)
u.write(65)
u.write(66)
c = u.read()
d = u.read()
print(c, d)
""", uart_input=b"Z9")
        self.assertEqual(res.output, "AB90 57\n")

    def test_delay_no_hang(self):
        res = run_py("""
import time
time.sleep_ms(2)
time.sleep_us(50)
print("ok")
""")
        self.assertEqual(res.output, "ok\n")
        self.assertTrue(res.halted)

    def test_compile_time_constants(self):
        out = run_out("""
from micropython import const
X = const(3)
T = (10, 20, 30, 40)
L = [1, 2, 3]
D = {"a": 1, "b": 2}
S = "Hello"
print(T[0], T[-1], T[1:3], T[::-1])
print(len(T), len(L), len(D), len(S))
print("a" in D, "z" not in D, 20 in T, 99 in T)
print(T + (50,), L * 2, S + "!", S[1:4])
print(f"X={X} hex={X:04X} bin={X:08b}")
a, b, c = T[0], T[1], T[2]
print(a, b, c)
for x in T[:3]:
    print("t", x)
for i in range(4):
    print("i", i, T[i])
for a, b in ((1, 2), (3, 4)):
    print("p", a, b)
print(abs(-7), min(T), max(L), chr(65), ord("A"), str(T), repr("hi"), int("42"), bool(T), round(3))
""")
        self.assertEqual(out, (
            "10 40 (20, 30) (40, 30, 20, 10)\n"
            "4 3 2 5\n"
            "1 1 1 0\n"
            "(10, 20, 30, 40, 50) [1, 2, 3, 1, 2, 3] Hello! ell\n"
            "X=3 hex=0003 bin=00000011\n"
            "10 20 30\n"
            "t 10\nt 20\nt 30\n"
            "i 0 10\ni 1 20\ni 2 30\ni 3 40\n"
            "p 1 2\np 3 4\n"
            "7 10 3 A 65 (10, 20, 30, 40) 'hi' 42 1 3\n"
        ))

    def test_pure_function_folding(self):
        src = """
TABLE = (5, 6, 7)
def get(i):
    return TABLE[i]
def first(t):
    return t[0]
def banner(name, n):
    return "=" * n + " " + name + " " + "=" * n
def fact(n):
    r = 1
    while n > 1:
        r = r * n
        n = n - 1
    return r
print(get(0), get(1), get(2), first(TABLE))
print(banner("py51", 5))
print(fact(6))
"""
        prog = compile_source(src, xram_limit=256)
        self.assertEqual(prog.functions, {})   # 纯函数调用全部在编译期折叠，不生成函数字节码
        self.assertEqual(prog.globals, {})
        self.assertEqual(run_out(src), "5 6 7 5\n===== py51 =====\n720\n")

    def test_runtime_function_still_works(self):
        out = run_out("""
def square(x):
    return x * x
def show(x):
    print("v =", x)
    return x * 2
v = 3
v = v + 1
r = show(v)
print(square(v), r)
""")
        self.assertEqual(out, "v = 4\n16 8\n")

    def test_const_propagation_saves_xram(self):
        prog = compile_source("A = 1\nB = A + 2\nT = (1, 2, 3)\nprint(B, T[2])\n", xram_limit=256)
        self.assertEqual(prog.xram_used, 0)
        self.assertEqual(prog.globals, {})

    def test_const_errors(self):
        cases = [
            ("x = 1\nx = x\nT = (x, 2)\n", "元组"),
            ("T = (1, 2)\nT[0] = 5\n", "下标"),
            ("L = [1, 2]\nL.append(3)\n", "append"),
            ("T = (1, 2)\ndef f(t):\n    return t[0]\nx = 1\nx = x\nprint(f(x))\n", "下标"),
            ("T = (1, 2)\nx = 1\nx = x\nT[x] = 5\n", "下标"),
            ("D = {'a': 1}\nprint(D['b'])\n", "字典"),
            ("T = (1, 2)\na, b, c = T\n", "解包"),
            ("T = (1, 2)\nfor v in T.values():\n    pass\n", "range"),
        ]
        for src, keyword in cases:
            with self.assertRaises(CompileError) as ctx:
                compile_source(src, xram_limit=256)
            self.assertIn(keyword, str(ctx.exception), src)


class TestBuildAndHex(unittest.TestCase):
    def test_build_hex_structure(self):
        res = build_vm(open(os.path.join(ROOT, "examples", "hello.py"), encoding="utf-8").read(), get(DEV))
        self.assertTrue(res.hex_text.startswith(":"))
        self.assertTrue(res.hex_text.strip().endswith(":00000001FF"))
        mem = from_ihex(res.hex_text)
        self.assertEqual(mem[0], 0x02)                       # LJMP start
        self.assertEqual(mem[1] * 256 + mem[2], 0x0030)
        self.assertEqual(bytes(mem[i] for i in range(len(res.image))), bytes(res.image))
        self.assertEqual(res.code_size, len(res.image))
        self.assertLess(res.code_size, res.code_limit)
        self.assertGreater(res.runtime_size, 1000)
        self.assertEqual(res.xram_limit, 7936)
        # 字节码区域应位于运行时之后
        self.assertTrue(res.bytecode_asm)
        self.assertIn("HALT", res.bytecode_asm[-1])

    def test_classic_device_and_uart_params(self):
        res = build_vm("print('hi')", get(DEV89))
        self.assertEqual(res.baud, 9600)
        self.assertAlmostEqual(res.actual_baud, 9600, delta=50)
        # 12T 器件不支持 115200 @ 11.0592MHz，应给出明确报错
        with self.assertRaises(BuildError) as ctx:
            build_vm("print('hi')", get(DEV89), baud=115200)
        self.assertIn("9600", str(ctx.exception))

    def test_1t_baud_error_tolerance(self):
        res = build_vm("print(1)", get(DEV), clock_hz=24e6, baud=115200)
        self.assertLess(res.baud_error, 0.01)
        with self.assertRaises(BuildError):
            build_vm("print(1)", get(DEV), clock_hz=11.0592e6, baud=1_000_000)

    def test_no_uart_chip(self):
        with self.assertRaises(BuildError) as ctx:
            build_vm("print('x')", get("STC15F104E"))
        self.assertIn("串口", str(ctx.exception))
        # 不打印的纯引脚程序可以编译
        res = build_vm("from machine import Pin\nPin(1, Pin.OUT).on()\n", get("STC15F104E"))
        self.assertGreater(res.code_size, 0)

    def test_unsupported_core(self):
        with self.assertRaises(BuildError) as ctx:
            build_vm("print(1)", get("STC32G12K128"))
        self.assertIn("80251", str(ctx.exception))

    def test_flash_overflow_detection(self):
        src = "\n".join("print('%s', %d)" % ("x" * 20, i) for i in range(120)) + "\n"
        with self.assertRaises(BuildError) as ctx:
            build_vm(src, get("STC15F104W"), clock_hz=11.0592e6)
        self.assertIn("Flash", str(ctx.exception))

    def test_xram_check_per_device(self):
        # STC89C52RC 只有 256 字节 XRAM；x 被重复赋值，避免被编译期常量折叠
        src = "x = 1\nx = x\n" + "\n".join("v%d = x" % i for i in range(140)) + "\nprint(1)\n"
        with self.assertRaises(CompileError):
            build_vm(src, get(DEV89))

    def test_examples_run(self):
        for fn in ("hello.py", "walk_light.py", "lookup.py"):
            src = open(os.path.join(ROOT, "examples", fn), encoding="utf-8").read()
            res = simulate(src, get(DEV))
            self.assertTrue(res.halted, fn)
            self.assertTrue(res.output.strip(), fn)
        # blink 是死循环，限制周期数即可（不要求跑完整个延时）
        src = open(os.path.join(ROOT, "examples", "blink.py"), encoding="utf-8").read()
        res = simulate(src, get(DEV), max_cycles=200_000)
        self.assertFalse(res.halted)
        self.assertIn("达到最大仿真周期", res.stop_reason)

    def test_disassemble(self):
        prog = compile_source("x = 1 + 2\nprint(x)\n", xram_limit=256)
        lines = bc.disassemble(bytes(prog.bytecode))
        self.assertTrue(any("HALT" in l for l in lines))
        self.assertTrue(any("PRINT_STR" in l for l in lines))


class TestCBackend(unittest.TestCase):
    def test_generate_c(self):
        src = """
from machine import Pin
import time
def add(a, b):
    return a + b
led = Pin(13, Pin.OUT)
x = add(3, 4)
for i in range(3):
    led.value(i & 1)
    time.sleep_ms(10)
print("x =", x)
"""
        code = generate_c(src, get(DEV), 24e6, 115200)
        self.assertIn("#include <8051.h>", code)
        self.assertIn("__sfr __at(0x8E) SFR_AUXR;", code)
        self.assertIn("void main(void)", code)
        self.assertIn("static int f_add(int p_a, int p_b)", code)
        self.assertIn('prints("x =");', code)
        self.assertIn('prints(" ");', code)
        self.assertIn("print_int(v_x);", code)
        self.assertIn("pin_write(13, 1)", code)
        self.assertIn("pin_write(v_led, (v_i & 1))", code)
        self.assertIn("SFR_AUXR = 0x40;", code)

    def test_c_backend_requires_sdcc(self):
        from py51.cbackend import find_sdcc
        if find_sdcc() is None:
            with self.assertRaises(BuildError) as ctx:
                build("print(1)", get(DEV), backend="c")
            self.assertIn("SDCC", str(ctx.exception))


class TestIspFraming(unittest.TestCase):
    def _host_packet(self, isp, data: bytes) -> bytes:
        import struct
        if isp.protocol == "stc89":
            pkt = bytes([0x46, 0xB9, 0x6A]) + struct.pack(">H", len(data) + 5) + data
            pkt += bytes([sum(pkt[2:]) & 0xFF, 0x16])
        else:
            pkt = bytes([0x46, 0xB9, 0x6A]) + struct.pack(">H", len(data) + 6) + data
            pkt += struct.pack(">H", sum(pkt[2:]) & 0xFFFF) + bytes([0x16])
        return pkt

    def test_payload_extraction_both_protocols(self):
        from py51.isp import StcIsp
        for proto in ("stc89", "stc12"):
            isp = StcIsp("COM_TEST", protocol=proto)
            payload = bytes([0x00, 1, 2, 3, 4, 5, 6, 7])
            pkt = self._host_packet(isp, payload)
            # 把方向字节换成 MCU 并重算校验
            pkt = bytearray(pkt)
            pkt[2] = 0x68
            if proto == "stc89":
                pkt[-2] = sum(pkt[2:-2]) & 0xFF
            else:
                import struct
                pkt[-3:-1] = struct.pack(">H", sum(pkt[2:-3]) & 0xFFFF)
            self.assertEqual(isp._extract_payload(bytes(pkt)), payload)
            # 篡改校验应报错
            bad = bytearray(pkt)
            bad[-2] ^= 0xFF
            with self.assertRaises(Exception):
                isp._extract_payload(bytes(bad))

    def test_flash_image_padding(self):
        from py51.isp import hex_to_flash_image
        img = hex_to_flash_image(to_ihex(b"\x01\x02\x03"), 8192)
        self.assertEqual(len(img) % 128, 0)
        self.assertEqual(img[:3], b"\x01\x02\x03")
        self.assertEqual(img[3:128], b"\xFF" * 125)


class TestLibraries(unittest.TestCase):
    def test_catalog_and_examples_compile(self):
        from py51 import libraries as libs
        names = libs.library_names()
        self.assertGreaterEqual(len(names), 50)
        self.assertIn("ssd1306", names)
        catalog = libs.list_libraries()
        self.assertEqual(len(catalog), len(names))
        for item in catalog:
            self.assertTrue(item["summary"], item["name"])
            self.assertTrue(item["title"], item["name"])
            # 每个库的示例代码都能用默认芯片编译通过
            compile_source(item["example"] + "\n", xram_limit=7936)
            # 以及 import 库名本身可用
            compile_source("import %s\n" % item["name"], xram_limit=7936)

    def test_math_fixed_sim(self):
        out = run_out("""
from math import gcd, isqrt, map_range, clamp, lcm, pow_mod
print(gcd(12, 18), isqrt(17), map_range(512, 0, 1023, 0, 100), clamp(150, -100, 100), lcm(4, 6), pow_mod(2, 10, 1000))
import fixed
a = fixed.from_int(3)
b = fixed.from_int(2)
print(fixed.to_int(a), fixed.mul(a, b), fixed.sin_deg(30), fixed.cos_deg(60))
""")
        self.assertEqual(out, "6 4 50 100 12 24\n3 1536 129 129\n")

    def test_string_and_data_libs(self):
        out = run_out("""
from crc import crc8, crc16
from strutil import reverse, upper, count
import base64, hexutil, calendar, checksum
print(crc8("123456789"), crc16("123456789"))
print(reverse("abc"), upper("aBc"), count("banana", "a"))
print(base64.encode("hello"), base64.decode("aGVsbG8="))
print(hexutil.hex16(48879), hexutil.from_hex("BEEF"))
print(calendar.is_leap(2024), calendar.day_of_week(2024, 5, 1))
print(checksum.xor8("123"))
""")
        self.assertEqual(out, "161 5868\ncba ABC 3\naGVsbG8= hello\nBEEF -16657\n1 3\n48\n")

    def test_runtime_data_libs(self):
        out = run_out("""
import random, ringbuf, queue, stack, sort, filter
random.seed(1)
print(random.randint(1, 6), random.randrange(100))
ringbuf.clear()
ringbuf.push(11)
ringbuf.push(22)
print(ringbuf.count(), ringbuf.pop(), ringbuf.pop(), ringbuf.pop())
queue.clear()
queue.push(100)
queue.push(-2)
print(queue.size(), queue.pop(), queue.pop())
stack.clear()
stack.push(5)
stack.push(300)
print(stack.peek(), stack.pop(), stack.pop(), stack.pop())
sort.clear()
sort.add(5)
sort.add(1)
sort.add(9)
sort.add(3)
sort.run()
print(sort.get(0), sort.get(1), sort.get(2), sort.get(3))
print(filter.ema(100, 200, 128), filter.median3(9, 2, 7))
""")
        self.assertEqual(out, "1 51\n2 11 22 -1\n2 100 -2\n300 300 5 -1\n1 3 5 9\n150 7\n")

    def test_bytearray_and_flash_table(self):
        out = run_out("""
buf = bytearray(8)
i = 0
while i < 8:
    buf[i] = i * 10
    i += 1
buf[3] += 7
T = (100, 200, 300)
S = "AZ"
k = 1
k = k + 1
print(buf[0], buf[3], buf[7], len(buf))
print(T[k], S[k - 1], T[k - 1] + 1)
""")
        self.assertEqual(out, "0 37 70 8\n300 90 201\n")

    def test_ssd1306_draw_logic(self):
        out = run_out("""
import ssd1306
ssd1306.clear()
ssd1306.pixel(5, 3, 1)
print(ssd1306.get_pixel(5, 3), ssd1306.get_pixel(5, 4))
ssd1306.pixel(5, 3, 0)
print(ssd1306.get_pixel(5, 3))
ssd1306._text_char(0, 0, 65)
print(ssd1306.get_pixel(0, 0), ssd1306.get_pixel(1, 1), ssd1306.get_pixel(4, 6))
ssd1306.fill_rect(0, 10, 8, 4, 1)
print(ssd1306.get_pixel(7, 13), ssd1306.get_pixel(8, 13))
""")
        self.assertEqual(out, "1 0\n0\n0 0 1\n1 0\n")

    def test_hardware_libs_compile(self):
        for src in (
            "import lcd1602\nlcd1602.init(7, 8, 9, 10, 11, 12)\nlcd1602.print('Hi')\nlcd1602.print_at(1, 0, 'OK')\n",
            "import lcd2004\nlcd2004.init(7, 8, 9, 10, 11, 12)\nlcd2004.print_at(2, 1, 'AB')\n",
            "import ssd1306\nssd1306.init(12, 14)\nssd1306.text(0, 0, 'Hello')\nssd1306.show()\n",
            "import softuart\nsoftuart.init(5, 9600)\nsoftuart.write('Hi')\n",
            "import i2c, pcf8574\npcf8574.init(12, 14, 0x20)\npcf8574.set_bit(3)\n",
            "import dht11, dht22, ds18b20, hcsr04\nprint(dht11.temp)\n",
            "import keypad, stepper, encoder, hx711, ir, tone, servo, pwm\nprint(1)\n",
            "import max7219, ht1621, tm1637, ws2812, eeprom, ds3231, ds1302, bh1750, mpu6050\nprint(1)\n",
        ):
            compile_source(src, xram_limit=7936)

    def test_gpio_and_encoder_sim(self):
        out = run_out("""
from machine import Pin
import gpio, encoder, keypad
led = Pin(13, Pin.OUT)
gpio.write(led, 0)
print(gpio.read(led))
gpio.toggle(led)
print(gpio.read(led))
encoder.init(2, 3)
print(encoder.update(), encoder.position())
keypad.init(1, 2, 3, 4, 5, 6, 7, 8)
print(keypad.scan())
""")
        self.assertEqual(out, "0\n1\n0 0\n-1\n")

    def test_import_error_lists_libraries(self):
        with self.assertRaises(CompileError) as ctx:
            compile_source("import not_a_lib\n", xram_limit=256)
        self.assertIn("内置库", str(ctx.exception))
        self.assertIn("ssd1306", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
