"""起こした形（assets/ui/ui_shapes.json）を、層（分けた色）ごとに単体で描いた画像と、埋まり方の検査を出す。

    python tools/inspect_layers.py [部品の名前（既定：guide）]

output/<部品>_layers/（武器ボタン weapon0〜4 は output/card_layers/<部品>/）に保存：
  layer_base.png（形全体の下地）・layer_outline.png（紺の縁）・layer_dark.png（濃い地）・layer_light_N.png（明るい色）・all.png（全部）・
  coverage.png（参考画像では形の中なのに、どの三角形にも塗られていない画素を赤で示す）
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import ui_theme as T  # noqa: E402


def draw_tris(size, off, tris, cols, start, count, img=None):
    img = img or Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for t in range(start, start + count):
        p = [(tris[(3 * t + k) * 2] - off[0], tris[(3 * t + k) * 2 + 1] - off[1]) for k in range(3)]
        c = [cols[3 * t + k] for k in range(3)]
        rgb = tuple(int(sum((cc >> sh) & 255 for cc in c) / 3) for sh in (24, 16, 8))
        d.polygon(p, fill=rgb + (255,))
    return img


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "guide"
    data = json.loads((ROOT / T.SHAPES_FILE).read_text(encoding="utf-8"))[name]
    if name.startswith("weapon"):  # 武器ボタン：weapons.png を WEAPON_SPLIT で切った範囲
        i = int(name[6])
        spec = {"image": "weapons.png", "crop": (T.WEAPON_SPLIT[i], 150, T.WEAPON_SPLIT[i + 1], 560)}
        out = ROOT / "output" / "card_layers" / name
    else:
        spec = T.SHEETS[name]
        out = ROOT / "output" / f"{name}_layers"
    x0, y0, x1, y1 = spec["crop"]
    size, off = (x1 - x0, y1 - y0), (x0, y0)
    out.mkdir(parents=True, exist_ok=True)
    tris, cols = data["tris"], data["cols"]
    groups = {}
    for v, start, count in data["layers"]:
        groups.setdefault(v, []).append((start, count))
    for v, ranges in sorted(groups.items()):
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        for start, count in ranges:
            draw_tris(size, off, tris, cols, start, count, img)
        label = "base" if v == 0 else "outline" if v == 1 else "dark" if v == 2 else f"light_{v - 3}"
        bg = Image.new("RGBA", size, (128, 128, 128, 255))
        bg.alpha_composite(img)
        bg.save(out / f"layer_{label}.png")
    full = draw_tris(size, off, tris, cols, 0, len(cols) // 3)
    full.save(out / "all.png")
    from tools.extract_ui_shapes import load_sheet  # 白い地・市松模様の地を透明にする処理も同じものを使う
    ref, _ = load_sheet(name, spec)
    inside = ref[..., 3] > 128
    if spec.get("gems"):  # 宝石は消して描き直すので、宝石の所は比べない
        from tools.extract_ui_shapes import gem_rect
        m = Image.new("L", size, 0)
        for g in getattr(T, spec["gems"]):
            ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in gem_rect(g, T.GEM_OUTLINE[name], T.GEM_ERASE)], fill=1)
        inside &= np.asarray(m) == 0
    painted = np.asarray(full)[..., 3] > 0
    hole = inside & ~painted
    cov = np.zeros(inside.shape + (3,), np.uint8)
    cov[inside] = (200, 200, 200)
    cov[painted] = (60, 60, 60)
    cov[hole] = (255, 0, 0)
    Image.fromarray(cov).save(out / "coverage.png")
    print(f"{name}: 形の中の画素 {inside.sum()}、塗られていない画素 {hole.sum()}（{100 * hole.sum() / inside.sum():.2f}%）、"
          f"三角形 {len(cols) // 3}、層 {len(groups)}")


if __name__ == "__main__":
    main()
