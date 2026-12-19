"""内置 8051 汇编器（两遍扫描）。

语法示例::

        ORG     0x0000
        LJMP    start
        ORG     0x0030
    start:
        MOV     SP, #0x7F
        MOV     DPTR, #table
        MOVC    A, @A+DPTR
        MOV     R0, #LOW(table)
        MOV     R1, #HIGH(table)
        SJMP    start

支持：全部 8051 指令、标号、EQU 常量、ORG/DB/DW/DS/END、表达式
（+ - * / % << >> & | ^ ~ 括号、LOW()、HIGH()、字符字面量、$ 当前位置）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


class AsmError(Exception):
    def __init__(self, msg: str, lineno: int = 0, line: str = ""):
        self.lineno = lineno
        self.line = line
        text = "第 %d 行: %s" % (lineno, msg) if lineno else msg
        if line:
            text += "\n    " + line.strip()
        super().__init__(text)


# ---------------------------------------------------------------------------
# 操作数分类
# ---------------------------------------------------------------------------
def classify(op: str) -> Tuple[str, Any]:
    s = op.strip()
    up = s.upper()
    if up == "A":
        return ("A", None)
    if up == "AB":
        return ("AB", None)
    if up == "C":
        return ("C", None)
    if up == "DPTR":
        return ("DPTR", None)
    if up == "@DPTR":
        return ("@DPTR", None)
    if up == "@A+DPTR":
        return ("@A+DPTR", None)
    if up == "@A+PC":
        return ("@A+PC", None)
    m = re.fullmatch(r"@R([01])", up)
    if m:
        return ("@Ri", int(m.group(1)))
    m = re.fullmatch(r"R([0-7])", up)
    if m:
        return ("Rn", int(m.group(1)))
    if s.startswith("#"):
        return ("#", s[1:].strip())
    if s.startswith("/"):
        return ("/", s[1:].strip())
    if not s:
        raise AsmError("缺少操作数")
    return ("x", s)


# ---------------------------------------------------------------------------
# 指令编码表
#   key   = (助记符, 操作数种类元组)
#   value = (opcode, specs, idx_pos, swap)
#   specs 与操作数一一对应：
#     None  -> 已编码进 opcode（寄存器）
#     'd'   -> direct 地址字节
#     'b'   -> bit 地址字节
#     'i8'  -> 8 位立即数
#     'i16' -> 16 位立即数（高字节在前）
#     'rel' -> 相对偏移
#     'a16' -> 16 位绝对地址（高字节在前）
#     'a11' -> AJMP/ACALL 的 11 位地址
# ---------------------------------------------------------------------------
TABLE: Dict[Tuple[str, Tuple[str, ...]], Tuple[int, Tuple[Optional[str], ...], Optional[int], bool]] = {}


def _reg(mn: str, kinds: Tuple[str, ...], opcode: int, specs: Tuple[Optional[str], ...] = (),
         idx: Optional[int] = None, swap: bool = False) -> None:
    # specs 与“需要发射字节的操作数”(x / # / /) 按顺序一一对应，None 只是占位
    TABLE[(mn, kinds)] = (opcode, tuple(s for s in specs if s is not None), idx, swap)


# --- MOV ---
_reg("MOV", ("A", "#"), 0x74, ("i8",))
_reg("MOV", ("A", "x"), 0xE5, ("d",))
_reg("MOV", ("A", "Rn"), 0xE8, (None,), idx=1)
_reg("MOV", ("A", "@Ri"), 0xE6, (None,), idx=1)
_reg("MOV", ("x", "A"), 0xF5, ("d",))
_reg("MOV", ("x", "x"), 0x85, ("d", "d"), swap=True)
_reg("MOV", ("x", "#"), 0x75, ("d", "i8"))
_reg("MOV", ("x", "Rn"), 0x88, ("d", None), idx=1)
_reg("MOV", ("x", "@Ri"), 0x86, ("d", None), idx=1)
_reg("MOV", ("Rn", "A"), 0xF8, (None,), idx=0)
_reg("MOV", ("Rn", "x"), 0xA8, (None, "d"), idx=0)
_reg("MOV", ("Rn", "#"), 0x78, (None, "i8"), idx=0)
_reg("MOV", ("@Ri", "A"), 0xF6, (None,), idx=0)
_reg("MOV", ("@Ri", "x"), 0xA6, (None, "d"), idx=0)
_reg("MOV", ("@Ri", "#"), 0x76, (None, "i8"), idx=0)
_reg("MOV", ("DPTR", "#"), 0x90, ("i16",))
_reg("MOV", ("C", "x"), 0xA2, ("b",))
_reg("MOV", ("x", "C"), 0x92, ("b",))
# --- MOVC / MOVX ---
_reg("MOVC", ("A", "@A+DPTR"), 0x93)
_reg("MOVC", ("A", "@A+PC"), 0x83)
_reg("MOVX", ("A", "@DPTR"), 0xE0)
_reg("MOVX", ("@DPTR", "A"), 0xF0)
_reg("MOVX", ("A", "@Ri"), 0xE2, (None,), idx=1)
_reg("MOVX", ("@Ri", "A"), 0xF2, (None,), idx=0)
# --- 算术 ---
for _mn, _base in (("ADD", 0x20), ("ADDC", 0x30), ("SUBB", 0x90)):
    _reg(_mn, ("A", "#"), _base + 0x04, ("i8",))
    _reg(_mn, ("A", "x"), _base + 0x05, ("d",))
    _reg(_mn, ("A", "@Ri"), _base + 0x06, (None,), idx=1)
    _reg(_mn, ("A", "Rn"), _base + 0x08, (None,), idx=1)
_reg("INC", ("A",), 0x04)
_reg("INC", ("x",), 0x05, ("d",))
_reg("INC", ("@Ri",), 0x06, (None,), idx=0)
_reg("INC", ("Rn",), 0x08, (None,), idx=0)
_reg("INC", ("DPTR",), 0xA3)
_reg("DEC", ("A",), 0x14)
_reg("DEC", ("x",), 0x15, ("d",))
_reg("DEC", ("@Ri",), 0x16, (None,), idx=0)
_reg("DEC", ("Rn",), 0x18, (None,), idx=0)
_reg("MUL", ("AB",), 0xA4)
_reg("DIV", ("AB",), 0x84)
_reg("DA", ("A",), 0xD4)
# --- 逻辑 ---
_reg("ANL", ("A", "#"), 0x54, ("i8",))
_reg("ANL", ("A", "x"), 0x55, ("d",))
_reg("ANL", ("A", "@Ri"), 0x56, (None,), idx=1)
_reg("ANL", ("A", "Rn"), 0x58, (None,), idx=1)
_reg("ANL", ("x", "A"), 0x52, ("d",))
_reg("ANL", ("x", "#"), 0x53, ("d", "i8"))
_reg("ANL", ("C", "x"), 0x82, ("b",))
_reg("ANL", ("C", "/"), 0xB0, ("b",))
_reg("ORL", ("A", "#"), 0x44, ("i8",))
_reg("ORL", ("A", "x"), 0x45, ("d",))
_reg("ORL", ("A", "@Ri"), 0x46, (None,), idx=1)
_reg("ORL", ("A", "Rn"), 0x48, (None,), idx=1)
_reg("ORL", ("x", "A"), 0x42, ("d",))
_reg("ORL", ("x", "#"), 0x43, ("d", "i8"))
_reg("ORL", ("C", "x"), 0x72, ("b",))
_reg("ORL", ("C", "/"), 0xA0, ("b",))
_reg("XRL", ("A", "#"), 0x64, ("i8",))
_reg("XRL", ("A", "x"), 0x65, ("d",))
_reg("XRL", ("A", "@Ri"), 0x66, (None,), idx=1)
_reg("XRL", ("A", "Rn"), 0x68, (None,), idx=1)
_reg("XRL", ("x", "A"), 0x62, ("d",))
_reg("XRL", ("x", "#"), 0x63, ("d", "i8"))
_reg("CLR", ("A",), 0xE4)
_reg("CLR", ("C",), 0xC3)
_reg("CLR", ("x",), 0xC2, ("b",))
_reg("CPL", ("A",), 0xF4)
_reg("CPL", ("C",), 0xB3)
_reg("CPL", ("x",), 0xB2, ("b",))
_reg("SETB", ("C",), 0xD3)
_reg("SETB", ("x",), 0xD2, ("b",))
_reg("RL", ("A",), 0x23)
_reg("RLC", ("A",), 0x33)
_reg("RR", ("A",), 0x03)
_reg("RRC", ("A",), 0x13)
_reg("SWAP", ("A",), 0xC4)
_reg("PUSH", ("x",), 0xC0, ("d",))
_reg("POP", ("x",), 0xD0, ("d",))
# --- 跳转 ---
_reg("JC", ("x",), 0x40, ("rel",))
_reg("JNC", ("x",), 0x50, ("rel",))
_reg("JZ", ("x",), 0x60, ("rel",))
_reg("JNZ", ("x",), 0x70, ("rel",))
_reg("JB", ("x", "x"), 0x20, ("b", "rel"))
_reg("JNB", ("x", "x"), 0x30, ("b", "rel"))
_reg("JBC", ("x", "x"), 0x10, ("b", "rel"))
_reg("AJMP", ("x",), 0x01, ("a11",))
_reg("LJMP", ("x",), 0x02, ("a16",))
_reg("SJMP", ("x",), 0x80, ("rel",))
_reg("ACALL", ("x",), 0x11, ("a11",))
_reg("LCALL", ("x",), 0x12, ("a16",))
_reg("RET", (), 0x22)
_reg("RETI", (), 0x32)
_reg("JMP", ("@A+DPTR",), 0x73)
_reg("NOP", (), 0x00)
_reg("DJNZ", ("Rn", "x"), 0xD8, (None, "rel"), idx=0)
_reg("DJNZ", ("x", "x"), 0xD5, ("d", "rel"))
_reg("CJNE", ("A", "x", "x"), 0xB5, ("d", "rel"))
_reg("CJNE", ("A", "#", "x"), 0xB4, ("i8", "rel"))
_reg("CJNE", ("Rn", "#", "x"), 0xB8, (None, "i8", "rel"), idx=0)
_reg("CJNE", ("@Ri", "#", "x"), 0xB6, (None, "i8", "rel"), idx=0)
_reg("XCH", ("A", "x"), 0xC5, ("d",))
_reg("XCH", ("A", "Rn"), 0xC8, (None,), idx=1)
_reg("XCH", ("A", "@Ri"), 0xC6, (None,), idx=1)
_reg("XCHD", ("A", "@Ri"), 0xD6, (None,), idx=1)


# ---------------------------------------------------------------------------
# 表达式求值
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"""
    \s*(?:
      (?P<num>0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+|\d+)
    | (?P<chr>'(?:\\.|[^\\])')
    | (?P<name>[A-Za-z_.$][A-Za-z0-9_.$]*)
    | (?P<op><<|>>|[-+*/%&|^~()])
    )""", re.VERBOSE)


def eval_expr(expr: str, symbols: Dict[str, int], pc: int = 0, lineno: int = 0) -> int:
    tokens: List[Tuple[str, str]] = []
    pos = 0
    text = expr.strip()
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise AsmError("无法解析表达式 %r" % expr, lineno)
        pos = m.end()
        kind = m.lastgroup
        tokens.append((kind, m.group(kind)))
    idx = 0

    def peek() -> Optional[Tuple[str, str]]:
        return tokens[idx] if idx < len(tokens) else None

    def take() -> Tuple[str, str]:
        nonlocal idx
        tok = tokens[idx]
        idx += 1
        return tok

    def primary() -> int:
        tok = peek()
        if tok is None:
            raise AsmError("表达式不完整: %r" % expr, lineno)
        kind, val = take()
        if kind == "num":
            return int(val, 0)
        if kind == "chr":
            body = val[1:-1]
            if body.startswith("\\"):
                escapes = {"n": 10, "r": 13, "t": 9, "0": 0, "\\": 92, "'": 39}
                return escapes.get(body[1], ord(body[1]))
            return ord(body)
        if kind == "name":
            up = val.upper()
            if up == "$":
                return pc
            if up in ("LOW", "HIGH"):
                if peek() and peek()[1] == "(":
                    take()
                    inner = expr_until_close()
                    return (inner & 0xFF) if up == "LOW" else ((inner >> 8) & 0xFF)
                raise AsmError("%s 后需要括号" % up, lineno)
            if val in symbols:
                return symbols[val]
            if up in symbols:
                return symbols[up]
            raise AsmError("未定义的符号: %s" % val, lineno)
        if val == "(":
            v = expr_bp(0)
            if not peek() or peek()[1] != ")":
                raise AsmError("缺少右括号: %r" % expr, lineno)
            take()
            return v
        if val == "~":
            return (~primary()) & 0xFFFF
        if val == "-":
            return -primary()
        if val == "+":
            return primary()
        raise AsmError("意外的符号 %r" % val, lineno)

    def expr_until_close() -> int:
        v = expr_bp(0)
        if not peek() or peek()[1] != ")":
            raise AsmError("缺少右括号: %r" % expr, lineno)
        take()
        return v

    _PREC = {"|": 1, "^": 2, "&": 3, "<<": 4, ">>": 4, "+": 5, "-": 5,
             "*": 6, "/": 6, "%": 6}

    def expr_bp(min_bp: int) -> int:
        left = primary()
        while True:
            tok = peek()
            if tok is None or tok[0] != "op" or tok[1] not in _PREC:
                break
            op = tok[1]
            bp = _PREC[op]
            if bp < min_bp:
                break
            take()
            right = expr_bp(bp + 1)
            if op == "|":
                left |= right
            elif op == "^":
                left ^= right
            elif op == "&":
                left &= right
            elif op == "<<":
                left <<= right
            elif op == ">>":
                left >>= right
            elif op == "+":
                left += right
            elif op == "-":
                left -= right
            elif op == "*":
                left *= right
            elif op == "/":
                if right == 0:
                    raise AsmError("除零", lineno)
                left //= right
            elif op == "%":
                if right == 0:
                    raise AsmError("除零", lineno)
                left %= right
        return left

    if not tokens:
        raise AsmError("空表达式", lineno)
    value = expr_bp(0)
    if idx != len(tokens):
        raise AsmError("表达式有多余内容: %r" % expr, lineno)
    return value


# ---------------------------------------------------------------------------
# 汇编器
# ---------------------------------------------------------------------------
@dataclass
class ListingEntry:
    addr: int
    data: bytes
    lineno: int
    text: str


@dataclass
class AsmResult:
    image: bytearray
    symbols: Dict[str, int]
    listing: List[ListingEntry] = field(default_factory=list)
    origin: int = 0

    def text_listing(self) -> str:
        out = []
        for e in self.listing:
            hx = " ".join("%02X" % b for b in e.data[:6])
            if len(e.data) > 6:
                hx += " .."
            out.append("%04X  %-18s %s" % (e.addr, hx, e.text.strip()))
        return "\n".join(out)


def _specs_size(specs: Tuple[Optional[str], ...]) -> int:
    total = 0
    for s in specs:
        if s in ("i16", "a16"):
            total += 2
        elif s is not None:
            total += 1
    return total


def _split_operands(text: str) -> List[str]:
    if not text.strip():
        return []
    parts: List[str] = []
    depth = 0
    cur = ""
    quote = ""
    for ch in text:
        if quote:
            cur += ch
            if ch == quote:
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
            cur += ch
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _parse_db_items(text: str) -> List[Tuple[str, Any]]:
    """DB 参数：字符串或表达式列表。"""
    items: List[Tuple[str, Any]] = []
    for part in _split_operands(text):
        if len(part) >= 2 and part[0] == '"' and part[-1] == '"':
            items.append(("str", part[1:-1]))
        elif len(part) >= 2 and part[0] == "'" and part[-1] == "'" and len(part) <= 4:
            items.append(("expr", part))
        else:
            items.append(("expr", part))
    return items


def _unescape(s: str) -> bytes:
    out = bytearray()
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            mapping = {"n": 10, "r": 13, "t": 9, "0": 0, "\\": 92, '"': 34, "'": 39}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
                continue
            if nxt == "x" and i + 3 < len(s):
                try:
                    out.append(int(s[i + 2:i + 4], 16))
                    i += 4
                    continue
                except ValueError:
                    pass
        out.append(ord(ch) & 0xFF)
        i += 1
    return bytes(out)


@dataclass
class _Item:
    kind: str
    lineno: int
    raw: str
    a: Any = None
    b: Any = None
    size: int = 0
    addr: int = 0


DEFAULT_SYMBOLS: Dict[str, int] = {
    "P0": 0x80, "SP": 0x81, "DPL": 0x82, "DPH": 0x83, "PCON": 0x87, "TCON": 0x88,
    "TMOD": 0x89, "TL0": 0x8A, "TL1": 0x8B, "TH0": 0x8C, "TH1": 0x8D, "AUXR": 0x8E,
    "P1": 0x90, "SCON": 0x98, "SBUF": 0x99, "P2": 0xA0, "IE": 0xA8, "P3": 0xB0,
    "IP": 0xB8, "P4": 0xC0, "P5": 0xC8, "PSW": 0xD0, "P6": 0xD8, "ACC": 0xE0,
    "P7": 0xE8, "B": 0xF0, "TI": 0x99, "RI": 0x98, "TR0": 0x8C, "TF0": 0x8D,
    "TR1": 0x8E, "TF1": 0x8F,
}


class Assembler:
    def __init__(self, origin: int = 0):
        self.origin = origin

    # -- 第一遍：解析 + 计算地址 ------------------------------------------
    def _pass1(self, text: str) -> Tuple[List[_Item], Dict[str, int]]:
        items: List[_Item] = []
        symbols: Dict[str, int] = dict(DEFAULT_SYMBOLS)
        pc = self.origin
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = raw.split(";", 1)[0].rstrip()
            if not line.strip():
                continue
            # 标号
            while True:
                m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*:(.*)$", line)
                if not m:
                    break
                label = m.group(1)
                if label in symbols:
                    raise AsmError("标号重复定义: %s" % label, lineno, raw)
                symbols[label] = pc
                line = m.group(2)
                if not line.strip():
                    break
            if not line.strip():
                continue
            # 伪指令 / EQU
            m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+(EQU|=)\s*(.+)$", line, re.I)
            if m:
                name = m.group(1)
                try:
                    symbols[name] = eval_expr(m.group(3), symbols, pc, lineno)
                except AsmError as exc:
                    raise AsmError(str(exc), lineno, raw) from exc
                continue
            m = re.match(r"^\s*([A-Za-z_.][A-Za-z0-9_.]*)\s*(.*)$", line)
            if not m:
                raise AsmError("无法识别的语句", lineno, raw)
            head, rest = m.group(1).upper(), m.group(2).strip()
            if head == "ORG":
                try:
                    target = eval_expr(rest, symbols, pc, lineno)
                except AsmError as exc:
                    raise AsmError(str(exc), lineno, raw) from exc
                if target < pc:
                    raise AsmError("ORG 地址回退: 0x%04X < 0x%04X" % (target, pc), lineno, raw)
                items.append(_Item("org", lineno, raw, a=target, size=target - pc))
                pc = target
                continue
            if head == "END":
                break
            if head == "DS":
                try:
                    n = eval_expr(rest, symbols, pc, lineno)
                except AsmError as exc:
                    raise AsmError(str(exc), lineno, raw) from exc
                items.append(_Item("ds", lineno, raw, a=n, size=n))
                pc += n
                continue
            if head == "DB":
                entries = _parse_db_items(rest)
                size = 0
                for kind, val in entries:
                    size += len(_unescape(val)) if kind == "str" else 1
                items.append(_Item("db", lineno, raw, a=entries, size=size))
                pc += size
                continue
            if head == "DW":
                entries = _parse_db_items(rest)
                items.append(_Item("dw", lineno, raw, a=entries, size=2 * len(entries)))
                pc += 2 * len(entries)
                continue
            # 指令
            ops = _split_operands(rest)
            try:
                kinds = tuple(classify(o) for o in ops)
            except AsmError as exc:
                raise AsmError(str(exc), lineno, raw) from exc
            key = (head, tuple(k[0] for k in kinds))
            if key not in TABLE:
                raise AsmError("未知指令或操作数组合: %s %s" % (head, rest), lineno, raw)
            opcode, specs, idx_pos, swap = TABLE[key]
            size = 1 + _specs_size(specs)
            items.append(_Item("ins", lineno, raw, a=(head, kinds, key), size=size))
            pc += size
        return items, symbols

    # -- 第二遍：生成机器码 -------------------------------------------------
    def assemble(self, text: str) -> AsmResult:
        items, symbols = self._pass1(text)
        image = bytearray()
        listing: List[ListingEntry] = []
        pc = self.origin

        def emit(addr: int, data: bytes) -> None:
            nonlocal image
            if addr + len(data) > len(image):
                image.extend(b"\x00" * (addr + len(data) - len(image)))
            image[addr:addr + len(data)] = data

        for item in items:
            if item.kind == "org":
                if item.a > len(image):
                    image.extend(b"\x00" * (item.a - len(image)))
                pc = item.a
                continue
            if item.kind == "ds":
                if pc + item.a > len(image):
                    image.extend(b"\x00" * (pc + item.a - len(image)))
                listing.append(ListingEntry(pc, b"", item.lineno, item.raw))
                pc += item.a
                continue
            if item.kind == "db":
                data = bytearray()
                for kind, val in item.a:
                    if kind == "str":
                        data += _unescape(val)
                    else:
                        try:
                            v = eval_expr(val, symbols, pc + len(data), item.lineno)
                        except AsmError as exc:
                            raise AsmError(str(exc), item.lineno, item.raw) from exc
                        if not -128 <= v <= 255:
                            raise AsmError("DB 数值超出范围: %d" % v, item.lineno, item.raw)
                        data.append(v & 0xFF)
                emit(pc, bytes(data))
                listing.append(ListingEntry(pc, bytes(data), item.lineno, item.raw))
                pc += len(data)
                continue
            if item.kind == "dw":
                data = bytearray()
                for kind, val in item.a:
                    if kind == "str":
                        raise AsmError("DW 不支持字符串", item.lineno, item.raw)
                    try:
                        v = eval_expr(val, symbols, pc + len(data), item.lineno)
                    except AsmError as exc:
                        raise AsmError(str(exc), item.lineno, item.raw) from exc
                    if not -32768 <= v <= 0xFFFF:
                        raise AsmError("DW 数值超出范围: %d" % v, item.lineno, item.raw)
                    v &= 0xFFFF
                    data += bytes([(v >> 8) & 0xFF, v & 0xFF])
                emit(pc, bytes(data))
                listing.append(ListingEntry(pc, bytes(data), item.lineno, item.raw))
                pc += len(data)
                continue

            head, kinds, key = item.a
            opcode, specs, idx_pos, swap = TABLE[key]
            try:
                data = self._encode(head, kinds, opcode, specs, idx_pos, swap, symbols, pc,
                                    item.lineno, item.raw)
            except AsmError as exc:
                if exc.lineno == 0:
                    raise AsmError(str(exc), item.lineno, item.raw) from exc
                raise
            emit(pc, data)
            listing.append(ListingEntry(pc, data, item.lineno, item.raw))
            pc += len(data)

        return AsmResult(image=image, symbols=symbols, listing=listing, origin=self.origin)

    def _encode(self, mn, kinds, opcode, specs, idx_pos, swap, symbols, pc, lineno, raw) -> bytes:
        size = 1 + _specs_size(specs)
        op = opcode
        if idx_pos is not None:
            op += kinds[idx_pos][1]
        out = bytearray([op & 0xFF])
        # specs 只对应“需要发射字节”的操作数（x / # / /），按顺序对齐
        spec_iter = iter(specs)
        aligned = []
        for kind, val in kinds:
            if kind[0] in ("x", "#", "/"):
                aligned.append((kind, val, next(spec_iter, None)))
            else:
                aligned.append((kind, val, None))
        if swap:
            aligned = list(reversed(aligned))
        for kind, val, spec in aligned:
            if spec is None:
                continue
            try:
                v = eval_expr(val, symbols, pc, lineno)
            except AsmError as exc:
                raise AsmError(str(exc), lineno, raw) from exc
            if spec in ("d", "b"):
                if not -128 <= v <= 255:
                    raise AsmError("直接/位地址超出范围: %d" % v, lineno, raw)
                out.append(v & 0xFF)
            elif spec == "i8":
                if not -128 <= v <= 255:
                    raise AsmError("8 位立即数超出范围: %d" % v, lineno, raw)
                out.append(v & 0xFF)
            elif spec == "i16":
                if not -32768 <= v <= 0xFFFF:
                    raise AsmError("16 位立即数超出范围: %d" % v, lineno, raw)
                v &= 0xFFFF
                out += bytes([(v >> 8) & 0xFF, v & 0xFF])
            elif spec == "a16":
                if not 0 <= v <= 0xFFFF:
                    raise AsmError("跳转地址超出范围: 0x%X" % v, lineno, raw)
                out += bytes([(v >> 8) & 0xFF, v & 0xFF])
            elif spec == "rel":
                offset = v - (pc + size)
                if not -128 <= offset <= 127:
                    raise AsmError("相对跳转超出范围 (%d): 目标 0x%04X" % (offset, v), lineno, raw)
                out.append(offset & 0xFF)
            elif spec == "a11":
                next_pc = pc + 2
                if (v & 0xF800) != (next_pc & 0xF800):
                    raise AsmError("AJMP/ACALL 目标 0x%04X 不在同一 2K 页内" % v, lineno, raw)
                out[0] = (op & 0x1F) | ((v >> 3) & 0xE0)
                out.append(v & 0xFF)
            else:
                raise AsmError("内部错误: 未知编码类型 %s" % spec, lineno, raw)
        return bytes(out)


def assemble(text: str, origin: int = 0) -> AsmResult:
    return Assembler(origin).assemble(text)
