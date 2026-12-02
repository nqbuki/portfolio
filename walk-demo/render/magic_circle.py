"""魔法陣の模様：何重もの輪、呪文の文字の帯、二重線の六芒星、大きな印、まん中の三つ巴。

模様は最初に1回だけ白い線で画像（RenderTexture）に描いておき、3D では色をつけた板として回しながら描く
（毎フレーム細かい線を描くより速い）。呪文の文字は、それらしく見える形をでたらめに作ったもの。
"""

import math
import random

import pyray as rl

SIZE = 512
_tex = None


def texture():
    """模様の画像（初めて使うときに作る）"""
    global _tex
    if _tex is None:
        _tex = _build()
    return _tex


def unload():
    global _tex
    if _tex is not None:
        rl.unload_render_texture(_tex)
        _tex = None


# ================================================================ 模様を描く
def _glyph(cx, cy, size, angle, seed, thick=2.0):
    """呪文の文字1つ（2〜4本の線と、ときどき点や丸）"""
    r = random.Random(seed)
    ca, sa = math.cos(angle), math.sin(angle)

    def P(x, y):
        x, y = x * size, y * size
        return rl.Vector2(cx + x * ca - y * sa, cy + x * sa + y * ca)

    white = rl.Color(255, 255, 255, 255)
    for _ in range(r.randint(2, 4)):
        n = r.randint(2, 4)
        pts = [(r.uniform(-0.5, 0.5), r.uniform(-0.5, 0.5)) for _ in range(n)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            rl.draw_line_ex(P(x0, y0), P(x1, y1), thick, white)
    k = r.random()
    if k < 0.3:
        p = P(r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3))
        rl.draw_circle_v(p, thick * 1.2, white)
    elif k < 0.5:
        p = P(r.uniform(-0.2, 0.2), r.uniform(-0.2, 0.2))
        rl.draw_ring(p, size * 0.14, size * 0.14 + thick * 0.8, 0, 360, 16, white)


def _ring(c, r0, r1):
    rl.draw_ring(rl.Vector2(c, c), r0, r1, 0, 360, 180, rl.Color(255, 255, 255, 255))


def _glyph_band(c, radius, count, size, seed, thick=2.0):
    """円にそって文字を並べる（文字の上が外を向く）"""
    for i in range(count):
        a = 2 * math.pi * i / count
        x, y = c + math.cos(a) * radius, c + math.sin(a) * radius
        _glyph(x, y, size, a + math.pi / 2, seed + i, thick)


def _triangle_band(c, R, rot, width, seed):
    """二重線の三角形と、線の間に並ぶ小さな文字"""
    white = rl.Color(255, 255, 255, 255)
    outer = [(c + math.cos(rot + k * 2 * math.pi / 3) * R, c + math.sin(rot + k * 2 * math.pi / 3) * R) for k in range(3)]
    inner_r = R - width * 2.0  # 内側の線（三角形の内接の幅 width）
    inner = [(c + math.cos(rot + k * 2 * math.pi / 3) * inner_r, c + math.sin(rot + k * 2 * math.pi / 3) * inner_r)
             for k in range(3)]
    for pts, th in ((outer, 3.0), (inner, 2.0)):
        for k in range(3):
            rl.draw_line_ex(rl.Vector2(*pts[k]), rl.Vector2(*pts[(k + 1) % 3]), th, white)
    for k in range(3):  # 線の間に文字
        (x0, y0), (x1, y1) = outer[k], outer[(k + 1) % 3]
        (u0, v0), (u1, v1) = inner[k], inner[(k + 1) % 3]
        ang = math.atan2(y1 - y0, x1 - x0)
        for j in range(1, 10):
            t = j / 10
            x = (x0 + (x1 - x0) * t + u0 + (u1 - u0) * t) / 2
            y = (y0 + (y1 - y0) * t + v0 + (v1 - v0) * t) / 2
            _glyph(x, y, width * 0.75, ang, seed + k * 20 + j, 1.4)


def _tomoe(c, radius):
    """まん中の三つ巴（3つの勾玉がうずを巻く形）"""
    white = rl.Color(255, 255, 255, 255)
    for k in range(3):
        a = k * 2 * math.pi / 3
        hx, hy = c + math.cos(a) * radius * 0.42, c + math.sin(a) * radius * 0.42
        rl.draw_circle_v(rl.Vector2(hx, hy), radius * 0.26, white)
        # 尾：頭からうずを巻いて細くなる
        prev = None
        for i in range(24):
            t = i / 23
            ang = a + t * 2.2
            rr = radius * (0.42 + 0.5 * t)
            p = rl.Vector2(c + math.cos(ang) * rr, c + math.sin(ang) * rr)
            if prev is not None:
                rl.draw_line_ex(prev, p, radius * 0.26 * (1 - t) * 1.6 + 1.5, white)
            prev = p


def _build():
    tex = rl.load_render_texture(SIZE, SIZE)
    c = SIZE / 2
    rl.begin_texture_mode(tex)
    rl.clear_background(rl.Color(0, 0, 0, 0))
    _ring(c, 247, 253)  # いちばん外の太い輪
    _ring(c, 238, 241)
    _glyph_band(c, 224, 56, 15, 100)  # 外の呪文の帯
    _ring(c, 206, 209)
    _ring(c, 198, 200)
    _glyph_band(c, 184, 28, 20, 300, 2.4)  # 大きめの呪文の帯
    _ring(c, 166, 170)
    _triangle_band(c, 164, -math.pi / 2, 14, 500)  # 六芒星（上向きの三角形）
    _triangle_band(c, 164, math.pi / 2, 14, 600)  # 六芒星（下向きの三角形）
    for k in range(6):  # 星の先の間の大きな印
        a = -math.pi / 2 + math.pi / 6 + k * math.pi / 3
        _glyph(c + math.cos(a) * 128, c + math.sin(a) * 128, 34, a + math.pi / 2, 900 + k, 3.2)
    _ring(c, 72, 76)
    _ring(c, 62, 64)
    _tomoe(c, 52)
    rl.end_texture_mode()
    rl.gen_texture_mipmaps(tex.texture)
    rl.set_texture_filter(tex.texture, rl.TEXTURE_FILTER_TRILINEAR)
    return tex


# ================================================================ 3D に描く
def draw(center, normal_yaw, radius, spin, color, alpha, vertical=True):
    """魔法陣を描く。vertical=True：縦に立つ（normal_yaw の向きを向く）、False：地面に寝かせる"""
    if alpha < 3:
        return
    tex = texture().texture
    if vertical:
        right = (math.cos(normal_yaw), 0.0, -math.sin(normal_yaw))
        up = (0.0, 1.0, 0.0)
    else:
        right, up = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    c, s = math.cos(spin), math.sin(spin)
    ax = tuple(right[i] * c + up[i] * s for i in range(3))  # 回した横
    ay = tuple(-right[i] * s + up[i] * c for i in range(3))  # 回した縦
    rl.rl_draw_render_batch_active()
    rl.rl_disable_backface_culling()
    rl.rl_disable_depth_mask()
    # 少し大きくぼかした光（加算）→ 本体（ふつうの重ね方。明るい床でも白くとばずに水色に見える）
    for scale, a, blend in ((1.05, alpha * 0.35, rl.BLEND_ADDITIVE), (1.0, alpha, rl.BLEND_ALPHA)):
        rl.begin_blend_mode(blend)
        R = radius * scale
        corners = [(-1, -1, 0, 1), (1, -1, 1, 1), (1, 1, 1, 0), (-1, 1, 0, 0)]
        rl.rl_set_texture(tex.id)
        rl.rl_begin(rl.RL_QUADS)
        rl.rl_color4ub(int(color[0]), int(color[1]), int(color[2]), int(max(0, min(255, a))))
        for sx, sy, u, v in corners:
            rl.rl_tex_coord2f(u, v)
            rl.rl_vertex3f(center[0] + (ax[0] * sx + ay[0] * sy) * R, center[1] + (ax[1] * sx + ay[1] * sy) * R,
                           center[2] + (ax[2] * sx + ay[2] * sy) * R)
        rl.rl_end()
        rl.rl_set_texture(0)
        rl.end_blend_mode()
    rl.rl_draw_render_batch_active()
    rl.rl_enable_depth_mask()
    rl.rl_enable_backface_culling()
