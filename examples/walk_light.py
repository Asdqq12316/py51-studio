from machine import Pin
import time

# 跑马灯：P1.0 ~ P1.7 依次点亮
for i in range(8):
    led = Pin(8 + i, Pin.OUT)
    led.on()
    time.sleep_ms(30)
    led.off()

# 用函数封装
def square(x):
    return x * x

def add(a, b):
    return a + b

total = 0
for n in range(1, 11):
    total = add(total, square(n))
print("1^2 + 2^2 + ... + 10^2 =", total)
print("total // 7 =", total // 7, "total % 7 =", total % 7)
print("bit ops:", (0x55 & 0x0F), (0x50 | 0x0F), (0xFF ^ 0x0F), (1 << 7), (256 >> 3))
