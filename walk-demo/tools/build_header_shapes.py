"""ヘッダー（P1・CPU）・中央のタイマーの形と、宝石を、直線の辺の多角形・平らな塗りで作る（docs/ui_header_spec.md 9 章）。

    python tools/build_header_shapes.py [--weapons]      （opencv-python・numpy・scipy・pillow が要る）
    --weapons：武器カード 1〜5 だけを作る（改訂 v3。weapon_cards_v2.png から）
    --panels：操作ガイド・SELECT・MENU だけを作り直す（にじみを無くすため。形・色・位置は参考画像のまま）

出力：
  assets/ui/ui_shapes.json の "hdr_p1"・"hdr_cpu"・"top"（ほかの部品はそのまま）
  assets/ui/gem_shapes.json（参考画像の宝石を 1 つずつトレースした多角形。render/ui_theme.GEM_SHAPES_FILE）
  output/gem_reference/<部品>_<番号>.png（参考画像の宝石の切り抜きを 8 倍にしたもの）

作り方（ぼかし・ノイズ・フェザーは使わない）：
  1. 参考画像の宝石・文字・顔の絵・帯（コードで描く）の所を、まわりの色（紺・タグの色・白）で塗る
  2. 不透明な所の外形を 1 つの紺の多角形にする（下地）
  3. 明るい画素（帯・タグ・顔の枠の白など）のかたまりを、それぞれ直線の辺の多角形にする。
     色は一色か、かたまりの左の端と右の端の色をつなぐ横のグラデーション（多角形の中だけ）
  4. HP の帯（跳ね上がりを含む）のまわりに、パネルと同じ太さの紺の縁を付ける
  5. CPU は P1 の多角形を左右反転して作り（ui_theme.HDR_MIRROR）、色だけ CPU の参考画像から取る
  6. 宝石：宝石を囲む範囲の明るい画素を面の数の色に分け、面ごとに直線の辺の多角形・面の真ん中の色で塗る
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import ui_theme as T  # noqa: E402
from tools.extract_ui_shapes import ear_clip, gem_rect, load_sheet, pack  # noqa: E402

B = T.HDR_BUILD


def lum(f):
    return 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]


def poly_mask(shape, pts, off=(0, 0)):
    m = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(m).polygon([(x - off[0], y - off[1]) for x, y in pts], fill=1)
    return np.asarray(m) > 0


def tris_of(pts):
    """凹多角形を耳切りで三角形に分ける（重心が多角形の外の三角形は捨てる）"""
    contour = np.array(pts, np.float32).reshape(-1, 1, 2)
    out = []
    for t in ear_clip(pts):
        g = (sum(pts[k][0] for k in t) / 3, sum(pts[k][1] for k in t) / 3)
        if cv2.pointPolygonTest(contour, g, False) >= 0:
            out.append(t)
    return out


def contours(mask, eps, min_area):
    """かたまりごとの外形を、直線の辺の多角形にする [(面積, [(x, y), ...]), ...]"""
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        a = cv2.contourArea(c)
        if a < min_area:
            continue
        p = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
        if len(p) >= 3:
            out.append((a, [(float(x) + 0.5, float(y) + 0.5) for x, y in p]))
    return out


class Shapes:
    """多角形（色は頂点ごと）を、描く順に集める"""

    def __init__(self):
        self.items = []  # (点の並び, 頂点の色 [(r, g, b)], 層の名前)

    def add(self, pts, colors, layer):
        self.items.append((pts, colors, layer))

    def to_json(self):
        tris, cols, layers = [], [], []
        for pts, colors, layer in self.items:
            idx = tris_of(pts)
            layers.append((layer, len(cols) // 3, len(idx)))
            for t in idx:
                for k in t:
                    tris += [round(pts[k][0], 2), round(pts[k][1], 2)]
                    cols.append(pack(colors[k]))
        xs, ys = tris[0::2], tris[1::2]
        sil = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
        return {"tris": tris, "cols": cols, "silhouette": sil, "count": len(cols) // 3, "layers": layers}


def x_gradient(rgb, sel, pts):
    """かけらの色：左の 1/4 と右の 1/4 の色の中央値をつなぐ横のグラデーション（小さいかけらは一色）"""
    ys, xs = np.nonzero(sel)
    px = rgb[ys, xs].astype(float)
    if len(px) == 0:
        return None
    if len(px) < B["flat_area"]:
        c = tuple(np.median(px, axis=0))
        return [c] * len(pts)
    x0, x1 = xs.min(), xs.max()
    w = max(1, x1 - x0)
    left = px[xs <= x0 + w / 4]
    right = px[xs >= x1 - w / 4]
    cl, cr = np.median(left, axis=0), np.median(right, axis=0)
    out = []
    for x, _ in pts:
        t = min(1.0, max(0.0, (x - (x0 + w / 8)) / max(1.0, w * 0.75)))
        out.append(tuple(cl + (cr - cl) * t))
    return out


def prepare(name, spec, side=None):
    """参考画像を読み、宝石・文字・顔の絵・帯の所を塗っておく。戻り値：(RGBA, 左上)"""
    img, off = load_sheet(name, spec)
    rgb = img[..., :3]
    alpha = img[..., 3] > 128
    f = rgb.astype(int)
    L = lum(f)
    navy_c = np.median(f[alpha & (L < B["navy_l"])], axis=0).astype(np.uint8)
    # 宝石：囲む範囲の中の紺でない画素を、まわりに合わせて塗る（紺に囲まれていれば紺、外なら透明）
    gems = getattr(T, spec["gems"]) if spec.get("gems") else []
    gm = np.zeros(alpha.shape, bool)
    for g in gems:
        gm |= poly_mask(alpha.shape, gem_rect(g, T.GEM_TRACE["outline"], T.GEM_TRACE["grow"]), off)
    protect = np.zeros(alpha.shape, bool)
    if side:
        protect |= poly_mask(alpha.shape, side["portrait"], off)
    gem_px = gm & alpha & ~(L < B["navy_l"]) & ~protect
    img[..., 3][gem_px] = 0
    # 文字：白い字は紺に、暗い字はまわりの地の色に
    for rect in spec.get("inpaint", []):
        x0, y0, x1, y1 = rect[:4]
        mode = rect[4] if len(rect) > 4 else "w"
        sl = (slice(y0 - off[1], y1 - off[1]), slice(x0 - off[0], x1 - off[0]))
        box = f[sl]
        bl = lum(box)
        if mode == "w":
            m = bl > B["text_white_l"]
            m = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            rgb[sl][m] = navy_c
        else:
            if isinstance(mode, str) and mode.startswith("#"):
                ground = np.array(T.rgb(mode)[:3], np.uint8)
            else:
                ground = np.median(box[bl >= 150], axis=0).astype(np.uint8)
            m = cv2.dilate((bl < 150).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            inner = np.zeros_like(m)
            inner[2:-2, 2:-2] = True
            rgb[sl][m & inner] = ground
    # 顔の絵：白で塗る
    for kind, shape, color in spec.get("fill", []):
        if kind == "rect":
            x0, y0, x1, y1 = shape
            shape = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        m = poly_mask(alpha.shape, shape, off)
        if kind == "whiten":
            m &= ~((L < 70) & (f[..., 2] - f[..., 1] > 20))
        rgb[m] = T.rgb(color)[:3]
        img[..., 3][m] = 255
    # 帯（コードで描く）：紺で塗る
    if side:
        for key in ("hp", "gauge"):
            m = poly_mask(alpha.shape, side[key], off)
            m = cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            rgb[m & (img[..., 3] > 128)] = navy_c
    # 紺に囲まれた穴（宝石を取った跡）は紺で埋める
    from scipy import ndimage
    solid = ndimage.binary_fill_holes(img[..., 3] > 128)
    hole = solid & (img[..., 3] <= 128)
    rgb[hole] = navy_c
    img[..., 3][hole] = 255
    return img, off, navy_c


def clean_edge(mask, scale):
    """外形をなめらかに：画面で edge_smooth_px より小さいでこぼこ・とげを、開く・閉じる処理でならす"""
    r = max(1, int(round(B["edge_smooth_px"] / scale)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)


def thin_parts(mask, scale, min_px=None):
    """画面で min_piece_px より細い所（縁に沿った細い筆のあと。ぼやけた筋に見える）を取り除いた形"""
    r = max(1, int(round((min_px or B["min_piece_px"]) / 2 / scale)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)


def build_panel(name, spec, side=None):
    """部品の多角形（P1 の参考画像の座標）と、明るいかけらの多角形を返す"""
    img, off, navy_c = prepare(name, spec, side)
    alpha = (img[..., 3] > 128).astype(np.uint8)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    rgb = img[..., :3]
    L = lum(rgb.astype(int))
    shapes = []  # (層, 点の並び（参考画像の座標）, 色の決め方)
    # 下地（紺）は外形より edge_grow だけ広げる：外の縁まで届いた明るい筆のあとにも紺の縁が付き、地と同化してぼやけない
    g = int(round(spec.get("edge_grow", B["edge_grow"])))
    grown = cv2.dilate(alpha, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))) if g else alpha
    grown = clean_edge(grown, spec["scale"])
    for a, pts in contours(grown, B["edge_eps_px"] / spec["scale"], 200):
        shapes.append(("base", [(x + off[0], y + off[1]) for x, y in pts], ("flat", tuple(int(v) for v in navy_c))))
    if side:  # HP の帯のまわりの紺の縁（跳ね上がりの先まで。背景と分けるため）
        k = 4
        big = np.zeros((alpha.shape[0] * k, alpha.shape[1] * k), np.uint8)
        cv2.fillPoly(big, [np.array([[(x - off[0]) * k, (y - off[1]) * k] for x, y in side["hp"]], np.int32)], 1)
        r = int(B["band_outline"] * k)
        big = cv2.dilate(big, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        for a, pts in contours(big, B["eps"] * k, 100):
            shapes.append(("band_outline", [(x / k + off[0], y / k + off[1]) for x, y in pts],
                           ("flat", tuple(int(v) for v in navy_c))))
    light = ((L >= B["light_l"]) & (alpha > 0)).astype(np.uint8)
    light = cv2.morphologyEx(light, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    light = thin_parts(light, spec["scale"], spec.get("min_piece_px"))
    n, lab = cv2.connectedComponents(light)
    pieces = []
    for i in range(1, n):
        m = lab == i
        for a, pts in contours(m, B["eps"], spec.get("min_area", B["min_area"])):
            pieces.append((a, [(x + off[0], y + off[1]) for x, y in pts]))
    pieces.sort(key=lambda p: -p[0])
    for a, pts in pieces:
        shapes.append(("light", pts, ("sample", None)))
    # 明るい面の上の色の付いた帯（操作ガイドの見出しの下のピンク〜水色の線など）：明るい画素のうち色の濃い所を、別の多角形に
    sat_min = spec.get("stripe_sat")
    if sat_min:
        f = rgb.astype(int)
        sat = f.max(axis=2) - f.min(axis=2)
        stripe = ((sat >= sat_min) & (L >= B["light_l"]) & (alpha > 0)).astype(np.uint8)
        stripe = cv2.morphologyEx(stripe, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        for a, pts in sorted(contours(stripe, B["eps"], B["min_area"]), key=lambda p: -p[0]):
            shapes.append(("stripe", [(x + off[0], y + off[1]) for x, y in pts], ("sample", None)))
    # 明るい面の中の紺の線・かけら（明るい面の外形で塗りつぶされてしまうので、上に描き直す）
    if spec.get("holes"):
        lit = np.zeros(alpha.shape, np.uint8)
        for a, pts in pieces:
            cv2.fillPoly(lit, [np.array([[x - off[0], y - off[1]] for x, y in pts], np.int32)], 1)
        dark = ((lit > 0) & (L < B["navy_l"]) & (alpha > 0)).astype(np.uint8)
        dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        for a, pts in contours(dark, B["eps"], B["min_area"]):
            shapes.append(("hole", [(x + off[0], y + off[1]) for x, y in pts], ("flat", tuple(int(v) for v in navy_c))))
    return shapes, img, off


def colorize(shapes, img, off, transform=None, src_img=None, src_off=None, exclude=None):
    """色を決めて Shapes にする。transform：点を変える（CPU の反転）。src_img：色を取る参考画像（CPU の参考画像）"""
    out = Shapes()
    rgb = (src_img if src_img is not None else img)[..., :3].astype(int)
    alpha = (src_img if src_img is not None else img)[..., 3] > 128
    o = src_off if src_off is not None else off
    L = lum(rgb)
    for layer, pts, (kind, col) in shapes:
        q = [transform(p) for p in pts] if transform else pts
        if transform:  # 反転すると点の回る向きが逆になるので並べ直す
            q = q[::-1]
        if kind == "flat":
            colors = [col] * len(q)
        else:
            sel = poly_mask(L.shape, q, o) & alpha & (L >= B["light_l"])
            if layer == "stripe":  # 色の濃い帯：その帯の色の画素だけから色を取る
                ff = rgb
                sel &= (ff.max(axis=2) - ff.min(axis=2)) >= 40
            if exclude is not None:
                sel &= ~exclude
            if transform:  # 反転前（P1）が白っぽいかけら（顔の枠など）なら、CPU でも白っぽい画素だけから色を取る
                L0 = lum(img[..., :3].astype(int))
                s0 = poly_mask(img.shape, pts, off) & (L0 >= B["light_l"])
                if s0.any() and np.median(L0[s0]) > B["white_l"]:
                    sel &= L >= B["white_l"] - 20
            colors = x_gradient(rgb, sel, [(x - o[0], y - o[1]) for x, y in q])
            if colors is None:  # 参考画像のその場所に明るい画素が無い：反転前の色を使う
                sel0 = poly_mask(img.shape, pts, off) & (lum(img[..., :3].astype(int)) >= B["light_l"])
                colors = x_gradient(img[..., :3].astype(int), sel0, [(x - off[0], y - off[1]) for x, y in pts])
                if transform:
                    colors = colors[::-1]
            if colors is None:
                continue
        out.add(q, colors, layer)
    return out


# ------------------------------------------------------------ 宝石のトレース
def trace_gems(sheet, image, gems, out_dir):
    """参考画像の宝石を 1 つずつトレースする。戻り値：[{"tris", "cols"}]（参考画像の座標）"""
    G = T.GEM_TRACE
    src = np.asarray(Image.open(ROOT / T.REF_DIR / image).convert("RGBA")).copy()
    if T.SHEETS[sheet].get("white_bg"):
        white = (src[..., :3].min(axis=2) > 242).astype(np.uint8)
        n, lab = cv2.connectedComponents(white)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        src[..., 3][np.isin(lab, edge[edge > 0]) & (white > 0)] = 0
    rgb = src[..., :3].astype(int)
    L = lum(rgb)
    alpha = src[..., 3] > 128
    navy_c = np.median(rgb[alpha & (L < B["navy_l"])], axis=0)
    result = []
    for gi, g in enumerate(gems):
        region = poly_mask(L.shape, gem_rect(g, 0, G["grow"]))
        body = region & alpha & (L >= G["light_l"])
        n, lab, st, _ = cv2.connectedComponentsWithStats(body.astype(np.uint8))
        if n < 2:
            continue
        # 宝石の真ん中にいちばん近い大きなかたまり
        cx, cy = g[0], g[1]
        best = max(range(1, n), key=lambda i: st[i][4] / (1 + 0.05 * np.hypot(st[i][0] + st[i][2] / 2 - cx,
                                                                               st[i][1] + st[i][3] / 2 - cy)))
        body = lab == best
        body = cv2.morphologyEx(body.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        ys, xs = np.nonzero(body)
        x0, y0, x1, y1 = xs.min() - 8, ys.min() - 8, xs.max() + 9, ys.max() + 9
        # 参考画像の切り抜き（8 倍）
        crop = Image.fromarray(src[y0:y1, x0:x1]).convert("RGBA")
        bg = Image.new("RGBA", crop.size, (255, 255, 255, 255))
        bg.alpha_composite(crop)
        bg.resize((crop.width * 8, crop.height * 8), Image.NEAREST).save(out_dir / f"{sheet}_{gi}.png")
        sh = Shapes()
        r = int(round(G["outline"]))
        ring = cv2.dilate(body.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        for a, pts in contours(ring, G["eps"], 20):
            sh.add(pts, [tuple(navy_c)] * len(pts), "outline")
        for a, pts in contours(body, G["eps"], 20):  # 面の下地（基本色）
            sh.add(pts, [tuple(np.median(rgb[body], axis=0))] * len(pts), "body")
        k = G["facets_large"] if body.sum() >= G["facet_area"] else G["facets_small"]
        lab_img = cv2.cvtColor(src[..., :3], cv2.COLOR_RGB2LAB).astype(np.float32)
        data = lab_img[body]
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _, kl, _ = cv2.kmeans(data, k, None, crit, 5, cv2.KMEANS_PP_CENTERS)
        facet = np.full(L.shape, -1, np.int32)
        facet[body] = kl.ravel()
        # 面の分かれ目のこまかいむらを、多数決でならす（細かいかけらがまだらに見えないように）
        sm = G["facet_smooth"]
        lab_u8 = (facet + 1).astype(np.uint8)
        for _ in range(2):
            lab_u8 = cv2.medianBlur(lab_u8, sm)
        facet = np.where(body, lab_u8.astype(np.int32) - 1, -1)
        faces = []
        for v in range(k):
            m = (facet == v).astype(np.uint8)
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
            for a, pts in contours(m, G["eps"], G["min_facet"]):
                fm = poly_mask(L.shape, pts) & (facet == v)
                core = cv2.erode(fm.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                c = np.median(rgb[core if core.any() else fm], axis=0) if fm.any() else None
                if c is not None:
                    faces.append((a, pts, tuple(c)))
        for a, pts, c in sorted(faces, key=lambda f: -f[0]):
            sh.add(pts, [c] * len(pts), "facet")
        d = sh.to_json()
        result.append({"tris": d["tris"], "cols": d["cols"], "box": [int(x0), int(y0), int(x1), int(y1)]})
    return result


# ------------------------------------------------------------ 武器カード（改訂 v3。10 章）
def card_alpha(rgb):
    """市松模様・白い地（UI ではない）を透明にした形"""
    from tools.extract_ui_shapes import checker_alpha
    return checker_alpha(rgb) > 128


def trace_gems_from(rgb, alpha, gems, light_l=None):
    """宝石をトレースして、面ごとの多角形のリスト [(層, 点の並び)] にする（色はあとで、カードごとに取る）"""
    G = T.GEM_TRACE
    L = lum(rgb)
    light_l = light_l or G["light_l"]
    out = []
    for g in gems:
        region = poly_mask(L.shape, gem_rect(g, 0, G["grow"]))
        body = region & alpha & (L >= light_l)
        n, lab, st, _ = cv2.connectedComponentsWithStats(body.astype(np.uint8))
        if n < 2:
            continue
        best = max(range(1, n), key=lambda i: st[i][4])
        body = cv2.morphologyEx((lab == best).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        r = int(round(G["outline"]))
        ring = cv2.dilate(body.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
        for a, pts in contours(ring, G["eps"], 20):
            out.append(("gem_outline", pts))
        for a, pts in contours(body, G["eps"], 20):
            out.append(("gem_body", pts))
        k = G["facets_large"] if body.sum() >= G["facet_area"] else G["facets_small"]
        data = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)[body]
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _, kl, _ = cv2.kmeans(data, k, None, crit, 5, cv2.KMEANS_PP_CENTERS)
        facet = np.full(L.shape, -1, np.int32)
        facet[body] = kl.ravel()
        # 面の分かれ目のこまかいむらを、多数決でならす（細かいかけらがまだらに見えないように）
        sm = G["facet_smooth"]
        lab_u8 = (facet + 1).astype(np.uint8)
        for _ in range(2):
            lab_u8 = cv2.medianBlur(lab_u8, sm)
        facet = np.where(body, lab_u8.astype(np.int32) - 1, -1)
        faces = []
        for v in range(k):
            m = cv2.morphologyEx((facet == v).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
            for a, pts in contours(m, G["eps"], G["min_facet"]):
                faces.append((a, pts))
        for a, pts in sorted(faces, key=lambda f: -f[0]):
            out.append(("gem_facet", pts))
    return out


def icon_mask(L, sat, box, V, inside=None):
    """アイコン：box（x0, y0, x1, y1）の中の、白く色の薄いかたまりのうちいちばん大きいものと、それに重なる
    （4 画素以内に近づく）かたまり（拳のしわで分かれた所など）を合わせたもの。きらめき（離れた小さなかたまり）は入れない。
    inside（パネルの形）の外にあるかたまりは使わない"""
    x0, y0, x1, y1 = [int(v) for v in box]
    wh = (L >= V["icon_l"]) & (sat < V["icon_sat"])
    n, lab, st, _ = cv2.connectedComponentsWithStats(wh.astype(np.uint8))
    cand = []
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if a >= 30 and x >= x0 and y >= y0 and x + w <= x1 and y + h <= y1:
            if inside is not None and inside[lab == k].mean() < 0.9:
                continue
            cand.append(k)
    m = np.zeros(L.shape, bool)
    if not cand:
        return m
    big = max(cand, key=lambda k: st[k][4])
    near = cv2.dilate((lab == big).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0  # 4 画素まで離れた所
    for k in cand:
        if k == big or near[lab == k].any():
            m |= lab == k
    return m


def surrounded(lab, k, panel, st):
    """かたまり k のまわり（5 画素の輪）の多くがパネルなら True（パネルの中のアイコン・きらめき）"""
    x, y, w, h = st[k][:4]
    sl = (slice(max(0, y - 6), y + h + 6), slice(max(0, x - 6), x + w + 6))
    comp = (lab[sl] == k).astype(np.uint8)
    ring = (cv2.dilate(comp, np.ones((11, 11), np.uint8)) > 0) & (comp == 0)
    return ring.any() and panel[sl][ring].mean() > 0.55


def card_offsets(alpha, boxes, t, pad):
    """各カードが手本のカードからどれだけずれているか (dx, dy)。濃い縁の形を重ねて求める"""
    x0, y0, x1, y1 = boxes[t]
    tmpl = alpha[y0:y1, x0:x1].astype(np.float32)
    out = []
    for i, (a0, b0, a1, b1) in enumerate(boxes):
        if i == t:
            out.append((0, 0))
            continue
        cx, cy = (a0 + a1) / 2 - (x1 - x0) / 2, (b0 + b1) / 2 - (y1 - y0) / 2
        sx, sy = int(cx) - pad, int(cy) - pad
        win = alpha[max(0, sy):sy + (y1 - y0) + 2 * pad, max(0, sx):sx + (x1 - x0) + 2 * pad].astype(np.float32)
        res = cv2.matchTemplate(win, tmpl, cv2.TM_CCORR_NORMED)
        _, _, _, loc = cv2.minMaxLoc(res)
        out.append((max(0, sx) + loc[0] - x0, max(0, sy) + loc[1] - y0))
    return out


def build_weapons(data):
    V = T.WEAPON_V3
    src = np.asarray(Image.open(ROOT / T.REF_DIR / V["image"]).convert("RGB")).astype(int)
    alpha = card_alpha(src.astype(np.uint8))
    L = lum(src)
    sat = src.max(axis=2) - src.min(axis=2)
    t = V["template"]
    offsets = card_offsets(alpha, V["boxes"], t, V["match_pad"])
    x0, y0, x1, y1 = V["boxes"][t]
    pad = 12
    X0, Y0, X1, Y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    # 手本のカード：名前の字・アイコンを消す（名前はリボンの色、アイコンはパネルの色で埋める）
    rgb = src.copy()
    from scipy import ndimage
    for bx0, by0, bx1, by1 in V["label_erase"]:
        box = np.zeros(L.shape, bool)
        box[by0:by1, bx0:bx1] = True
        text = box & (L < V["panel_l"]) & alpha
        text = cv2.dilate(text.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        ground = box & ~text & (L >= V["panel_l"])
        _, (iy, ix) = ndimage.distance_transform_edt(~ground, return_indices=True)
        rgb[text] = rgb[iy, ix][text]
    Lr = lum(rgb)
    panel = alpha & (Lr >= V["outline_l"]) & (Lr < V["panel_l"])
    panel_box = np.zeros(L.shape, bool)
    panel_box[Y0:Y1, X0:X1] = True
    # パネルの形（穴を埋めたいちばん大きなかたまり）：アイコンはこの中にある
    n_, lab_, st_, _ = cv2.connectedComponentsWithStats((panel & panel_box).astype(np.uint8))
    panel_shape = ndimage.binary_fill_holes(lab_ == 1 + int(np.argmax(st_[1:, 4])))
    icon_t = icon_mask(Lr, sat, V["icon_box"], V, panel_shape)
    _, (iy, ix) = ndimage.distance_transform_edt(~(panel & ~icon_t), return_indices=True)
    icon_grow = cv2.dilate(icon_t.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    rgb[icon_grow] = rgb[iy, ix][icon_grow]
    Lr = lum(rgb)
    panel = alpha & (Lr >= V["outline_l"]) & (Lr < V["panel_l"])  # アイコンを消したあとのパネル
    # 層ごとの多角形（手本の座標）
    gem_items = trace_gems_from(src, alpha, V["gems"])
    gem_mask = np.zeros(L.shape, bool)
    for layer, pts in gem_items:
        if layer == "gem_outline":
            gem_mask |= poly_mask(L.shape, pts)
    items = []
    base = (alpha & panel_box).astype(np.uint8)
    base = cv2.morphologyEx(base, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    g = V["edge_grow"]  # 外の縁の紺を広げる（明るい筆のあとが地と同化してぼやけないように）
    base = cv2.dilate(base, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1)))
    base = clean_edge(base, V["scale"])
    for a, pts in contours(base, B["edge_eps_px"] / V["scale"], 400):
        items.append(("outline", pts, "flat"))
    pnl = ndimage.binary_fill_holes(panel & ~gem_mask & panel_box).astype(np.uint8)
    pnl = cv2.morphologyEx(pnl, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # 中央のパネルは参考画像では斜めの平行四辺形（凸）。宝石・字に食われた欠けを埋めるため、凸包にする
    big = max(contours(pnl, B["eps"], 150), key=lambda v: v[0])[1]
    hull = cv2.convexHull(np.array(big, np.float32)).reshape(-1, 2)
    items.append(("panel", [(float(x), float(y)) for x, y in hull], "flat"))
    light = (alpha & (Lr >= V["panel_l"]) & ~gem_mask & panel_box).astype(np.uint8)
    light = cv2.morphologyEx(light, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    light = thin_parts(light, V["scale"])
    n, lab = cv2.connectedComponents(light)
    pieces = []
    for i in range(1, n):
        for a, pts in contours(lab == i, B["eps"], B["min_area"]):
            pieces.append((a, pts))
    for a, pts in sorted(pieces, key=lambda p: -p[0]):
        # パネルの中にすっかり収まる白いかけら＝きらめき（5 枚で同じ白）。ほかは帯・枠（カードごとの色）
        inner = poly_mask(L.shape, pts) & ~panel_shape
        items.append(("sparkle" if inner.sum() < 3 else "light", pts, "sample"))
    for layer, pts in gem_items:
        items.append((layer, pts, "flat" if layer != "gem_body" else "flat"))
    meta = {"offsets": offsets}
    for i in range(5):
        dx, dy = offsets[i]
        sh = Shapes()
        for layer, pts, kind in items:
            q = [(x + dx, y + dy) for x, y in pts]
            sel = poly_mask(L.shape, q) & alpha
            if layer in ("outline", "gem_outline"):
                dark = sel & (L < V["outline_l"])
                c = tuple(np.median(src[dark if dark.any() else alpha & (L < V["outline_l"])], axis=0))
                colors = [c] * len(pts)
            elif layer == "panel":
                m = sel & (L >= V["outline_l"]) & (L < V["panel_l"])
                c = tuple(np.median(src[m], axis=0)) if m.any() else (93, 75, 128)
                colors = [c] * len(pts)
            elif layer == "sparkle":  # きらめきは、カードごとにアイコンをよけた所にあるので、下でそのカードから取る
                continue
            elif layer.startswith("gem"):
                core = cv2.erode(sel.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                m = (core if core.any() else sel) & (L >= T.GEM_TRACE["light_l"])
                c = tuple(np.median(src[m], axis=0)) if m.any() else (240, 220, 245)
                colors = [c] * len(pts)
            else:
                m = sel & (L >= V["panel_l"])
                if i != t:  # ほかのカードでは名前の字の所を色に入れない
                    m &= ~(poly_mask(L.shape, [(a + dx, b + dy) for a, b in
                                                [(V["label_erase"][0][0], V["label_erase"][0][1]),
                                                 (V["label_erase"][0][2], V["label_erase"][0][1]),
                                                 (V["label_erase"][0][2], V["label_erase"][0][3]),
                                                 (V["label_erase"][0][0], V["label_erase"][0][3])]]) &
                           (L < V["icon_l"]) & (L < 200))
                colors = x_gradient(src, m, q)
                if colors is None:
                    continue
            sh.add(pts, colors, layer)
        # アイコン：このカードの参考画像から（パネルの中のいちばん大きな白いかたまり。中の線は穴として抜く）
        cb = V["boxes"][i]
        box = np.zeros(L.shape, bool)
        box[cb[1]:cb[3], cb[0]:cb[2]] = True
        ib = V["icon_box"]
        shifted = np.zeros(L.shape, bool)  # 手本のパネルの形を、このカードの所へずらしたもの
        ys_, xs_ = np.nonzero(panel_shape)
        ok = (ys_ + dy >= 0) & (ys_ + dy < L.shape[0]) & (xs_ + dx >= 0) & (xs_ + dx < L.shape[1])
        shifted[ys_[ok] + dy, xs_[ok] + dx] = True
        shifted = cv2.dilate(shifted.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        ic = icon_mask(L, sat, (ib[0] + dx, ib[1] + dy, ib[2] + dx, ib[3] + dy), V, shifted)
        if ic.any():
            from scipy import ndimage as ndi
            filled = ndi.binary_fill_holes(cv2.morphologyEx(ic.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
            white_c = tuple(np.median(src[ic], axis=0))
            for a, pts in contours(filled, B["eps"], 12):
                sh.add([(x - dx, y - dy) for x, y in pts], [white_c] * len(pts), "icon")
            holes = filled & ~ic  # アイコンの中の線（拳のしわなど）：その所の色
            nh, labh = cv2.connectedComponents(holes.astype(np.uint8))
            for k in range(1, nh):
                hm = labh == k
                hc = tuple(np.median(src[hm], axis=0))
                for a, pts in contours(hm, B["eps"] * 0.7, 6):
                    sh.add([(x - dx, y - dy) for x, y in pts], [hc] * len(pts), "icon_hole")
        # きらめき：このカードのパネルの中の、アイコンでない小さな白いかたまり（白の四芒星）
        wh = (L >= V["icon_l"]) & (sat < V["icon_sat"]) & shifted & ~cv2.dilate(ic.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        n, lab, st, _ = cv2.connectedComponentsWithStats(wh.astype(np.uint8))
        for k in range(1, n):
            if 25 <= st[k][4] <= V["sparkle_max"] and shifted[lab == k].mean() > 0.95:
                c = tuple(np.median(src[lab == k], axis=0))
                for a, pts in contours(lab == k, B["eps"] * 0.7, 10):
                    sh.add([(x - dx, y - dy) for x, y in pts], [c] * len(pts), "sparkle")
        d = sh.to_json()
        # 外形（選んでいるときの縁・当たりの四角）：形全体の外形
        d["silhouette"] = max(contours(base, 2.0, 400), key=lambda v: v[0])[1]
        data[f"weapon{i}"] = d
        # 参考画像の切り抜き（8 倍）
        crop = Image.fromarray(src[cb[1]:cb[3], cb[0]:cb[2]].astype(np.uint8))
        out = ROOT / "output" / "v3_reference"
        out.mkdir(parents=True, exist_ok=True)
        crop.resize((crop.width * 8, crop.height * 8), Image.NEAREST).save(out / f"card{i}.png")
    data["_weapon_meta"] = meta
    print("weapons", [data[f"weapon{i}"]["count"] for i in range(5)], "offsets", offsets)


def main():
    shapes_path = ROOT / T.SHAPES_FILE
    data = json.loads(shapes_path.read_text(encoding="utf-8"))
    if "--panels" in sys.argv:  # 操作ガイド・SELECT・MENU だけを作り直す（直線の辺の多角形・平らな塗り）
        for name in ("guide", "select", "menu"):
            sh, img, off = build_panel(name, T.SHEETS[name])
            data[name] = colorize(sh, img, off).to_json()
            print(name, data[name]["count"], "triangles")
        shapes_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        return
    if "--weapons" in sys.argv:  # 武器カードだけを作る（ヘッダー・タイマーはそのまま）
        build_weapons(data)
        shapes_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        return
    # P1
    spec = T.SHEETS["hdr_p1"]
    p1_shapes, p1_img, p1_off = build_panel("hdr_p1", spec, T.P1)
    data["hdr_p1"] = colorize(p1_shapes, p1_img, p1_off).to_json()
    # CPU：P1 の形を左右反転。色は CPU の参考画像から
    cspec = T.SHEETS["hdr_cpu"]
    c_img, c_off = load_sheet("hdr_cpu", cspec)
    gex = np.zeros(c_img.shape[:2], bool)
    for g in T.HEADER_GEMS_CPU:
        gex |= poly_mask(gex.shape, gem_rect(g, T.GEM_TRACE["outline"], T.GEM_TRACE["grow"]), c_off)
    mx, my = T.HDR_MIRROR
    data["hdr_cpu"] = colorize(p1_shapes, p1_img, p1_off, transform=lambda p: (mx - p[0], p[1] + my),
                               src_img=c_img, src_off=c_off, exclude=gex).to_json()
    # タイマー
    tspec = T.SHEETS["top"]
    t_shapes, t_img, t_off = build_panel("top", tspec)
    data["top"] = colorize(t_shapes, t_img, t_off).to_json()
    shapes_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    for k in ("hdr_p1", "hdr_cpu", "top"):
        print(k, data[k]["count"], "triangles")
    # 宝石
    out_dir = ROOT / "output" / "gem_reference"
    out_dir.mkdir(parents=True, exist_ok=True)
    gems = {
        "hdr_p1": trace_gems("hdr_p1", "header_v2.png", T.HEADER_GEMS_P1, out_dir),
        "hdr_cpu": trace_gems("hdr_cpu", "header_v2.png", T.HEADER_GEMS_CPU, out_dir),
        "top": trace_gems("top", "top_bars.png", T.TIMER_GEMS, out_dir),
    }
    gp = ROOT / T.GEM_SHAPES_FILE
    gp.write_text(json.dumps(gems, separators=(",", ":")), encoding="utf-8")
    print("gems", {k: len(v) for k, v in gems.items()}, "->", gp.relative_to(ROOT))


if __name__ == "__main__":
    main()
