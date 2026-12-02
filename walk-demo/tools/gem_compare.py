"""宝石ごとに、参考画像の切り抜きと実装（tools/capture_ui.py の画像）の切り抜きを 8 倍で左右に並べる。

    python tools/gem_compare.py [撮った画像]      → output/gem_compare/<部品>_<番号>.png
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from render import ui_theme as T  # noqa: E402

IMAGES = {"hdr_p1": "header_v2.png", "hdr_cpu": "header_v2.png", "top": "top_bars.png"}


def main():
    cap = Image.open(sys.argv[1] if len(sys.argv) > 1 else ROOT / "output" / "capture_ui.png").convert("RGB")
    gems = json.loads((ROOT / T.GEM_SHAPES_FILE).read_text(encoding="utf-8"))
    out = ROOT / "output" / "gem_compare"
    out.mkdir(parents=True, exist_ok=True)
    for sheet, items in gems.items():
        spec = T.SHEETS[sheet]
        s, (rx, ry), (sx, sy) = spec["scale"], spec["origin"][0], spec["origin"][1]
        ref_img = Image.open(ROOT / T.REF_DIR / IMAGES[sheet]).convert("RGB")
        for i, g in enumerate(items):
            x0, y0, x1, y1 = g["box"]
            sb = [round(sx + (x0 - rx) * s), round(sy + (y0 - ry) * s), round(sx + (x1 - rx) * s), round(sy + (y1 - ry) * s)]
            got = cap.crop(sb)
            got = got.resize((got.width * 8, got.height * 8), Image.NEAREST)
            ref = ref_img.crop((x0, y0, x1, y1)).resize(got.size, Image.LANCZOS)
            o = Image.new("RGB", (got.width * 2 + 20, got.height + 18), "white")
            ImageDraw.Draw(o).text((4, 2), f"{sheet} #{i}  left: reference / right: implementation (x8 of screen px)", fill=(0, 0, 0))
            o.paste(ref, (0, 18))
            o.paste(got, (got.width + 20, 18))
            o.save(out / f"{sheet}_{i}.png")
    print("saved", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
