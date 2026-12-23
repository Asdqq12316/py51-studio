"""日期与时间计算（公历，纯整数运算）。"""
_T = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)


def is_leap(year):
    """是否闰年，返回 1/0。"""
    if year % 400 == 0:
        return 1
    if year % 100 == 0:
        return 0
    if year % 4 == 0:
        return 1
    return 0


def days_in_month(year, month):
    """某年某月的天数。"""
    if month < 1 or month > 12:
        return 0
    if month == 2:
        if is_leap(year):
            return 29
        return 28
    if month == 4 or month == 6 or month == 9 or month == 11:
        return 30
    return 31


def day_of_year(year, month, day):
    """一年中的第几天（1 起）。"""
    d = day
    m = 1
    while m < month:
        d = d + days_in_month(year, m)
        m += 1
    return d


def day_of_week(year, month, day):
    """星期几：0=周日，1=周一 ... 6=周六。"""
    y = year
    if month < 3:
        y = y - 1
    return (y + y // 4 - y // 100 + y // 400 + _T[month - 1] + day) % 7


def valid_date(year, month, day):
    """日期是否合法，返回 1/0。"""
    if month < 1 or month > 12:
        return 0
    if day < 1 or day > days_in_month(year, month):
        return 0
    return 1


def hms_to_sec(h, m, s):
    """时:分:秒 → 当天秒数。"""
    return h * 3600 + m * 60 + s


def sec_to_h(h):
    """秒数 → 小时部分。"""
    return (h // 3600) % 24


def sec_to_m(h):
    """秒数 → 分钟部分。"""
    return (h % 3600) // 60


def sec_to_s(h):
    """秒数 → 秒部分。"""
    return h % 60
