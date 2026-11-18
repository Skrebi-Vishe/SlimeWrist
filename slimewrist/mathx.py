"""Немного линейной алгебры для матриц 3×4 OpenVR (без numpy)."""
import math


def from_pose(pos, rot_deg):
    """Матрица 3×4 из смещения (м) и поворотов по X, Y, Z (градусы, порядок X→Y→Z)."""
    rx, ry, rz = (math.radians(a) for a in rot_deg)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    X = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Y = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Z = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    R = mul3(Z, mul3(Y, X))
    return [R[0] + [pos[0]], R[1] + [pos[1]], R[2] + [pos[2]]]


def mul3(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def compose(a, b):
    """a ∘ b для матриц 3×4."""
    R = mul3([r[:3] for r in a], [r[:3] for r in b])
    t = apply(a, [b[0][3], b[1][3], b[2][3]])
    return [R[0] + [t[0]], R[1] + [t[1]], R[2] + [t[2]]]


def apply(m, p):
    return [m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3)]


def to_local(m, p):
    """Точка p (мир) в координатах матрицы m (обратное преобразование)."""
    d = [p[0] - m[0][3], p[1] - m[1][3], p[2] - m[2][3]]
    return [m[0][j] * d[0] + m[1][j] * d[1] + m[2][j] * d[2] for j in range(3)]


def column(m, j):
    return [m[0][j], m[1][j], m[2][j]]


def origin(m):
    return [m[0][3], m[1][3], m[2][3]]


def sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return [a[0] / n, a[1] / n, a[2] / n]


def dir_local(m, v):
    """Направление v (мир) в координатах матрицы m (только поворот)."""
    return [m[0][j] * v[0] + m[1][j] * v[1] + m[2][j] * v[2] for j in range(3)]


def inverse(m):
    """Обратная матрица для поворота+смещения 3×4."""
    R = [[m[j][i] for j in range(3)] for i in range(3)]          # транспонированный поворот
    t = [-(R[i][0] * m[0][3] + R[i][1] * m[1][3] + R[i][2] * m[2][3]) for i in range(3)]
    return [R[0] + [t[0]], R[1] + [t[1]], R[2] + [t[2]]]


def to_pose(m):
    """Обратно к (смещение, повороты X→Y→Z в градусах) — как принимает from_pose."""
    cy = math.hypot(m[0][0], m[1][0])
    ry = math.atan2(-m[2][0], cy)
    if cy > 1e-6:
        rx = math.atan2(m[2][1], m[2][2])
        rz = math.atan2(m[1][0], m[0][0])
    else:                                   # «замок» осей: поворот по X и Z неразличимы
        rx = math.atan2(-m[1][2], m[1][1])
        rz = 0.0
    return [m[0][3], m[1][3], m[2][3]], [math.degrees(rx), math.degrees(ry), math.degrees(rz)]
