"""py51 命令行入口。"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .devices import DEFAULT_DEVICE, all_devices, families, get as get_device, search as search_devices
from .pipeline import BuildError, build, simulate


def _parse_clock(text: Optional[str]) -> Optional[float]:
    if text is None:
        return None
    try:
        mhz = float(text)
    except ValueError:
        raise SystemExit("时钟参数必须是数字（单位 MHz），例如 --clock 24")
    return mhz * 1e6


def cmd_devices(args: argparse.Namespace) -> int:
    items = search_devices(args.search or "", args.family or "", args.supported)
    if not items:
        print("没有匹配的型号")
        return 1
    last_family = None
    for d in items:
        if d.family != last_family:
            print("\n[%s]" % d.family)
            last_family = d.family
        flag = "" if d.supported else "  (仅参数)"
        print("  %-22s Flash %-6s XRAM %-5d 串口 %d  默认 %.4gMHz%s"
              % (d.name, _kb(d.flash), d.xram, d.uarts, d.clock_mhz, flag))
    print("\n共 %d 个型号；用 --chip 指定，例如 --chip %s" % (len(items), DEFAULT_DEVICE))
    return 0


def _kb(n: int) -> str:
    return ("%dK" % (n // 1024)) if n % 1024 == 0 else ("%.1fK" % (n / 1024.0))


def _do_build(args: argparse.Namespace):
    device = get_device(args.chip)
    clock = _parse_clock(args.clock)
    src_path = args.file
    with open(src_path, "r", encoding="utf-8") as fh:
        source = fh.read()
    result = build(source, device, clock, args.baud, backend=args.backend, keep_asm=args.emit_asm)
    out_path = args.output or os.path.splitext(src_path)[0] + ".hex"
    with open(out_path, "w", encoding="ascii", newline="\n") as fh:
        fh.write(result.hex_text)
    if args.emit_asm:
        asm_path = os.path.splitext(out_path)[0] + ".asm"
        lines = ["; ---- 运行时汇编 ----", result.runtime_asm, "", "; ---- 字节码反汇编 ----"]
        lines += ["; " + l for l in result.bytecode_asm]
        with open(asm_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("汇编清单: %s" % asm_path)
    return result, out_path


def cmd_build(args: argparse.Namespace) -> int:
    try:
        result, out_path = _do_build(args)
    except BuildError as exc:
        print("编译失败: %s" % exc, file=sys.stderr)
        return 2
    except Exception as exc:  # CompileError 等
        name = type(exc).__name__
        if name == "CompileError":
            print("编译失败: %s" % exc, file=sys.stderr)
            return 2
        raise
    d = result.device
    print("目标芯片 : %s (%s 内核)" % (d.name, d.core))
    print("时钟     : %.4g MHz    串口: %d bps（实际 %.0f）" % (result.clock_hz / 1e6, result.baud, result.actual_baud))
    print("后端     : %s" % result.backend)
    print("Flash    : %d / %d 字节 (%.1f%%)  [运行时 %d + 用户字节码 %d]"
          % (result.code_size, result.code_limit, result.flash_usage_pct,
             result.runtime_size, result.bytecode_size))
    print("XRAM     : %d / %d 字节 (%.1f%%)" % (result.xram_used, result.xram_limit, result.ram_usage_pct))
    if result.globals:
        print("全局变量 : " + ", ".join("%s@0x%04X" % (k, v) for k, v in sorted(result.globals.items(), key=lambda kv: kv[1])))
    if result.functions:
        print("函数     : " + ", ".join(sorted(result.functions)))
    for w in result.warnings:
        print("提示     : %s" % w)
    print("HEX 输出 : %s" % out_path)
    return 0


def cmd_sim(args: argparse.Namespace) -> int:
    device = get_device(args.chip)
    clock = _parse_clock(args.clock)
    with open(args.file, "r", encoding="utf-8") as fh:
        source = fh.read()
    try:
        res = simulate(source, device, clock, args.baud, max_cycles=args.max_cycles,
                       uart_input=(args.uart_input or "").encode("utf-8"))
    except Exception as exc:
        if type(exc).__name__ in ("BuildError", "CompileError"):
            print("编译失败: %s" % exc, file=sys.stderr)
            return 2
        raise
    print("---- 仿真输出（%s @ %.4g MHz）----" % (device.name, res.build.clock_hz / 1e6))
    sys.stdout.write(res.output)
    if not res.output.endswith("\n"):
        print()
    print("---- 结束：%s，机器周期 %d，停止原因：%s ----"
          % ("已停机" if res.halted else "未停机", res.cycles, res.stop_reason or "HALT"))
    b = res.build
    print("Flash %d/%d 字节, XRAM %d/%d 字节, 串口 %d bps（实际 %.0f）"
          % (b.code_size, b.code_limit, b.xram_used, b.xram_limit, b.baud, b.actual_baud))
    return 0


def cmd_flash(args: argparse.Namespace) -> int:
    from . import isp
    device = get_device(args.chip)
    path = args.file
    if path.lower().endswith(".py"):
        with open(path, "r", encoding="utf-8") as fh:
            source = fh.read()
        try:
            result = build(source, device, _parse_clock(args.clock), args.baud, backend=args.backend)
        except Exception as exc:
            if type(exc).__name__ in ("BuildError", "CompileError"):
                print("编译失败: %s" % exc, file=sys.stderr)
                return 2
            raise
        image = bytes(result.image)
        print("已编译: %d 字节" % len(image))
    else:
        with open(path, "r", encoding="ascii") as fh:
            hex_text = fh.read()
        image = isp.hex_to_flash_image(hex_text, device.code_limit)
    try:
        isp.flash_device(device, args.port, image, baud=args.baud or 115200,
                         clock_hz=_parse_clock(args.clock) or device.clock_mhz * 1e6,
                         protocol=args.protocol, magic=args.magic, log=print)
    except isp.IspError as exc:
        print("烧录失败: %s" % exc, file=sys.stderr)
        return 3
    print("烧录完成")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    from ide.app import main as gui_main
    gui_main(args.file)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .webserver import main as server_main
    argv = ["--server", "--host", args.host, "--port", str(args.port)]
    if args.token:
        argv += ["--token", args.token]
    if args.max_cycles:
        argv += ["--max-cycles", str(args.max_cycles)]
    return server_main(argv)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="py51", description="Python → 8051 (STC 单片机) 编译器 / 烧录工具")
    p.add_argument("--version", action="version", version="py51 " + __version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build", help="编译 Python 源码为 HEX")
    pb.add_argument("file")
    pb.add_argument("--chip", default=DEFAULT_DEVICE)
    pb.add_argument("--clock", help="时钟频率 MHz（默认取芯片默认值）")
    pb.add_argument("--baud", type=int, help="串口波特率（默认 1T 芯片 115200，STC89/90 为 9600）")
    pb.add_argument("--backend", choices=["vm", "c"], default="vm", help="vm=内置编译器直出 HEX；c=生成 C 后调用 SDCC")
    pb.add_argument("-o", "--output", help="输出 HEX 路径")
    pb.add_argument("--emit-asm", action="store_true", help="同时输出运行时汇编与字节码清单 .asm")
    pb.set_defaults(func=cmd_build)

    ps = sub.add_parser("sim", help="编译并在内置 8051 模拟器中运行")
    ps.add_argument("file")
    ps.add_argument("--chip", default=DEFAULT_DEVICE)
    ps.add_argument("--clock")
    ps.add_argument("--baud", type=int)
    ps.add_argument("--max-cycles", type=int, default=8_000_000)
    ps.add_argument("--uart-input", help="注入串口接收数据（用于 uart.read()）")
    ps.set_defaults(func=cmd_sim)

    pf = sub.add_parser("flash", help="通过串口 ISP 烧录 HEX/PY 到 STC 单片机")
    pf.add_argument("file")
    pf.add_argument("--chip", default=DEFAULT_DEVICE)
    pf.add_argument("--port", required=True, help="串口号，如 COM3")
    pf.add_argument("--clock")
    pf.add_argument("--baud", type=int, default=115200, help="ISP 传输波特率（默认 115200）")
    pf.add_argument("--protocol", choices=["auto", "stc89", "stc12"], default="auto")
    pf.add_argument("--magic", type=lambda s: int(s, 0), help="手动指定型号 magic（自动识别失败时使用）")
    pf.add_argument("--backend", choices=["vm", "c"], default="vm")
    pf.set_defaults(func=cmd_flash)

    pd = sub.add_parser("devices", help="列出支持的 STC 型号")
    pd.add_argument("--family", help="按系列过滤，如 STC8H")
    pd.add_argument("--search", help="按名称关键字过滤")
    pd.add_argument("--supported", action="store_true", help="只列出可编译的 8051 内核型号")
    pd.set_defaults(func=cmd_devices)

    pg = sub.add_parser("gui", help="启动图形化 IDE")
    pg.add_argument("file", nargs="?")
    pg.set_defaults(func=cmd_gui)

    psrv = sub.add_parser("serve", help="启动内网 Web 服务（浏览器远程操作，无需本地客户端）")
    psrv.add_argument("--host", default="0.0.0.0", help="监听地址，默认 0.0.0.0")
    psrv.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    psrv.add_argument("--token", default="", help="访问口令（也可设环境变量 PY51_SERVER_TOKEN）")
    psrv.add_argument("--max-cycles", type=int, default=0, help="单次仿真周期上限")
    psrv.set_defaults(func=cmd_serve)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
