[简体中文](README.md) · **English**

# py51 Studio

Write STC8051 / STC8H (51 MCU) firmware in MicroPython-style Python. `.py` sources compile straight to Intel HEX, with a built-in 8051 simulator and STC serial ISP flashing.

Windows 10 / 11 x64 · installer about 20 MB · bundles Python 3.13 and Qt, nothing else to install

[Download 1.2.0](https://github.com/Asdqq12316/py51-studio/releases/latest) · [Quick start](#quick-start) · [Language support](#language-support) · [Supported chips](#supported-chips) · [Chinese docs](README.md)

![py51 Studio main window](docs/screenshot_main.png)

Keil needs C for the 8051 and STC-ISP only flashes. py51 puts editing, compiling, simulation and flashing in one window, and the installer carries Python and Qt so the PC needs no Python, Keil or SDCC.

## Compared with Keil C51 and STC-ISP

| | py51 Studio | Keil C51 | STC-ISP |
| --- | --- | --- | --- |
| Language | Python subset | C | — |
| Compile to HEX | Built in (own compiler, no SDCC) | Needs setup | — |
| Simulation | Built-in 8051 simulator, `F5` | Needs Keil debugger | — |
| Flashing | Built-in STC serial ISP, `F7` | — | Flashing only |
| Install | Double-click installer, Python and Qt bundled | Install and licence | Portable |

## Quick start

```python
from machine import Pin
import time

led = Pin(0, Pin.OUT)      # pin 0 = P0.0

for i in range(5):
    led.toggle()
    print("tick", i)
    time.sleep_ms(200)

print("done")
```

`F5` runs it in the simulator and prints `tick 0 … tick 4` and `done`; `F6` writes a `.hex` with the same name; `F7` flashes over serial (power-cycle the target after clicking Flash).

| Action | Keys |
| --- | --- |
| Run in simulator | `F5` |
| Compile to HEX | `F6` |
| Flash | `F7` |
| Stop | `Shift + F5` |
| Syntax reference | `F1` |
| Explorer | `Ctrl + Shift + E` |
| Built-in library panel | `Ctrl + Shift + L` |
| Bottom panel | `Ctrl + J` |

## Features

- **Own compiler**: `ast`-based Python subset → 16-bit stack VM bytecode → 8051 assembly → Intel HEX, no external toolchain
- **Compile-time constant folding**: tuples, lists, dicts, strings, f-strings, unpacking, unrolled loops and pure function calls are evaluated at compile time and use no XRAM
- **Built-in 8051 simulator**: run without hardware and watch `print` output and pin levels
- **Built-in STC serial ISP**: cold-start handshake → erase → program → option bytes; STC89 and STC12 protocols (experimental, not verified on every part)
- **54 built-in libraries**: `ssd1306`, `lcd1602`, `dht11`, `ds18b20`, `servo`, `pid`, `crc` and more; just `import` them, or browse them in the Library panel and insert examples
- **175 STC parts**: STC89 / 90 / 12 / 15 / 8A / 8G / 8H / 8C / 32, searchable, with Flash / XRAM / UART / clock set per part
- **Three themes**: dark, light, high contrast
- **LAN web service**: `py51Studio.exe --server` lets any device on the LAN edit, compile, simulate, flash and watch the serial port in a browser; nothing to install on the client
- **CLI**: `build` / `sim` / `flash` / `devices` / `gui` / `serve`
- **Self-test**: Help → Run environment self-test, 9 checks

## Install

Download from [Releases](https://github.com/Asdqq12316/py51-studio/releases/latest):

| File | Notes |
| --- | --- |
| `py51Studio-Setup-1.2.0.exe` | Installer (about 20 MB). Per-user install into `%LOCALAPPDATA%\Programs\py51Studio`, no admin rights needed; creates Start menu and desktop shortcuts |
| `py51Studio-win64.zip` | Portable build (about 29 MB). Extract, run `py51Studio.exe`, or `start_server.bat` for the LAN web service |

Silent install: `py51Studio-Setup-1.2.0.exe /S /D=D:\Tools\py51Studio` (`/D=` must be last). The package bundles Python 3.13, Qt 6.12 / PySide6, pyserial 3.5 and the MSVC runtime; it works offline.

## LAN web service

On the host run `py51Studio.exe --server --host 0.0.0.0 --port 8765 --token <password>` (or the Start menu entry), then open `http://<host-ip>:8765/` from any device on the LAN. The client needs no software or Python. Source code is only interpreted by the py51 compiler and the 8051 simulator; the server never executes arbitrary Python. It serves plain HTTP, so use it on a trusted LAN with a token. Details (Chinese): [docs/REFERENCE.md](docs/REFERENCE.md#内网远程操作浏览器访问).

## Language support

Syntax follows MicroPython, limited by the 8051's 16-bit resources:

- Runtime values: 16-bit signed integers, `bool`; compile-time constants: tuples, lists, dicts, strings (no XRAM)
- Operators: `+ - * // % & | ^ << >> ~`, comparisons, `and or not`, `in / not in`
- Statements: assignment / augmented / chained / unpacking, `if/elif/else`, `while`, `for ... in range(...)`, `break/continue`, `pass`, `return`
- Functions: `def` with positional arguments; pure functions with constant arguments are evaluated at compile time; no default arguments, `*args`, `**kwargs` or recursion
- Built-ins: `print`, `abs`, `int`, `bool`, `round`, `range`, and `len / str / repr / min / max / chr / ord` on constants
- Modules: `time.sleep_ms`, `time.sleep_us`, `machine.Pin`, `machine.UART`, `micropython.const` and the 54 built-in libraries

No floats, classes, exceptions, recursion, closures, generators or multi-module imports. Full reference (Chinese): [docs/REFERENCE.md](docs/REFERENCE.md#支持的语言子集).

## Supported chips

175 STC parts are included: STC89 / 90, STC12, STC15, STC8A / 8G / 8H / 8C, and STC32 (parameters viewable, but not compilable as 8051). Part tables live in `py51/devices.py`; corrections against the datasheets are welcome.

## Run from source

```bash
pip install PySide6-Essentials pyserial
python run.py

# CLI
python -m py51 build examples/hello.py --chip STC8H8K64U -o hello.hex --emit-asm
python -m py51 sim examples/hello.py --chip STC8H8K64U
```

Requires Python 3.9+ (developed on 3.13), Windows 10/11 x64. 73 tests:

```bash
python -m unittest tests.test_py51 -v          # 50 tests
python -m unittest tests.test_ide_smoke -v     # 12 tests
python -m unittest tests.test_webserver -v     # 11 tests
```

## Docs

- [docs/REFERENCE.md](docs/REFERENCE.md) (Chinese): LAN web service, language subset, library list, compiler and memory layout, flashing, building from source, tests, layout, limitations, FAQ
- [CHANGELOG.md](CHANGELOG.md) (Chinese): 1.1.0 – 1.2.0
- [Releases](https://github.com/Asdqq12316/py51-studio/releases)

## Contributing

Issues and pull requests are welcome. For bugs, include your OS version, chip model, a minimal repro and the full error output. New chip models go in `py51/devices.py` with tests; make sure `tests/test_py51.py` and `tests/test_ide_smoke.py` pass before submitting.

## Keywords

STC8051, STC 8051, 51 MCU, 8051 IDE, 8051 compiler, 8051 simulator, STC8H, STC89C52, STC15, MicroPython-style Python, STC-ISP flashing, Intel HEX, Keil C51 alternative, microcontroller, Windows IDE

## License

[MIT](LICENSE) © 2026 Asdqq12316
