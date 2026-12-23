<div align="center">

# py51 Studio

**用 MicroPython 风格的 Python 直接开发 STC 8051 单片机**

把 `.py` 源码编译成标准 Intel HEX，内置 8051 仿真器与 STC 串口 ISP 烧录 —— 像 Thonny 一样简单，但更现代。

[![Version](https://img.shields.io/badge/version-1.2.0-blue.svg)](../../releases/latest)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Qt](https://img.shields.io/badge/Qt-6.12-41CD52?logo=qt&logoColor=white)](https://www.qt.io/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?logo=windows&logoColor=white)](../../releases/latest)
[![Dependencies](https://img.shields.io/badge/dependencies-bundled-success)](#-零依赖安装即用)
[![Tests](https://img.shields.io/badge/tests-73%20passed-brightgreen)](#-测试)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[下载安装包](../../releases/latest) · [内网远程操作](#-内网远程操作浏览器访问) · [快速开始](#-快速开始) · [语言支持](#-支持的语言子集) · [芯片列表](#-芯片支持) · [常见问题](#-常见问题)

![py51 Studio 主界面](docs/screenshot_main.png)

</div>

---

## 📖 目录

- [项目简介](#-项目简介)
- [功能特性](#-功能特性)
- [界面预览](#-界面预览)
- [零依赖：安装即用](#-零依赖安装即用)
- [内网远程操作（浏览器访问）](#-内网远程操作浏览器访问)
- [快速开始](#-快速开始)
- [支持的语言子集](#-支持的语言子集)
- [内置常用库](#-内置常用库)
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

### 🆕 1.2.0 更新

- 新增 **内网远程操作（Web 版）**：在部署机运行 `py51Studio.exe --server`（或开始菜单「启动内网 Web 服务」/ 便携版 `start_server.bat`），局域网内任意设备用浏览器访问 `http://<服务器IP>:8765/` 即可完成编辑、编译 HEX、8051 仿真、HEX 下载、ISP 烧录与串口监视，**客户端无需安装任何软件或 Python 环境**。详见[内网远程操作](#-内网远程操作浏览器访问)。
- Web 后端基于 Python 标准库 `http.server`，与桌面版共用同一套编译器 / 模拟器 / ISP / 54 个内置库；前端为单页离线应用（无外网 CDN），支持深色 / 浅色 / 高对比主题、内置库浏览与示例插入、源码草稿本地保存。
- 服务器支持可选访问口令（`--token`）、同源 CSP、路径白名单、源码与仿真周期上限、串口独占锁；源码只在编译器与 8051 模拟器中解释执行，**不在服务器执行任意 Python 代码**。
- 安装包与便携版改造：自带 Python 3.13 解释器与标准库、Web 前端、离线启动脚本；桌面 IDE 与内网 Web 服务共用同一个自带完整环境的可执行程序，实现开箱即用、完全离线。
- 运行环境自检新增「内网 Web 服务」检查项（共 9 项，本地回环验证 HTTP API、口令鉴权、编译与仿真）；新增 `tests/test_webserver.py`（11 项），测试总数 73 项全部通过。

### 🆕 1.1.2 更新

- 新增 **54 个内置常用库**（`py51/lib/*.py`）：`import ssd1306`、`from math import gcd`、`import lcd1602`、`import dht11` 等**直接调用即可**，无需安装或拷贝任何库文件；编译器按需把库内联进程序，只有真正调用的函数才生成字节码。
- 覆盖显示（SSD1306 OLED、LCD1602/2004、MAX7219、HT1621、TM1637）、通信（软件 I2C/SPI、单总线、软件串口、Modbus 校验）、传感器（DS18B20、DHT11/22、HC-SR04、BH1750、MPU6050、HX711、红外、旋转编码器）、执行器（舵机、步进电机、WS2812、软件 PWM、蜂鸣器）、存储与时钟（EEPROM、DS1302、DS3231）以及数学/算法/数据结构工具库。
- 运行时新增 Flash 常量表读取（`TLOAD8/TLOAD16`）与 XRAM 字节数组（`bytearray(n)` 及 `LOAD8/STORE8`）指令，使常量元组/字符串支持运行时下标访问，库与用户程序都能使用小型缓冲区。
- **界面重写与优化**：左侧新增「内置库」面板（分类浏览、搜索、函数列表、示例代码一键新建/插入/复制），新增无文件时的欢迎页，重构活动栏、侧栏与主题样式；按 `Ctrl+Shift+L` 打开内置库，`Ctrl+Shift+E` 切换资源管理器。
- 新增示例 `examples/library_demo.py`、`examples/oled_demo.py`；运行环境自检新增「内置常用库」检查项（共 8 项）。

### 🆕 1.1.1 更新

- 界面布局优化：左侧活动栏、资源管理器侧栏、多标签编辑器、底部面板与蓝色状态栏；支持 `Ctrl+Shift+E` 切换侧栏、`Ctrl+J` 切换底部面板。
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
| 🖥 **图形 IDE** | PySide6 深色界面：活动栏 + 资源管理器 / 内置库侧栏 + 多标签编辑器 + 底部面板 + 状态栏 + 欢迎页；支持深色 / 浅色 / 高对比三套主题；代码编辑（行号、语法高亮、自动缩进、`Ctrl+/` 注释）、问题面板、串口监视器、芯片信息面板 |
| 📚 **内置常用库** | **54 个常用库**直接 `import` 调用：ssd1306、lcd1602/2004、i2c、spi、dht11/22、ds18b20、servo、pid、crc、base64 等；IDE 内置库面板可搜索、查看函数与示例，一键新建/插入代码 |
| 🔌 **芯片库** | 内置 **175 个 STC 型号**（STC89/90/12/15/8A/8G/8H/8C/32），可搜索选择，按型号自动适配 Flash / XRAM / 串口 / 时钟 |
| 🧩 **自研编译器** | 基于 `ast` 的 Python 子集编译器 → 16 位栈式虚拟机字节码；内置 8051 汇编器与运行时，**直出 Intel HEX** |
| 🧮 **编译期常量折叠** | 只赋值一次的常量、元组/列表/字典/字符串、f-string、解包、展开循环与纯函数调用在**编译阶段直接算好**：不占 XRAM、不生成多余字节码 |
| ▶️ **仿真运行** | 内置 8051 指令集模拟器（含 UART、端口、SFR）：不接硬件也能运行代码，直接看到 `print` 输出与引脚电平变化 |
| ⚡ **串口烧录** | 内置 STC 串口 ISP（冷启动握手 → 擦除 → 编程 → 选项字节），支持 STC89 与 STC12 两套协议 |
| 🔧 **C 后端（可选）** | 同一份 Python 代码可翻译为 C，再调用 **SDCC** 编译出 HEX（需本机安装 SDCC，仅命令行 `--backend c`） |
| 🌐 **内网 Web 服务** | `py51Studio.exe --server` 一键部署：浏览器远程编辑 / 编译 / 仿真 / 下载 HEX / ISP 烧录 / 串口监视，客户端零安装、离线可用、可选口令保护 |
| ⌨️ **命令行工具** | `build` / `sim` / `flash` / `devices` / `gui` / `serve` 子命令，方便脚本化、批量构建与自动化测试 |
| 🧪 **环境自检** | 一键检查 Qt、pyserial、芯片库、示例资源、编译、仿真、内置库、烧录与内网 Web 服务是否完好（9 项），输出文本/JSON 报告 |

## 🖼 界面预览

| 启动进度窗口 | 芯片选择（175 型号可搜索） |
| :---: | :---: |
| ![启动进度](docs/screenshot_splash.png) | ![芯片选择](docs/screenshot_chip.png) |

| 安装版运行效果（仿真输出） |
| :---: |
| ![安装版运行效果](docs/screenshot_installed.png) |

界面采用现代化编辑器布局：左侧活动栏与「文件 / 内置库」侧栏、中间多标签编辑器（无文件时显示欢迎页）、底部面板与状态栏。主题可在「视图 → 主题」中切换为深色、浅色或高对比，语法高亮与启动页会同步更新。

## 📦 零依赖：安装即用

**用户无需安装 Python、Qt、pyserial、VC++ 运行库或任何其他环境，也无需联网。** 发布包已把运行所需的全部组件打进程序：

| 自带组件 | 说明 |
| --- | --- |
| Python 3.13 解释器 | `python313.dll` + 标准库（打包进 `_internal`） |
| Qt 6.12 / PySide6 6.12.1 | 图形界面框架、`qwindows.dll` 平台插件、MSVC 运行库（`MSVCP140*.dll`、`VCRUNTIME140*.dll`、`ucrtbase.dll`） |
| pyserial 3.5 | 串口枚举、ISP 烧录、串口监视器 |
| 编译器与运行时 | Python 子集编译器 + 8051 汇编器 + 虚拟机运行时 + 模拟器，**默认直出 HEX，不依赖 SDCC** |
| 内网 Web 服务 | `http.server` 等标准库模块 + 离线前端（`py51/web/index.html`、`app.css`、`app.js`）+ `start_server.bat` |
| 资源 | 应用图标、7 个示例程序、54 个内置库（`py51/lib`）、README |

> 源码中的 `--backend c`（调用 SDCC）只是可选实验后端，图形界面与默认流程完全不使用它，因此发布包不需要 SDCC。

### 方式一：安装包（推荐）

前往 [Releases](../../releases/latest) 下载 `py51Studio-Setup-1.2.0.exe`（约 20 MB）：

1. 欢迎页 → 选择安装目录（默认 `%LOCALAPPDATA%\Programs\py51Studio`，**按用户安装，无需管理员权限**）→ 安装（约 10 秒）→ 完成页可勾选“立即运行”。
2. 自动创建开始菜单文件夹 `py51 Studio`（桌面版、启动内网 Web 服务、卸载）和桌面快捷方式，并在“设置 → 应用 → 已安装的应用”注册卸载项。
3. 卸载：从开始菜单或“已安装的应用”运行卸载程序；会删除程序目录、快捷方式与注册表项，保留 `%LOCALAPPDATA%\py51Studio` 下的用户示例与输出文件。
4. 支持静默安装/卸载，便于批量部署：

```bat
py51Studio-Setup-1.2.0.exe /S                            :: 静默安装到默认目录
py51Studio-Setup-1.2.0.exe /S /D=D:\Tools\py51Studio      :: 静默安装到指定目录（/D= 必须放在最后）
"%LOCALAPPDATA%\Programs\py51Studio\uninstall.exe" /S     :: 静默卸载
```

### 方式二：便携版（免安装）

- 下载 `py51Studio-win64.zip`（约 29 MB），解压后双击 `py51Studio.exe` 启动桌面 IDE，或双击 `start_server.bat` 启动内网 Web 服务。
- 采用目录版（onedir）打包，启动无需解压临时文件。
- 分发时请复制整个 `py51Studio` 文件夹，`py51Studio.exe` 依赖同目录的 `_internal`。

### 运行细节

- 启动时先显示**带进度条的启动窗口**，依次提示“加载主题样式 → 加载芯片型号库 → 创建编辑器与面板 → 初始化菜单与工具栏 → 加载示例 → 完成”。
- 首次运行会把内置示例复制到 `%LOCALAPPDATA%\py51Studio\examples`，可自由修改保存；未保存文件编译出的 HEX 输出到 `%LOCALAPPDATA%\py51Studio\build`。

### 运行环境自检

安装或解压后，可以一键确认所有自带依赖完好：

- **IDE 菜单**：`帮助 → 运行环境自检…`，逐项检查 Qt 图形库、pyserial、芯片型号库、示例与图标资源、编译器直出 HEX、内置 8051 仿真、内置常用库、串口烧录模块、内网 Web 服务（共 9 项）。
- **命令行**（自动化/排障）：

```bat
py51Studio.exe --selftest report.json
:: 或
set PY51_SELFTEST=report.json && py51Studio.exe
```

自检不弹窗口，完成后把结果写入 JSON 并以退出码 `0`（全部通过）/ `2`（存在失败）返回。

## 🌐 内网远程操作（浏览器访问）

从 1.2.0 起，py51 Studio 可**在内网部署为一台 Web 服务器**：用户只需在浏览器打开指定链接，即可远程完成全部开发操作，无需在客户机安装 py51 Studio、Python、Qt 或任何依赖，也不必在客户机启动客户端程序。

### 网络访问方式

| 项目 | 说明 |
| --- | --- |
| 访问协议 | 内网 **HTTP**（默认 `http://<部署机内网IP>:8765/`）；如需 HTTPS，可在前置 Nginx / Caddy 反向代理上配置内网自签证书 |
| 默认端口 | `8765`（可通过 `--port` 修改） |
| 监听地址 | 默认 `0.0.0.0`（接受内网所有网卡连接）；仅本机用 `--host 127.0.0.1` |
| 客户端要求 | 任意现代浏览器（Chrome / Edge / Firefox 等），**零插件、零安装、零外网访问** |
| 防火墙 | 在部署机防火墙放行 TCP 端口 `8765`（或自定义端口），并仅对内网网段开放 |
| 访问保护 | 可选口令：`--token 你的口令`，浏览器首次访问弹出输入框；请求头 `X-Py51-Token` / `Authorization: Bearer` 或 URL `?token=` 均可 |
| 串口接入 | ISP 烧录与串口监视器操作的是**服务器主机**上的串口，目标板需连接到部署机；客户机只负责编辑与查看 |

**部署机启动（三选一，均自带 Python 环境，无需安装任何依赖）：**

```bat
:: 1) 安装版开始菜单：py51 Studio → 启动内网 Web 服务
:: 2) 便携版目录：双击 start_server.bat
:: 3) 命令行（安装包 / 便携版 / 源码均可）：
py51Studio.exe --server --host 0.0.0.0 --port 8765 --token mypass
:: 源码方式：python -m py51 serve --host 0.0.0.0 --port 8765 --token mypass
```

随后在**同一内网**的浏览器访问 `http://<部署机IP>:8765/`（如 `http://192.168.1.10:8765/`），输入口令即可使用。按 `Ctrl+C` 停止服务。

### 服务器部署架构

```
┌───────────────────────────────────────────────────────────────────┐
│                       内网客户端（零安装）                          │
│   任意设备浏览器  ── HTTP / SSE ──▶  http://<部署机IP>:8765/        │
│   （HTML/CSS/JS 全部由服务器下发，无外网 CDN）                        │
└───────────────────────────────┬───────────────────────────────────┘
                                │ 内网 TCP
┌───────────────────────────────▼───────────────────────────────────┐
│  部署机：py51Studio.exe --server （自带 Python 3.13 + 全部依赖）     │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │  Web 层：py51/webserver.py（标准库 ThreadingHTTPServer）      │  │
│  │    · 静态前端  /  /static/*         · API  /api/*            │  │
│  │    · 口令鉴权 / 同源 CSP / 路径白名单 / 长度与周期上限         │  │
│  │    · 串口独占锁（ISP 烧录与 SSE 串口监视串行化）               │  │
│  ├─────────────────────────────────────────────────────────────┤  │
│  │  核心层：py51/（纯标准库）                                    │  │
│  │    compiler / libraries(54) / runtime / asm8051 / pipeline   │  │
│  │    sim8051(8051 模拟器) / devices(175) / isp / hexfile        │  │
│  └───────────────────────────────┬─────────────────────────────┘  │
│                                  │ 本地串口（COMx / ttyUSBx）       │
│                            ┌─────▼─────┐                          │
│                            │ STC 8051  │  目标板                   │
│                            └───────────┘                          │
└───────────────────────────────────────────────────────────────────┘
```

**关键设计：**

- **前后端分离、计算集中在服务器**：浏览器只负责编辑与展示；编译、仿真、HEX 生成、ISP 协议都在部署机执行，因此客户机可以是低配电脑、平板甚至手机。
- **Web 服务零第三方框架**：后端只用 Python 标准库（`http.server`、`urllib`、`mimetypes`、`threading` 等），因此服务器模式**不加载 Qt**，内存占用低、启动快，也减少攻击面。
- **无状态 API + 独占串口锁**：`/api/build`、`/api/simulate` 为无状态纯计算，可并发；串口是独占硬件资源，由全局互斥锁串行化，避免多用户同时烧录冲突。
- **安全边界**：用户源码仅交给 py51 编译器与 8051 模拟器解释执行，**服务端从不 `exec`/`eval` 用户 Python 代码**；静态资源限定在内置 `py51/web` 目录并按文件名白名单校验；CSP 限制为 `default-src 'self'`，前端不加载任何外部资源。

**主要 HTTP 接口：**

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/` `/static/*` | 离线 Web IDE 前端（index.html / app.css / app.js） |
| GET | `/api/meta` | 版本、175 个型号、54 个内置库目录、示例列表 |
| POST | `/api/build` | 编译源码 → Intel HEX、Flash/XRAM 占用、函数与全局变量、警告 |
| POST | `/api/simulate` | 编译并在内置 8051 模拟器运行，返回输出、机器周期与端口写入 |
| POST | `/api/flash` | 通过服务器串口 ISP 烧录（源码或 HEX），返回烧录日志 |
| GET | `/api/ports` | 枚举服务器可用串口 |
| GET | `/api/serial/stream` | SSE 串口监视器实时输出 |
| GET | `/api/example` `/api/library` | 读取内置示例 / 内置库源码（白名单） |
| GET | `/api/health` | 服务健康状态与版本 |

### 安装包内置依赖清单（含 Python）

安装包（`py51Studio-Setup-1.2.0.exe`）、便携版（`py51Studio-win64.zip`）与目录版均为 **PyInstaller onedir 打包**，同一个 `py51Studio.exe` 既可启动桌面 IDE，也可通过 `--server` 启动内网 Web 服务。全部依赖随程序内置，**不依赖用户或部署机已安装的任何环境**：

| 内置组件 | 版本 / 内容 | 作用 | 来源 |
| --- | --- | --- | --- |
| **Python 解释器与标准库** | CPython 3.13（`python313.dll` + 标准库：`http.server`、`socketserver`、`urllib`、`mimetypes`、`threading`、`ast` 等） | 运行 IDE、Web 服务与全部编译链路 | PyInstaller 内嵌 |
| **Qt / PySide6** | Qt 6.12 / PySide6 6.12.1（`qwindows.dll` 等平台插件） | 桌面图形界面（仅桌面模式加载） | PyInstaller 内嵌 |
| **pyserial** | 3.5 | 串口枚举、ISP 烧录、串口监视器 | PyInstaller 内嵌 |
| **MSVC 运行库** | `MSVCP140*.dll`、`VCRUNTIME140*.dll`、`ucrtbase.dll` 等 | Python / Qt 在纯净 Windows 上运行所需 | PyInstaller 内嵌 |
| **py51 核心模块** | `compiler` / `bytecode` / `runtime` / `asm8051` / `sim8051` / `pipeline` / `devices` / `isp` / `hexfile` / `libraries` / `webserver` / `cli` | 编译、仿真、烧录、Web 服务全部业务逻辑 | 项目源码 |
| **内置常用库** | `py51/lib/*.py`（54 个，含 `ssd1306.py`、`lcd1602.py`、`i2c.py`、`dht11.py` 等） | 直接 `import` 调用，随编译器内联 | 项目源码 |
| **离线 Web 前端** | `py51/web/index.html`、`app.css`、`app.js` | 浏览器 IDE 界面，零外网 CDN | 项目源码 |
| **启动脚本与资源** | `start_server.bat`、7 个示例程序、应用图标、README | 一键启动服务、示例与文档 | 项目源码 |

> 完整依赖清单可用 `py51Studio.exe --selftest report.json` 与 IDE「帮助 → 运行环境自检…」现场核验（9/9 项通过，含「内网 Web 服务」）。源码运行需自行安装 `PySide6-Essentials` 与 `pyserial`；而发布包已全部内置，无需用户操作。

### 环境隔离与离线可用

1. **独立运行时，与系统环境隔离**：PyInstaller 把 Python 解释器、标准库、第三方库与全部资源收拢在程序目录下的 `_internal/`，运行时只使用自带的这一套环境；**不读取、不修改系统 Python / PATH / site-packages**，不向系统目录写文件，也不注册全局 COM/服务。安装包采用「按用户安装」，无需管理员权限。
2. **程序与用户数据分离**：程序目录保持只读语义；用户示例、编译输出、设置与自检报告写入 `%LOCALAPPDATA%\py51Studio\`，卸载时删除程序目录但保留用户数据，避免升级丢文件。
3. **完全离线**：编译、汇编、HEX 生成、仿真、烧录与 Web 前端**全部本地闭环**——无需联网、无在线授权、无遥测、无 CDN、无字体/脚本外链；Web 服务的 CSP 为 `default-src 'self'`，浏览器只与部署机同源通信。安装过程同样不下载任何依赖。
4. **可核验的零依赖**：环境自检在打包后的 exe 中实际执行「编译 → 生成 Intel HEX → 8051 仿真 → 库调用 → 本地回环启动 Web 服务并请求 HTTP API」，确保自带环境真实可用，而非仅打包了文件。
5. **服务器模式更轻量**：`--server` 分支在导入 Qt 之前分流，Web 服务运行时不加载图形库，纯标准库 + py51 核心即可对外服务；可长期驻留在内网主机上。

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
| 内置库 | `Ctrl+Shift+L` | 打开左侧「内置库」面板，搜索、查看函数与示例代码 |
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
python -m py51 serve --host 0.0.0.0 --port 8765 --token mypass  :: 启动内网 Web 服务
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
| 模块 | `time.sleep_ms(ms)`、`time.sleep_us(us)`、`machine.Pin`、`machine.UART`、`micropython.const`；以及 **54 个内置库**（`import 库名` / `from 库名 import 函数`，见[内置常用库](#-内置常用库)） |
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
- **限制**：这些常量是“编译期值”，不能作为运行时变量传递或修改（`T[0] = 5`、`L.append()`、把常量元组传给需要运行时参数的函数都会给出明确报错）；运行时数据仍使用 16 位整数变量（`bytearray(n)` 字节缓冲区除外，支持运行时下标读写）。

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

## 📚 内置常用库

py51 Studio 内置 **54 个常用库**，源码位于 `py51/lib/*.py`（py51 子集编写）。**无需安装、无需拷贝文件，`import` 即可直接调用**：

```python
import ssd1306                 # OLED 显示
ssd1306.init(12, 14)           # SDA=12, SCL=14
ssd1306.clear()
ssd1306.text(0, 0, "Hello")
ssd1306.show()

from math import gcd, map_range
print(gcd(12, 18), map_range(512, 0, 1023, 0, 100))   # 6 50

import crc
print(crc.crc8("123456789"), crc.crc16("123456789"))  # 161 5868
```

工作原理：编译器在遇到 `import 库名` / `from 库名 import ...` 时读取库源码并按名字前缀**内联**到当前程序，只有真正被运行时调用的函数才会生成字节码；参数全为常量的纯库函数（如 `math.gcd`、`crc.crc8("...")`、`base64.encode("...")`）仍在**编译期直接求值**，不占 XRAM。也可以直接打开左侧「内置库」面板（`Ctrl+Shift+L`）搜索库、查看函数列表与示例，一键新建示例文件或插入代码。

### 库列表

| 分类 | 库 | 说明 |
| --- | --- | --- |
| 显示 | `ssd1306` | SSD1306 128×64 OLED（软件 I2C，1KB 显存、5×7 字库、`text/rect/pixel/show`） |
| 显示 | `lcd1602` / `lcd2004` | LCD1602 / LCD2004 字符液晶（4 位并行，`print("...")` / `print_at(row, col, "...")` 逐字符展开） |
| 显示 | `max7219` | MAX7219 LED 点阵 / 数码管（三线，`setup/clear/show_row`） |
| 显示 | `ht1621` | HT1621 段码液晶驱动（`command/write/clear`） |
| 显示 | `tm1637` | TM1637 四位七段数码管（`show_number/show_digits/brightness`） |
| 显示 | `font` | 5×7 ASCII 点阵字库与查询函数 |
| 通信 | `i2c` | 软件 I2C（`init/start/stop/write_byte/read_byte/write_reg/read_reg/probe`） |
| 通信 | `spi` | 软件 SPI（`init/transfer/write/read`） |
| 通信 | `onewire` | 单总线位模拟（`reset/write_byte/read_byte`） |
| 通信 | `softuart` | 软件串口发送（`init(pin, baud)`、`write("文本")`、`write_byte`） |
| 通信 | `pcf8574` | PCF8574 I2C 8 位 IO 扩展（`write/read/set_bit/clear_bit`） |
| 传感器 | `ds18b20` | DS18B20 温度（`init(pin)`、`read_c10()` 单位 0.1°C、`read_c()`） |
| 传感器 | `dht11` / `dht22` | DHT11 / DHT22 温湿度（`read()` 成功返回 1，结果在 `dht11.temp` / `dht11.humi`、`dht22.temp10` / `dht22.humi10`） |
| 传感器 | `hcsr04` | HC-SR04 超声波测距（`init(trig, echo)`、`read_cm()`） |
| 传感器 | `bh1750` | BH1750 光照强度（I2C，`read_lux()` / `read_lux10()`） |
| 传感器 | `mpu6050` | MPU6050 六轴（I2C，`accel_x/y/z`、`gyro_x/y/z`、`temp_raw`、`who_am_i`） |
| 传感器 | `hx711` | HX711 称重 ADC（`read_raw/set_offset/set_scale/read`） |
| 传感器 | `ir` | NEC 红外遥控接收（`init(pin)`、`read_cmd()`） |
| 传感器 | `keypad` | 4×4 矩阵键盘扫描（`init(8 个引脚)`、`scan()` 返回 0~15 / -1） |
| 传感器 | `encoder` | 旋转编码器（`init(a, b)`、`update()`、`position()`） |
| 执行器 | `servo` | 舵机（`init(pin)`、`write_deg(0..180)`、`hold(deg, ms)`） |
| 执行器 | `stepper` | 28BYJ-48 步进电机（`init(4 相引脚)`、`step(steps, dir, delay_ms)`、`release()`） |
| 执行器 | `ws2812` | WS2812 RGB 灯珠（`init(pin, count)`、`set_pixel/fill/show`，最多 32 颗） |
| 执行器 | `pwm` | 软件 PWM（`pulse(pin, level, cycles)`、`blink`） |
| 执行器 | `tone` | 蜂鸣器发声（`play(pin, freq, ms)`、`beep`、`siren`） |
| 执行器 | `gpio` | GPIO 快捷操作（`write/read/toggle/pulse`） |
| 存储/时钟 | `eeprom` | 24Cxx I2C EEPROM（`write_byte/read_byte/write_u16/read_u16`） |
| 存储/时钟 | `ds3231` | DS3231 RTC（I2C，`seconds/minutes/hours/day/month/year/set_time/set_date/temp_c10`） |
| 存储/时钟 | `ds1302` | DS1302 RTC（三线，`read_reg/write_reg/seconds/minutes/hours/set_time`） |
| 数学 | `math` | 整数数学（`isqrt/gcd/lcm/clamp/sign/muldiv/map_range/lerp/min3/max3/pow_mod`） |
| 数学 | `fixed` | Q8.8 定点数（`from_int/to_int/mul/div/sqrt/sin_deg/cos_deg`） |
| 数学 | `bits` | 位操作（`set_bit/clear_bit/toggle_bit/test_bit/get_bits/set_bits/popcount/reverse8/parity`） |
| 数学 | `bcd` | BCD 码转换（`to_bcd/from_bcd/bcd_add/to_bcd16/from_bcd16`） |
| 数学 | `units` | 单位换算（`c_to_f10/adc_to_mv/adc_to_pct/us_to_cm/pulses_to_rpm/ms_to_hz`） |
| 数学 | `random` | 伪随机数（`seed/randint/randrange/getrandbits/randbool`） |
| 数学 | `vector` | 2D/3D 向量运算（`dot2/cross2/dist2_sq/dot3/manhattan3`） |
| 数学 | `calendar` | 日期计算（`is_leap/days_in_month/day_of_year/day_of_week/valid_date/hms_to_sec`） |
| 算法 | `crc` | CRC-8 / CRC-16 / 累加和 / XOR / LRC（常量字符串直接算，另有逐字节 `*_update`） |
| 算法 | `checksum` | 校验和（`xor8/sum8/lrc/fletcher16` 及逐步更新函数） |
| 算法 | `modbus` | Modbus RTU CRC-16（`crc16/crc16_step/crc_lo/crc_hi/check`） |
| 算法 | `filter` | 数字滤波（`ema/avg3/median3/deadband/init/update`） |
| 算法 | `pid` | PID 控制（`init/set_target/set_limits/reset/update`） |
| 算法 | `base64` | Base64 编解码（`encode/decode`，编译期字符串求值） |
| 算法 | `hexutil` | 十六进制工具（`to_hex/hex_byte/hex16/from_hex/nibble`） |
| 算法 | `strutil` | 字符串工具（`reverse/upper/lower/strip/starts/ends/contains/count/replace/join` 等） |
| 算法 | `sort` | 排序（运行时字节缓冲 `add/run/get`；常量序列 `asc/desc` 编译期完成） |
| 算法 | `search` | 常量序列查找（`index/contains/count/max_of/min_of`） |
| 算法 | `statistics` | 统计（`total/mean/median/span/min_of/max_of`） |
| 数据结构 | `ringbuf` | 环形缓冲（`push/pop/peek/count/clear`，容量 64 字节） |
| 数据结构 | `queue` | 定长队列（FIFO，16 个 16 位整数） |
| 数据结构 | `stack` | 定长栈（LIFO，16 个 16 位整数） |
| 系统 | `fmt` | 串口格式化输出（`write_hex_byte/write_hex16/write_bin8/write_uint/write_fixed/newline`） |

### 使用说明与限制

- **直接调用**：`import ssd1306` 后使用 `ssd1306.init(...)`；或 `from math import gcd` 后直接 `gcd(12, 18)`。字符串参数只支持常量字符串（如 `lcd1602.print("Hello")`、`softuart.write("Hi")`），编译器会按字符展开成逐字节/逐字符调用。
- **引脚参数**：硬件类库统一接受**引脚号整数**（规则同 `Pin`：端口 × 8 + 位，如 12 = P1.4），库内部自行完成 GPIO 位模拟，不依赖硬件 I2C/SPI 外设；没有硬件外设的型号也能使用。
- **XRAM 占用**：带缓冲的库在 `import` 时静态分配 XRAM：`ssd1306` 需 1024 字节（建议 STC8H8K64U 等 XRAM 充足的型号，STC89C52RC 仅 256 字节无法容纳）；`ws2812` 96 字节、`ringbuf` 64 字节、`queue`/`stack`/`sort` 32 字节。其余库仅占用少量变量。
- **显示类库**：`ssd1306.text(x, y, "常量")`、`lcd1602.print("常量")`、`lcd1602.print_at(row, col, "常量")` 在编译期逐字符展开；绘制完成后需调用 `show()` 刷新到屏幕（LCD 为实时写入）。
- **时序精度**：软件 I2C/SPI/单总线/WS2812 等由 GPIO 翻转 + `sleep_us` 实现，延时为软件循环近似，实际时序受主频与时钟设置影响；模拟器可验证逻辑与指令流程，但不能替代实机波形验证。
- **纯函数常量求值**：`crc8("...")`、`base64.encode("...")`、`search.index(T, 20)`、`statistics.mean(T)` 等要求参数为常量，结果在编译期算出；参数为运行变量时请使用对应的运行时函数（如 `crc.crc8_update`、`sort` 缓冲）。
- **未内置的库**：当前仅支持内置库内联，不支持从本地目录导入自定义模块；可将代码直接写在主程序中，或参考 `py51/lib/*.py` 的写法扩展内置库。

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

产物位于 `dist/`：`py51Studio/`（可执行目录，含 `start_server.bat`）、`py51Studio-win64.zip`、`py51Studio-Setup-1.2.0.exe`。

### 启动速度说明

- 早期版本样式表里有一条通配规则 `* { outline: none; }`，会让 Qt 在每次添加控件时重复计算样式，导致主窗口构造耗时约 3.8~8.5 秒；已移除，现在窗口构造约 0.1~0.3 秒。
- 其余模块（编译器、模拟器、pyserial、烧录）全部延迟到首次使用时才导入，启动只加载界面必需内容。
- 启动窗口采用不透明无边框窗口（Windows 上“置顶/分层窗口 + 自绘”的首次绘制可能慢数秒）。
- 可用环境变量 `PY51_TIMING=1`（或指定文件路径）输出各阶段启动耗时。

## 🧪 测试

```bat
python -m unittest tests.test_py51 -v
python -m unittest tests.test_ide_smoke -v
python -m unittest tests.test_webserver -v
```

| 测试套件 | 用例数 | 覆盖内容 |
| --- | :---: | --- |
| `tests/test_py51.py` | 50 | 汇编器编码与错误、设备库、HEX 读写、编译器报错信息（含行号）、语义（算术/整除取整/逻辑/控制流/函数/global/Pin/UART/延时）、编译期常量（元组/列表/字典/字符串/f-string/解包/展开循环/纯函数折叠/常量传播）、构建与容量校验、示例程序仿真、C 代码生成、ISP 帧校验、内置库目录与全部示例编译、库函数仿真（数学/定点/字符串/校验/数据结构/SSD1306 绘制/GPIO） |
| `tests/test_ide_smoke.py` | 12 | IDE 离屏启动、编译、仿真、报错定位、Shell、芯片对话框、编辑器行为、运行环境自检、启动进度、截图、主题与视图切换、内置库浏览面板、欢迎页与空状态 |
| `tests/test_webserver.py` | 11 | Web API（元数据/编译/仿真/示例与库/源码上限）、HTTP 离线前端与 CSP、目录穿越拦截、口令鉴权、接口往返、编译错误码、`--server` 启动分支 |

## 📁 项目结构

```
py51Studio/
├── py51/                      核心编译链路（仅依赖标准库）
│   ├── __main__.py / cli.py   命令行入口（build / sim / flash / devices / gui / serve）
│   ├── devices.py             175 个 STC 型号数据库
│   ├── asm8051.py             8051 汇编器（两遍扫描，全指令集）
│   ├── sim8051.py             8051 指令集模拟器（含 UART / 端口 / SFR）
│   ├── bytecode.py            虚拟机字节码定义与反汇编
│   ├── compiler.py            Python 子集 → 字节码（含编译期常量折叠、库内联）
│   ├── libraries.py           内置库加载、AST 内联变换与库目录（54 个库的元数据）
│   ├── lib/                   54 个内置库源码（ssd1306.py、lcd1602.py、i2c.py、dht11.py 等）
│   ├── runtime.py             运行时汇编生成（启动 / UART / VM / 引脚 / 延时 / 表与字节数组）
│   ├── pipeline.py            编译流水线（build / simulate）
│   ├── cbackend.py            C 后端（调用 SDCC，可选）
│   ├── isp.py                 STC 串口 ISP 烧录
│   ├── hexfile.py             Intel HEX 读写
│   ├── webserver.py           内网 Web 服务（标准库 HTTP API + SSE 串口 + 鉴权）
│   └── web/                   离线 Web IDE 前端（index.html / app.css / app.js）
├── ide/                       图形界面
│   ├── launcher.py            启动器：--server 分流 / 自检模式 / 进度窗口 / 分阶段加载
│   ├── selftest.py            运行环境自检（9 项检查，文本 / JSON 报告）
│   ├── splash.py              带进度条的启动窗口
│   ├── paths.py               源码运行与打包运行的路径适配
│   ├── app.py                 主窗口（菜单 / 工具栏 / 面板 / 线程调度）
│   ├── editor.py              代码编辑器（行号 / 高亮 / 自动缩进 / 注释切换）
│   ├── chipdialog.py          可搜索的芯片选择对话框
│   ├── workers.py             编译 / 仿真 / 烧录 / 串口监视后台线程
│   └── theme.py               深色主题样式表
├── examples/                  hello.py / blink.py / walk_light.py / uart_echo.py / lookup.py / library_demo.py / oled_demo.py
├── history/                   v1.1.0 / v1.1.1 / v1.1.2 完整源码快照（只读备份）
├── tests/                     核心测试 50 项 + IDE 冒烟 12 项 + Web 服务 11 项
├── installer/py51Studio.nsi   NSIS 安装包脚本（快捷方式 / 注册表 / 卸载项 / 静默安装）
├── tools/                     图标生成、zip 打包、便携版 NSIS 3.10
├── docs/                      界面截图
├── assets/py51.ico            应用图标
├── py51Studio.spec            PyInstaller 打包配置（含 Web 前端与离线依赖）
├── build_exe.bat              一键打包 exe + 便携版 zip
├── build_installer.bat        一键生成便携版 zip + 安装包
├── start_server.bat / .sh     一键启动内网 Web 服务（bat 自带 Python 环境）
├── run.py / run.bat           IDE 启动入口
└── py51.bat                   命令行入口
```

## 🚧 已知限制

- 8051 资源极小，**不支持**：浮点、类、异常、递归、闭包、生成器、默认参数、自定义多模块导入（仅支持内置库内联）。
- 内置库中的硬件驱动均为 GPIO 位模拟（软件 I2C/SPI/单总线等），不访问硬件外设寄存器；时序为软件近似，未经全型号实机验证，请以实机测试为准。`ssd1306` 需要约 1KB XRAM。
- 元组/列表/字典/字符串是**编译期常量**：不能在运行时修改或作为运行时变量传递，需要运行时数据请使用 16 位整数变量；`range()` 步长可为运行时变量，但 `for x in T` 的被遍历对象必须是编译期常量。
- 硬件级中断、定时器、ADC 等外设寄存器 API 暂未提供（当前覆盖 GPIO、UART0、软件延时，以及基于它们的内置库；EEPROM/时钟/传感器等通过外接模块 + GPIO 位模拟使用）。
- 延时为软件循环近似；`sleep_us` 只使用低 8 位（0~255 μs）。
- C 后端负数 `//` 与 `%` 为 C 的截断语义，且 `print()` 只能作为独立语句。
- ISP 烧录为尽力实现，未经全型号实机验证。
- 内网 Web 服务默认使用 HTTP 明文，请仅在可信内网部署，建议启用 `--token` 口令；如需公网或加密传输，请在前面叠加反向代理（HTTPS）与访问控制。Web 版串口烧录 / 监视依赖部署机本地串口。
- 发布包仅提供 Windows x64 版本；源码基于 PySide6，理论上可移植到 Linux / macOS，但尚未测试与打包。Linux 服务器可源码运行 `python3 -m py51 serve`（仅需 Python 3 标准库），或自行按 `py51Studio.spec` 打包为自带 Python 的离线二进制。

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
<summary><b>内置库怎么用？需要自己下载 ssd1306.py 吗？</b></summary>

不需要。所有内置库已随程序打包，直接 `import ssd1306`、`import lcd1602`、`from math import gcd` 等即可调用；左侧「内置库」面板（`Ctrl+Shift+L`）可浏览全部 54 个库的说明、函数列表与示例代码，双击或点“新建示例”即可生成可直接运行的示例文件。库源码内联进程序，只编译实际用到的函数。
</details>

<details>
<summary><b>如何在局域网内让其他人用浏览器远程操作？需要给他们装环境吗？</b></summary>

不需要给客户机装任何东西。在部署机上运行安装包开始菜单的「启动内网 Web 服务」（或 `py51Studio.exe --server --host 0.0.0.0 --port 8765 --token 口令`），放行防火墙端口后，内网设备浏览器访问 `http://部署机IP:8765/` 即可。Python 解释器、编译链路、54 个内置库与 Web 前端全部由部署机自带，客户机零安装、完全离线。详见[内网远程操作](#-内网远程操作浏览器访问)。
</details>

<details>
<summary><b>远程 Web 版安全吗？源码会在服务器上被执行吗？</b></summary>

用户源码只交给 py51 编译器与 8051 模拟器解释执行，服务端**绝不会执行任意 Python 代码**；静态资源有路径白名单、接口有源码长度与仿真周期上限、串口由互斥锁独占、前端受同源 CSP 限制。建议仅部署在可信内网并设置 `--token` 口令；如需 HTTPS，可叠加 Nginx / Caddy 反向代理。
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
