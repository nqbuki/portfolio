"""参考画像から起こした板・縁・結晶の形（assets/ui/ui_shapes.json）を、始めに画像へ描いておき、毎フレームそれを貼る。

形の座標は参考画像の画素（ref px）。render/ui_theme.SHEETS（武器ボタンは weapon_mapping）の倍率と位置で画面へ写す。
描いておく画像（bake_panel）：表示の大きさの BAKE_SCALE 倍（4 倍）の画像に描き、表示の大きさへ縮めて（高品質の縮小）
ミップマップ無しのテクスチャにする。縮めた絵の色はストレートアルファ（透明度を掛けていない色）。
貼るとき（draw）：画面の整数の位置に 1:1 で、画面表示の2倍の画像を縮める段を通さずに直接、画面表示より奥に貼る
（ui_kit.underlay）。深度は使わない。
"""

import colorsys
import json
import math
from pathlib import Path

import pyray as rl

from render import ui_kit as ui
from render import ui_theme as T
from render.lighting import _glsl_folder

_GL_SRC_ALPHA, _GL_ONE, _GL_ONE_MINUS_SRC_ALPHA, _GL_FUNC_ADD = 0x0302, 1, 0x0303, 0x8006
_data = {}
_baked = {}  # 名前 -> (Texture2D, 画面の左上 (x, y))
_screen = {"w": 0}
DISABLED = False  # True：形を貼らない（tools/capture_ui.py --no-shapes で、コードで描く物だけを見るとき）


_memo = {"w": None}  # 画面の幅ごとに覚えておく計算（毎フレーム同じ計算を何度もしないように）


def _memo_for_width():
    w = rl.get_screen_width()
    if _memo["w"] != w:
        _memo.clear()
        _memo["w"] = w
        _memo["factor"] = w / T.BASE_W
    return _memo


def factor():
    """画面の幅が 1280 でないときの倍率"""
    return _memo_for_width()["factor"]


def mapping(name):
    """その部品の (scale, ref の基準点, 画面の基準点)"""
    if name.startswith("weapon"):
        return T.weapon_mapping(int(name[6]))
    spec = T.SHEETS[name]
    (rx, ry), (sx, sy) = spec["origin"]
    return spec["scale"], (rx, ry), (sx, sy)


def to_screen(name, x, y):
    s, (rx, ry), (sx, sy) = mapping(name)
    f = factor()
    return (sx + (x - rx) * s) * f, (sy + (y - ry) * s) * f


def pts(name, points):
    return [to_screen(name, x, y) for x, y in points]


def scale(name):
    return mapping(name)[0] * factor()


def _load():
    if not _data:
        _data.update(json.loads(Path(T.SHAPES_FILE).read_text(encoding="utf-8")))
    return _data


def silhouette(name):
    """部品の外形（画面の座標）"""
    return pts(name, _load()[name]["silhouette"])


def bounds(name):
    """部品の外形を囲む画面の四角 (x, y, w, h)（画面の幅ごとに覚えておく）"""
    m = _memo_for_width()
    key = ("bounds", name)
    if key not in m:
        sil = silhouette(name)
        xs, ys = [p[0] for p in sil], [p[1] for p in sil]
        m[key] = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    return m[key]


def center(name):
    """描いておいた絵の真ん中（選んでいるときは、ここを中心に大きくする）"""
    m = _memo_for_width()
    key = ("center", name)
    if key not in m:
        m[key] = _extent(name)[4]
    return m[key]


def bake_all():
    """全部の部品を画像に描いておく（描画のテクスチャモードの外で呼ぶ）"""
    if _screen["w"] == rl.get_screen_width() and _baked:
        return
    unload()
    _screen["w"] = rl.get_screen_width()
    # 縮めるシェーダーを一度空の絵で使っておく（最初の 1 回目の結果が空になることがあるため）
    rl.unload_texture(bake_panel((0, 0, 4, 4), lambda k, ox, oy: None)[0])
    for name in _load():
        if name.startswith("_"):  # "_weapon_meta" など、形ではない情報
            continue
        _baked[name] = _bake_shapes(name)
        if name.startswith("weapon"):  # 選んでいるときの絵（大きく・黄色い縁）も描いておく
            _baked[name + ":selected"] = _bake_shapes(name, T.SELECTED_SCALE, T.rgb(T.COLOR["selected_edge"]))
    for tag, side in (("p1", T.P1), ("cpu", T.CPU)):  # 帯：満タンの絵を描いておき、表示は切り抜く範囲を変える
        sheet = side["sheet"]
        for bar, colors in (("hp", side["hp_colors"]), ("gauge", side["gauge_colors"])):
            gloss = T.BAND_GLOSS if bar == "hp" else None
            _baked[f"band:{tag}:{bar}"] = _bake_band(sheet, side[bar], colors, gloss)
            flat = {"hp": (("trail", "bar_trail"), ("low", "hp_low")), "gauge": (("full", "gauge_full"),)}[bar]
            for variant, cname in flat:  # 減った直後の白・少ないときの赤・満タンの黄色（同じ形で一色）
                c = T.COLOR[cname]
                _baked[f"band:{tag}:{bar}:{variant}"] = _bake_band(sheet, side[bar], [(0.0, c), (1.0, c)], None)
        for i, box in enumerate(side["wins"]):  # ◇（取ったラウンドで塗る）
            for won in (False, True):
                _baked[f"win:{tag}:{i}:{int(won)}"] = _bake_diamond(sheet, box, won)


def _extent(name, zoom=1.0, pad=0.0):
    """形の三角形（と宝石）を全部囲む画面の四角（整数）と、形の真ん中。zoom：真ん中を中心に大きくしたとき"""
    tris = _load()[name]["tris"]
    xs, ys = list(tris[0::2]), list(tris[1::2])
    for g in sheet_gems(name):  # 枠からはみ出す宝石も入るように、キャンバスを広めに取る
        xs += g["tris"][0::2]
        ys += g["tris"][1::2]
    (x0, y0), (x1, y1) = to_screen(name, min(xs), min(ys)), to_screen(name, max(xs), max(ys))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    x0, x1 = cx + (x0 - cx) * zoom - pad, cx + (x1 - cx) * zoom + pad
    y0, y1 = cy + (y0 - cy) * zoom - pad, cy + (y1 - cy) * zoom + pad
    x, y = math.floor(x0) - 1, math.floor(y0) - 1
    return x, y, math.ceil(x1) + 1 - x, math.ceil(y1) + 1 - y, (cx, cy)


def bake_panel(rect, draw_fn):
    """共通の処理：rect（画面の整数の四角 x, y, w, h）の絵を、表示の BAKE_SCALE 倍の画像に draw_fn で描き、
    表示の大きさへ縮めて、ミップマップ無しのテクスチャにして返す (Texture2D, (x, y))。
    draw_fn(k, x, y)：k 倍・左上が画面の (x, y) の座標で描く"""
    x, y, w, h = rect
    k = T.BAKE_SCALE
    rt = rl.load_render_texture(w * k, h * k)
    rl.begin_texture_mode(rt)
    rl.clear_background(rl.Color(0, 0, 0, 0))
    rl.rl_disable_depth_test()
    rl.rl_disable_depth_mask()
    # 三角形はふちまで不透明なので、この画像の画素は「透明」か「不透明」のどちらか（縁のぼかしは縮めるときに付く）
    rl.rl_set_blend_factors_separate(_GL_SRC_ALPHA, _GL_ONE_MINUS_SRC_ALPHA, _GL_ONE, _GL_ONE_MINUS_SRC_ALPHA,
                                     _GL_FUNC_ADD, _GL_FUNC_ADD)
    rl.begin_blend_mode(rl.BLEND_CUSTOM_SEPARATE)
    rl.rl_disable_backface_culling()
    draw_fn(k, x, y)
    rl.rl_draw_render_batch_active()
    rl.rl_enable_backface_culling()
    rl.end_blend_mode()
    rl.rl_enable_depth_mask()
    rl.end_texture_mode()
    img = _lanczos(rt.texture, w, h, k)  # 高品質の縮小（LANCZOS。変更前：rl.image_resize＝stb_image_resize の既定）
    rl.unload_render_texture(rt)
    tex = rl.load_texture_from_image(img)
    rl.unload_image(img)
    rl.set_texture_filter(tex, rl.TEXTURE_FILTER_POINT)  # 1:1 で貼るので補間しない
    return tex, (x, y)


_LANCZOS_FS = """#version 330
in vec2 fragTexCoord;
out vec4 finalColor;
uniform sampler2D texture0;
uniform vec2 srcSize;   // 4 倍の絵の大きさ [画素]
uniform float ratio;    // 縮める倍率（4）
uniform float taps;     // LANCZOS の a
const float PI = 3.14159265358979;
float L(float x) {
    x = abs(x);
    if (x < 1e-5) return 1.0;
    if (x >= taps) return 0.0;
    float px = PI * x;
    return taps * sin(px) * sin(px / taps) / (px * px);
}
void main() {
    vec2 p = fragTexCoord * srcSize;  // 出力の画素の真ん中（4 倍の絵の画素の座標）
    vec4 acc = vec4(0.0);
    float wsum = 0.0;
    int r = int(taps * ratio);
    for (int j = -r; j < r; j++) {
        float cy = floor(p.y) + float(j) + 0.5;
        float wy = L((cy - p.y) / ratio);
        if (wy == 0.0) continue;
        for (int i = -r; i < r; i++) {
            float cx = floor(p.x) + float(i) + 0.5;
            float wx = L((cx - p.x) / ratio);
            if (wx == 0.0) continue;
            vec4 c = texture(texture0, clamp(vec2(cx, cy), vec2(0.5), srcSize - 0.5) / srcSize);
            float wgt = wx * wy;
            acc += vec4(c.rgb * c.a, c.a) * wgt;  // 透明度を掛けた色で混ぜる（縁が黒ずまない）
            wsum += wgt;
        }
    }
    acc /= wsum;
    float a = clamp(acc.a, 0.0, 1.0);
    vec3 rgb = a > 0.0 ? clamp(acc.rgb / max(acc.a, 1e-4), 0.0, 1.0) : vec3(0.0);
    finalColor = vec4(rgb, a);  // ストレートアルファ（draw の BLEND_ALPHA と合わせる）
}
"""
_shader = {}


def _lanczos(src_tex, w, h, k):
    """4 倍の絵（RenderTexture のテクスチャ）を、LANCZOS で w×h に縮めた Image（上下は正しい向き）にする"""
    if "s" not in _shader:
        # GLSL 3.30 が使えないときは読み込まない（ラズパイでは Mesa のキャッシュのせいで「読めた」ことになり、落ちることがある）
        sh = rl.load_shader_from_memory(rl.ffi.NULL, _LANCZOS_FS) if _glsl_folder() == "glsl330" else None
        _shader["s"] = sh if sh is not None and sh.id > 0 else None
        if _shader["s"] is not None:  # 最初の 1 回目の結果が空になることがあるので、一度空の絵で使っておく
            warm = rl.load_render_texture(8, 8)
            rl.unload_image(_lanczos(warm.texture, 2, 2, 4))
            rl.unload_render_texture(warm)
    sh = _shader["s"]
    if sh is None:  # シェーダーが使えないとき：raylib の縮小
        img = rl.load_image_from_texture(src_tex)
        rl.image_flip_vertical(img)
        rl.image_resize(img, w, h)
        return img
    rl.set_texture_filter(src_tex, rl.TEXTURE_FILTER_POINT)
    out = rl.load_render_texture(w, h)
    loc = rl.get_shader_location(sh, "srcSize")
    rl.set_shader_value(sh, loc, rl.ffi.new("float[2]", [src_tex.width, src_tex.height]), rl.SHADER_UNIFORM_VEC2)
    rl.set_shader_value(sh, rl.get_shader_location(sh, "ratio"), rl.ffi.new("float *", float(k)),
                        rl.SHADER_UNIFORM_FLOAT)
    rl.set_shader_value(sh, rl.get_shader_location(sh, "taps"), rl.ffi.new("float *", float(T.LANCZOS_TAPS)),
                        rl.SHADER_UNIFORM_FLOAT)
    rl.begin_texture_mode(out)
    rl.clear_background(rl.Color(0, 0, 0, 0))
    rl.begin_blend_mode(rl.BLEND_CUSTOM)
    rl.rl_set_blend_factors(_GL_ONE, 0, _GL_FUNC_ADD)  # そのまま書く（重ねない）
    rl.begin_shader_mode(sh)
    rl.draw_texture_pro(src_tex, rl.Rectangle(0, 0, src_tex.width, src_tex.height), rl.Rectangle(0, 0, w, h),
                        rl.Vector2(0, 0), 0.0, rl.WHITE)
    rl.end_shader_mode()
    rl.end_blend_mode()
    rl.end_texture_mode()
    img = rl.load_image_from_texture(out.texture)
    rl.unload_render_texture(out)
    return img


def _bake_shapes(name, zoom=1.0, outline=None, gems=True, extra=None):
    """部品の絵（4 倍で描いて縮めたもの）。gems=False：宝石を描かない（左右対称の確認用）。
    extra：形の上に、画面の座標で描き足す関数（文字など。同じ 4 倍の画像に描いて一緒に縮める）"""
    d = _load()[name]
    width = T.SELECTED_OUTLINE * factor()
    tint = _weapon_tint if name.startswith("weapon") else None
    x, y, w, h, (cx, cy) = _extent(name, zoom, width * 2 if outline else 0)
    s, (rx, ry), (sx, sy) = mapping(name)
    f = factor()

    def P(px, py, k, ox, oy):
        qx, qy = (sx + (px - rx) * s) * f, (sy + (py - ry) * s) * f
        return (cx + (qx - cx) * zoom - ox) * k, (cy + (qy - cy) * zoom - oy) * k

    def draw_fn(k, ox, oy):
        if outline:  # 選んでいるボタンの黄色い縁（外にうっすら光）
            sil = [P(px, py, k, ox, oy) for px, py in d["silhouette"]]
            for wd, a in tuple((width * k, alpha) for k, alpha in T.SELECTED_GLOW) + ((width, 255),):
                c = rl.Color(outline[0], outline[1], outline[2], a)
                for p, q in zip(sil, sil[1:] + sil[:1]):
                    rl.draw_line_ex(rl.Vector2(*p), rl.Vector2(*q), wd * k, c)
                    rl.draw_circle_v(rl.Vector2(*p), wd * k / 2, c)
                rl.rl_draw_render_batch_active()
        to_px = lambda px, py: P(px, py, k, ox, oy)  # noqa: E731
        _draw_tris(d["tris"], d["cols"], to_px, tint)
        if gems:  # 宝石（トレースした多角形）：パネルと同じキャンバスに、パネルの後で
            for g in sheet_gems(name):
                _draw_tris(g["tris"], g["cols"], to_px)
        if extra is not None:  # 画面の座標 → この 4 倍の画像の座標
            rl.rl_draw_render_batch_active()
            rl.rl_push_matrix()
            rl.rl_scalef(k, k, 1.0)
            rl.rl_translatef(-ox, -oy, 0.0)
            extra()
            rl.rl_draw_render_batch_active()
            rl.rl_pop_matrix()

    return bake_panel((x, y, w, h), draw_fn)


def bake_with(name, extra):
    """部品 name の絵を、extra（画面の座標で描く文字など）を描き足した絵に作り直す（毎フレーム描かなくてよいように）"""
    old = _baked.get(name)
    with ui.outside_smooth():
        _baked[name] = _bake_shapes(name, extra=extra)
    if old is not None:
        rl.unload_texture(old[0])


# ------------------------------------------------------------ 宝石（参考画像を 1 つずつトレースした多角形）
_gems = {}


def sheet_gems(name):
    """その部品の宝石 [{"tris", "cols"}]（assets/ui/gem_shapes.json。座標はその部品の参考画像の ref px）"""
    if not _gems:
        path = Path(T.GEM_SHAPES_FILE)
        _gems.update(json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"_": []})
    return _gems.get(name, [])


def _draw_tris(tris, cols, to_px, tint=None):
    """三角形（座標 tris・頂点の色 cols）を、いま描いているキャンバスに描く"""
    rl.rl_set_texture(rl.rl_get_texture_id_default())
    for start in range(0, len(cols), 3000):  # 一度に送る頂点の数を抑える（3 の倍数ごとに区切る）
        rl.rl_begin(rl.RL_TRIANGLES)
        for i in range(start, min(start + 3000, len(cols))):
            c = cols[i]
            r, g, b = (c >> 24) & 255, (c >> 16) & 255, (c >> 8) & 255
            if tint:
                r, g, b = tint(r, g, b)
            rl.rl_color4ub(r, g, b, c & 255)
            rl.rl_vertex2f(*to_px(tris[2 * i], tris[2 * i + 1]))
        rl.rl_end()
        rl.rl_draw_render_batch_active()


def _fan(points, color):
    """凸の多角形を一色で塗る"""
    rl.rl_begin(rl.RL_TRIANGLES)
    rl.rl_color4ub(*[int(v) for v in color])
    for i in range(1, len(points) - 1):
        for p in (points[0], points[i], points[i + 1]):
            rl.rl_vertex2f(*p)
    rl.rl_end()


# ------------------------------------------------------------ 多角形の切り取り・三角形に分ける（帯の形用）
def clip_halfplane(poly, nx, ny, c):
    """多角形のうち nx*x + ny*y <= c の側だけを残す（Sutherland–Hodgman。凹の多角形でもよい）"""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        dp, dq = nx * p[0] + ny * p[1] - c, nx * q[0] + ny * q[1] - c
        if dp <= 0:
            out.append(p)
        if (dp <= 0) != (dq <= 0):
            t = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def ear_clip(pts):
    """凹多角形を三角形に分ける（耳切り）。戻り値：三角形の点の組"""
    n = len(pts)
    if n < 3:
        return []
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    tris = []
    guard = 0
    while len(idx) > 3 and guard < 4 * n:
        guard += 1
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(cross(a, b, pts[j]) >= 0 and cross(b, c, pts[j]) >= 0 and cross(c, a, pts[j]) >= 0
                   for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((a, b, c))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(pts[i] for i in idx))
    return tris


def _weapon_tint(r, g, b):
    """武器ボタンの地の色を薄くする（ui_theme.WEAPON_TINT）。暗い色（紺の地・縁）はそのまま"""
    t = T.WEAPON_TINT
    if 0.299 * r + 0.587 * g + 0.114 * b < t["min_lum"]:
        return r, g, b
    h, sat, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    v = min(1.0, v * (1.0 + t["value"]))
    sat = max(0.0, sat * (1.0 + t["saturation"]))
    return tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, sat, v))


def _bake_band(sheet, poly, stops, gloss=None):
    """帯（HP・MP / SP）：多角形（ref px。顔の側の上から時計回り。HP は跳ね上がりの先を含む）を、stops の色で
    顔の側から反対の側へなめらかに（区間の中は smoothstep）塗った満タンの絵。4 倍で描いて縮める。
    多角形を HP_STRIPS 本の細い縦の帯で切り、帯ごとに耳切りで三角形に分けて塗る（グラデーションは多角形の中だけ）。
    gloss：(高さの割合, 透明度)。帯の上の辺から高さの割合までを、はっきりした境の白い層で薄く明るくする"""
    q = pts(sheet, poly)
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    x, y = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
    w, h = math.ceil(max(xs)) + 1 - x, math.ceil(max(ys)) + 1 - y
    cols = [(t, T.rgb(hx)) for t, hx in stops]
    face_x = (q[0][0] + q[-1][0]) / 2  # 顔の側の端
    far_x = max(xs) if face_x < (min(xs) + max(xs)) / 2 else min(xs)  # 反対の側の端（跳ね上がりの先を含む）

    def color(t):
        for (t0, c0), (t1, c1) in zip(cols, cols[1:]):
            if t <= t1:
                u = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
                u = u * u * (3 - 2 * u)
                return [c0[i] + (c1[i] - c0[i]) * u for i in range(3)]
        return list(cols[-1][1][:3])

    def tri(points, colors):
        for a_, b_, c_ in ear_clip(points):
            for p_ in (a_, b_, c_):
                cc = colors(p_)
                rl.rl_color4ub(int(round(cc[0])), int(round(cc[1])), int(round(cc[2])), int(cc[3]) if len(cc) > 3 else 255)
                rl.rl_vertex2f(*p_)

    def draw_fn(k, ox, oy):
        S = [((px - ox) * k, (py - oy) * k) for px, py in q]
        fx, rx = (face_x - ox) * k, (far_x - ox) * k
        lo, hi = min(fx, rx), max(fx, rx)
        rl.rl_set_texture(rl.rl_get_texture_id_default())
        rl.rl_begin(rl.RL_TRIANGLES)
        n = T.HP_STRIPS
        for i in range(n):
            xa, xb = lo + (hi - lo) * i / n, lo + (hi - lo) * (i + 1) / n
            if i == 0:
                xa = -1e6
            if i == n - 1:
                xb = 1e6
            piece = clip_halfplane(clip_halfplane(S, -1, 0, -xa), 1, 0, xb)
            if len(piece) >= 3:
                tri(piece, lambda p_: color(min(1.0, max(0.0, (p_[0] - fx) / ((rx - fx) or 1.0)))))
        rl.rl_end()
        if gloss:  # 上の辺（顔の側の上の点から次の点）と平行に、高さの割合だけ下げた線より上
            frac, alpha = gloss
            (ax, ay), (bx, by) = S[0], S[1]
            hgt = abs(S[-1][1] - S[0][1])
            nx, ny = -(by - ay), (bx - ax)
            ln = math.hypot(nx, ny) or 1.0
            nx, ny = nx / ln, ny / ln
            if ny < 0:
                nx, ny = -nx, -ny
            c = nx * ax + ny * ay + hgt * frac * abs(ny)
            top = clip_halfplane(S, nx, ny, c)
            if len(top) >= 3:
                rl.rl_begin(rl.RL_TRIANGLES)
                tri(top, lambda p_: (255, 255, 255, alpha))
                rl.rl_end()

    tex, pos = bake_panel((x, y, w, h), draw_fn)
    return tex, pos, (face_x, far_x)


def _bake_diamond(sheet, box, filled):
    """◇（ラウンドの印）。線の太さは WIN_MARK、取ったときは中を塗る"""
    x0, y0, x1, y1 = box
    q = pts(sheet, [((x0 + x1) / 2, y0), (x1, (y0 + y1) / 2), ((x0 + x1) / 2, y1), (x0, (y0 + y1) / 2)])
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    x, y = math.floor(min(xs)) - 2, math.floor(min(ys)) - 2
    w, h = math.ceil(max(xs)) + 2 - x, math.ceil(max(ys)) + 2 - y
    lw = T.WIN_MARK["line"] * scale(sheet)
    line = T.rgb(T.COLOR[T.WIN_MARK["color"]])
    fill = T.rgb(T.COLOR.get(T.WIN_MARK["fill"], "#FFE680")) if filled else None

    def draw_fn(k, ox, oy):
        S = [((px - ox) * k, (py - oy) * k) for px, py in q]
        cx, cy = sum(p[0] for p in S) / 4, sum(p[1] for p in S) / 4
        inner = [(cx + (px - cx) * (1 - lw * k * 1.41 / max(1.0, abs(px - cx) + abs(py - cy))),
                  cy + (py - cy) * (1 - lw * k * 1.41 / max(1.0, abs(px - cx) + abs(py - cy)))) for px, py in S]
        rl.rl_set_texture(rl.rl_get_texture_id_default())
        for i in range(4):  # 線：外の辺と内の辺の間を 4 つの台形で塗る
            _fan([S[i], S[(i + 1) % 4], inner[(i + 1) % 4], inner[i]], line)
        if fill:
            _fan(inner, fill)

    return bake_panel((x, y, w, h), draw_fn)


def draw_band(key, t0, t1, face_left):
    """描いておいた帯を、顔の側から t0〜t1（0〜1）の範囲だけ切り抜いて 1:1 で貼る（伸び縮みさせない）。
    切り抜く境は整数の画素に丸める。face_left：顔が左（P1）"""
    if DISABLED or key not in _baked or t1 <= t0:
        return
    tex, (x, y), (face_x, far_x) = _baked[key]
    span = far_x - face_x
    xa, xb = sorted((face_x + span * t0, face_x + span * t1))
    if t0 <= 0.0:  # 顔の側の端は、帯の絵の端まで（斜めの端を切らない）
        xa, xb = (x, xb) if face_left else (xa, x + tex.width)
    if t1 >= 1.0:  # 反対の側の端（とがった先）も絵の端まで
        xa, xb = (xa, x + tex.width) if face_left else (x, xb)
    u0, u1 = max(0, int(round(xa - x))), min(tex.width, int(round(xb - x)))
    if u1 <= u0:
        return

    def blit():
        rl.rl_draw_render_batch_active()
        rl.rl_disable_depth_test()
        rl.begin_blend_mode(rl.BLEND_ALPHA)
        rl.draw_texture_rec(tex, rl.Rectangle(u0, 0, u1 - u0, tex.height), rl.Vector2(int(x) + u0, int(y)), rl.WHITE)
        rl.rl_draw_render_batch_active()
        rl.end_blend_mode()

    ui.underlay(blit)


def bake_textured(texture, points, flip_u=False):
    """画像（顔アイコンなど）を多角形（画面の座標）に切り抜いた絵を、ほかの板と同じ bake_panel で作る。
    左右の反転（flip_u）は、ここ（4 倍で描く段）で行う。戻り値は draw_baked に渡す"""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x, y = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
    w, h = math.ceil(max(xs)) + 1 - x, math.ceil(max(ys)) + 1 - y
    rl.set_texture_filter(texture, rl.TEXTURE_FILTER_BILINEAR)

    def draw_fn(k, ox, oy):
        ui.textured_poly(texture, [((px - ox) * k, (py - oy) * k) for px, py in points], flip_u=flip_u)

    return bake_panel((x, y, w, h), draw_fn)


def baked(key):
    """描いておいた絵（無ければ None）"""
    v = _baked.get(key)
    return v[:2] if v else None


def draw_baked(baked):
    """bake_textured などで作った (Texture2D, (x, y)) を、画面表示より奥に 1:1 で貼る"""
    if DISABLED or baked is None:
        return
    tex, (x, y) = baked
    ui.underlay(lambda: _blit(tex, x, y))


def draw(name, selected=False):
    """描いておいた部品を、画面表示より奥に 1:1 で貼る（画面表示の2倍の画像の中で呼んでも、そこには描かない）"""
    key = name + ":selected" if selected else name
    if DISABLED or key not in _baked:
        return
    tex, (x, y) = _baked[key][:2]
    ui.underlay(lambda: _blit(tex, x, y))


def _blit(tex, x, y):
    """縮めた絵はストレートアルファ（色に透明度を掛けていない）なので、ふつうの重ね方で貼る。
    （4 倍の画像は三角形がふちまで不透明で、縮めるときに stb_image_resize が透明度で重みを付けて混ぜるため）"""
    rl.rl_draw_render_batch_active()
    rl.rl_disable_depth_test()
    rl.begin_blend_mode(rl.BLEND_ALPHA)
    rl.draw_texture(tex, int(x), int(y), rl.WHITE)
    rl.rl_draw_render_batch_active()
    rl.end_blend_mode()


def text_box(name, spec, s, color=None, outline=None, bold=0.0):
    """ui_theme の文字の指定 (字の箱, そろえ, フォント, 色名) で書く。字の箱は大文字の上端〜下端"""
    (x0, y0, x1, y1), align, key, cname = spec[:4]
    color = color or T.rgb(T.COLOR[cname])
    top, cap = T.FONT_METRICS[key]
    sx0, sy0 = to_screen(name, x0, y0)
    sx1, sy1 = to_screen(name, x1, y1)
    size = (sy1 - sy0) / cap
    w = ui.measure(s, size, key)
    if w > (sx1 - sx0) * T.TEXT_FIT and sx1 - sx0 > 2:  # 字の箱より広いときは、箱の幅に収まるように小さく
        size *= (sx1 - sx0) * T.TEXT_FIT / w
        sy0 += ((sy1 - sy0) - size * cap) / 2
    x = {"left": sx0, "right": sx1, "center": (sx0 + sx1) / 2}[align]
    if bold and outline is None:  # 同じ色の細い縁で太く見せる
        outline = (color, size * bold)
    return ui.text(s, x, sy0 - size * top, size, color, key=key, align=align, shadow=False, outline=outline)


def text_center(name, center, cap_ref, s, key, color, angle=0.0, bold=0.0):
    """字の真ん中・字の高さ（ref px）を決めて、回して書く（angle：負で右肩上がり）。
    bold：字を太く見せるため、同じ色で少しずらして重ねる量（大きさに対する比）"""
    cx, cy = to_screen(name, *center)
    top, cap = T.FONT_METRICS[key]
    size = cap_ref * scale(name) / cap
    f = ui.font(key)
    spacing = size * 0.04
    w = rl.measure_text_ex(f, s, size, spacing).x
    org = rl.Vector2(w / 2, size * (top + cap / 2))
    offsets = [(0, 0)]
    if bold:
        b = size * bold
        offsets += [(b * math.cos(k * math.pi / 4), b * math.sin(k * math.pi / 4)) for k in range(8)]
    for ox, oy in offsets:
        rl.draw_text_pro(f, s, rl.Vector2(cx + ox, cy + oy), org, angle, size, spacing, rl.Color(*color))
    return w


def unload():
    for v in _baked.values():
        rl.unload_texture(v[0])
    _baked.clear()
    _screen["w"] = 0
