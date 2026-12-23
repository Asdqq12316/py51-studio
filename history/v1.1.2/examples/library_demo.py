"""内置库演示：直接 import 即可使用（无需安装任何第三方库）。

按 F5 可在内置 8051 模拟器中查看输出。
"""
import calendar
import queue
import ringbuf
import sort
from crc import crc8, crc16
from math import gcd, map_range, isqrt
from strutil import reverse, upper

# 1) 纯函数 / 常量库：参数为常量时在编译期直接算好，不占 XRAM
print("gcd(12, 18) =", gcd(12, 18))
print("isqrt(50) =", isqrt(50))
print("map 512/1023 ->", map_range(512, 0, 1023, 0, 100))
print("crc8/crc16 =", crc8("123456789"), crc16("123456789"))
print("str =", reverse("abc"), upper("py51"))
print("leap 2024 =", calendar.is_leap(2024), "weekday 2024-05-01 =", calendar.day_of_week(2024, 5, 1))

# 2) 运行时数据结构库
ringbuf.clear()
ringbuf.push(11)
ringbuf.push(22)
print("ringbuf:", ringbuf.count(), ringbuf.pop(), ringbuf.pop())

queue.clear()
queue.push(100)
queue.push(200)
print("queue:", queue.size(), queue.pop(), queue.pop())

sort.clear()
sort.add(5)
sort.add(1)
sort.add(9)
sort.add(3)
sort.run()
print("sorted:", sort.get(0), sort.get(1), sort.get(2), sort.get(3))

print("done")
