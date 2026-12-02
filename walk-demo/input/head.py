"""頭につけたセンサー（9軸センサーまたは MPU6050。ESP32 から Wi-Fi で届く）で視点を回す入力。キーボードの入力に足して使う。

- 左右を向く：視点がその方向へ回り続ける（大きく向くほど速い。正面に戻すと止まる）。
  キャラクターは止まっていても視点の向きへ体を向け、進むのはいつもその向き（前）だけ
  （足の操作は足踏みで「進む」だけを決める予定なので、W 以外の移動キーは使わない）
- Y：正面を向いて静止した姿勢で押すと、そこを正面にする（向きのずれも消える。
  9軸センサー（esp32/head）なら地磁気で方位を直し続けるので、ずれはほとんど出ない）
"""

import pyray as rl

from game.head_pose import HeadCalibration, head_turn
from input.base import InputSource
from input.imu_udp import HEAD_PORT, ImuReceiver
from input.keyboard import any_pressed

TEXTS = {
    "wait": "頭のセンサー：受信を待っています",
    "rest": "頭のセンサー：正面を向いて静止し、Y を押す",
    "moving": "頭のセンサー：動いています。静止してからもう一度",
    "lost": "頭のセンサー：受信が途切れています",
}


class HeadInput(InputSource):
    def __init__(self, keyboard, port=HEAD_PORT):
        self.keyboard = keyboard
        self.imu = ImuReceiver(port)
        self.cal = HeadCalibration()
        self.message, self.message_time = None, 0.0

    @property
    def keys(self):
        return self.keyboard.keys

    def poll(self):
        s = self.keyboard.poll()
        if any_pressed(self.keys["head_center"]) and self.imu.connected():
            q = self.imu.reset_rest()
            if q is None:
                self.message, self.message_time = TEXTS["moving"], 2.0
            else:
                self.cal.set_rest(q)
        self.message_time -= rl.get_frame_time()
        # 進む方向は頭で決める：足の操作（足踏み。今は W で代わり）は「前へ」だけ
        s.move_x, s.move_z = 0.0, max(0.0, s.move_z)
        s.face_camera = True
        if self.cal.ready and self.imu.connected():
            s.camera_turn = head_turn(self.cal.yaw(self.imu.orientation()))
        return s

    def status(self):
        """画面に出す案内（無ければ None）"""
        if self.message_time > 0:
            return self.message
        if not self.imu.connected():
            return TEXTS["wait"] if self.imu.count == 0 else TEXTS["lost"]
        if not self.cal.ready:
            return TEXTS["rest"]
        return None

    def close(self):
        self.imu.close()
