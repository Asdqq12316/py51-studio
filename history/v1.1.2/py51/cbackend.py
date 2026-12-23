"""C 语言后端：把 Python 子集翻译成 C，再调用 SDCC 生成 HEX。

与内置虚拟机后端的功能基本一致，但需要本机安装 SDCC（http://sdcc.sourceforge.net/）。
SDCC 不在 PATH 中时，可用环境变量 SDCC 指定 sdcc 可执行文件路径。
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple

from .compiler import CompileError
from .devices import Device
from .hexfile import from_ihex, to_ihex
from .pipeline import BuildError, BuildResult, default_baud
from .runtime import compute_uart, delay_constants

_C_KEYWORDS = {"int", "char", "short", "long", "if", "else", "for", "while", "do", "return",
               "break", "continue", "void", "static", "const", "switch", "case", "default",
               "struct", "union", "enum", "typedef", "register", "volatile", "goto", "sizeof"}


def find_sdcc() -> Optional[str]:
    env = os.environ.get("SDCC")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("sdcc") or shutil.which("sdcc.exe")
    if found:
        return found
    candidates = [
        r"C:\Program Files\SDCC\bin\sdcc.exe",
        r"C:\Program Files (x86)\SDCC\bin\sdcc.exe",
        r"C:\SDCC\bin\sdcc.exe",
        r"D:\SDCC\bin\sdcc.exe",
        os.path.expanduser(r"~\SDCC\bin\sdcc.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def _cname(prefix: str, name: str) -> str:
    safe = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in name)
    if not safe or safe[0].isdigit():
        safe = "_" + safe
    return prefix + safe


class CGenerator:
    def __init__(self, device: Device, clock_hz: float, baud: int):
        self.device = device
        self.clock_hz = clock_hz
        self.baud = baud
        self.globals: Dict[str, str] = {}
        self.functions: Dict[str, ast.FunctionDef] = {}
        self.imports: Dict[str, Tuple[str, Optional[str]]] = {}
        self.lines: List[str] = []
        self.indent = 1
        self.tmp_count = 0
        self.fn_locals: Dict[str, str] = {}
        self.fn_temps: List[str] = []
        self.current_fn: Optional[str] = None

    # ------------------------------------------------------------------
    def emit(self, text: str) -> None:
        self.lines.append("    " * self.indent + text)

    def new_temp(self) -> str:
        self.tmp_count += 1
        name = "_t%d" % self.tmp_count
        self.fn_temps.append(name)
        return name

    def c_var(self, name: str) -> str:
        if self.current_fn is not None and name in self.fn_locals:
            return self.fn_locals[name]
        if name in self.globals:
            return self.globals[name]
        raise CompileError("未定义的变量: %s" % name)

    # ------------------------------------------------------------------
    def resolve_ref(self, node: ast.AST) -> Optional[Tuple[str, Optional[str]]]:
        if isinstance(node, ast.Name) and node.id in self.imports:
            return self.imports[node.id]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            base = self.imports.get(node.value.id)
            if base is not None and base[1] is None:
                return (base[0], node.attr)
        return None

    def const_int(self, node: ast.AST) -> Optional[int]:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return int(node.value)
            if isinstance(node.value, int):
                return node.value
            return None
        if isinstance(node, ast.UnaryOp):
            v = self.const_int(node.operand)
            if v is None:
                return None
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, ast.UAdd):
                return v
            if isinstance(node.op, ast.Invert):
                return ~v
            if isinstance(node.op, ast.Not):
                return int(v == 0)
        return None

    def const_str(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a = self.const_str(node.left)
            b = self.const_str(node.right)
            if a is not None and b is not None:
                return a + b
        return None

    def int_literal(self, v: int) -> str:
        if -32768 <= v <= 32767:
            return "%d" % v
        if -32768 <= v <= 65535:
            return "((int)0x%04X)" % (v & 0xFFFF)
        raise CompileError("整数常量超出 16 位范围: %d" % v)

    # ------------------------------------------------------------------
    def expr(self, node: ast.AST) -> str:
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                return "1" if v else "0"
            if isinstance(v, int):
                return self.int_literal(v)
            raise CompileError("不支持的字面量: %r" % (v,))
        if isinstance(node, ast.Name):
            if node.id == "__name__":
                raise CompileError("__name__ 仅支持用于 if __name__ == \"__main__\": 判断")
            return self.c_var(node.id)
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Div):
                raise CompileError("不支持真除法 `/`，请使用整除 `//`")
            if isinstance(node.op, ast.Pow):
                raise CompileError("不支持幂运算 `**`")
            ops = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.FloorDiv: "/", ast.Mod: "%",
                   ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>"}
            op = ops.get(type(node.op))
            if op is None:
                raise CompileError("不支持的运算符")
            cv = self.const_int(node)
            if cv is not None:
                return self.int_literal(cv)
            return "(%s %s %s)" % (self.expr(node.left), op, self.expr(node.right))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return "(-%s)" % self.expr(node.operand)
            if isinstance(node.op, ast.UAdd):
                return self.expr(node.operand)
            if isinstance(node.op, ast.Not):
                return "(!%s)" % self.expr(node.operand)
            if isinstance(node.op, ast.Invert):
                return "(~%s)" % self.expr(node.operand)
            raise CompileError("不支持的一元运算符")
        if isinstance(node, ast.BoolOp):
            op = "&&" if isinstance(node.op, ast.And) else "||"
            return "(" + (" %s " % op).join(self.expr(v) for v in node.values) + ")"
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                raise CompileError("不支持连续比较，请拆成两个比较用 and 连接")
            ops = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}
            op = ops.get(type(node.ops[0]))
            if op is None:
                raise CompileError("不支持的比较运算符")
            return "(%s %s %s)" % (self.expr(node.left), op, self.expr(node.comparators[0]))
        if isinstance(node, ast.IfExp):
            return "(%s ? %s : %s)" % (self.expr(node.test), self.expr(node.body), self.expr(node.orelse))
        if isinstance(node, ast.Call):
            return self.call_expr(node)
        if isinstance(node, (ast.List, ast.Tuple, ast.Dict, ast.Set)):
            raise CompileError("不支持列表/元组/字典/集合")
        if isinstance(node, ast.JoinedStr):
            raise CompileError("不支持 f-string")
        raise CompileError("不支持的表达式: %s" % type(node).__name__)

    def call_expr(self, node: ast.Call) -> str:
        func = node.func
        if isinstance(func, ast.Name) and func.id == "print":
            raise CompileError("print() 只能作为独立语句使用（C 后端）")
        ref = self.resolve_ref(func)
        if ref is not None:
            mod, attr = ref
            if mod == "time" and attr in ("sleep_ms", "sleep_us"):
                if len(node.args) != 1:
                    raise CompileError("%s() 需要 1 个参数" % attr)
                return "delay_%s(%s)" % ("ms" if attr == "sleep_ms" else "us", self.expr(node.args[0]))
            if mod == "machine" and attr == "Pin":
                if not 1 <= len(node.args) <= 2:
                    raise CompileError("Pin(pin[, mode]) 需要 1~2 个参数")
                # 构造时把引脚置高，保证准双向口可读
                return "(pin_write(%s, 1) + %s * 0)" % (self.expr(node.args[0]), self.expr(node.args[0]))
            if mod == "machine" and attr == "UART":
                if not 1 <= len(node.args) <= 3:
                    raise CompileError("UART(id[, baudrate]) 需要 1~3 个参数")
                return self.expr(node.args[0])
            raise CompileError("不支持的函数: %s.%s" % (mod, attr))
        if isinstance(func, ast.Name):
            name = func.id
            if name == "abs":
                return "((%s) < 0 ? -(%s) : (%s))" % ((self.expr(node.args[0]),) * 3)
            if name in ("int", "round"):
                return self.expr(node.args[0])
            if name == "bool":
                return "((%s) != 0)" % self.expr(node.args[0])
            if name in self.functions:
                fn = self.functions[name]
                if len(node.args) != len(fn.args.args):
                    raise CompileError("函数 %s 参数个数不匹配" % name)
                return "%s(%s)" % (_cname("f_", name), ", ".join(self.expr(a) for a in node.args))
            raise CompileError("未定义的函数: %s" % name)
        if isinstance(func, ast.Attribute):
            method = func.attr
            if method == "value":
                if len(node.args) == 0:
                    return "pin_read(%s)" % self.expr(func.value)
                if len(node.args) == 1:
                    return "pin_write(%s, %s)" % (self.expr(func.value), self.expr(node.args[0]))
                raise CompileError("value() 只接受 0 或 1 个参数")
            if method in ("on", "off"):
                return "pin_write(%s, %d)" % (self.expr(func.value), 1 if method == "on" else 0)
            if method == "toggle":
                return "pin_write(%s, !pin_read(%s))" % (self.expr(func.value), self.expr(func.value))
            if method == "write":
                return "uart_write(%s)" % self.expr(node.args[0])
            if method == "read":
                return "uart_read()"
            raise CompileError("不支持的方法调用: .%s()" % method)
        raise CompileError("不支持的调用形式")

    # ------------------------------------------------------------------
    def stmt(self, node: ast.AST) -> None:
        if isinstance(node, ast.Expr):
            v = node.value
            if isinstance(v, ast.Constant):
                return
            if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "print":
                self.print_stmt(v)
                return
            self.emit("%s;" % self.expr(v))
            return
        if isinstance(node, ast.Pass):
            return
        if isinstance(node, ast.Assign):
            val = self.expr(node.value)
            for t in node.targets:
                if not isinstance(t, ast.Name):
                    raise CompileError("只支持给单个变量赋值")
                self.emit("%s = %s;" % (self.c_var(t.id), val))
            return
        if isinstance(node, ast.AnnAssign):
            if node.value is not None:
                self.emit("%s = %s;" % (self.c_var(node.target.id), self.expr(node.value)))
            return
        if isinstance(node, ast.AugAssign):
            ops = {ast.Add: "+=", ast.Sub: "-=", ast.Mult: "*=", ast.FloorDiv: "/=", ast.Mod: "%=",
                   ast.BitAnd: "&=", ast.BitOr: "|=", ast.BitXor: "^=", ast.LShift: "<<=", ast.RShift: ">>="}
            op = ops.get(type(node.op))
            if op is None:
                raise CompileError("不支持的增量运算符")
            self.emit("%s %s %s;" % (self.c_var(node.target.id), op, self.expr(node.value)))
            return
        if isinstance(node, ast.If):
            self.emit("if (%s) {" % self._cond(node.test))
            self.indent += 1
            for s in node.body:
                self.stmt(s)
            self.indent -= 1
            if node.orelse:
                self.emit("} else {")
                self.indent += 1
                for s in node.orelse:
                    self.stmt(s)
                self.indent -= 1
            self.emit("}")
            return
        if isinstance(node, ast.While):
            self.emit("while (%s) {" % self._cond(node.test))
            self.indent += 1
            for s in node.body:
                self.stmt(s)
            self.indent -= 1
            self.emit("}")
            return
        if isinstance(node, ast.For):
            self.for_stmt(node)
            return
        if isinstance(node, ast.Break):
            self.emit("break;")
            return
        if isinstance(node, ast.Continue):
            self.emit("continue;")
            return
        if isinstance(node, ast.Return):
            self.emit("return %s;" % (self.expr(node.value) if node.value is not None else "0"))
            return
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ("time", "machine"):
                    raise CompileError("不支持的模块: %s" % a.name)
                self.imports[a.asname or a.name] = (a.name, None)
            return
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod not in ("time", "machine"):
                raise CompileError("不支持的模块: %s" % mod)
            for a in node.names:
                self.imports[a.asname or a.name] = (mod, a.name)
            return
        if isinstance(node, ast.Global):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            raise CompileError("函数/类定义只能写在模块顶层")
        raise CompileError("不支持的语句: %s" % type(node).__name__)

    def _cond(self, node: ast.AST) -> str:
        if self.is_main_guard(node):
            return "1"
        return self.expr(node)

    def is_main_guard(self, node: ast.AST) -> bool:
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            return False
        left, right, op = node.left, node.comparators[0], node.ops[0]
        if not isinstance(op, (ast.Eq, ast.Is)):
            return False
        if isinstance(left, ast.Name) and left.id == "__name__":
            return isinstance(right, ast.Constant) and right.value == "__main__"
        if isinstance(right, ast.Name) and right.id == "__name__":
            return isinstance(left, ast.Constant) and left.value == "__main__"
        return False

    def print_stmt(self, node: ast.Call) -> None:
        sep, end = " ", "\n"
        for kw in node.keywords:
            if kw.arg == "sep":
                sep = self.const_str(kw.value) or " "
            elif kw.arg == "end":
                end = self.const_str(kw.value) if self.const_str(kw.value) is not None else "\n"
            else:
                raise CompileError("print() 不支持参数 %s=" % kw.arg)
        parts: List[str] = []
        for i, arg in enumerate(node.args):
            if i and sep:
                parts.append("prints(%s);" % self._c_string(sep))
            s = self.const_str(arg)
            if s is not None:
                if s:
                    parts.append("prints(%s);" % self._c_string(s))
            else:
                parts.append("print_int(%s);" % self.expr(arg))
        if end:
            parts.append("prints(%s);" % self._c_string(end))
        for p in parts:
            self.emit(p)

    def _c_string(self, text: str) -> str:
        out = ['"']
        for ch in text.encode("utf-8"):
            if ch == 0x22:
                out.append('\\"')
            elif ch == 0x5C:
                out.append("\\\\")
            elif ch == 0x0A:
                out.append("\\n")
            elif ch == 0x0D:
                out.append("\\r")
            elif ch == 0x09:
                out.append("\\t")
            elif 32 <= ch < 127:
                out.append(chr(ch))
            else:
                out.append("\\x%02X" % ch)
        out.append('"')
        return "".join(out)

    def for_stmt(self, node: ast.For) -> None:
        if node.orelse:
            raise CompileError("不支持 for ... else")
        if not isinstance(node.target, ast.Name):
            raise CompileError("for 循环变量必须是单个名称")
        it = node.iter
        if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"):
            raise CompileError("for 循环只支持 range(...)")
        args = it.args
        if len(args) == 1:
            start, stop, step = "0", self.expr(args[0]), "1"
        elif len(args) == 2:
            start, stop, step = self.expr(args[0]), self.expr(args[1]), "1"
        else:
            start, stop, step = self.expr(args[0]), self.expr(args[1]), self.expr(args[2])
        var = self.c_var(node.target.id)
        end_t = self.new_temp()
        step_t = self.new_temp()
        self.emit("%s = %s;" % (end_t, stop))
        self.emit("%s = %s;" % (step_t, step))
        self.emit("for (%s = %s; (%s > 0) ? (%s < %s) : (%s > %s); %s += %s) {"
                  % (var, start, step_t, var, end_t, var, end_t, var, step_t))
        self.indent += 1
        for s in node.body:
            self.stmt(s)
        self.indent -= 1
        self.emit("}")

    # ------------------------------------------------------------------
    def collect_assigned(self, node: ast.AST, out: List[str]) -> None:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id not in out:
                    out.append(t.id)
        elif isinstance(node, ast.AugAssign):
            if isinstance(node.target, ast.Name) and node.target.id not in out:
                out.append(node.target.id)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            if isinstance(node.target, ast.Name) and node.target.id not in out:
                out.append(node.target.id)
        elif isinstance(node, ast.For):
            if isinstance(node.target, ast.Name) and node.target.id not in out:
                out.append(node.target.id)
            for s in node.body + node.orelse:
                self.collect_assigned(s, out)
        elif isinstance(node, (ast.If, ast.While)):
            for s in node.body + node.orelse:
                self.collect_assigned(s, out)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return

    def generate(self, source: str) -> str:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            raise CompileError("语法错误: %s" % exc.msg, exc.lineno, exc.offset) from exc

        # 收集顶层函数与全局变量
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                if node.decorator_list or node.args.defaults or node.args.vararg or node.args.kwarg:
                    raise CompileError("函数 %s 暂不支持装饰器/默认参数/*args/**kwargs" % node.name, node.lineno)
                self.functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                raise CompileError("不支持 class", node.lineno)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                self.imports_placeholder = True
        # 顶层 import 先处理，供后续解析
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.stmt(node)
        globals_names: List[str] = []
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.Import, ast.ImportFrom, ast.ClassDef)):
                self.collect_assigned(node, globals_names)
        for name in globals_names:
            self.globals[name] = _cname("v_", name)

        body_lines: List[str] = []
        # 生成 main
        self.current_fn = None
        self.lines = []
        self.indent = 1
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.Import, ast.ImportFrom)):
                continue
            self.stmt(node)
        self.emit("while (1) { }")
        main_body = self.lines

        # 生成函数
        fn_blocks: List[str] = []
        for name, node in self.functions.items():
            self.current_fn = name
            self.fn_locals = {}
            self.fn_temps = []
            self.lines = []
            self.indent = 1
            params = []
            param_names = set()
            for a in node.args.args:
                cname = _cname("p_", a.arg)
                self.fn_locals[a.arg] = cname
                params.append("int %s" % cname)
                param_names.add(cname)
            local_names: List[str] = []
            for s in node.body:
                self.collect_assigned(s, local_names)
            for ln in local_names:
                if ln not in self.fn_locals:
                    self.fn_locals[ln] = _cname("l_", ln)
            for s in node.body:
                self.stmt(s)
            self.emit("return 0;")
            decls = ["    int %s = 0;" % c for c in self.fn_locals.values() if c not in param_names]
            decls += ["    int %s;" % t for t in self.fn_temps]
            fn_blocks.append("static int %s(%s) {\n%s\n%s\n}"
                             % (_cname("f_", name), ", ".join(params) if params else "void",
                                "\n".join(decls), "\n".join(self.lines)))
        self.current_fn = None
        self.fn_locals = {}
        self.fn_temps = []
        return self._wrap(globals_names, main_body, fn_blocks)

    def _wrap(self, globals_names: List[str], main_body: List[str], fn_blocks: List[str]) -> str:
        d = self.device
        clock = self.clock_hz
        uart = compute_uart(d, clock, self.baud)
        ms_count, us_inner, _ = delay_constants(d, clock)
        auxr = uart.auxr if uart is not None else (0x02 if d.mhz_12t else 0x40)

        header = """/* 由 py51 C 后端自动生成，目标: %s (%s 内核) */
#include <8051.h>

__sfr __at(0x8E) SFR_AUXR;
__sfr __at(0xC0) SFR_P4;
__sfr __at(0xC8) SFR_P5;
__sfr __at(0xD8) SFR_P6;
__sfr __at(0xE8) SFR_P7;

""" % (d.name, d.core)
        globals_decl = "\n".join("static int %s;" % self.globals[n] for n in globals_names)

        uart_init = "static void uart_init(void) {\n    SCON = 0x50;\n"
        if uart is None:
            uart_init += "}\n"
        elif uart.mode == "classic":
            uart_init += ("    TMOD = 0x20;\n    PCON = 0x%02X;\n    TH1 = 0x%02X;\n    TL1 = 0x%02X;\n"
                          "    TR1 = 1;\n    TI = 1;\n}\n" % (0x80 if uart.smod else 0x00, uart.th1, uart.th1))
        else:
            uart_init += ("    SFR_AUXR = 0x40;\n    TMOD = 0x00;\n    TL1 = 0x%02X;\n    TH1 = 0x%02X;\n"
                          "    TR1 = 1;\n    TI = 1;\n}\n" % (uart.tl1, uart.th1))

        helpers = """static void putch(char c) {
    while (!TI) { }
    TI = 0;
    SBUF = c;
}

static void prints(const char *s) {
    while (*s) {
        putch(*s++);
    }
}

static int print_int(int v) {
    unsigned int u;
    char buf[6];
    unsigned char n = 0;
    if (v < 0) {
        putch('-');
        u = (unsigned int)0 - (unsigned int)v;
    } else {
        u = (unsigned int)v;
    }
    do {
        buf[n++] = (char)('0' + (u %% 10));
        u = u / 10;
    } while (u != 0);
    while (n) {
        putch(buf[--n]);
    }
    return 0;
}

static int delay_ms(unsigned int ms) {
    while (ms--) {
        unsigned int n = %d;
        while (n--) {
            __asm
                nop
                nop
                nop
                nop
            __endasm;
        }
    }
    return 0;
}

static int delay_us(unsigned int us) {
    while (us--) {
        unsigned char n = %d;
        while (n--) {
            __asm
                nop
                nop
                nop
                nop
            __endasm;
        }
    }
    return 0;
}

static int pin_write(unsigned int pin, unsigned int val) {
    unsigned char port = (unsigned char)(pin >> 3);
    unsigned char mask = (unsigned char)(1 << (pin & 7));
    switch (port) {
        case 0: if (val) P0 |= mask; else P0 &= (unsigned char)~mask; break;
        case 1: if (val) P1 |= mask; else P1 &= (unsigned char)~mask; break;
        case 2: if (val) P2 |= mask; else P2 &= (unsigned char)~mask; break;
        case 3: if (val) P3 |= mask; else P3 &= (unsigned char)~mask; break;
        case 4: if (val) SFR_P4 |= mask; else SFR_P4 &= (unsigned char)~mask; break;
        case 5: if (val) SFR_P5 |= mask; else SFR_P5 &= (unsigned char)~mask; break;
        case 6: if (val) SFR_P6 |= mask; else SFR_P6 &= (unsigned char)~mask; break;
        case 7: if (val) SFR_P7 |= mask; else SFR_P7 &= (unsigned char)~mask; break;
        default: break;
    }
    return 0;
}

static int pin_read(unsigned int pin) {
    unsigned char port = (unsigned char)(pin >> 3);
    unsigned char mask = (unsigned char)(1 << (pin & 7));
    switch (port) {
        case 0: return (P0 & mask) ? 1 : 0;
        case 1: return (P1 & mask) ? 1 : 0;
        case 2: return (P2 & mask) ? 1 : 0;
        case 3: return (P3 & mask) ? 1 : 0;
        case 4: return (SFR_P4 & mask) ? 1 : 0;
        case 5: return (SFR_P5 & mask) ? 1 : 0;
        case 6: return (SFR_P6 & mask) ? 1 : 0;
        case 7: return (SFR_P7 & mask) ? 1 : 0;
        default: return 0;
    }
}

static int uart_write(int c) {
    putch((char)c);
    return 0;
}

static int uart_read(void) {
    while (!RI) { }
    RI = 0;
    return SBUF;
}
""" % (ms_count, us_inner)

        main = "void main(void) {\n    SFR_AUXR = 0x%02X;\n    uart_init();\n%s\n}" % (
            auxr, "\n".join(main_body))
        parts = [header, globals_decl, uart_init, helpers] + fn_blocks + [main]
        return "\n\n".join(p for p in parts if p) + "\n"


def generate_c(source: str, device: Device, clock_hz: float, baud: int) -> str:
    return CGenerator(device, clock_hz, baud).generate(source)


def build_with_sdcc(source: str, device: Device, clock_hz: Optional[float] = None,
                    baud: Optional[int] = None) -> BuildResult:
    if not device.supported:
        raise BuildError("%s 是 %s 内核，无法用 8051 工具链编译" % (device.name, device.core))
    sdcc = find_sdcc()
    if sdcc is None:
        raise BuildError("未找到 SDCC。请安装 SDCC（http://sdcc.sourceforge.net/）并把 bin 目录加入 PATH，"
                         "或设置环境变量 SDCC 指向 sdcc.exe；也可以改用内置 vm 后端（无需任何外部工具）。")
    clock = float(clock_hz) if clock_hz else device.clock_mhz * 1e6
    baud_rate = int(baud) if baud else default_baud(device)
    c_code = generate_c(source, device, clock, baud_rate)

    with tempfile.TemporaryDirectory(prefix="py51_sdcc_") as tmp:
        c_path = os.path.join(tmp, "main.c")
        with open(c_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(c_code)
        cmd = [sdcc, "-mmcs51", "--model-small",
               "--code-size", str(min(device.flash, 65536)),
               "--xram-size", str(device.xram),
               "--iram-size", "256",
               "--opt-code-size", "-o", os.path.join(tmp, "main.ihx"), c_path]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                                  cwd=tmp, encoding="utf-8", errors="replace")
        except OSError as exc:
            raise BuildError("调用 SDCC 失败: %s" % exc) from exc
        except subprocess.TimeoutExpired as exc:
            raise BuildError("SDCC 编译超时") from exc
        ihx = os.path.join(tmp, "main.ihx")
        if proc.returncode != 0 or not os.path.isfile(ihx):
            msg = (proc.stderr or proc.stdout or "").strip()
            raise BuildError("SDCC 编译失败:\n%s" % msg[-2000:])
        with open(ihx, "r", encoding="ascii") as fh:
            hex_text = fh.read()

    mem = from_ihex(hex_text)
    if not mem:
        raise BuildError("SDCC 没有生成任何代码")
    hi = max(mem) + 1
    image = bytearray([0xFF]) * hi
    for a, b in mem.items():
        image[a] = b
    if hi > device.code_limit:
        raise BuildError("程序超出 Flash 容量：需要 %d 字节，%s 只有 %d 字节" % (hi, device.name, device.code_limit))

    uart = compute_uart(device, clock, baud_rate)
    return BuildResult(
        device=device, clock_hz=clock, baud=baud_rate, backend="c (SDCC)",
        image=image, hex_text=to_ihex(bytes(image)), runtime_size=0, bytecode_size=0,
        code_size=hi, code_limit=device.code_limit, xram_used=0, xram_limit=device.xram,
        globals={}, functions={},
        actual_baud=uart.actual_baud if uart else 0.0,
        baud_error=uart.error if uart else 0.0,
        warnings=["C 后端由 SDCC 生成，代码体积/速度与 vm 后端不同；负数 `//` 与 `%` 为 C 的截断语义"],
        artifacts={"main.c": c_code},
    )
