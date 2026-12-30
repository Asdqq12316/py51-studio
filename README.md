**简体中文** · [English](README.en.md)

# py51 Studio

用 MicroPython 风格的 Python 写 STC8051 / STC8H 51 单片机：`.py` 直接编译成 Intel HEX，内置 8051 仿真器与 STC 串口 ISP 烧录。

Windows 10 / 11 x64 · 安装包约 20 MB · 自带 Python 3.13 与 Qt，不用装任何环境

[下载 1.2.0](https://github.com/Asdqq12316/py51-studio/releases/latest) · [快速开始](#快速开始) · [语言支持](#语言支持) · [芯片支持](#芯片支持) · [详细文档](docs/REFERENCE.md)

![py51 Studio 主界面](docs/screenshot_main.png)

Keil 写 8051 要 C，STC-ISP 只管烧录。py51 把编辑、编译、仿真、烧录放在一个窗口里，安装包自带 Python 与 Qt，电脑上不需要装 Python、Keil 或 SDCC。

## 和 Keil C51、STC-ISP 的区别

| | py51 Studio | Keil C51 | STC-ISP |
| --- | --- | --- | --- |
| 写代码 | Python 子集 | C | — |
| 编译到 HEX | 内置（自研编译器，不依赖 SDCC） | 需配置 | — |
| 仿真 | 内置 8051 模拟器，`F5` 运行 | 需 Keil 调试器 | — |
| 烧录 | 内置 STC 串口 ISP，`F7` 烧录 | — | 仅烧录 |
| 安装 | 双击安装，自带 Python 与 Qt | 需安装与授权 | 绿色版 |

## 快速开始

```python
from machine import Pin
import time

led = Pin(0, Pin.OUT)      # 引脚 0 = P0.0

for i in range(5):
    led.toggle()
    print("tick", i)
    time.sleep_ms(200)

print("done")
```

按 `F5` 在模拟器里运行，输出 `tick 0 … tick 4` 和 `done`；按 `F6` 生成同名 `.hex`；接上开发板后按 `F7` 通过串口烧录（点击后需给目标板重新上电）。

| 操作 | 快捷键 |
| --- | --- |
| 仿真运行 | `F5` |
| 编译为 HEX | `F6` |
| 烧录 | `F7` |
| 停止 | `Shift + F5` |
| 语法速查 | `F1` |
| 资源管理器 | `Ctrl + Shift + E` |
| 内置库面板 | `Ctrl + Shift + L` |
| 底部面板 | `Ctrl + J` |

## 功能

- **自研编译器**：基于 `ast` 的 Python 子集 → 16 位栈式虚拟机字节码 → 8051 汇编 → Intel HEX，零外部工具链依赖
- **编译期常量折叠**：元组、列表、字典、字符串、f-string、解包、展开循环与纯函数调用在编译阶段算好，不占 XRAM
- **内置 8051 仿真器**：不接硬件也能运行，直接看 `print` 输出与引脚电平
- **内置 STC 串口 ISP**：冷启动握手 → 擦除 → 编程 → 选项字节，支持 STC89 与 STC12 两套协议（实验性，未经全型号实机验证）
- **54 个内置常用库**：`ssd1306`、`lcd1602`、`dht11`、`ds18b20`、`servo`、`pid`、`crc` 等，`import` 即用；左侧「内置库」面板可搜索、查看函数与示例并一键插入
- **175 个 STC 型号**：STC89 / 90 / 12 / 15 / 8A / 8G / 8H / 8C / 32，可搜索选择，按型号自动适配 Flash / XRAM / 串口 / 时钟
- **三套主题**：深色、浅色、高对比
- **内网 Web 服务**：`py51Studio.exe --server` 启动，局域网内用浏览器编辑、编译、仿真、烧录、看串口，客户端零安装
- **命令行工具**：`build` / `sim` / `flash` / `devices` / `gui` / `serve`
- **环境自检**：`帮助 → 运行环境自检`，共 9 项

## 安装

前往 [Releases](https://github.com/Asdqq12316/py51-studio/releases/latest) 下载：

| 产物 | 说明 |
| --- | --- |
| `py51Studio-Setup-1.2.0.exe` | 安装包（约 20 MB）。按用户安装，默认目录 `%LOCALAPPDATA%\Programs\py51Studio`，无需管理员权限；自动创建开始菜单与桌面快捷方式 |
| `py51Studio-win64.zip` | 便携版（约 29 MB）。解压后运行 `py51Studio.exe`，或运行 `start_server.bat` 启动内网 Web 服务 |

静默安装：`py51Studio-Setup-1.2.0.exe /S /D=D:\Tools\py51Studio`（`/D=` 放在最后）。发布包已自带 Python 3.13、Qt 6.12 / PySide6、pyserial 3.5 与 MSVC 运行库，完全离线可用。

## 内网远程操作

在部署机上运行 `py51Studio.exe --server --host 0.0.0.0 --port 8765 --token 口令`（或开始菜单「启动内网 Web 服务」），局域网设备浏览器访问 `http://部署机IP:8765/` 即可。客户端无需安装软件或 Python；源码只在编译器和 8051 模拟器中解释执行，不在服务器执行任意 Python 代码。默认 HTTP 明文，建议只在可信内网使用并设置口令。详见 [docs/REFERENCE.md](docs/REFERENCE.md#内网远程操作浏览器访问)。

## 语言支持

语法与 MicroPython 保持一致，受 8051 的 16 位资源限制，支持常用子集：

- 运行时值：16 位有符号整数、`bool`；编译期常量：元组、列表、字典、字符串（不占 XRAM）
- 运算：`+ - * // % & | ^ << >> ~`、比较、`and or not`、`in / not in`
- 语句：赋值 / 增量 / 链式 / 解包、`if/elif/else`、`while`、`for ... in range(...)`、`break/continue`、`pass`、`return`
- 函数：`def`、位置参数；参数全为常量且无副作用的纯函数在编译期求值；不支持默认参数、`*args`、`**kwargs`、递归
- 内置：`print`、`abs`、`int`、`bool`、`round`、`range` 及常量参数下的 `len / str / repr / min / max / chr / ord`
- 模块：`time.sleep_ms`、`time.sleep_us`、`machine.Pin`、`machine.UART`、`micropython.const` 以及 54 个内置库

不支持浮点、类、异常、递归、闭包、生成器、多模块导入。完整说明见 [docs/REFERENCE.md](docs/REFERENCE.md#支持的语言子集)。

## 芯片支持

内置 175 个 STC 型号，覆盖 STC89 / 90、STC12、STC15、STC8A / 8G / 8H / 8C，以及 STC32（仅查看参数，不能按 8051 指令集编译）。型号参数集中在 `py51/devices.py`，如与数据手册有出入可修改后提交。

## 从源码运行

```bash
pip install PySide6-Essentials pyserial
python run.py

# 命令行
python -m py51 build examples/hello.py --chip STC8H8K64U -o hello.hex --emit-asm
python -m py51 sim examples/hello.py --chip STC8H8K64U
```

环境要求 Python 3.9+（开发环境 3.13），Windows 10/11 x64。测试共 73 项：

```bash
python -m unittest tests.test_py51 -v          # 50 项
python -m unittest tests.test_ide_smoke -v     # 12 项
python -m unittest tests.test_webserver -v     # 11 项
```

## 文档

- [docs/REFERENCE.md](docs/REFERENCE.md)：内网远程操作、语言子集、内置库列表、编译原理与内存布局、烧录说明、源码运行与打包、测试、项目结构、已知限制、常见问题
- [CHANGELOG.md](CHANGELOG.md)：1.1.0 – 1.2.0 更新记录
- [Releases](https://github.com/Asdqq12316/py51-studio/releases)：安装包与各版本说明

## 参与贡献

欢迎提交 Issue 和 Pull Request。报告问题时请附上系统版本、芯片型号、复现代码与完整报错信息；新增芯片型号请编辑 `py51/devices.py` 并补充测试；提交前请确保 `tests/test_py51.py` 与 `tests/test_ide_smoke.py` 全部通过。

## 关键词

STC8051、STC 8051、51单片机、STC8H、STC89C52、STC15、8051 IDE、8051 编译器、8051 仿真器、Python 写单片机、MicroPython 风格、STC-ISP 烧录、Intel HEX、Keil 替代、单片机入门、Windows 开发环境

## 许可证

本项目基于 [MIT License](LICENSE) 开源，Copyright (c) 2026 Asdqq12316。
