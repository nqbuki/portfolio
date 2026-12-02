"""戦闘画面以外（タイトル・選ぶ画面・読み込み中）の板。戦闘画面と同じ見た目・同じ描き方（render/hud_shapes.bake_panel：
4 倍で描いて LANCZOS で縮め、ミップマップ無しで整数の位置に 1:1 で貼る）。値は render/ui_theme.MENU。

板の形：斜めの平行四辺形（直線の辺）に濃い紫の太い縁、上の辺にパステルの帯（帯の中だけ横のグラデーション）、
右の辺に小さなとげ。選んでいるときは外に薄い黄色の細い縁。宝石は参考画像をトレースしたもの（assets/ui/gem_shapes.json）。
"""

import math

import pyray as rl

from render import hud_shapes as shapes
from render import ui_kit as ui
from render import ui_theme as T

M = T.MENU
_cache = {}  # (種類, 大きさ, …) -> Texture2D


def _rgb(hx, a=255):
    return T.rgb(hx, a)


def _mix(c0, c1, t):
    return tuple(c0[i] + (c1[i] - c0[i]) * t for i in range(4))


def _quad(pts, colors):
    """凸の四角形（または三角形）を、頂点ごとの色で塗る"""
    rl.rl_begin(rl.RL_TRIANGLES)
    for i in range(1, len(pts) - 1):
        for k in (0, i, i + 1):
            c = colors[k]
            rl.rl_color4ub(int(c[0]), int(c[1]), int(c[2]), int(c[3]))
            rl.rl_vertex2f(*pts[k])
    rl.rl_end()


def _para(x0, y0, x1, y1, s):
    """上の辺が右へ s ずれた平行四辺形（左上・右上・右下・左下）"""
    return [(x0 + s, y0), (x1 + s, y0), (x1, y1), (x0, y1)]


def _grow(pts, d):
    """平行四辺形を外へ d だけ広げる（各辺を平行にずらす）"""
    (ax, ay), (bx, by), (cx, cy), (dx_, dy_) = pts
    s = ax - dx_  # 傾きのずれ
    h = dy_ - ay
    k = d * math.hypot(s, h) / h  # 斜めの辺を d ずらすための横の量
    return [(ax - k, ay - d), (bx + k, by - d), (cx + k, cy + d), (dx_ - k, dy_ + d)]


def _gem(index_list, sheet, placements, to_px):
    """トレースした宝石を、placements [(番号, 真ん中 x, y, 倍率)] の所に描く"""
    gems = shapes.sheet_gems(sheet)
    for gi, cx, cy, sc in placements:
        if gi >= len(gems):
            continue
        g = gems[gi]
        x0, y0, x1, y1 = g["box"]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        shapes._draw_tris(g["tris"], g["cols"], lambda px, py: to_px(cx + (px - mx) * sc, cy + (py - my) * sc))


def _bake(key, w, h, pad, draw_local):
    """(w + 2pad)×(h + 2pad) の絵を作って覚えておく。draw_local(P)：P(x, y) が板の座標 → 4 倍の画像の座標"""
    if key in _cache:
        return _cache[key]
    W, H = int(w + 2 * pad), int(h + 2 * pad)

    def draw_fn(k, ox, oy):
        rl.rl_set_texture(rl.rl_get_texture_id_default())
        draw_local(lambda x, y: ((x + pad) * k, (y + pad) * k))
        rl.rl_draw_render_batch_active()

    with ui.outside_smooth():  # 画面表示の 2 倍の画像の中で呼ばれても、作る間はそこから出る
        tex, _ = shapes.bake_panel((0, 0, W, H), draw_fn)
    _cache[key] = (tex, pad)
    return _cache[key]


def _blit(baked, x, y):
    """1:1 で整数の位置に貼る。画面表示の 2 倍の画像（ui_kit.begin_smooth）の中で呼んだときは、その画像に描かず、
    画面へ直接、2 倍の画像より奥に貼る（ui_kit.underlay）"""
    tex, pad = baked
    px, py = int(round(x - pad)), int(round(y - pad))

    def blit():
        rl.rl_draw_render_batch_active()
        rl.begin_blend_mode(rl.BLEND_ALPHA)
        rl.draw_texture(tex, px, py, rl.WHITE)
        rl.rl_draw_render_batch_active()
        rl.end_blend_mode()

    ui.underlay(blit)


# ------------------------------------------------------------ 板
def panel(x, y, w, h, accent="title", selected=False, gems=(), jags=True):
    """選べる項目などの板。gems：[(シート, 番号, 板の中の x, y, 倍率)]（板の左上が 0, 0）"""
    w, h = int(round(w)), int(round(h))
    key = ("panel", w, h, accent, selected, tuple(gems), jags)
    o = M["outline_w"]
    sel = M["selected_w"] if selected else 0
    pad = o + sel + M["jag_len"] + 4 + (int(max((g[4] for g in gems), default=0) * 60) if gems else 0)
    s = h * M["slant"]

    def draw_local(P):
        body = _para(0, 0, w - s, h, s)
        if selected:
            _quad([P(*p) for p in _grow(body, o + sel)], [_rgb(M["selected_edge"])] * 4)
        outline = _grow(body, o)
        navy = _rgb(M["outline"])
        _quad([P(*p) for p in outline], [navy] * 4)
        if jags:  # 右の辺のとげ（縁の色の三角形）
            n = M["jags"]
            (tx, ty), (bx, by) = outline[1], outline[2]
            for j in range(n):
                t0, t1 = (j + 0.25) / n, (j + 0.65) / n
                p0 = (tx + (bx - tx) * t0, ty + (by - ty) * t0)
                p1 = (tx + (bx - tx) * t1, ty + (by - ty) * t1)
                tip = ((p0[0] + p1[0]) / 2 + M["jag_len"], (p0[1] + p1[1]) / 2 - M["jag_len"] * 0.6)
                _quad([P(*p0), P(*tip), P(*p1)], [navy] * 3)
        fill = _rgb(M["fill_selected"] if selected else M["fill"])
        _quad([P(*p) for p in body], [fill] * 4)
        c0, c1 = (_rgb(c) for c in M["accent"][accent])
        st = M["stripe_h"]
        a = 1.0 - st / h
        stripe = [body[0], (body[1][0] - s * 0.15, body[1][1]),
                  (body[1][0] - s * 0.15 - s * st / h, st), (body[0][0] - s * st / h, st)]
        _quad([P(*p) for p in stripe], [c0, c1, c1, c0])
        for sheet, gi, gx, gy, sc in gems:
            _gem(None, sheet, [(gi, gx, gy, sc)], P)

    _blit(_bake(key, w, h, pad, draw_local), x, y)


def frame(x, y, w, h, accent, gems=()):
    """中が透けた枠（キャラクターの見本のまわり）：縁と上の帯だけ"""
    w, h = int(round(w)), int(round(h))
    key = ("frame", w, h, accent, tuple(gems))
    o = M["outline_w"] + 2
    pad = o + 4 + (int(max((g[4] for g in gems), default=0) * 60) if gems else 0)

    def draw_local(P):
        navy = _rgb(M["outline"])
        for r in ((-o, -o, w + o, 0), (-o, h, w + o, h + o), (-o, 0, 0, h), (w, 0, w + o, h)):
            _quad([P(r[0], r[1]), P(r[2], r[1]), P(r[2], r[3]), P(r[0], r[3])], [navy] * 4)
        c0, c1 = (_rgb(c) for c in M["accent"][accent])
        st = M["stripe_h"]
        _quad([P(0, 0), P(w, 0), P(w, st), P(0, st)], [c0, c1, c1, c0])
        for sheet, gi, gx, gy, sc in gems:
            _gem(None, sheet, [(gi, gx, gy, sc)], P)

    _blit(_bake(key, w, h, pad, draw_local), x, y)


def chip(x, y, w, h, color):
    """六角形の札（ヘッダーの P1 / CPU のタグと同じ形）"""
    w, h = int(round(w)), int(round(h))
    key = ("chip", w, h, color)
    o = 2

    def draw_local(P):
        e = h / 2
        hexa = [(e, 0), (w - e, 0), (w, h / 2), (w - e, h), (e, h), (0, h / 2)]
        out = [(e - o * 0.5, -o), (w - e + o * 0.5, -o), (w + o, h / 2), (w - e + o * 0.5, h + o), (e - o * 0.5, h + o),
               (-o, h / 2)]
        _quad([P(*p) for p in out], [_rgb(M["outline"])] * 6)
        _quad([P(*p) for p in hexa], [_rgb(color)] * 6)

    _blit(_bake(key, w, h, o + 2, draw_local), x, y)


def bar(x, y, w, h, color, alpha=255):
    """一色の平らな帯（下の操作の説明・読み込みの進み具合）"""
    w, h = int(round(w)), int(round(h))
    key = ("bar", w, h, color, alpha)

    def draw_local(P):
        _quad([P(0, 0), P(w, 0), P(w, h), P(0, h)], [_rgb(color, alpha)] * 4)

    _blit(_bake(key, w, h, 0, draw_local), x, y)


def text(s, x, y, size, color, key="it", align="left", outline=True):
    """白い太い字（濃い紫の縁）。位置は整数に丸める"""
    oc = (_rgb(M["outline"]), max(2, size * 0.07)) if outline else None
    return ui.text(s, round(x), round(y), size, _rgb(color) if isinstance(color, str) else color, key=key,
                   align=align, shadow=False, outline=oc)


def unload():
    for tex, _ in _cache.values():
        rl.unload_texture(tex)
    _cache.clear()
