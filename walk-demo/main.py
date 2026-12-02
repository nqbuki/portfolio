"""3Dキャラクターを動かして戦うデモ。タイトル → キャラクター選び → ステージ選び → 対戦 / 試し打ち場。"""

import argparse
import os
import platform
import sys

import pyray as rl

import config
from input.hand import TEXTS as HAND_TEXTS, HandInput
from input.head import TEXTS as HEAD_TEXTS, HeadInput
from input.imu_udp import HEAD_PORT, LEFT_HAND_PORT, PORT as IMU_PORT
from input.keyboard import KeyboardInput
from render import fight_hud, hud, magic_circle, motion_guide, ougi_fx, stage_fx, ui_kit, warehouse
from render.audio import Audio
from render import stage as stage_view
from render.lighting import Lighting
from render.menu import MENU_TEXT as menu_text_list, Menu, draw_loading
from session import Session


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=0, help="このフレーム数で自動終了（動作確認用）")
    p.add_argument("--screenshot", default="", help="終了直前に保存するスクリーンショットのファイル名")
    # 選ぶ画面を飛ばしてすぐ始める（動作確認用）
    p.add_argument("--mode", choices=["vs", "training"], help="vs：CPU と対戦 / training：試し打ち場")
    p.add_argument("--player", default=config.PLAYER_CHARACTER, help="自分のキャラクターの id（config.CHARACTERS）")
    p.add_argument("--cpu", default=config.CPU_CHARACTER, help="相手のキャラクターの id")
    p.add_argument("--stage", default="dojo", help="dojo / shrine / rooftop")
    p.add_argument("--quality", choices=["low", "high"], default=config.QUALITY,
                   help="画質（low：ラズパイなど用に軽く。既定はラズパイなら low）")
    p.add_argument("--head", action="store_true",
                   help="頭につけたセンサー（ESP32 + 9軸センサー）で、向いた方へ視点を回す")
    p.add_argument("--hand", action="store_true",
                   help="両手首につけたセンサーで、攻撃と同じ形に手を動かすとその攻撃が出る")
    p.add_argument("--head-port", type=int, default=HEAD_PORT, help="頭のセンサーの UDP ポート（esp32/head は 5006）")
    p.add_argument("--hand-port", type=int, default=IMU_PORT, help="右手のセンサーの UDP ポート（esp32/device は 5005）")
    p.add_argument("--left-hand-port", type=int, default=LEFT_HAND_PORT,
                   help="左手のセンサーの UDP ポート（esp32/device は 5007）")
    args = p.parse_args()
    used = ([args.head_port] if args.head else []) + ([args.hand_port, args.left_hand_port] if args.hand else [])
    if len(used) != len(set(used)):
        p.error("センサーごとに違うポートにする（--head-port / --hand-port / --left-hand-port）")
    return args


def main():
    args = parse_args()
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    if sys.platform.startswith("linux") and platform.machine().lower() in ("aarch64", "arm64", "armv7l"):
        # ラズパイの GPU（OpenGL 3.1）を OpenGL 3.3 として動かす（シェーダーが GLSL 3.30）。
        # 付けたり付けなかったりすると Mesa のシェーダーのキャッシュが食い違って落ちるので、いつも付ける
        os.environ.setdefault("MESA_GL_VERSION_OVERRIDE", "3.3")
        os.environ.setdefault("MESA_GLSL_VERSION_OVERRIDE", "330")
    quality = config.apply_quality(args.quality)
    ui_kit.SS = quality["ui_supersample"]
    rl.set_config_flags((rl.FLAG_MSAA_4X_HINT if quality["msaa"] else 0) | rl.FLAG_VSYNC_HINT)
    rl.init_window(config.WINDOW_WIDTH, config.WINDOW_HEIGHT, config.WINDOW_TITLE)
    rl.set_target_fps(config.TARGET_FPS)
    rl.set_exit_key(rl.KEY_NULL)  # Esc は「戻る」に使う（タイトルで Esc を押すと終了）
    # 描画のまとめ（バッチ）の頂点バッファを何本も用意して、送り出すたびに次のバッファを使う。
    # raylib の既定は 1 本で、画面表示のように何度も送り出すと、ラズパイの GPU では毎回 GPU が終わるのを待つ（とても重い）
    batch = rl.ffi.new("rlRenderBatch *", rl.rl_load_render_batch(128, 1024))
    rl.rl_set_render_batch_active(batch)

    ui_kit.load_fonts(fight_hud.ALL_TEXT + menu_text_list + ougi_fx.TEXTS + stage_fx.TEXTS + list(HEAD_TEXTS.values())
                      + list(HAND_TEXTS.values()) + motion_guide.TEXTS)
    lighting = Lighting()
    audio = Audio()
    controls = KeyboardInput(hud.button_at)
    if args.head:
        controls = HeadInput(controls, args.head_port)
    if args.hand:
        controls = HandInput(controls, {"right": args.hand_port, "left": args.left_hand_port})
    sensors = args.head or args.hand
    menu = Menu(lighting)
    session = None

    def start(mode, player, cpu, stage, level):
        menu.player_char = player
        draw_loading()
        s = Session(mode, player, cpu, "training" if mode == "training" else stage, lighting, audio, level,
                    menu.take_assets([player, cpu]))
        if args.hand:
            s.show_guide = False  # 操作ガイドの場所に手のセンサーの案内を出す（G で操作ガイドに切り替え）
        return s

    if args.mode:
        session = start(args.mode, args.player, args.cpu if args.mode == "vs" else config.TRAINING_SANDBAG,
                        args.stage, menu.cpu_level)

    frame = 0
    while not rl.window_should_close():
        dt = min(rl.get_frame_time(), config.MAX_FRAME_DT)
        if args.hand:  # 次に出す攻撃を、手のセンサーに教える
            controls.bind(session.character.combat if session is not None else None)
        if session is not None:
            result = "menu" if rl.is_key_pressed(rl.KEY_ESCAPE) else session.update(dt, controls)
            if result:  # タイトルへ / キャラクター選びへ戻る
                mode = session.mode
                session.unload()
                session = None
                audio.update(dt, (0.0, 0.0), [], False)
                if result == "select":
                    menu.back_to_select(mode)
                else:
                    menu.reset()
        else:
            action = menu.update(dt)
            if action == "quit":
                break
            if action:
                _, mode, player, cpu, stage, level = action
                session = start(mode, player, cpu, stage, level)

        # 戦っていないとき（タイトル・選ぶ画面・試合の結果）だけ BGM を鳴らす
        audio.update_menu_bgm(dt, session is None or (session.mode == "vs" and session.match.phase == "end"
                                                      and session.dancer() is None))

        rl.begin_drawing()
        if session is not None:
            session.draw()
        else:
            menu.draw()
        status = controls.status() if sensors and session is not None else None
        if status:
            ui_kit.text(status, rl.get_screen_width() / 2, 200, 30, (255, 230, 120, 255), align="center",
                        outline=((0, 0, 0, 255), 3))
        guide = controls.guide() if args.hand and session is not None and not session.show_guide else None
        if guide:
            motion_guide.draw(guide)
        rl.end_drawing()

        frame += 1
        if args.frames and frame >= args.frames:
            if args.screenshot:
                rl.take_screenshot(args.screenshot)
            break

    if session is not None:
        session.unload()
    if sensors:
        controls.close()
    menu.unload()
    lighting.unload()
    audio.unload()
    ui_kit.unload_fonts()
    ui_kit.unload_smooth()
    magic_circle.unload()
    stage_view.unload_static()
    warehouse.unload()
    rl.rl_set_render_batch_active(rl.ffi.NULL)  # raylib の既定のバッチに戻してから片付ける
    rl.rl_unload_render_batch(batch[0])
    rl.close_window()


if __name__ == "__main__":
    main()
