"""参考画像（docs/ui_ref/*.png）から、画面表示の板・縁・結晶の形を多角形（三角形）に起こす。

    python tools/extract_ui_shapes.py      （opencv-python・numpy・scipy・pillow が要る）

出力：assets/ui/ui_shapes.json（render/ui_theme.SHAPES_FILE）と、確認用の output/extract_*.png。
手順（部品ごと）：
  1. render/ui_theme.py の fill（顔のイラストなど）を塗り、inpaint（文字など。コードで描く）を周りの色で埋める
  2. 画素を「紺の縁」「濃い地」「明るい色（色で7つに分ける）」に分け、小さなむらを多数決でならす
  3. かたまりごとに輪郭を多角形にし（細い所が自分に接しないよう 4 倍に広げて取る）、頂点の色を参考画像から取る
  4. 多角形を耳切りで三角形に分ける。いちばん下に形全体の下地（紺）を敷き、その上に面積の大きい順に重ねる
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import ui_theme as T  # noqa: E402


def load_sheet(name, spec):
    img = np.asarray(Image.open(ROOT / T.REF_DIR / spec["image"]).convert("RGBA")).copy()
    x0, y0, x1, y1 = spec["crop"]
    img = img[y0:y1, x0:x1].copy()
    if spec.get("checker"):
        img[..., 3] = checker_alpha(img[..., :3])
    if spec.get("white_bg"):  # 白い地（UI ではない）：画像の外周につながる白を透明にする
        white = (img[..., :3].min(axis=2) > 242).astype(np.uint8)
        n, lab = cv2.connectedComponents(white)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        bg = np.isin(lab, edge[edge > 0]) & (white > 0)
        img[..., 3] = np.where(bg, 0, 255).astype(np.uint8)
    return img, (x0, y0)


def gem_rect(g, outline, grow=(1.0, 1.0)):
    """宝石 (x, y, 長さ, 幅, 傾き, 色, 前) を囲む四角（ref px）"""
    cx, cy, ln, wd, ang = g[:5]
    r = np.radians(ang)
    ux, uy = np.sin(r), -np.cos(r)
    vx, vy = -uy, ux
    hl, hw = ln * grow[0] / 2 + outline, wd * grow[1] / 2 + outline
    return [(cx + ux * a * hl + vx * b * hw, cy + uy * a * hl + vy * b * hw) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))]


def erase_gems(img, off, name, spec):
    """参考画像の宝石を消す（宝石を作る関数で描き直すため）。宝石を囲む四角の中で、紺でない画素（宝石の面）を取る。
    紺の画素（パネル・顔の枠の縁と宝石の輪郭）は残し、紺に囲まれて穴になった所は紺で埋める
    （新しい宝石はパネルより手前に、同じ位置に描くので、残った輪郭はその下に隠れる）"""
    gems = getattr(T, spec["gems"])
    outline = T.GEM_OUTLINE[name]
    ox, oy = off
    f = img[..., :3].astype(int)
    lum = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    navy = (lum < 75) & (f[..., 2] - f[..., 1] > 18)
    protect = np.zeros(lum.shape, np.uint8)  # 顔の白い所・帯の所は消さない
    for kind, shape, color in spec.get("fill", []) + band_fills(spec):
        if kind == "poly":
            cv2.fillPoly(protect, [np.array([[x - ox, y - oy] for x, y in shape], np.int32)], 1)
    rects = np.zeros(lum.shape, np.uint8)
    for g in gems:
        cv2.fillPoly(rects, [np.array([[x - ox, y - oy] for x, y in gem_rect(g, outline, T.GEM_ERASE)], np.int32)], 1)
    alpha = img[..., 3] > 128
    remove = (rects > 0) & alpha & ~navy & (protect == 0)
    img[..., 3][remove] = 0
    solid = ndimage.binary_fill_holes(img[..., 3] > 128)
    hole = solid & (img[..., 3] <= 128)
    img[..., :3][hole] = T.rgb(T.GEM_OUTLINE_COLOR[name])[:3]
    img[..., 3][hole] = 255
    # 残った小さなかけら（宝石の面の切れ端）を捨てる
    n, lab, st, _ = cv2.connectedComponentsWithStats((img[..., 3] > 128).astype(np.uint8))
    for i in range(1, n):
        if st[i][4] < T.GEM_SPECK:
            img[..., 3][lab == i] = 0
    return img


def band_fills(spec):
    """ヘッダーの帯（HP・MP / SP。コードで描く）の場所を、少し広げて紺で塗る多角形"""
    if not spec.get("side"):
        return []
    side = getattr(T, spec["side"])
    g = T.HP_FILL_GROW
    out = []
    for key in ("hp", "gauge"):
        a, b, c, d = side[key]
        out.append(("poly", [(a[0], a[1] - g), (b[0], b[1] - g), (c[0], c[1] + g), (d[0], d[1] + g)],
                    T.BAND_FILL_COLOR))
    return out


def checker_alpha(rgb):
    """市松模様（透明の印）の上に描かれた画像から、部品の形を取る"""
    f = rgb.astype(int)
    lum = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    sat = f.max(axis=2) - f.min(axis=2)
    ui = ((sat > 40) | (lum < 175)).astype(np.uint8)
    ui = cv2.morphologyEx(ui, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(ui)
    keep = np.zeros_like(ui)
    for i in range(1, n):
        if st[i][4] > 3000:
            keep[lab == i] = 1
    keep = ndimage.binary_fill_holes(keep).astype(np.uint8)
    return keep * 255


def apply_edits(img, off, spec, inpaint_rects=()):
    ox, oy = off
    rgb = np.ascontiguousarray(img[..., :3])
    for kind, shape, color in spec.get("fill", []) + band_fills(spec):
        if kind == "rect":
            x0, y0, x1, y1 = shape
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        else:
            pts = shape
        poly = np.array([[x - ox, y - oy] for x, y in pts], np.int32)
        m = np.zeros(rgb.shape[:2], np.uint8)
        cv2.fillPoly(m, [poly], 1)
        if kind == "whiten":  # 多角形の中の、紺の縁でない画素（消し残したイラスト）を白にする
            f = rgb.astype(int)
            lum = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
            navy = (lum < T.EXTRACT["outline_keep_l"]) & (f[..., 2] - f[..., 1] > T.EXTRACT["outline_keep_blue"])
            sel = (m > 0) & ~navy
            rgb[sel] = T.rgb(color)[:3]
            continue
        if color == "nearest":  # 列ごとに、塗る所のすぐ上の地の色をそのまま下へのばす（地のグラデーションがつながる）
            for x in np.nonzero(m.any(axis=0))[0]:
                ys = np.nonzero(m[:, x])[0]
                rgb[ys, x] = rgb[max(0, ys[0] - 3), x]
        else:
            cv2.fillPoly(rgb, [poly], tuple(int(v) for v in T.rgb(color)[:3]))
        img[..., 3][m > 0] = np.maximum(img[..., 3][m > 0], 255)
    mask = np.zeros(rgb.shape[:2], np.uint8)
    for rect in list(spec.get("inpaint", [])) + list(inpaint_rects):
        # 箱の中の文字の画素だけを消す（地はそのまま残す）。mode："w" 白っぽい字、"d" 暗い字、無し：地の色から離れた画素
        x0, y0, x1, y1 = rect[:4]
        mode = rect[4] if len(rect) > 4 else None
        sl = (slice(max(0, y0 - oy), max(0, y1 - oy)), slice(max(0, x0 - ox), max(0, x1 - ox)))
        box = rgb[sl].astype(int)
        lum = 0.299 * box[..., 0] + 0.587 * box[..., 1] + 0.114 * box[..., 2]
        if mode == "w":
            far = ((lum > 185) & (box.max(axis=2) - box.min(axis=2) < 80)).astype(np.uint8)
        elif mode == "d":
            # 暗い字：箱を少し広げた範囲で暗いかたまりを探し、その範囲の縁に届くもの（カードの紺の地・縁）は字ではないので
            # 残す。字とそのにじみは、周りで混ぜて埋めると紺が入ってシミになるので、いちばん近い明るい地の色で埋める
            m = T.EXTRACT["text_margin"]
            H, W = rgb.shape[:2]
            ex = (slice(max(0, y0 - oy - m), min(H, y1 - oy + m)), slice(max(0, x0 - ox - m), min(W, x1 - ox + m)))
            area = rgb[ex].astype(int)
            alum = 0.299 * area[..., 0] + 0.587 * area[..., 1] + 0.114 * area[..., 2]
            dark = ((alum < T.EXTRACT["text_dark_l"]) & (img[ex][..., 3] > 128)).astype(np.uint8)
            n, lab_d = cv2.connectedComponents(dark)
            edge = set(np.unique(np.concatenate([lab_d[0], lab_d[-1], lab_d[:, 0], lab_d[:, -1]])))
            text = np.isin(lab_d, [k for k in range(1, n) if k not in edge]).astype(np.uint8)
            inbox = np.zeros_like(text)
            inbox[(y0 - oy) - ex[0].start:(y1 - oy) - ex[0].start, (x0 - ox) - ex[1].start:(x1 - ox) - ex[1].start] = 1
            k = T.EXTRACT["text_grow"] * 2 + 1  # 字のまわりのにじみまで消す
            text = cv2.dilate(text & inbox, np.ones((k, k), np.uint8)) & (img[ex][..., 3] > 128).astype(np.uint8)
            ground = (alum >= T.EXTRACT["text_dark_l"]) & (text == 0)
            if text.any() and ground.any():
                _, (iy, ix) = ndimage.distance_transform_edt(~ground, return_indices=True)
                area = np.where(text[..., None] > 0, area[iy, ix], area)
                rgb[ex] = area.astype(np.uint8)
            continue
        elif mode and mode.startswith("#"):  # 地の色を指定：その色から離れた画素を、いちばん近い地の色の画素で埋める
            gc = np.array(T.rgb(mode)[:3])
            near = np.abs(box - gc).sum(axis=2) <= T.EXTRACT["ground_tol"]
            if near.any():
                _, (iy, ix) = ndimage.distance_transform_edt(~near, return_indices=True)
                rgb[sl] = np.where(near[..., None], box, box[iy, ix]).astype(np.uint8)
            continue
        else:
            q = (box // 24).reshape(-1, 3)
            vals, counts = np.unique(q, axis=0, return_counts=True)
            ground = vals[counts.argmax()] * 24 + 12
            far = (np.abs(box - ground).sum(axis=2) > 90).astype(np.uint8)
        mask[sl] = np.maximum(mask[sl], cv2.dilate(far, np.ones((5, 5), np.uint8)) * 255)
    mask &= (img[..., 3] > 128).astype(np.uint8) * 255
    if mask.any():
        rgb = cv2.inpaint(rgb, mask, 7, cv2.INPAINT_TELEA)
    img[..., :3] = rgb
    return img


def classify(img, clusters, vote=5):
    rgb = img[..., :3].astype(np.float32)
    alpha = img[..., 3] > 128
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    lab = np.zeros(lum.shape, np.int32)
    # 暗い画素：明るさだけで分けると、縁に近い色の地（CPU の名前の帯 #1E154D など）が縁と入り混じって細かく割れる。
    # 5×5 の中央値でならした色で、縁の色・地の色のどれにいちばん近いかで分ける
    dark = alpha & (lum < T.EXTRACT["dark_l"])
    smooth = cv2.medianBlur(np.ascontiguousarray(img[..., :3]), 5).astype(np.float32)
    pal = [(1, c) for c in T.EXTRACT["outline_colors"]] + [(2, c) for c in T.EXTRACT["dark_colors"]]
    dist = np.stack([np.abs(smooth - np.array(T.rgb(c)[:3], np.float32)).sum(axis=2) for _, c in pal], axis=0)
    kind = np.array([k for k, _ in pal])[dist.argmin(axis=0)]
    lab[dark] = kind[dark]
    light = alpha & (lum >= T.EXTRACT["dark_l"])
    if light.sum() > clusters * 10:
        lab_img = cv2.cvtColor(img[..., :3], cv2.COLOR_RGB2LAB).astype(np.float32)
        data = lab_img[light]
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
        _, k_lab, _ = cv2.kmeans(data, clusters, None, crit, 3, cv2.KMEANS_PP_CENTERS)
        lab[light] = 3 + k_lab.ravel()
    # 小さなむらを多数決でならす（vote×vote）
    n = lab.max() + 1
    votes = np.stack([cv2.blur((lab == v).astype(np.float32), (vote, vote)) for v in range(n)], axis=0)
    out = votes.argmax(axis=0).astype(np.int32)
    out[~alpha] = 0
    out[alpha & (out == 0)] = 1
    return out


def ear_clip(pts):
    """単純な多角形を三角形に分ける（耳切り）。戻り値：頂点の番号の三つ組"""
    n = len(pts)
    if n < 3:
        return []
    idx = list(range(n))
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    if area < 0:
        idx.reverse()

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= -1e-9 and cross(b, c, p) >= -1e-9 and cross(c, a, p) >= -1e-9

    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        m = len(idx)
        found = False
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            found = True
            break
        if not found:  # 自己交差などで耳が無い：いちばん細い頂点を捨てて続ける
            idx.pop(0)
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def smooth_contours(mask, eps):
    """かたまりの外形を多角形にする。細い所（1〜2 画素）で輪郭が自分に接して三角形に分けられなくならないよう、
    なめらかに UP 倍へ広げた形で輪郭を取り、元の大きさに戻す。戻り値：外形ごとの [(x, y), ...]"""
    up = T.EXTRACT["contour_up"]
    big = cv2.resize(mask.astype(np.float32), (mask.shape[1] * up, mask.shape[0] * up), interpolation=cv2.INTER_LINEAR)
    big = (big >= 0.5).astype(np.uint8)
    cs, _ = cv2.findContours(big, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        if cv2.contourArea(c) < up * up:
            continue
        poly = cv2.approxPolyDP(c, eps * up, True).reshape(-1, 2).astype(np.float32)
        poly = (poly + 0.5) / up  # 広げた画素の中心 → 元の画像の座標（画素 i は i〜i+1 の範囲）
        if len(poly) >= 3:
            out.append((cv2.contourArea(c) / (up * up), [(float(x), float(y)) for x, y in poly]))
    return out


def clean(pts):
    """続けて同じ点・一直線の点を取り除く（三角形に分けやすくする）"""
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > 1e-3:
            out.append(p)
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-4:
                out.pop(i)
                changed = True
                break
    return out


def triangles(pts):
    """凹多角形を耳切りで三角形に分け、重心が多角形の中にあるものだけを返す"""
    contour = np.array(pts, np.float32).reshape(-1, 1, 2)
    ok = []
    for t in ear_clip(pts):
        g = (sum(pts[k][0] for k in t) / 3, sum(pts[k][1] for k in t) / 3)
        if cv2.pointPolygonTest(contour, g, False) >= 0:
            ok.append(t)
    return ok


def pack(c):
    return (int(c[0]) << 24) | (int(c[1]) << 16) | (int(c[2]) << 8) | 255


def extract(img, off, scale, eps, vote=5):
    lab = classify(img, T.EXTRACT["light_clusters"], vote)
    blur = cv2.GaussianBlur(img[..., :3], (0, 0), 0.8).astype(np.float32)
    min_area = T.EXTRACT["min_area_game"] / (scale * scale)
    pieces = []
    for v in range(1, lab.max() + 1):
        m = (lab == v).astype(np.uint8)
        n, cl, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < min_area:
                continue
            x0, y0, x1, y1 = max(0, x - 3), max(0, y - 3), min(m.shape[1], x + w + 3), min(m.shape[0], y + h + 3)
            comp = (cl[y0:y1, x0:x1] == i).astype(np.uint8)
            # となりと 1 画素重ねて隙間を作らない（紺の縁は外形を太らせないよう広げない。隙間は下地が埋める）
            grown = cv2.dilate(comp, np.ones((3, 3), np.uint8)) if v != 1 else comp
            sub = blur[y0:y1, x0:x1]
            inner = sub[cv2.erode(comp, np.ones((5, 5), np.uint8)) > 0]
            if len(inner) == 0:
                inner = sub[comp > 0]
            flat = np.median(inner, axis=0)
            use_flat = v == 1 or inner.std(axis=0).max() < T.EXTRACT["flat_std"]  # ほぼ一色：中の色の中央値で塗る
            if not use_flat:
                core = cv2.erode(comp, np.ones((T.EXTRACT["sample_inset"] * 2 + 1,) * 2, np.uint8))
                if core.sum() == 0:
                    core = cv2.erode(comp, np.ones((3, 3), np.uint8))
                if core.sum() == 0:
                    core = comp
                _, (iy, ix) = ndimage.distance_transform_edt(core == 0, return_indices=True)
            for area, poly in smooth_contours(grown, eps):
                poly = clean(poly)
                if len(poly) < 3:
                    continue
                if use_flat:
                    colors = [flat] * len(poly)
                else:
                    colors = [sub[iy[py, px], ix[py, px]] for px, py in
                              ((min(max(int(round(p[0])), 0), comp.shape[1] - 1),
                                min(max(int(round(p[1])), 0), comp.shape[0] - 1)) for p in poly)]
                pts = [(p[0] + x0 + off[0], p[1] + y0 + off[1]) for p in poly]
                pieces.append((area, pts, colors, triangles(pts), v))
    # 下地：形全体（参考画像の不透明な所）を紺の縁の色で塗る。色で分けた切れ端の間に隙間があっても透けない。
    # 外の縁の淡いにじみ（捨てた小さな切れ端）まで紺にしないよう、少し内側（base_inset 画素）に縮める
    alpha = (img[..., 3] > 128).astype(np.uint8)
    inset = T.EXTRACT["base_inset"]
    base = cv2.erode(alpha, np.ones((inset * 2 + 1,) * 2, np.uint8)) if inset else alpha
    navy = np.median(blur[lab == 1], axis=0) if (lab == 1).any() else np.array(T.rgb(T.COLOR["outline"])[:3])
    for area, poly in smooth_contours(base, eps):
        pts = [(p[0] + off[0], p[1] + off[1]) for p in clean(poly)]
        if len(pts) >= 3:
            pieces.append((float("inf"), pts, [navy] * len(pts), triangles(pts), 0))
    pieces.sort(key=lambda p: -p[0])
    tris, cols, layers = [], [], []
    for _, pts, colors, tri_idx, v in pieces:
        layers.append((int(v), len(cols) // 3, len(tri_idx)))  # (分けた色の番号, 最初の三角形, 三角形の数)
        for i0, i1, i2 in tri_idx:
            for k in (i0, i1, i2):
                tris += [round(pts[k][0], 1), round(pts[k][1], 1)]
                cols.append(pack(colors[k]))
    # 外形（選んでいるボタンの縁などに使う）：いちばん大きな外形
    _, big = max(smooth_contours(alpha, 2.0), key=lambda a: a[0])
    sil = [(p[0] + off[0], p[1] + off[1]) for p in big]
    return {"tris": tris, "cols": cols, "silhouette": sil, "count": len(cols) // 3, "layers": layers}, lab


def preview(name, img, lab):
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    bg = Image.new("RGBA", (img.shape[1], img.shape[0]), (255, 255, 255, 255))
    bg.alpha_composite(Image.fromarray(img))
    bg.save(out / f"extract_{name}_edited.png")
    rng = np.random.default_rng(1)
    pal = rng.integers(40, 255, (lab.max() + 1, 3)).astype(np.uint8)
    pal[0] = 255
    pal[1] = 0
    Image.fromarray(pal[lab]).save(out / f"extract_{name}_classes.png")


HEADER_SHEETS = ("top", "hdr_p1", "hdr_cpu")  # この 3 つは tools/build_header_shapes.py で作る（ここでは作らない）


def main():
    path = ROOT / T.SHAPES_FILE
    result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for name, spec in T.SHEETS.items():
        if name in HEADER_SHEETS:
            continue
        img, off = load_sheet(name, spec)
        img = apply_edits(img, off, spec)
        if spec.get("gems"):
            img = erase_gems(img, off, name, spec)
        data, lab = extract(img, off, spec["scale"], spec["eps"], spec.get("vote", 5))
        result[name] = data
        preview(name, img, lab)
        print(name, data["count"], "triangles")
    # 武器カードは改訂 v3 から tools/build_header_shapes.py --weapons で作る（ここでは作らない）
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print("wrote", path, path.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
