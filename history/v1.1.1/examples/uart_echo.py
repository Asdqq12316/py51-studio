from machine import UART, Pin
import time

# 串口回显 + 每收到一个字节翻转 P1.0
u = UART(0, 115200)
led = Pin(8, Pin.OUT)
print("py51 UART echo ready")

while True:
    c = u.read()
    u.write(c)
    led.toggle()
