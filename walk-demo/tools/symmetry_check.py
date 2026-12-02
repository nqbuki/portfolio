"""P1 と CPU のヘッダーの形が左右対称かを確かめる（docs/ui_header_spec.md 9.4）。

    uv run python tools/symmetry_check.py      → output/symmetry_check.png

宝石は描かずに（位置は左右対称にしない決まりのため）、P1・CPU の板の絵を画面の位置に置いた形（不透明な所）を作り、
CPU を左右反転して P1 と重ねる。黒：両方にある、赤：P1 だけ、青：CPU だけ。ずれた画素の数を出す。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import pyray as rl  # noqa: E402

from render import hud_shapes as shapes  # noqa: E402


def mask(tex, x, y, w, h):
    img = rl.load_image_from_texture(tex)
    m = [[False] * w for _ in range(h)]
    for j in range(img.height):
        for i in range(img.width):
            if rl.get_image_color(img, i, j).a > 128 and 0 <= x + i < w and 0 <= y + j < h:
                m[y + j][x + i] = True
    rl.unload_image(img)
    return m


def main():
    rl.set_config_flags(rl.FLAG_WINDOW_HIDDEN)
    rl.init_window(1280, 720, "symmetry")
    shapes.bake_all()
    W, H = rl.get_screen_width(), 170
    tp, (xp, yp) = shapes._bake_shapes("hdr_p1", gems=False)
    tc, (xc, yc) = shapes._bake_shapes("hdr_cpu", gems=False)
    mp, mc = mask(tp, xp, yp, W, H), mask(tc, xc, yc, W, H)
    out = rl.gen_image_color(W, H, rl.WHITE)
    only_p1 = only_cpu = both = 0
    for y in range(H):
        for x in range(W):
            a, b = mp[y][x], mc[y][W - 1 - x]
            if a and b:
                both += 1
                rl.image_draw_pixel(out, x, y, rl.BLACK)
            elif a:
                only_p1 += 1
                rl.image_draw_pixel(out, x, y, rl.RED)
            elif b:
                only_cpu += 1
                rl.image_draw_pixel(out, x, y, rl.BLUE)
    rl.export_image(out, "output/symmetry_check.png")
    rl.unload_image(out)
    for t in (tp, tc):
        rl.unload_texture(t)
    shapes.unload()
    rl.close_window()
    total = both + only_p1 + only_cpu
    print(f"両方 {both}  P1 だけ {only_p1}  CPU だけ {only_cpu}  ずれ {100 * (only_p1 + only_cpu) / max(1, total):.3f}%")


if __name__ == "__main__":
    main()
