import time
from machine import Pin

count = 0
for i in range(1, 6):
    print("Hello STC8051! i =", i, "i*i =", i * i)
    count += i

print("sum =", count)
led = Pin(0, Pin.OUT)
led.on()
time.sleep_ms(100)
led.off()
print("done")
