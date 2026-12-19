"""Intel HEX 读写工具。"""
from __future__ import annotations

from typing import Dict, Iterable, Tuple


class HexError(Exception):
    pass


def _checksum(data: bytes) -> int:
    return (-sum(data)) & 0xFF


def make_record(addr: int, rectype: int, payload: bytes) -> str:
    if addr < 0 or addr > 0xFFFF:
        raise HexError("地址超出 64K 范围: 0x%X" % addr)
    head = bytes([len(payload), (addr >> 8) & 0xFF, addr & 0xFF, rectype]) + payload
    return ":" + (head + bytes([_checksum(head)])).hex().upper()


def to_ihex(data: bytes, base_addr: int = 0, line_bytes: int = 16) -> str:
    """把连续二进制镜像转换成 Intel HEX 文本（每行默认 16 字节）。"""
    lines = []
    for off in range(0, len(data), line_bytes):
        chunk = data[off:off + line_bytes]
        lines.append(make_record(base_addr + off, 0x00, chunk))
    lines.append(":00000001FF")
    return "\n".join(lines) + "\n"


def from_ihex(text: str) -> Dict[int, int]:
    """解析 Intel HEX 文本，返回 {地址: 字节}。支持类型 00/01/02/04/05。"""
    mem: Dict[int, int] = {}
    upper = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise HexError("第 %d 行不是合法的 HEX 记录" % lineno)
        try:
            rec = bytes.fromhex(line[1:])
        except ValueError as exc:
            raise HexError("第 %d 行包含非法十六进制字符" % lineno) from exc
        if len(rec) < 5 or len(rec) != rec[0] + 5:
            raise HexError("第 %d 行长度校验失败" % lineno)
        if _checksum(rec[:-1]) != rec[-1]:
            raise HexError("第 %d 行校验和错误" % lineno)
        count = rec[0]
        addr = (rec[1] << 8) | rec[2]
        rectype = rec[3]
        payload = rec[4:4 + count]
        if rectype == 0x00:
            for i, b in enumerate(payload):
                mem[upper + addr + i] = b
        elif rectype == 0x01:
            break
        elif rectype == 0x02:
            upper = ((payload[0] << 8) | payload[1]) << 4
        elif rectype == 0x04:
            upper = ((payload[0] << 8) | payload[1]) << 16
        elif rectype in (0x03, 0x05):
            continue
        else:
            raise HexError("不支持的记录类型 0x%02X" % rectype)
    return mem


def ihex_to_bytes(text: str, fill: int = 0xFF) -> Tuple[int, bytes]:
    """把 HEX 解析成连续镜像，返回 (起始地址, 数据)。空洞用 fill 填充。"""
    mem = from_ihex(text)
    if not mem:
        return 0, b""
    lo, hi = min(mem), max(mem)
    buf = bytearray([fill]) * (hi - lo + 1)
    for a, b in mem.items():
        buf[a - lo] = b
    return lo, bytes(buf)


def bytes_to_hex_dump(data: bytes, width: int = 16) -> str:
    out = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hx = " ".join("%02X" % b for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        out.append("%04X  %-*s  %s" % (off, width * 3 - 1, hx, asc))
    return "\n".join(out)
