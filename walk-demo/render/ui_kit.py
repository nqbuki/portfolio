"""画面表示の部品：日本語フォント、斜めに切った光る枠、色の変わる帯、画像を多角形に切り抜いて描く。

どれも 2D の描画（begin_drawing の中、begin_mode_3d の外）で使う。
多角形は頂点の並びの向きを気にしなくていいように、begin_ui() で裏の面を消す設定を切っておく。
"""

import math

import pyray as rl

import config

_fonts = {}


def load_fonts(texts):
    """フォントを読み込む。texts：画面に出す日本語（使う文字だけを読み込むので、ここに無い文字は出ない）"""
    unload_fonts()
    chars = {chr(c) for c in range(32, 127)} | {ch for t in texts for ch in t}
    codes = sorted(ord(c) for c in chars)
    arr = rl.ffi.new("int[]", codes)
    for key, (path, size) in config.UI_FONTS.items():
        font = rl.load_font_ex(path, size, rl.ffi.cast("int *", arr) if key in ("jp", "jpr") else rl.ffi.NULL,
                               len(codes) if key in ("jp", "jpr") else 0)
        if font.texture.id == 0 or font.glyphCount == 0:
            font = rl.get_font_default()
        else:
            rl.gen_texture_mipmaps(font.texture)  # 小さく描いてもぎざぎざにならないように
            rl.set_texture_filter(font.texture, rl.TEXTURE_FILTER_TRILINEAR)
        _fonts[key] = font


def unload_fonts():
    default_id = rl.get_font_default().texture.id
    for font in _fonts.values():
        if font.texture.id != default_id:
            rl.unload_font(font)
    _fonts.clear()


def font(key):
    return _fonts.get(key) or rl.get_font_default()


# ------------------------------------------------------------ 文字
def measure(text, size, key="jp"):
    return rl.measure_text_ex(font(key), text, size, size * 0.04).x


def text(s, x, y, size, color, key="jp", align="left", shadow=True, glow=None, outline=None):
    """align: "left" / "center" / "right"（x がその位置）。glow：まわりをぼんやり光らせる色。
    outline：(色, 太さ) 文字のまわりを縁どる"""
    f = font(key)
    w = measure(s, size, key)
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    spacing = size * 0.04
    if glow is not None:
        rl.begin_blend_mode(rl.BLEND_ADDITIVE)
        for r in (3, 2):
            g = rl.Color(glow[0], glow[1], glow[2], 40)
            for ox, oy in ((-r, 0), (r, 0), (0, -r), (0, r)):
                rl.draw_text_ex(f, s, rl.Vector2(x + ox, y + oy), size, spacing, g)
        end_blend()
    if outline is not None:
        oc, ow = outline
        oc = rl.Color(oc[0], oc[1], oc[2], min(oc[3], color[3]))
        for k in range(12):
            a = k * math.pi / 6
            rl.draw_text_ex(f, s, rl.Vector2(x + math.cos(a) * ow, y + math.sin(a) * ow), size, spacing, oc)
        shadow = False
    if shadow:
        rl.draw_text_ex(f, s, rl.Vector2(x + 2, y + 2), size, spacing, rl.Color(0, 0, 0, min(200, color[3])))
    rl.draw_text_ex(f, s, rl.Vector2(x, y), size, spacing, rl.Color(*color))
    return w


# ------------------------------------------------------------ 図形
def begin_ui():
    rl.rl_draw_render_batch_active()
    rl.rl_disable_backface_culling()


def end_ui():
    rl.rl_draw_render_batch_active()
    rl.rl_enable_backface_culling()


def poly(points, colors):
    """凸の多角形を塗る。colors：頂点ごとの色（1つなら全部同じ色）"""
    if len(colors) == 1:
        colors = colors * len(points)
    rl.rl_set_texture(rl.rl_get_texture_id_default())  # 前に描いた画像（顔アイコン・文字）が付いたままにならないように
    rl.rl_begin(rl.RL_TRIANGLES)
    for i in range(1, len(points) - 1):
        for k in (0, i, i + 1):
            c = colors[k]
            rl.rl_color4ub(c[0], c[1], c[2], c[3])
            rl.rl_vertex2f(points[k][0], points[k][1])
    rl.rl_end()


def slant_rect(x, y, w, h, slant, left_color, right_color=None):
    """上の辺が右に slant だけずれた平行四辺形。左から右へ色が変わる"""
    right_color = right_color or left_color
    poly([(x + slant, y), (x + w + slant, y), (x + w, y + h), (x, y + h)],
         [left_color, right_color, right_color, left_color])


def outline(points, color, width=2.0, glow=True, closed=True):
    """線でつないだ枠。glow=True：外側にぼんやりした光"""
    pts = list(points) + ([points[0]] if closed else [])
    if glow:
        rl.begin_blend_mode(rl.BLEND_ADDITIVE)
        for w, a in ((width + 7, 28), (width + 3, 55)):
            for p, q in zip(pts, pts[1:]):
                rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), w, rl.Color(color[0], color[1], color[2], a))
        end_blend()
    for p, q in zip(pts, pts[1:]):
        rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), width, rl.Color(*color))


def hexagon(cx, cy, r, rot_deg=0.0):
    """正六角形の頂点（rot_deg=0 で上下が平ら）"""
    return [(cx + r * math.cos(math.radians(rot_deg + 60 * i)), cy + r * math.sin(math.radians(rot_deg + 60 * i)))
            for i in range(6)]


def textured_poly(texture, points, flip_v=True, tint=(255, 255, 255, 255), flip_u=False):
    """画像を多角形の形に切り抜いて描く（多角形を囲む四角に画像を合わせる）"""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)

    def uv(p):
        u, v = (p[0] - x0) / w, (p[1] - y0) / h
        if flip_u:
            u = 1.0 - u
        return u, (1.0 - v) if flip_v else v

    rl.rl_set_texture(texture.id)
    rl.rl_begin(rl.RL_TRIANGLES)
    rl.rl_color4ub(*tint)
    for i in range(1, len(points) - 1):
        for k in (0, i, i + 1):
            u, v = uv(points[k])
            rl.rl_tex_coord2f(u, v)
            rl.rl_vertex2f(points[k][0], points[k][1])
    rl.rl_end()
    rl.rl_set_texture(rl.rl_get_texture_id_default())


def with_alpha(color, a):
    return (color[0], color[1], color[2], int(max(0, min(255, a))))


def mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(4))


# ------------------------------------------------------------ 結晶風の部品
# 形：平行四辺形（同じ角度で傾く）・角を斜めに切る・縁はところどころ尖った突起と切れ込み・2〜3層の重なり
# 色：濃紺の地、ピンク→白→ラベンダー→ミントの横に流れるグラデーション、白い縁取りとうっすらした外の光

SLANT = math.tan(math.radians(15.0))  # 傾き（約 15°。高さ 1 に対して横へずれる量）。画面の全部の板で同じ


def para(x, y, w, h, chamfer=0.0, slant=SLANT):
    """平行四辺形（上の辺が右へずれる）。chamfer：左上と右下の角を斜めに切る大きさ"""
    s = h * slant
    if chamfer <= 0:
        return [(x + s, y), (x + w + s, y), (x + w, y + h), (x, y + h)]
    c, k = chamfer, s * chamfer / h
    return [(x + s + c, y), (x + w + s, y), (x + w + k, y + h - c), (x + w - c, y + h), (x, y + h), (x + s - k, y + c)]


def grad_para(x, y, w, h, stops, ratio=1.0, slant=SLANT, alpha=None):
    """平行四辺形を、左から右へ stops [(位置 0〜1, 色), ...] で塗る（ratio：左から何割まで塗るか）"""
    if ratio <= 0.0:
        return
    s = h * slant
    end = min(1.0, ratio)
    cuts = sorted({0.0, end} | {t for t, _ in stops if 0.0 < t < end})

    def color_at(t):
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                k = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
                c = mix(c0, c1, max(0.0, min(1.0, k)))
                return with_alpha(c, alpha) if alpha is not None else c
        c = stops[-1][1]
        return with_alpha(c, alpha) if alpha is not None else c

    for t0, t1 in zip(cuts, cuts[1:]):
        a, b = color_at(t0), color_at(t1)
        x0, x1 = x + w * t0, x + w * t1
        poly([(x0 + s, y), (x1 + s, y), (x1, y + h), (x0, y + h)], [a, b, b, a])


def glow_outline(points, color, width=2.5, glow_color=None, closed=True):
    """白い縁取り（外側に細い影、そのさらに外にうっすらした光）"""
    pts = list(points) + ([points[0]] if closed else [])
    gc = glow_color or color
    rl.begin_blend_mode(rl.BLEND_ADDITIVE)
    for w, a in ((width + 9, 26), (width + 5, 46)):
        for p, q in zip(pts, pts[1:]):
            rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), w, rl.Color(gc[0], gc[1], gc[2], a))
    end_blend()
    for w, c in ((width + 2.5, config.CRYSTAL_UI["edge"]), (width, color)):
        for p, q in zip(pts, pts[1:]):
            rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), w, rl.Color(*c))
        for p in pts:
            rl.draw_circle_v(rl.Vector2(*p), w / 2, rl.Color(*c))


def _spike(base1, base2, tip, color, fill):
    outline([base1, tip, base2], config.CRYSTAL_UI["ink"], 4.0, glow=False, closed=False)
    poly([base1, tip, base2], [fill or color])
    outline([base1, tip, base2], color, 2.0, glow=False, closed=False)


def cracks(points, seed, count=3, length=12.0, color=(255, 255, 255, 255), fill=None):
    """縁の、割れたガラス・稲妻のような三角の突起。count：多さ（0 で無し、3 で ふつう）。
    角ごとに 2〜4 個、長い辺の途中にも 1〜2 個。大きさ・向き・幅は不揃い"""
    if count <= 0:
        return
    import random as _r
    r = _r.Random(seed)
    n = len(points)
    cx = sum(p[0] for p in points) / n
    cy = sum(p[1] for p in points) / n
    density = count / 3.0

    def spike_on(i, t, scale):
        (x0, y0), (x1, y1) = points[i], points[(i + 1) % n]
        ln = math.hypot(x1 - x0, y1 - y0) or 1.0
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        nx, ny = uy, -ux
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        if nx * (px - cx) + ny * (py - cy) < 0:
            nx, ny = -nx, -ny
        L = length * scale * r.uniform(0.35, 1.25)
        half = r.uniform(2.5, 6.5) * max(0.6, scale)
        lean = r.uniform(-0.9, 0.9) * L
        tip = (px + nx * L + ux * lean, py + ny * L + uy * lean)
        _spike((px - ux * half, py - uy * half), (px + ux * half, py + uy * half), tip, color, fill)

    for i in range(n):
        ln = math.dist(points[i], points[(i + 1) % n])
        if ln < 8:
            continue
        # 角の近く（辺の始まりと終わり）に 1〜2 個ずつ = 角ごとに 2〜4 個
        for end_t in (0.0, 1.0):
            for _ in range(r.randint(1, 2) if r.random() < density else 0):
                d = r.uniform(4, 16) / ln
                spike_on(i, abs(end_t - min(0.45, d)), r.uniform(0.5, 1.0))
        # 長い辺の途中に 1〜2 個
        if ln > 70:
            for _ in range(r.randint(1, 2) if r.random() < density else 0):
                spike_on(i, r.uniform(0.25, 0.75), r.uniform(0.4, 0.8))


def jitter(points, amount=1.2):
    """頂点を 1〜2px ずらして、手描きのような少し不揃いな線にする（位置から決めるので毎フレーム同じ）"""
    import random as _r
    out = []
    for x, y in points:
        r = _r.Random(int(x * 7.0) * 73856093 ^ int(y * 7.0) * 19349663)
        out.append((x + r.uniform(-amount, amount), y + r.uniform(-amount, amount)))
    return out


def panel(points, colors, outline_color=(255, 255, 255, 255), width=3.0, seed=None, spikes=2, spike_len=11.0,
          glow_color=(248, 88, 190, 255), spike_fill=None, highlight=True, rough=True, keep_spikes=False):
    """1枚の板：外のピンクの光 → 角の突起（二重の縁） → 塗り → 二重の縁取り（白い太線の外に濃紺の細線）→ 上辺の光。
    rough：頂点を少しずらして手描き風に"""
    pts = jitter(points) if rough else list(points)
    if glow_color is not None:
        soft_glow(pts, glow_color)
    if keep_spikes and seed is not None and spikes:  # 突起は操作ガイドだけ（keep_spikes）
        cracks(pts, seed, spikes, spike_len, outline_color, spike_fill)
    poly(pts, colors)
    double_outline(pts, outline_color, width)
    # 少しずらした細い線（二重の縁取りのずれでぎざぎざ感を出す。縁と同じ色）
    outline([(x + 1.6, y - 1.6) for x, y in pts], with_alpha(outline_color, 150), 1.0, glow=False)
    if highlight:
        top_highlight(pts, (255, 255, 255, 230), 1.5)
    return pts


def soft_glow(points, color, radius=6.0, alpha=0.3):
    """外側にうっすらした光（ぼかし半径 4〜6px、透明度 30% くらい）"""
    pts = list(points) + [points[0]]
    rl.begin_blend_mode(rl.BLEND_ALPHA)
    steps = 3
    for k in range(steps, 0, -1):
        w = radius * 2 * k / steps
        a = int(255 * alpha / steps)
        c = rl.Color(color[0], color[1], color[2], a)
        for p, q in zip(pts, pts[1:]):
            rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), w, c)
        for p in points:
            rl.draw_circle_v(rl.Vector2(*p), w / 2, c)
    end_blend()


def double_outline(points, color=(255, 255, 255, 255), width=3.0, edge=None, closed=True):
    """白い太線の外側に濃紺の細線がある二重の縁取り"""
    edge = edge or config.CRYSTAL_UI["ink"]
    pts = list(points) + ([points[0]] if closed else [])
    for w, c in ((width + 2.5, edge), (width, color)):
        for p, q in zip(pts, pts[1:]):
            rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), w, rl.Color(*c))
        for p in (pts if closed else pts):
            rl.draw_circle_v(rl.Vector2(*p), w / 2, rl.Color(*c))


def gloss(x, y, w, h, slant=SLANT, alpha=110):
    """グラデーションの帯（x, y, w, h の平行四辺形）の上側に入れる光沢"""
    gh = h * 0.4
    grad_para(x + h * slant * 0.6 + 3, y + 2, w - 6, gh, [(0.0, (255, 255, 255, alpha)), (0.7, (255, 255, 255, alpha // 2)),
                                                       (1.0, (255, 255, 255, 0))], slant=slant)


def crystal(cx, cy, size, angle_deg, color, color2=None):
    """細長いひし形の結晶：面ごとに明暗をつけ、ピンク〜ミント〜白のグラデーション"""
    c2 = color2 or (255, 255, 255, 255)
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)  # 長い向き
    vx, vy = -uy, ux
    tip = (cx + ux * size, cy + uy * size)
    tail = (cx - ux * size * 0.55, cy - uy * size * 0.55)
    mid = (cx + ux * size * 0.15, cy + uy * size * 0.15)
    left = (mid[0] + vx * size * 0.3, mid[1] + vy * size * 0.3)
    right = (mid[0] - vx * size * 0.3, mid[1] - vy * size * 0.3)
    outline([tip, left, tail, right], config.CRYSTAL_UI["ink"], 3.0, glow=False)
    poly([tip, left, mid], [mix(color, c2, 0.7), mix(color, c2, 0.85), color])  # 光の当たる面
    poly([tip, mid, right], [mix(color, c2, 0.45), color, mix(color, (40, 30, 80, 255), 0.15)])
    poly([tail, mid, left], [mix(color, (40, 30, 80, 255), 0.1), color, mix(color, c2, 0.3)])
    poly([tail, right, mid], [mix(color, (40, 30, 80, 255), 0.4), mix(color, (40, 30, 80, 255), 0.25), color])  # 影の面
    outline([tip, left, tail, right], (255, 255, 255, 240), 1.4, glow=False)
    rl.draw_line_ex(rl.Vector2(*tip), rl.Vector2(*mid), 1.2, rl.Color(255, 255, 255, 200))


def crystal_cluster(cx, cy, size, angle_deg, colors, seed=0):
    """結晶の群れ（大小3〜4個を扇形に。規則的になりすぎないよう少しずらす）"""
    import random as _r
    r = _r.Random(seed)
    specs = [(0.0, 1.0), (-32.0, 0.68), (30.0, 0.58), (-62.0, 0.42)]
    for k, (da, sc) in enumerate(specs[:3 + r.randint(0, 1)]):
        a = angle_deg + da + r.uniform(-7, 7)
        off = size * 0.18
        c1 = colors[k % len(colors)]
        c2 = colors[(k + 1) % len(colors)]
        crystal(cx - math.cos(math.radians(a)) * off, cy - math.sin(math.radians(a)) * off, size * sc, a, c1, c2)


def key_badge(x, y, label, size=19, key="it", min_w=34):
    """キー表記のバッジ：濃紺の角丸の長方形に白い文字（ガイドでもボタンでも同じ見た目）"""
    w = max(min_w, measure(label, size, key) + 18)
    rect = rl.Rectangle(x, y, w, size + 6)
    rl.draw_rectangle_rounded(rect, 0.4, 6, rl.Color(*config.CRYSTAL_UI["base"]))
    rl.draw_rectangle_rounded_lines_ex(rect, 0.4, 6, 1.2, rl.Color(*config.CRYSTAL_UI["lavender_dark"]))
    text(label, x + w / 2, y + 2, size, config.CRYSTAL_UI["text"], key=key, align="center", shadow=False)
    return w


def bevel_text(s, x, y, size, color, key="it", align="center", shade=None, ink=None):
    """立体的な太い数字：濃紺の太い縁 → 斜め下に淡い影 → 本体 → 上半分に光"""
    ink = ink or config.CRYSTAL_UI["ink"]
    shade = shade or config.CRYSTAL_UI["lavender_dark"]
    text(s, x + size * 0.04, y + size * 0.05, size, ink, key=key, align=align, shadow=False,
         outline=(ink, max(3, size * 0.07)))
    text(s, x + size * 0.02, y + size * 0.03, size, shade, key=key, align=align, shadow=False)
    return text(s, x, y, size, color, key=key, align=align, shadow=False)


def burst(cx, cy, rx, ry, points, inner=0.78, rot_deg=-90.0, seed=0):
    """外周がとがった星形（バースト）の頂点。points：とげの数、inner：へこみの深さ（外の半径に対する割合）"""
    import random as _r
    r = _r.Random(seed)
    out = []
    for i in range(points * 2):
        a = math.radians(rot_deg) + math.pi * i / points
        k = 1.0 if i % 2 == 0 else inner
        k *= r.uniform(0.9, 1.08)
        out.append((cx + math.cos(a) * rx * k, cy + math.sin(a) * ry * k))
    return out


def pill(x, y, w, h, color, edge=None):
    """角丸のピル型（バッジ）"""
    rect = rl.Rectangle(x, y, w, h)
    rl.draw_rectangle_rounded(rect, 1.0, 10, rl.Color(*color))
    if edge is not None:
        rl.draw_rectangle_rounded_lines_ex(rect, 1.0, 10, 1.5, rl.Color(*edge))


def top_highlight(points, color=(255, 255, 255, 230), width=1.5):
    """板の上辺（いちばん上の2点を結ぶ辺）に明るい線"""
    top = sorted(range(len(points)), key=lambda i: points[i][1])[:2]
    a, b = points[top[0]], points[top[1]]
    rl.draw_line_ex(rl.Vector2(a[0], a[1] + 2), rl.Vector2(b[0], b[1] + 2), width, rl.Color(*color))


def poly_center(points, edge_colors, center_color=None):
    """中心から放射状に三角形で塗る（星形のような、へこみのある多角形も塗れる）"""
    if len(edge_colors) == 1:
        edge_colors = edge_colors * len(points)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    cc = center_color or edge_colors[0]
    rl.rl_set_texture(rl.rl_get_texture_id_default())
    rl.rl_begin(rl.RL_TRIANGLES)
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        for (x, y), c in (((cx, cy), cc), (a, edge_colors[i]), (b, edge_colors[(i + 1) % n])):
            rl.rl_color4ub(int(c[0]), int(c[1]), int(c[2]), int(c[3]))
            rl.rl_vertex2f(x, y)
    rl.rl_end()


# ------------------------------------------------------------ なめらかな描画（スーパーサンプリング）
# 画面表示を2倍の大きさの画像に描いてから縮めて貼る。斜めの辺・ぎざぎざ・円の縁がぎざぎざにならない。
# 画像の色は「透明度を掛けた色」で持つ（縮めたときに縁が黒ずまないように）。
SS = 2
_ss = {"rt": None, "size": (0, 0), "active": False}
_underlay = []  # 画面表示より奥に、画面へ直接 1:1 で貼るもの（render/hud_shapes.py の板）。end_smooth で描く


def underlay(fn):
    """fn（画面へ直接描く）を、画面表示の2倍の画像を貼る前に呼ぶ。2倍の画像の外なら、すぐ呼ぶ"""
    if _ss["active"]:
        _underlay.append(fn)
    else:
        fn()
_GL_SRC_ALPHA, _GL_ONE_MINUS_SRC_ALPHA, _GL_ONE, _GL_FUNC_ADD = 0x0302, 0x0303, 1, 0x8006


def _blend_into_target():
    rl.rl_set_blend_factors_separate(_GL_SRC_ALPHA, _GL_ONE_MINUS_SRC_ALPHA, _GL_ONE, _GL_ONE_MINUS_SRC_ALPHA,
                                     _GL_FUNC_ADD, _GL_FUNC_ADD)
    rl.begin_blend_mode(rl.BLEND_CUSTOM_SEPARATE)


def end_blend():
    """加算などの重ね方を終える（スーパーサンプリング中は、その画像用の重ね方に戻す）"""
    rl.end_blend_mode()
    if _ss["active"]:
        _blend_into_target()


def begin_smooth():
    """これから描く 2D の画面表示を、2倍の画像に描く（end_smooth で画面に縮めて貼る）"""
    w, h = rl.get_screen_width(), rl.get_screen_height()
    if _ss["rt"] is None or _ss["size"] != (w, h):
        if _ss["rt"] is not None:
            rl.unload_render_texture(_ss["rt"])
        _ss["rt"] = rl.load_render_texture(w * SS, h * SS)
        rl.set_texture_filter(_ss["rt"].texture, rl.TEXTURE_FILTER_BILINEAR)
        _ss["size"] = (w, h)
    rl.rl_draw_render_batch_active()
    rl.begin_texture_mode(_ss["rt"])
    rl.clear_background(rl.Color(0, 0, 0, 0))
    rl.rl_push_matrix()
    rl.rl_scalef(SS, SS, 1.0)
    _ss["active"] = True
    _blend_into_target()


class outside_smooth:
    """with outside_smooth(): の中では、画面表示の 2 倍の画像への描画をいったん止める（中で別の画像に描くため。
    raylib の begin_texture_mode は重ねて使えない）。抜けると 2 倍の画像への描画に戻る"""

    def __enter__(self):
        self.was = _ss["active"]
        if self.was:
            rl.rl_draw_render_batch_active()
            _ss["active"] = False
            rl.end_blend_mode()
            rl.rl_pop_matrix()
            rl.end_texture_mode()
        return self

    def __exit__(self, *exc):
        if self.was:
            rl.rl_draw_render_batch_active()
            rl.begin_texture_mode(_ss["rt"])
            rl.rl_push_matrix()
            rl.rl_scalef(SS, SS, 1.0)
            _ss["active"] = True
            _blend_into_target()
        return False


def end_smooth():
    rl.rl_draw_render_batch_active()
    _ss["active"] = False
    rl.end_blend_mode()
    rl.rl_pop_matrix()
    rl.end_texture_mode()
    w, h = _ss["size"]
    for fn in _underlay:  # 板（1:1）→ 画面表示の2倍の画像（文字など）の順に重ねる
        fn()
    _underlay.clear()
    tex = _ss["rt"].texture
    rl.begin_blend_mode(rl.BLEND_ALPHA_PREMULTIPLY)
    rl.draw_texture_pro(tex, rl.Rectangle(0, 0, tex.width, -tex.height), rl.Rectangle(0, 0, w, h),
                        rl.Vector2(0, 0), 0.0, rl.WHITE)
    rl.end_blend_mode()


def unload_smooth():
    if _ss["rt"] is not None:
        rl.unload_render_texture(_ss["rt"])
        _ss["rt"] = None



def gem(cx, cy, r, color):
    """カットした宝石（六角形。面ごとに明暗。上が明るく下が暗い）"""
    outer = [(cx + math.cos(math.radians(a)) * r, cy + math.sin(math.radians(a)) * r * 0.92)
             for a in (-90, -30, 30, 90, 150, 210)]
    table = [(cx + (x - cx) * 0.48, cy + (y - cy) * 0.48 - r * 0.08) for x, y in outer]
    outline(outer, config.CRYSTAL_UI["ink"], 3.0, glow=False)
    shades = [0.55, 0.3, -0.15, -0.35, -0.1, 0.4]  # 面ごとの明るさ（+ 白へ / - 暗く）
    for i in range(6):
        k = shades[i]
        c = mix(color, (255, 255, 255, 255), k) if k > 0 else mix(color, (40, 20, 80, 255), -k)
        poly([outer[i], outer[(i + 1) % 6], table[(i + 1) % 6], table[i]], [c])
    poly(table, [mix(color, (255, 255, 255, 255), 0.2)])
    outline(outer, (255, 255, 255, 240), 1.3, glow=False)
    rl.draw_line_ex(rl.Vector2(*table[0]), rl.Vector2(*table[1]), 1.2, rl.Color(255, 255, 255, 220))


def text_rotated(s, x, y, size, color, angle_deg, key="jp", outline_px=0, outline_color=(42, 31, 79, 255)):
    """回した文字（x, y：左上。angle_deg：負で右肩上がり）"""
    f = font(key)
    spacing = size * 0.04
    if outline_px:
        oc = rl.Color(*outline_color)
        for k in range(12):
            a = k * math.pi / 6
            rl.draw_text_pro(f, s, rl.Vector2(x + math.cos(a) * outline_px, y + math.sin(a) * outline_px),
                             rl.Vector2(0, 0), angle_deg, size, spacing, oc)
    rl.draw_text_pro(f, s, rl.Vector2(x, y), rl.Vector2(0, 0), angle_deg, size, spacing, rl.Color(*color))


def rotate_pts(points, cx, cy, angle_deg):
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in points]



def prism(cx, cy, w, h, angle_deg, color, light=(255, 255, 255, 255)):
    """縦に長い角張った宝石（六角柱をひし形に伸ばした形）。面ごとに明暗。angle_deg：縦から傾ける角度"""
    a = math.radians(angle_deg)
    c, s_ = math.cos(a), math.sin(a)

    def R(x, y):
        return cx + x * c - y * s_, cy + x * s_ + y * c

    top, bot = R(0, -h / 2), R(0, h / 2)
    ul, ur = R(-w / 2, -h * 0.22), R(w / 2, -h * 0.22)
    ll, lr = R(-w / 2, h * 0.22), R(w / 2, h * 0.22)
    mt, mb = R(-w * 0.08, -h * 0.18), R(w * 0.06, h * 0.2)  # まん中の稜線
    outline([top, ur, lr, bot, ll, ul], config.CRYSTAL_UI["ink"], 3.0, glow=False)
    dark = (40, 20, 80, 255)
    poly([top, mt, ul], [mix(color, light, 0.85)])
    poly([top, ur, mt], [mix(color, light, 0.55)])
    poly([ul, mt, mb, ll], [mix(color, light, 0.35)])
    poly([mt, ur, lr, mb], [color])
    poly([ll, mb, bot], [mix(color, dark, 0.15)])
    poly([mb, lr, bot], [mix(color, dark, 0.35)])
    outline([top, ur, lr, bot, ll, ul], (255, 255, 255, 240), 1.3, glow=False)
    rl.draw_line_ex(rl.Vector2(*top), rl.Vector2(*mt), 1.2, rl.Color(255, 255, 255, 220))
    rl.draw_line_ex(rl.Vector2(*mt), rl.Vector2(*mb), 1.0, rl.Color(255, 255, 255, 140))



def gem5(cx, cy, r, color, tilt_deg=-10.0, tall=1.4):
    """五角形の宝石（底辺が平らで上がとがる）。面ごとに明暗。全体を tilt_deg 傾ける。tall：高さ / 幅"""
    angles = (-90, -18, 54, 126, 198)  # 上の頂点から時計回り（下の 2 点で平らな底辺）
    outer = [(math.cos(math.radians(a)) * r / tall ** 0.5, math.sin(math.radians(a)) * r * tall ** 0.5)
             for a in angles]
    outer = rotate_pts([(cx + x, cy + y) for x, y in outer], cx, cy, tilt_deg)
    tc = (cx, cy - r * 0.06)
    table = [(tc[0] + (x - cx) * 0.45, tc[1] + (y - cy) * 0.45) for x, y in outer]
    outline(outer, config.CRYSTAL_UI["ink"], 3.0, glow=False)
    shades = [0.6, -0.1, -0.4, -0.2, 0.35]
    for i in range(5):
        k = shades[i]
        c = mix(color, (255, 255, 255, 255), k) if k > 0 else mix(color, (40, 20, 80, 255), -k)
        poly([outer[i], outer[(i + 1) % 5], table[(i + 1) % 5], table[i]], [c])
    poly(table, [mix(color, (255, 255, 255, 255), 0.25)])
    outline(outer, (255, 255, 255, 240), 1.3, glow=False)
    rl.draw_line_ex(rl.Vector2(*table[4]), rl.Vector2(*table[0]), 1.2, rl.Color(255, 255, 255, 220))



def gem_from(rx, ry, size, angle_deg, color, color2=(255, 255, 255, 255), slim=0.3):
    """パネルの縁（根元 rx, ry）から外側（angle_deg の向き）へ生える宝石。根元は縁に少し隠れる。
    slim：太さ（長さに対する割合。小さいほど細長い）。面ごとに明暗"""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux
    root = (rx - ux * size * 0.12, ry - uy * size * 0.12)  # 少し縁の内側から
    tip = (rx + ux * size, ry + uy * size)
    m = (rx + ux * size * 0.42, ry + uy * size * 0.42)
    size *= 1.35  # 画面で見えやすい大きさに
    half = size * slim
    left = (m[0] + vx * half, m[1] + vy * half)
    right = (m[0] - vx * half, m[1] - vy * half)
    ridge = (rx + ux * size * 0.5 + vx * half * 0.15, ry + uy * size * 0.5 + vy * half * 0.15)
    dark = (40, 20, 80, 255)
    outline([root, left, tip, right], config.CRYSTAL_UI["ink"], 3.0, glow=False)
    poly([root, left, ridge], [mix(color, color2, 0.25)])
    poly([left, tip, ridge], [mix(color, color2, 0.75)])  # 光の当たる面
    poly([ridge, tip, right], [color])
    poly([root, ridge, right], [mix(color, dark, 0.3)])  # 影の面
    outline([root, left, tip, right], (255, 255, 255, 240), 1.3, glow=False)
    rl.draw_line_ex(rl.Vector2(*ridge), rl.Vector2(*tip), 1.0, rl.Color(255, 255, 255, 200))



def trapezoid_gem(rx, ry, root_w, tip_w, length, angle_deg, color, color2=(255, 255, 255, 255)):
    """台形の宝石：縁（根元 rx, ry）から外へ angle_deg の向きに伸びる。根元の幅 root_w、先の幅 tip_w"""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux
    r0 = (rx - ux * 3, ry - uy * 3)
    t0 = (rx + ux * length, ry + uy * length)
    p1 = (r0[0] + vx * root_w / 2, r0[1] + vy * root_w / 2)
    p2 = (t0[0] + vx * tip_w / 2, t0[1] + vy * tip_w / 2)
    p3 = (t0[0] - vx * tip_w / 2, t0[1] - vy * tip_w / 2)
    p4 = (r0[0] - vx * root_w / 2, r0[1] - vy * root_w / 2)
    mid_r, mid_t = ((p1[0] + p4[0]) / 2, (p1[1] + p4[1]) / 2), ((p2[0] + p3[0]) / 2, (p2[1] + p3[1]) / 2)
    outline([p1, p2, p3, p4], config.CRYSTAL_UI["ink"], 3.0, glow=False)
    poly([p1, p2, mid_t, mid_r], [mix(color, color2, 0.6)])
    poly([mid_r, mid_t, p3, p4], [mix(color, (40, 20, 80, 255), 0.2)])
    outline([p1, p2, p3, p4], (255, 255, 255, 240), 1.3, glow=False)
