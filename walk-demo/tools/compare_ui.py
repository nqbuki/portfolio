"""参考画像（docs/ui_ref）と撮った画面表示（tools/capture_ui.py の画像）を比べる。

    python tools/compare_ui.py [撮った画像]      （numpy・pillow が要る。既定：output/capture_ui.png）

部品ごとに、撮った画像から同じ場所を切り出して参考画像と同じ大きさに引き伸ばし（と、逆に参考画像を画面の大きさに縮め）、
  output/compare_<部品>.png・compare_<部品>_screen.png ：左から 参考画像 | 撮った画像 | 差分（赤いところが違う）
を保存して、差分率（%）を出す。
差分率 = 色が大きく違う画素 / （参考画像か撮った画像のどちらかに何か描いてある画素）。
顔（参考画像はイラスト）の場所は比べない。
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import ui_theme as T  # noqa: E402

DIFF_LEVEL = 60  # 色の違い（RGB のどれかの差）がこれより大きい画素を「違う」とする
BLANK_LEVEL = 240  # RGB がみなこれより明るい画素は「何も描いていない」


def mapping(sheet):
    if sheet.startswith("weapon"):
        return T.weapon_mapping(int(sheet[6]))
    spec = T.SHEETS[sheet]
    return spec["scale"], spec["origin"][0], spec["origin"][1]


# 部品：(名前, 参考画像, 比べる範囲 (ref px), 写し方に使う SHEETS の名前, 比べない多角形・四角)
PARTS = [
    ("timer", "top_bars.png", T.SHEETS["top"]["crop"], "top", []),
    ("header_p1", "header_v2.png", T.SHEETS["hdr_p1"]["crop"], "hdr_p1", [T.P1["portrait"]]),
    ("header_cpu", "header_v2.png", T.SHEETS["hdr_cpu"]["crop"], "hdr_cpu", [T.CPU["portrait"]]),
    ("guide", "guide.png", (120, 20, 945, 1170), "guide", []),
] + [  # 武器ボタンは1つずつ（ボタンの間を広げたので、それぞれの位置で切り出す）
    (f"weapon{i}", "weapons.png", (T.WEAPON_SPLIT[i], 175, T.WEAPON_SPLIT[i + 1], 545), f"weapon{i}", [])
    for i in range(len(T.WEAPON))
] + [
    ("select_menu", "select_menu.png", (555, 98, 2000, 346), "select", []),
]


def ref_image(name, crop):
    im = Image.open(ROOT / T.REF_DIR / name).convert("RGBA")
    if name == "select_menu.png":  # 市松模様の地：形の外を白にする（抜き出しと同じ方法）
        from tools.extract_ui_shapes import checker_alpha  # noqa: E402
        a = np.asarray(im).copy()
        a[..., 3] = checker_alpha(a[..., :3])
        im = Image.fromarray(a)
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB").crop(crop)


def compare(capture, part, at_screen=False):
    """at_screen=False：撮った画像を参考画像の大きさに引き伸ばして比べる。True：参考画像を画面の大きさに縮めて比べる"""
    name, ref_name, crop, sheet, ignore = part
    ref = ref_image(ref_name, crop)
    s, (rx, ry), (sx, sy) = mapping(sheet)
    x0, y0, x1, y1 = crop
    box = tuple(round(v) for v in (sx + (x0 - rx) * s, sy + (y0 - ry) * s, sx + (x1 - rx) * s, sy + (y1 - ry) * s))
    got = capture.crop(box)
    if at_screen:
        k = got.size[0] / ref.size[0]
        ref = ref.resize(got.size, Image.LANCZOS)
        ignore = [[(x0 + (x - x0) * k, y0 + (y - y0) * k) for x, y in poly] for poly in ignore]
        name += "_screen"
    else:
        got = got.resize(ref.size, Image.LANCZOS)
    a, b = np.asarray(ref).astype(int), np.asarray(got).astype(int)
    drawn = (a.min(axis=2) < BLANK_LEVEL) | (b.min(axis=2) < BLANK_LEVEL)
    mask = Image.new("L", ref.size, 255)
    d = ImageDraw.Draw(mask)
    for poly in ignore:
        d.polygon([(x - x0, y - y0) for x, y in poly], fill=0)
    use = drawn & (np.asarray(mask) > 0)
    diff = (np.abs(a - b).max(axis=2) > DIFF_LEVEL) & use
    rate = 100.0 * diff.sum() / max(1, use.sum())
    gray = np.asarray(ref.convert("L")).astype(np.uint8)
    heat = np.stack([gray] * 3, axis=2) // 2 + 127
    heat[diff] = (230, 30, 40)
    heat[~(np.asarray(mask) > 0)] = (120, 200, 255)
    W, H = ref.size
    out = Image.new("RGB", (W * 3 + 20, H), (255, 255, 255))
    out.paste(ref, (0, 0))
    out.paste(got, (W + 10, 0))
    out.paste(Image.fromarray(heat.astype(np.uint8)), (2 * W + 20, 0))
    path = ROOT / "output" / f"compare_{name}.png"
    path.parent.mkdir(exist_ok=True)
    out.save(path)
    return rate, use.sum(), diff.sum(), path


def main():
    cap_path = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "output" / "capture_ui.png")
    capture = Image.open(cap_path).convert("RGB")
    for at_screen, title in ((False, "参考画像の大きさで比べる"), (True, "画面の大きさで比べる")):
        print(title)
        total_use = total_diff = 0
        for part in PARTS:
            rate, use, diff, path = compare(capture, part, at_screen)
            total_use += use
            total_diff += diff
            print(f"  {part[0]:12s} 差分率 {rate:5.1f}%   {path.relative_to(ROOT)}")
        print(f"  {'全体':12s} 差分率 {100.0 * total_diff / max(1, total_use):5.1f}%")


if __name__ == "__main__":
    main()
