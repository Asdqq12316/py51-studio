"""Python（MicroPython 风格子集）→ 虚拟机字节码 编译器。

支持：
  * 变量、常量（16 位有符号整数、bool）、算术/位运算/比较/逻辑运算
  * if / elif / else、while、for ... in range(...)、break、continue
  * def 函数（不支持递归、默认参数、关键字参数）
  * print(...)、time.sleep_ms/us、machine.Pin / machine.UART
  * from machine import Pin, UART；import time；from time import sleep_ms
所有整数为 16 位有符号（-32768..32767），运算按 16 位回绕。
"""
from __future__ import annotations

import ast
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from . import bytecode as bc


class CompileError(Exception):
    def __init__(self, msg: str, lineno: Optional[int] = None, col: Optional[int] = None):
        self.msg = msg
        self.lineno = lineno
        self.col = col
        loc = ""
        if lineno:
            loc = "第 %d 行" % lineno
            if col:
                loc += " 第 %d 列" % col
            loc += ": "
        super().__init__(loc + msg)


@dataclass
class CompiledProgram:
    bytecode: bytearray
    relocs: List[int]                 # 需要加 code_base 的 16 位操作数位置
    entry: int                        # main 入口偏移
    functions: Dict[str, int]         # 函数名 -> 入口偏移
    globals: Dict[str, int]           # 全局变量名 -> xram 地址
    xram_used: int
    xram_limit: int
    labels: Dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# 代码发射器
# ---------------------------------------------------------------------------
class Emitter:
    def __init__(self) -> None:
        self.buf = bytearray()
        self.labels: Dict[str, int] = {}
        self.fixups: List[Tuple[int, str]] = []
        self.relocs: List[int] = []
        self._counter = 0

    def new_label(self, hint: str = "L") -> str:
        self._counter += 1
        return "%s_%d" % (hint, self._counter)

    def label(self, name: str) -> None:
        self.labels[name] = len(self.buf)

    def op(self, code: int) -> None:
        self.buf.append(code)

    def raw(self, data: bytes) -> None:
        self.buf.extend(data)

    def u16(self, v: int) -> None:
        self.buf.extend(struct.pack("<H", v & 0xFFFF))

    def push_imm(self, v: int) -> None:
        self.op(bc.PUSH_IMM)
        self.u16(v)

    def _addr_operand(self, label: str) -> None:
        self.relocs.append(len(self.buf))
        self.fixups.append((len(self.buf), label))
        self.u16(0)

    def jump(self, op: int, label: str) -> None:
        self.op(op)
        self._addr_operand(label)

    def call(self, label: str) -> None:
        self.op(bc.CALL)
        self._addr_operand(label)

    def print_str(self, text: str) -> None:
        data = text.encode("utf-8")
        self.op(bc.PRINT_STR)
        self.u16(len(data))
        self.raw(data)

    def resolve(self) -> None:
        for pos, lab in self.fixups:
            if lab not in self.labels:
                raise CompileError("内部错误: 未定义的标签 %s" % lab)
            self.buf[pos:pos + 2] = struct.pack("<H", self.labels[lab])


_BINOP = {
    ast.Add: bc.ADD, ast.Sub: bc.SUB, ast.Mult: bc.MUL, ast.FloorDiv: bc.DIV,
    ast.Mod: bc.MOD, ast.BitAnd: bc.AND, ast.BitOr: bc.OR, ast.BitXor: bc.XOR,
    ast.LShift: bc.SHL, ast.RShift: bc.SHR,
}
_CMPOP = {
    ast.Lt: bc.LT, ast.LtE: bc.LE, ast.Gt: bc.GT, ast.GtE: bc.GE,
    ast.Eq: bc.EQ, ast.NotEq: bc.NE,
}
_BINOP_SYM = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.FloorDiv: "//", ast.Mod: "%",
    ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>",
}


@dataclass
class _FnCtx:
    name: str
    label: str
    params: List[str]
    locals: Dict[str, int] = field(default_factory=dict)
    global_decls: Set[str] = field(default_factory=set)


class Compiler:
    def __init__(self, xram_limit: int = 256):
        self.xram_limit = xram_limit
        self.xram_top = 0
        self.globals: Dict[str, int] = {}
        self.functions: Dict[str, _FnCtx] = {}
        self.function_order: List[str] = []
        self.imports: Dict[str, Tuple[str, Optional[str]]] = {}
        self.em = Emitter()
        self.fn: Optional[_FnCtx] = None
        self.loop_stack: List[Tuple[str, str]] = []
        self.call_graph: Dict[str, Set[str]] = {}
        self.current_fn_name = "<module>"
        self._hidden = 0

    # ------------------------------------------------------------------
    # 变量分配
    # ------------------------------------------------------------------
    def _alloc(self, scope: Dict[str, int], name: str) -> int:
        if name in scope:
            return scope[name]
        addr = self.xram_top
        self.xram_top += 2
        if self.xram_top > self.xram_limit:
            raise CompileError(
                "变量过多：需要 %d 字节 XRAM，超出该型号上限 %d 字节；请减少变量或改用 RAM 更大的型号"
                % (self.xram_top, self.xram_limit))
        scope[name] = addr
        return addr

    def _hidden_slot(self) -> int:
        self._hidden += 1
        name = "##tmp%d" % self._hidden
        scope = self.fn.locals if self.fn is not None else self.globals
        return self._alloc(scope, name)

    def _lookup(self, name: str, node: Optional[ast.AST] = None) -> int:
        if self.fn is not None and name in self.fn.global_decls:
            if name in self.globals:
                return self.globals[name]
            raise CompileError("global 声明的变量 %s 尚未在模块顶层定义" % name,
                               getattr(node, "lineno", None), getattr(node, "col_offset", None))
        if self.fn is not None and name in self.fn.locals:
            return self.fn.locals[name]
        if name in self.globals:
            return self.globals[name]
        raise CompileError("未定义的变量: %s" % name,
                           getattr(node, "lineno", None), getattr(node, "col_offset", None))

    def _scope_for(self, name: str) -> Dict[str, int]:
        if self.fn is None or name in self.fn.global_decls:
            return self.globals
        return self.fn.locals

    # ------------------------------------------------------------------
    # 目标收集（预分配变量）
    # ------------------------------------------------------------------
    def _collect_targets(self, node: ast.AST, scope: Dict[str, int], top: bool = False) -> None:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                self._collect_name_target(t, scope, node)
        elif isinstance(node, ast.AugAssign):
            self._collect_name_target(node.target, scope, node)
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None:
                self._collect_name_target(node.target, scope, node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        elif isinstance(node, ast.For):
            self._collect_name_target(node.target, scope, node)
            for s in node.body + node.orelse:
                self._collect_targets(s, scope)
        elif isinstance(node, (ast.If, ast.While)):
            for s in node.body + node.orelse:
                self._collect_targets(s, scope)
        elif isinstance(node, ast.With):
            for s in node.body:
                self._collect_targets(s, scope)

    def _collect_name_target(self, target: ast.AST, scope: Dict[str, int], node: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self._alloc(scope, target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            raise CompileError("不支持元组/列表解包赋值", getattr(node, "lineno", None))
        else:
            raise CompileError("不支持的赋值目标", getattr(node, "lineno", None))

    # ------------------------------------------------------------------
    # 常量求值
    # ------------------------------------------------------------------
    def _const_int(self, node: ast.AST) -> Optional[int]:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return int(node.value)
            if isinstance(node.value, int):
                return node.value
            return None
        if isinstance(node, ast.UnaryOp):
            v = self._const_int(node.operand)
            if v is None:
                return None
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, ast.UAdd):
                return v
            if isinstance(node.op, ast.Invert):
                return ~v
            if isinstance(node.op, ast.Not):
                return 1 if v == 0 else 0
            return None
        if isinstance(node, ast.BinOp):
            a = self._const_int(node.left)
            b = self._const_int(node.right)
            if a is None or b is None:
                return None
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.FloorDiv):
                if b == 0:
                    raise CompileError("常量除法除数为 0", getattr(node, "lineno", None))
                return a // b
            if isinstance(node.op, ast.Mod):
                if b == 0:
                    raise CompileError("常量取模除数为 0", getattr(node, "lineno", None))
                return a % b
            if isinstance(node.op, ast.BitAnd):
                return a & b
            if isinstance(node.op, ast.BitOr):
                return a | b
            if isinstance(node.op, ast.BitXor):
                return a ^ b
            if isinstance(node.op, ast.LShift):
                return a << b
            if isinstance(node.op, ast.RShift):
                return a >> b
            return None
        if isinstance(node, ast.BoolOp):
            vals = [self._const_int(v) for v in node.values]
            if any(v is None for v in vals):
                return None
            if isinstance(node.op, ast.And):
                return 0 if any(v == 0 for v in vals) else vals[-1]
            return next((v for v in vals if v != 0), vals[-1])
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            a = self._const_int(node.left)
            b = self._const_int(node.comparators[0])
            if a is None or b is None:
                return None
            op = node.ops[0]
            return int({
                ast.Lt: a < b, ast.LtE: a <= b, ast.Gt: a > b, ast.GtE: a >= b,
                ast.Eq: a == b, ast.NotEq: a != b,
            }.get(type(op), False)) if type(op) in _CMPOP else None
        return None

    def _const_str(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a = self._const_str(node.left)
            b = self._const_str(node.right)
            if a is not None and b is not None:
                return a + b
        return None

    def _is_main_guard(self, node: ast.AST) -> bool:
        """识别 if __name__ == "__main__":"""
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

    # ------------------------------------------------------------------
    # 引用解析（import 别名 / 内建）
    # ------------------------------------------------------------------
    def _resolve_ref(self, node: ast.AST) -> Optional[Tuple[str, Optional[str]]]:
        if isinstance(node, ast.Name):
            if node.id in self.imports:
                return self.imports[node.id]
            return None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            base = self.imports.get(node.value.id)
            if base is not None and base[1] is None:
                return (base[0], node.attr)
        return None

    # ------------------------------------------------------------------
    # 表达式
    # ------------------------------------------------------------------
    def _expr(self, node: ast.AST) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)

        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                em.push_imm(int(v))
                return
            if isinstance(v, int):
                if not -32768 <= v <= 65535:
                    raise CompileError("整数常量超出 16 位范围: %d（范围 -32768..32767）" % v, lineno, col)
                em.push_imm(v)
                return
            if isinstance(v, str):
                raise CompileError("字符串只能用于 print()/uart.write() 的文本输出，不能作为变量值", lineno, col)
            raise CompileError("不支持的字面量: %r（仅支持 16 位整数与 bool）" % (v,), lineno, col)

        if isinstance(node, ast.Name):
            if node.id == "__name__":
                raise CompileError("__name__ 仅支持用于 if __name__ == \"__main__\": 判断", lineno, col)
            addr = self._lookup(node.id, node)
            em.op(bc.PUSH_VAR)
            em.u16(addr)
            return

        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Div):
                raise CompileError("不支持真除法 `/`（结果为浮点数），请使用整除 `//`", lineno, col)
            if isinstance(node.op, ast.Pow):
                raise CompileError("不支持幂运算 `**`", lineno, col)
            code = _BINOP.get(type(node.op))
            if code is None:
                raise CompileError("不支持的运算符: %s" % _BINOP_SYM.get(type(node.op), type(node.op).__name__), lineno, col)
            cv = self._const_int(node)
            if cv is not None:
                if not -32768 <= cv <= 65535:
                    raise CompileError("常量表达式结果超出 16 位范围: %d" % cv, lineno, col)
                em.push_imm(cv)
                return
            self._expr(node.left)
            self._expr(node.right)
            em.op(code)
            return

        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                self._expr(node.operand)
                em.op(bc.NEG)
            elif isinstance(node.op, ast.UAdd):
                self._expr(node.operand)
            elif isinstance(node.op, ast.Not):
                self._expr(node.operand)
                em.op(bc.NOT)
            elif isinstance(node.op, ast.Invert):
                self._expr(node.operand)
                em.op(bc.INV)
            else:
                raise CompileError("不支持的一元运算符", lineno, col)
            return

        if isinstance(node, ast.BoolOp):
            cv = self._const_int(node)
            if cv is not None:
                em.push_imm(cv)
                return
            is_and = isinstance(node.op, ast.And)
            end_label = em.new_label("bool")
            for i, value in enumerate(node.values):
                self._expr(value)
                if i < len(node.values) - 1:
                    em.op(bc.DUP)
                    em.jump(bc.JZ if is_and else bc.JNZ, end_label)
                    em.op(bc.DROP)
            em.label(end_label)
            return

        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                raise CompileError("不支持连续比较（如 a < b < c），请拆成两个比较用 and 连接", lineno, col)
            op = node.ops[0]
            code = _CMPOP.get(type(op))
            if code is None:
                if isinstance(op, (ast.Is, ast.IsNot)):
                    raise CompileError("`is` 仅支持 `__name__ == \"__main__\"` 判断", lineno, col)
                raise CompileError("不支持的比较运算符: %s" % type(op).__name__, lineno, col)
            cv = self._const_int(node)
            if cv is not None:
                em.push_imm(cv)
                return
            self._expr(node.left)
            self._expr(node.comparators[0])
            em.op(code)
            return

        if isinstance(node, ast.IfExp):
            else_label = em.new_label("ifexp_else")
            end_label = em.new_label("ifexp_end")
            self._expr(node.test)
            em.jump(bc.JZ, else_label)
            self._expr(node.body)
            em.jump(bc.JMP, end_label)
            em.label(else_label)
            self._expr(node.orelse)
            em.label(end_label)
            return

        if isinstance(node, ast.Call):
            self._call(node)
            return

        if isinstance(node, ast.Attribute):
            ref = self._resolve_ref(node)
            if ref == ("machine", "Pin"):
                raise CompileError("machine.Pin 需要作为函数调用，例如 Pin(13, Pin.OUT)", lineno, col)
            raise CompileError("不支持的属性访问: .%s" % node.attr, lineno, col)

        if isinstance(node, (ast.List, ast.Tuple, ast.Dict, ast.Set)):
            raise CompileError("不支持列表/元组/字典/集合（8051 内存受限，仅支持整数变量）", lineno, col)
        if isinstance(node, ast.JoinedStr):
            raise CompileError("不支持 f-string，请用 print(\"x =\", x) 分参数输出", lineno, col)
        raise CompileError("不支持的表达式: %s" % type(node).__name__, lineno, col)

    # ------------------------------------------------------------------
    # 函数调用
    # ------------------------------------------------------------------
    def _call(self, node: ast.Call) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        func = node.func
        if node.keywords and not self._is_print(func):
            raise CompileError("不支持关键字参数", lineno, col)
        if any(isinstance(a, ast.Starred) for a in node.args):
            raise CompileError("不支持 *args 展开", lineno, col)

        # print(...)
        if isinstance(func, ast.Name) and func.id == "print":
            self._emit_print(node)
            return

        ref = self._resolve_ref(func)
        if ref is not None:
            mod, attr = ref
            if mod == "time" and attr in ("sleep_ms", "sleep_us"):
                self._expect_args(node, 1, attr)
                self._expr(node.args[0])
                em.op(bc.DELAY_MS if attr == "sleep_ms" else bc.DELAY_US)
                return
            if mod == "machine" and attr == "Pin":
                if not 1 <= len(node.args) <= 2:
                    raise CompileError("Pin(pin[, mode]) 需要 1~2 个参数", lineno, col)
                self._expr(node.args[0])
                em.op(bc.DUP)
                em.push_imm(1)
                em.op(bc.PIN_WRITE)
                return
            if mod == "machine" and attr == "UART":
                if not 1 <= len(node.args) <= 3:
                    raise CompileError("UART(id[, baudrate]) 需要 1~3 个参数", lineno, col)
                for a in node.args[1:]:
                    # 波特率等参数在编译期已按工程设置写入串口初始化代码，这里只校验并忽略
                    if self._const_int(a) is not None:
                        continue
                    self._expr(a)
                    em.op(bc.DROP)
                self._expr(node.args[0])
                return
            if mod == "time" and attr == "ticks_ms":
                raise CompileError("暂不支持 time.ticks_ms()", lineno, col)
            raise CompileError("不支持的函数: %s.%s" % (mod, attr), lineno, col)

        if isinstance(func, ast.Name):
            name = func.id
            if name == "abs":
                self._expect_args(node, 1, "abs")
                end_label = em.new_label("abs")
                self._expr(node.args[0])
                em.op(bc.DUP)
                em.push_imm(0)
                em.op(bc.GE)
                em.jump(bc.JNZ, end_label)
                em.op(bc.NEG)
                em.label(end_label)
                return
            if name in ("int", "round"):
                self._expect_args(node, 1, name)
                self._expr(node.args[0])
                return
            if name == "bool":
                self._expect_args(node, 1, "bool")
                self._expr(node.args[0])
                em.push_imm(0)
                em.op(bc.NE)
                return
            if name == "range":
                raise CompileError("range() 只能用于 for 循环：for i in range(...)", lineno, col)
            if name == "min" or name == "max":
                raise CompileError("暂不支持 %s()，可用 if 语句替代" % name, lineno, col)
            if name in self.functions:
                self._emit_user_call(node, name)
                return
            raise CompileError("未定义的函数: %s（自定义函数需先 def）" % name, lineno, col)

        if isinstance(func, ast.Attribute):
            method = func.attr
            if method == "value":
                if len(node.args) == 0:
                    self._expr(func.value)
                    em.op(bc.PIN_READ)
                elif len(node.args) == 1:
                    self._expr(func.value)
                    self._expr(node.args[0])
                    em.op(bc.PIN_WRITE)
                    em.push_imm(0)
                else:
                    raise CompileError("value() 只接受 0 或 1 个参数", lineno, col)
                return
            if method in ("on", "off"):
                if node.args:
                    raise CompileError("%s() 不接受参数" % method, lineno, col)
                self._expr(func.value)
                em.push_imm(1 if method == "on" else 0)
                em.op(bc.PIN_WRITE)
                em.push_imm(0)
                return
            if method == "toggle":
                if node.args:
                    raise CompileError("toggle() 不接受参数", lineno, col)
                self._expr(func.value)
                em.op(bc.DUP)
                em.op(bc.PIN_READ)
                em.push_imm(1)
                em.op(bc.XOR)
                em.op(bc.PIN_WRITE)
                em.push_imm(0)
                return
            if method == "write":
                self._expect_args(node, 1, "write")
                self._expr(func.value)
                em.op(bc.DROP)
                self._expr(node.args[0])
                em.op(bc.UART_WRITE)
                return
            if method == "read":
                if node.args:
                    raise CompileError("read() 不接受参数", lineno, col)
                self._expr(func.value)
                em.op(bc.DROP)
                em.op(bc.UART_READ)
                return
            raise CompileError("不支持的方法调用: .%s()" % method, lineno, col)

        raise CompileError("不支持的调用形式", lineno, col)

    def _is_print(self, func: ast.AST) -> bool:
        return isinstance(func, ast.Name) and func.id == "print"

    def _expect_args(self, node: ast.Call, count: int, name: str) -> None:
        if len(node.args) != count:
            raise CompileError("%s() 需要 %d 个参数，实际 %d 个" % (name, count, len(node.args)),
                               getattr(node, "lineno", None), getattr(node, "col_offset", None))

    def _emit_print(self, node: ast.Call) -> None:
        em = self.em
        sep = " "
        end = "\n"
        for kw in node.keywords:
            if kw.arg == "sep":
                s = self._const_str(kw.value)
                if s is None:
                    raise CompileError("print(sep=...) 只支持字符串常量", getattr(kw, "lineno", None))
                sep = s
            elif kw.arg == "end":
                s = self._const_str(kw.value)
                if s is None:
                    raise CompileError("print(end=...) 只支持字符串常量", getattr(kw, "lineno", None))
                end = s
            else:
                raise CompileError("print() 不支持参数 %s=" % kw.arg, getattr(kw, "lineno", None))
        for i, arg in enumerate(node.args):
            if i and sep:
                em.print_str(sep)
            s = self._const_str(arg)
            if s is not None:
                if s:
                    em.print_str(s)
                continue
            self._expr(arg)
            em.op(bc.PRINT_INT)
        if end:
            em.print_str(end)
        em.push_imm(0)

    def _emit_user_call(self, node: ast.Call, name: str) -> None:
        em = self.em
        fn = self.functions[name]
        if len(node.args) != len(fn.params):
            raise CompileError("函数 %s 需要 %d 个参数，实际传入 %d 个"
                               % (name, len(fn.params), len(node.args)),
                               getattr(node, "lineno", None), getattr(node, "col_offset", None))
        for a in node.args:
            self._expr(a)
        self.call_graph.setdefault(self.current_fn_name, set()).add(name)
        em.call(fn.label)

    # ------------------------------------------------------------------
    # 语句
    # ------------------------------------------------------------------
    def _stmt(self, node: ast.AST) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)

        if isinstance(node, ast.Expr):
            if isinstance(node.value, ast.Constant):
                return  # 文档字符串 / 无副作用常量
            self._expr(node.value)
            em.op(bc.DROP)
            return

        if isinstance(node, ast.Pass):
            return

        if isinstance(node, ast.Assign):
            if len(node.targets) != 1 and not all(isinstance(t, ast.Name) for t in node.targets):
                raise CompileError("链式赋值只支持多个变量名", lineno, col)
            self._expr(node.value)
            targets = node.targets
            for i, t in enumerate(targets):
                if not isinstance(t, ast.Name):
                    raise CompileError("只支持给单个变量赋值（不支持属性/下标/解包赋值）", lineno, col)
                if i < len(targets) - 1:
                    em.op(bc.DUP)
                addr = self._alloc(self._scope_for(t.id), t.id)
                em.op(bc.POP_VAR)
                em.u16(addr)
            return

        if isinstance(node, ast.AnnAssign):
            if node.value is None:
                return
            if not isinstance(node.target, ast.Name):
                raise CompileError("不支持的赋值目标", lineno, col)
            self._expr(node.value)
            addr = self._alloc(self._scope_for(node.target.id), node.target.id)
            em.op(bc.POP_VAR)
            em.u16(addr)
            return

        if isinstance(node, ast.AugAssign):
            if not isinstance(node.target, ast.Name):
                raise CompileError("只支持对变量做增量赋值", lineno, col)
            if isinstance(node.op, ast.Div):
                raise CompileError("不支持真除法 `/=`，请使用 `//=`", lineno, col)
            code = _BINOP.get(type(node.op))
            if code is None:
                raise CompileError("不支持的增量运算符", lineno, col)
            addr = self._lookup(node.target.id, node)
            em.op(bc.PUSH_VAR)
            em.u16(addr)
            self._expr(node.value)
            em.op(code)
            em.op(bc.POP_VAR)
            em.u16(addr)
            return

        if isinstance(node, ast.If):
            if self._is_main_guard(node.test):
                for s in node.body:
                    self._stmt(s)
                return
            cv = self._const_int(node.test)
            if cv is not None:
                branch = node.body if cv else node.orelse
                for s in branch:
                    self._stmt(s)
                return
            else_label = em.new_label("else")
            end_label = em.new_label("endif")
            self._expr(node.test)
            em.jump(bc.JZ, else_label)
            for s in node.body:
                self._stmt(s)
            if node.orelse:
                em.jump(bc.JMP, end_label)
                em.label(else_label)
                for s in node.orelse:
                    self._stmt(s)
                em.label(end_label)
            else:
                em.label(else_label)
            return

        if isinstance(node, ast.While):
            top_label = em.new_label("while")
            end_label = em.new_label("wend")
            em.label(top_label)
            cv = self._const_int(node.test)
            if cv is None:
                self._expr(node.test)
                em.jump(bc.JZ, end_label)
            elif cv == 0:
                em.jump(bc.JMP, end_label)
            self.loop_stack.append((end_label, top_label))
            for s in node.body:
                self._stmt(s)
            self.loop_stack.pop()
            em.jump(bc.JMP, top_label)
            em.label(end_label)
            if node.orelse:
                raise CompileError("不支持 while ... else", lineno, col)
            return

        if isinstance(node, ast.For):
            self._for(node)
            return

        if isinstance(node, ast.Break):
            if not self.loop_stack:
                raise CompileError("break 只能用在循环内", lineno, col)
            em.jump(bc.JMP, self.loop_stack[-1][0])
            return

        if isinstance(node, ast.Continue):
            if not self.loop_stack:
                raise CompileError("continue 只能用在循环内", lineno, col)
            em.jump(bc.JMP, self.loop_stack[-1][1])
            return

        if isinstance(node, ast.Return):
            if self.fn is None:
                raise CompileError("return 只能用在函数内", lineno, col)
            if node.value is None:
                em.push_imm(0)
            else:
                self._expr(node.value)
            em.op(bc.RET)
            return

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            self._import(node)
            return

        if isinstance(node, ast.Global):
            if self.fn is None:
                raise CompileError("global 声明只能写在函数内", lineno, col)
            self.fn.global_decls.update(node.names)
            return

        if isinstance(node, ast.FunctionDef):
            raise CompileError("不支持嵌套函数定义（def 只能写在模块顶层）", lineno, col)

        if isinstance(node, (ast.AsyncFunctionDef, ast.ClassDef, ast.Try, ast.Raise, ast.With,
                             ast.Delete, ast.Assert, ast.AsyncFor, ast.AsyncWith)):
            raise CompileError("不支持的语句: %s" % type(node).__name__, lineno, col)

        raise CompileError("不支持的语句: %s" % type(node).__name__, lineno, col)

    def _for(self, node: ast.For) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        if node.orelse:
            raise CompileError("不支持 for ... else", lineno, col)
        if not isinstance(node.target, ast.Name):
            raise CompileError("for 循环变量必须是单个名称", lineno, col)
        it = node.iter
        if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"):
            raise CompileError("for 循环目前只支持 range(...)：for i in range(stop) / range(start, stop[, step])", lineno, col)
        args = it.args
        if it.keywords or not 1 <= len(args) <= 3:
            raise CompileError("range() 需要 1~3 个位置参数", lineno, col)
        if len(args) == 1:
            start_node, stop_node, step_node = ast.Constant(0), args[0], ast.Constant(1)
        elif len(args) == 2:
            start_node, stop_node, step_node = args[0], args[1], ast.Constant(1)
        else:
            start_node, stop_node, step_node = args[0], args[1], args[2]
        step_c = self._const_int(step_node)
        if step_c == 0:
            raise CompileError("range() 的步长不能为 0", lineno, col)

        var_addr = self._alloc(self._scope_for(node.target.id), node.target.id)
        end_addr = self._hidden_slot()
        step_addr = self._hidden_slot()

        # i = start
        self._expr(start_node)
        em.op(bc.POP_VAR)
        em.u16(var_addr)
        # end = stop
        self._expr(stop_node)
        em.op(bc.POP_VAR)
        em.u16(end_addr)
        # step = step
        if step_c is not None:
            em.push_imm(step_c)
        else:
            self._expr(step_node)
        em.op(bc.POP_VAR)
        em.u16(step_addr)

        top_label = em.new_label("for")
        cont_label = em.new_label("fornext")
        end_label = em.new_label("forend")
        em.label(top_label)
        if step_c is not None and step_c > 0:
            em.op(bc.PUSH_VAR); em.u16(var_addr)
            em.op(bc.PUSH_VAR); em.u16(end_addr)
            em.op(bc.LT)
            em.jump(bc.JZ, end_label)
        elif step_c is not None and step_c < 0:
            em.op(bc.PUSH_VAR); em.u16(var_addr)
            em.op(bc.PUSH_VAR); em.u16(end_addr)
            em.op(bc.GT)
            em.jump(bc.JZ, end_label)
        else:
            pos_label = em.new_label("forpos")
            em.op(bc.PUSH_VAR); em.u16(step_addr)
            em.push_imm(0)
            em.op(bc.GT)
            em.jump(bc.JNZ, pos_label)
            em.op(bc.PUSH_VAR); em.u16(var_addr)
            em.op(bc.PUSH_VAR); em.u16(end_addr)
            em.op(bc.GT)
            em.jump(bc.JZ, end_label)
            em.jump(bc.JMP, top_label + "_body")
            em.label(pos_label)
            em.op(bc.PUSH_VAR); em.u16(var_addr)
            em.op(bc.PUSH_VAR); em.u16(end_addr)
            em.op(bc.LT)
            em.jump(bc.JZ, end_label)
            em.label(top_label + "_body")

        self.loop_stack.append((end_label, cont_label))
        for s in node.body:
            self._stmt(s)
        self.loop_stack.pop()
        em.label(cont_label)
        # i += step
        em.op(bc.PUSH_VAR); em.u16(var_addr)
        em.op(bc.PUSH_VAR); em.u16(step_addr)
        em.op(bc.ADD)
        em.op(bc.POP_VAR); em.u16(var_addr)
        em.jump(bc.JMP, top_label)
        em.label(end_label)

    def _import(self, node: ast.AST) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                if mod not in ("time", "machine"):
                    raise CompileError("不支持的模块: %s（仅支持 time 与 machine）" % mod,
                                       getattr(node, "lineno", None))
                self.imports[alias.asname or mod] = (mod, None)
            return
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level:
                raise CompileError("不支持相对导入", getattr(node, "lineno", None))
            if mod not in ("time", "machine"):
                raise CompileError("不支持的模块: %s（仅支持 time 与 machine）" % mod,
                                   getattr(node, "lineno", None))
            for alias in node.names:
                name = alias.name
                if mod == "time" and name not in ("sleep_ms", "sleep_us"):
                    raise CompileError("time 模块仅支持 sleep_ms / sleep_us", getattr(node, "lineno", None))
                if mod == "machine" and name not in ("Pin", "UART"):
                    raise CompileError("machine 模块仅支持 Pin / UART", getattr(node, "lineno", None))
                self.imports[alias.asname or name] = (mod, name)
            return

    # ------------------------------------------------------------------
    # 顶层编译入口
    # ------------------------------------------------------------------
    def compile(self, source: str) -> CompiledProgram:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            raise CompileError("语法错误: %s" % (exc.msg or "invalid syntax"), exc.lineno, exc.offset) from exc

        # 1) 先收集模块顶层全局变量（预分配地址，支持前向引用）
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                if node.name in self.functions:
                    raise CompileError("函数重复定义: %s" % node.name, node.lineno)
                if node.decorator_list:
                    raise CompileError("不支持装饰器", node.lineno)
                if node.args.defaults or node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
                    raise CompileError("函数 %s 暂不支持默认参数/*args/**kwargs" % node.name, node.lineno)
                ctx = _FnCtx(name=node.name, label="fn_" + node.name, params=[a.arg for a in node.args.args])
                self.functions[node.name] = ctx
                self.function_order.append(node.name)
            elif isinstance(node, ast.AsyncFunctionDef):
                raise CompileError("不支持 async 函数", node.lineno)
            elif isinstance(node, ast.ClassDef):
                raise CompileError("不支持 class（8051 资源受限，请使用函数 + 全局变量）", node.lineno)
            else:
                self._collect_targets(node, self.globals, top=True)

        # 2) 再收集各函数的局部变量（识别 global 声明）
        for name in self.function_order:
            ctx = self.functions[name]
            node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            for s in node.body:
                self._collect_global_decls(s, ctx.global_decls)
            for p in ctx.params:
                if p in ctx.global_decls:
                    raise CompileError("函数 %s 的形参 %s 不能同时声明为 global" % (name, p), node.lineno)
                self._alloc(ctx.locals, p)
            # 收集该函数内被赋值的名字，分配局部变量槽
            for nm in self._assigned_names(node):
                if nm in ctx.global_decls:
                    if nm not in self.globals:
                        raise CompileError("函数 %s 中 global %s 未在模块顶层赋值定义" % (name, nm), node.lineno)
                    continue
                if nm in self.globals:
                    raise CompileError("函数 %s 内修改了全局变量 %s：请先写 `global %s`，或改用其他变量名"
                                       % (name, nm, nm), node.lineno)
                self._alloc(ctx.locals, nm)

        # 2) 编译主程序（入口偏移 0）
        self.fn = None
        self.current_fn_name = "<module>"
        entry = len(self.em.buf)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                continue
            self._stmt(node)
        self.em.op(bc.HALT)

        # 3) 编译函数
        fn_entries: Dict[str, int] = {}
        for name in self.function_order:
            ctx = self.functions[name]
            node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            self.fn = ctx
            self.current_fn_name = name
            self.em.label(ctx.label)
            fn_entries[name] = len(self.em.buf)
            # 序言：逆序弹出实参到形参槽
            for p in reversed(ctx.params):
                self.em.op(bc.POP_VAR)
                self.em.u16(ctx.locals[p])
            for s in node.body:
                self._stmt(s)
            # 隐式 return 0
            self.em.push_imm(0)
            self.em.op(bc.RET)
        self.fn = None
        self.current_fn_name = "<module>"

        # 4) 递归检测
        self._check_recursion()

        self.em.resolve()
        return CompiledProgram(
            bytecode=self.em.buf,
            relocs=list(self.em.relocs),
            entry=entry,
            functions=fn_entries,
            globals={k: v for k, v in self.globals.items() if not k.startswith("##")},
            xram_used=self.xram_top,
            xram_limit=self.xram_limit,
            labels=dict(self.em.labels),
        )

    def _collect_global_decls(self, node: ast.AST, out: Set[str]) -> None:
        if isinstance(node, ast.Global):
            out.update(node.names)
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        for child in ast.iter_child_nodes(node):
            self._collect_global_decls(child, out)

    def _assigned_names(self, fn: ast.FunctionDef) -> List[str]:
        tmp: Dict[str, int] = {}
        saved = self.fn
        self.fn = None
        try:
            for s in fn.body:
                self._collect_targets(s, tmp)
        finally:
            self.fn = saved
        return [k for k in tmp.keys() if not k.startswith("##")]

    def _check_recursion(self) -> None:
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {name: WHITE for name in self.functions}

        def dfs(name: str, stack: List[str]) -> None:
            color[name] = GRAY
            for callee in self.call_graph.get(name, ()):  # type: ignore[arg-type]
                if color.get(callee) == GRAY:
                    cycle = " -> ".join(stack + [name, callee])
                    raise CompileError("不支持递归调用: %s（8051 硬件栈很小，请改用循环）" % cycle)
                if color.get(callee) == WHITE:
                    dfs(callee, stack + [name])
            color[name] = BLACK

        for name in self.functions:
            if color[name] == WHITE:
                dfs(name, [])


def compile_source(source: str, xram_limit: int = 256) -> CompiledProgram:
    return Compiler(xram_limit=xram_limit).compile(source)
