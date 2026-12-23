"""二维 / 三维整数向量运算（16 位有符号运算，大数会回绕）。"""


def dot2(ax, ay, bx, by):
    """二维点积。"""
    return ax * bx + ay * by


def cross2(ax, ay, bx, by):
    """二维叉积（z 分量）。"""
    return ax * by - ay * bx


def len2_sq(x, y):
    """二维向量长度平方。"""
    return x * x + y * y


def dist2_sq(ax, ay, bx, by):
    """二维两点距离平方。"""
    dx = ax - bx
    dy = ay - by
    return dx * dx + dy * dy


def manhattan2(ax, ay, bx, by):
    """二维曼哈顿距离。"""
    dx = ax - bx
    dy = ay - by
    if dx < 0:
        dx = -dx
    if dy < 0:
        dy = -dy
    return dx + dy


def dot3(ax, ay, az, bx, by, bz):
    """三维点积。"""
    return ax * bx + ay * by + az * bz


def len3_sq(x, y, z):
    """三维向量长度平方。"""
    return x * x + y * y + z * z


def manhattan3(ax, ay, az, bx, by, bz):
    """三维曼哈顿距离。"""
    dx = ax - bx
    dy = ay - by
    dz = az - bz
    if dx < 0:
        dx = -dx
    if dy < 0:
        dy = -dy
    if dz < 0:
        dz = -dz
    return dx + dy + dz


def cross3_x(ay, az, by, bz):
    return ay * bz - az * by


def cross3_y(ax, az, bx, bz):
    return az * bx - ax * bz


def cross3_z(ax, ay, bx, by):
    return ax * by - ay * bx
