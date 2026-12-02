"""和風の道場を描く：畳・板の間・漆喰の壁・柱と長押（なげし）・障子・掛け軸・提灯。

当たり判定（壁）は game/stage.py。ここは見た目だけ。
"""

import math

import pyray as rl

import config
from render import static_mesh
from render import warehouse

TATAMI = (198, 188, 122, 255)
TATAMI_DARK = (184, 174, 110, 255)
HERI = (40, 55, 40, 255)  # 畳のふち
BOARD = (112, 76, 46, 255)  # 板の間
BOARD_LINE = (88, 58, 34, 255)
PLASTER = (232, 223, 202, 255)  # 漆喰の壁
WOOD = (92, 62, 38, 255)  # 柱・梁
SHOJI_PAPER = (246, 242, 228, 255)
SHOJI_FRAME = (150, 112, 70, 255)
SCROLL_PAPER = (240, 234, 214, 255)
INK = (25, 22, 20, 255)
LANTERN = (225, 70, 50, 255)
LANTERN_CAP = (30, 25, 22, 255)


def _c(color):
    return rl.Color(*color)


def _box(x0, y0, z0, x1, y1, z1, color):
    rl.draw_cube(rl.Vector3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), x1 - x0, y1 - y0, z1 - z0, _c(color))


def draw_floor():
    """影を受けるので、光の計算をしない（lighting の外で）描く"""
    d = config.DOJO
    h, border = d["half_size"], d["floor_border"]
    # 床の上面を高さ 0 にそろえる（影は高さ 0 のすぐ上に描かれるので、畳の中に埋もれないように）
    rl.draw_plane(rl.Vector3(0, -0.03, 0), rl.Vector2(2 * h, 2 * h), _c(BOARD))  # 板の間（全体）
    step = 0.3
    n = int(2 * h / step)
    for i in range(n + 1):  # 板の継ぎ目
        z = -h + i * step
        rl.draw_line_3d(rl.Vector3(-h, -0.026, z), rl.Vector3(h, -0.026, z), _c(BOARD_LINE))

    inner = h - border
    long_, short = d["tatami"]
    cells = int(2 * inner / long_)  # 1.8m 四方に畳2枚
    start = -cells * long_ / 2
    for i in range(cells):
        for j in range(cells):
            x0, z0 = start + i * long_, start + j * long_
            vertical = (i + j) % 2 == 0  # 縦向きと横向きを交互に（市松）
            for k in range(2):
                if vertical:
                    mx0, mz0, mx1, mz1 = x0 + k * short, z0, x0 + (k + 1) * short, z0 + long_
                else:
                    mx0, mz0, mx1, mz1 = x0, z0 + k * short, x0 + long_, z0 + (k + 1) * short
                color = TATAMI if (i + j + k) % 2 == 0 else TATAMI_DARK
                _box(mx0 + 0.01, -0.03, mz0 + 0.01, mx1 - 0.01, 0.0, mz1 - 0.01, color)
                w = 0.05  # 長い辺のふち
                if vertical:
                    _box(mx0 + 0.01, -0.03, mz0 + 0.01, mx0 + w, 0.002, mz1 - 0.01, HERI)
                    _box(mx1 - w, -0.03, mz0 + 0.01, mx1 - 0.01, 0.002, mz1 - 0.01, HERI)
                else:
                    _box(mx0 + 0.01, -0.03, mz0 + 0.01, mx1 - 0.01, 0.002, mz0 + w, HERI)
                    _box(mx0 + 0.01, -0.03, mz1 - w, mx1 - 0.01, 0.002, mz1 - 0.01, HERI)


def _wall_points(h):
    """4つの壁：(始点, 終点, 内側の向き)"""
    return [
        ((-h, -h), (h, -h), (0, 1)),  # 手前（-Z）
        ((h, h), (-h, h), (0, -1)),  # 奥（+Z）正面
        ((-h, h), (-h, -h), (1, 0)),  # 右（-X）
        ((h, -h), (h, h), (-1, 0)),  # 左（+X）
    ]


def draw_walls():
    """壁・柱・長押・障子・掛け軸（lighting の中で描く）"""
    d = config.DOJO
    h, H, t = d["half_size"], d["wall_height"], d["wall_thickness"]
    for (ax, az), (bx, bz), (nx, nz) in _wall_points(h):
        length = math.hypot(bx - ax, bz - az)
        ux, uz = (bx - ax) / length, (bz - az) / length
        # 漆喰の壁（壁の厚みの中に置く）
        cx, cz = (ax + bx) / 2 - nx * t / 2, (az + bz) / 2 - nz * t / 2
        sx = abs(ux) * (length + 2 * t) + abs(nx) * t
        sz = abs(uz) * (length + 2 * t) + abs(nz) * t
        rl.draw_cube(rl.Vector3(cx, H / 2, cz), sx, H, sz, _c(PLASTER))
        # 柱（3m ごと）
        posts = int(length // 3.0)
        for i in range(posts + 1):
            k = i * length / posts
            px, pz = ax + ux * k + nx * 0.1, az + uz * k + nz * 0.1
            rl.draw_cube(rl.Vector3(px, H / 2, pz), 0.24, H, 0.24, _c(WOOD))
        # 腰の板・長押・天井の梁（横の木）
        for y0, y1 in ((0.0, 0.3), (2.35, 2.5), (H - 0.15, H)):
            mx, mz = (ax + bx) / 2 + nx * 0.06, (az + bz) / 2 + nz * 0.06
            rl.draw_cube(rl.Vector3(mx, (y0 + y1) / 2, mz), abs(ux) * length + 0.12, y1 - y0,
                         abs(uz) * length + 0.12, _c(WOOD))
        if abs(nx) > 0:
            _draw_shoji(ax, az, ux, uz, nx, nz, length, posts)
    _draw_scrolls(h)


def _draw_shoji(ax, az, ux, uz, nx, nz, length, posts):
    """左右の壁の柱と柱の間に障子（白い紙と木の格子）"""
    span = length / posts
    for i in range(posts):
        k0, k1 = i * span + 0.25, (i + 1) * span - 0.25
        y0, y1 = 0.35, 2.3
        mid = (k0 + k1) / 2
        px, pz = ax + ux * mid + nx * 0.04, az + uz * mid + nz * 0.04
        w = k1 - k0
        rl.draw_cube(rl.Vector3(px, (y0 + y1) / 2, pz), abs(ux) * w + 0.02, y1 - y0, abs(uz) * w + 0.02,
                     _c(SHOJI_PAPER))
        fx, fz = px + nx * 0.02, pz + nz * 0.02
        for c in range(1, 4):  # 縦の桟
            kk = k0 + w * c / 4
            gx, gz = ax + ux * kk + nx * 0.06, az + uz * kk + nz * 0.06
            rl.draw_cube(rl.Vector3(gx, (y0 + y1) / 2, gz), 0.03, y1 - y0, 0.03, _c(SHOJI_FRAME))
        for r in range(0, 7):  # 横の桟
            y = y0 + (y1 - y0) * r / 6
            rl.draw_cube(rl.Vector3(fx + nx * 0.02, y, fz + nz * 0.02), abs(ux) * w + 0.03, 0.03,
                         abs(uz) * w + 0.03, _c(SHOJI_FRAME))


def _draw_scrolls(h):
    """正面（奥の壁）に掛け軸を2本。墨の筆あとは四角を重ねて描く"""
    z = h - 0.06
    for x, strokes in ((-2.2, [(0.0, 1.95, 0.08, 0.5), (0.0, 1.55, 0.3, 0.06), (0.05, 1.3, 0.06, 0.3)]),
                       (2.2, [(0.0, 1.9, 0.32, 0.07), (-0.05, 1.6, 0.07, 0.45), (0.08, 1.35, 0.2, 0.06)])):
        rl.draw_cube(rl.Vector3(x, 1.7, z), 0.7, 1.5, 0.02, _c((120, 90, 60, 255)))  # 表装
        rl.draw_cube(rl.Vector3(x, 1.72, z - 0.012), 0.55, 1.25, 0.02, _c(SCROLL_PAPER))
        for sx, sy, w, hh in strokes:
            rl.draw_cube(rl.Vector3(x + sx, sy, z - 0.025), w, hh, 0.01, _c(INK))
        rl.draw_cube(rl.Vector3(x, 0.93, z - 0.01), 0.8, 0.05, 0.05, _c(WOOD))  # 下の軸
    # 中央に大きな円（日の丸のような飾り）
    rl.draw_cylinder_ex(rl.Vector3(0, 1.9, z), rl.Vector3(0, 1.9, z - 0.03), 0.55, 0.55, 32, _c((200, 40, 40, 255)))


def draw_lanterns(time):
    """提灯（光っているように見せるため lighting の外で描く）。少し揺れる"""
    d = config.DOJO
    h = d["half_size"] - 0.6
    # 四隅と正面の壁の真ん中（カメラが通る手前の壁の真ん中には置かない）
    for i, (x, z) in enumerate(((-h, -h), (h, -h), (-h, h), (h, h), (0.0, h))):
        swing = 0.04 * math.sin(time * 1.3 + i)
        y = 3.0
        rl.draw_line_3d(rl.Vector3(x, d["wall_height"], z), rl.Vector3(x + swing, y + 0.25, z), _c(LANTERN_CAP))
        rl.draw_cylinder(rl.Vector3(x + swing, y - 0.25, z), 0.17, 0.17, 0.05, 12, _c(LANTERN_CAP))
        rl.draw_sphere_ex(rl.Vector3(x + swing, y, z), 0.22, 8, 10, _c(LANTERN))
        rl.draw_cylinder(rl.Vector3(x + swing, y + 0.2, z), 0.12, 0.12, 0.05, 12, _c(LANTERN_CAP))
        rl.draw_sphere_ex(rl.Vector3(x + swing, y, z), 0.32, 6, 8, rl.Color(255, 160, 80, 40))  # ぼんやりした光


# ================================================================ 共通
def _rot_box(cx, cy, cz, sx, sy, sz, angle_deg, axis, color):
    """回転した箱（屋根など）"""
    rl.rl_push_matrix()
    rl.rl_translatef(cx, cy, cz)
    rl.rl_rotatef(angle_deg, *axis)
    rl.draw_cube(rl.Vector3(0, 0, 0), sx, sy, sz, _c(color))
    rl.rl_pop_matrix()


def _hash01(i, k=0):
    """決まった並びの 0〜1 の数（毎回同じ街並み・花びらにするため）"""
    x = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return x - math.floor(x)


def background(stage):
    if stage == "warehouse":
        return config.WAREHOUSE["background"]
    if stage == "dojo":
        return config.DOJO_BACKGROUND
    if stage == "shrine":
        return config.SHRINE["background"]
    if stage == "rooftop":
        return config.ROOFTOP["background"]
    return config.SKY_COLOR


_floor_models = {}  # ステージ -> 床を1枚の絵にした Model（最初に1回だけ作る）


def _baked_floor(stage, draw_fn, half, pixels=2048):
    """床を上から見た1枚の絵に焼き付けて、平らな板に貼って描く（毎フレーム何百個も箱を描かずに済む）"""
    model = _floor_models.get(stage)
    if model is None:
        rt = rl.load_render_texture(pixels, pixels)
        cam = rl.Camera3D(rl.Vector3(0, 50, 0), rl.Vector3(0, 0, 0), rl.Vector3(0, 0, -1), 2 * half,
                          rl.CAMERA_ORTHOGRAPHIC)
        rl.begin_texture_mode(rt)
        rl.clear_background(rl.BLACK)
        rl.begin_mode_3d(cam)
        draw_fn()
        rl.end_mode_3d()
        rl.end_texture_mode()
        img = rl.load_image_from_texture(rt.texture)
        rl.image_flip_vertical(img)
        tex = rl.load_texture_from_image(img)
        rl.unload_image(img)
        rl.unload_render_texture(rt)
        rl.gen_texture_mipmaps(tex)
        rl.set_texture_filter(tex, rl.TEXTURE_FILTER_TRILINEAR)
        model = rl.load_model_from_mesh(rl.gen_mesh_plane(2 * half, 2 * half, 1, 1))
        model.materials[0].maps[rl.MATERIAL_MAP_ALBEDO].texture = tex
        _floor_models[stage] = model
    rl.draw_model(model, rl.Vector3(0, 0, 0), 1.0, rl.WHITE)


def draw_stage_floor(stage):
    """床（lighting の外で描く）"""
    if stage == "dojo":
        _baked_floor("dojo", draw_floor, config.DOJO["half_size"])
    elif stage == "shrine":
        _shrine_floor()
    elif stage == "rooftop":
        _rooftop_floor()


_static_cache = {}  # 名前 -> static_mesh.StaticMesh（動かない壁などを 1 つのメッシュにまとめたもの）


def _static(name, fn):
    if name not in _static_cache:
        _static_cache[name] = static_mesh.build(fn)
    return _static_cache[name]


def _active_shader():
    """いま使っている陰影のシェーダー（lighting.begin() の中なら。無ければ None）"""
    from render.lighting import Lighting
    return Lighting.active_shader


def unload_static():
    for m in _static_cache.values():
        m.unload()
    _static_cache.clear()


def draw_stage_lit(stage, time, camera=None):
    """陰影をつける物（lighting の中で描く）。camera：写真の素材を貼るステージ（廃倉庫）で使う"""
    if stage == "warehouse":
        warehouse.get().draw_static(camera)
    elif stage == "dojo":
        _static("dojo_walls", draw_walls).draw(_active_shader())
    elif stage == "shrine":
        _shrine_lit()
    elif stage == "rooftop":
        _rooftop_lit()
    elif stage == "training":
        _training_lit()


def draw_stage_glow(stage, time):
    """光っている物・空・舞う物（lighting の外で、最後のほうに描く）"""
    if stage == "warehouse":
        warehouse.get().draw_glow(time)
    elif stage == "dojo":
        draw_lanterns(time)
    elif stage == "shrine":
        _shrine_glow(time)
    elif stage == "rooftop":
        _rooftop_glow(time)


def _fence(half, post_color, rail_color, height=0.9, step=1.25, rails=(0.4, 0.85)):
    n = int(2 * half / step)
    for side in range(4):
        for i in range(n + 1):
            k = -half + i * 2 * half / n
            x, z = [(k, -half), (k, half), (-half, k), (half, k)][side]
            rl.draw_cube(rl.Vector3(x, height / 2, z), 0.12, height, 0.12, _c(post_color))
        for y in rails:
            if side < 2:
                z = -half if side == 0 else half
                rl.draw_cube(rl.Vector3(0, y, z), 2 * half, 0.06, 0.06, _c(rail_color))
            else:
                x = -half if side == 2 else half
                rl.draw_cube(rl.Vector3(x, y, 0), 0.06, 0.06, 2 * half, _c(rail_color))


# ================================================================ 夕暮れの神社
VERMILION = (205, 55, 35, 255)
GRAVEL = (196, 190, 178, 255)
STONE = (150, 148, 140, 255)
STONE_DARK = (120, 118, 112, 255)
HALL_WOOD = (130, 70, 40, 255)
HALL_WALL = (236, 228, 210, 255)
COPPER_ROOF = (70, 112, 100, 255)
SAKURA = (250, 190, 210, 255)
SAKURA_DEEP = (240, 160, 190, 255)
TRUNK = (90, 60, 45, 255)


def _shrine_floor():
    rl.draw_plane(rl.Vector3(0, -0.01, 0), rl.Vector2(80, 80), _c(GRAVEL))
    for i in range(int(19 / 1.2)):  # 参道の石畳
        z = -10.0 + i * 1.2 + 0.6
        for j, x in enumerate((-0.62, 0.62)):
            color = STONE if (i + j) % 2 == 0 else STONE_DARK
            _box(x - 0.58, -0.02, z - 0.57, x + 0.58, 0.0, z + 0.57, color)


def _torii(z, w=4.4, h=4.6):
    for x in (-w / 2, w / 2):  # 柱
        rl.draw_cylinder(rl.Vector3(x, 0, z), 0.2, 0.22, h, 14, _c(VERMILION))
        rl.draw_cylinder(rl.Vector3(x, 0, z), 0.26, 0.26, 0.35, 14, _c((40, 30, 30, 255)))  # 根元の黒い部分
    rl.draw_cube(rl.Vector3(0, h - 0.9, z), w + 0.6, 0.25, 0.25, _c(VERMILION))  # 貫
    rl.draw_cube(rl.Vector3(0, h - 0.25, z), w + 1.4, 0.3, 0.4, _c(VERMILION))  # 島木
    rl.draw_cube(rl.Vector3(0, h + 0.05, z), w + 2.0, 0.22, 0.55, _c((30, 25, 25, 255)))  # 笠木（黒）
    rl.draw_cube(rl.Vector3(0, h - 0.57, z), 0.25, 0.55, 0.22, _c(VERMILION))  # 額束


def _shrine_lit():
    s = config.SHRINE
    _fence(s["half_size"], VERMILION, VERMILION)
    _torii(-s["half_size"] - 0.4)
    # 拝殿：石の基壇・柱・白い壁・緑青の大屋根
    hx, hz, w, d = s["hall"]
    _box(hx - w / 2 - 0.3, 0.0, hz - d / 2 - 0.3, hx + w / 2 + 0.3, 0.5, hz + d / 2 + 0.3, STONE)
    _box(hx - w / 2, 0.5, hz - d / 2 + 0.2, hx + w / 2, 3.0, hz + d / 2, HALL_WALL)
    for i in range(6):
        x = hx - w / 2 + i * w / 5
        rl.draw_cylinder(rl.Vector3(x, 0.5, hz - d / 2 + 0.1), 0.16, 0.16, 2.6, 10, _c(HALL_WOOD))
    _box(hx - w / 2, 2.9, hz - d / 2, hx + w / 2, 3.15, hz + d / 2, HALL_WOOD)  # 梁
    for sign in (-1, 1):  # 屋根（前後に傾けた2枚）
        _rot_box(hx, 3.85, hz + sign * 1.05, w + 1.8, 0.22, 2.9, sign * -28.0, (1, 0, 0), COPPER_ROOF)
    _box(hx - w / 2 - 0.9, 4.42, hz - 0.15, hx + w / 2 + 0.9, 4.62, hz + 0.15, (50, 80, 72, 255))  # 棟
    _box(hx - 0.7, 0.5, hz - d / 2 - 0.25, hx + 0.7, 1.1, hz - d / 2 + 0.25, HALL_WOOD)  # 賽銭箱
    # 石灯籠
    for x, z in s["lanterns"]:
        _box(x - 0.35, 0.0, z - 0.35, x + 0.35, 0.25, z + 0.35, STONE)
        rl.draw_cylinder(rl.Vector3(x, 0.25, z), 0.12, 0.14, 0.75, 8, _c(STONE))
        _box(x - 0.3, 1.0, z - 0.3, x + 0.3, 1.1, z + 0.3, STONE)
        rl.draw_cylinder(rl.Vector3(x, 1.38, z), 0.02, 0.42, 0.25, 6, _c(STONE_DARK))  # 笠
    # 桜
    for i, (x, z) in enumerate(s["trees"]):
        rl.draw_cylinder(rl.Vector3(x, 0, z), 0.16, 0.24, 2.6, 8, _c(TRUNK))
        for k in range(9):
            a = k * 0.7 + i
            r = 0.6 + 0.6 * _hash01(i, k)
            px, pz = x + math.cos(a) * r, z + math.sin(a) * r
            py = 2.6 + 0.6 * _hash01(k, i)
            rl.draw_sphere_ex(rl.Vector3(px, py, pz), 0.75 + 0.3 * _hash01(i + k), 7, 9,
                              _c(SAKURA if k % 2 else SAKURA_DEEP))  # 粗めの球（軽くするため）


def _shrine_glow(time):
    s = config.SHRINE
    for x, z in s["lanterns"]:  # 灯籠の火
        _box(x - 0.18, 1.1, z - 0.18, x + 0.18, 1.28, z + 0.18, (255, 200, 120, 255))
    # 遠くの山と夕日
    rl.draw_sphere(rl.Vector3(-30, 9, 90), 9.0, rl.Color(255, 200, 120, 255))
    for i in range(7):
        x0 = -110 + i * 34
        peak = 18 + 14 * _hash01(i, 3)
        a, b, c = rl.Vector3(x0, -1, 75), rl.Vector3(x0 + 40, -1, 75), rl.Vector3(x0 + 20, peak, 78)
        col = rl.Color(120, 80, 110, 255) if i % 2 else rl.Color(100, 70, 100, 255)
        rl.draw_triangle_3d(a, b, c, col)
        rl.draw_triangle_3d(a, c, b, col)
    # 舞い散る花びら
    for i in range(70):
        ph = (time * (0.05 + 0.04 * _hash01(i, 1)) + _hash01(i, 2)) % 1.0
        x = -10 + 20 * _hash01(i, 3) + math.sin(time * 1.3 + i) * 0.6
        z = -10 + 20 * _hash01(i, 4) + math.cos(time * 0.9 + i) * 0.6
        y = 4.5 * (1.0 - ph)
        rl.draw_cube(rl.Vector3(x, y, z), 0.06, 0.012, 0.05, rl.Color(255, 205, 220, 230))


# ================================================================ 夜の屋上
CONCRETE = (104, 106, 112, 255)
CONCRETE_LINE = (88, 90, 96, 255)
METAL = (150, 155, 165, 255)
UNIT = (175, 178, 182, 255)
BUILDING = (34, 38, 56, 255)


def _rooftop_floor():
    r = config.ROOFTOP
    h = r["half_size"] + 0.4
    # 高さを少しずつずらして重ねる（同じ高さだと面がちらつく）
    rl.draw_plane(rl.Vector3(0, -0.03, 0), rl.Vector2(2 * h, 2 * h), _c(CONCRETE))
    for i in range(-int(h), int(h) + 1, 2):  # 継ぎ目
        rl.draw_line_3d(rl.Vector3(i, -0.028, -h), rl.Vector3(i, -0.028, h), _c(CONCRETE_LINE))
        rl.draw_line_3d(rl.Vector3(-h, -0.028, i), rl.Vector3(h, -0.028, i), _c(CONCRETE_LINE))
    # ヘリポート：円と H
    rl.draw_cylinder(rl.Vector3(0, -0.026, 0), 4.2, 4.2, 0.008, 48, _c((230, 230, 230, 255)))
    rl.draw_cylinder(rl.Vector3(0, -0.016, 0), 3.9, 3.9, 0.008, 48, _c((70, 120, 90, 255)))
    for x0, z0, x1, z1 in ((-1.4, -1.6, -0.9, 1.6), (0.9, -1.6, 1.4, 1.6), (-0.9, -0.25, 0.9, 0.25)):
        _box(x0, -0.008, z0, x1, -0.002, z1, (235, 235, 235, 255))


def _building(i):
    a = i / 22 * 2 * math.pi + _hash01(i) * 0.2
    dist = 22 + 28 * _hash01(i, 1)
    w = 6 + 8 * _hash01(i, 2)
    top = -12 + 40 * _hash01(i, 3)
    return a, dist, w, top


def _rooftop_lit():
    r = config.ROOFTOP
    h = r["half_size"]
    for side in range(4):  # 屋上のふちの立ち上がり
        if side < 2:
            z = -h - 0.2 if side == 0 else h + 0.2
            _box(-h - 0.4, -0.01, z - 0.2, h + 0.4, 0.35, z + 0.2, (90, 92, 98, 255))
        else:
            x = -h - 0.2 if side == 2 else h + 0.2
            _box(x - 0.2, -0.01, -h - 0.4, x + 0.2, 0.35, h + 0.4, (90, 92, 98, 255))
    _fence(h, METAL, METAL, height=1.1, step=1.5, rails=(0.6, 1.1))
    for x, z, w, hh, d in r["units"]:
        if hh > 2.0:  # 貯水タンク（脚つき）
            for dx in (-0.6, 0.6):
                for dz in (-0.6, 0.6):
                    rl.draw_cube(rl.Vector3(x + dx, 0.5, z + dz), 0.1, 1.0, 0.1, _c(METAL))
            rl.draw_cylinder(rl.Vector3(x, 1.0, z), 0.8, 0.8, hh - 1.0, 18, _c((120, 140, 160, 255)))
        else:  # 室外機
            _box(x - w / 2, 0.0, z - d / 2, x + w / 2, hh, z + d / 2, UNIT)
            rl.draw_cylinder(rl.Vector3(x, hh, z), min(w, d) * 0.35, min(w, d) * 0.35, 0.02, 16, _c((60, 62, 66, 255)))
    for i in range(22):  # まわりのビル
        a, dist, w, top = _building(i)
        bx, bz = math.cos(a) * dist, math.sin(a) * dist
        rl.draw_cube(rl.Vector3(bx, (top - 80) / 2, bz), w, top + 80, w, _c(BUILDING))


def _rooftop_glow(time):
    for i in range(22):  # ビルの窓あかり（中心を向いた面に帯で）
        a, dist, w, top = _building(i)
        nx, nz = -math.cos(a), -math.sin(a)
        fx, fz = math.cos(a) * (dist - w / 2 - 0.05), math.sin(a) * (dist - w / 2 - 0.05)
        for k in range(int((top + 40) / 3)):
            y = top - 2 - k * 3
            if _hash01(i, k + 7) < 0.35:
                continue
            warm = _hash01(i, k + 3) < 0.6
            color = rl.Color(255, 220, 140, 255) if warm else rl.Color(170, 210, 255, 255)
            rl.draw_cube(rl.Vector3(fx, y, fz), abs(nz) * w * 0.8 + 0.05, 0.9, abs(nx) * w * 0.8 + 0.05, color)
    if int(time * 2) % 5 != 0:  # ネオンの看板（ときどき消える）
        rl.draw_cube(rl.Vector3(-14, 6, 26), 6.0, 0.5, 0.2, rl.Color(255, 60, 170, 255))
        rl.draw_cube(rl.Vector3(-14, 5, 26), 6.0, 0.5, 0.2, rl.Color(60, 230, 255, 255))
    rl.draw_sphere(rl.Vector3(-50, 60, 120), 7.0, rl.Color(240, 240, 220, 255))  # 月
    for i in range(160):  # 星
        a, b = _hash01(i, 11) * 2 * math.pi, 0.15 + 0.8 * _hash01(i, 12)
        p = rl.Vector3(math.cos(a) * math.cos(b) * 200, math.sin(b) * 200, math.sin(a) * math.cos(b) * 200)
        rl.draw_cube(p, 0.5, 0.5, 0.5, rl.Color(255, 255, 255, 200))
    h = config.ROOFTOP["half_size"]
    for x in (-h, h):  # 屋上の角の赤い航空障害灯
        for z in (-h, h):
            if int(time * 1.5 + x * z) % 2 == 0:
                rl.draw_sphere(rl.Vector3(x, 1.25, z), 0.09, rl.Color(255, 40, 40, 255))


# ================================================================ 試し打ち場
def _training_lit():
    from game.world import make_boxes
    from render import scene
    t = config.TRAINING
    _fence(t["half_size"], (150, 110, 70, 255), (170, 130, 85, 255))
    scene.draw_boxes(make_boxes(t["boxes"]))
    for x, z in t["targets"]:  # 的：台と、赤白の輪の板（手前を向く）
        rl.draw_cube(rl.Vector3(x, 0.55, z + 0.08), 0.1, 1.1, 0.1, _c((110, 80, 50, 255)))
        rings = ((0.55, (240, 240, 240, 255)), (0.44, (220, 50, 40, 255)), (0.31, (240, 240, 240, 255)),
                 (0.18, (220, 50, 40, 255)), (0.07, (240, 200, 40, 255)))
        for k, (radius, color) in enumerate(rings):
            rl.draw_cylinder_ex(rl.Vector3(x, 1.5, z - 0.005 * k), rl.Vector3(x, 1.5, z - 0.005 * k - 0.03),
                                radius, radius, 24, _c(color))
    line = t["range_line"]
    for dz in (0.0, 5.0, 10.0, 14.0):  # 射撃場の距離の線
        _box(3.5, 0.0, line + dz - 0.03, 10.5, 0.01, line + dz + 0.03, (255, 255, 255, 255))
