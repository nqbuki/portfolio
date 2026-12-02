"""魔法の杖：白い長い柄、黒い多面体の飾り、角ばった白い頭、頭の中に浮かぶ青い結晶。

杖の向き：axis（柄の向き、上が頭）と fwd（頭の開いている側）で決める。図形は杖の向きの座標で書いて、
rlgl の行列で回して描く。結晶は魔法を使うと光る（glow 0〜1）。
"""

import math

import pyray as rl

GRIP_BELOW = 0.5  # 握りから下の長さ [m]
GRIP_ABOVE = 0.78  # 握りから頭の付け根まで [m]
CRYSTAL = (0.085, 0.125)  # 頭の付け根から見た結晶の位置（前, 上）[m]

SHAFT = (236, 232, 220, 255)
HEAD = (228, 226, 212, 255)
HEAD_EDGE = (150, 150, 140, 255)
DARK = (36, 40, 48, 255)
DARK_EDGE = (90, 96, 110, 255)
BLUE = (70, 140, 255, 255)
GLOW = (130, 205, 255)


def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def frame(axis, fwd):
    """杖の座標の向き (横, 上=柄, 前)。fwd は柄に直角になるように直す"""
    up = _norm(axis)
    d = sum(fwd[i] * up[i] for i in range(3))
    f = tuple(fwd[i] - up[i] * d for i in range(3))
    if math.sqrt(sum(c * c for c in f)) < 1e-4:
        f = (1.0, 0.0, 0.0)
    f = _norm(f)
    side = _norm(_cross(up, f))
    return side, up, f


def crystal_position(grip, axis, fwd):
    """結晶のワールドの位置（魔法はここから出る）"""
    side, up, f = frame(axis, fwd)
    k = GRIP_ABOVE + CRYSTAL[1]
    return tuple(grip[i] + up[i] * k + f[i] * CRYSTAL[0] for i in range(3))


def draw(grip, axis, fwd, glow=0.0, time=0.0):
    side, up, f = frame(axis, fwd)
    base = tuple(grip[i] - up[i] * GRIP_BELOW for i in range(3))
    m = [side[0], side[1], side[2], 0.0, up[0], up[1], up[2], 0.0, f[0], f[1], f[2], 0.0,
         base[0], base[1], base[2], 1.0]
    rl.rl_push_matrix()
    rl.rl_mult_matrixf(rl.ffi.cast("float *", rl.ffi.new("float[16]", m)))
    _shaft()
    rl.rl_translatef(0.0, GRIP_BELOW + GRIP_ABOVE, 0.0)
    _ornament()
    _head()
    _crystal(glow, time)
    rl.rl_pop_matrix()


def _c(c, a=None):
    return rl.Color(c[0], c[1], c[2], c[3] if a is None else int(max(0, min(255, a))))


def _shaft():
    length = GRIP_BELOW + GRIP_ABOVE
    rl.draw_cylinder_ex(rl.Vector3(0, 0, 0), rl.Vector3(0, length - 0.1, 0), 0.013, 0.015, 10, _c(SHAFT))
    for y in (0.03, GRIP_BELOW - 0.06, GRIP_BELOW + 0.08, length - 0.18):  # 細い黒い帯
        rl.draw_cylinder_ex(rl.Vector3(0, y, 0), rl.Vector3(0, y + 0.012, 0), 0.0165, 0.0165, 10, _c(DARK))
    rl.draw_cylinder_ex(rl.Vector3(0, -0.02, 0), rl.Vector3(0, 0.0, 0), 0.01, 0.014, 8, _c(DARK))  # 石突き


def _ornament():
    """頭の下の黒い多面体（細長い宝石のような形）"""
    segs = [(-0.1, 0.016), (-0.075, 0.03), (-0.02, 0.048), (0.0, 0.04), (0.012, 0.03)]
    for (y0, r0), (y1, r1) in zip(segs, segs[1:]):
        rl.draw_cylinder_ex(rl.Vector3(0, y0, 0), rl.Vector3(0, y1, 0), r0, r1, 8, _c(DARK))
        rl.draw_cylinder_wires_ex(rl.Vector3(0, y0, 0), rl.Vector3(0, y1, 0), r0 * 1.01, r1 * 1.01, 8, _c(DARK_EDGE))


def _box(cx, cy, cz, w, h, d, angle_deg=0.0, color=HEAD):
    """杖の座標の箱（前後方向に angle_deg 傾ける）"""
    rl.rl_push_matrix()
    rl.rl_translatef(cx, cy, cz)
    rl.rl_rotatef(angle_deg, 1.0, 0.0, 0.0)
    rl.draw_cube(rl.Vector3(0, 0, 0), w, h, d, _c(color))
    rl.draw_cube_wires(rl.Vector3(0, 0, 0), w * 1.002, h * 1.002, d * 1.002, _c(HEAD_EDGE, 150))
    rl.rl_pop_matrix()


def _head():
    """角ばった「コ」の字の頭（前が開いている）。上下の黒い丸い受けの間に結晶が浮かぶ"""
    fx, cy = CRYSTAL
    _box(0.0, 0.035, 0.03, 0.05, 0.035, 0.11, -12)  # 下のあご
    _box(0.0, 0.03, -0.035, 0.055, 0.05, 0.05, 0)  # 付け根
    _box(0.0, 0.13, -0.05, 0.05, 0.2, 0.04, 8)  # 背中
    _box(0.0, 0.245, 0.005, 0.055, 0.04, 0.14, 18)  # 上のあご
    _box(0.0, 0.215, 0.085, 0.05, 0.045, 0.04, 40)  # 上のあごの先（下向きの爪）
    # 黒い丸い受け（結晶をはさむ）
    rl.draw_cylinder_ex(rl.Vector3(0, cy - 0.075, fx), rl.Vector3(0, cy - 0.055, fx), 0.03, 0.026, 12, _c(DARK))
    rl.draw_cylinder_ex(rl.Vector3(0, cy + 0.055, fx), rl.Vector3(0, cy + 0.075, fx), 0.026, 0.03, 12, _c(DARK))
    rl.draw_cylinder_wires_ex(rl.Vector3(0, cy - 0.075, fx), rl.Vector3(0, cy - 0.055, fx), 0.0302, 0.0262, 12,
                              _c(DARK_EDGE))
    rl.draw_cylinder_wires_ex(rl.Vector3(0, cy + 0.055, fx), rl.Vector3(0, cy + 0.075, fx), 0.0262, 0.0302, 12,
                              _c(DARK_EDGE))


def _crystal(glow, t):
    """浮かぶ青い結晶（細長い八面体）と上下の小さな粒。glow で光る"""
    fx, cy = CRYSTAL
    bob = math.sin(t * 2.2) * 0.004
    c = (0.0, cy + bob, fx)
    h, r = 0.034, 0.014
    spin = t * 1.5
    pts = [(c[0] + math.cos(spin + k * math.pi / 3) * r, c[1], c[2] + math.sin(spin + k * math.pi / 3) * r)
           for k in range(6)]
    top, bottom = (c[0], c[1] + h, c[2]), (c[0], c[1] - h, c[2])
    bright = tuple(int(BLUE[i] + (255 - BLUE[i]) * 0.5 * glow) for i in range(3)) + (255,)
    dark = tuple(int(v * 0.65) for v in bright[:3]) + (255,)
    for k in range(6):
        p, q = pts[k], pts[(k + 1) % 6]
        col = _c(bright if k % 2 else dark)
        for tri in ((top, p, q), (bottom, q, p)):
            a, b, d = (rl.Vector3(*v) for v in tri)
            rl.draw_triangle_3d(a, b, d, col)
            rl.draw_triangle_3d(a, d, b, col)
    for dy in (-0.05, 0.05):  # 上下の小さな粒
        rl.draw_sphere(rl.Vector3(c[0], c[1] + dy * 0.9 + bob, c[2]), 0.004, _c(bright))
    # 光（加算）
    a = 70 + 185 * glow
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    rl.draw_sphere(rl.Vector3(*c), 0.022 + 0.02 * glow, _c(GLOW + (0,), a * 0.4))
    if glow > 0.05:
        rl.draw_sphere(rl.Vector3(*c), 0.045 * glow + 0.02, _c(GLOW + (0,), a * 0.15))
        for k in range(8):  # 光の筋
            ang = k * math.pi / 4 + t * 3
            d = (math.cos(ang) * 0.0, math.sin(ang), math.cos(ang))
            L = 0.06 + 0.1 * glow * (0.6 + 0.4 * math.sin(t * 20 + k))
            rl.draw_line_3d(rl.Vector3(*c), rl.Vector3(c[0], c[1] + d[1] * L, c[2] + d[2] * L),
                            _c((255, 255, 255, 0), 200 * glow))
    rl.end_blend_mode()
