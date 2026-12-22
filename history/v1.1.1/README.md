<div align="center">

# py51 Studio

**用 MicroPython 风格的 Python 直接开发 STC 8051 单片机**

把 `.py` 源码编译成标准 Intel HEX，内置 8051 仿真器与 STC 串口 ISP 烧录 —— 像 Thonny 一样简单，但更现代。

[![Version](https://img.shields.io/badge/version-1.1.1-blue.svg)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Qt](https://img.shields.io/badge/Qt-6.12-41CD52?logo=qt&logoColor=white)](https://www.qt.io/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?logo=windows&logoColor=white)](../../releases/latest)
[![Dependencies](https://img.shields.io/badge/dependencies-bundled-success)](#-零依赖安装即用)
[![Tests](https://img.shields.io/badge/tests-51%20passed-brightgreen)](#-测试)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[下载安装包](../../releases/latest) · [快速开始](#-快速开始) · [语言支持](#-支持的语言子集) · [芯片列表](#-芯片支持) · [常见问题](#-常见问题)

![py51 Studio 主界面](docs/screenshot_main.png)

</div>

---

## 📖 目录

- [项目简介](#-项目简介)
- [功能特性](#-功能特性)
- [界面预览](#-界面预览)
- [零依赖：安装即用](#-零依赖安装即用)
- [快速开始](#-快速开始)
- [支持的语言子集](#-支持的语言子集)
- [芯片支持](#-芯片支持)
- [编译原理与内存布局](#-编译原理与内存布局)
- [烧录说明（实验性）](#-烧录说明实验性)
- [从源码运行与打包](#-从源码运行与打包)
- [测试](#-测试)
- [项目结构](#-项目结构)
- [已知限制](#-已知限制)
- [常见问题](#-常见问题)
- [参与贡献](#-参与贡献)
- [许可证](#-许可证)

---

## 💡 项目简介

传统 8051 开发要学 C 语言、配置 Keil/SDCC、手动管理寄存器；而 MicroPython 又只跑在性能更强的 32 位单片机上。**py51 Studio** 想做的是：让初学者和爱好者用写 MicroPython 的方式，直接给几块钱一片的 STC 8051 写程序。

```mermaid
flowchart LR
    A[".py 源码"] --> B["Python 子集编译器<br/>compiler.py"]
    B --> C["16 位栈式虚拟机<br/>字节码"]
    C --> D["运行时 + 8051 汇编器<br/>runtime.py / asm8051.py"]
    D --> E["Intel HEX"]
    E --> F["内置 8051 模拟器<br/>F5 一键仿真"]
    E --> G["STC 串口 ISP<br/>F7 一键烧录"]
    G --> H["STC 8051 单片机"]
```

整个编译链路**完全自研、零外部工具链依赖**：不需要 SDCC、Keil，也不需要联网。编辑器里写代码 → `F5` 看结果 → `F6` 生成 HEX → `F7` 烧进芯片，全部在一个窗口里完成。

> 适合场景：单片机入门教学、电子 DIY、小家电/玩具控制、低成本 8051 项目原型验证。
> 不适合场景：需要浮点运算、复杂数据结构、RTOS 或中断驱动的高实时项目（见[已知限制](#-已知限制)）。

### 🆕 1.1.1 更新

- 界面改为 **VS Code 风格**：左侧活动栏、资源管理器侧栏、多标签编辑器、底部面板与蓝色状态栏；支持 `Ctrl+Shift+E` 切换侧栏、`Ctrl+J` 切换底部面板。
- 新增**主题切换**：深色 / 浅色 / 高对比三套配色，可在「视图 → 主题」或活动栏底部按钮切换，设置自动保存；语法高亮、行号与启动页同步跟随主题。
- 清理界面中的 emoji 与宣传式文案，改为更克制、专业的编辑器风格。
- `history/v1.1.0/` 保存了 1.1.0 版本的完整源码快照，便于对照与回溯；当前开发代码仍在仓库根目录。

### 🆕 1.1.0 更新

- 编译器新增**编译期常量求值与常量传播**：元组、列表、字典、字符串、f-string、解包、循环展开、`micropython.const()` 以及纯函数调用都可以在编译阶段算好，不再占用 XRAM。
- 只赋值一次的常量变量自动折叠；未被运行时调用的纯函数不再生成字节码，程序更小更快。
- 新增窥孔优化（无用压栈/弹栈、常量算术与条件跳转折叠）。
- 新增示例 `examples/lookup.py`，并补充 5 项编译期常量相关测试。

## ✨ 功能特性

| 模块 | 说明 |
| --- | --- |
| 🖥 **图形 IDE** | PySide6 深色界面：VS Code 风格活动栏 + 资源管理器 + 多标签编辑器 + 底部面板 + 状态栏；支持深色 / 浅色 / 高对比三套主题；代码编辑（行号、语法高亮、自动缩进、`Ctrl+/` 注释）、问题面板、串口监视器、芯片信息面板 |
| 🔌 **芯片库** | 内置 **175 个 STC 型号**（STC89/90/12/15/8A/8G/8H/8C/32），可搜索选择，按型号自动适配 Flash / XRAM / 串口 / 时钟 |
| 🧩 **自研编译器** | 基于 `ast` 的 Python 子集编译器 → 16 位栈式虚拟机字节码；内置 8051 汇编器与运行时，**直出 Intel HEX** |
| 🧮 **编译期常量折叠** | 只赋值一次的常量、元组/列表/字典/字符串、f-string、解包、展开循环与纯函数调用在**编译阶段直接算好**：不占 XRAM、不生成多余字节码 |
| ▶️ **仿真运行** | 内置 8051 指令集模拟器（含 UART、端口、SFR）：不接硬件也能运行代码，直接看到 `print` 输出与引脚电平变化 |
| ⚡ **串口烧录** | 内置 STC 串口 ISP（冷启动握手 → 擦除 → 编程 → 选项字节），支持 STC89 与 STC12 两套协议 |
| 🔧 **C 后端（可选）** | 同一份 Python 代码可翻译为 C，再调用 **SDCC** 编译出 HEX（需本机安装 SDCC，仅命令行 `--backend c`） |
| ⌨️ **命令行工具** | `build` / `sim` / `flash` / `devices` / `gui` 子命令，方便脚本化、批量构建与自动化测试 |
| 🧪 **环境自检** | 一键检查 Qt、pyserial、芯片库、示例资源、编译、仿真、烧录模块是否完好，输出文本/JSON 报告 |

## 🖼 界面预览

| 启动进度窗口 | 芯片选择（175 型号可搜索） |
| :---: | :---: |
| ![启动进度](docs/screenshot_splash.png) | ![芯片选择](docs/screenshot_chip.png) |

| 安装版运行效果（仿真输出） |
| :---: |
| ![安装版运行效果](docs/screenshot_installed.png) |

界面采用 VS Code 风格布局：左侧活动栏与资源管理器、中间多标签编辑器、底部面板与蓝色状态栏。主题可在「视图 → 主题」中切换为深色、浅色或高对比，语法高亮与启动页会同步更新。

## 📦 零依赖：安装即用

**用户无需安装 Python、Qt、pyserial、VC++ 运行库或任何其他环境，也无需联网。** 发布包已把运行所需的全部组件打进程序：

| 自带组件 | 说明 |
| --- | --- |
| Python 3.13 解释器 | `python313.dll` + 标准库（打包进 `_internal`） |
| Qt 6.12 / PySide6 6.12.1 | 图形界面框架、`qwindows.dll` 平台插件、MSVC 运行库（`MSVCP140*.dll`、`VCRUNTIME140*.dll`、`ucrtbase.dll`） |
| pyserial 3.5 | 串口枚举、ISP 烧录、串口监视器 |
| 编译器与运行时 | Python 子集编译器 + 8051 汇编器 + 虚拟机运行时 + 模拟器，**默认直出 HEX，不依赖 SDCC** |
| 资源 | 应用图标、5 个示例程序、README |

> 源码中的 `--backend c`（调用 SDCC）只是可选实验后端，图形界面与默认流程完全不使用它，因此发布包不需要 SDCC。

### 方式一：安装包（推荐）

前往 [Releases](../../releases/latest) 下载 `py51Studio-Setup-1.1.1.exe`（约 19 MB）：

1. 欢迎页 → 选择安装目录（默认 `%LOCALAPPDATA%\Programs\py51Studio`，**按用户安装，无需管理员权限**）→ 安装（约 10 秒）→ 完成页可勾选“立即运行”。
2. 自动创建开始菜单文件夹 `py51 Studio`（程序 + 卸载）和桌面快捷方式，并在“设置 → 应用 → 已安装的应用”注册卸载项。
3. 卸载：从开始菜单或“已安装的应用”运行卸载程序；会删除程序目录、快捷方式与注册表项，保留 `%LOCALAPPDATA%\py51Studio` 下的用户示例与输出文件。
4. 支持静默安装/卸载，便于批量部署：

```bat
py51Studio-Setup-1.1.1.exe /S                            :: 静默安装到默认目录
py51Studio-Setup-1.1.1.exe /S /D=D:\Tools\py51Studio      :: 静默安装到指定目录（/D= 必须放在最后）
"%LOCALAPPDATA%\Programs\py51Studio\uninstall.exe" /S     :: 静默卸载
```

### 方式二：便携版（免安装）

- 下载 `py51Studio-win64.zip`（约 28 MB），解压后双击 `py51Studio.exe` 即可。
- 采用目录版（onedir）打包，启动无需解压临时文件。
- 分发时请复制整个 `py51Studio` 文件夹，`py51Studio.exe` 依赖同目录的 `_internal`。

### 运行细节

- 启动时先显示**带进度条的启动窗口**，依次提示“加载主题样式 → 加载芯片型号库 → 创建编辑器与面板 → 初始化菜单与工具栏 → 加载示例 → 完成”。
- 首次运行会把内置示例复制到 `%LOCALAPPDATA%\py51Studio\examples`，可自由修改保存；未保存文件编译出的 HEX 输出到 `%LOCALAPPDATA%\py51Studio\build`。

### 运行环境自检

安装或解压后，可以一键确认所有自带依赖完好：

- **IDE 菜单**：`帮助 → 运行环境自检…`，逐项检查 Qt 图形库、pyserial、芯片型号库、示例与图标资源、编译器直出 HEX、内置 8051 仿真、串口烧录模块。
- **命令行**（自动化/排障）：

```bat
py51Studio.exe --selftest report.json
:: 或
set PY51_SELFTEST=report.json && py51Studio.exe
```

自检不弹窗口，完成后把结果写入 JSON 并以退出码 `0`（全部通过）/ `2`（存在失败）返回。

## 🚀 快速开始

### 启动 IDE

安装版从开始菜单或桌面快捷方式启动；源码运行：

```bat
pip install PySide6-Essentials pyserial
python run.py
:: 或双击 run.bat
```

首次启动会自动打开 `examples/hello.py`。

### 编辑器快捷键

| 操作 | 快捷键 | 说明 |
| --- | --- | --- |
| ▶ 运行 | `F5` | 用内置 8051 模拟器运行当前代码，输出显示在 Shell 面板 |
| ⚙ 编译 | `F6` | 编译生成与 `.py` 同名的 `.hex` 文件 |
| ⚡ 烧录 | `F7` | 编译后通过工具栏所选串口烧录；点击后需**给目标板重新上电**进入 ISP |
| ■ 停止 | `Shift+F5` | 停止仿真 / 烧录 / 串口监视 |
| 选择芯片 | 点击工具栏“芯片” | 打开可搜索的型号选择框，显示 Flash/SRAM/串口/ADC/协议等参数 |
| 语法速查 | `F1` | 查看支持的语法、引脚编号规则等 |
| 资源管理器 | `Ctrl+Shift+E` | 显示 / 隐藏左侧资源管理器 |
| 底部面板 | `Ctrl+J` | 显示 / 隐藏输出、问题、串口与芯片信息面板 |

工具栏还可设置**时钟（MHz）**与**波特率**：时钟用于计算串口波特率与 `sleep_ms/sleep_us` 延时；波特率用于 `print`/`UART` 与 ISP 烧录。

Shell 面板底部的输入框可以输入一行 Python 直接仿真（表达式会自动 `print`，`↑/↓` 翻历史），类似 Thonny 的 REPL。

### 第一个程序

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

按 `F5` 可在模拟器里看到 `tick 0 ... tick 4` 和 `done`，按 `F6` 生成 `.hex`。

### 命令行

源码目录下使用 `python -m py51`（或双击 `py51.bat`）：

```bat
python -m py51 devices                           :: 列出全部型号
python -m py51 devices --family STC8H            :: 按系列过滤
python -m py51 build examples\hello.py --chip STC8H8K64U -o hello.hex --emit-asm
python -m py51 sim examples\hello.py --chip STC8H8K64U
python -m py51 build app.py --chip STC89C52RC --clock 11.0592 --baud 9600
python -m py51 build app.py --chip STC8H8K64U --backend c     :: 需要 SDCC
python -m py51 flash hello.hex --chip STC8H8K64U --port COM3 --baud 115200
python -m py51 flash examples\hello.py --chip STC8H8K64U --port COM3   :: 直接编译并烧录
python -m py51 gui examples\blink.py
```

`build` 会输出资源占用报告（Flash 运行时 + 字节码、XRAM、变量地址、函数入口、实际波特率）。

## 🐍 支持的语言子集

语法与 MicroPython 保持一致，但受限于 8051 的 16 位资源，只实现了常用子集：

```python
from machine import Pin, UART
import time

led = Pin(13, Pin.OUT)          # 引脚 13 = P1.5

def square(x):
    return x * x

count = 0
for i in range(1, 6):
    if i % 2 == 1:
        led.toggle()
    count += square(i)

print("sum =", count)           # 经 UART0 输出
time.sleep_ms(100)
```

| 类别 | 支持内容 |
| --- | --- |
| 类型 | 运行时值：16 位有符号整数（-32768 ~ 32767，运算按 16 位回绕）、`bool`；编译期常量：元组、列表、字典、字符串（不占 XRAM，不能运行时修改）；不支持 float / class |
| 运算 | `+ - * // % & \| ^ << >> ~`、一元 `-`、比较、`and or not`、`in / not in`（常量序列）；`//` 与 `%` 与 Python 一样向下取整；不支持 `/` 与 `**` |
| 编译期常量 | 只赋值一次的常量变量自动参与常量传播；支持下标 / 切片、序列 `+` / `*`、`len() / abs() / int() / round() / bool() / str() / repr() / min() / max() / chr() / ord()`、`f"x={X:04X}"`、`micropython.const()`、解包 `a, b = T`、`for x in T` / `for i in range(常量)` 循环展开 |
| 语句 | 赋值 / 增量赋值 / 链式赋值 / 解包赋值、`if/elif/else`、`while`、`for i in range(...)`（支持负步长与变量步长）、`for x in 常量序列`、`break/continue`、`pass`、`return` |
| 函数 | `def`，位置参数；参数全为常量且无副作用的纯函数会在**编译期直接求值**，不再生成函数代码；不支持默认参数、`*args`、`**kwargs`、递归、嵌套函数；函数内修改全局变量需写 `global` |
| 内建 | `print(...)`（支持 `sep=`/`end=` 常量）、`abs()`、`int()`、`bool()`、`round()`、`range()`（仅 for 中）、常量参数下的 `len()` / `str()` / `repr()` / `min()` / `max()` / `chr()` / `ord()` |
| 模块 | `time.sleep_ms(ms)`、`time.sleep_us(us)`、`machine.Pin`、`machine.UART`、`micropython.const` |
| 入口 | `if __name__ == "__main__":` 直接展开执行；模块顶层代码总是顺序执行 |

<details>
<summary><b>编译期常量与常量传播（1.1.0 新增）</b></summary>

py51 的编译器会先做一遍常量分析：**只赋值一次、且右侧能在编译期算出来的变量**会被当作编译期常量，不分配 XRAM、也不生成运行时赋值语句。因此可以直接把元组、列表、字典、字符串当作“查找表”使用：

```python
from micropython import const

SEG = (0x3F, 0x06, 0x5B, 0x4F)            # 常量元组，不占 XRAM
NAMES = {0: "zero", 1: "one", 2: "two"}   # 常量字典
TITLE = const("lookup")                   # micropython.const() 同样支持

def seg_of(i):                            # 纯函数：参数为常量时编译期求值
    return SEG[i]

for i in range(4):                        # range(常量) 且长度 ≤ 32 时自动展开
    print(NAMES[i], "->", f"0x{seg_of(i):02X}", SEG[::-1])
```

- **纯函数折叠**：函数参数全是常量、函数体没有 `print` / 引脚 / 串口等副作用时，调用点直接算出结果；所有调用都在编译期折叠的函数**不会生成字节码**（示例见 `examples/lookup.py`）。
- **循环展开**：`for x in T`（T 为常量元组/列表/字符串/字典）逐项展开；`for i in range(常量)` 在长度 ≤ 32 时展开，运行时变量循环变量语义保持不变。
- **窥孔优化**：编译器会消去无用的压栈/弹栈、折叠常量算术与条件跳转。
- **限制**：这些常量是“编译期值”，不能作为运行时变量传递或修改（`T[0] = 5`、`L.append()`、把常量元组传给需要运行时参数的函数都会给出明确报错）；运行时数据仍使用 16 位整数变量。

</details>

<details>
<summary><b>引脚 API（machine.Pin）</b></summary>

```python
led = Pin(13, Pin.OUT)   # 构造时引脚置高（准双向口要求）
led.value(1)             # 输出高/低
led.value()              # 读回引脚电平
led.on() / led.off() / led.toggle()
btn = Pin(32, Pin.IN)    # 输入
x = btn.value()
```

引脚编号 = `端口 × 8 + 位`：`0~7 → P0.0~P0.7`，`8~15 → P1.0~P1.7`，`16~23 → P2`，`24~31 → P3`，`32~39 → P4` …（STC15/STC8 支持 P4~P7）。

</details>

<details>
<summary><b>串口 API（machine.UART）</b></summary>

```python
u = UART(0, 115200)      # 使用 UART0；波特率以工程/工具栏设置为准
u.write(65)              # 发送一个字节
c = u.read()             # 阻塞读取一个字节
```

> 所有 `print()` 都从 UART0 输出（8N1）。没有硬件串口的型号（如 STC15F104E）不能使用 `print`。
> 定时/延时为软件循环近似实现，精度约 ±5%，与时钟设置相关。

</details>

## 🔌 芯片支持

`py51/devices.py` 内置 **175 个型号**，覆盖：

- **STC89 / STC90**（12T 经典 8051）：51RC / 52RC / 54RD+ / 58RD+ / 516RD+ 及 LE 低压版
- **STC12**：STC12C5A08S2 / 16S2 / 32S2 / 60S2、STC12C2052AD / 4052AD / 5201AD ~ 5628AD 等
- **STC15**：STC15F104E/W、15W104、15F204EA、15F2K60S2、15W408AS/404AS、15W4K32S4/48S4/56S4 等
- **STC8A / STC8G / STC8H / STC8C**：8A8K64S4A12 等、8G2K/1K 全系、8H8K/4K/3K/2K/1K 全系（含 TL/TLR/TLCD/LCD/U 变体）
- **STC32**（80251 内核）：可在界面中选择并查看参数，但**不能用 8051 指令集编译**，编译按钮会被禁用并提示

型号参数（Flash / XRAM / 串口 / ADC / PWM / 默认时钟 / ISP magic）集中在 `py51/devices.py`，如与最新数据手册有出入可直接修改后提交 PR。

## 🔬 编译原理与内存布局

```
Flash:  0x0000  LJMP start
        0x0030  启动代码（SP/PSW/AUXR、UART 初始化、XRAM 清零、VM 初始化）
                虚拟机运行时（取指/跳转表分发/约 40 条字节码处理程序/软件除法/打印/引脚/串口/延时）≈ 1.8 KB
        code_base 用户字节码（JMP/CALL 目标已重定位为 Flash 绝对地址）
XRAM:   0x0000  全局变量（每个 2 字节，小端）
        ...     表达式栈（VM 栈指针在 IDATA）
IDATA:  0x30~0x41 VM 寄存器与临时单元；SP=0x7F，硬件栈 0x80~0xFF 仅用于 CALL 返回地址
```

- **值模型**：运行时值都是 16 位，表达式栈、变量都在 XRAM（STC89 仅 256 B，STC8H8K64U 有 7936 B）；编译期常量（元组/列表/字典/字符串/常量整数）直接编码进字节码，不占用 XRAM。
- **编译期优化**：单次赋值常量传播 → 常量表达式/纯函数编译期求值 → 循环展开 → 窥孔优化；未被运行时调用的函数不会生成字节码，编译期常量可在源码中像普通 Python 元组/字典一样使用。
- **编译期校验**：变量总字节数 ≤ 芯片 XRAM，程序总大小 ≤ 芯片 Flash，串口波特率在 5% 误差内可实现，否则直接报错。
- **函数调用**：实参压栈，`CALL` 把返回地址压入 8051 硬件栈，函数序言把实参弹出到静态槽位，因此不支持递归。
- **串口初始化**：1T 系列（STC12/15/8）用 Timer1 模式 0 自动重装，`baud = Fosc / (4 × (65536 - reload))`；STC89/90（12T）用 Timer1 模式 2，`baud = Fosc / (192 × (256 - TH1))`（SMOD=1）。12T 器件在 11.0592 MHz 下最高 57600，请求 115200 时会报错并给出可用波特率。
- **汇编器**：两遍扫描，支持全部 8051 指令与常用伪指令，输出标准 Intel HEX，可直接用官方 STC-ISP 打开。

## 🔥 烧录说明（实验性）

`py51/isp.py` 按 STC 串口 ISP 协议实现（参考 stcgal 的协议记录）：

1. 串口 2400 bps 发送 `0x7F` 等待冷启动的芯片回应状态包（含 BSL 版本、实测时钟、型号 magic、选项字节）
2. 按实测时钟计算分频并握手切换到传输波特率（默认 115200）
3. 擦除 → 128 字节分块写入并校验 → 写选项字节（含时钟设置）→ 断开

**使用注意：**

- 点击“烧录”后请**给目标板断电再重新上电**，芯片会在冷启动时进入 ISP 下载模式；TXD/RXD 需交叉连接。
- STC89/90 使用 8N1，STC12/15/8 使用 8E1（偶校验），工具按所选型号自动切换。
- 不同 STC 型号/固件的 ISP 协议存在差异，**该功能未经全型号实机验证**。如果握手失败，请用官方 STC-ISP 烧录本工具 `F6` 生成的 HEX（标准 Intel HEX，STC-ISP 可直接打开）。
- 烧录时可显示识别到的芯片型号；若与所选不一致会给出提示。

## 🔨 从源码运行与打包

### 源码运行

核心编译链路 `py51/` 只使用 Python 标准库；图形界面与串口功能需要两个第三方包（发布包已自带，仅源码运行需要安装）：

```bat
pip install PySide6-Essentials pyserial
python run.py
```

- `PySide6-Essentials`：图形界面（Qt 6）
- `pyserial`：串口烧录与串口监视器
- **SDCC（可选）**：仅当使用 C 后端时需要，<http://sdcc.sourceforge.net/>；未加入 PATH 时可设置环境变量 `SDCC` 指向 `sdcc.exe`

环境要求：Python 3.9+（开发环境 3.13），Windows 10/11 x64。

### 重新打包（开发机）

需要先安装 PyInstaller：`pip install pyinstaller`。

```bat
build_exe.bat          :: 生成图标 → PyInstaller 打包 → 便携版 zip
build_installer.bat    :: 生成便携版 zip → NSIS 制作安装包（使用 tools\nsis 下的便携版 NSIS 3.10）
```

产物位于 `dist/`：`py51Studio/`（可执行目录）、`py51Studio-win64.zip`、`py51Studio-Setup-1.1.1.exe`。

### 启动速度说明

- 早期版本样式表里有一条通配规则 `* { outline: none; }`，会让 Qt 在每次添加控件时重复计算样式，导致主窗口构造耗时约 3.8~8.5 秒；已移除，现在窗口构造约 0.1~0.3 秒。
- 其余模块（编译器、模拟器、pyserial、烧录）全部延迟到首次使用时才导入，启动只加载界面必需内容。
- 启动窗口采用不透明无边框窗口（Windows 上“置顶/分层窗口 + 自绘”的首次绘制可能慢数秒）。
- 可用环境变量 `PY51_TIMING=1`（或指定文件路径）输出各阶段启动耗时。

## 🧪 测试

```bat
python -m unittest tests.test_py51 -v
python -m unittest tests.test_ide_smoke -v
```

| 测试套件 | 用例数 | 覆盖内容 |
| --- | :---: | --- |
| `tests/test_py51.py` | 41 | 汇编器编码与错误、设备库、HEX 读写、编译器报错信息（含行号）、语义（算术/整除取整/逻辑/控制流/函数/global/Pin/UART/延时）、编译期常量（元组/列表/字典/字符串/f-string/解包/展开循环/纯函数折叠/常量传播）、构建与容量校验、示例程序仿真、C 代码生成、ISP 帧校验 |
| `tests/test_ide_smoke.py` | 10 | IDE 离屏启动、编译、仿真、报错定位、Shell、芯片对话框、编辑器行为、运行环境自检、启动进度、截图、主题与视图切换 |

## 📁 项目结构

```
py51Studio/
├── py51/                      核心编译链路（仅依赖标准库）
│   ├── __main__.py / cli.py   命令行入口（build / sim / flash / devices / gui）
│   ├── devices.py             175 个 STC 型号数据库
│   ├── asm8051.py             8051 汇编器（两遍扫描，全指令集）
│   ├── sim8051.py             8051 指令集模拟器（含 UART / 端口 / SFR）
│   ├── bytecode.py            虚拟机字节码定义与反汇编
│   ├── compiler.py            Python 子集 → 字节码
│   ├── runtime.py             运行时汇编生成（启动 / UART / VM / 引脚 / 延时）
│   ├── pipeline.py            编译流水线（build / simulate）
│   ├── cbackend.py            C 后端（调用 SDCC，可选）
│   ├── isp.py                 STC 串口 ISP 烧录
│   └── hexfile.py             Intel HEX 读写
├── ide/                       图形界面
│   ├── launcher.py            启动器：自检模式 / 进度窗口 / 分阶段加载
│   ├── selftest.py            运行环境自检（7 项检查，文本 / JSON 报告）
│   ├── splash.py              带进度条的启动窗口
│   ├── paths.py               源码运行与打包运行的路径适配
│   ├── app.py                 主窗口（菜单 / 工具栏 / 面板 / 线程调度）
│   ├── editor.py              代码编辑器（行号 / 高亮 / 自动缩进 / 注释切换）
│   ├── chipdialog.py          可搜索的芯片选择对话框
│   ├── workers.py             编译 / 仿真 / 烧录 / 串口监视后台线程
│   └── theme.py               深色主题样式表
├── examples/                  hello.py / blink.py / walk_light.py / uart_echo.py / lookup.py
├── history/                   v1.1.0 完整源码快照（只读备份）
├── tests/                     核心测试 41 项 + IDE 冒烟测试 10 项
├── installer/py51Studio.nsi   NSIS 安装包脚本（快捷方式 / 注册表 / 卸载项 / 静默安装）
├── tools/                     图标生成、zip 打包、便携版 NSIS 3.10
├── docs/                      界面截图
├── assets/py51.ico            应用图标
├── py51Studio.spec            PyInstaller 打包配置（含体积精简规则）
├── build_exe.bat              一键打包 exe + 便携版 zip
├── build_installer.bat        一键生成便携版 zip + 安装包
├── run.py / run.bat           IDE 启动入口
└── py51.bat                   命令行入口
```

## 🚧 已知限制

- 8051 资源极小，**不支持**：浮点、类、异常、递归、闭包、生成器、默认参数、多模块导入。
- 元组/列表/字典/字符串是**编译期常量**：不能在运行时修改或作为运行时变量传递，需要运行时数据请使用 16 位整数变量；`range()` 步长可为运行时变量，但 `for x in T` 的被遍历对象必须是编译期常量。
- 中断、定时器/PWM/ADC/EEPROM 等外设 API 暂未提供（当前覆盖 GPIO、UART0、软件延时）。
- 延时为软件循环近似；`sleep_us` 只使用低 8 位（0~255 μs）。
- C 后端负数 `//` 与 `%` 为 C 的截断语义，且 `print()` 只能作为独立语句。
- ISP 烧录为尽力实现，未经全型号实机验证。
- 发布包仅提供 Windows x64 版本；源码基于 PySide6，理论上可移植到 Linux / macOS，但尚未测试与打包。

## ❓ 常见问题

<details>
<summary><b>需要安装 Keil、SDCC 或 Python 吗？</b></summary>

都不需要。安装包 / 便携版已自带 Python 3.13、Qt 6、pyserial 和 MSVC 运行库，编译器与汇编器为自研实现，默认流程完全不调用 SDCC。
</details>

<details>
<summary><b>烧录时一直卡在“等待握手”？</b></summary>

请确认：① TXD/RXD 交叉连接；② 点击“烧录”后再给目标板**断电重新上电**；③ 串口未被其他软件占用；④ 所选型号与实际芯片一致。若仍失败，可用 `F6` 生成 HEX 后交给官方 STC-ISP 烧录。
</details>

<details>
<summary><b>为什么不直接生成 C 代码交给 SDCC？</b></summary>

C 后端依赖外部工具链，且在 8051 上 C 运行时对 XRAM/栈的占用不易控制。自研字节码虚拟机可以精确控制 Flash/XRAM 用量、在编译期做容量校验，并且让“模拟器直接运行 Python 源码”成为可能。C 后端仍作为命令行可选项保留。
</details>

<details>
<summary><b>为什么 12T 芯片（STC89/90）设置 115200 波特率会报错？</b></summary>

12T 器件在 11.0592 MHz 下使用 Timer1 模式 2 最高只能稳定产生 57600 波特率。工具会在编译期校验并给出可用波特率，请降低波特率或提高时钟。
</details>

<details>
<summary><b>支持 STC32 吗？</b></summary>

STC32 是 80251 内核，不能执行 8051 指令集。目前可在芯片库中选择并查看参数，但编译功能禁用；后续如有需要可单独实现 80251 后端。
</details>

## 🤝 参与贡献

欢迎提交 Issue 和 Pull Request！

- **报告问题**：请附上系统版本、芯片型号、复现代码与完整报错信息。
- **新增芯片型号**：编辑 `py51/devices.py` 中的型号表，并补充对应测试。
- **提交代码前**：请确保 `tests/test_py51.py` 与 `tests/test_ide_smoke.py` 全部通过。

```bat
git clone https://github.com/Asdqq12316/py51-studio.git
cd py51-studio
pip install PySide6-Essentials pyserial
python -m unittest tests.test_py51 tests.test_ide_smoke -v
```

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源，Copyright (c) 2026 Asdqq12316。

---

<div align="center">

**如果这个项目对你有帮助，欢迎点一个 ⭐ Star！**

</div>
