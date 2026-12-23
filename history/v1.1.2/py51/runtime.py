"""8051 运行时（虚拟机解释器 + 启动代码 + 外设驱动）的汇编生成器。

生成结构::

    0x0000  LJMP start
    0x0030  start: 初始化 SP/PSW/AUXR/串口/XRAM → vm_loop
            vm_loop: 取指 → 跳转表分发到各 opcode 处理程序
    其后紧接编译器生成的字节码（由 pipeline 拼接）
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from . import bytecode as bc
from .asm8051 import Assembler, AsmResult
from .devices import Device


# ---------------------------------------------------------------------------
# 串口 / 延时参数计算
# ---------------------------------------------------------------------------
@dataclass
class UartParams:
    mode: str            # "classic"（STC89/90，Timer1 模式2）或 "1t"（Timer1 模式0 16 位自动重装）
    th1: int
    tl1: int
    smod: int
    auxr: int
    actual_baud: float
    error: float


def compute_uart(device: Device, clock_hz: float, baud: int) -> Optional[UartParams]:
    if device.uarts <= 0:
        return None
    if device.mhz_12t:
        best = None
        for smod in (1, 0):
            div = 192.0 if smod else 384.0
            for th1 in range(1, 256):
                actual = clock_hz / (div * (256 - th1))
                err = abs(actual - baud) / baud
                if best is None or err < best.error:
                    best = UartParams("classic", th1, th1, smod, 0x02, actual, err)
        assert best is not None
        if best.error > 0.05:
            # 列出最接近的可用波特率
            options = sorted({int(round(clock_hz / (div * (256 - th1))))
                              for smod in (0, 1) for div in (384.0, 192.0)
                              for th1 in (0xFD, 0xFA, 0xF4, 0xE8, 0xF3, 0xFF)})
            raise ValueError(
                "%s 在 %.4g MHz 时钟下无法生成 %d bps（最接近为 %d bps，误差 %.1f%%）。"
                "12T 内核（STC89/90）请改用 9600/19200/38400/57600 等波特率，或把时钟提高到 22.1184 MHz。"
                % (device.name, clock_hz / 1e6, baud, round(best.actual_baud), best.error * 100))
        return best
    reload_val = 65536 - int(round(clock_hz / (4.0 * baud)))
    if not 0 <= reload_val <= 0xFFFF:
        raise ValueError("%s 在 %.4g MHz 下无法生成 %d bps（超出定时器范围）" % (device.name, clock_hz / 1e6, baud))
    actual = clock_hz / (4.0 * (65536 - reload_val))
    err = abs(actual - baud) / baud
    if err > 0.05:
        raise ValueError("%s 在 %.4g MHz 下生成 %d bps 的误差达 %.1f%%，请降低波特率或调整时钟"
                         % (device.name, clock_hz / 1e6, baud, err * 100))
    return UartParams("1t", (reload_val >> 8) & 0xFF, reload_val & 0xFF, 0, 0x40, actual, err)


def delay_constants(device: Device, clock_hz: float) -> Tuple[int, int, float]:
    """返回 (1ms 循环次数, 1us 内层循环次数, 每毫秒机器周期数)。"""
    f_mc = clock_hz / 12.0 if device.mhz_12t else clock_hz
    ms_count = int(round(f_mc / 1000.0 / 5.0))
    ms_count = max(1, min(65535, ms_count))
    us_inner = int(round((f_mc / 1e6 - 5.0) / 6.0))
    us_inner = max(0, min(255, us_inner))
    return ms_count, us_inner, f_mc / 1000.0


# ---------------------------------------------------------------------------
# 运行时汇编模板
# ---------------------------------------------------------------------------
_RUNTIME = r"""
        ORG     0x0000
        LJMP    start

        ORG     0x0030

; ===================== 启动代码 =====================
start:
        MOV     SP, #0x7F
        MOV     PSW, #0x00
        MOV     IE, #0x00
        MOV     AUXR, #0x{auxr:02X}
        LCALL   uart_init
        MOV     DPTR, #0x0000
{zero_code}
        MOV     sp_lo, #0x{stack_lo:02X}
        MOV     sp_hi, #0x{stack_hi:02X}
        MOV     pc_lo, #LOW({main_entry})
        MOV     pc_hi, #HIGH({main_entry})
        LJMP    vm_loop

; ===================== 串口初始化 =====================
uart_init:
        MOV     SCON, #0x50
{uart_init_body}
        SETB    TI
        RET

; 发送一个字节：A = 数据
uart_putc:
        JNB     TI, uart_putc
        CLR     TI
        MOV     SBUF, A
        RET

; XRAM 清零循环：R7 = 次数（0 表示 256 次）
zero_lp:
        CLR     A
        MOVX    @DPTR, A
        INC     DPTR
        DJNZ    R7, zero_lp
        RET

; ===================== 虚拟机主循环 =====================
vm_loop:
        MOV     DPL, pc_lo
        MOV     DPH, pc_hi
        CLR     A
        MOVC    A, @A+DPTR
        INC     DPTR
        MOV     R7, A
        MOV     A, DPL
        MOV     pc_lo, A
        MOV     A, DPH
        MOV     pc_hi, A
        MOV     A, R7
        MOV     B, #3
        MUL     AB
        MOV     DPTR, #op_tab
        JMP     @A+DPTR

op_tab:
        LJMP    op_halt
        LJMP    op_push_imm
        LJMP    op_push_var
        LJMP    op_pop_var
        LJMP    op_dup
        LJMP    op_drop
        LJMP    op_add
        LJMP    op_sub
        LJMP    op_mul
        LJMP    op_div
        LJMP    op_mod
        LJMP    op_and
        LJMP    op_or
        LJMP    op_xor
        LJMP    op_shl
        LJMP    op_shr
        LJMP    op_neg
        LJMP    op_not
        LJMP    op_inv
        LJMP    op_lt
        LJMP    op_le
        LJMP    op_gt
        LJMP    op_ge
        LJMP    op_eq
        LJMP    op_ne
        LJMP    op_jmp
        LJMP    op_jz
        LJMP    op_jnz
        LJMP    op_call
        LJMP    op_ret
        LJMP    op_print_str
        LJMP    op_print_int
        LJMP    op_print_char
        LJMP    op_print_nl
        LJMP    op_delay_ms
        LJMP    op_delay_us
        LJMP    op_pin_write
        LJMP    op_pin_read
        LJMP    op_uart_write
        LJMP    op_uart_read
        LJMP    op_tload8
        LJMP    op_tload16
        LJMP    op_load8
        LJMP    op_store8
        LJMP    op_push_taddr

; ===================== 基础子程序 =====================
; 取 1 字节到 A，pc++
fetch8:
        MOV     DPL, pc_lo
        MOV     DPH, pc_hi
        CLR     A
        MOVC    A, @A+DPTR
        INC     DPTR
        MOV     R7, A
        MOV     A, DPL
        MOV     pc_lo, A
        MOV     A, DPH
        MOV     pc_hi, A
        MOV     A, R7
        RET

; 取 2 字节到 t2(低) t3(高)，pc+=2
fetch16:
        LCALL   fetch8
        MOV     t2, A
        LCALL   fetch8
        MOV     t3, A
        RET

; 压栈 (val_lo, val_hi)
push:
        MOV     DPL, sp_lo
        MOV     DPH, sp_hi
        MOV     A, val_lo
        MOVX    @DPTR, A
        INC     DPTR
        MOV     A, val_hi
        MOVX    @DPTR, A
        INC     DPTR
        MOV     A, DPL
        MOV     sp_lo, A
        MOV     A, DPH
        MOV     sp_hi, A
        RET

; 弹栈到 (val_lo, val_hi)
pop:
        MOV     A, sp_lo
        CLR     C
        SUBB    A, #2
        MOV     sp_lo, A
        MOV     A, sp_hi
        SUBB    A, #0
        MOV     sp_hi, A
        MOV     DPL, sp_lo
        MOV     DPH, sp_hi
        MOVX    A, @DPTR
        MOV     val_lo, A
        INC     DPTR
        MOVX    A, @DPTR
        MOV     val_hi, A
        RET

; 弹两个操作数：val = 次栈顶(a)，b = 栈顶(b)
pop2:
        LCALL   pop
        MOV     b_lo, val_lo
        MOV     b_hi, val_hi
        LCALL   pop
        RET

; 压入 0
push_zero:
        MOV     val_lo, #0
        MOV     val_hi, #0
        LCALL   push
        RET

; val = -val
neg_val:
        MOV     A, val_lo
        CPL     A
        ADD     A, #1
        MOV     val_lo, A
        MOV     A, val_hi
        CPL     A
        ADDC    A, #0
        MOV     val_hi, A
        RET

; 有符号比较：val(a) 与 b 比较，结果 rel：0=a<b, 1=a==b, 2=a>b
rel16:
        MOV     A, val_hi
        XRL     A, b_hi
        JNB     ACC7, rel_uns
        MOV     A, val_hi
        ANL     A, #0x80
        JZ      rel_gt
        SJMP    rel_lt
rel_uns:
        MOV     A, val_lo
        CLR     C
        SUBB    A, b_lo
        MOV     A, val_hi
        SUBB    A, b_hi
        JC      rel_lt
        MOV     A, val_lo
        XRL     A, b_lo
        JNZ     rel_gt
        MOV     A, val_hi
        XRL     A, b_hi
        JNZ     rel_gt
rel_eq:
        MOV     rel, #1
        RET
rel_lt:
        MOV     rel, #0
        RET
rel_gt:
        MOV     rel, #2
        RET

; 无符号除法：val / b → 商 val，余数 t0(低) t1(高)
udivmod:
        MOV     R6, b_lo
        MOV     R7, b_hi
        MOV     R2, #0
        MOV     R3, #0
        MOV     R4, val_lo
        MOV     R5, val_hi
        MOV     B, #16
ud_lp:
        CLR     C
        MOV     A, R4
        RLC     A
        MOV     R4, A
        MOV     A, R5
        RLC     A
        MOV     R5, A
        MOV     A, R2
        RLC     A
        MOV     R2, A
        MOV     A, R3
        RLC     A
        MOV     R3, A
        CLR     C
        MOV     A, R2
        SUBB    A, R6
        MOV     t3, A
        MOV     A, R3
        SUBB    A, R7
        JC      ud_nosub
        MOV     R3, A
        MOV     R2, t3
        INC     R4
ud_nosub:
        DJNZ    B, ud_lp
        MOV     val_lo, R4
        MOV     val_hi, R5
        MOV     t0, R2
        MOV     t1, R3
        RET

; 有符号除法：val / b → 商 val，余数 t0 t1；t2 bit0=商负, bit1=余数负
sdivmod:
        MOV     s0, b_lo
        MOV     s1, b_hi
        MOV     t2, #0
        MOV     A, val_hi
        ANL     A, #0x80
        JZ      sd_a_pos
        MOV     t2, #0x03
        LCALL   neg_val
sd_a_pos:
        MOV     A, b_hi
        ANL     A, #0x80
        JZ      sd_b_pos
        XRL     t2, #0x01
        MOV     A, b_lo
        CPL     A
        ADD     A, #1
        MOV     b_lo, A
        MOV     A, b_hi
        CPL     A
        ADDC    A, #0
        MOV     b_hi, A
sd_b_pos:
        LCALL   udivmod
        MOV     A, t2
        ANL     A, #0x02
        JZ      sd_q
        MOV     A, t0
        CPL     A
        ADD     A, #1
        MOV     t0, A
        MOV     A, t1
        CPL     A
        ADDC    A, #0
        MOV     t1, A
sd_q:
        MOV     A, t2
        ANL     A, #0x01
        JZ      sd_done
        LCALL   neg_val
        ; 余数非 0 时按 Python 语义向下取整：q -= 1, r += b(原值)
        MOV     A, t0
        ORL     A, t1
        JZ      sd_done
        MOV     A, val_lo
        CLR     C
        SUBB    A, #1
        MOV     val_lo, A
        MOV     A, val_hi
        SUBB    A, #0
        MOV     val_hi, A
        MOV     A, t0
        ADD     A, s0
        MOV     t0, A
        MOV     A, t1
        ADDC    A, s1
        MOV     t1, A
sd_done:
        RET

; ===================== 指令处理程序 =====================
op_halt:
        SJMP    op_halt

op_push_imm:
        LCALL   fetch16
        MOV     val_lo, t2
        MOV     val_hi, t3
        LCALL   push
        LJMP    vm_loop

op_push_var:
        LCALL   fetch16
        MOV     DPL, t2
        MOV     DPH, t3
        MOVX    A, @DPTR
        MOV     val_lo, A
        INC     DPTR
        MOVX    A, @DPTR
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_pop_var:
        LCALL   fetch16
        LCALL   pop
        MOV     DPL, t2
        MOV     DPH, t3
        MOV     A, val_lo
        MOVX    @DPTR, A
        INC     DPTR
        MOV     A, val_hi
        MOVX    @DPTR, A
        LJMP    vm_loop

op_dup:
        MOV     A, sp_lo
        CLR     C
        SUBB    A, #2
        MOV     DPL, A
        MOV     A, sp_hi
        SUBB    A, #0
        MOV     DPH, A
        MOVX    A, @DPTR
        MOV     val_lo, A
        INC     DPTR
        MOVX    A, @DPTR
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_drop:
        MOV     A, sp_lo
        CLR     C
        SUBB    A, #2
        MOV     sp_lo, A
        MOV     A, sp_hi
        SUBB    A, #0
        MOV     sp_hi, A
        LJMP    vm_loop

op_add:
        LCALL   pop2
        MOV     A, val_lo
        ADD     A, b_lo
        MOV     val_lo, A
        MOV     A, val_hi
        ADDC    A, b_hi
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_sub:
        LCALL   pop2
        MOV     A, val_lo
        CLR     C
        SUBB    A, b_lo
        MOV     val_lo, A
        MOV     A, val_hi
        SUBB    A, b_hi
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_mul:
        LCALL   pop2
        MOV     A, val_lo
        MOV     B, b_lo
        MUL     AB
        MOV     t0, A
        MOV     t1, B
        MOV     A, val_lo
        MOV     B, b_hi
        MUL     AB
        ADD     A, t1
        MOV     t1, A
        MOV     A, val_hi
        MOV     B, b_lo
        MUL     AB
        ADD     A, t1
        MOV     val_hi, A
        MOV     val_lo, t0
        LCALL   push
        LJMP    vm_loop

op_div:
        LCALL   pop2
        MOV     A, b_lo
        ORL     A, b_hi
        JNZ     div_ok
        MOV     val_lo, #0xFF
        MOV     val_hi, #0x7F
        LCALL   push
        LJMP    vm_loop
div_ok:
        LCALL   sdivmod
        LCALL   push
        LJMP    vm_loop

op_mod:
        LCALL   pop2
        MOV     A, b_lo
        ORL     A, b_hi
        JNZ     mod_ok
        MOV     val_lo, #0
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop
mod_ok:
        LCALL   sdivmod
        MOV     val_lo, t0
        MOV     val_hi, t1
        LCALL   push
        LJMP    vm_loop

op_and:
        LCALL   pop2
        MOV     A, val_lo
        ANL     A, b_lo
        MOV     val_lo, A
        MOV     A, val_hi
        ANL     A, b_hi
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_or:
        LCALL   pop2
        MOV     A, val_lo
        ORL     A, b_lo
        MOV     val_lo, A
        MOV     A, val_hi
        ORL     A, b_hi
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_xor:
        LCALL   pop2
        MOV     A, val_lo
        XRL     A, b_lo
        MOV     val_lo, A
        MOV     A, val_hi
        XRL     A, b_hi
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_shl:
        LCALL   pop2
        MOV     A, b_hi
        JNZ     shl_zero
        MOV     A, b_lo
        JZ      shl_done
shl_lp:
        CLR     C
        MOV     A, val_lo
        RLC     A
        MOV     val_lo, A
        MOV     A, val_hi
        RLC     A
        MOV     val_hi, A
        DJNZ    b_lo, shl_lp
        SJMP    shl_done
shl_zero:
        MOV     val_lo, #0
        MOV     val_hi, #0
shl_done:
        LCALL   push
        LJMP    vm_loop

op_shr:
        LCALL   pop2
        MOV     A, b_hi
        JNZ     shr_far
        MOV     A, b_lo
        JZ      shr_done
shr_lp:
        MOV     A, val_hi
        MOV     C, ACC7
        RRC     A
        MOV     val_hi, A
        MOV     A, val_lo
        RRC     A
        MOV     val_lo, A
        DJNZ    b_lo, shr_lp
        SJMP    shr_done
shr_far:
        MOV     A, val_hi
        ANL     A, #0x80
        JZ      shr_zero
        MOV     val_lo, #0xFF
        MOV     val_hi, #0xFF
        SJMP    shr_done
shr_zero:
        MOV     val_lo, #0
        MOV     val_hi, #0
shr_done:
        LCALL   push
        LJMP    vm_loop

op_neg:
        LCALL   pop
        LCALL   neg_val
        LCALL   push
        LJMP    vm_loop

op_inv:
        LCALL   pop
        MOV     A, val_lo
        CPL     A
        MOV     val_lo, A
        MOV     A, val_hi
        CPL     A
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

op_not:
        LCALL   pop
        MOV     A, val_lo
        ORL     A, val_hi
        JZ      not_one
        MOV     val_lo, #0
        MOV     val_hi, #0
        SJMP    not_done
not_one:
        MOV     val_lo, #1
        MOV     val_hi, #0
not_done:
        LCALL   push
        LJMP    vm_loop

cmp_true:
        MOV     val_lo, #1
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

cmp_false:
        MOV     val_lo, #0
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

op_lt:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        JZ      cmp_true
        SJMP    cmp_false

op_le:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        CJNE    A, #2, cmp_true
        SJMP    cmp_false

op_gt:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        CJNE    A, #2, cmp_false
        SJMP    cmp_true

op_ge:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        JZ      cmp_false
        SJMP    cmp_true

op_eq:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        CJNE    A, #1, cmp_false
        SJMP    cmp_true

op_ne:
        LCALL   pop2
        LCALL   rel16
        MOV     A, rel
        CJNE    A, #1, cmp_true
        SJMP    cmp_false

op_jmp:
        LCALL   fetch16
        MOV     pc_lo, t2
        MOV     pc_hi, t3
        LJMP    vm_loop

op_jz:
        LCALL   fetch16
        LCALL   pop
        MOV     A, val_lo
        ORL     A, val_hi
        JNZ     jz_skip
        MOV     pc_lo, t2
        MOV     pc_hi, t3
jz_skip:
        LJMP    vm_loop

op_jnz:
        LCALL   fetch16
        LCALL   pop
        MOV     A, val_lo
        ORL     A, val_hi
        JZ      jnz_skip
        MOV     pc_lo, t2
        MOV     pc_hi, t3
jnz_skip:
        LJMP    vm_loop

op_call:
        LCALL   fetch16
        MOV     A, pc_hi
        PUSH    ACC
        MOV     A, pc_lo
        PUSH    ACC
        MOV     pc_lo, t2
        MOV     pc_hi, t3
        LJMP    vm_loop

op_ret:
        POP     ACC
        MOV     pc_lo, A
        POP     ACC
        MOV     pc_hi, A
        LJMP    vm_loop

; 打印字符串：内联在字节码中的 len + 字节
op_print_str:
        LCALL   fetch16
        MOV     DPL, pc_lo
        MOV     DPH, pc_hi
ps2_lp:
        MOV     A, t2
        ORL     A, t3
        JZ      ps2_done
        CLR     A
        MOVC    A, @A+DPTR
        INC     DPTR
        LCALL   uart_putc
        MOV     A, t2
        CLR     C
        SUBB    A, #1
        MOV     t2, A
        MOV     A, t3
        SUBB    A, #0
        MOV     t3, A
        SJMP    ps2_lp
ps2_done:
        MOV     A, DPL
        MOV     pc_lo, A
        MOV     A, DPH
        MOV     pc_hi, A
        LJMP    vm_loop

op_print_int:
        LCALL   pop
        LCALL   print_s16
        LJMP    vm_loop

op_print_char:
        LCALL   pop
        MOV     A, val_lo
        LCALL   uart_putc
        LJMP    vm_loop

op_print_nl:
        MOV     A, #10
        LCALL   uart_putc
        LJMP    vm_loop

; 有符号十进制打印 val
print_s16:
        MOV     A, val_hi
        ANL     A, #0x80
        JZ      ps_pos
        MOV     A, #'-'
        LCALL   uart_putc
        LCALL   neg_val
ps_pos:
        MOV     cnt, #0
        MOV     b_lo, #10
        MOV     b_hi, #0
ps_lp:
        LCALL   udivmod
        MOV     A, t0
        ADD     A, #'0'
        PUSH    ACC
        INC     cnt
        MOV     A, val_lo
        ORL     A, val_hi
        JNZ     ps_lp
ps_out:
        POP     ACC
        LCALL   uart_putc
        DJNZ    cnt, ps_out
        RET

; ===================== 延时 =====================
op_delay_ms:
        LCALL   pop
        LCALL   delay_ms
        LCALL   push_zero
        LJMP    vm_loop

op_delay_us:
        LCALL   pop
        LCALL   delay_us
        LCALL   push_zero
        LJMP    vm_loop

; val = 毫秒数
delay_ms:
        MOV     A, val_lo
        ORL     A, val_hi
        JZ      dm_done
dm_outer:
        MOV     R4, #0x{ms_hi:02X}
        MOV     R5, #0x{ms_lo:02X}
dl1:
        NOP
        NOP
        DEC     R5
        CJNE    R5, #0xFF, dl1
        DEC     R4
        MOV     A, R4
        CJNE    A, #0xFF, dl1
        MOV     A, val_lo
        CLR     C
        SUBB    A, #1
        MOV     val_lo, A
        MOV     A, val_hi
        SUBB    A, #0
        MOV     val_hi, A
        MOV     A, val_lo
        ORL     A, val_hi
        JNZ     dm_outer
dm_done:
        RET

; val_lo = 微秒数（0..255，近似）
delay_us:
        MOV     A, val_lo
        JZ      du_done
du_outer:
        MOV     R5, #0x{us_inner:02X}
        MOV     A, R5
        JZ      du_dec
du_inner:
        NOP
        NOP
        NOP
        NOP
        DJNZ    R5, du_inner
du_dec:
        DEC     val_lo
        MOV     A, val_lo
        JNZ     du_outer
du_done:
        RET

; ===================== 引脚读写 =====================
; 写引脚：val = 引脚号 (port*8+bit)，b_lo = 值
op_pin_write:
        LCALL   pop2
        MOV     A, val_lo
        ANL     A, #0x07
        MOV     R3, A
        MOV     A, val_lo
        SWAP    A
        RL      A
        ANL     A, #0x0F
        MOV     R2, A
        MOV     R5, #1
        MOV     A, R3
        JZ      pw_mask_done
pw_mask_lp:
        MOV     A, R5
        RL      A
        MOV     R5, A
        DJNZ    R3, pw_mask_lp
pw_mask_done:
        MOV     A, b_lo
        MOV     R4, A
        MOV     A, R2
        MOV     B, #3
        MUL     AB
        MOV     DPTR, #pw_tab
        JMP     @A+DPTR

pw_tab:
        LJMP    pw0
        LJMP    pw1
        LJMP    pw2
        LJMP    pw3
        LJMP    pw4
        LJMP    pw5
        LJMP    pw6
        LJMP    pw7
{pw_code}

; 读引脚：val = 引脚号 → 结果压栈
op_pin_read:
        LCALL   pop
        MOV     A, val_lo
        ANL     A, #0x07
        MOV     R3, A
        MOV     A, val_lo
        SWAP    A
        RL      A
        ANL     A, #0x0F
        MOV     R2, A
        MOV     R5, #1
        MOV     A, R3
        JZ      pr_mask_done
pr_mask_lp:
        MOV     A, R5
        RL      A
        MOV     R5, A
        DJNZ    R3, pr_mask_lp
pr_mask_done:
        MOV     A, R2
        MOV     B, #3
        MUL     AB
        MOV     DPTR, #pr_tab
        JMP     @A+DPTR
pr_tab:
        LJMP    pr0
        LJMP    pr1
        LJMP    pr2
        LJMP    pr3
        LJMP    pr4
        LJMP    pr5
        LJMP    pr6
        LJMP    pr7
{pr_code}
pr_eval:
        ANL     A, R5
        JZ      pr_zero
        MOV     val_lo, #1
        SJMP    pr_push
pr_zero:
        MOV     val_lo, #0
pr_push:
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

; ===================== 串口读写 =====================
op_uart_write:
        LCALL   pop
        MOV     A, val_lo
        LCALL   uart_putc
        LCALL   push_zero
        LJMP    vm_loop

op_uart_read:
        JNB     RI, op_uart_read
        CLR     RI
        MOV     A, SBUF
        MOV     val_lo, A
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

; ===================== 常量表 / 字节数组访问 =====================
; 从 Flash 常量表读取 1 字节：栈 [基址, 下标] -> 字节
op_tload8:
        LCALL   pop
        MOV     b_lo, val_lo
        MOV     b_hi, val_hi
        LCALL   pop
        MOV     A, val_lo
        ADD     A, b_lo
        MOV     DPL, A
        MOV     A, val_hi
        ADDC    A, b_hi
        MOV     DPH, A
        CLR     A
        MOVC    A, @A+DPTR
        MOV     val_lo, A
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

; 从 Flash 常量表读取 1 个字（小端 16 位）：栈 [基址, 下标] -> 值
op_tload16:
        LCALL   pop
        MOV     A, val_lo
        ADD     A, val_lo
        MOV     b_lo, A
        MOV     A, val_hi
        RLC     A
        MOV     b_hi, A
        LCALL   pop
        MOV     A, val_lo
        ADD     A, b_lo
        MOV     DPL, A
        MOV     A, val_hi
        ADDC    A, b_hi
        MOV     DPH, A
        CLR     A
        MOVC    A, @A+DPTR
        MOV     b_lo, A
        INC     DPTR
        CLR     A
        MOVC    A, @A+DPTR
        MOV     val_lo, b_lo
        MOV     val_hi, A
        LCALL   push
        LJMP    vm_loop

; 读取 XRAM 字节数组：栈 [数组基址, 下标] -> 字节
op_load8:
        LCALL   pop
        MOV     b_lo, val_lo
        MOV     b_hi, val_hi
        LCALL   pop
        MOV     A, val_lo
        ADD     A, b_lo
        MOV     DPL, A
        MOV     A, val_hi
        ADDC    A, b_hi
        MOV     DPH, A
        MOVX    A, @DPTR
        MOV     val_lo, A
        MOV     val_hi, #0
        LCALL   push
        LJMP    vm_loop

; 写入 XRAM 字节数组：栈 [数组基址, 下标, 值] -> 无
op_store8:
        LCALL   pop
        MOV     R4, val_lo
        LCALL   pop
        MOV     b_lo, val_lo
        MOV     b_hi, val_hi
        LCALL   pop
        MOV     A, val_lo
        ADD     A, b_lo
        MOV     DPL, A
        MOV     A, val_hi
        ADDC    A, b_hi
        MOV     DPH, A
        MOV     A, R4
        MOVX    @DPTR, A
        LJMP    vm_loop

; 压入紧随其后的内联常量表地址，并跳过表数据
op_push_taddr:
        LCALL   fetch16
        MOV     val_lo, pc_lo
        MOV     val_hi, pc_hi
        LCALL   push
        MOV     A, pc_lo
        ADD     A, t2
        MOV     pc_lo, A
        MOV     A, pc_hi
        ADDC    A, t3
        MOV     pc_hi, A
        LJMP    vm_loop

; ===================== 数据区 =====================
sp_lo   EQU     0x30
sp_hi   EQU     0x31
pc_lo   EQU     0x32
pc_hi   EQU     0x33
val_lo  EQU     0x34
val_hi  EQU     0x35
b_lo    EQU     0x36
b_hi    EQU     0x37
t0      EQU     0x38
t1      EQU     0x39
t2      EQU     0x3A
t3      EQU     0x3B
rel     EQU     0x3C
cnt     EQU     0x3E
s0      EQU     0x40
s1      EQU     0x41

; ===================== SFR 定义 =====================
ACC     EQU     0xE0
B       EQU     0xF0
PSW     EQU     0xD0
SP      EQU     0x81
DPL     EQU     0x82
DPH     EQU     0x83
PCON    EQU     0x87
TCON    EQU     0x88
TMOD    EQU     0x89
TL0     EQU     0x8A
TL1     EQU     0x8B
TH0     EQU     0x8C
TH1     EQU     0x8D
AUXR    EQU     0x8E
P0      EQU     0x80
P1      EQU     0x90
P2      EQU     0xA0
P3      EQU     0xB0
P4      EQU     0xC0
P5      EQU     0xC8
P6      EQU     0xD8
P7      EQU     0xE8
SCON    EQU     0x98
SBUF    EQU     0x99
IE      EQU     0xA8
IP      EQU     0xB8
TI      EQU     0x99
RI      EQU     0x98
TR1     EQU     0x8E
ACC7    EQU     0xE7
"""

_PORT_NAMES = ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7"]


def _zero_code(count: int) -> str:
    lines = []
    lo = count & 0xFF
    hi = (count >> 8) & 0xFF
    if count <= 256:
        lines.append("        MOV     R7, #0x%02X" % lo)
        lines.append("        LCALL   zero_lp")
    else:
        if lo:
            lines.append("        MOV     R7, #0x%02X" % lo)
            lines.append("        LCALL   zero_lp")
        if hi:
            lines.append("        MOV     R6, #0x%02X" % hi)
            lines.append("zh_lp:")
            lines.append("        MOV     R7, #0x00")
            lines.append("        LCALL   zero_lp")
            lines.append("        DJNZ    R6, zh_lp")
    return "\n".join(lines)


def _uart_init_body(uart: Optional[UartParams]) -> str:
    if uart is None:
        return "        RET"
    if uart.mode == "classic":
        return "\n".join([
            "        MOV     TMOD, #0x20",
            "        MOV     PCON, #0x%02X" % (0x80 if uart.smod else 0x00),
            "        MOV     TH1, #0x%02X" % uart.th1,
            "        MOV     TL1, #0x%02X" % uart.th1,
            "        SETB    TR1",
        ])
    return "\n".join([
        "        MOV     AUXR, #0x40",
        "        MOV     TMOD, #0x00",
        "        MOV     TL1, #0x%02X" % uart.tl1,
        "        MOV     TH1, #0x%02X" % uart.th1,
        "        SETB    TR1",
    ])


def _pin_code() -> Tuple[str, str]:
    pw = []
    for i, port in enumerate(_PORT_NAMES):
        pw.append("pw%d:" % i)
        pw.append("        MOV     A, R5")
        pw.append("        MOV     R6, A")
        pw.append("        MOV     A, R4")
        pw.append("        JZ      pw%d_c" % i)
        pw.append("        MOV     A, %s" % port)
        pw.append("        ORL     A, R6")
        pw.append("        MOV     %s, A" % port)
        pw.append("        LJMP    vm_loop")
        pw.append("pw%d_c:" % i)
        pw.append("        MOV     A, R6")
        pw.append("        CPL     A")
        pw.append("        ANL     A, %s" % port)
        pw.append("        MOV     %s, A" % port)
        pw.append("        LJMP    vm_loop")
    pr = []
    for i, port in enumerate(_PORT_NAMES):
        pr.append("pr%d:" % i)
        pr.append("        MOV     A, %s" % port)
        pr.append("        LJMP    pr_eval")
    return "\n".join(pw), "\n".join(pr)


@dataclass
class RuntimeBuild:
    asm: str
    result: AsmResult
    size: int
    uart: Optional[UartParams]
    ms_count: int
    us_inner: int
    code_base: int


def build_runtime(device: Device, clock_hz: float, baud: int, xram_used: int,
                  main_offset: int = 0, _known_size: Optional[int] = None) -> RuntimeBuild:
    """汇编运行时。返回 RuntimeBuild，其中 code_base 为字节码应放置的起始地址。"""
    uart = compute_uart(device, clock_hz, baud)
    ms_count, us_inner, _ = delay_constants(device, clock_hz)
    pw_code, pr_code = _pin_code()
    zero_count = max(2, min(device.xram, max(xram_used, 2)))
    stack_addr = max(xram_used, 2)
    auxr = uart.auxr if uart is not None else (0x02 if device.mhz_12t else 0x40)

    def render(main_entry: int) -> str:
        return _RUNTIME.format(
            auxr=auxr,
            zero_code=_zero_code(zero_count),
            stack_lo=stack_addr & 0xFF,
            stack_hi=(stack_addr >> 8) & 0xFF,
            main_entry=main_entry,
            uart_init_body=_uart_init_body(uart),
            ms_hi=(ms_count >> 8) & 0xFF,
            ms_lo=ms_count & 0xFF,
            us_inner=us_inner,
            pw_code=pw_code,
            pr_code=pr_code,
        )

    asm1 = render(0)
    res1 = Assembler(0).assemble(asm1)
    code_base = _known_size if _known_size is not None else len(res1.image)
    # 对齐到偶数地址，便于阅读
    if code_base % 2:
        code_base += 1
    main_entry = code_base + main_offset
    asm2 = render(main_entry)
    res2 = Assembler(0).assemble(asm2)
    if len(res2.image) > code_base:
        # 极端情况下重算一次
        code_base = len(res2.image)
        if code_base % 2:
            code_base += 1
        main_entry = code_base + main_offset
        asm2 = render(main_entry)
        res2 = Assembler(0).assemble(asm2)
    image = bytearray(res2.image)
    if len(image) < code_base:
        image.extend(b"\x00" * (code_base - len(image)))
    return RuntimeBuild(asm=asm2, result=res2, size=len(res2.image), uart=uart,
                        ms_count=ms_count, us_inner=us_inner, code_base=code_base)
