"""画面表示のフォントの寸法を測る（render/ui_theme.py の FONT_METRICS の値を出す）。

    uv run python tools/measure_fonts.py

大きさ 100 で文字を描き、字の上端（描く位置からの下がり）と字の高さを、大きさに対する比で出す。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pyray as rl  # noqa: E402

from render import ui_kit as ui  # noqa: E402

SAMPLES = {"it": "HE", "num": "59", "jp": "操作", "jpr": "操作"}


def main():
    rl.set_config_flags(rl.FLAG_WINDOW_HIDDEN)
    rl.init_window(320, 200, "fonts")
    ui.load_fonts(list(SAMPLES.values()))
    rt = rl.load_render_texture(400, 180)
    for key, ch in SAMPLES.items():
        rl.begin_texture_mode(rt)
        rl.clear_background(rl.Color(0, 0, 0, 255))
        rl.draw_text_ex(ui.font(key), ch, rl.Vector2(20, 20), 100, 4, rl.WHITE)
        rl.end_texture_mode()
        img = rl.load_image_from_texture(rt.texture)
        rl.image_flip_vertical(img)
        ys = [y for y in range(img.height) for x in range(0, img.width, 2) if rl.get_image_color(img, x, y).r > 128]
        rl.unload_image(img)
        top, bottom = min(ys), max(ys)
        glyph = rl.get_glyph_index(ui.font(key), ord(ch[0]))
        print(f'"{key}": ({(top - 20) / 100:.3f}, {(bottom - top + 1) / 100:.3f}),  # glyph index {glyph}')
    rl.unload_render_texture(rt)
    ui.unload_fonts()
    rl.close_window()


if __name__ == "__main__":
    main()
