"""戦闘画面以外（タイトル・キャラクター選び・相手選び・ステージ選び・読み込み中）を撮る。

    uv run python tools/capture_menu.py      → output/menu/<画面>.png

キャラクターの見本を読み終わるまでフレームを進めてから撮る。キー入力は使わない（画面は直接切り替える）。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import pyray as rl  # noqa: E402

import config  # noqa: E402
from render import fight_hud, ougi_fx, stage_fx, ui_kit  # noqa: E402
from render.lighting import Lighting  # noqa: E402
from render.menu import MENU_TEXT, Menu, draw_loading  # noqa: E402


def shot(menu, out, frames=4):
    for _ in range(frames):
        menu.update(1 / 60)
        rl.begin_drawing()
        menu.draw()
        rl.end_drawing()
    rl.begin_drawing()
    menu.draw()
    rl.end_drawing()
    rl.take_screenshot(out)


def main():
    rl.set_config_flags(rl.FLAG_MSAA_4X_HINT | rl.FLAG_WINDOW_HIDDEN)
    rl.init_window(config.WINDOW_WIDTH, config.WINDOW_HEIGHT, "menu")
    ui_kit.load_fonts(fight_hud.ALL_TEXT + MENU_TEXT + ougi_fx.TEXTS + stage_fx.TEXTS)
    lighting = Lighting()
    menu = Menu(lighting)
    Path("output/menu").mkdir(parents=True, exist_ok=True)
    shot(menu, "output/menu/title.png")
    menu.mode, menu.screen = "vs", "player"
    menu.cursor = [c["id"] for c in config.CHARACTERS].index(config.PLAYER_CHARACTER)
    shot(menu, "output/menu/player.png", frames=len(config.CHARACTERS) + 6)
    menu.player_char, menu.screen = config.PLAYER_CHARACTER, "cpu"
    menu.cursor = [c["id"] for c in config.CHARACTERS].index(config.CPU_CHARACTER)
    shot(menu, "output/menu/cpu.png", frames=6)
    menu.screen, menu.cursor = "stage", 0
    shot(menu, "output/menu/stage.png")
    for _ in range(3):  # 撮るのは前の画面のことがあるので、数回描いてから
        draw_loading()
    rl.take_screenshot("output/menu/loading.png")
    menu.unload()
    lighting.unload()
    ui_kit.unload_fonts()
    ui_kit.unload_smooth()
    rl.close_window()
    print("saved output/menu")


if __name__ == "__main__":
    main()
