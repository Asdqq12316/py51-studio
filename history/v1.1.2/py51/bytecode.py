"""虚拟机字节码定义与反汇编（供编译器、运行时与调试输出共用）。"""
from __future__ import annotations

from typing import List, Tuple

HALT = 0x00
PUSH_IMM = 0x01
PUSH_VAR = 0x02
POP_VAR = 0x03
DUP = 0x04
DROP = 0x05
ADD = 0x06
SUB = 0x07
MUL = 0x08
DIV = 0x09
MOD = 0x0A
AND = 0x0B
OR = 0x0C
XOR = 0x0D
SHL = 0x0E
SHR = 0x0F
NEG = 0x10
NOT = 0x11
INV = 0x12
LT = 0x13
LE = 0x14
GT = 0x15
GE = 0x16
EQ = 0x17
NE = 0x18
JMP = 0x19
JZ = 0x1A
JNZ = 0x1B
CALL = 0x1C
RET = 0x1D
PRINT_STR = 0x1E
PRINT_INT = 0x1F
PRINT_CHAR = 0x20
PRINT_NL = 0x21
DELAY_MS = 0x22
DELAY_US = 0x23
PIN_WRITE = 0x24
PIN_READ = 0x25
UART_WRITE = 0x26
UART_READ = 0x27
TLOAD8 = 0x28
TLOAD16 = 0x29
LOAD8 = 0x2A
STORE8 = 0x2B
PUSH_TADDR = 0x2C

OP_NAMES = {
    HALT: "HALT", PUSH_IMM: "PUSH_IMM", PUSH_VAR: "PUSH_VAR", POP_VAR: "POP_VAR",
    DUP: "DUP", DROP: "DROP", ADD: "ADD", SUB: "SUB", MUL: "MUL", DIV: "DIV", MOD: "MOD",
    AND: "AND", OR: "OR", XOR: "XOR", SHL: "SHL", SHR: "SHR", NEG: "NEG", NOT: "NOT",
    INV: "INV", LT: "LT", LE: "LE", GT: "GT", GE: "GE", EQ: "EQ", NE: "NE",
    JMP: "JMP", JZ: "JZ", JNZ: "JNZ", CALL: "CALL", RET: "RET",
    PRINT_STR: "PRINT_STR", PRINT_INT: "PRINT_INT", PRINT_CHAR: "PRINT_CHAR",
    PRINT_NL: "PRINT_NL", DELAY_MS: "DELAY_MS", DELAY_US: "DELAY_US",
    PIN_WRITE: "PIN_WRITE", PIN_READ: "PIN_READ", UART_WRITE: "UART_WRITE", UART_READ: "UART_READ",
    TLOAD8: "TLOAD8", TLOAD16: "TLOAD16", LOAD8: "LOAD8", STORE8: "STORE8", PUSH_TADDR: "PUSH_TADDR",
}

# 需要两个字节操作数的指令（小端）
ADDR_OPS = {PUSH_IMM, PUSH_VAR, POP_VAR, JMP, JZ, JNZ, CALL}

# 运行时跳转表顺序必须与 OP_CODES 一致
OP_CODES = [
    HALT, PUSH_IMM, PUSH_VAR, POP_VAR, DUP, DROP, ADD, SUB, MUL, DIV, MOD, AND, OR, XOR,
    SHL, SHR, NEG, NOT, INV, LT, LE, GT, GE, EQ, NE, JMP, JZ, JNZ, CALL, RET,
    PRINT_STR, PRINT_INT, PRINT_CHAR, PRINT_NL, DELAY_MS, DELAY_US,
    PIN_WRITE, PIN_READ, UART_WRITE, UART_READ,
    TLOAD8, TLOAD16, LOAD8, STORE8, PUSH_TADDR,
]
assert OP_CODES == list(range(len(OP_CODES))), "opcode 必须连续编号"


def disassemble(code: bytes, base: int = 0) -> List[str]:
    """把字节码反汇编成可读文本（地址为运行时绝对地址 base+offset）。"""
    lines: List[str] = []
    pc = 0
    n = len(code)
    while pc < n:
        op = code[pc]
        start = pc
        pc += 1
        name = OP_NAMES.get(op, "UNKNOWN_%02X" % op)
        arg = ""
        if op in ADDR_OPS and pc + 1 < n:
            val = code[pc] | (code[pc + 1] << 8)
            pc += 2
            if op in (JMP, JZ, JNZ, CALL):
                arg = " -> 0x%04X" % (base + val)
            elif op == PUSH_IMM:
                sval = val - 0x10000 if val & 0x8000 else val
                arg = " %d (0x%04X)" % (sval, val)
            else:
                arg = " xram[0x%04X]" % val
        elif op == PRINT_STR and pc + 1 < n:
            length = code[pc] | (code[pc + 1] << 8)
            pc += 2
            raw = bytes(code[pc:pc + length])
            pc += length
            arg = " %r" % raw.decode("utf-8", errors="replace")
        elif op == PUSH_TADDR and pc + 1 < n:
            length = code[pc] | (code[pc + 1] << 8)
            pc += 2 + length
            arg = " (%d 字节常量表)" % length
        lines.append("%04X  %-10s%s" % (base + start, name, arg))
    return lines
