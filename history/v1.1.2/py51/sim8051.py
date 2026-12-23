"""纯 Python 的 8051 指令集模拟器（用于“无硬件运行”与自动化测试）。

模拟范围：标准 8051 指令集、IDATA/SFR/XDATA、UART0 发送与接收、端口锁存。
不模拟定时器中断（本工具生成的延时为软件循环，不依赖中断）。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple


class SimError(Exception):
    pass


SFR_ACC, SFR_B, SFR_PSW, SFR_SP = 0xE0, 0xF0, 0xD0, 0x81
SFR_DPL, SFR_DPH = 0x82, 0x83
SFR_P0, SFR_P1, SFR_P2, SFR_P3 = 0x80, 0x90, 0xA0, 0xB0
SFR_TCON, SFR_TMOD, SFR_SCON, SFR_SBUF = 0x88, 0x89, 0x98, 0x99
SFR_IE, SFR_IP, SFR_PCON, SFR_AUXR = 0xA8, 0xB8, 0x87, 0x8E


class Sim8051:
    def __init__(self, code: bytes, xram_size: int = 256, flash_size: int = 65536,
                 uart_input: bytes = b""):
        self.flash = bytearray([0xFF]) * flash_size
        self.flash[:len(code)] = code
        self.iram = bytearray(256)          # 0x00-0x7F 直接寻址；0x80-0xFF 仅间接（栈）
        self.sfr = bytearray(128)           # 0x80-0xFF 直接寻址（SFR）
        self.xram = bytearray(xram_size)
        self.pc = 0
        self.cycles = 0
        self.output = bytearray()
        self.input = bytearray(uart_input)
        self.halted = False
        self.stop_reason = ""
        self.port_writes: List[Tuple[int, int]] = []
        # 复位值
        self.sfr[SFR_SP - 0x80] = 0x07
        for p in (SFR_P0, SFR_P1, SFR_P2, SFR_P3):
            self.sfr[p - 0x80] = 0xFF
        self.sfr[SFR_PCON - 0x80] = 0
        if self.input:
            self.sfr[SFR_SCON - 0x80] |= 0x01      # 有接收数据：RI = 1
        self._r0 = self._r1 = 0

    # ------------------------------------------------------------------
    # 内存访问
    # ------------------------------------------------------------------
    def rd(self, addr: int) -> int:
        addr &= 0xFF
        if addr < 0x80:
            return self.iram[addr]
        if addr == SFR_SBUF:
            return self.rd_sbuf()
        return self.sfr[addr - 0x80]

    def wr(self, addr: int, val: int) -> None:
        addr &= 0xFF
        val &= 0xFF
        if addr < 0x80:
            self.iram[addr] = val
            return
        off = addr - 0x80
        if addr == SFR_SBUF:
            self.output.append(val)
            self.sfr[SFR_SCON - 0x80] |= 0x02      # TI = 1
            return
        if addr in (SFR_P0, SFR_P1, SFR_P2, SFR_P3, 0xC0, 0xC8, 0xD8, 0xE8):
            if self.sfr[off] != val:
                self.port_writes.append((addr, val))
        self.sfr[off] = val
        if addr == SFR_SCON and self.input:
            # 接收缓冲仍有数据：RI 置位（模拟串口已收到字节）
            self.sfr[off] |= 0x01

    def rd_sbuf(self) -> int:
        if self.input:
            val = self.input.pop(0)
            if self.input:
                self.sfr[SFR_SCON - 0x80] |= 0x01  # 还有数据：RI 再次置位
            return val
        return 0

    def _bank(self) -> int:
        return (self.sfr[SFR_PSW - 0x80] >> 3) & 0x03

    def get_r(self, n: int) -> int:
        return self.iram[self._bank() * 8 + n]

    def set_r(self, n: int, v: int) -> None:
        self.iram[self._bank() * 8 + n] = v & 0xFF

    def get_a(self) -> int:
        return self.sfr[SFR_ACC - 0x80]

    def set_a(self, v: int) -> None:
        self.sfr[SFR_ACC - 0x80] = v & 0xFF

    def get_b(self) -> int:
        return self.sfr[SFR_B - 0x80]

    def set_b(self, v: int) -> None:
        self.sfr[SFR_B - 0x80] = v & 0xFF

    def get_cy(self) -> int:
        return (self.sfr[SFR_PSW - 0x80] >> 7) & 1

    def set_cy(self, v: int) -> None:
        if v:
            self.sfr[SFR_PSW - 0x80] |= 0x80
        else:
            self.sfr[SFR_PSW - 0x80] &= 0x7F

    def get_ov(self) -> int:
        return (self.sfr[SFR_PSW - 0x80] >> 2) & 1

    def set_ov(self, v: int) -> None:
        if v:
            self.sfr[SFR_PSW - 0x80] |= 0x04
        else:
            self.sfr[SFR_PSW - 0x80] &= 0xFB

    def get_ac(self) -> int:
        return (self.sfr[SFR_PSW - 0x80] >> 6) & 1

    def set_ac(self, v: int) -> None:
        if v:
            self.sfr[SFR_PSW - 0x80] |= 0x40
        else:
            self.sfr[SFR_PSW - 0x80] &= 0xBF

    def get_dptr(self) -> int:
        return (self.sfr[SFR_DPH - 0x80] << 8) | self.sfr[SFR_DPL - 0x80]

    def set_dptr(self, v: int) -> None:
        self.sfr[SFR_DPH - 0x80] = (v >> 8) & 0xFF
        self.sfr[SFR_DPL - 0x80] = v & 0xFF

    def rd_bit(self, baddr: int) -> int:
        baddr &= 0xFF
        if baddr < 0x80:
            return (self.iram[baddr >> 3] >> (baddr & 7)) & 1
        addr = (baddr & 0xF8)
        return (self.sfr[addr - 0x80] >> (baddr & 7)) & 1

    def wr_bit(self, baddr: int, v: int) -> None:
        baddr &= 0xFF
        if baddr < 0x80:
            byte = baddr >> 3
            mask = 1 << (baddr & 7)
            if v:
                self.iram[byte] |= mask
            else:
                self.iram[byte] &= ~mask & 0xFF
            return
        addr = baddr & 0xF8
        off = addr - 0x80
        mask = 1 << (baddr & 7)
        if v:
            self.sfr[off] |= mask
        else:
            self.sfr[off] &= ~mask & 0xFF

    def _fetch(self) -> int:
        v = self.flash[self.pc & 0xFFFF]
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def _fetch16(self) -> int:
        hi = self._fetch()
        lo = self._fetch()
        return (hi << 8) | lo

    def _rel(self) -> int:
        off = self._fetch()
        if off >= 0x80:
            off -= 256
        return (self.pc + off) & 0xFFFF

    # ------------------------------------------------------------------
    # ALU 辅助
    # ------------------------------------------------------------------
    def _add(self, val: int, carry: int) -> None:
        a = self.get_a()
        res = a + val + carry
        c = 1 if res > 0xFF else 0
        r = res & 0xFF
        ov = 1 if ((a ^ r) & (val ^ r) & 0x80) else 0
        ac = 1 if ((a & 0x0F) + (val & 0x0F) + carry) > 0x0F else 0
        self.set_a(r)
        self.set_cy(c)
        self.set_ov(ov)
        self.set_ac(ac)

    def _subb(self, val: int) -> None:
        a = self.get_a()
        c = self.get_cy()
        res = a - val - c
        borrow = 1 if res < 0 else 0
        r = res & 0xFF
        ov = 1 if ((a ^ val) & (a ^ r) & 0x80) else 0
        ac = 1 if ((a & 0x0F) - (val & 0x0F) - c) < 0 else 0
        self.set_a(r)
        self.set_cy(borrow)
        self.set_ov(ov)
        self.set_ac(ac)

    # ------------------------------------------------------------------
    # 执行一条指令
    # ------------------------------------------------------------------
    def step(self) -> int:
        start_pc = self.pc
        op = self._fetch()
        cyc = 1
        sfr = self.sfr

        if op == 0x00:
            pass
        elif op & 0x1F == 0x01:                     # AJMP
            low = self._fetch()
            target = ((self.pc) & 0xF800) | ((op & 0xE0) << 3) | low
            self.pc = target
            cyc = 2
        elif op == 0x02:                             # LJMP
            self.pc = self._fetch16()
            cyc = 2
        elif op == 0x03:                             # RR A
            a = self.get_a()
            self.set_a((a >> 1) | ((a & 1) << 7))
        elif op == 0x04:                             # INC A
            self.set_a(self.get_a() + 1)
        elif op == 0x05:                             # INC direct
            addr = self._fetch()
            self.wr(addr, self.rd(addr) + 1)
        elif op in (0x06, 0x07):                     # INC @Ri
            ri = self.get_r(op & 1)
            self.wr(ri, self.rd(ri) + 1)
            cyc = 2
        elif 0x08 <= op <= 0x0F:                     # INC Rn
            n = op & 7
            self.set_r(n, self.get_r(n) + 1)
        elif op == 0x10:                             # JBC bit, rel
            baddr = self._fetch()
            rel = self._rel()
            if self.rd_bit(baddr):
                self.wr_bit(baddr, 0)
                self.pc = rel
                cyc = 2
        elif op & 0x1F == 0x11:                      # ACALL
            low = self._fetch()
            target = ((self.pc) & 0xF800) | ((op & 0xE0) << 3) | low
            self._push16(self.pc)
            self.pc = target
            cyc = 2
        elif op == 0x12:                             # LCALL
            target = self._fetch16()
            self._push16(self.pc)
            self.pc = target
            cyc = 2
        elif op == 0x13:                             # RRC A
            a = self.get_a()
            c = self.get_cy()
            self.set_cy(a & 1)
            self.set_a((a >> 1) | (c << 7))
        elif op == 0x14:                             # DEC A
            self.set_a(self.get_a() - 1)
        elif op == 0x15:                             # DEC direct
            addr = self._fetch()
            self.wr(addr, self.rd(addr) - 1)
        elif op in (0x16, 0x17):                     # DEC @Ri
            ri = self.get_r(op & 1)
            self.wr(ri, self.rd(ri) - 1)
            cyc = 2
        elif 0x18 <= op <= 0x1F:                     # DEC Rn
            n = op & 7
            self.set_r(n, self.get_r(n) - 1)
        elif op == 0x20:                             # JB bit, rel
            baddr = self._fetch()
            rel = self._rel()
            if self.rd_bit(baddr):
                self.pc = rel
                cyc = 2
        elif op & 0x1F == 0x21:                      # AJMP variant already handled
            pass
        elif op == 0x22:                             # RET
            self.pc = self._pop16()
            cyc = 2
        elif op == 0x23:                             # RL A
            a = self.get_a()
            self.set_a(((a << 1) | (a >> 7)) & 0xFF)
        elif op == 0x24:                             # ADD A, #imm
            self._add(self._fetch(), 0)
        elif op == 0x25:                             # ADD A, direct
            self._add(self.rd(self._fetch()), 0)
        elif op in (0x26, 0x27):                     # ADD A, @Ri
            self._add(self.rd(self.get_r(op & 1)), 0)
            cyc = 2
        elif 0x28 <= op <= 0x2F:                     # ADD A, Rn
            self._add(self.get_r(op & 7), 0)
        elif op == 0x30:                             # JNB bit, rel
            baddr = self._fetch()
            rel = self._rel()
            if not self.rd_bit(baddr):
                self.pc = rel
                cyc = 2
        elif op == 0x32:                             # RETI
            self.pc = self._pop16()
            cyc = 2
        elif op == 0x33:                             # RLC A
            a = self.get_a()
            c = self.get_cy()
            self.set_cy((a >> 7) & 1)
            self.set_a(((a << 1) | c) & 0xFF)
        elif op == 0x34:
            self._add(self._fetch(), self.get_cy())
        elif op == 0x35:
            self._add(self.rd(self._fetch()), self.get_cy())
        elif op in (0x36, 0x37):
            self._add(self.rd(self.get_r(op & 1)), self.get_cy())
            cyc = 2
        elif 0x38 <= op <= 0x3F:
            self._add(self.get_r(op & 7), self.get_cy())
        elif op == 0x40:                             # JC rel
            rel = self._rel()
            if self.get_cy():
                self.pc = rel
                cyc = 2
        elif op == 0x42:                             # ORL direct, A
            addr = self._fetch()
            self.wr(addr, self.rd(addr) | self.get_a())
        elif op == 0x43:                             # ORL direct, #imm
            addr = self._fetch()
            imm = self._fetch()
            self.wr(addr, self.rd(addr) | imm)
        elif op == 0x44:
            self.set_a(self.get_a() | self._fetch())
        elif op == 0x45:
            self.set_a(self.get_a() | self.rd(self._fetch()))
        elif op in (0x46, 0x47):
            self.set_a(self.get_a() | self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0x48 <= op <= 0x4F:
            self.set_a(self.get_a() | self.get_r(op & 7))
        elif op == 0x50:                             # JNC rel
            rel = self._rel()
            if not self.get_cy():
                self.pc = rel
                cyc = 2
        elif op == 0x52:                             # ANL direct, A
            addr = self._fetch()
            self.wr(addr, self.rd(addr) & self.get_a())
        elif op == 0x53:                             # ANL direct, #imm
            addr = self._fetch()
            imm = self._fetch()
            self.wr(addr, self.rd(addr) & imm)
        elif op == 0x54:
            self.set_a(self.get_a() & self._fetch())
        elif op == 0x55:
            self.set_a(self.get_a() & self.rd(self._fetch()))
        elif op in (0x56, 0x57):
            self.set_a(self.get_a() & self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0x58 <= op <= 0x5F:
            self.set_a(self.get_a() & self.get_r(op & 7))
        elif op == 0x60:                             # JZ rel
            rel = self._rel()
            if self.get_a() == 0:
                self.pc = rel
                cyc = 2
        elif op == 0x62:                             # XRL direct, A
            addr = self._fetch()
            self.wr(addr, self.rd(addr) ^ self.get_a())
        elif op == 0x63:                             # XRL direct, #imm
            addr = self._fetch()
            imm = self._fetch()
            self.wr(addr, self.rd(addr) ^ imm)
        elif op == 0x64:
            self.set_a(self.get_a() ^ self._fetch())
        elif op == 0x65:
            self.set_a(self.get_a() ^ self.rd(self._fetch()))
        elif op in (0x66, 0x67):
            self.set_a(self.get_a() ^ self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0x68 <= op <= 0x6F:
            self.set_a(self.get_a() ^ self.get_r(op & 7))
        elif op == 0x70:                             # JNZ rel
            rel = self._rel()
            if self.get_a() != 0:
                self.pc = rel
                cyc = 2
        elif op == 0x72:                             # ORL C, bit
            baddr = self._fetch()
            self.set_cy(self.get_cy() | self.rd_bit(baddr))
        elif op == 0x73:                             # JMP @A+DPTR
            self.pc = (self.get_a() + self.get_dptr()) & 0xFFFF
            cyc = 2
        elif op == 0x74:                             # MOV A, #imm
            self.set_a(self._fetch())
        elif op == 0x75:                             # MOV direct, #imm
            addr = self._fetch()
            self.wr(addr, self._fetch())
        elif op in (0x76, 0x77):                     # MOV @Ri, #imm
            ri = self.get_r(op & 1)
            self.wr(ri, self._fetch())
            cyc = 2
        elif 0x78 <= op <= 0x7F:                     # MOV Rn, #imm
            self.set_r(op & 7, self._fetch())
        elif op == 0x80:                             # SJMP rel
            self.pc = self._rel()
            cyc = 2
            if self.pc == start_pc:
                self.halted = True
                self.stop_reason = "程序停在原地（SJMP $）"
        elif op == 0x82:                             # ANL C, bit
            baddr = self._fetch()
            self.set_cy(self.get_cy() & self.rd_bit(baddr))
        elif op == 0x83:                             # MOVC A, @A+PC
            addr = (self.pc + self.get_a()) & 0xFFFF
            self.set_a(self.flash[addr])
            cyc = 2
        elif op == 0x84:                             # DIV AB
            a, b = self.get_a(), self.get_b()
            if b == 0:
                self.set_ov(1)
            else:
                self.set_a(a // b)
                self.set_b(a % b)
                self.set_cy(0)
                self.set_ov(0)
            cyc = 4
        elif op == 0x85:                             # MOV direct, direct
            src = self._fetch()
            dst = self._fetch()
            self.wr(dst, self.rd(src))
            cyc = 2
        elif op in (0x86, 0x87):                     # MOV direct, @Ri
            dst = self._fetch()
            self.wr(dst, self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0x88 <= op <= 0x8F:                     # MOV direct, Rn
            dst = self._fetch()
            self.wr(dst, self.get_r(op & 7))
            cyc = 2
        elif op == 0x90:                             # MOV DPTR, #imm16
            self.set_dptr(self._fetch16())
            cyc = 2
        elif op == 0x92:                             # MOV bit, C
            self.wr_bit(self._fetch(), self.get_cy())
            cyc = 2
        elif op == 0x93:                             # MOVC A, @A+DPTR
            addr = (self.get_a() + self.get_dptr()) & 0xFFFF
            self.set_a(self.flash[addr])
            cyc = 2
        elif op == 0x94:
            self._subb(self._fetch())
        elif op == 0x95:
            self._subb(self.rd(self._fetch()))
        elif op in (0x96, 0x97):
            self._subb(self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0x98 <= op <= 0x9F:
            self._subb(self.get_r(op & 7))
        elif op == 0xA0:                             # ORL C, /bit
            baddr = self._fetch()
            self.set_cy(self.get_cy() | (1 - self.rd_bit(baddr)))
        elif op == 0xA2:                             # MOV C, bit
            self.set_cy(self.rd_bit(self._fetch()))
        elif op == 0xA3:                             # INC DPTR
            self.set_dptr((self.get_dptr() + 1) & 0xFFFF)
            cyc = 2
        elif op == 0xA4:                             # MUL AB
            res = self.get_a() * self.get_b()
            self.set_a(res & 0xFF)
            self.set_b((res >> 8) & 0xFF)
            self.set_cy(0)
            self.set_ov(1 if res > 0xFF else 0)
            cyc = 4
        elif op in (0xA6, 0xA7):                     # MOV @Ri, direct
            src = self._fetch()
            self.wr(self.get_r(op & 1), self.rd(src))
            cyc = 2
        elif 0xA8 <= op <= 0xAF:                     # MOV Rn, direct
            src = self._fetch()
            self.set_r(op & 7, self.rd(src))
            cyc = 2
        elif op == 0xB0:                             # ANL C, /bit
            baddr = self._fetch()
            self.set_cy(self.get_cy() & (1 - self.rd_bit(baddr)))
        elif op == 0xB2:                             # CPL bit
            baddr = self._fetch()
            self.wr_bit(baddr, 1 - self.rd_bit(baddr))
        elif op == 0xB3:                             # CPL C
            self.set_cy(1 - self.get_cy())
        elif op == 0xB4:                             # CJNE A, #imm, rel
            imm = self._fetch()
            rel = self._rel()
            a = self.get_a()
            self.set_cy(1 if a < imm else 0)
            if a != imm:
                self.pc = rel
                cyc = 2
        elif op == 0xB5:                             # CJNE A, direct, rel
            val = self.rd(self._fetch())
            rel = self._rel()
            a = self.get_a()
            self.set_cy(1 if a < val else 0)
            if a != val:
                self.pc = rel
                cyc = 2
        elif op in (0xB6, 0xB7):                     # CJNE @Ri, #imm, rel
            imm = self._fetch()
            rel = self._rel()
            val = self.rd(self.get_r(op & 1))
            self.set_cy(1 if val < imm else 0)
            if val != imm:
                self.pc = rel
                cyc = 2
        elif 0xB8 <= op <= 0xBF:                     # CJNE Rn, #imm, rel
            imm = self._fetch()
            rel = self._rel()
            val = self.get_r(op & 7)
            self.set_cy(1 if val < imm else 0)
            if val != imm:
                self.pc = rel
                cyc = 2
        elif op == 0xC0:                             # PUSH direct
            self._push(self.rd(self._fetch()))
            cyc = 2
        elif op == 0xC2:                             # CLR bit
            self.wr_bit(self._fetch(), 0)
        elif op == 0xC3:                             # CLR C
            self.set_cy(0)
        elif op == 0xC4:                             # SWAP A
            a = self.get_a()
            self.set_a(((a << 4) | (a >> 4)) & 0xFF)
        elif op == 0xC5:                             # XCH A, direct
            addr = self._fetch()
            v = self.rd(addr)
            self.wr(addr, self.get_a())
            self.set_a(v)
        elif op in (0xC6, 0xC7):                     # XCH A, @Ri
            ri = self.get_r(op & 1)
            v = self.rd(ri)
            self.wr(ri, self.get_a())
            self.set_a(v)
            cyc = 2
        elif 0xC8 <= op <= 0xCF:                     # XCH A, Rn
            n = op & 7
            v = self.get_r(n)
            self.set_r(n, self.get_a())
            self.set_a(v)
        elif op == 0xD0:                             # POP direct
            self.wr(self._fetch(), self._pop())
            cyc = 2
        elif op == 0xD2:                             # SETB bit
            self.wr_bit(self._fetch(), 1)
        elif op == 0xD3:                             # SETB C
            self.set_cy(1)
        elif op == 0xD4:                             # DA A
            a = self.get_a()
            if (a & 0x0F) > 9 or self.get_ac():
                a += 6
                if a > 0xFF:
                    self.set_cy(1)
                self.set_ac(1)
            if ((a >> 4) & 0x0F) > 9 or self.get_cy():
                a += 0x60
                if a > 0xFF:
                    self.set_cy(1)
            self.set_a(a)
        elif op == 0xD5:                             # DJNZ direct, rel
            addr = self._fetch()
            rel = self._rel()
            v = (self.rd(addr) - 1) & 0xFF
            self.wr(addr, v)
            if v:
                self.pc = rel
                cyc = 2
        elif op in (0xD6, 0xD7):                     # XCHD A, @Ri
            ri = self.get_r(op & 1)
            v = self.rd(ri)
            a = self.get_a()
            self.wr(ri, (v & 0xF0) | (a & 0x0F))
            self.set_a((a & 0xF0) | (v & 0x0F))
            cyc = 2
        elif 0xD8 <= op <= 0xDF:                     # DJNZ Rn, rel
            n = op & 7
            rel = self._rel()
            v = (self.get_r(n) - 1) & 0xFF
            self.set_r(n, v)
            if v:
                self.pc = rel
                cyc = 2
        elif op == 0xE0:                             # MOVX A, @DPTR
            dptr = self.get_dptr()
            self.set_a(self.xram[dptr] if dptr < len(self.xram) else 0xFF)
            cyc = 2
        elif op in (0xE2, 0xE3):                     # MOVX A, @Ri
            addr = self.get_r(op & 1)
            self.set_a(self.xram[addr] if addr < len(self.xram) else 0xFF)
            cyc = 2
        elif op == 0xE4:                             # CLR A
            self.set_a(0)
        elif op == 0xE5:                             # MOV A, direct
            self.set_a(self.rd(self._fetch()))
        elif op in (0xE6, 0xE7):                     # MOV A, @Ri
            self.set_a(self.rd(self.get_r(op & 1)))
            cyc = 2
        elif 0xE8 <= op <= 0xEF:                     # MOV A, Rn
            self.set_a(self.get_r(op & 7))
        elif op == 0xF0:                             # MOVX @DPTR, A
            dptr = self.get_dptr()
            if dptr < len(self.xram):
                self.xram[dptr] = self.get_a()
            cyc = 2
        elif op in (0xF2, 0xF3):                     # MOVX @Ri, A
            addr = self.get_r(op & 1)
            if addr < len(self.xram):
                self.xram[addr] = self.get_a()
            cyc = 2
        elif op == 0xF4:                             # CPL A
            self.set_a(~self.get_a())
        elif op == 0xF5:                             # MOV direct, A
            self.wr(self._fetch(), self.get_a())
        elif op in (0xF6, 0xF7):                     # MOV @Ri, A
            self.wr(self.get_r(op & 1), self.get_a())
            cyc = 2
        elif 0xF8 <= op <= 0xFF:                     # MOV Rn, A
            self.set_r(op & 7, self.get_a())
        else:
            raise SimError("未实现的指令 0x%02X @0x%04X" % (op, start_pc))

        if op == 0x98:                               # SUBB A,R0  (opcode 0x98 已被上面覆盖，不会到这里)
            pass
        self.cycles += cyc
        return cyc

    def _push(self, v: int) -> None:
        sp = (self.sfr[SFR_SP - 0x80] + 1) & 0xFF
        self.sfr[SFR_SP - 0x80] = sp
        self.iram[sp] = v & 0xFF

    def _pop(self) -> int:
        sp = self.sfr[SFR_SP - 0x80]
        v = self.iram[sp]
        self.sfr[SFR_SP - 0x80] = (sp - 1) & 0xFF
        return v

    def _push16(self, v: int) -> None:
        self._push((v >> 8) & 0xFF)
        self._push(v & 0xFF)

    def _pop16(self) -> int:
        lo = self._pop()
        hi = self._pop()
        return (hi << 8) | lo

    # ------------------------------------------------------------------
    def run(self, max_cycles: int = 20_000_000, max_instructions: int = 5_000_000) -> str:
        steps = 0
        try:
            while not self.halted and self.cycles < max_cycles and steps < max_instructions:
                self.step()
                steps += 1
        except SimError as exc:
            self.stop_reason = str(exc)
        if not self.halted and self.cycles >= max_cycles:
            self.stop_reason = "达到最大仿真周期数"
        return self.output.decode("utf-8", errors="replace")
