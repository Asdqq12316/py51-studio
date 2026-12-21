# 编译期常量：元组 / 列表 / 字典 / 字符串 / f-string 与纯函数
# 这些表不占用 XRAM，而是在编译阶段就由编译器算好并直接写进程序

SEG = (0x3F, 0x06, 0x5B, 0x4F, 0x66)          # 0~4 的七段数码管编码
NAMES = {0: "zero", 1: "one", 2: "two", 3: "three", 4: "four"}
TITLE = "py51 lookup table"


def seg_of(digit):
    return SEG[digit]


def banner(text, width):
    pad = (width - len(text)) // 2
    return "=" * pad + " " + text + " " + "=" * pad


print(banner(TITLE, 25))
for i in range(5):
    print(NAMES[i], "->", f"0x{seg_of(i):02X}")
print("total patterns:", len(SEG), "| reversed:", SEG[::-1])
