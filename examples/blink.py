from machine import Pin
import time

led = Pin(13, Pin.OUT)   # P1.5

while True:
    led.value(1)
    time.sleep_ms(200)
    led.value(0)
    time.sleep_ms(200)
