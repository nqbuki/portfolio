"""手のセンサーの案内パネル：次に出す攻撃のモーションの形と、今の腕の動き（MPU6050）の軌跡を重ねて見せる。

図は「自分から見た腕の向き」：横が左右（右が右）、縦が上下。中心が腕を前にまっすぐ伸ばした向き。
"""

import math

import pyray as rl

from game.motion import KICK_MOTION, MOTIONS, THRUST_G
from render import ui_kit

TEXTS = ["次のモーション 前上下OK!›左 あと秒 MP が足りない 右手左手で・●○"] + [t for m in list(MOTIONS.values()) + [KICK_MOTION] for t in m[:2]]

X, Y = 14, 150  # 画面の左（操作ガイドの場所。手のセンサーを使うときは操作ガイドを隠す）
W, H = 300, 350
CANVAS = 210  # 図の大きさ [px]
RANGE = 100.0  # 図の端の角度 [度]
BG = (20, 24, 40, 240)
GRID = (255, 255, 255, 40)
TARGET = (255, 190, 80, 200)
TRAIL = (110, 220, 255)
OK = (120, 240, 140, 255)


def _pt(cx, cy, az, el):
    r = CANVAS / 2
    return rl.Vector2(cx + max(-1.0, min(1.0, az / RANGE)) * r, cy - max(-1.0, min(1.0, el / RANGE)) * r)


def _arrow(cx, cy, points, color, thick=9.0):
    """角度の点を太い線でつなぎ、最後に矢じりを描く"""
    pts = [_pt(cx, cy, *p) for p in points]
    for a, b in zip(pts, pts[1:]):
        rl.draw_line_ex(a, b, thick, rl.Color(*color))
    a, b = pts[-2], pts[-1]
    ang = math.atan2(b.y - a.y, b.x - a.x)
    size = thick * 2.6
    left = rl.Vector2(b.x - size * math.cos(ang - 0.5), b.y - size * math.sin(ang - 0.5))
    right = rl.Vector2(b.x - size * math.cos(ang + 0.5), b.y - size * math.sin(ang + 0.5))
    rl.draw_triangle(b, right, left, rl.Color(*color))
    rl.draw_triangle(b, left, right, rl.Color(*color))  # 向きによって裏になるので両方


def _target(cx, cy, shape, path, peak):
    if shape == "swing":  # 剣：アニメーションの手の通り道
        _arrow(cx, cy, path, TARGET)
        start = _pt(cx, cy, *path[0])
        rl.draw_circle_v(start, 7, rl.Color(*TARGET))
    elif shape == "flick":
        c = _pt(cx, cy, 0, 0)
        rl.draw_circle_lines(int(c.x), int(c.y), 16, rl.Color(*TARGET))
        _arrow(cx, cy, [(0, 0), (0, 35)], TARGET, 5.0)
    elif shape == "circle":
        pts = [(35 * math.cos(a), 10 + 35 * math.sin(a)) for a in [math.radians(d) for d in range(90, 90 + 330, 15)]]
        _arrow(cx, cy, pts, TARGET, 6.0)
    elif shape == "thrust":
        # 前へ突く：中心の的と、突いた強さのメーター（線まで届けば OK）
        c = _pt(cx, cy, 0, 0)
        for r in (10, 22, 34):
            rl.draw_circle_lines(int(c.x), int(c.y), r, rl.Color(*TARGET))
        fill = max(0.0, min(1.0, peak / (THRUST_G * 1.5)))
        x, y, w, h = cx + CANVAS / 2 + 8, cy - CANVAS / 2, 10, CANVAS
        rl.draw_rectangle(int(x), int(y), w, h, rl.Color(255, 255, 255, 40))
        rl.draw_rectangle(int(x), int(y + h * (1 - fill)), w, int(h * fill) + 1, rl.Color(*TARGET))
        line = y + h * (1 - 1 / 1.5)
        rl.draw_line_ex(rl.Vector2(x - 3, line), rl.Vector2(x + w + 3, line), 2, rl.WHITE)
    else:  # any：大きく振る
        c = _pt(cx, cy, 0, 0)
        for k in range(8):
            a = k * math.pi / 4
            rl.draw_line_ex(rl.Vector2(c.x + math.cos(a) * 20, c.y + math.sin(a) * 20),
                            rl.Vector2(c.x + math.cos(a) * 55, c.y + math.sin(a) * 55), 5, rl.Color(*TARGET))


def draw(info):
    """info：HandInput.guide() の戻り値"""
    x0, y0 = X, Y
    rl.draw_rectangle_rounded(rl.Rectangle(x0, y0, W, H), 0.08, 8, rl.Color(*BG))
    flash = info["flash"]
    if flash:
        rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x0, y0, W, H), 0.08, 8, 4, rl.Color(*OK))

    ui_kit.text("次のモーション", x0 + 14, y0 + 10, 18, (190, 200, 220, 255))
    # 右上：両手のセンサーがつながっているか（● つながっている / ○ 届いていない）
    dx = x0 + W - 14
    for name, on in reversed(list(info["sensors"].items())):
        dx -= ui_kit.text(("●" if on else "○") + name, dx, y0 + 12, 14, (120, 230, 150, 255) if on else (150, 150, 160, 255),
                          align="right", shadow=False) + 8
    w = ui_kit.text(info["name"], x0 + 14, y0 + 30, 30, (255, 255, 255, 255))
    ui_kit.text(info["hand"] + "で", x0 + 24 + w, y0 + 40, 18, TRAIL + (255,))  # どちらの手で動かすか
    ui_kit.text(info["text"], x0 + 14, y0 + 66, 20, TARGET)

    # 連続攻撃：何段目か（済んだもの・次・まだのもの）
    if info["steps"]:
        names, index = info["steps"]
        dx = x0 + 14
        for k, name in enumerate(names):
            if k:
                dx += ui_kit.text("›", dx, y0 + 94, 15, (120, 130, 150, 255), shadow=False) + 5
            color = (255, 190, 80, 255) if k == index else (120, 130, 150, 255) if k > index else (90, 200, 130, 255)
            dx += ui_kit.text(name, dx, y0 + 96, 14, color, shadow=False) + 5

    # 図：中心が腕を前に伸ばした向き
    cx, cy = x0 + 20 + CANVAS / 2, y0 + 122 + CANVAS / 2
    r = CANVAS / 2
    rl.draw_rectangle_lines(int(cx - r), int(cy - r), CANVAS, CANVAS, rl.Color(*GRID))
    rl.draw_line(int(cx - r), int(cy), int(cx + r), int(cy), rl.Color(*GRID))
    rl.draw_line(int(cx), int(cy - r), int(cx), int(cy + r), rl.Color(*GRID))
    ui_kit.text("上", cx, cy - r - 2, 13, (190, 200, 220, 200), align="center", shadow=False)
    ui_kit.text("下", cx, cy + r - 16, 13, (190, 200, 220, 200), align="center", shadow=False)
    ui_kit.text("前", cx + 6, cy + 2, 13, (190, 200, 220, 200), shadow=False)

    if not info["waiting"]:  # 魔法の間隔待ちなどのときは形を出さない
        _target(cx, cy, info["shape"], info["path"], info["peak"])

    # 今の腕の動き：古いほど薄く
    trail = info["trail"]
    n = len(trail)
    for i in range(1, n):
        a = int(40 + 215 * i / n)
        rl.draw_line_ex(_pt(cx, cy, *trail[i - 1]), _pt(cx, cy, *trail[i]), 4, rl.Color(*TRAIL, a))
    if trail:
        p = _pt(cx, cy, *trail[-1])
        rl.draw_circle_v(p, 7, rl.Color(*TRAIL, 255))
        rl.draw_circle_lines(int(p.x), int(p.y), 9, rl.WHITE)

    if flash:
        ui_kit.text("OK!", cx, cy - 18, 36, OK, align="center", outline=((0, 0, 0, 255), 3))
