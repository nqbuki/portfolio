"""木人・魔法陣・竜巻・ダメージの数字・当たり判定（デバッグ表示）を描く。"""

import math

import pyray as rl

import config
from render import magic_circle


def _rgba(color, alpha=None):
    return rl.Color(color[0], color[1], color[2], color[3] if alpha is None else max(0, min(255, int(alpha))))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(4))


# ---------------------------------------------------------------- 木人
WOOD = (150, 105, 60, 255)
STRAW = (215, 185, 110, 255)
HIT_RED = (255, 60, 50, 255)


def draw_dummy(t):
    """木人：土台・柱・胴（わら）・腕木・頭。当たると赤く光って傾き、倒れたら寝かせる。"""
    flash = t.flash / config.TARGET_FLASH_TIME if config.TARGET_FLASH_TIME > 0 else 0.0
    wood, straw = _mix(WOOD, HIT_RED, flash), _mix(STRAW, HIT_RED, flash)
    rl.rl_push_matrix()
    rl.rl_translatef(t.x, 0.0, t.z)
    if not t.standing:
        rl.rl_rotatef(85.0, 1.0, 0.0, 0.0)  # 倒れている
    else:
        tilt = math.hypot(t.tilt_x, t.tilt_z)
        if tilt > 1e-4:  # 攻撃の向きに傾く（足元を中心に回す）
            rl.rl_rotatef(math.degrees(min(tilt, 0.8)), t.tilt_z / tilt, 0.0, -t.tilt_x / tilt)
    h = t.height
    rl.draw_cylinder(rl.Vector3(0, 0, 0), 0.35, 0.35, 0.06, 12, _rgba(wood))  # 土台
    rl.draw_cylinder(rl.Vector3(0, 0.06, 0), 0.06, 0.06, h * 0.55, 8, _rgba(wood))  # 柱
    rl.draw_cylinder(rl.Vector3(0, h * 0.4, 0), t.radius * 0.9, t.radius, h * 0.4, 12, _rgba(straw))  # 胴
    rl.draw_cube(rl.Vector3(0, h * 0.72, 0), 0.9, 0.06, 0.06, _rgba(wood))  # 腕木
    rl.draw_sphere(rl.Vector3(0, h * 0.9, 0), 0.15, _rgba(straw))  # 頭
    rl.rl_pop_matrix()


def _in_front(camera, x, y, z):
    """カメラの前にあるか（後ろの点を画面に写すとおかしな位置になるので描かない）"""
    p, q = camera.position, camera.target
    return (x - p.x) * (q.x - p.x) + (y - p.y) * (q.y - p.y) + (z - p.z) * (q.z - p.z) > 0.0


def draw_hp_bars(targets, camera):
    """木人の頭の上に HP バー（2D。end_mode_3d の後に呼ぶ）"""
    for t in targets:
        if t.max_hp is None or not _in_front(camera, t.x, t.height, t.z):
            continue
        p = rl.get_world_to_screen(rl.Vector3(t.x, t.height + 0.25, t.z), camera)
        w, h = 60, 7
        x, y = int(p.x - w / 2), int(p.y)
        rl.draw_rectangle(x - 1, y - 1, w + 2, h + 2, rl.Color(0, 0, 0, 160))
        if t.standing:
            ratio = t.hp / t.max_hp
            color = rl.Color(80, 220, 90, 255) if ratio > 0.5 else rl.Color(240, 200, 60, 255) if ratio > 0.25 \
                else rl.Color(230, 70, 60, 255)
            rl.draw_rectangle(x, y, int(w * ratio), h, color)
        else:
            text = f"{t.down_time:.1f}s"
            rl.draw_text(text, int(p.x - rl.measure_text(text, 14) / 2), y - 16, 14, rl.RAYWHITE)


def draw_popups(popups, camera):
    """ダメージの数字（2D）。上に浮かびながら消える"""
    for pop in popups:
        if not _in_front(camera, pop.x, pop.y, pop.z):
            continue
        k = pop.age / config.POPUP_TIME
        p = rl.get_world_to_screen(rl.Vector3(pop.x, pop.y + k * 0.6, pop.z), camera)
        size = 26
        x = int(p.x - rl.measure_text(pop.text, size) / 2)
        alpha = 255 * (1.0 - k)
        rl.draw_text(pop.text, x + 2, int(p.y) + 2, size, rl.Color(0, 0, 0, int(alpha * 0.6)))
        rl.draw_text(pop.text, x, int(p.y), size, rl.Color(255, 235, 90, int(alpha)))


# ---------------------------------------------------------------- 魔法陣
def _polyline(pts, color):
    for i in range(len(pts) - 1):
        rl.draw_line_3d(pts[i], pts[i + 1], color)


def draw_magic_circle(mc):
    """杖の先に縦に出る魔法陣（render/magic_circle.py の模様）。出始めは小さく、明るさは出てから消えるまで変わる"""
    spec = config.MAGIC_CIRCLE
    k = mc["age"] / spec["life"]
    alpha = 255 * min(1.0, k * 6.0, (1.0 - k) * 3.0)
    grow = 1 - (1 - min(1.0, k * 5.0)) ** 3
    magic_circle.draw((mc["x"], mc["y"], mc["z"]), mc["yaw"], spec["radius"] * (0.3 + 0.7 * grow), mc["age"] * 1.6,
                      spec["color"], alpha)
    wand = mc.get("wand")
    if wand is not None and k < 0.4:  # 杖の結晶から魔法陣へ飛ぶ光
        a = 255 * (1 - k / 0.4)
        rl.begin_blend_mode(rl.BLEND_ADDITIVE)
        for w, aa in ((0.035, a * 0.35), (0.012, a)):
            rl.draw_cylinder_ex(rl.Vector3(*wand), rl.Vector3(mc["x"], mc["y"], mc["z"]), w * 0.5, w, 6,
                                _rgba(spec["color"], aa))
        rl.end_blend_mode()


# ---------------------------------------------------------------- 竜巻
def draw_tornado(p):
    """地面から立ち上がる、下が細く上が広い渦。半透明の筒・何本ものらせん・舞い上がる粒を重ねる"""
    spec = config.PROJECTILES["tornado"]
    fade = max(0.0, min(1.0, p.age * 4.0, (p.range - p.traveled) / 1.5))
    t = rl.get_time()
    base_r, H = p.radius, p.height
    color = spec["color"]

    def radius_at(h):
        return base_r * (0.3 + 0.9 * h / H)

    def sway(h):  # 渦の芯が少しくねる
        return 0.12 * math.sin(t * 5.0 + h * 2.0), 0.12 * math.cos(t * 4.0 + h * 1.7)

    layers = 8
    for i in range(layers):  # 半透明の筒（下ほど細い）
        y0, y1 = H * i / layers, H * (i + 1) / layers
        sx, sz = sway((y0 + y1) / 2)
        rl.draw_cylinder_ex(rl.Vector3(p.x + sx, p.y + y0, p.z + sz), rl.Vector3(p.x + sx, p.y + y1, p.z + sz),
                            radius_at(y0), radius_at(y1), 18, _rgba(color, 105 * fade))
    for arm in range(6):  # 白いらせんの筋（太く見せるため少しずらして2本ずつ）
        for offset in (0.0, 0.04):
            pts = []
            for j in range(48):
                h = H * j / 47
                r = radius_at(h) * (1.0 + offset)
                a = -t * 10.0 + arm * math.pi / 3 + h * 3.5
                sx, sz = sway(h)
                pts.append(rl.Vector3(p.x + sx + math.cos(a) * r, p.y + h, p.z + sz + math.sin(a) * r))
            _polyline(pts, _rgba((240, 252, 255, 255), 230 * fade))
    for k in range(18):  # 舞い上がる粒
        phase = (t * 0.8 + k / 18.0) % 1.0
        h = H * phase
        a = -t * 6.0 + k * 2.4
        r = radius_at(h) * 1.15
        rl.draw_sphere(rl.Vector3(p.x + math.cos(a) * r, p.y + h, p.z + math.sin(a) * r), 0.035,
                       _rgba((230, 245, 255, 255), 255 * fade * (1.0 - phase)))
    rl.draw_cylinder(rl.Vector3(p.x, p.y + 0.01, p.z), base_r * 1.4, base_r * 1.4, 0.01, 24,
                     _rgba((110, 130, 140, 255), 90 * fade))  # 足元の砂ぼこり


# ---------------------------------------------------------------- 必殺技のオーラ
def draw_power_aura(x, y, z, time):
    """必殺技を使って次の攻撃が強いあいだ、足元から立ちのぼる炎のような光"""
    for i in range(5):
        phase = (time * 1.2 + i / 5.0) % 1.0
        r = 0.55 - 0.25 * phase
        rl.draw_circle_3d(rl.Vector3(x, y + 0.05 + phase * 1.9, z), r, rl.Vector3(1, 0, 0), 90.0,
                          rl.Color(255, 170, 40, int(220 * (1.0 - phase))))
    rl.draw_cylinder(rl.Vector3(x, y, z), 0.5, 0.25, 1.9, 16, rl.Color(255, 140, 30, 35))


# ---------------------------------------------------------------- 当たり判定（デバッグ表示）
def draw_hitboxes(character, combat, targets, projectiles):
    """H キーで表示：的（緑の円柱、当たった瞬間は赤）、攻撃の判定（赤）、キャラクター（水色）"""
    green, red, cyan = rl.Color(60, 230, 90, 255), rl.Color(255, 50, 50, 255), rl.Color(80, 200, 255, 255)
    for t in targets:
        if t.standing:
            rl.draw_cylinder_wires(rl.Vector3(t.x, 0, t.z), t.radius, t.radius, t.height, 16,
                                   red if t.flash > 0 else green)
    rl.draw_cylinder_wires(rl.Vector3(character.x, character.y, character.z), config.CHARACTER_RADIUS,
                           config.CHARACTER_RADIUS, config.CHARACTER_HEIGHT, 16, cyan)
    if combat.hitbox is not None:
        x, y, z, r = combat.hitbox
        rl.draw_sphere_wires(rl.Vector3(x, y, z), r, 8, 12, red)
    for p in projectiles:
        if p.is_column:
            rl.draw_cylinder_wires(rl.Vector3(p.x, p.y, p.z), p.radius, p.radius, p.height, 16, red)
        else:
            rl.draw_sphere_wires(rl.Vector3(p.x, p.y, p.z), max(p.radius, 0.05), 6, 8, red)
            rl.draw_line_3d(rl.Vector3(p.px, p.py, p.pz), rl.Vector3(p.x, p.y, p.z), red)
    if combat.magic_circle is not None:
        mc = combat.magic_circle
        rl.draw_sphere_wires(rl.Vector3(mc["x"], mc["y"], mc["z"]), 0.05, 4, 6, rl.YELLOW)
