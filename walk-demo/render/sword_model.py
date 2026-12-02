"""剣とさや：銀の刃（まん中に細い溝と刻まれた文字）、金のつばと青い紋章、青い握り、金の柄頭。
さやは青地に金の縁どりと斜めの金の線。腰の左に下げる。

図形は剣の向きの座標（x：刃の幅の向き、y：刃先の向き、z：刃の平らな面の向き）で書いて、rlgl の行列で回して描く。
"""

import math

import pyray as rl

import config
from render.wand import frame

SILVER = (205, 210, 222, 255)
SILVER_LIGHT = (238, 242, 250, 255)
FULLER = (150, 160, 180, 255)
GOLD = (222, 180, 70, 255)
GOLD_DARK = (170, 125, 40, 255)
BLUE = (30, 50, 130, 255)
BLUE_LIGHT = (60, 95, 190, 255)


def _c(c):
    return rl.Color(*c)


def _begin(origin, up_dir, width_dir):
    side, up, w = frame(up_dir, width_dir)  # side：平らな面の向き
    m = [w[0], w[1], w[2], 0.0, up[0], up[1], up[2], 0.0, side[0], side[1], side[2], 0.0,
         origin[0], origin[1], origin[2], 1.0]
    rl.rl_push_matrix()
    rl.rl_mult_matrixf(rl.ffi.cast("float *", rl.ffi.new("float[16]", m)))


def _end():
    rl.rl_pop_matrix()


def _quad(a, b, c, d, color):
    """両面の四角形（頂点は剣の座標）"""
    va, vb, vc, vd = (rl.Vector3(*p) for p in (a, b, c, d))
    col = _c(color)
    for tri in ((va, vb, vc), (va, vc, vd)):
        rl.draw_triangle_3d(*tri, col)
        rl.draw_triangle_3d(tri[0], tri[2], tri[1], col)


def _box(cx, cy, cz, w, h, d, color, rot_z=0.0):
    rl.rl_push_matrix()
    rl.rl_translatef(cx, cy, cz)
    if rot_z:
        rl.rl_rotatef(rot_z, 0.0, 0.0, 1.0)
    rl.draw_cube(rl.Vector3(0, 0, 0), w, h, d, _c(color))
    rl.rl_pop_matrix()


# ================================================================ 剣
def _blade(length):
    w0, w1, t = 0.028, 0.02, 0.007  # 根元の半幅、先の半幅、厚みの半分
    tip = length
    shoulder = length - 0.09
    for z in (t, -t):  # 平らな面（両側）
        _quad((-w0 * 0.55, 0, z), (w0 * 0.55, 0, z), (w1 * 0.55, shoulder, z), (-w1 * 0.55, shoulder, z), SILVER)
        _quad((-w1 * 0.55, shoulder, z), (w1 * 0.55, shoulder, z), (0, tip - 0.02, z), (0, tip - 0.02, z), SILVER)
        # まん中の溝
        zz = z * 1.08
        _quad((-0.004, 0.03, zz), (0.004, 0.03, zz), (0.003, shoulder * 0.8, zz), (-0.003, shoulder * 0.8, zz), FULLER)
        for k in range(5):  # 根元に刻まれた文字（短い線）
            y = 0.06 + k * 0.03
            _quad((0.007, y, zz), (0.016, y + 0.012, zz), (0.017, y + 0.008, zz), (0.008, y - 0.004, zz), FULLER)
    for sx in (1, -1):  # 刃（面から刃先へ細くなる斜めの面）
        for z in (t, -t):
            _quad((sx * w0 * 0.55, 0, z), (sx * w0, 0, 0), (sx * w1, shoulder, 0), (sx * w1 * 0.55, shoulder, z),
                  SILVER_LIGHT)
            _quad((sx * w1 * 0.55, shoulder, z), (sx * w1, shoulder, 0), (0, tip, 0), (0, tip - 0.02, z), SILVER_LIGHT)


def _hilt():
    """つば・握り・柄頭（剣の座標の y=0 がつば）"""
    _box(0, 0, 0, 0.17, 0.026, 0.036, GOLD)  # つば
    for sx in (1, -1):  # つばの先は少し上へ反る
        _box(sx * 0.1, 0.014, 0, 0.05, 0.022, 0.03, GOLD, rot_z=sx * 25)
    _box(0, 0.012, 0, 0.06, 0.06, 0.044, GOLD_DARK)  # まん中の台座
    _box(0, 0.016, 0, 0.042, 0.046, 0.047, BLUE)  # 青い紋章
    _box(0, 0.016, 0, 0.012, 0.03, 0.049, GOLD)  # 紋章の金の印
    rl.draw_cylinder_ex(rl.Vector3(0, -0.013, 0), rl.Vector3(0, -0.2, 0), 0.016, 0.015, 10, _c(BLUE))  # 握り
    for y in (-0.06, -0.11, -0.16):
        rl.draw_cylinder_ex(rl.Vector3(0, y, 0), rl.Vector3(0, y - 0.008, 0), 0.0175, 0.0175, 10, _c(GOLD))
    rl.draw_cylinder_ex(rl.Vector3(0, -0.2, 0), rl.Vector3(0, -0.235, 0), 0.026, 0.02, 8, _c(GOLD))  # 柄頭
    rl.draw_cylinder_ex(rl.Vector3(0, -0.235, 0), rl.Vector3(0, -0.25, 0), 0.02, 0.008, 8, _c(GOLD_DARK))


def draw_sword(guard, blade_dir, width_dir):
    """guard：つばの位置、blade_dir：刃先の向き、width_dir：刃の幅の向き（刃が向く方）"""
    _begin(guard, blade_dir, width_dir)
    _blade(config.SWORD_LENGTH)
    _hilt()
    _end()


# ================================================================ さや
def draw_sheath(mouth, down_dir, width_dir, with_sword):
    """さや：mouth は口の位置、down_dir はさやの先の向き。with_sword：剣が入っていれば柄を出して描く"""
    _begin(mouth, tuple(-v for v in down_dir), width_dir)  # y が上（口の外）向き。さやは y < 0 に伸びる
    L = config.SWORD_LENGTH + 0.04
    w0, w1, t = 0.038, 0.028, 0.016
    for z in (t, -t):
        _quad((-w0, 0, z), (w0, 0, z), (w1, -L + 0.08, z), (-w1, -L + 0.08, z), BLUE)
        _quad((-w1, -L + 0.08, z), (w1, -L + 0.08, z), (0, -L, z * 0.5), (0, -L, z * 0.5), GOLD)  # 金の先
        zz = z * 1.06
        for k in range(4):  # 斜めの金の線
            y0 = -0.12 - k * 0.17
            _quad((-w0 * 0.9, y0, zz), (-w0 * 0.9, y0 - 0.012, zz), (w0 * 0.9, y0 - 0.1, zz), (w0 * 0.9, y0 - 0.088, zz),
                  GOLD)
        _quad((-0.006, -0.05, zz), (0.006, -0.05, zz), (0.004, -L + 0.12, zz), (-0.004, -L + 0.12, zz), BLUE_LIGHT)
    for sx in (1, -1):  # 両側の縁（金）
        _quad((sx * w0, 0, t), (sx * w0, 0, -t), (sx * w1, -L + 0.08, -t), (sx * w1, -L + 0.08, t), GOLD)
    _box(0, -0.02, 0, w0 * 2 + 0.012, 0.05, t * 2 + 0.012, GOLD)  # 口金
    _box(0, -0.35, 0, w0 * 2 + 0.008, 0.025, t * 2 + 0.008, GOLD_DARK)  # 帯
    if with_sword:  # 剣が入っている：つばを口に合わせて、握りを外へ
        rl.rl_translatef(0, 0.01, 0)
        rl.rl_rotatef(180.0, 0.0, 0.0, 1.0)
        _hilt()
    _end()
