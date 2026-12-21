"""后台线程：编译、仿真、烧录、串口监视。"""
from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import QThread, Signal

from py51 import isp
from py51.pipeline import BuildError, build, simulate


def error_info(exc: BaseException) -> Dict[str, Any]:
    msg = getattr(exc, "msg", None) or str(exc)
    return {
        "msg": msg,
        "lineno": getattr(exc, "lineno", None),
        "col": getattr(exc, "col", None),
        "kind": type(exc).__name__,
        "text": str(exc),
    }


class BuildWorker(QThread):
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, source: str, device, clock_hz: float, baud: int, backend: str = "vm", parent=None):
        super().__init__(parent)
        self.source = source
        self.device = device
        self.clock_hz = clock_hz
        self.baud = baud
        self.backend = backend

    def run(self) -> None:
        try:
            res = build(self.source, self.device, self.clock_hz, self.baud, backend=self.backend)
            self.done.emit(res)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(error_info(exc))


class SimWorker(QThread):
    done = Signal(object)

    def __init__(self, source: str, device, clock_hz: float, baud: int, max_cycles: int = 8_000_000,
                 parent=None):
        super().__init__(parent)
        self.source = source
        self.device = device
        self.clock_hz = clock_hz
        self.baud = baud
        self.max_cycles = max_cycles

    def run(self) -> None:
        try:
            res = simulate(self.source, self.device, self.clock_hz, self.baud, max_cycles=self.max_cycles)
            self.done.emit({"ok": True, "result": res})
        except Exception as exc:  # noqa: BLE001
            self.done.emit({"ok": False, "error": error_info(exc)})


class FlashWorker(QThread):
    log = Signal(str)
    progress = Signal(int, int)
    finished_flash = Signal(bool, str)

    def __init__(self, source: str, device, clock_hz: float, baud: int, port: str,
                 protocol: str = "auto", magic: Optional[int] = None, parent=None):
        super().__init__(parent)
        self.source = source
        self.device = device
        self.clock_hz = clock_hz
        self.baud = baud
        self.port = port
        self.protocol = protocol
        self.magic = magic

    def run(self) -> None:
        try:
            self.log.emit("开始编译 %s ..." % self.device.name)
            res = build(self.source, self.device, self.clock_hz, self.baud)
            self.log.emit("编译完成：Flash %d/%d 字节，XRAM %d/%d 字节，串口 %d bps"
                          % (res.code_size, res.code_limit, res.xram_used, res.xram_limit, res.baud))
            for w in res.warnings:
                self.log.emit("提示：" + w)
            isp.flash_device(self.device, self.port, bytes(res.image), baud=self.baud,
                             clock_hz=self.clock_hz, protocol=self.protocol, magic=self.magic,
                             log=self.log.emit, progress=self.progress.emit)
            self.finished_flash.emit(True, "烧录完成，程序已写入 %s" % self.device.name)
        except Exception as exc:  # noqa: BLE001
            info = error_info(exc)
            self.finished_flash.emit(False, info["msg"])


class SerialMonitor(QThread):
    received = Signal(bytes)
    failed = Signal(str)

    def __init__(self, port: str, baud: int, parent=None):
        super().__init__(parent)
        self.port_name = port
        self.baud = baud
        self.ser = None
        self._running = False

    def run(self) -> None:
        try:
            import serial
            self.ser = serial.Serial(self.port_name, self.baud, timeout=0.05, write_timeout=1)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit("打开串口 %s 失败: %s" % (self.port_name, exc))
            return
        self._running = True
        while self._running:
            try:
                n = self.ser.in_waiting
                data = self.ser.read(n if n else 1)
                if data:
                    self.received.emit(bytes(data))
            except Exception as exc:  # noqa: BLE001
                self.failed.emit("串口读取错误: %s" % exc)
                break
        try:
            self.ser.close()
        except Exception:
            pass

    def send(self, data: bytes) -> bool:
        if self.ser is None or not self._running:
            return False
        try:
            self.ser.write(data)
            return True
        except Exception:
            return False

    def stop(self) -> None:
        self._running = False
        self.wait(800)
