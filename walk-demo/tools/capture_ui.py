"""対戦の画面表示（HUD）だけを白い地に描いて保存する（参考画像と比べるため）。

    uv run python tools/capture_ui.py [保存先 .png] [--selected [--weapon=1〜5]] [--bg=#RRGGBB] [--no-shapes] [--level=0〜100]      （既定：output/capture_ui.png）

ゲームの画面と同じ 1280×720 で、参考画像と同じ値（YAMANEKO / SWAT・HP 100・残り 59 秒・ROUND 1）を出す。
顔アイコンは無し（参考画像のイラストとは比べない）。ゲームの処理は使わず、表示に要る値だけを持つ仮の物を渡す。
"""

import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os  # noqa: E402

os.chdir(ROOT)

import pyray as rl  # noqa: E402

import config  # noqa: E402
from render import fight_hud, hud, stage_fx, ougi_fx  # noqa: E402
from render import ui_kit as ui  # noqa: E402


def fake_fighter(i, name, is_cpu):
    combat = NS(mp=100.0, power_time=0.0, pending_weapon=None, weapon="fists", notice=None, aiming=False,
                spell_cooldown=0.0, action="idle", ammo=config.PISTOL_AMMO, aim_pitch=0.0)
    ch = NS(combat=combat, yaw=0.0)
    return NS(id=i, name=name, is_cpu=is_cpu, hp=config.FIGHTER_HP, gauge=config.GAUGE_MAX * 0.999, flash=0.0,
              ch=ch, x=0.0 if i == 0 else 2.0, z=0.0 if i == 0 else 4.0)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = args[0] if args else "output/capture_ui.png"
    selected = "--selected" in sys.argv  # 付けないときは、参考画像と同じく選んでいる武器ボタンを出さない
    bg = next((a[5:] for a in sys.argv if a.startswith("--bg=")), "#FFFFFF")  # 地の色（透けを見るとき濃い色にする）
    pick = next((int(a[9:]) for a in sys.argv if a.startswith("--weapon=")), 1)  # --selected のとき選ぶ武器（1〜5）
    if "--no-shapes" in sys.argv:  # 起こした形を貼らない（コードで描く文字などだけを見る）
        from render import hud_shapes
        hud_shapes.DISABLED = True
    rl.set_config_flags(rl.FLAG_WINDOW_HIDDEN)
    rl.init_window(config.WINDOW_WIDTH, config.WINDOW_HEIGHT, "capture")
    ui.load_fonts(fight_hud.ALL_TEXT + ougi_fx.TEXTS + stage_fx.TEXTS)
    p, c = fake_fighter(0, "YOU", False), fake_fighter(1, "CPU", True)
    p.ch.combat.weapon = config.WEAPONS[pick - 1] if selected else "none"
    level = next((float(a[8:]) for a in sys.argv if a.startswith("--level=")), None)  # HP・MP・SP を何 % にするか
    if level is not None:
        for f in (p, c):
            f.hp = config.FIGHTER_HP * level / 100
            f.gauge = config.GAUGE_MAX * level / 100
        p.ch.combat.mp = 100.0 * level / 100
    match = NS(fighters=[p, c], wins={0: 0, 1: 0}, timer=58.5, round=1, message="", shown_hits=0, combo_age=99.0,
               phase="fight")
    cam = rl.Camera3D(rl.Vector3(0, 3, -6), rl.Vector3(0, 1, 4), rl.Vector3(0, 1, 0), 45.0, rl.CAMERA_PERSPECTIVE)
    view = fight_hud.FightHud([None, None], ["YAMANEKO", "SWAT"])
    hud.set_dance_button(False)
    w, h = rl.get_screen_width(), rl.get_screen_height()
    for _ in range(3):  # 1 フレーム目は文字の画像の準備が終わっていないことがあるので、数フレーム描く
        rl.begin_drawing()
        rl.clear_background(rl.Color(int(bg[1:3], 16), int(bg[3:5], 16), int(bg[5:7], 16), 255))
        ui.begin_smooth()
        view.draw(match, "NORMAL", cam, True, show_dance=False)
        hud.draw(p.ch.combat, False)
        ui.end_smooth()
        ui.begin_smooth()
        hud.text_button("select", "SELECT [Backspace]", w - 344, 128, 172, 26)
        hud.text_button("menu", "MENU [M]", w - 156, 128, 120, 26)
        ui.end_smooth()
        if _ == 2:
            img = rl.load_image_from_screen()
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            rl.export_image(img, out)
            rl.unload_image(img)
        rl.end_drawing()
    print("saved", out)
    view.unload()
    ui.unload_smooth()
    ui.unload_fonts()
    rl.close_window()


if __name__ == "__main__":
    main()
