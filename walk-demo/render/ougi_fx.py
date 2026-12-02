"""奥義の演出。

3D（begin_mode_3d の中）：背中の大きな魔法陣、立ちのぼる火の粉、当たったときの光の筋と衝撃の輪、
                         刀の軌跡・銃の光跡・嵐、とどめの光の柱と桜の花びら
2D（画面）：上下の黒い帯、技の名前（墨の帯に金の文字）、詰め寄るときの集中線、縮む輪（押す合図）、
            〇連撃、当たった瞬間の白い光、「見事」の判、失敗したときの「失敗」
"""

import math
import random

import pyray as rl

import config
from game.finisher import BEAT, DASH, FAIL, FINAL, INTRO, OUTRO
from render import magic_circle
from render import ui_kit as ui

PROMPT_KEY = "J"
PROMPT_SUB = "クリック"
SEAL_TEXT = "見事"
FAIL_TEXT = "失敗"
FAIL_REASON = {"early": "早すぎた", "late": "遅れた"}
HITS_LABEL = "連撃"
TEXTS = [PROMPT_SUB, SEAL_TEXT, FAIL_TEXT, HITS_LABEL, "奥義『』"] + list(FAIL_REASON.values()) \
    + [s["name"] + s["line"] for s in config.OUGI.values()]


def _col(c, a=255):
    return rl.Color(int(c[0]), int(c[1]), int(c[2]), int(max(0, min(255, a))))


def _rng(seed):
    return random.Random(seed * 7919 + 13)


def _since_hit(fin):
    return fin.total_time - fin.last_hit_time


# ================================================================ 3D
def draw_3d(fin):
    a, d = fin.attacker.ch, fin.defender.ch
    color = fin.spec["color"]
    fx, fz = math.sin(a.yaw), math.cos(a.yaw)
    if fin.phase in (INTRO, DASH, BEAT, FINAL):
        k = min(1.0, fin.total_time / 0.4)
        fade = 1.0 if fin.phase in (INTRO, DASH) else 0.2  # 打ち合いの間はうすく
        if fin.phase == FINAL and fin.seal_at is not None and fin.time > fin.seal_at:  # 決めのポーズでまた出す
            fade = min(0.9, (fin.time - fin.seal_at) * 3)
        _back_circle(a.x - fx * 0.55, a.y + 1.2, a.z - fz * 0.55, a.yaw, 1.05 * (0.5 + 0.5 * k),
                     fin.total_time, color, 255 * k * fade)
    if fin.phase in (INTRO, DASH):
        _rising_sparks(a.x, a.y, a.z, fin.total_time, color)
    since = _since_hit(fin)
    hx, hy, hz = d.x, d.y + 1.15, d.z
    if since < 0.35:
        _burst(hx, hy, hz, since, fin.hit_count, color)
        if fin.weapon == "sword":
            _slash_arc(hx, hy, hz, a.yaw, since, fin.hit_count, color)
        elif fin.weapon == "pistol":
            _tracers(a, (hx, hy, hz), since, fin.hit_count, color)
        elif fin.weapon == "spell":
            _whirl(d.x, d.y, d.z, since, fin.hit_count, color)
    if fin.phase == FINAL and fin.seal_at is not None:  # 最後の一撃のあと
        _pillar(d.x, d.y, d.z, since, color)
        if fin.weapon == "sword":
            _petals(d.x, d.y, d.z, fin.time)
        else:
            _rising_sparks(d.x, d.y, d.z, fin.time, color, count=50, radius=1.6)


def _band(inner, outer, color):
    for i in range(len(inner) - 1):
        p, q, r, s = inner[i], inner[i + 1], outer[i], outer[i + 1]
        for tri in ((p, r, q), (q, r, s)):
            rl.draw_triangle_3d(*tri, color)
            rl.draw_triangle_3d(tri[0], tri[2], tri[1], color)


def _lines(pts, color):
    for i in range(len(pts) - 1):
        rl.draw_line_3d(pts[i], pts[i + 1], color)


def _back_circle(cx, cy, cz, yaw, R, t, color, alpha):
    """背中に立つ大きな魔法陣（ふだんの魔法と同じ模様）"""
    magic_circle.draw((cx, cy, cz), yaw, R, t * 0.8, color, alpha)


def _rising_sparks(x, y, z, t, color, count=36, radius=0.9):
    """足元から立ちのぼる火の粉（短い縦の線）"""
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for i in range(count):
        r = _rng(i)
        ang, rad = r.uniform(0, math.tau), r.uniform(0.25, radius)
        speed, off = r.uniform(0.8, 1.8), r.uniform(0, 2.4)
        h = (t * speed + off) % 2.4
        px, pz = x + math.cos(ang + t * 0.6) * rad, z + math.sin(ang + t * 0.6) * rad
        a = 255 * (1 - h / 2.4)
        c = _col((255, 255, 255) if i % 5 == 0 else color, a)
        rl.draw_line_3d(rl.Vector3(px, y + h, pz), rl.Vector3(px, y + h + 0.12, pz), c)
    rl.end_blend_mode()


def _burst(x, y, z, since, seed, color):
    """当たった瞬間の光の筋と衝撃の輪"""
    k = since / 0.35
    r = _rng(seed)
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for _ in range(18):
        dx, dy, dz = r.gauss(0, 1), r.gauss(0, 0.7), r.gauss(0, 1)
        n = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        dx, dy, dz = dx / n, dy / n, dz / n
        l0, l1 = 0.15 + 1.1 * k, 0.45 + 1.4 * k
        c = _col((255, 255, 255) if r.random() < 0.4 else color, 255 * (1 - k))
        rl.draw_line_3d(rl.Vector3(x + dx * l0, y + dy * l0, z + dz * l0),
                        rl.Vector3(x + dx * l1, y + dy * l1, z + dz * l1), c)
    rl.draw_sphere(rl.Vector3(x, y, z), 0.05 + 0.1 * (1 - k), _col((255, 255, 255), 140 * (1 - k)))
    rl.end_blend_mode()
    rl.draw_circle_3d(rl.Vector3(x, 0.03, z), 0.3 + 1.6 * k, rl.Vector3(1, 0, 0), 90, _col(color, 220 * (1 - k)))


def _slash_arc(x, y, z, yaw, since, seed, color):
    """刀の軌跡（斜めの三日月）"""
    k = since / 0.35
    tilt = (-0.6 if seed % 2 else 0.6) + _rng(seed).uniform(-0.2, 0.2)
    right = (math.cos(yaw), 0.0, -math.sin(yaw))
    fwd = (math.sin(yaw), 0.0, math.cos(yaw))
    R, n = 1.0, 24
    inner, outer = [], []
    for i in range(n + 1):
        t = -1.2 + 2.4 * i / n
        w = math.sin(math.pi * i / n) * 0.16 * (1 - k)
        for rad, out in ((R - w, inner), (R + w, outer)):
            px, py = math.cos(t) * rad, math.sin(t) * rad
            py, pz = py * math.cos(tilt), py * math.sin(tilt)
            out.append(rl.Vector3(x + right[0] * px - fwd[0] * (0.4 + pz), y + py,
                                  z + right[2] * px - fwd[2] * (0.4 + pz)))
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    _band(inner, outer, _col((255, 235, 245), 255 * (1 - k)))
    rl.end_blend_mode()


def _tracers(a, hit, since, seed, color):
    """銃の光跡：手元から相手へ"""
    k = since / 0.2
    if k > 1:
        return
    r = _rng(seed)
    hx = a.x + math.sin(a.yaw) * 0.45
    hz = a.z + math.cos(a.yaw) * 0.45
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for _ in range(3):
        o = (r.uniform(-0.25, 0.25), r.uniform(-0.2, 0.25), r.uniform(-0.25, 0.25))
        rl.draw_line_3d(rl.Vector3(hx, a.y + 1.35, hz), rl.Vector3(hit[0] + o[0], hit[1] + o[1], hit[2] + o[2]),
                        _col(color, 255 * (1 - k)))
    rl.draw_sphere(rl.Vector3(hx, a.y + 1.35, hz), 0.06 * (1 - k) + 0.01, _col((255, 240, 180), 160 * (1 - k)))
    rl.end_blend_mode()


def _whirl(x, y, z, since, seed, color):
    """嵐：相手のまわりを巻き上がる線"""
    k = since / 0.35
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for j in range(3):
        pts = []
        for i in range(30):
            t = i / 29
            ang = t * 7 + j * 2.1 + since * 12
            rad = 0.35 + 0.5 * t
            pts.append(rl.Vector3(x + math.cos(ang) * rad, y + t * 2.4, z + math.sin(ang) * rad))
        _lines(pts, _col(color, 255 * (1 - k)))
    rl.end_blend_mode()


def _pillar(x, y, z, t, color):
    """とどめの光の柱と広がる輪"""
    k = min(1.0, t / 1.4)
    a = 255 * (1 - k)
    rl.rl_disable_depth_mask()
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    rl.draw_cylinder(rl.Vector3(x, y, z), 0.25 + 0.5 * k, 0.6 + 0.9 * k, 6.0, 20, _col(color, a * 0.35))
    rl.draw_cylinder(rl.Vector3(x, y, z), 0.12, 0.2, 6.0, 12, _col((255, 255, 255), a * 0.6))
    for i in range(3):
        rk = min(1.0, t / (0.5 + i * 0.25))
        rl.draw_circle_3d(rl.Vector3(x, y + 0.04, z), 0.4 + 4.0 * rk, rl.Vector3(1, 0, 0), 90,
                          _col(color, 255 * (1 - rk)))
    rl.end_blend_mode()
    rl.rl_enable_depth_mask()


def _petals(x, y, z, t):
    """舞い散る桜の花びら（小さな三角形）"""
    for i in range(70):
        r = _rng(i + 100)
        ox, oz = r.uniform(-3, 3), r.uniform(-3, 3)
        fall = (t * r.uniform(0.5, 1.0) + r.uniform(0, 3.0)) % 3.0
        px = x + ox + math.sin(t * 2 + i) * 0.3
        py = y + 3.2 - fall
        pz = z + oz + math.cos(t * 1.7 + i) * 0.3
        s = 0.05
        ang = t * 3 + i
        c = _col((255, 190, 215), 230)
        p0 = rl.Vector3(px, py, pz)
        p1 = rl.Vector3(px + math.cos(ang) * s, py + s * 0.6, pz + math.sin(ang) * s)
        p2 = rl.Vector3(px - math.sin(ang) * s, py - s * 0.4, pz + math.cos(ang) * s)
        rl.draw_triangle_3d(p0, p1, p2, c)
        rl.draw_triangle_3d(p0, p2, p1, c)


# ================================================================ 2D
def draw_2d(fin):
    w, h = rl.get_screen_width(), rl.get_screen_height()
    color = fin.spec["color"]
    ui.begin_ui()
    # 白い光（当たった瞬間）
    since = _since_hit(fin)
    strong = fin.phase == FINAL and fin.seal_at is not None  # 最後の一撃のあと
    flash_len = 0.35 if strong else 0.09
    if since < flash_len:
        c = (255, 245, 220) if strong else (255, 255, 255)
        rl.draw_rectangle(0, 0, w, h, _col(c, (170 if strong else 110) * (1 - since / flash_len)))
    if fin.phase == INTRO:
        k = min(1.0, fin.time / 0.3)
        rl.draw_rectangle(0, 0, w, h, _col((0, 0, 10), 110 * k))
    if fin.phase == DASH or (strong and fin.time < fin.seal_at):
        _speed_lines(w, h, fin.total_time, color)
    if fin.phase == FAIL:
        rl.draw_rectangle(0, 0, w, h, _col((40, 40, 50), 120 * min(1.0, fin.time / 0.2)))
    _letterbox(fin, w, h)
    if fin.phase == BEAT:
        _prompt(fin, w, h, color)
    _banner(fin, w, h, color)
    if fin.hit_count > 0 and fin.phase != OUTRO:
        _counter(fin, w, h, color)
    if fin.phase == FINAL and fin.seal_at is not None and fin.time >= fin.seal_at:
        _seal(fin.time - fin.seal_at, w, h)
    if fin.phase == FAIL:
        _fail_text(fin, w, h)
    ui.end_ui()


def _letterbox(fin, w, h):
    if fin.phase == OUTRO:
        k = 1 - fin.time / config.OUGI_OUTRO_TIME
    else:
        k = min(1.0, fin.total_time / 0.25)
    bar = int(64 * k)
    rl.draw_rectangle(0, 0, w, bar, rl.Color(0, 0, 0, 255))
    rl.draw_rectangle(0, h - bar, w, bar, rl.Color(0, 0, 0, 255))


def _speed_lines(w, h, t, color):
    cx, cy = w / 2, h / 2
    r = _rng(int(t * 30))
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for _ in range(46):
        ang = r.uniform(0, math.tau)
        r0, r1 = r.uniform(0.45, 0.7) * w, w * 0.9
        c = _col((255, 255, 255) if r.random() < 0.6 else color, r.uniform(40, 120))
        rl.draw_line_ex(rl.Vector2(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0 * 0.6),
                        rl.Vector2(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1 * 0.6), r.uniform(1, 4), c)
    rl.end_blend_mode()


def _ink_strip(x0, x1, y, hgt, alpha, seed=0):
    """墨の帯：真ん中は濃く、左右と上下の端はぼかす"""
    xs = [x0, x0 + (x1 - x0) * 0.2, x1 - (x1 - x0) * 0.2, x1]
    ys = [y, y + hgt * 0.25, y + hgt * 0.75, y + hgt]
    fx, fy = [0.0, 1.0, 1.0, 0.0], [0.0, 1.0, 1.0, 0.0]
    for i in range(3):
        for j in range(3):
            def c(ii, jj):
                return (8, 6, 12, int(alpha * fx[ii] * fy[jj]))
            ui.poly([(xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])],
                    [c(i, j), c(i + 1, j), c(i + 1, j + 1), c(i, j + 1)])


def _banner(fin, w, h, color):
    """技の名前：始めは画面の真ん中下に大きく、そのあとは小さく残す"""
    name = f"奥義『{fin.spec['name']}』"
    if fin.phase == INTRO:
        k = min(1.0, fin.time / 0.35)
        size, y = 58, h - 64 - 150
        x_shift = (1 - k) * 80
        alpha = 255 * k
        _ink_strip(w * 0.12, w * 0.88, y - 18, 128, 215 * k, 3)
        ui.text(name, w / 2 + x_shift, y, size, ui.with_alpha((255, 220, 130), alpha), align="center",
                glow=color)
        ui.text(fin.spec["line"], w / 2 - x_shift * 0.5, y + 70, 22, ui.with_alpha((235, 235, 240), alpha),
                align="center")
    elif fin.phase in (DASH, BEAT, FINAL):
        size, y = 30, h - 64 - 56
        _ink_strip(w * 0.3, w * 0.7, y - 10, 52, 190, 5)
        ui.text(name, w / 2, y, size, (255, 220, 130, 255), align="center", glow=color)


def _prompt(fin, w, h, color):
    """縮む輪：内側の輪に重なったときに J / クリック"""
    cx, cy = w * 0.72, h * 0.4
    r0 = 46
    ring = fin.ring
    for i in range(config.OUGI_BEATS):  # 何回目か（成功は塗りつぶし）
        px, py = cx - (config.OUGI_BEATS - 1) * 14 + i * 28, cy + r0 + 34
        pts = [(px, py - 8), (px + 8, py), (px, py + 8), (px - 8, py)]
        done = i < len(fin.results) and fin.results[i]
        ui.poly(pts, [(255, 215, 110, 255) if done else (0, 0, 0, 160)])
        ui.outline(pts, (255, 215, 110, 255) if i == fin.beat else (200, 200, 210, 200), 1.5, glow=False)
    if ring is None:  # 押せた：金の輪が広がって消える
        k = min(1.0, fin.time / 0.3)
        rl.draw_ring(rl.Vector2(cx, cy), r0 + 40 * k, r0 + 40 * k + 6, 0, 360, 48, _col((255, 215, 110), 255 * (1 - k)))
        return
    ok = fin.in_window
    target = (255, 215, 110) if ok else color
    rl.draw_circle(int(cx), int(cy), r0, _col((10, 10, 20), 170))
    rl.draw_ring(rl.Vector2(cx, cy), r0 - 4, r0, 0, 360, 48, _col(target, 255))
    rad = r0 + 150 * max(0.0, ring)
    rl.draw_ring(rl.Vector2(cx, cy), rad, rad + 5, 0, 360, 64, _col((255, 255, 255) if not ok else (255, 215, 110), 240))
    ui.text(PROMPT_KEY, cx, cy - 26, 40, (255, 255, 255, 255), key="num", align="center", glow=target)
    ui.text(PROMPT_SUB, cx, cy + 14, 15, (220, 225, 235, 255), align="center")


def _counter(fin, w, h, color):
    """右側の「〇連撃」"""
    rx, y = w - 50, h * 0.3
    since = _since_hit(fin)
    pop = 1.0 + 0.3 * max(0.0, 1.0 - since / 0.1)
    size = 70 * pop
    lw = ui.text(HITS_LABEL, rx, y + 70 - 34, 32, (255, 230, 170, 255), align="right", glow=color)
    ui.text(str(fin.hit_count), rx - lw - 8, y + 70 - size, size, (255, 255, 255, 255), key="num", align="right",
            glow=color)
    ui.text(f"{fin.damage:.0f}", rx, y + 82, 22, (230, 230, 240, 255), key="num", align="right")


def _seal(t, w, h):
    """「見事」の朱色の判（大きく押されて、少し縮む）"""
    k = min(1.0, t / 0.18)
    scale = 2.2 - 1.2 * (1 - (1 - k) ** 3)
    alpha = 255 * min(1.0, t / 0.08)
    size = 120 * scale
    cx, cy = w * 0.72, h * 0.42
    rect = rl.Rectangle(cx, cy, size * 1.9, size)
    rl.draw_rectangle_pro(rect, rl.Vector2(size * 0.95, size * 0.5), -8, _col((190, 30, 30), alpha * 0.92))
    inner = rl.Rectangle(cx, cy, size * 1.9 - 14 * scale, size - 14 * scale)
    rl.draw_rectangle_pro(inner, rl.Vector2((size * 1.9 - 14 * scale) / 2, (size - 14 * scale) / 2), -8,
                          _col((215, 50, 45), alpha))
    font = ui.font("jp")
    fs = size * 0.72
    tw = rl.measure_text_ex(font, SEAL_TEXT, fs, 4).x
    rl.draw_text_pro(font, SEAL_TEXT, rl.Vector2(cx, cy), rl.Vector2(tw / 2, fs / 2), -8, fs, 4,
                     _col((255, 245, 235), alpha))


def _fail_text(fin, w, h):
    k = min(1.0, fin.time / 0.2)
    shake = (1 - k) * 12 * math.sin(fin.time * 80)
    ui.text(FAIL_TEXT, w / 2 + shake, h * 0.36, 84, ui.with_alpha((200, 200, 210), 255 * k), align="center",
            glow=(90, 90, 110))
    reason = FAIL_REASON.get(fin.fail_reason, "")
    ui.text(reason, w / 2, h * 0.36 + 100, 24, ui.with_alpha((220, 220, 230), 255 * k), align="center")
