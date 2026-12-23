"""SSD1306 OLED 显示示例（软件 I2C，SDA=12、SCL=14，默认地址 0x3C）。

内置 ssd1306 库自带 1KB 显存与 5x7 字库，import 后直接调用即可。
编译前请选择 XRAM 足够的型号（默认 STC8H8K64U 有 7936 字节，足够使用）。
"""
import ssd1306
import time

ssd1306.init(12, 14)              # SDA, SCL
ssd1306.clear()
ssd1306.text(0, 0, "py51 Studio")
ssd1306.text(0, 10, "SSD1306 OK")
ssd1306.rect(0, 22, 96, 24, 1)
ssd1306.hline(4, 30, 88, 1)
ssd1306.show()

for i in range(3):
    ssd1306.pixel(4 + i * 8, 36, 1)
    ssd1306.show()
    time.sleep_ms(200)
