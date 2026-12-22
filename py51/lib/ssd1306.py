"""SSD1306 128x64 OLED 显示驱动（软件 I2C，内置 1KB 显存）。

用法：
    import ssd1306
    ssd1306.init(12, 14)          # SDA, SCL 引脚号（默认地址 0x3C）
    ssd1306.clear()
    ssd1306.text(0, 0, "Hello")
    ssd1306.rect(0, 12, 64, 20, 1)
    ssd1306.show()
"""
import i2c
import font

WIDTH = 128
HEIGHT = 64
_addr = 0x3C
_buf = bytearray(1024)


def set_addr(addr):
    """设置 I2C 从机地址（默认 0x3C，部分模块为 0x3D）。"""
    global _addr
    _addr = addr
    return 0


def cmd(c):
    """发送 1 字节命令。"""
    i2c.start()
    i2c.write_byte(_addr << 1)
    i2c.write_byte(0x00)
    i2c.write_byte(c)
    i2c.stop()
    return 0


def init(sda, scl):
    """初始化 I2C 与 OLED 屏幕，并清屏显示。"""
    i2c.init(sda, scl)
    cmd(0xAE)
    cmd(0xD5)
    cmd(0x80)
    cmd(0xA8)
    cmd(0x3F)
    cmd(0xD3)
    cmd(0x00)
    cmd(0x40)
    cmd(0x8D)
    cmd(0x14)
    cmd(0x20)
    cmd(0x00)
    cmd(0xA1)
    cmd(0xC8)
    cmd(0xDA)
    cmd(0x12)
    cmd(0x81)
    cmd(0xCF)
    cmd(0xD9)
    cmd(0xF1)
    cmd(0xDB)
    cmd(0x40)
    cmd(0xA4)
    cmd(0xA6)
    cmd(0x2E)
    cmd(0xAF)
    clear()
    show()
    return 0


def clear():
    """清空显存（不自动刷新到屏幕，需调用 show()）。"""
    i = 0
    while i < 1024:
        _buf[i] = 0
        i += 1
    return 0


def pixel(x, y, c):
    """设置像素点：c=1 点亮，c=0 熄灭。"""
    if x < 0 or x >= 128 or y < 0 or y >= 64:
        return 0
    page = y >> 3
    mask = 1 << (y & 7)
    idx = (page << 7) + x
    if c:
        _buf[idx] = _buf[idx] | mask
    else:
        _buf[idx] = _buf[idx] & (255 - mask)
    return 0


def _text_char(x, y, code):
    """在 (x, y) 绘制 1 个 5x7 ASCII 字符（由 text() 逐字符展开调用）。"""
    if code < 32 or code > 126:
        code = 63
    off = (code - 32) * 5
    col = 0
    while col < 5:
        bits = font.FONT[off + col]
        row = 0
        while row < 8:
            if (bits >> row) & 1:
                pixel(x + col, y + row, 1)
            row += 1
        col += 1
    return 0


def get_pixel(x, y):
    """读取显存中的像素值（1 点亮 / 0 熄灭），越界返回 0。"""
    if x < 0 or x >= 128 or y < 0 or y >= 64:
        return 0
    page = y >> 3
    idx = (page << 7) + x
    return (_buf[idx] >> (y & 7)) & 1


def text(x, y, s):
    """显示常量字符串（编译期逐字符展开，每个字符宽 6 像素）。"""
    return 0


def show():
    """把显存内容刷新到屏幕。"""
    page = 0
    while page < 8:
        cmd(0xB0 + page)
        cmd(0x00)
        cmd(0x10)
        i2c.start()
        i2c.write_byte(_addr << 1)
        i2c.write_byte(0x40)
        i = 0
        while i < 128:
            i2c.write_byte(_buf[(page << 7) + i])
            i += 1
        i2c.stop()
        page += 1
    return 0


def hline(x, y, w, c):
    """画水平线。"""
    i = 0
    while i < w:
        pixel(x + i, y, c)
        i += 1
    return 0


def vline(x, y, h, c):
    """画垂直线。"""
    i = 0
    while i < h:
        pixel(x, y + i, c)
        i += 1
    return 0


def rect(x, y, w, h, c):
    """画矩形边框。"""
    if w <= 0 or h <= 0:
        return 0
    hline(x, y, w, c)
    hline(x, y + h - 1, w, c)
    vline(x, y, h, c)
    vline(x + w - 1, y, h, c)
    return 0


def fill_rect(x, y, w, h, c):
    """填充矩形。"""
    row = 0
    while row < h:
        hline(x, y + row, w, c)
        row += 1
    return 0
