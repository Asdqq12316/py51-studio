"""py51 Studio 内网 Web 服务器（纯 Python 标准库 + py51 核心，零额外依赖）。

浏览器通过内网 HTTP 访问本机即可使用完整的编译 / 仿真 / 烧录 / 串口监视能力，
无需在客户端安装任何软件或 Python 环境。

部署方式：
    py51Studio.exe --server --host 0.0.0.0 --port 8765 [--token 口令]
    python -m py51 serve --host 0.0.0.0 --port 8765 [--token 口令]

安全设计：
    - 仅监听指定地址（默认 0.0.0.0 便于内网访问；可设 127.0.0.1 仅本机）
    - 可选 Bearer / X-Py51-Token 鉴权（常量时间比较）
    - 静态资源仅来自内置 py51/web 目录，白名单文件名 + 路径校验，禁止目录穿越
    - 用户源码只在 py51 编译器 / 8051 模拟器中解释执行，绝不在服务端 exec Python
    - 源码长度、仿真周期上限；串口为独占硬件资源，由全局互斥锁串行化
    - 严格同源 CSP，前端零外部 CDN / 零外网请求，完全离线可用
"""
from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from . import __version__
from . import libraries as libs
from .devices import DEFAULT_DEVICE, all_devices, get as get_device
from .pipeline import BuildError, build, simulate

# ---------------------------------------------------------------------------
# 配置与常量
# ---------------------------------------------------------------------------

MAX_SOURCE_BYTES = 256 * 1024       # 单个源码最大 256KB
MAX_CYCLES_LIMIT = 30_000_000       # 仿真周期上限（防止长时间占用 CPU）
DEFAULT_MAX_CYCLES = 8_000_000
MAX_HEX_BYTES = 2 * 1024 * 1024     # HEX 文本上限 2MB
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}$")
_SERIAL_LOCK = threading.Lock()
_STARTED_AT = time.time()


def web_dir() -> str:
    """内置前端资源目录（源码运行与 PyInstaller 打包共用）。"""
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    if os.path.isdir(d):
        return d
    try:
        from ide import paths
        return os.path.join(paths.bundle_dir(), "py51", "web")
    except ImportError:
        return d


@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8765
    token: str = ""
    max_cycles: int = DEFAULT_MAX_CYCLES
    web_dir: str = ""


def _csp_header() -> str:
    return ("default-src 'self'; "
            "script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; "
            "font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


def _error_message(exc: Exception) -> str:
    """把编译/构建错误转换为可读消息（含 CompileError 的行号信息）。"""
    return str(exc)


# ---------------------------------------------------------------------------
# 业务接口（可直接单元测试，不依赖 HTTP）
# ---------------------------------------------------------------------------

def _examples_dir() -> str:
    """示例目录：优先复用 IDE 的路径适配（打包后自动复制到用户可写目录）。"""
    try:
        from ide import paths
        return paths.examples_dir()
    except ImportError:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")


def api_meta() -> Dict[str, Any]:
    """返回芯片型号、内置库目录、示例列表与版本信息。"""

    devices = []
    for d in all_devices():
        devices.append({
            "name": d.name, "family": d.family, "core": d.core,
            "flash": d.flash, "xram": d.xram, "uarts": d.uarts,
            "clock_mhz": d.clock_mhz, "supported": d.supported,
            "mhz_12t": d.mhz_12t,
        })
    examples = []
    ex_dir = _examples_dir()
    if os.path.isdir(ex_dir):
        for fn in sorted(os.listdir(ex_dir)):
            if fn.lower().endswith(".py"):
                examples.append(fn)
    return {
        "app": "py51 Studio",
        "version": __version__,
        "default_device": DEFAULT_DEVICE,
        "devices": devices,
        "libraries": libs.list_libraries(),
        "categories": libs.library_categories(),
        "examples": examples,
        "library_count": len(libs.library_names()),
        "device_count": len(devices),
    }


def api_example(name: str) -> str:
    if not _SAFE_NAME.fullmatch(name) or not name.lower().endswith(".py"):
        raise ValueError("非法的示例文件名")
    path = os.path.join(_examples_dir(), name)
    if not os.path.isfile(path):
        raise FileNotFoundError("示例不存在: %s" % name)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def api_library(name: str) -> str:
    if not _SAFE_NAME.fullmatch(name) or not name.lower().endswith(".py"):
        raise ValueError("非法的库文件名")
    return libs.get_source(name[:-3])


def api_ports() -> list:
    from . import isp
    return isp.list_serial_ports()


def api_build(payload: Dict[str, Any]) -> Dict[str, Any]:
    src = payload.get("source", "")
    if not isinstance(src, str) or len(src.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError("源码为空或超过 %d 字节" % MAX_SOURCE_BYTES)
    chip = str(payload.get("chip") or DEFAULT_DEVICE)
    dev = get_device(chip)
    clock = payload.get("clock")
    clock_hz = float(clock) * 1e6 if clock not in (None, "") else None
    baud = payload.get("baud")
    baud = int(baud) if baud not in (None, "") else None
    backend = str(payload.get("backend") or "vm")
    keep_asm = bool(payload.get("emit_asm", False))
    res = build(src, dev, clock_hz, baud, backend=backend, keep_asm=keep_asm)
    return {
        "ok": True,
        "hex_text": res.hex_text,
        "chip": res.device.name,
        "core": res.device.core,
        "clock_mhz": round(res.clock_hz / 1e6, 6),
        "baud": res.baud,
        "actual_baud": res.actual_baud,
        "backend": res.backend,
        "code_size": res.code_size,
        "code_limit": res.code_limit,
        "flash_usage_pct": round(res.flash_usage_pct, 1),
        "runtime_size": res.runtime_size,
        "bytecode_size": res.bytecode_size,
        "xram_used": res.xram_used,
        "xram_limit": res.xram_limit,
        "ram_usage_pct": round(res.ram_usage_pct, 1),
        "globals": res.globals,
        "functions": sorted(res.functions),
        "warnings": res.warnings,
        "runtime_asm": res.runtime_asm if keep_asm else "",
        "bytecode_asm": res.bytecode_asm if keep_asm else [],
    }


def api_simulate(payload: Dict[str, Any], max_cycles_limit: int = DEFAULT_MAX_CYCLES) -> Dict[str, Any]:
    src = payload.get("source", "")
    if not isinstance(src, str) or len(src.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError("源码为空或超过 %d 字节" % MAX_SOURCE_BYTES)
    chip = str(payload.get("chip") or DEFAULT_DEVICE)
    dev = get_device(chip)
    clock = payload.get("clock")
    clock_hz = float(clock) * 1e6 if clock not in (None, "") else None
    baud = payload.get("baud")
    baud = int(baud) if baud not in (None, "") else None
    try:
        cycles = int(payload.get("max_cycles") or max_cycles_limit)
    except (TypeError, ValueError):
        cycles = max_cycles_limit
    cycles = max(100_000, min(cycles, max_cycles_limit))
    uart_in = str(payload.get("uart_input") or "").encode("utf-8")
    res = simulate(src, dev, clock_hz, baud, max_cycles=cycles, uart_input=uart_in)
    b = res.build
    return {
        "ok": True,
        "output": res.output,
        "cycles": res.cycles,
        "halted": res.halted,
        "stop_reason": res.stop_reason,
        "port_writes": [[int(p[0]), int(p[1])] for p in res.port_writes[:256]],
        "chip": b.device.name,
        "code_size": b.code_size,
        "code_limit": b.code_limit,
        "flash_usage_pct": round(b.flash_usage_pct, 1),
        "xram_used": b.xram_used,
        "xram_limit": b.xram_limit,
        "ram_usage_pct": round(b.ram_usage_pct, 1),
        "warnings": b.warnings,
    }


def api_flash(payload: Dict[str, Any]) -> Dict[str, Any]:
    """通过服务器所在主机的串口 ISP 烧录（串口由互斥锁串行化）。"""
    from . import isp

    port = str(payload.get("port") or "").strip()
    if not port:
        raise ValueError("请选择烧录串口（服务器端串口）")
    chip = str(payload.get("chip") or DEFAULT_DEVICE)
    dev = get_device(chip)
    clock = payload.get("clock")
    clock_hz = float(clock) * 1e6 if clock not in (None, "") else dev.clock_mhz * 1e6
    baud = int(payload.get("baud") or 115200)
    protocol = str(payload.get("protocol") or "auto")
    magic = payload.get("magic")
    magic = int(magic, 0) if isinstance(magic, str) and magic else (int(magic) if magic else None)

    hex_text = payload.get("hex_text")
    if hex_text:
        if len(hex_text) > MAX_HEX_BYTES:
            raise ValueError("HEX 文件过大")
        image = isp.hex_to_flash_image(hex_text, dev.code_limit)
        source_kind = "HEX"
    else:
        src = payload.get("source", "")
        if not isinstance(src, str) or len(src.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise ValueError("源码为空或超过 %d 字节" % MAX_SOURCE_BYTES)
        cb = payload.get("clock") if clock_hz is not None else None
        try:
            res = build(src, dev, clock_hz, baud)
        except Exception as exc:
            raise BuildError("编译失败: %s" % _error_message(exc)) from exc
        image = bytes(res.image)
        source_kind = "源码（已编译）"
    # 使用不换行日志收集，便于 JSON 返回
    log_lines: list = []

    def _log(line: str) -> None:
        log_lines.append(str(line))

    with _SERIAL_LOCK:
        isp.flash_device(dev, port, image, baud=baud, clock_hz=clock_hz,
                         protocol=protocol, magic=magic, log=_log)
    return {"ok": True, "chip": dev.name, "port": port, "kind": source_kind,
            "image_bytes": len(image), "log": "\n".join(log_lines)}


def api_serial_stream(port: str, baud: int, stop_event: threading.Event):
    """SSE 串口监视器：读取服务器串口数据并逐块 yield（串口独占）。"""
    import serial

    port = str(port or "").strip()
    if not port:
        raise ValueError("缺少串口号")
    baud = int(baud or 115200)
    with _SERIAL_LOCK:
        try:
            with serial.Serial(port, baud, timeout=0.2) as ser:
                while not stop_event.is_set():
                    try:
                        data = ser.read(256)
                    except serial.SerialException:
                        break
                    if data:
                        yield "data: " + json.dumps({"text": data.decode("utf-8", "replace")},
                                                    ensure_ascii=False) + "\n\n"
        except Exception as exc:  # noqa: BLE001
            yield "event: error\ndata: " + json.dumps({"message": str(exc)}, ensure_ascii=False) + "\n\n"


# ---------------------------------------------------------------------------
# HTTP 层
# ---------------------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    server_version = "py51Web/%s" % __version__
    protocol_version = "HTTP/1.1"

    @property
    def cfg(self) -> ServerConfig:
        return self.server.cfg  # type: ignore[attr-defined]

    def _allowed(self) -> bool:
        token = self.cfg.token
        if not token:
            return True
        given = self.headers.get("Authorization", "")
        if given.lower().startswith("bearer "):
            given = given[7:].strip()
        if not given:
            given = self.headers.get("X-Py51-Token", "")
        if not given:
            qs = parse_qs(urlparse(self.path).query)
            given = (qs.get("token") or [""])[0]
        return bool(given) and hmac.compare_digest(given, token)

    def _send(self, code: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _csp_header())
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj: Any, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _err(self, code: int, msg: str) -> None:
        self._json({"ok": False, "error": msg}, code)

    def _read_json(self) -> Dict[str, Any]:
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Content-Length 无效")
        if n <= 0:
            return {}
        if n > MAX_SOURCE_BYTES + 64 * 1024:
            raise ValueError("请求体过大")
        raw = self.rfile.read(n)
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("请求体不是合法 JSON")
        if not isinstance(obj, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return obj

    def _static(self, filename: str) -> None:
        if not _SAFE_NAME.fullmatch(filename) or "/" in filename or "\\" in filename:
            return self._err(400, "非法资源名")
        root = os.path.abspath(self.cfg.web_dir or web_dir())
        path = os.path.abspath(os.path.join(root, filename))
        if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
            return self._err(404, "资源不存在")
        with open(path, "rb") as fh:
            data = fh.read()
        ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, data, ctype)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send(204, b"", "text/plain")

    def do_GET(self) -> None:  # noqa: N802
        if not self._allowed():
            return self._err(401, "需要访问口令（--token / X-Py51-Token）")
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query)
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/api/health":
                return self._json({"ok": True, "app": "py51 Studio", "version": __version__,
                                   "uptime_s": round(time.time() - _STARTED_AT, 1),
                                   "auth": bool(self.cfg.token),
                                   "library_count": len(libs.library_names()),
                                   "device_count": len(all_devices())})
            if path == "/api/meta":
                return self._json({"ok": True, **api_meta()})
            if path == "/api/ports":
                return self._json({"ok": True, "ports": api_ports()})
            if path == "/api/example":
                return self._json({"ok": True, "name": (qs.get("name") or [""])[0],
                                   "source": api_example((qs.get("name") or [""])[0])})
            if path == "/api/library":
                return self._json({"ok": True, "name": (qs.get("name") or [""])[0],
                                   "source": api_library((qs.get("name") or [""])[0])})
            if path == "/api/serial/stream":
                return self._sse_serial(qs)
            return self._err(404, "未知的 API 路径")
        except (ValueError, FileNotFoundError) as exc:
            return self._err(400, str(exc))
        except Exception as exc:  # noqa: BLE001
            return self._err(500, "%s: %s" % (type(exc).__name__, exc))

    def _sse_serial(self, qs: Dict[str, list]) -> None:
        port = (qs.get("port") or [""])[0]
        try:
            baud = int((qs.get("baud") or ["115200"])[0])
        except ValueError:
            return self._err(400, "波特率无效")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        stop = threading.Event()
        self.server._streams.append(stop)  # type: ignore[attr-defined]
        try:
            for chunk in api_serial_stream(port, baud, stop):
                try:
                    self.wfile.write(chunk.encode("utf-8"))
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    break
        finally:
            if stop in self.server._streams:  # type: ignore[attr-defined]
                self.server._streams.remove(stop)  # type: ignore[attr-defined]

    def do_POST(self) -> None:  # noqa: N802
        if not self._allowed():
            return self._err(401, "需要访问口令（--token / X-Py51-Token）")
        u = urlparse(self.path)
        path = u.path
        try:
            payload = self._read_json()
            if path == "/api/build":
                return self._json(api_build(payload))
            if path == "/api/simulate":
                return self._json(api_simulate(payload, self.cfg.max_cycles))
            if path == "/api/flash":
                return self._json(api_flash(payload))
            return self._err(404, "未知的 API 路径")
        except (ValueError, BuildError, FileNotFoundError) as exc:
            return self._err(400, _error_message(exc))
        except Exception as exc:  # noqa: BLE001
            name = type(exc).__name__
            if name in ("CompileError", "IspError", "SerialException"):
                return self._err(400, _error_message(exc))
            return self._err(500, "%s: %s" % (name, exc))

    def log_message(self, fmt: str, *args: Any) -> None:
        # 精简访问日志，仅记录非静态资源请求
        path = str(args[1]) if len(args) > 1 else ""
        if path.startswith("/api/") or path == "/":
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class Py51HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, cfg: ServerConfig):
        self.cfg = cfg
        self._streams: list = []
        super().__init__(addr, _Handler)

    def shutdown(self) -> None:
        for stop in list(self._streams):
            stop.set()
        super().shutdown()


def create_server(cfg: ServerConfig) -> Py51HTTPServer:
    return Py51HTTPServer((cfg.host, cfg.port), cfg)


def _setup_console() -> None:
    """确保 Windows 控制台以 UTF-8 显示中文启动信息。"""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:  # noqa: BLE001
            pass
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass


def serve_forever(cfg: ServerConfig) -> int:
    _setup_console()
    try:
        httpd = create_server(cfg)
    except OSError as exc:
        sys.stderr.write("无法监听 %s:%d：%s\n" % (cfg.host, cfg.port, exc))
        return 1
    host = cfg.host if cfg.host != "0.0.0.0" else "127.0.0.1"
    url = "http://%s:%d/" % (host, cfg.port)
    print("=" * 64)
    print("py51 Studio %s  内网 Web 服务已启动" % __version__)
    print("  本机访问 : %s" % url)
    if cfg.host == "0.0.0.0":
        print("  内网访问 : http://<本机内网IP>:%d/" % cfg.port)
    print("  访问口令 : %s" % ("已启用（请求头 X-Py51-Token 或 Bearer）" if cfg.token else "未设置（仅限可信内网使用）"))
    print("  前端资源 : %s" % (cfg.web_dir or web_dir()))
    print("  停止服务 : Ctrl+C")
    print("=" * 64)
    sys.stdout.flush()
    try:
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\n服务已停止")
    finally:
        httpd.server_close()
    return 0


def main(argv: Optional[list] = None) -> int:
    p = argparse.ArgumentParser(prog="py51 serve", description="启动 py51 Studio 内网 Web 服务")
    p.add_argument("--server", action="store_true", help="兼容 py51Studio.exe --server 启动方式")
    p.add_argument("--host", default=os.environ.get("PY51_HOST", "0.0.0.0"),
                   help="监听地址，默认 0.0.0.0（内网可访问）；127.0.0.1 仅本机")
    p.add_argument("--port", type=int, default=int(os.environ.get("PY51_PORT", "8765")),
                   help="监听端口，默认 8765")
    p.add_argument("--token", default=os.environ.get("PY51_SERVER_TOKEN", ""),
                   help="访问口令；也可设环境变量 PY51_SERVER_TOKEN")
    p.add_argument("--max-cycles", type=int,
                   default=int(os.environ.get("PY51_MAX_CYCLES", str(DEFAULT_MAX_CYCLES))),
                   help="单次仿真周期上限，默认 %d" % DEFAULT_MAX_CYCLES)
    args = p.parse_args(argv)
    cfg = ServerConfig(host=args.host, port=args.port, token=args.token,
                       max_cycles=min(max(args.max_cycles, 100_000), MAX_CYCLES_LIMIT),
                       web_dir=web_dir())
    return serve_forever(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
