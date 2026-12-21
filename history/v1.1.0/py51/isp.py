"""STC 单片机串口 ISP 烧录（冷启动下载）。

协议实现参考 stcgal（MIT）所记录的 STC 串口 ISP 协议：
  * 帧格式：46 B9 | 方向(6A=主机 68=MCU) | 长度(2B 大端) | 数据 | 校验 | 16
  * STC89/90 系列：8N1，1 字节校验和，Timer1 模式 2 产生波特率
  * STC12/15/8 系列：8E1（偶校验），2 字节校验和，Timer1 模式 0 自动重装产生波特率

说明：STC 的 ISP 协议随型号/固件版本存在差异，本模块为尽力实现的“实验性”功能；
若握手失败，请改用官方 STC-ISP 烧录本工具生成的 HEX 文件。
"""
from __future__ import annotations

import struct
import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

from .devices import Device, by_magic

# pyserial 为可选依赖，延迟到真正需要串口时再导入（加快 IDE 启动）
serial = None  # type: ignore
list_ports = None  # type: ignore


def _load_serial():
    global serial, list_ports
    if serial is None:
        try:
            import serial as _serial
            from serial.tools import list_ports as _list_ports
            serial, list_ports = _serial, _list_ports
        except Exception:  # pragma: no cover
            return None
    return serial


class IspError(Exception):
    pass


PACKET_START = bytes([0x46, 0xB9])
PACKET_END = 0x16
PACKET_MCU = 0x68
PACKET_HOST = 0x6A


def list_serial_ports() -> list:
    if _load_serial() is None:
        return []
    return [p.device for p in list_ports.comports()]


def hex_to_flash_image(hex_text: str, flash_size: int) -> bytes:
    """把 Intel HEX 转成用于烧录的连续镜像（按 128 字节对齐，空白填 0xFF）。"""
    from .hexfile import from_ihex
    mem = from_ihex(hex_text)
    if not mem:
        raise IspError("HEX 文件为空")
    hi = max(mem) + 1
    if hi > flash_size:
        raise IspError("HEX 超出芯片 Flash 容量（%d > %d 字节）" % (hi, flash_size))
    image = bytearray([0xFF]) * hi
    for a, b in mem.items():
        image[a] = b
    rem = len(image) % 128
    if rem:
        image.extend(b"\xFF" * (128 - rem))
    return bytes(image)


@dataclass
class StatusInfo:
    magic: int
    clock_hz: float
    bsl_version: str
    options: bytes
    raw: bytes


class StcIsp:
    def __init__(self, port: str, protocol: str = "stc12", baud_transfer: int = 115200,
                 baud_handshake: int = 2400, timeout: float = 0.6,
                 log: Optional[Callable[[str], None]] = None,
                 progress: Optional[Callable[[int, int], None]] = None):
        if _load_serial() is None:
            raise IspError("未安装 pyserial，请执行: pip install pyserial")
        self.port_name = port
        self.protocol = protocol
        self.baud_transfer = int(baud_transfer)
        self.baud_handshake = int(baud_handshake)
        self.timeout = timeout
        self.log = log or (lambda msg: None)
        self.progress = progress or (lambda done, total: None)
        self.ser = None
        self.magic = 0
        self.mcu_clock = 0.0
        self.status: Optional[StatusInfo] = None

    # ------------------------------------------------------------------
    # 串口与帧
    # ------------------------------------------------------------------
    def open(self) -> None:
        parity = serial.PARITY_NONE if self.protocol == "stc89" else serial.PARITY_EVEN
        try:
            self.ser = serial.Serial(port=self.port_name, baudrate=self.baud_handshake,
                                     bytesize=serial.EIGHTBITS, parity=parity,
                                     stopbits=serial.STOPBITS_ONE, timeout=0.05,
                                     write_timeout=2)
        except Exception as exc:
            raise IspError("打开串口 %s 失败: %s" % (self.port_name, exc)) from exc
        self.ser.reset_input_buffer()

    def close(self) -> None:
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None

    def _write_packet(self, data: bytes) -> None:
        if self.protocol == "stc89":
            pkt = PACKET_START + bytes([PACKET_HOST]) + struct.pack(">H", len(data) + 5) + data
            pkt += bytes([sum(pkt[2:]) & 0xFF]) + bytes([PACKET_END])
        else:
            pkt = PACKET_START + bytes([PACKET_HOST]) + struct.pack(">H", len(data) + 6) + data
            pkt += struct.pack(">H", sum(pkt[2:]) & 0xFFFF) + bytes([PACKET_END])
        self.ser.write(pkt)
        self.ser.flush()

    def _extract_payload(self, pkt: bytes) -> bytes:
        if len(pkt) < 8 or pkt[-1] != PACKET_END:
            raise IspError("帧尾错误")
        if self.protocol == "stc89":
            if (sum(pkt[2:-2]) & 0xFF) != pkt[-2]:
                raise IspError("帧校验和错误")
            return pkt[5:-2]
        if (sum(pkt[2:-3]) & 0xFFFF) != struct.unpack(">H", pkt[-3:-1])[0]:
            raise IspError("帧校验和错误")
        return pkt[5:-3]

    def _read_packet(self, timeout: Optional[float] = None):
        """读取一个 MCU 帧，超时返回 None。"""
        deadline = time.time() + (timeout if timeout is not None else self.timeout)
        buf = bytearray()
        while time.time() < deadline:
            chunk = self.ser.read(1)
            if not chunk:
                continue
            buf += chunk
            # 同步帧头: 46 B9 68
            while buf and buf[0] != 0x46:
                del buf[0]
            if len(buf) >= 2 and buf[1] != 0xB9:
                del buf[0]
                continue
            if len(buf) >= 3 and buf[2] != PACKET_MCU:
                del buf[0]
                continue
            if len(buf) >= 5:
                length = (buf[3] << 8) | buf[4]
                total = length + 2
                if length < 6 or total > 4096:
                    del buf[0]
                    continue
                while len(buf) < total and time.time() < deadline:
                    more = self.ser.read(total - len(buf))
                    if more:
                        buf += more
                if len(buf) < total:
                    return None
                pkt = bytes(buf[:total])
                try:
                    return self._extract_payload(pkt)
                except IspError:
                    del buf[0]
                    continue
        return None

    # ------------------------------------------------------------------
    # 连接与握手
    # ------------------------------------------------------------------
    def wait_for_mcu(self, timeout: float = 20.0) -> StatusInfo:
        self.log("等待单片机冷启动（请给目标板重新上电）...")
        deadline = time.time() + timeout
        last_pulse = 0.0
        while time.time() < deadline:
            now = time.time()
            if now - last_pulse > 0.05:
                try:
                    self.ser.write(b"\x7f")
                    self.ser.flush()
                except Exception:
                    pass
                last_pulse = now
            payload = self._read_packet(timeout=0.15)
            if payload is None:
                continue
            if len(payload) >= 20 and payload[0] == 0x00:
                self.status = self._parse_status(payload)
                return self.status
        raise IspError("等待单片机响应超时。请确认：串口选择正确、目标板已断电再上电、TXD/RXD 交叉连接、芯片处于 ISP 下载状态。")

    def _parse_status(self, payload: bytes) -> StatusInfo:
        freq_counter = 0.0
        for i in range(8):
            freq_counter += struct.unpack(">H", payload[1 + 2 * i:3 + 2 * i])[0]
        freq_counter /= 8.0
        cpu_t = 6.0 if (self.protocol == "stc89" and not (payload[19] & 1)) else 12.0
        if self.protocol == "stc89":
            clock = (self.baud_handshake * freq_counter * cpu_t) / 7.0
        else:
            clock = (self.baud_handshake * freq_counter * 12.0) / 7.0
        version = "%d.%d%s" % (payload[17] >> 4, payload[17] & 0x0F, chr(payload[18]) if 32 <= payload[18] < 127 else "?")
        magic = 0
        if len(payload) >= 22:
            magic = (payload[20] << 8) | payload[21]
        if self.protocol == "stc89":
            options = payload[19:20]
        else:
            if len(payload) >= 28:
                options = payload[23:26] + payload[27:28]
            else:
                options = bytes([0xFF, 0xFF, 0xFF, 0xFF])
        return StatusInfo(magic=magic, clock_hz=clock, bsl_version=version, options=options, raw=payload)

    def _calc_baud(self) -> Tuple[int, int, int, int]:
        clock = self.mcu_clock
        if self.protocol == "stc89":
            sample = 16 if (self.status and not (self.status.options[0] & 1)) else 32
            brt = 65536 - int(round(clock / (self.baud_transfer * sample)))
            brt &= 0xFFFF
            brt_csum = (2 * (256 - brt)) & 0xFF
            iap = 0x80
            if clock < 5e6:
                iap = 0x83
            elif clock < 10e6:
                iap = 0x82
            elif clock < 20e6:
                iap = 0x81
            return brt, brt_csum, iap, 0xA0
        brt = 256 - int(round(clock / (self.baud_transfer * 16)))
        if brt <= 1 or brt > 255:
            raise IspError("当前时钟 %.3f MHz 无法切换到 %d bps，请降低波特率" % (clock / 1e6, self.baud_transfer))
        brt_csum = (2 * (256 - brt)) & 0xFF
        iap = 0x80
        if clock < 5e6:
            iap = 0x83
        elif clock < 10e6:
            iap = 0x82
        elif clock < 20e6:
            iap = 0x81
        return brt, brt_csum, iap, 0x80

    def _set_baud(self, baud: int) -> None:
        self.ser.baudrate = baud

    def handshake(self) -> None:
        brt, brt_csum, iap, delay = self._calc_baud()
        magic_hi, magic_lo = (self.magic >> 8) & 0xFF, self.magic & 0xFF
        if self.protocol == "stc89":
            self.log("切换到 %d bps ..." % self.baud_transfer)
            self._write_packet(bytes([0x8F]) + struct.pack(">H", brt) +
                               bytes([0xFF - (brt >> 8), brt_csum, delay, iap]))
            time.sleep(0.1)
            self._set_baud(self.baud_transfer)
            resp = self._read_packet()
            self._set_baud(self.baud_handshake)
            if resp is None or resp[0] != 0x8F:
                raise IspError("握手失败（0x8F 应答错误）")
            self._write_packet(bytes([0x8E]) + struct.pack(">H", brt) +
                               bytes([0xFF - (brt >> 8), brt_csum, delay]))
            time.sleep(0.1)
            self._set_baud(self.baud_transfer)
            resp = self._read_packet()
            if resp is None or resp[0] != 0x8E:
                raise IspError("握手失败（0x8E 应答错误）")
            ping = bytes([0x80, 0x00, 0x00, 0x36, 0x01, magic_hi, magic_lo])
            for _ in range(4):
                self._write_packet(ping)
                resp = self._read_packet()
                if resp is None or resp[0] != 0x80:
                    raise IspError("握手失败（Ping-Pong 校验错误）")
            self.log("握手成功 @ %d bps" % self.baud_transfer)
            return
        # STC12/15/8 协议
        self._write_packet(bytes([0x50, 0x00, 0x00, 0x36, 0x01, magic_hi, magic_lo]))
        resp = self._read_packet()
        if resp is None or resp[0] != 0x8F:
            raise IspError("握手失败（0x50 应答错误，可能串口被干扰或型号不匹配）")
        self.log("切换到 %d bps ..." % self.baud_transfer)
        self._write_packet(bytes([0x8F, 0xC0, brt & 0xFF, 0x3F, brt_csum, delay, iap]))
        time.sleep(0.1)
        self._set_baud(self.baud_transfer)
        resp = self._read_packet()
        self._set_baud(self.baud_handshake)
        if resp is None or resp[0] != 0x8F:
            raise IspError("握手失败（波特率测试无应答）")
        self._write_packet(bytes([0x8E, 0xC0, brt & 0xFF, 0x3F, brt_csum, delay]))
        time.sleep(0.1)
        self._set_baud(self.baud_transfer)
        resp = self._read_packet()
        if resp is None or resp[0] != 0x84:
            raise IspError("握手失败（波特率切换无应答）")
        self.log("握手成功 @ %d bps" % self.baud_transfer)

    # ------------------------------------------------------------------
    # 擦除 / 编程 / 选项
    # ------------------------------------------------------------------
    def erase(self, erase_size: int, flash_size: int) -> None:
        blks = ((erase_size + 511) // 512) * 2
        if self.protocol == "stc89":
            self.log("擦除 Flash（%d 个扇区）..." % blks)
            self._write_packet(bytes([0x84, blks, 0x33, 0x33, 0x33, 0x33, 0x33, 0x33]))
            resp = self._read_packet(timeout=3.0)
            if resp is None or resp[0] != 0x80:
                raise IspError("擦除失败")
            return
        size = ((flash_size + 511) // 512) * 2
        self.log("擦除 Flash（%d / %d 扇区）..." % (blks, size))
        pkt = bytes([0x84, 0xFF, 0x00, blks, 0x00, 0x00, size] + [0x00] * 12)
        pkt += bytes(range(0x80, 0x0D, -1))
        self._write_packet(pkt)
        resp = self._read_packet(timeout=3.0)
        if resp is None or resp[0] != 0x00:
            raise IspError("擦除失败")

    def program(self, data: bytes) -> None:
        block = 128
        total = len(data)
        for off in range(0, total, block):
            chunk = data[off:off + block]
            pkt = bytes(3) + struct.pack(">H", off) + struct.pack(">H", block) + chunk
            if len(pkt) < block + 7:
                pkt += b"\x00" * (block + 7 - len(pkt))
            csum = sum(pkt[7:]) & 0xFF
            self._write_packet(pkt)
            resp = self._read_packet(timeout=1.5)
            if resp is None or len(resp) < 1:
                raise IspError("写入 0x%04X 处数据块无应答" % off)
            if self.protocol == "stc89":
                if resp[0] != 0x80:
                    raise IspError("写入 0x%04X 处数据块失败" % off)
                if len(resp) < 2 or resp[1] != csum:
                    raise IspError("写入 0x%04X 处数据块校验不一致" % off)
            elif resp[0] != 0x00:
                raise IspError("写入 0x%04X 处数据块失败" % off)
            self.progress(off + len(chunk), total)
        self.progress(total, total)
        if self.protocol != "stc89":
            self._write_packet(bytes([0x69, 0x00, 0x00, 0x36, 0x01,
                                      (self.magic >> 8) & 0xFF, self.magic & 0xFF]))
            resp = self._read_packet(timeout=2.0)
            if resp is None or resp[0] != 0x8D:
                raise IspError("结束写入命令无应答")

    def program_options(self, clock_hz: float) -> None:
        if self.status is None:
            return
        opts = self.status.options
        if self.protocol == "stc89":
            msr = opts[0]
            self._write_packet(bytes([0x8D, msr, 0xFF, 0xFF, 0xFF]))
            resp = self._read_packet()
            if resp is None or resp[0] != 0x8D:
                self.log("提示：选项字节写入未确认（不影响程序运行）")
            return
        o = (opts + b"\xFF" * 4)[:4]
        pkt = bytes([0x8D, o[0], o[1], o[2], o[3], 0xFF, 0xFF, 0xFF, 0xFF, o[3], 0xFF,
                     0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
        pkt += struct.pack(">I", int(clock_hz))
        self._write_packet(pkt)
        resp = self._read_packet()
        if resp is None or resp[0] != 0x50:
            self.log("提示：选项字节（含时钟设置）写入未确认，可在 STC-ISP 中重新设置时钟")

    def disconnect(self) -> None:
        try:
            self._write_packet(bytes([0x82]))
            time.sleep(0.05)
        except Exception:
            pass
        self.close()

    # ------------------------------------------------------------------
    def download(self, image: bytes, clock_hz: float, device: Device,
                 handshake_timeout: float = 20.0) -> None:
        self.mcu_clock = clock_hz
        self.open()
        try:
            status = self.wait_for_mcu(timeout=handshake_timeout)
            self.log("检测到芯片：BSL %s，内部时钟约 %.3f MHz" % (status.bsl_version, status.clock_hz / 1e6))
            if status.clock_hz > 1e5:
                # 以芯片实测时钟为准（ISP 选项会按该时钟校准 IRC）
                measured = status.clock_hz
                if abs(measured - clock_hz) / clock_hz > 0.05:
                    self.log("提示：芯片实测时钟 %.3f MHz 与设定 %.3f MHz 不同，按实测值计算 ISP 波特率"
                             % (measured / 1e6, clock_hz / 1e6))
                self.mcu_clock = measured
            if self.magic == 0:
                if status.magic:
                    self.magic = status.magic
                elif device.magic:
                    self.magic = device.magic
            if self.magic == 0:
                raise IspError("无法确定型号 magic 值，请使用 --magic 手动指定（参考 stcgal models.py）")
            known = by_magic(self.magic)
            if known is not None:
                self.log("识别型号：%s（magic 0x%04X）" % (known.name, self.magic))
                if known.name.upper() != device.name.upper():
                    self.log("提示：芯片实际型号为 %s，与界面所选 %s 不同" % (known.name, device.name))
            else:
                self.log("型号 magic 0x%04X（未在内置型号表中）" % self.magic)
            self.handshake()
            self.erase(len(image), device.flash)
            self.log("写入程序（%d 字节）..." % len(image))
            self.program(image)
            self.program_options(clock_hz)
            self.disconnect()
        except Exception:
            self.close()
            raise


def flash_device(device: Device, port: str, image: bytes, baud: int = 115200,
                 clock_hz: Optional[float] = None, protocol: str = "auto",
                 magic: Optional[int] = None, log: Optional[Callable[[str], None]] = None,
                 progress: Optional[Callable[[int, int], None]] = None,
                 handshake_timeout: float = 20.0) -> None:
    proto = device.protocol if protocol in ("auto", "", None) else protocol
    isp = StcIsp(port, protocol=proto, baud_transfer=baud, log=log, progress=progress)
    isp.magic = int(magic) if magic else 0
    isp.download(image, clock_hz or device.clock_mhz * 1e6, device, handshake_timeout=handshake_timeout)
