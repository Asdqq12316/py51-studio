"""编译流水线：Python 源码 → 字节码 → 运行时 + 字节码 → Intel HEX。"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import bytecode as bc
from .compiler import CompileError, CompiledProgram, compile_source
from .devices import Device, get as get_device
from .hexfile import to_ihex
from .runtime import RuntimeBuild, build_runtime, compute_uart
from .sim8051 import Sim8051


class BuildError(Exception):
    pass


@dataclass
class BuildResult:
    device: Device
    clock_hz: float
    baud: int
    backend: str
    image: bytearray
    hex_text: str
    runtime_size: int
    bytecode_size: int
    code_size: int
    code_limit: int
    xram_used: int
    xram_limit: int
    globals: Dict[str, int]
    functions: Dict[str, int]
    actual_baud: float = 0.0
    baud_error: float = 0.0
    warnings: List[str] = field(default_factory=list)
    runtime_asm: str = ""
    bytecode_asm: List[str] = field(default_factory=list)
    artifacts: Dict[str, str] = field(default_factory=dict)

    @property
    def flash_usage_pct(self) -> float:
        return 100.0 * self.code_size / self.code_limit if self.code_limit else 0.0

    @property
    def ram_usage_pct(self) -> float:
        return 100.0 * self.xram_used / self.xram_limit if self.xram_limit else 0.0


def default_baud(device: Device) -> int:
    return 9600 if device.mhz_12t else 115200


def build_vm(source: str, device: Device, clock_hz: Optional[float] = None,
             baud: Optional[int] = None, keep_asm: bool = False) -> BuildResult:
    if not device.supported:
        core_desc = "80251" if device.core == "251" else device.core
        raise BuildError("%s 是 %s 内核（非 8051），无法使用 8051 指令集编译。请在芯片列表中改选 STC89/90/12/15/8 系列。"
                         % (device.name, core_desc))
    clock = float(clock_hz) if clock_hz else device.clock_mhz * 1e6
    if clock <= 0:
        raise BuildError("时钟频率必须大于 0")
    baud_rate = int(baud) if baud else default_baud(device)
    warnings: List[str] = []

    # 1) 编译为字节码
    prog: CompiledProgram = compile_source(source, xram_limit=device.xram)
    if device.uarts <= 0:
        uses_uart = any(op == bc.PRINT_STR for op in prog.bytecode) or bc.PRINT_INT in prog.bytecode
        if uses_uart:
            raise BuildError("%s 没有硬件串口，无法使用 print()/UART" % device.name)

    # 2) 生成运行时
    try:
        rt: RuntimeBuild = build_runtime(device, clock, baud_rate, prog.xram_used, main_offset=prog.entry)
    except ValueError as exc:
        raise BuildError(str(exc)) from exc
    if rt.uart is not None and rt.uart.error > 0.02:
        warnings.append("串口波特率实际为 %.0f bps（目标 %d bps，误差 %.2f%%）"
                        % (rt.uart.actual_baud, baud_rate, rt.uart.error * 100))

    # 3) 重定位字节码（跳转/CALL 目标加上 code_base）
    code = bytearray(prog.bytecode)
    for pos in prog.relocs:
        val = code[pos] | (code[pos + 1] << 8)
        val = (val + rt.code_base) & 0xFFFF
        code[pos:pos + 2] = struct.pack("<H", val)

    # 4) 拼接镜像
    image = bytearray(rt.result.image)
    if len(image) < rt.code_base:
        image.extend(b"\x00" * (rt.code_base - len(image)))
    image = image[:rt.code_base] + code
    code_size = len(image)
    if code_size > device.code_limit:
        raise BuildError("程序超出 Flash 容量：需要 %d 字节，%s 只有 %d 字节（运行时占 %d 字节，用户字节码 %d 字节）。"
                         "请精简代码或换 Flash 更大的型号。"
                         % (code_size, device.name, device.code_limit, rt.size, len(code)))

    result = BuildResult(
        device=device, clock_hz=clock, baud=baud_rate, backend="vm",
        image=image, hex_text=to_ihex(bytes(image)), runtime_size=rt.size,
        bytecode_size=len(code), code_size=code_size, code_limit=device.code_limit,
        xram_used=prog.xram_used, xram_limit=device.xram,
        globals=prog.globals, functions=prog.functions,
        actual_baud=rt.uart.actual_baud if rt.uart else 0.0,
        baud_error=rt.uart.error if rt.uart else 0.0,
        warnings=warnings,
        bytecode_asm=bc.disassemble(bytes(code), base=rt.code_base),
        artifacts={
            "bytecode.bin": bytes(code).hex(),
        },
    )
    if keep_asm:
        result.runtime_asm = rt.asm
    return result


def build_c(source: str, device: Device, clock_hz: Optional[float] = None,
            baud: Optional[int] = None) -> BuildResult:
    """使用 SDCC 的 C 语言后端（需要本机安装 SDCC）。"""
    from .cbackend import build_with_sdcc
    return build_with_sdcc(source, device, clock_hz, baud)


def build(source: str, device: Device, clock_hz: Optional[float] = None,
          baud: Optional[int] = None, backend: str = "vm", keep_asm: bool = False) -> BuildResult:
    if backend == "c":
        return build_c(source, device, clock_hz, baud)
    if backend != "vm":
        raise BuildError("未知后端: %s（可选 vm / c）" % backend)
    return build_vm(source, device, clock_hz, baud, keep_asm=keep_asm)


@dataclass
class SimResult:
    output: str
    cycles: int
    halted: bool
    stop_reason: str
    port_writes: List[tuple]
    build: BuildResult


def simulate(source: str, device: Device, clock_hz: Optional[float] = None,
             baud: Optional[int] = None, max_cycles: int = 20_000_000,
             uart_input: bytes = b"") -> SimResult:
    res = build_vm(source, device, clock_hz, baud)
    sim = Sim8051(bytes(res.image), xram_size=max(device.xram, 256),
                  flash_size=max(device.flash, 65536), uart_input=uart_input)
    out = sim.run(max_cycles=max_cycles)
    return SimResult(output=out, cycles=sim.cycles, halted=sim.halted,
                     stop_reason=sim.stop_reason, port_writes=sim.port_writes, build=res)
