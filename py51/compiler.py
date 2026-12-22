"""Python（MicroPython 风格子集）→ 虚拟机字节码 编译器。

支持：
  * 变量、常量（16 位有符号整数、bool）、算术/位运算/比较/逻辑运算
  * 编译期常量：元组 / 列表 / 字典 / 字符串 / 整数，可在编译阶段完成
    下标、切片、len、拼接、重复、比较、in、解包、for 遍历、f-string 等求值
  * 只赋值一次的变量自动作为编译期常量传播（不占 XRAM、不生成运行时赋值）
  * if / elif / else、while、for ... in range(...) / 常量序列、break、continue
  * def 函数（不支持递归、默认参数、关键字参数）
  * print(...)、time.sleep_ms/us、machine.Pin / machine.UART
  * from machine import Pin, UART；import time；from time import sleep_ms
  * from micropython import const
所有整数为 16 位有符号（-32768..32767），运算按 16 位回绕。
"""
from __future__ import annotations

import ast
import struct
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from . import bytecode as bc
from . import libraries as libs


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
# 常量求值辅助
# ---------------------------------------------------------------------------
_NOT_CONST = object()


class _ConstBail(Exception):
    """编译期解释函数时遇到无法静态求值的内容（副作用/运行时值/超步数），退回运行时编译。"""

# for 遍历常量序列 / 展开 range 的上限，防止编译期生成过多字节码
_UNROLL_SEQ_MAX = 256
_UNROLL_RANGE_MAX = 32


def _s16(v: int) -> int:
    """把整数按 16 位二补码解释为有符号数。"""
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _truthy(v: Any) -> bool:
    return bool(v)


def _pattern_names(target: ast.AST) -> Optional[List[str]]:
    """收集解包目标中的所有变量名；不支持的形式返回 None。"""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        out: List[str] = []
        for e in target.elts:
            if isinstance(e, ast.Starred):
                return None
            sub = _pattern_names(e)
            if sub is None:
                return None
            out.extend(sub)
        return out
    return None


def _add_target_names(target: ast.AST, counts: Dict[str, int]) -> None:
    if isinstance(target, ast.Name):
        counts[target.id] = counts.get(target.id, 0) + 1
    elif isinstance(target, (ast.Tuple, ast.List)):
        for e in target.elts:
            _add_target_names(e, counts)
    elif isinstance(target, ast.Starred):
        _add_target_names(target.value, counts)


def _count_assignments(stmts: List[ast.stmt]) -> Dict[str, int]:
    """统计一个作用域内所有语句对各名字的赋值次数（不进入嵌套函数/类）。"""
    counts: Dict[str, int] = {}

    def walk_stmt(s: ast.AST) -> None:
        if isinstance(s, ast.Assign):
            for t in s.targets:
                _add_target_names(t, counts)
        elif isinstance(s, ast.AnnAssign):
            if s.value is not None:
                _add_target_names(s.target, counts)
        elif isinstance(s, ast.AugAssign):
            _add_target_names(s.target, counts)
        elif isinstance(s, ast.For):
            _add_target_names(s.target, counts)
            for x in s.body + s.orelse:
                walk_stmt(x)
        elif isinstance(s, (ast.If, ast.While)):
            for x in s.body + s.orelse:
                walk_stmt(x)
        elif isinstance(s, ast.With):
            for item in s.items:
                if item.optional_vars is not None:
                    _add_target_names(item.optional_vars, counts)
            for x in s.body:
                walk_stmt(x)
        elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return

    for s in stmts:
        walk_stmt(s)
    return counts


def _loaded_names(node: ast.AST) -> Set[str]:
    """收集节点中所有被读取（Load）的名字，不进入嵌套函数/类。"""
    out: Set[str] = set()

    def walk(n: ast.AST) -> None:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            out.add(n.id)
        for c in ast.iter_child_nodes(n):
            walk(c)

    walk(node)
    return out


def _iter_scope_nodes(stmts: List[ast.stmt]) -> List[ast.AST]:
    """按源顺序列出作用域内的所有语句节点（不进入嵌套函数/类）。"""
    out: List[ast.AST] = []

    def walk(n: ast.AST) -> None:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        out.append(n)
        for c in ast.iter_child_nodes(n):
            if isinstance(c, ast.stmt):
                walk(c)

    for s in stmts:
        walk(s)
    return out


# ---------------------------------------------------------------------------
# 字节码窥孔优化
# ---------------------------------------------------------------------------
def _f_div(a: int, b: int) -> int:
    return 32767 if b == 0 else _s16(a // b)


def _f_mod(a: int, b: int) -> int:
    return 0 if b == 0 else _s16(a % b)


def _f_shl(a: int, b: int) -> int:
    if b < 0 or b > 255:
        return 0
    return _s16((a & 0xFFFF) << b)


def _f_shr(a: int, b: int) -> int:
    if b < 0 or b > 255:
        return -1 if a < 0 else 0
    return _s16(a >> b)


_FOLD_BINOPS = {
    bc.ADD: lambda a, b: _s16(a + b),
    bc.SUB: lambda a, b: _s16(a - b),
    bc.MUL: lambda a, b: _s16(a * b),
    bc.DIV: _f_div,
    bc.MOD: _f_mod,
    bc.AND: lambda a, b: _s16(a & b),
    bc.OR: lambda a, b: _s16(a | b),
    bc.XOR: lambda a, b: _s16(a ^ b),
    bc.SHL: _f_shl,
    bc.SHR: _f_shr,
    bc.LT: lambda a, b: 1 if a < b else 0,
    bc.LE: lambda a, b: 1 if a <= b else 0,
    bc.GT: lambda a, b: 1 if a > b else 0,
    bc.GE: lambda a, b: 1 if a >= b else 0,
    bc.EQ: lambda a, b: 1 if a == b else 0,
    bc.NE: lambda a, b: 1 if a != b else 0,
}

_FOLD_UNOPS = {
    bc.NEG: lambda a: _s16(-a),
    bc.NOT: lambda a: 1 if a == 0 else 0,
    bc.INV: lambda a: _s16(~a),
}


def _peephole(code: bytearray, orig_len: Optional[int] = None) -> Tuple[bytearray, List[int], Dict[int, int]]:
    """轻量窥孔优化：消除无用的压栈/弹栈、跳转到下一条、折叠常量运算。

    返回 (新字节码, 新的重定位位置列表, 旧偏移→新偏移映射)。
    """
    n = len(code)
    items: List[Dict[str, Any]] = []
    pc = 0
    while pc < n:
        start = pc
        op = code[pc]
        pc += 1
        arg: Optional[int] = None
        data = b""
        if op in bc.ADDR_OPS:
            arg = code[pc] | (code[pc + 1] << 8)
            pc += 2
        elif op in (bc.PRINT_STR, bc.PUSH_TADDR):
            ln = code[pc] | (code[pc + 1] << 8)
            pc += 2
            data = bytes(code[pc:pc + ln])
            pc += ln
        items.append({"op": op, "arg": arg, "data": data, "srcs": [start]})

    orig_len = n if orig_len is None else orig_len
    tail_srcs: List[int] = []
    for _ in range(8):
        out: List[Dict[str, Any]] = []
        pending: List[int] = []
        changed = False
        i = 0
        m = len(items)
        while i < m:
            it = items[i]
            j = i + 1
            k = i + 2
            op = it["op"]

            # PUSH_IMM / PUSH_VAR ; DROP —— 表达式语句的无用结果
            if op == bc.PUSH_IMM and j < m and items[j]["op"] == bc.DROP:
                pending.extend(it["srcs"])
                pending.extend(items[j]["srcs"])
                i += 2
                changed = True
                continue
            if op == bc.PUSH_VAR and j < m and items[j]["op"] == bc.POP_VAR and items[j]["arg"] == it["arg"]:
                pending.extend(it["srcs"])
                pending.extend(items[j]["srcs"])
                i += 2
                changed = True
                continue
            if op == bc.DUP and j < m and items[j]["op"] == bc.DROP:
                pending.extend(it["srcs"])
                pending.extend(items[j]["srcs"])
                i += 2
                changed = True
                continue

            # 跳转到下一条指令
            if op == bc.JMP:
                nxt = items[j]["srcs"][0] if j < m else orig_len
                if it["arg"] == nxt:
                    pending.extend(it["srcs"])
                    i += 1
                    changed = True
                    continue
            if op in (bc.JZ, bc.JNZ):
                nxt = items[j]["srcs"][0] if j < m else orig_len
                if it["arg"] == nxt:
                    out.append({"op": bc.DROP, "arg": None, "data": b"",
                                "srcs": pending + it["srcs"]})
                    pending = []
                    i += 1
                    changed = True
                    continue

            # PUSH_IMM ; JZ/JNZ
            if op == bc.PUSH_IMM and j < m and items[j]["op"] in (bc.JZ, bc.JNZ):
                a = _s16(it["arg"])
                jump_if = (a == 0) if items[j]["op"] == bc.JZ else (a != 0)
                srcs = pending + it["srcs"] + items[j]["srcs"]
                pending = []
                if jump_if:
                    out.append({"op": bc.JMP, "arg": items[j]["arg"], "data": b"", "srcs": srcs})
                i += 2
                changed = True
                continue

            # PUSH_IMM a ; PUSH_IMM b ; <binop>
            if (op == bc.PUSH_IMM and j < m and items[j]["op"] == bc.PUSH_IMM
                    and k < m and items[k]["op"] in _FOLD_BINOPS):
                a = _s16(it["arg"])
                b = _s16(items[j]["arg"])
                r = _FOLD_BINOPS[items[k]["op"]](a, b)
                srcs = pending + it["srcs"] + items[j]["srcs"] + items[k]["srcs"]
                pending = []
                out.append({"op": bc.PUSH_IMM, "arg": r & 0xFFFF, "data": b"", "srcs": srcs})
                i += 3
                changed = True
                continue

            # PUSH_IMM a ; <unop>
            if op == bc.PUSH_IMM and j < m and items[j]["op"] in _FOLD_UNOPS:
                a = _s16(it["arg"])
                r = _FOLD_UNOPS[items[j]["op"]](a)
                srcs = pending + it["srcs"] + items[j]["srcs"]
                pending = []
                out.append({"op": bc.PUSH_IMM, "arg": r & 0xFFFF, "data": b"", "srcs": srcs})
                i += 2
                changed = True
                continue

            new = dict(it)
            new["srcs"] = pending + it["srcs"]
            pending = []
            out.append(new)
            i += 1

        if changed:
            tail_srcs = pending
            items = out
        else:
            break

    # 建立旧偏移 → 新偏移映射
    old_to_new: Dict[int, int] = {}
    pos = 0
    for it in items:
        for s in it["srcs"]:
            old_to_new[s] = pos
        size = 1
        if it["op"] in bc.ADDR_OPS:
            size = 3
        elif it["op"] in (bc.PRINT_STR, bc.PUSH_TADDR):
            size = 3 + len(it["data"])
        pos += size
    for s in tail_srcs:
        old_to_new[s] = pos
    old_to_new[orig_len] = pos

    new_code = bytearray()
    new_relocs: List[int] = []
    for it in items:
        op = it["op"]
        new_code.append(op)
        if op in bc.ADDR_OPS:
            arg = it["arg"]
            if op in (bc.JMP, bc.JZ, bc.JNZ, bc.CALL):
                new_relocs.append(len(new_code))
                arg = old_to_new.get(arg, arg)
            new_code.extend(struct.pack("<H", arg & 0xFFFF))
        elif op in (bc.PRINT_STR, bc.PUSH_TADDR):
            data = it["data"]
            new_code.extend(struct.pack("<H", len(data)))
            new_code.extend(data)
    return new_code, new_relocs, old_to_new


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
    const_locals: Dict[str, Any] = field(default_factory=dict)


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

        # 编译期常量与优化相关状态
        self.const_globals: Dict[str, Any] = {}
        self.const_locals: Dict[str, Any] = {}
        self._const_stmts: Set[int] = set()
        self._module_assign_counts: Dict[str, int] = {}
        self._module_names_all: Set[str] = set()
        self._fn_assign_counts: Dict[str, Dict[str, int]] = {}
        self._global_mutated: Set[str] = set()
        self._pure_loop_vars: Dict[int, Set[str]] = {}
        self._fn_nodes: Dict[str, ast.FunctionDef] = {}
        self._fn_global_decls: Dict[str, Set[str]] = {}
        self._const_active: Set[str] = set()
        self._const_budget: Optional[List[int]] = None

        # 内置库内联状态
        self._lib_loaded: Dict[str, Dict[str, Any]] = {}
        self._lib_load_order: List[str] = []
        self._lib_loading: Set[str] = set()
        self._lib_modules: Dict[str, str] = {}          # 用户别名 -> 库名
        self._lib_fn_aliases: Dict[str, str] = {}       # 用户导入的函数名 -> 内联函数名
        self._lib_var_aliases: Dict[str, str] = {}      # 用户导入的变量/常量名 -> 内联全局名
        self._lib_fn_origin: Dict[str, Tuple[str, str]] = {}
        self._display_names: Dict[str, str] = {}

        # 运行时字节数组（bytearray）与 XRAM 块分配
        self.bytearrays: Set[str] = set()
        self._fn_bytearrays: Dict[str, Set[str]] = {}
        self._bytearray_len: Dict[str, int] = {}
        self._fn_bytearray_len: Dict[str, Dict[str, int]] = {}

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

    def _alloc_bytes(self, size: int, node: Optional[ast.AST] = None) -> int:
        if size <= 0 or size > 32767:
            self._const_err("bytearray() 的长度必须在 1..32767 之间", node)
        if self.xram_top % 2:
            self.xram_top += 1
        base = self.xram_top
        self.xram_top += size
        if self.xram_top > self.xram_limit:
            raise CompileError(
                "变量/缓冲区过多：需要 %d 字节 XRAM，超出该型号上限 %d 字节；"
                "请减小 bytearray 长度、减少变量，或改用 RAM 更大的型号"
                % (self.xram_top, self.xram_limit),
                getattr(node, "lineno", None), getattr(node, "col_offset", None))
        return base

    def _is_bytearray(self, name: str) -> bool:
        if self.fn is not None and name in self._fn_bytearrays.get(self.fn.name, ()):
            return True
        return name in self.bytearrays

    def _bytearray_size(self, name: str) -> Optional[int]:
        if self.fn is not None and name in self._fn_bytearray_len.get(self.fn.name, {}):
            return self._fn_bytearray_len[self.fn.name][name]
        return self._bytearray_len.get(name)

    def _mark_bytearray(self, name: str, size: int) -> None:
        if self.fn is not None and name not in self.globals:
            self._fn_bytearrays.setdefault(self.fn.name, set()).add(name)
            self._fn_bytearray_len.setdefault(self.fn.name, {})[name] = size
        else:
            self.bytearrays.add(name)
            self._bytearray_len[name] = size

    def _bytearray_ctor_len(self, node: ast.AST) -> Optional[int]:
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "bytearray" and not node.keywords and len(node.args) == 1):
            n = self._const_int(node.args[0])
            if n is not None:
                return n
            self._const_err("bytearray(n) 的长度必须是编译期整数常量", node)
        return None

    def _lookup(self, name: str, node: Optional[ast.AST] = None) -> int:
        if name in self._lib_var_aliases:
            name = self._lib_var_aliases[name]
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
    def _collect_targets(self, node: ast.AST, scope: Dict[str, int], top: bool = False,
                         skip: Optional[Set[str]] = None) -> None:
        skip = skip or set()
        if isinstance(node, ast.Assign):
            for t in node.targets:
                self._collect_name_target(t, scope, node, skip)
        elif isinstance(node, ast.AugAssign):
            self._collect_name_target(node.target, scope, node, skip)
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None:
                self._collect_name_target(node.target, scope, node, skip)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        elif isinstance(node, ast.For):
            pure = self._pure_loop_vars.get(id(node), set())
            self._collect_name_target(node.target, scope, node, skip | pure)
            for s in node.body + node.orelse:
                self._collect_targets(s, scope, skip=skip)
        elif isinstance(node, (ast.If, ast.While)):
            for s in node.body + node.orelse:
                self._collect_targets(s, scope, skip=skip)
        elif isinstance(node, ast.With):
            for s in node.body:
                self._collect_targets(s, scope, skip=skip)

    def _collect_name_target(self, target: ast.AST, scope: Dict[str, int], node: ast.AST,
                             skip: Set[str]) -> None:
        if isinstance(target, ast.Name):
            if target.id in skip:
                return
            self._alloc(scope, target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for e in target.elts:
                if isinstance(e, ast.Starred):
                    raise CompileError("不支持星号解包赋值", getattr(node, "lineno", None))
                self._collect_name_target(e, scope, node, skip)
        elif isinstance(target, ast.Starred):
            raise CompileError("不支持星号解包赋值", getattr(node, "lineno", None))
        elif isinstance(target, (ast.Subscript, ast.Attribute)):
            # 下标/属性赋值在编译语句时再校验（bytearray 支持运行时下标写入）
            return
        else:
            raise CompileError("不支持的赋值目标", getattr(node, "lineno", None))

    # ------------------------------------------------------------------
    # 编译期常量求值
    # ------------------------------------------------------------------
    def _const_err(self, msg: str, node: Optional[ast.AST]) -> None:
        raise CompileError(msg, getattr(node, "lineno", None), getattr(node, "col_offset", None))

    def _check_int16(self, v: int, node: Optional[ast.AST]) -> int:
        """校验字面量/转换结果在 16 位可表示范围内，并规范化为有符号 16 位值。"""
        if not -32768 <= v <= 65535:
            self._const_err("整数常量超出 16 位范围: %d（范围 -32768..32767）" % v, node)
        return _s16(v)

    def _lib_var_lookup(self, node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Name) and node.id in self._lib_var_aliases:
            return self._lib_var_aliases[node.id]
        ref = self._resolve_ref(node)
        if ref is not None and ref[0] == "__lib__":
            mod, attr = ref[1].split(".", 1)
            return "__lg_%s__%s" % (mod, attr)
        return None

    def _resolve_lib_fn(self, func: ast.AST) -> Optional[str]:
        if isinstance(func, ast.Name):
            return self._lib_fn_aliases.get(func.id)
        ref = self._resolve_ref(func)
        if ref is not None and ref[0] == "__lib__":
            mod, attr = ref[1].split(".", 1)
            m = "__lfn_%s__%s" % (mod, attr)
            if m in self.functions:
                return m
        return None

    def _const_lookup(self, name: str) -> Any:
        if name in self.const_locals:
            return self.const_locals[name]
        if (self.fn is not None and name in self.fn.params
                and name not in self.fn.global_decls):
            return _NOT_CONST
        if name in self._lib_var_aliases:
            name = self._lib_var_aliases[name]
        if name in self.const_globals:
            return self.const_globals[name]
        return _NOT_CONST

    def _const_value(self, node: ast.AST) -> Any:
        """尝试在编译期求值；不可求值时返回 _NOT_CONST。"""
        try:
            return self._const_eval(node)
        except CompileError:
            raise
        except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError) as exc:
            raise CompileError("常量表达式求值失败: %s" % exc,
                               getattr(node, "lineno", None), getattr(node, "col_offset", None)) from exc

    def _const_eval(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                return int(v)
            if isinstance(v, int):
                # 字面量范围在 _emit_const_scalar / _expr 中检查（UART 波特率等参数可超过 16 位）
                return v
            if isinstance(v, str):
                return v
            return _NOT_CONST

        if isinstance(node, ast.Name):
            if node.id == "__name__":
                return _NOT_CONST
            return self._const_lookup(node.id)

        if isinstance(node, ast.Attribute):
            lname = self._lib_var_lookup(node)
            if lname is not None:
                return self._const_lookup(lname)
            return _NOT_CONST

        if isinstance(node, ast.BinOp):
            op = node.op
            if isinstance(op, (ast.Div, ast.Pow, ast.MatMult)):
                return _NOT_CONST
            a = self._const_value(node.left)
            if a is _NOT_CONST:
                return _NOT_CONST
            b = self._const_value(node.right)
            if b is _NOT_CONST:
                return _NOT_CONST
            return self._const_binop(op, a, b, node)

        if isinstance(node, ast.UnaryOp):
            a = self._const_value(node.operand)
            if a is _NOT_CONST:
                return _NOT_CONST
            op = node.op
            if isinstance(op, ast.Not):
                return 1 if not _truthy(a) else 0
            if type(a) is not int:
                self._const_err("常量一元运算需要整数操作数", node)
            a = self._check_int16(a, node)
            if isinstance(op, ast.USub):
                return _s16(-a)
            if isinstance(op, ast.UAdd):
                return a
            if isinstance(op, ast.Invert):
                return _s16(~a)
            return _NOT_CONST

        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                last: Any = 1
                for vnode in node.values:
                    v = self._const_value(vnode)
                    if v is _NOT_CONST:
                        return _NOT_CONST
                    last = v
                    if not _truthy(v):
                        return v
                return last
            last = 0
            for vnode in node.values:
                v = self._const_value(vnode)
                if v is _NOT_CONST:
                    return _NOT_CONST
                last = v
                if _truthy(v):
                    return v
            return last

        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                return _NOT_CONST
            op = node.ops[0]
            if isinstance(op, (ast.Is, ast.IsNot)):
                return _NOT_CONST
            a = self._const_value(node.left)
            if a is _NOT_CONST:
                return _NOT_CONST
            b = self._const_value(node.comparators[0])
            if b is _NOT_CONST:
                return _NOT_CONST
            return self._const_compare(op, a, b, node)

        if isinstance(node, ast.IfExp):
            t = self._const_value(node.test)
            if t is _NOT_CONST:
                return _NOT_CONST
            return self._const_value(node.body if _truthy(t) else node.orelse)

        if isinstance(node, ast.Tuple):
            vals = []
            for e in node.elts:
                if isinstance(e, ast.Starred):
                    self._const_err("不支持 * 展开", node)
                v = self._const_value(e)
                if v is _NOT_CONST:
                    return _NOT_CONST
                vals.append(self._check_int16(v, node) if type(v) is int else v)
            return tuple(vals)

        if isinstance(node, ast.List):
            vals = []
            for e in node.elts:
                if isinstance(e, ast.Starred):
                    self._const_err("不支持 * 展开", node)
                v = self._const_value(e)
                if v is _NOT_CONST:
                    return _NOT_CONST
                vals.append(self._check_int16(v, node) if type(v) is int else v)
            return vals

        if isinstance(node, ast.Dict):
            d: Dict[Any, Any] = {}
            for knode, vnode in zip(node.keys, node.values):
                if knode is None:
                    self._const_err("不支持 ** 展开", node)
                k = self._const_value(knode)
                if k is _NOT_CONST:
                    return _NOT_CONST
                v = self._const_value(vnode)
                if v is _NOT_CONST:
                    return _NOT_CONST
                if type(k) is int:
                    k = self._check_int16(k, node)
                if type(v) is int:
                    v = self._check_int16(v, node)
                try:
                    d[k] = v
                except TypeError as exc:
                    self._const_err("字典的键必须是可哈希的常量: %s" % exc, node)
            return d

        if isinstance(node, ast.Set):
            return _NOT_CONST

        if isinstance(node, ast.Subscript):
            base = self._const_value(node.value)
            if base is _NOT_CONST:
                return _NOT_CONST
            sl = node.slice
            if isinstance(sl, ast.Slice):
                parts = []
                for part in (sl.lower, sl.upper, sl.step):
                    if part is None:
                        parts.append(None)
                    else:
                        pv = self._const_value(part)
                        if pv is _NOT_CONST:
                            return _NOT_CONST
                        if type(pv) is not int:
                            self._const_err("切片的边界必须是整数常量", node)
                        parts.append(pv)
                try:
                    idx: Any = slice(*parts)
                except ValueError as exc:
                    self._const_err("切片参数错误: %s" % exc, node)
            else:
                idx = self._const_value(sl)
                if idx is _NOT_CONST:
                    return _NOT_CONST
            return self._const_subscript(base, idx, node)

        if isinstance(node, ast.JoinedStr):
            parts: List[str] = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value)
                elif isinstance(v, ast.FormattedValue):
                    val = self._const_value(v.value)
                    if val is _NOT_CONST:
                        return _NOT_CONST
                    if type(val) is int:
                        val = self._check_int16(val, node)
                    if v.conversion == 115:
                        val = str(val)
                    elif v.conversion == 114:
                        val = repr(val)
                    elif v.conversion == 97:
                        val = ascii(val)
                    spec = ""
                    if v.format_spec is not None:
                        sv = self._const_value(v.format_spec)
                        if sv is _NOT_CONST:
                            return _NOT_CONST
                        if type(sv) is not str:
                            self._const_err("f-string 格式说明必须是常量字符串", node)
                        spec = sv
                    try:
                        parts.append(format(val, spec))
                    except (ValueError, TypeError) as exc:
                        self._const_err("f-string 格式化失败: %s" % exc, node)
                else:
                    return _NOT_CONST
            return "".join(parts)

        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Name) and func.id == "len" and len(node.args) == 1
                    and not node.keywords and isinstance(node.args[0], ast.Name)
                    and self._is_bytearray(node.args[0].id)):
                sz = self._bytearray_size(node.args[0].id)
                if sz is not None:
                    return sz
            v = self._const_call(node)
            if v is not _NOT_CONST:
                return v
            if isinstance(func, ast.Attribute) and not node.keywords and not any(
                    isinstance(a, ast.Starred) for a in node.args):
                base = self._const_value(func.value)
                if base is not _NOT_CONST:
                    vals = [self._const_value(a) for a in node.args]
                    if all(x is not _NOT_CONST for x in vals):
                        res = self._apply_const_method(base, func.attr, vals, node)
                        if res is not _NOT_CONST:
                            return res
            return self._const_eval_user_call_node(node)

        return _NOT_CONST

    def _const_subscript(self, base: Any, idx: Any, node: ast.AST) -> Any:
        if isinstance(base, dict):
            try:
                return base[idx]
            except (KeyError, TypeError) as exc:
                self._const_err("字典下标访问失败: %s" % exc, node)
        if isinstance(base, (str, tuple, list)):
            if not isinstance(idx, (int, slice)):
                self._const_err("序列下标必须是整数常量或切片", node)
            if type(idx) is int:
                idx = self._check_int16(idx, node)
            try:
                return base[idx]
            except IndexError as exc:
                self._const_err("下标越界: %s" % exc, node)
        self._const_err("常量 %s 不支持下标访问" % type(base).__name__, node)

    def _const_binop(self, op: ast.operator, a: Any, b: Any, node: ast.AST) -> Any:
        if type(a) is int and type(b) is int:
            # 与虚拟机保持一致：按 16 位有符号回绕运算
            a = self._check_int16(a, node)
            b = self._check_int16(b, node)
            if isinstance(op, ast.Add):
                return _s16(a + b)
            if isinstance(op, ast.Sub):
                return _s16(a - b)
            if isinstance(op, ast.Mult):
                return _s16(a * b)
            if isinstance(op, ast.FloorDiv):
                # 与虚拟机一致：除数为 0 时结果为 32767
                return _f_div(a, b)
            if isinstance(op, ast.Mod):
                # 与虚拟机一致：除数为 0 时结果为 0
                return _f_mod(a, b)
            if isinstance(op, ast.BitAnd):
                return _s16(a & b)
            if isinstance(op, ast.BitOr):
                return _s16(a | b)
            if isinstance(op, ast.BitXor):
                return _s16(a ^ b)
            if isinstance(op, ast.LShift):
                return _f_shl(a, b)
            if isinstance(op, ast.RShift):
                return _f_shr(a, b)
        if isinstance(a, str) and isinstance(b, str) and isinstance(op, ast.Add):
            return a + b
        if isinstance(op, ast.Mult):
            if isinstance(a, str) and type(b) is int:
                return a * self._check_int16(b, node)
            if isinstance(b, str) and type(a) is int:
                return b * self._check_int16(a, node)
            if isinstance(a, tuple) and type(b) is int:
                return a * self._check_int16(b, node)
            if type(a) is int and isinstance(b, tuple):
                return b * self._check_int16(a, node)
            if isinstance(a, list) and type(b) is int:
                return a * self._check_int16(b, node)
            if type(a) is int and isinstance(b, list):
                return b * self._check_int16(a, node)
        if isinstance(a, tuple) and isinstance(b, tuple) and isinstance(op, ast.Add):
            return a + b
        if isinstance(a, list) and isinstance(b, list) and isinstance(op, ast.Add):
            return a + b
        self._const_err("常量运算不支持: %s %s %s" % (type(a).__name__, type(op).__name__, type(b).__name__), node)

    def _const_compare(self, op: ast.cmpop, a: Any, b: Any, node: ast.AST) -> int:
        if isinstance(op, (ast.In, ast.NotIn)):
            if not isinstance(b, (str, tuple, list, dict)):
                self._const_err("in / not in 的右侧必须是常量字符串、元组、列表或字典", node)
            try:
                found = a in b
            except TypeError as exc:
                self._const_err("in 比较失败: %s" % exc, node)
            return int(found) if isinstance(op, ast.In) else int(not found)
        if isinstance(op, ast.Eq):
            return int(a == b)
        if isinstance(op, ast.NotEq):
            return int(a != b)
        # 有序比较
        try:
            if isinstance(op, ast.Lt):
                return int(a < b)
            if isinstance(op, ast.LtE):
                return int(a <= b)
            if isinstance(op, ast.Gt):
                return int(a > b)
            if isinstance(op, ast.GtE):
                return int(a >= b)
        except TypeError as exc:
            self._const_err("常量比较失败: %s" % exc, node)
        return _NOT_CONST  # pragma: no cover

    def _const_call(self, node: ast.Call) -> Any:
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            return _NOT_CONST
        func = node.func
        # from micropython import const / micropython.const(...)
        if self._resolve_ref(func) == ("micropython", "const"):
            if len(node.args) != 1:
                self._const_err("const() 需要 1 个参数", node)
            v = self._const_value(node.args[0])
            if v is _NOT_CONST:
                self._const_err("const() 的参数必须是编译期常量", node)
            return v
        if not isinstance(func, ast.Name):
            return _NOT_CONST
        vals = []
        for a in node.args:
            v = self._const_value(a)
            if v is _NOT_CONST:
                return _NOT_CONST
            vals.append(v)
        return self._apply_const_builtin(func.id, vals, node)

    def _apply_const_builtin(self, name: str, vals: List[Any], node: ast.AST) -> Any:
        """对已求值的常量参数应用内建函数；不支持或参数个数不符时返回 _NOT_CONST。"""
        if name == "len":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if not isinstance(v, (str, tuple, list, dict)):
                self._const_err("len() 的参数必须是编译期常量字符串、元组、列表或字典", node)
            return self._check_int16(len(v), node)
        if name == "abs":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if type(v) is not int:
                self._const_err("abs() 需要整数常量参数", node)
            return _s16(abs(self._check_int16(v, node)))
        if name == "int":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if type(v) is int:
                return self._check_int16(v, node)
            if isinstance(v, str):
                try:
                    return self._check_int16(int(v), node)
                except ValueError as exc:
                    self._const_err("int() 无法转换: %s" % exc, node)
            self._const_err("int() 的参数必须是整数或数字字符串常量", node)
        if name == "round":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if type(v) is not int:
                self._const_err("round() 需要整数常量参数", node)
            return self._check_int16(v, node)
        if name == "bool":
            if len(vals) != 1:
                return _NOT_CONST
            return int(_truthy(vals[0]))
        if name in ("str", "repr"):
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if type(v) is int:
                v = self._check_int16(v, node)
            return str(v) if name == "str" else repr(v)
        if name in ("min", "max"):
            if not vals:
                return _NOT_CONST
            if len(vals) == 1 and isinstance(vals[0], (tuple, list, str)):
                seq = list(vals[0])
            else:
                seq = vals
            if not seq:
                self._const_err("%s() 的参数不能为空" % name, node)
            try:
                res = min(seq) if name == "min" else max(seq)
            except TypeError as exc:
                self._const_err("%s() 参数类型不可比较: %s" % (name, exc), node)
            return self._check_int16(res, node) if type(res) is int else res
        if name == "chr":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if type(v) is not int:
                self._const_err("chr() 需要整数常量参数", node)
            try:
                return chr(v)
            except ValueError as exc:
                self._const_err("chr() 参数超出范围: %s" % exc, node)
        if name == "ord":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if not isinstance(v, str) or len(v) != 1:
                self._const_err("ord() 需要长度为 1 的字符串常量", node)
            return self._check_int16(ord(v), node)
        if name == "sum":
            if len(vals) != 1 or not isinstance(vals[0], (tuple, list)):
                return _NOT_CONST
            total = 0
            for it in vals[0]:
                if type(it) is not int:
                    self._const_err("sum() 只支持整数序列", node)
                total = _s16(total + self._check_int16(it, node))
            return total
        if name == "sorted":
            if len(vals) != 1 or not isinstance(vals[0], (tuple, list)):
                return _NOT_CONST
            try:
                return sorted(vals[0])
            except TypeError as exc:
                self._const_err("sorted() 参数不可比较: %s" % exc, node)
        if name == "reversed":
            if len(vals) != 1 or not isinstance(vals[0], (tuple, list, str)):
                return _NOT_CONST
            return list(reversed(vals[0]))
        if name == "tuple":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if isinstance(v, (tuple, list, str, dict)):
                return tuple(v)
            return _NOT_CONST
        if name == "list":
            if len(vals) != 1:
                return _NOT_CONST
            v = vals[0]
            if isinstance(v, (tuple, list, str, dict)):
                return list(v)
            return _NOT_CONST
        return _NOT_CONST

    def _apply_const_method(self, obj: Any, name: str, vals: List[Any], node: ast.AST) -> Any:
        """对编译期常量调用字符串/序列方法（用于 strutil 等库的编译期求值）。"""
        if isinstance(obj, str):
            try:
                if name in ("upper", "lower", "strip", "lstrip", "rstrip",
                            "title", "capitalize", "swapcase"):
                    if vals:
                        return _NOT_CONST
                    return getattr(obj, name)()
                if name in ("isdigit", "isalpha", "isalnum", "isspace", "isupper", "islower",
                            "isnumeric", "isdecimal"):
                    if vals:
                        return _NOT_CONST
                    return int(getattr(obj, name)())
                if name in ("startswith", "endswith"):
                    if len(vals) != 1 or not isinstance(vals[0], str):
                        return _NOT_CONST
                    return int(getattr(obj, name)(vals[0]))
                if name in ("count", "find", "rfind", "index"):
                    if len(vals) not in (1, 2) or not isinstance(vals[0], str):
                        return _NOT_CONST
                    args: List[Any] = [vals[0]]
                    if len(vals) == 2:
                        if type(vals[1]) is not int:
                            return _NOT_CONST
                        args.append(self._check_int16(vals[1], node))
                    res = getattr(obj, name)(*args)
                    return self._check_int16(res, node) if type(res) is int else res
                if name == "replace":
                    if len(vals) not in (2, 3) or not all(isinstance(v, str) for v in vals[:2]):
                        return _NOT_CONST
                    if len(vals) == 3:
                        if type(vals[2]) is not int:
                            return _NOT_CONST
                        return obj.replace(vals[0], vals[1], self._check_int16(vals[2], node))
                    return obj.replace(vals[0], vals[1])
                if name == "split":
                    if len(vals) > 1:
                        return _NOT_CONST
                    if vals:
                        if not isinstance(vals[0], str):
                            return _NOT_CONST
                        return obj.split(vals[0])
                    return obj.split()
                if name == "join":
                    if len(vals) != 1 or not isinstance(vals[0], (list, tuple)):
                        return _NOT_CONST
                    items = []
                    for it in vals[0]:
                        if type(it) is int:
                            it = self._check_int16(it, node)
                        items.append(str(it))
                    return obj.join(items)
                if name == "format":
                    return obj.format(*vals)
            except (ValueError, TypeError) as exc:
                self._const_err("字符串方法 %s() 失败: %s" % (name, exc), node)
        if isinstance(obj, (tuple, list)):
            try:
                if name == "count" and len(vals) == 1:
                    return self._check_int16(obj.count(vals[0]), node)
                if name == "index" and len(vals) == 1:
                    return self._check_int16(obj.index(vals[0]), node)
            except ValueError as exc:
                self._const_err("序列方法 %s() 失败: %s" % (name, exc), node)
        return _NOT_CONST

    def _is_macro_fn(self, name: str) -> bool:
        origin = self._lib_fn_origin.get(name)
        return origin is not None and libs.get_string_macro(origin[0], origin[1]) is not None

    def _const_eval_user_call_node(self, node: ast.Call) -> Any:
        func = node.func
        if isinstance(func, ast.Name) and func.id in self.functions:
            name = func.id
        else:
            name = self._resolve_lib_fn(func)
            if name is None:
                return _NOT_CONST
        if self._is_macro_fn(name):
            return _NOT_CONST
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            return _NOT_CONST
        vals = []
        for a in node.args:
            v = self._const_value(a)
            if v is _NOT_CONST:
                return _NOT_CONST
            vals.append(v)
        return self._const_eval_user_call(name, vals)

    def _const_eval_user_call(self, name: str, arg_values: List[Any]) -> Any:
        """在编译期解释纯函数（参数全为常量、无副作用时），失败则退回运行时编译。"""
        if self._is_macro_fn(name):
            return _NOT_CONST
        fn = self.functions[name]
        fnode = self._fn_nodes[name]
        if len(arg_values) != len(fn.params):
            return _NOT_CONST
        if name in self._const_active or len(self._const_active) > 32:
            return _NOT_CONST
        gdecls = self._fn_global_decls.get(name, set())
        counts = self._fn_assign_counts.get(name, {})
        local_names = (set(fn.params) | set(counts.keys())) - gdecls
        own_budget = self._const_budget is None
        if own_budget:
            self._const_budget = [20000]
        self._const_active.add(name)
        try:
            env = {p: v for p, v in zip(fn.params, arg_values)}
            interp = _ConstFnInterp(self, fnode, env, gdecls, local_names)
            return interp.run()
        except _ConstBail:
            return _NOT_CONST
        finally:
            self._const_active.discard(name)
            if own_budget:
                self._const_budget = None

    def _const_int(self, node: ast.AST) -> Optional[int]:
        v = self._const_value(node)
        if type(v) is int and -32768 <= v <= 65535:
            return _s16(v)
        return None

    def _const_str(self, node: ast.AST) -> Optional[str]:
        v = self._const_value(node)
        return v if type(v) is str else None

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
            mod = self._lib_modules.get(node.value.id)
            if mod is not None:
                return ("__lib__", mod + "." + node.attr)
        return None

    # ------------------------------------------------------------------
    # 表达式
    # ------------------------------------------------------------------
    def _emit_const_scalar(self, v: Any, node: ast.AST) -> None:
        if type(v) is int:
            self.em.push_imm(self._check_int16(v, node))
            return
        self._const_err(
            "编译期常量 %r 不能作为运行时值使用（仅可用于 print()、uart.write()、len()、下标、切片、for 遍历、解包等编译期可求值的场合）"
            % (v,), node)

    def _emit_flash_table(self, data: bytes) -> None:
        self.em.op(bc.PUSH_TADDR)
        self.em.u16(len(data))
        self.em.raw(data)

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

        # 编译期常量（变量、折叠表达式、len()/下标/切片/f-string 等）
        cv = self._const_value(node)
        if cv is not _NOT_CONST:
            self._emit_const_scalar(cv, node)
            return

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
                if isinstance(op, (ast.In, ast.NotIn)):
                    raise CompileError("in / not in 仅支持编译期常量（如 x in (1, 2, 3) 且 x 为常量）", lineno, col)
                raise CompileError("不支持的比较运算符: %s" % type(op).__name__, lineno, col)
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

        if isinstance(node, ast.Subscript):
            base_node = node.value
            # 运行时字节数组：buf[i] -> LOAD8
            if isinstance(base_node, ast.Name) and self._is_bytearray(base_node.id):
                if isinstance(node.slice, ast.Slice):
                    raise CompileError("bytearray 暂不支持切片访问", lineno, col)
                addr = self._lookup(base_node.id, base_node)
                em.op(bc.PUSH_VAR)
                em.u16(addr)
                self._expr(node.slice)
                em.op(bc.LOAD8)
                return
            if not isinstance(node.slice, ast.Slice):
                base = self._const_value(base_node)
                if isinstance(base, str):
                    self._emit_flash_table(base.encode("utf-8"))
                    self._expr(node.slice)
                    em.op(bc.TLOAD8)
                    return
                if isinstance(base, (tuple, list)) and base:
                    if not all(type(x) is int for x in base):
                        raise CompileError("运行时下标访问只支持整数常量元组/列表；字符串请用字符串常量表",
                                           lineno, col)
                    if len(base) > 16384:
                        raise CompileError("常量表过长（%d 项）" % len(base), lineno, col)
                    data = b"".join(struct.pack("<H", x & 0xFFFF) for x in base)
                    self._emit_flash_table(data)
                    self._expr(node.slice)
                    em.op(bc.TLOAD16)
                    return
            raise CompileError("下标访问需要编译期常量：被索引对象和下标都必须是编译期可确定的"
                               "（例如常量元组/列表/字典/字符串，以及用常量下标访问；"
                               "bytearray 支持运行时整数下标）", lineno, col)

        if isinstance(node, ast.Tuple):
            raise CompileError("元组只能在编译期求值：所有元素必须是编译期常量"
                               "（如字面量、只赋值一次的常量变量），且整体不能被当作运行时值", lineno, col)
        if isinstance(node, ast.List):
            raise CompileError("列表只能在编译期求值：所有元素必须是编译期常量"
                               "（如字面量、只赋值一次的常量变量），且整体不能被当作运行时值", lineno, col)
        if isinstance(node, ast.Dict):
            raise CompileError("字典只能在编译期求值：键和值必须是编译期常量"
                               "（如字面量、只赋值一次的常量变量），且整体不能被当作运行时值", lineno, col)
        if isinstance(node, ast.Set):
            raise CompileError("不支持集合（set），可使用元组/列表/字典常量", lineno, col)
        if isinstance(node, ast.JoinedStr):
            raise CompileError("f-string 目前只支持编译期常量（其中的变量必须能在编译期确定）", lineno, col)

        if isinstance(node, ast.Attribute):
            ref = self._resolve_ref(node)
            if ref == ("machine", "Pin"):
                raise CompileError("machine.Pin 需要作为函数调用，例如 Pin(13, Pin.OUT)", lineno, col)
            lname = self._lib_var_lookup(node)
            if lname is not None:
                addr = self._lookup(lname, node)
                em.op(bc.PUSH_VAR)
                em.u16(addr)
                return
            if ref is not None and ref[0] == "__lib__":
                raise CompileError("模块 %s 没有导出常量/变量 %s" % (ref[1].split(".", 1)[0], node.attr), lineno, col)
            raise CompileError("不支持的属性访问: .%s" % node.attr, lineno, col)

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

        # 内置库函数（含字符串参数在调用点展开的显示类函数）
        lib_fn = self._resolve_lib_fn(func)
        if lib_fn is not None:
            origin = self._lib_fn_origin.get(lib_fn)
            spec = libs.get_string_macro(origin[0], origin[1]) if origin else None
            if spec is not None:
                self._emit_string_macro(node, lib_fn, spec)
                return
            self._emit_user_call(node, lib_fn)
            return

        ref = self._resolve_ref(func)
        if ref is not None:
            mod, attr = ref
            if mod == "__lib__":
                modname, fname = attr.split(".", 1)
                raise CompileError("库 %s 的 %s 不是可调用函数（请检查库文档）" % (modname, fname), lineno, col)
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
                    if type(self._const_value(a)) is int:
                        continue
                    self._expr(a)
                    em.op(bc.DROP)
                self._expr(node.args[0])
                return
            if mod == "micropython" and attr == "const":
                raise CompileError("const() 的参数必须是编译期常量", lineno, col)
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
            if name in ("len", "str", "repr", "min", "max", "chr", "ord"):
                raise CompileError("%s() 目前只支持编译期常量参数（元组/列表/字典/字符串/整数）" % name, lineno, col)
            if name == "const":
                raise CompileError("const() 需要先 `from micropython import const`，且参数必须是编译期常量", lineno, col)
            if name == "range":
                raise CompileError("range() 只能用于 for 循环：for i in range(...)", lineno, col)
            if name == "bytearray":
                raise CompileError("bytearray(n) 只能用于赋值，例如 buf = bytearray(32)", lineno, col)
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
                sv = self._const_value(node.args[0])
                if type(sv) is str:
                    # 编译期字符串：逐字节展开为 UART_WRITE
                    self._expr(func.value)
                    em.op(bc.DROP)
                    for b in sv.encode("utf-8"):
                        em.push_imm(b)
                        em.op(bc.UART_WRITE)
                        em.op(bc.DROP)
                    em.push_imm(0)
                    return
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
            raise CompileError("不支持的方法调用: .%s()（元组/列表/字典为编译期常量，不支持修改方法）" % method, lineno, col)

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
        buf: List[str] = []

        def flush() -> None:
            if buf:
                em.print_str("".join(buf))
                buf.clear()

        for i, arg in enumerate(node.args):
            if i and sep:
                buf.append(sep)
            cv = self._const_value(arg)
            if cv is not _NOT_CONST:
                # 与 Python print 一致：字符串原样输出，其他常量用 str() 文本
                if type(cv) is int:
                    cv = self._check_int16(cv, arg)
                buf.append(str(cv))
                continue
            flush()
            self._expr(arg)
            em.op(bc.PRINT_INT)
        buf.append(end)
        flush()
        em.push_imm(0)

    def _emit_user_call(self, node: ast.Call, name: str) -> None:
        em = self.em
        fn = self.functions[name]
        disp = self._display_names.get(name, name)
        if len(node.args) != len(fn.params):
            raise CompileError("函数 %s 需要 %d 个参数，实际传入 %d 个"
                               % (disp, len(fn.params), len(node.args)),
                               getattr(node, "lineno", None), getattr(node, "col_offset", None))
        for a in node.args:
            self._expr(a)
        self.call_graph.setdefault(self.current_fn_name, set()).add(name)
        em.call(fn.label)

    def _emit_string_macro(self, node: ast.Call, target: str, spec: Dict[str, Any]) -> None:
        """把 text(x, y, "常量字符串") 在调用点按字符展开为多次显示函数调用。"""
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        fixed: Tuple[int, ...] = spec["fixed"]
        s_idx: int = spec["s"]
        advance: int = spec["advance"]
        adv_arg: int = spec["advance_arg"]
        if len(node.args) != len(fixed) + 1:
            raise CompileError("该显示函数需要 %d 个位置参数" % (len(fixed) + 1), lineno, col)
        sv = self._const_value(node.args[s_idx])
        if type(sv) is not str:
            raise CompileError("文本参数必须是字符串常量（py51 的字符串只支持编译期常量）", lineno, col)
        if target not in self.functions:
            raise CompileError("内部错误：库函数 %s 不存在" % target, lineno, col)
        target_ctx = self.functions[target]
        # 固定参数只求值一次，存入隐藏槽（常量则直接使用）
        fixed_vals: List[Tuple[bool, Any]] = []
        for pos in fixed:
            v = self._const_value(node.args[pos])
            if type(v) is int:
                fixed_vals.append((True, self._check_int16(v, node.args[pos])))
            elif v is _NOT_CONST:
                self._expr(node.args[pos])
                slot = self._hidden_slot()
                em.op(bc.POP_VAR)
                em.u16(slot)
                fixed_vals.append((False, slot))
            else:
                raise CompileError("显示坐标必须是整数或编译期常量", lineno, col)
        self.call_graph.setdefault(self.current_fn_name, set()).add(target)
        for i, ch in enumerate(sv):
            code = ord(ch)
            if code > 255:
                raise CompileError("显示文本只支持 ASCII / 单字节字符: %r" % ch, lineno, col)
            for k, pos in enumerate(fixed):
                is_const, val = fixed_vals[k]
                offset = advance * i if k == adv_arg else 0
                if is_const:
                    em.push_imm(self._check_int16(val + offset, node))
                else:
                    em.op(bc.PUSH_VAR)
                    em.u16(val)
                    if offset:
                        em.push_imm(offset)
                        em.op(bc.ADD)
            em.push_imm(code)
            em.call(target_ctx.label)
            em.op(bc.DROP)
        em.push_imm(0)

    def _check_import_target(self, name: str, node: ast.AST) -> None:
        if name in self._lib_modules or name in self._lib_fn_aliases or name in self._lib_var_aliases:
            raise CompileError("不能给导入的库名或库符号赋值: %s" % name,
                               getattr(node, "lineno", None), getattr(node, "col_offset", None))

    def _emit_bytearray_load(self, sub: ast.Subscript) -> None:
        em = self.em
        addr = self._lookup(sub.value.id, sub.value)
        em.op(bc.PUSH_VAR)
        em.u16(addr)
        self._expr(sub.slice)
        em.op(bc.LOAD8)

    def _emit_bytearray_store(self, sub: ast.Subscript, value_node: ast.AST) -> None:
        em = self.em
        addr = self._lookup(sub.value.id, sub.value)
        em.op(bc.PUSH_VAR)
        em.u16(addr)
        self._expr(sub.slice)
        self._expr(value_node)
        em.op(bc.STORE8)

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
            if id(node) in self._const_stmts:
                return  # 已在编译期完成常量绑定
            if len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List)):
                self._assign_unpack(node.targets[0], node.value, node)
                return
            if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                tname = node.targets[0].id
                self._check_import_target(tname, node)
                blen = self._bytearray_ctor_len(node.value)
                if blen is not None:
                    base = self._alloc_bytes(blen, node)
                    self._mark_bytearray(tname, blen)
                    addr = self._alloc(self._scope_for(tname), tname)
                    em.push_imm(base)
                    em.op(bc.POP_VAR)
                    em.u16(addr)
                    return
            if len(node.targets) == 1 and isinstance(node.targets[0], ast.Subscript):
                sub = node.targets[0]
                if isinstance(sub.value, ast.Name) and self._is_bytearray(sub.value.id):
                    if isinstance(sub.slice, ast.Slice):
                        raise CompileError("bytearray 暂不支持切片赋值", lineno, col)
                    self._emit_bytearray_store(sub, node.value)
                    return
                raise CompileError("不支持修改下标或属性（元组/列表/字典是编译期常量，不能修改；"
                                   "只有 bytearray 支持运行时下标赋值）", lineno, col)
            if len(node.targets) != 1 and not all(isinstance(t, ast.Name) for t in node.targets):
                raise CompileError("链式赋值只支持多个变量名", lineno, col)
            for t in node.targets:
                if isinstance(t, (ast.Subscript, ast.Attribute)):
                    raise CompileError("不支持修改下标或属性（元组/列表/字典是编译期常量，不能修改；"
                                       "只有 bytearray 支持运行时下标赋值）", lineno, col)
                if not isinstance(t, ast.Name):
                    raise CompileError("只支持给变量赋值（不支持解包赋值混用链式赋值）", lineno, col)
                self._check_import_target(t.id, node)
            self._expr(node.value)
            targets = node.targets
            for i, t in enumerate(targets):
                if i < len(targets) - 1:
                    em.op(bc.DUP)
                addr = self._alloc(self._scope_for(t.id), t.id)
                em.op(bc.POP_VAR)
                em.u16(addr)
            return

        if isinstance(node, ast.AnnAssign):
            if id(node) in self._const_stmts:
                return
            if node.value is None:
                return
            if not isinstance(node.target, ast.Name):
                raise CompileError("不支持的赋值目标", lineno, col)
            self._check_import_target(node.target.id, node)
            blen = self._bytearray_ctor_len(node.value)
            if blen is not None:
                base = self._alloc_bytes(blen, node)
                self._mark_bytearray(node.target.id, blen)
                addr = self._alloc(self._scope_for(node.target.id), node.target.id)
                em.push_imm(base)
                em.op(bc.POP_VAR)
                em.u16(addr)
                return
            self._expr(node.value)
            addr = self._alloc(self._scope_for(node.target.id), node.target.id)
            em.op(bc.POP_VAR)
            em.u16(addr)
            return

        if isinstance(node, ast.AugAssign):
            if isinstance(node.target, ast.Subscript):
                sub = node.target
                if isinstance(sub.value, ast.Name) and self._is_bytearray(sub.value.id):
                    if isinstance(sub.slice, ast.Slice):
                        raise CompileError("bytearray 暂不支持切片赋值", lineno, col)
                    if isinstance(node.op, ast.Div):
                        raise CompileError("不支持真除法 `/=`，请使用 `//=`", lineno, col)
                    code = _BINOP.get(type(node.op))
                    if code is None:
                        raise CompileError("不支持的增量运算符", lineno, col)
                    self._emit_bytearray_load(sub)
                    self._expr(node.value)
                    em.op(code)
                    slot = self._hidden_slot()
                    em.op(bc.POP_VAR)
                    em.u16(slot)
                    # 重新压入地址与下标，再写入新值
                    addr = self._lookup(sub.value.id, sub.value)
                    em.op(bc.PUSH_VAR)
                    em.u16(addr)
                    self._expr(sub.slice)
                    em.op(bc.PUSH_VAR)
                    em.u16(slot)
                    em.op(bc.STORE8)
                    return
                raise CompileError("只支持对变量或 bytearray 元素做增量赋值", lineno, col)
            if not isinstance(node.target, ast.Name):
                raise CompileError("只支持对变量做增量赋值", lineno, col)
            self._check_import_target(node.target.id, node)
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
            tv = self._const_value(node.test)
            if tv is not _NOT_CONST:
                branch = node.body if _truthy(tv) else node.orelse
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
            tv = self._const_value(node.test)
            if tv is _NOT_CONST:
                self._expr(node.test)
                em.jump(bc.JZ, end_label)
            elif not _truthy(tv):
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

    # ------------------------------------------------------------------
    # 解包赋值
    # ------------------------------------------------------------------
    def _unpack_const(self, value: Any, target: ast.AST, node: ast.AST) -> List[Tuple[str, Any]]:
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        if isinstance(target, ast.Name):
            return [(target.id, value)]
        if isinstance(target, (ast.Tuple, ast.List)):
            if isinstance(value, str):
                seq = list(value)
            elif isinstance(value, (tuple, list)):
                seq = list(value)
            elif isinstance(value, dict):
                seq = list(value.keys())
            else:
                raise CompileError("无法解包 %s 类型：需要长度匹配的元组/列表/字符串/字典常量" % type(value).__name__, lineno, col)
            if len(seq) != len(target.elts):
                raise CompileError("解包数量不匹配：目标 %d 个，右侧 %d 个" % (len(target.elts), len(seq)), lineno, col)
            out: List[Tuple[str, Any]] = []
            for v, t in zip(seq, target.elts):
                if isinstance(t, ast.Starred):
                    raise CompileError("不支持星号解包", lineno, col)
                out.extend(self._unpack_const(v, t, node))
            return out
        raise CompileError("不支持的解包目标", lineno, col)

    def _match_unpack_nodes(self, target: ast.AST, value_node: ast.AST, node: ast.AST) -> List[Tuple[ast.Name, ast.AST]]:
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        if isinstance(target, ast.Name):
            if isinstance(value_node, (ast.Tuple, ast.List)):
                raise CompileError("不能把元组/列表赋给单个变量（元组/列表元素需为编译期常量）", lineno, col)
            return [(target, value_node)]
        if isinstance(target, (ast.Tuple, ast.List)):
            if any(isinstance(e, ast.Starred) for e in target.elts):
                raise CompileError("不支持星号解包", lineno, col)
            if not isinstance(value_node, (ast.Tuple, ast.List)):
                raise CompileError("解包赋值右侧必须是元组/列表字面量，或编译期常量元组/列表/字符串", lineno, col)
            if any(isinstance(e, ast.Starred) for e in value_node.elts):
                raise CompileError("不支持星号解包", lineno, col)
            if len(target.elts) != len(value_node.elts):
                raise CompileError("解包数量不匹配：目标 %d 个，右侧 %d 个" % (len(target.elts), len(value_node.elts)), lineno, col)
            out: List[Tuple[ast.Name, ast.AST]] = []
            for t, v in zip(target.elts, value_node.elts):
                out.extend(self._match_unpack_nodes(t, v, node))
            return out
        raise CompileError("不支持的解包目标", lineno, col)

    def _assign_unpack(self, target: ast.AST, value_node: ast.AST, node: ast.AST) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        v = self._const_value(value_node)
        if v is not _NOT_CONST:
            pairs = self._unpack_const(v, target, node)
            for nm, val in pairs:
                if type(val) is not int:
                    raise CompileError("解包出的值 %r 不是 16 位整数，无法赋给运行时变量；请改用只赋值一次的常量变量" % (val,), lineno, col)
                addr = self._alloc(self._scope_for(nm), nm)
                em.push_imm(val)
                em.op(bc.POP_VAR)
                em.u16(addr)
            return
        if not isinstance(value_node, (ast.Tuple, ast.List)):
            raise CompileError("解包赋值右侧必须是元组/列表字面量，或编译期常量元组/列表/字符串", lineno, col)
        pairs = self._match_unpack_nodes(target, value_node, node)
        # 先把右侧所有值求到临时槽，再统一赋给左侧（支持 a, b = b, a 交换）
        temps: List[Tuple[ast.Name, int]] = []
        for tgt, expr in pairs:
            self._expr(expr)
            slot = self._hidden_slot()
            em.op(bc.POP_VAR)
            em.u16(slot)
            temps.append((tgt, slot))
        for tgt, slot in temps:
            addr = self._alloc(self._scope_for(tgt.id), tgt.id)
            em.op(bc.PUSH_VAR)
            em.u16(slot)
            em.op(bc.POP_VAR)
            em.u16(addr)

    # ------------------------------------------------------------------
    # 循环
    # ------------------------------------------------------------------
    def _loop_var_is_pure(self, node: ast.For, name: str) -> bool:
        return name in self._pure_loop_vars.get(id(node), set())

    def _emit_unrolled_for(self, node: ast.For, items: List[Any]) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        target = node.target
        end_label = em.new_label("forend")

        if isinstance(target, ast.Name) and self._loop_var_is_pure(node, target.id):
            # 纯循环变量：每次迭代直接作为编译期常量绑定，不占 XRAM
            name = target.id
            sentinel = object()
            old = self.const_locals.get(name, sentinel)
            for idx, value in enumerate(items):
                cont_label = end_label if idx == len(items) - 1 else em.new_label("fornext")
                self.const_locals[name] = value
                self.loop_stack.append((end_label, cont_label))
                for s in node.body:
                    self._stmt(s)
                self.loop_stack.pop()
                if idx < len(items) - 1:
                    em.label(cont_label)
            if old is sentinel:
                self.const_locals.pop(name, None)
            else:
                self.const_locals[name] = old
            em.label(end_label)
            return

        if isinstance(target, ast.Name):
            addr = self._alloc(self._scope_for(target.id), target.id)
            body_assigns = _count_assignments(node.body).get(target.id, 0) > 0
            sentinel = object()
            old = self.const_locals.get(target.id, sentinel)
            for idx, value in enumerate(items):
                if type(value) is not int:
                    raise CompileError("for 循环变量 %s 是运行时变量，只能遍历整数序列（当前元素为 %r）"
                                       % (target.id, value), lineno, col)
                em.push_imm(value)
                em.op(bc.POP_VAR)
                em.u16(addr)
                # 循环体不修改循环变量时，本次迭代内把它当作编译期常量，便于折叠 T[i] 等表达式
                if not body_assigns:
                    self.const_locals[target.id] = value
                cont_label = end_label if idx == len(items) - 1 else em.new_label("fornext")
                self.loop_stack.append((end_label, cont_label))
                for s in node.body:
                    self._stmt(s)
                self.loop_stack.pop()
                if not body_assigns:
                    if old is sentinel:
                        self.const_locals.pop(target.id, None)
                    else:
                        self.const_locals[target.id] = old
                if idx < len(items) - 1:
                    em.label(cont_label)
            em.label(end_label)
            return

        if isinstance(target, (ast.Tuple, ast.List)):
            names = _pattern_names(target)
            if names is None:
                raise CompileError("for 循环的解包目标只支持变量名", lineno, col)
            for nm in names:
                self._alloc(self._scope_for(nm), nm)
            body_counts = _count_assignments(node.body)
            body_assigns = any(body_counts.get(nm, 0) > 0 for nm in names)
            sentinel = object()
            old_vals: Dict[str, Any] = {}
            for idx, value in enumerate(items):
                pairs = self._unpack_const(value, target, node)
                for nm, val in pairs:
                    if type(val) is not int:
                        raise CompileError("for 循环解包出的值 %r 不是整数，无法赋给运行时变量" % (val,), lineno, col)
                    addr = self._alloc(self._scope_for(nm), nm)
                    em.push_imm(val)
                    em.op(bc.POP_VAR)
                    em.u16(addr)
                if not body_assigns:
                    for nm, val in pairs:
                        if nm not in old_vals:
                            old_vals[nm] = self.const_locals.get(nm, sentinel)
                        self.const_locals[nm] = val
                cont_label = end_label if idx == len(items) - 1 else em.new_label("fornext")
                self.loop_stack.append((end_label, cont_label))
                for s in node.body:
                    self._stmt(s)
                self.loop_stack.pop()
                if not body_assigns:
                    for nm in old_vals:
                        if old_vals[nm] is sentinel:
                            self.const_locals.pop(nm, None)
                        else:
                            self.const_locals[nm] = old_vals[nm]
                if idx < len(items) - 1:
                    em.label(cont_label)
            em.label(end_label)
            return

        raise CompileError("for 循环变量必须是名称或变量名元组", lineno, col)

    def _emit_runtime_range_for(self, node: ast.For, it: ast.Call) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        if not isinstance(node.target, ast.Name):
            raise CompileError("运行时 range 循环的循环变量必须是单个名称（常量序列支持解包）", lineno, col)
        args = it.args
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

    def _for(self, node: ast.For) -> None:
        em = self.em
        lineno = getattr(node, "lineno", None)
        col = getattr(node, "col_offset", None)
        if node.orelse:
            raise CompileError("不支持 for ... else", lineno, col)
        if isinstance(node.target, ast.Starred):
            raise CompileError("不支持星号解包", lineno, col)
        it = node.iter

        # range(...)
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range":
            args = it.args
            if it.keywords or not 1 <= len(args) <= 3:
                raise CompileError("range() 需要 1~3 个位置参数", lineno, col)
            vals = [self._const_value(a) for a in args]
            if all(type(v) is int for v in vals):
                step_v = vals[2] if len(vals) == 3 else 1
                if step_v == 0:
                    raise CompileError("range() 的步长不能为 0", lineno, col)
                if isinstance(node.target, ast.Name):
                    try:
                        items = list(range(*vals))
                    except (ValueError, OverflowError):
                        items = None
                    if items is not None and len(items) <= _UNROLL_RANGE_MAX:
                        self._emit_unrolled_for(node, items)
                        return
            self._emit_runtime_range_for(node, it)
            return

        # 编译期常量序列
        seq = self._const_value(it)
        if seq is not _NOT_CONST:
            if isinstance(seq, str):
                items = list(seq)
            elif isinstance(seq, (tuple, list)):
                items = list(seq)
            elif isinstance(seq, dict):
                items = list(seq.keys())
            else:
                raise CompileError("for 只能遍历 range(...) 或编译期常量序列（元组/列表/字符串/字典），"
                                   "当前是 %s" % type(seq).__name__, lineno, col)
            if len(items) > _UNROLL_SEQ_MAX:
                raise CompileError("for 遍历的常量序列过长（%d 项，上限 %d 项）；请改用 range() 循环"
                                   % (len(items), _UNROLL_SEQ_MAX), lineno, col)
            self._emit_unrolled_for(node, items)
            return

        raise CompileError("for 循环只支持 range(...) 或编译期常量序列（元组/列表/字符串/字典）；"
                           "被遍历对象必须是编译期可确定的常量", lineno, col)

    def _import(self, node: ast.AST) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                if mod not in ("time", "machine", "micropython"):
                    names = libs.library_names()
                    raise CompileError("不支持的模块: %s（支持 time / machine / micropython 以及 %d 个内置库：%s）"
                                       % (mod, len(names), ", ".join(names)),
                                       getattr(node, "lineno", None))
                self.imports[alias.asname or mod] = (mod, None)
            return
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level:
                raise CompileError("不支持相对导入", getattr(node, "lineno", None))
            if mod not in ("time", "machine", "micropython"):
                names = libs.library_names()
                raise CompileError("不支持的模块: %s（支持 time / machine / micropython 以及 %d 个内置库：%s）"
                                   % (mod, len(names), ", ".join(names)),
                                   getattr(node, "lineno", None))
            for alias in node.names:
                name = alias.name
                if mod == "time" and name not in ("sleep_ms", "sleep_us"):
                    raise CompileError("time 模块仅支持 sleep_ms / sleep_us", getattr(node, "lineno", None))
                if mod == "machine" and name not in ("Pin", "UART"):
                    raise CompileError("machine 模块仅支持 Pin / UART", getattr(node, "lineno", None))
                if mod == "micropython" and name != "const":
                    raise CompileError("micropython 模块仅支持 const", getattr(node, "lineno", None))
                self.imports[alias.asname or name] = (mod, name)
            return

    # ------------------------------------------------------------------
    # 常量传播与常量绑定预扫描
    # ------------------------------------------------------------------
    def _try_const_bind(self, stmt: ast.AST, counts: Dict[str, int], loaded_before: Set[str],
                        env: Dict[str, Any], forbidden: Set[str], params: Set[str],
                        gdecls: Set[str]) -> bool:
        if id(stmt) in self._const_stmts:
            return True
        if isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1:
                return False
            target = stmt.targets[0]
            value_node = stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            if stmt.value is None:
                return False
            target = stmt.target
            value_node = stmt.value
        else:
            return False
        names = _pattern_names(target)
        if not names:
            return False
        for nm in names:
            if counts.get(nm, 0) != 1:
                return False
            if nm in forbidden or nm in params or nm in gdecls:
                return False
            if nm in loaded_before or nm in env:
                return False
            if nm in self.functions or nm in self.imports:
                return False
        if isinstance(target, ast.Name):
            v = self._const_value(value_node)
            if v is _NOT_CONST:
                return False
            env[target.id] = v
            self._const_stmts.add(id(stmt))
            return True
        # 元组/列表解包常量绑定
        v = self._const_value(value_node)
        if v is _NOT_CONST:
            return False
        pairs = self._unpack_const(v, target, stmt)
        for nm, val in pairs:
            env[nm] = val
        self._const_stmts.add(id(stmt))
        return True

    def _name_loaded_outside(self, scope_stmts: List[ast.stmt], loop_node: ast.For, name: str) -> bool:
        found = False

        def walk(n: ast.AST) -> None:
            nonlocal found
            if found:
                return
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return
            if n is loop_node:
                walk(n.iter)
                return
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == name:
                found = True
                return
            for c in ast.iter_child_nodes(n):
                walk(c)

        for s in scope_stmts:
            walk(s)
        return found

    def _collect_pure_loop_vars(self, scope_stmts: List[ast.stmt], counts: Dict[str, int],
                                forbidden: Set[str], params: Set[str], gdecls: Set[str],
                                fn_loaded_all: Optional[Set[str]] = None) -> None:
        for node in _iter_scope_nodes(scope_stmts):
            if not isinstance(node, ast.For) or not isinstance(node.target, ast.Name):
                continue
            name = node.target.id
            if counts.get(name, 0) != 1:
                continue
            if name in forbidden or name in params or name in gdecls:
                continue
            if fn_loaded_all is not None and name in fn_loaded_all:
                continue
            if not self._name_loaded_outside(scope_stmts, node, name):
                self._pure_loop_vars[id(node)] = {name}

    # ------------------------------------------------------------------
    # 内置库内联
    # ------------------------------------------------------------------
    def _get_lib_exports(self, mod: str) -> Dict[str, Tuple[str, str]]:
        return self._ensure_library(mod)["exports"]

    def _ensure_library(self, mod: str, node: Optional[ast.AST] = None) -> Dict[str, Any]:
        if mod in self._lib_loaded:
            return self._lib_loaded[mod]
        lineno = getattr(node, "lineno", None)
        if mod in self._lib_loading:
            raise CompileError("内置库之间存在循环导入: %s" % mod, lineno)
        self._lib_loading.add(mod)
        try:
            source = libs.get_source(mod)
        except FileNotFoundError:
            self._lib_loading.discard(mod)
            names = libs.library_names()
            raise CompileError("不支持的模块: %s（不在内置库中；可用库 %d 个：%s）"
                               % (mod, len(names), ", ".join(names)), lineno)
        try:
            info = libs.transform_library(mod, source, self._get_lib_exports)
        except (SyntaxError, ValueError) as exc:
            self._lib_loading.discard(mod)
            raise CompileError("加载内置库 %s 失败: %s" % (mod, exc), lineno) from exc
        self._lib_loading.discard(mod)
        self._lib_loaded[mod] = info
        self._lib_load_order.append(mod)
        return info

    def _preprocess_libraries(self, tree: ast.Module) -> ast.Module:
        new_body: List[ast.stmt] = []
        lib_fns: List[ast.stmt] = []
        emitted: Set[str] = set()

        def emit_pending() -> None:
            for m in self._lib_load_order:
                if m in emitted:
                    continue
                emitted.add(m)
                info = self._lib_loaded[m]
                for alias, pair in info["builtin_imports"].items():
                    self.imports[alias] = pair
                for alias, dep in info["lib_module_imports"].items():
                    self._lib_modules[alias] = dep
                for orig in info["fn_names"]:
                    mname = libs.fn_name(m, orig)
                    self._display_names[mname] = "%s.%s" % (m, orig)
                    self._lib_fn_origin[mname] = (m, orig)
                for orig in info["var_names"]:
                    self._display_names[libs.var_name(m, orig)] = "%s.%s" % (m, orig)
                new_body.extend(info["top_stmts"])
                lib_fns.extend(info["fn_stmts"])

        def register_alias(local: str, pair: Tuple[str, str], node: ast.AST) -> None:
            kind, mangled = pair
            if kind == "fn":
                self._lib_fn_aliases[local] = mangled
            else:
                self._lib_var_aliases[local] = mangled

        for node in tree.body:
            if isinstance(node, ast.Import):
                keep = []
                for alias in node.names:
                    mod = alias.name
                    if mod not in libs.BUILTIN_MODULES and libs.is_library(mod):
                        self._ensure_library(mod, node)
                        emit_pending()
                        self._lib_modules[alias.asname or mod] = mod
                    else:
                        keep.append(alias)
                if keep:
                    node.names = keep
                    new_body.append(node)
                continue
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if not node.level and mod not in libs.BUILTIN_MODULES and libs.is_library(mod):
                    info = self._ensure_library(mod, node)
                    emit_pending()
                    for alias in node.names:
                        if alias.name == "*":
                            for nm, pair in info["exports"].items():
                                if not nm.startswith("_"):
                                    register_alias(nm, pair, node)
                        else:
                            pair = info["exports"].get(alias.name)
                            if pair is None:
                                avail = ", ".join(sorted(k for k in info["exports"] if not k.startswith("_")))
                                raise CompileError("库 %s 没有导出 %s（可用：%s）" % (mod, alias.name, avail),
                                                   getattr(node, "lineno", None))
                            register_alias(alias.asname or alias.name, pair, node)
                    continue
                new_body.append(node)
                continue
            new_body.append(node)
        tree.body = new_body + lib_fns
        return tree

    # ------------------------------------------------------------------
    # 顶层编译入口
    # ------------------------------------------------------------------
    def compile(self, source: str) -> CompiledProgram:
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            raise CompileError("语法错误: %s" % (exc.msg or "invalid syntax"), exc.lineno, exc.offset) from exc

        tree = self._preprocess_libraries(tree)

        # 0) 收集函数定义并校验；预先登记模块顶层 import（供 const()/常量求值使用）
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
                self._fn_nodes[node.name] = node
            elif isinstance(node, ast.AsyncFunctionDef):
                raise CompileError("不支持 async 函数", node.lineno)
            elif isinstance(node, ast.ClassDef):
                raise CompileError("不支持 class（8051 资源受限，请使用函数 + 全局变量）", node.lineno)
        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self._import(node)

        # 1) 赋值次数统计（模块与各函数）
        self._module_assign_counts = _count_assignments(tree.body)
        self._module_names_all = set(self._module_assign_counts)
        self._fn_assign_counts = {}
        self._global_mutated = set()
        fn_loaded_all: Set[str] = set()
        fn_global_decls: Dict[str, Set[str]] = {}
        for name in self.function_order:
            fnode = self._fn_nodes[name]
            counts = _count_assignments(fnode.body)
            self._fn_assign_counts[name] = counts
            gd: Set[str] = set()
            for s in fnode.body:
                self._collect_global_decls(s, gd)
            fn_global_decls[name] = gd
            for nm in gd:
                if counts.get(nm, 0) > 0:
                    self._global_mutated.add(nm)
            for s in fnode.body:
                fn_loaded_all |= _loaded_names(s)
        self._fn_global_decls = fn_global_decls

        # 2) 模块级常量传播：只赋值一次且右侧为编译期常量的顶层语句不占 XRAM
        self.const_globals = {}
        self.const_locals = {}
        self._const_stmts = set()
        loaded_before: Set[str] = set()
        forbidden_mod = (set(self.function_order) | self._global_mutated | set(self.imports)
                         | set(self._lib_modules) | set(self._lib_fn_aliases) | set(self._lib_var_aliases))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                                 ast.Import, ast.ImportFrom)):
                continue
            self._try_const_bind(node, self._module_assign_counts, loaded_before,
                                 self.const_globals, forbidden_mod, set(), set())
            loaded_before |= _loaded_names(node)

        # 3) 识别“纯循环变量”（仅作为 for 目标、循环外不读取）——可绑定为编译期常量，不占 XRAM
        self._pure_loop_vars = {}
        self._collect_pure_loop_vars(tree.body, self._module_assign_counts,
                                     forbidden_mod, set(), set(), fn_loaded_all)
        for name in self.function_order:
            fnode = self._fn_nodes[name]
            self._collect_pure_loop_vars(
                fnode.body, self._fn_assign_counts[name],
                self._module_names_all | set(self.function_order) | set(self.imports),
                set(self.functions[name].params), fn_global_decls[name])

        # 4) 模块级全局变量分配（跳过编译期常量）
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                continue
            self._collect_targets(node, self.globals, top=True, skip=set(self.const_globals))

        # 5) 各函数：常量局部变量传播 + 局部变量/形参分配
        for name in self.function_order:
            ctx = self.functions[name]
            fnode = self._fn_nodes[name]
            ctx.global_decls = set(fn_global_decls[name])
            for p in ctx.params:
                if p in ctx.global_decls:
                    raise CompileError("函数 %s 的形参 %s 不能同时声明为 global" % (name, p), fnode.lineno)
            ctx.const_locals = {}
            self.fn = ctx
            self.const_locals = ctx.const_locals
            loaded_before = set()
            forbidden_fn = (self._module_names_all | set(self.function_order)
                            | set(self.imports) | self._global_mutated
                            | set(self._lib_modules) | set(self._lib_fn_aliases) | set(self._lib_var_aliases))
            for s in fnode.body:
                self._try_const_bind(s, self._fn_assign_counts[name], loaded_before,
                                     ctx.const_locals, forbidden_fn,
                                     set(ctx.params), ctx.global_decls)
                loaded_before |= _loaded_names(s)
            self.fn = None
            self.const_locals = {}

            for p in ctx.params:
                self._alloc(ctx.locals, p)
            for nm in self._assigned_names(fnode):
                if nm in ctx.global_decls:
                    if nm not in self.globals and nm not in self.const_globals:
                        raise CompileError("函数 %s 中 global %s 未在模块顶层赋值定义" % (name, nm), fnode.lineno)
                    continue
                if nm in ctx.const_locals:
                    continue
                if nm in self.globals or nm in self.const_globals or nm in self._module_names_all:
                    raise CompileError("函数 %s 内修改了全局变量 %s：请先写 `global %s`，或改用其他变量名"
                                       % (name, nm, nm), fnode.lineno)
                self._alloc(ctx.locals, nm)

        # 6) 编译主程序（入口偏移 0）
        self.fn = None
        self.const_locals = {}
        self.current_fn_name = "<module>"
        entry = len(self.em.buf)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                continue
            if id(node) in self._const_stmts:
                continue
            self._stmt(node)
        self.em.op(bc.HALT)

        # 7) 编译运行时可达的函数：所有调用都在编译期折叠的纯函数不再生成字节码
        fn_entries: Dict[str, int] = {}
        pending: List[str] = []
        seen: Set[str] = set()
        for callee in sorted(self.call_graph.get("<module>", ())):
            if callee not in seen:
                seen.add(callee)
                pending.append(callee)
        compiled_fns: Set[str] = set()
        while pending:
            name = pending.pop(0)
            ctx = self.functions[name]
            fnode = self._fn_nodes[name]
            self.fn = ctx
            self.const_locals = ctx.const_locals
            self.current_fn_name = name
            self.em.label(ctx.label)
            fn_entries[name] = len(self.em.buf)
            # 序言：逆序弹出实参到形参槽
            for p in reversed(ctx.params):
                self.em.op(bc.POP_VAR)
                self.em.u16(ctx.locals[p])
            for s in fnode.body:
                if id(s) in self._const_stmts:
                    continue
                self._stmt(s)
            # 隐式 return 0
            self.em.push_imm(0)
            self.em.op(bc.RET)
            compiled_fns.add(name)
            for callee in sorted(self.call_graph.get(name, ())):
                if callee not in seen:
                    seen.add(callee)
                    pending.append(callee)
        self.fn = None
        self.const_locals = {}
        self.current_fn_name = "<module>"

        # 未生成字节码的函数也补上静态调用边，确保其中的递归仍能被检出
        for name in self.function_order:
            if name in compiled_fns:
                continue
            for node in ast.walk(self._fn_nodes[name]):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in self.functions):
                    self.call_graph.setdefault(name, set()).add(node.func.id)

        # 8) 递归检测
        self._check_recursion()

        self.em.resolve()

        # 9) 窥孔优化（消去无用压栈/弹栈、常量运算折叠等）
        code, relocs, remap = _peephole(self.em.buf)
        entry = remap.get(entry, entry)
        fn_entries = {k: remap.get(v, v) for k, v in fn_entries.items()}
        labels = {k: remap.get(v, v) for k, v in self.em.labels.items()}

        return CompiledProgram(
            bytecode=code,
            relocs=relocs,
            entry=entry,
            functions={self._display_names.get(k, k): v for k, v in fn_entries.items()},
            globals={self._display_names.get(k, k): v for k, v in self.globals.items() if not k.startswith("##")},
            xram_used=self.xram_top,
            xram_limit=self.xram_limit,
            labels=labels,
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
        counts = self._fn_assign_counts.get(fn.name) or _count_assignments(fn.body)
        return [k for k in counts.keys() if not k.startswith("##")]

    def _check_recursion(self) -> None:
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {name: WHITE for name in self.functions}

        def dfs(name: str, stack: List[str]) -> None:
            color[name] = GRAY
            for callee in self.call_graph.get(name, ()):  # type: ignore[arg-type]
                if color.get(callee) == GRAY:
                    cycle = " -> ".join(self._display_names.get(n, n) for n in stack + [name, callee])
                    raise CompileError("不支持递归调用: %s（8051 硬件栈很小，请改用循环）" % cycle)
                if color.get(callee) == WHITE:
                    dfs(callee, stack + [name])
            color[name] = BLACK

        for name in self.functions:
            if color[name] == WHITE:
                dfs(name, [])


class _ConstFnInterp:
    """编译期常量解释器：仅用于把“参数全为常量、无副作用”的函数调用提前算好。"""

    def __init__(self, comp: Compiler, fnode: ast.FunctionDef, env: Dict[str, Any],
                 gdecls: Set[str], local_names: Set[str]):
        self.c = comp
        self.fnode = fnode
        self.env = env
        self.gdecls = gdecls
        self.local_names = local_names

    def _step(self) -> None:
        b = self.c._const_budget
        if b is None or b[0] <= 0:
            raise _ConstBail()
        b[0] -= 1

    def run(self) -> Any:
        sig = self._exec_block(self.fnode.body)
        if sig is None:
            return 0
        if sig[0] == "return":
            return sig[1]
        raise _ConstBail()

    def _exec_block(self, stmts: List[ast.stmt]) -> Optional[Tuple[str, Any]]:
        for s in stmts:
            sig = self._exec_stmt(s)
            if sig is not None:
                return sig
        return None

    def _exec_stmt(self, s: ast.AST) -> Optional[Tuple[str, Any]]:
        self._step()
        if isinstance(s, ast.Expr):
            self._eval(s.value)
            return None
        if isinstance(s, ast.Pass):
            return None
        if isinstance(s, ast.Assign):
            v = self._eval(s.value)
            for t in s.targets:
                self._assign(t, v, s)
            return None
        if isinstance(s, ast.AnnAssign):
            if s.value is None:
                return None
            self._assign(s.target, self._eval(s.value), s)
            return None
        if isinstance(s, ast.AugAssign):
            if not isinstance(s.target, ast.Name):
                raise _ConstBail()
            if isinstance(s.op, (ast.Div, ast.Pow, ast.MatMult)):
                raise _ConstBail()
            a = self._load(s.target.id, s)
            b = self._eval(s.value)
            self._store(s.target.id, self.c._const_binop(s.op, a, b, s), s)
            return None
        if isinstance(s, ast.If):
            test = self._eval(s.test)
            branch = s.body if _truthy(test) else s.orelse
            return self._exec_block(branch)
        if isinstance(s, ast.While):
            while _truthy(self._eval(s.test)):
                self._step()
                sig = self._exec_block(s.body)
                if sig is not None:
                    if sig[0] == "break":
                        break
                    if sig[0] == "continue":
                        continue
                    return sig
            return None
        if isinstance(s, ast.For):
            if s.orelse:
                raise _ConstBail()
            for item in self._iter_values(s.iter):
                self._step()
                self._assign(s.target, item, s)
                sig = self._exec_block(s.body)
                if sig is not None:
                    if sig[0] == "break":
                        break
                    if sig[0] == "continue":
                        continue
                    return sig
            return None
        if isinstance(s, ast.Break):
            return ("break", None)
        if isinstance(s, ast.Continue):
            return ("continue", None)
        if isinstance(s, ast.Return):
            if s.value is None:
                return ("return", 0)
            return ("return", self._eval(s.value))
        if isinstance(s, (ast.Import, ast.ImportFrom, ast.Global)):
            return None
        raise _ConstBail()

    def _iter_values(self, node: ast.AST) -> List[Any]:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                raise _ConstBail()
            vals = [self._eval(a) for a in node.args]
            if not all(type(v) is int for v in vals):
                raise _ConstBail()
            if len(vals) == 3 and vals[2] == 0:
                self.c._const_err("range() 的步长不能为 0", node)
            try:
                rng = range(*vals)
            except (ValueError, OverflowError):
                raise _ConstBail()
            if len(rng) > 100000:
                raise _ConstBail()
            return list(rng)
        v = self._eval(node)
        if isinstance(v, str):
            return list(v)
        if isinstance(v, (tuple, list)):
            return list(v)
        if isinstance(v, dict):
            return list(v.keys())
        raise _ConstBail()

    def _assign(self, target: ast.AST, value: Any, node: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self._store(target.id, value, node)
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            for nm, val in self.c._unpack_const(value, target, node):
                self._store(nm, val, node)
            return
        raise _ConstBail()

    def _store(self, name: str, value: Any, node: ast.AST) -> None:
        if name in self.gdecls or name not in self.local_names:
            raise _ConstBail()
        self.env[name] = value

    def _load(self, name: str, node: ast.AST) -> Any:
        if name in self.env:
            return self.env[name]
        if name in self.gdecls:
            if name in self.c.const_globals:
                return self.c.const_globals[name]
            raise _ConstBail()
        if name in self.local_names:
            raise _ConstBail()
        if name in self.c.const_globals:
            return self.c.const_globals[name]
        raise _ConstBail()

    def _eval(self, node: ast.AST) -> Any:
        self._step()
        c = self.c
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                return int(v)
            if isinstance(v, int):
                return c._check_int16(v, node)
            if isinstance(v, str):
                return v
            raise _ConstBail()
        if isinstance(node, ast.Name):
            return self._load(node.id, node)
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, (ast.Div, ast.Pow, ast.MatMult)):
                raise _ConstBail()
            a = self._eval(node.left)
            b = self._eval(node.right)
            return c._const_binop(node.op, a, b, node)
        if isinstance(node, ast.UnaryOp):
            a = self._eval(node.operand)
            op = node.op
            if isinstance(op, ast.Not):
                return 1 if not _truthy(a) else 0
            if type(a) is not int:
                c._const_err("常量一元运算需要整数操作数", node)
            a = c._check_int16(a, node)
            if isinstance(op, ast.USub):
                return _s16(-a)
            if isinstance(op, ast.UAdd):
                return a
            if isinstance(op, ast.Invert):
                return _s16(~a)
            raise _ConstBail()
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                last: Any = 1
                for vn in node.values:
                    last = self._eval(vn)
                    if not _truthy(last):
                        return last
                return last
            last = 0
            for vn in node.values:
                last = self._eval(vn)
                if _truthy(last):
                    return last
            return last
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                raise _ConstBail()
            op = node.ops[0]
            if isinstance(op, (ast.Is, ast.IsNot)):
                raise _ConstBail()
            a = self._eval(node.left)
            b = self._eval(node.comparators[0])
            return c._const_compare(op, a, b, node)
        if isinstance(node, ast.IfExp):
            return self._eval(node.body if _truthy(self._eval(node.test)) else node.orelse)
        if isinstance(node, ast.Tuple):
            vals = []
            for e in node.elts:
                if isinstance(e, ast.Starred):
                    raise _ConstBail()
                v = self._eval(e)
                vals.append(c._check_int16(v, node) if type(v) is int else v)
            return tuple(vals)
        if isinstance(node, ast.List):
            vals = []
            for e in node.elts:
                if isinstance(e, ast.Starred):
                    raise _ConstBail()
                v = self._eval(e)
                vals.append(c._check_int16(v, node) if type(v) is int else v)
            return vals
        if isinstance(node, ast.Dict):
            d: Dict[Any, Any] = {}
            for kn, vn in zip(node.keys, node.values):
                if kn is None:
                    raise _ConstBail()
                k = self._eval(kn)
                v = self._eval(vn)
                if type(k) is int:
                    k = c._check_int16(k, node)
                if type(v) is int:
                    v = c._check_int16(v, node)
                try:
                    d[k] = v
                except TypeError:
                    raise _ConstBail()
            return d
        if isinstance(node, ast.Subscript):
            base = self._eval(node.value)
            sl = node.slice
            if isinstance(sl, ast.Slice):
                parts: List[Optional[int]] = []
                for part in (sl.lower, sl.upper, sl.step):
                    if part is None:
                        parts.append(None)
                    else:
                        pv = self._eval(part)
                        if type(pv) is not int:
                            c._const_err("切片的边界必须是整数常量", node)
                        parts.append(pv)
                try:
                    idx: Any = slice(*parts)
                except ValueError as exc:
                    c._const_err("切片参数错误: %s" % exc, node)
            else:
                idx = self._eval(sl)
            return c._const_subscript(base, idx, node)
        if isinstance(node, ast.JoinedStr):
            parts_s: List[str] = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts_s.append(v.value)
                elif isinstance(v, ast.FormattedValue):
                    val = self._eval(v.value)
                    if type(val) is int:
                        val = c._check_int16(val, node)
                    if v.conversion == 115:
                        val = str(val)
                    elif v.conversion == 114:
                        val = repr(val)
                    elif v.conversion == 97:
                        val = ascii(val)
                    spec = ""
                    if v.format_spec is not None:
                        sv = self._eval(v.format_spec)
                        if type(sv) is not str:
                            c._const_err("f-string 格式说明必须是常量字符串", node)
                        spec = sv
                    try:
                        parts_s.append(format(val, spec))
                    except (ValueError, TypeError) as exc:
                        c._const_err("f-string 格式化失败: %s" % exc, node)
                else:
                    raise _ConstBail()
            return "".join(parts_s)
        if isinstance(node, ast.Call):
            if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                raise _ConstBail()
            func = node.func
            if c._resolve_ref(func) == ("micropython", "const"):
                if len(node.args) != 1:
                    c._const_err("const() 需要 1 个参数", node)
                return self._eval(node.args[0])
            target = None
            if isinstance(func, ast.Name) and func.id in c.functions:
                target = func.id
            else:
                target = c._resolve_lib_fn(func)
            if target is not None:
                vals = [self._eval(a) for a in node.args]
                res = c._const_eval_user_call(target, vals)
                if res is _NOT_CONST:
                    raise _ConstBail()
                return res
            if isinstance(func, ast.Attribute):
                base = self._eval(func.value)
                vals = [self._eval(a) for a in node.args]
                res = c._apply_const_method(base, func.attr, vals, node)
                if res is _NOT_CONST:
                    raise _ConstBail()
                return res
            if isinstance(func, ast.Name):
                name = func.id
                if name in ("len", "abs", "int", "round", "bool", "str", "repr", "min", "max",
                            "chr", "ord", "sum", "sorted", "reversed", "tuple", "list"):
                    vals = [self._eval(a) for a in node.args]
                    res = c._apply_const_builtin(name, vals, node)
                    if res is _NOT_CONST:
                        raise _ConstBail()
                    return res
            raise _ConstBail()
        raise _ConstBail()


def compile_source(source: str, xram_limit: int = 256) -> CompiledProgram:
    return Compiler(xram_limit=xram_limit).compile(source)
