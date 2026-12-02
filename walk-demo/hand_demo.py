"""手首につけた MPU6050（ESP32 から Wi-Fi で届く）の向きで、キャラクターの腕を動かすデモ。

  uv run python hand_demo.py                     # 右手にセンサー、マネキン
  uv run python hand_demo.py --player vroid_shino --mirror
  uv run python hand_demo.py --fake              # センサー無しで、決まった動きで試す

校正：腕を下ろして静止 → Space、腕を前にまっすぐ上げる → Space。
Space（動かしている途中）：腕を下ろして静止した姿勢で押すと、向きのずれ（ドリフト）を直す
C：校正をやり直す　M：鏡のように左右を入れ替える　Q / E：カメラを回す　Esc：終了
"""

import argparse
import math
import os
import platform
import sys

import pyray as rl

import config
from game.arm_pose import ArmCalibration, apply_arm
from game.pose_synth import children_table, model_axes, subtree
from game.retarget import IDENTITY, q_axis_angle, q_mul
from game.rigs import bone_name
from input.imu_udp import PORT, ImuReceiver
from render import ui_kit
from render.character import CharacterRenderer, _tqs, load_character
from render.lighting import Lighting

TEXTS = {
    "wait": "ESP32 からの受信を待っています（UDP {port}）",
    "rest": "腕を下ろして静止し、Space を押す",
    "forward": "腕を前にまっすぐ上げて、Space を押す",
    "run": "Space：腕を下ろして静止した姿勢で押すと、向きのずれを直す",
    "moving": "動いています。静止してからもう一度",
    "low": "腕をもっと前に上げてからもう一度",
    "keys": "C：校正をやり直す　M：鏡（左右反転）　Q / E：カメラを回す　Esc：終了",
    "lost": "受信が途切れています",
    "fake": "テスト用の動き（--fake）",
}


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--player", default="mannequin", help="キャラクターの id（config.CHARACTERS）")
    p.add_argument("--side", choices=["right", "left"], default="right", help="センサーをつけた手")
    p.add_argument("--mirror", action="store_true", help="鏡のように反対の腕を動かす")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--fake", action="store_true", help="センサー無しで、決まった動きで試す")
    p.add_argument("--camera", type=float, default=20.0, help="カメラの向き [度]（0：正面、90：キャラクターの左から）")
    p.add_argument("--frames", type=int, default=0, help="このフレーム数で自動終了（動作確認用）")
    p.add_argument("--screenshot", default="", help="終了直前に保存するスクリーンショットのファイル名")
    return p.parse_args()


class FakeImu:
    """センサー無しで試すための動き：前に上げる → 横に上げる → ひねる をくり返す（体の前は世界の +X）"""
    rate = 100.0

    def __init__(self):
        self.t = 0.0

    def connected(self):
        return True

    def update(self, dt):
        self.t += dt

    def orientation(self):
        phase = self.t % 9.0
        k = math.sin(math.pi * (phase % 3.0) / 3.0)  # 0 -> 1 -> 0
        if phase < 3.0:  # 前へ上げる（左の軸まわりに -）
            return q_axis_angle((0.0, 1.0, 0.0), -math.radians(150) * k)
        if phase < 6.0:  # 右へ上げる（前の軸まわりに -）
            return q_axis_angle((1.0, 0.0, 0.0), -math.radians(90) * k)
        lift = q_axis_angle((0.0, 1.0, 0.0), -math.radians(90))
        return q_mul(q_axis_angle((1.0, 0.0, 0.0), math.radians(80) * math.sin(2 * math.pi * phase / 1.5)), lift)

    def reset_rest(self):
        return IDENTITY

    def close(self):
        pass


class ArmView:
    """待機のアニメーションの上に、腕の向きだけを差し替えて描く"""

    def __init__(self, asset, lighting, side):
        self.asset = asset
        self.view = CharacterRenderer(asset, lighting)
        skel = asset.model.skeleton
        n = skel.boneCount
        self._buf, self._pose, self._keep = CharacterRenderer._pose_buffer(n)
        kids = children_table([skel.bones[i].parent for i in range(n)])
        self.shoulder = asset.bone_names.index(bone_name(asset.rig, f"{side}_upper_arm"))
        self.arm_bones = subtree(kids, self.shoulder)
        self.idle = asset.roles.get("idle")
        self.frame = 0

    def pose(self, axis, angle):
        a = self.asset
        if self.idle is not None:
            rl.update_model_animation(a.model, a.anims[self.idle], self.frame % a.clip_length(self.idle))
            self.frame += 1
        self.view.shape_hands("relaxed")
        if axis is None:
            return
        n = a.model.skeleton.boneCount
        rl.ffi.memmove(self._pose, a.model.currentPose, rl.ffi.sizeof("Transform") * n)
        pose = {b: _tqs(self._pose[b]) for b in self.arm_bones}
        apply_arm(pose, self.arm_bones, self.shoulder, axis, angle)
        for b, (t, q, _) in pose.items():
            tr = self._pose[b]
            tr.translation.x, tr.translation.y, tr.translation.z = t
            tr.rotation.x, tr.rotation.y, tr.rotation.z, tr.rotation.w = q
        rl.update_model_animation(a.model, self._buf[0], 0)

    def draw(self):
        self.view.draw(0.0, 0.0, 0.0, 0.0)


def main():
    args = parse_args()
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    if sys.platform.startswith("linux") and platform.machine().lower() in ("aarch64", "arm64", "armv7l"):
        os.environ.setdefault("MESA_GL_VERSION_OVERRIDE", "3.3")  # main.py と同じ（ラズパイの GPU）
        os.environ.setdefault("MESA_GLSL_VERSION_OVERRIDE", "330")

    imu = FakeImu() if args.fake else ImuReceiver(args.port)
    cal = ArmCalibration()
    if args.fake:
        cal.set_rest(IDENTITY)
        cal.set_forward(q_axis_angle((0.0, 1.0, 0.0), -math.radians(90)))

    rl.set_config_flags(rl.FLAG_MSAA_4X_HINT | rl.FLAG_VSYNC_HINT)
    rl.init_window(config.WINDOW_WIDTH, config.WINDOW_HEIGHT, "Hand Demo")
    rl.set_target_fps(config.TARGET_FPS)
    ui_kit.load_fonts(list(TEXTS.values()) + ["0123456789 Hz 受信 右手 左手 鏡"])
    lighting = Lighting()
    lighting.use_stage("dojo")
    asset = load_character(args.player, extras=False)
    if asset is None:
        sys.exit(f"{args.player} のモデルが見つからない")
    lighting.apply_to_model(asset.model, asset.toon)
    mirror = args.mirror
    side = {"right": "left", "left": "right"}[args.side] if mirror else args.side
    view = ArmView(asset, lighting, side)

    cam_angle = args.camera
    message, message_time = "", 0.0
    frame = 0
    while not rl.window_should_close():
        dt = rl.get_frame_time()
        if args.fake:
            imu.update(1.0 / config.TARGET_FPS)  # フレーム数で決まる動きにする（動作確認の画像がいつも同じになる）

        # ---- 入力
        if rl.is_key_pressed(rl.KEY_SPACE) and imu.connected():
            if cal.rest_q is None or cal.ready:  # 腕を下ろした姿勢
                q = imu.reset_rest()
                if q is None:
                    message, message_time = TEXTS["moving"], 2.0
                else:
                    cal.set_rest(q)
            elif not cal.set_forward(imu.orientation()):
                message, message_time = TEXTS["low"], 2.0
        if rl.is_key_pressed(rl.KEY_C) and not args.fake:
            cal = ArmCalibration()
        if rl.is_key_pressed(rl.KEY_M):
            mirror = not mirror
            side = {"right": "left", "left": "right"}[args.side] if mirror else args.side
            view = ArmView(asset, lighting, side)
        if rl.is_key_down(rl.KEY_Q):
            cam_angle -= 90 * dt
        if rl.is_key_down(rl.KEY_E):
            cam_angle += 90 * dt
        message_time -= dt

        # ---- 姿勢
        axis, angle = None, 0.0
        if cal.ready and imu.connected():
            axis, angle = cal.delta_model(imu.orientation(), model_axes(asset.yaw_offset), mirror)
        view.pose(axis, angle)

        # ---- 描画
        a = math.radians(cam_angle)
        cam = rl.Camera3D(rl.Vector3(math.sin(a) * 3.2, 1.4, math.cos(a) * 3.2), rl.Vector3(0, 1.0, 0),
                          rl.Vector3(0, 1, 0), 40, rl.CAMERA_PERSPECTIVE)
        lighting.update(cam)
        rl.begin_drawing()
        rl.clear_background(rl.Color(40, 44, 52, 255))
        rl.begin_mode_3d(cam)
        rl.draw_grid(10, 0.5)
        lighting.begin()
        view.draw()
        lighting.end()
        rl.end_mode_3d()

        if not imu.connected():
            status = TEXTS["wait"].format(port=args.port) if getattr(imu, "count", 1) == 0 else TEXTS["lost"]
        elif cal.rest_q is None:
            status = TEXTS["rest"]
        elif not cal.ready:
            status = TEXTS["forward"]
        else:
            status = TEXTS["fake"] if args.fake else TEXTS["run"]
        ui_kit.text(status, 24, 20, 30, (255, 255, 255, 255))
        if message_time > 0:
            ui_kit.text(message, 24, 60, 28, (255, 190, 90, 255))
        info = f"受信 {imu.rate:.0f} Hz　{'左手' if args.side == 'left' else '右手'}{'　鏡' if mirror else ''}"
        ui_kit.text(info, 24, rl.get_screen_height() - 76, 22, (190, 200, 210, 255))
        ui_kit.text(TEXTS["keys"], 24, rl.get_screen_height() - 44, 22, (190, 200, 210, 255))
        rl.end_drawing()

        frame += 1
        if args.frames and frame >= args.frames:
            if args.screenshot:
                rl.take_screenshot(args.screenshot)
            break

    imu.close()
    asset.unload()
    lighting.unload()
    ui_kit.unload_fonts()
    rl.close_window()


if __name__ == "__main__":
    main()
