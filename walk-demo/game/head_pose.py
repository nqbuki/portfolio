"""頭につけたセンサーの向きから、顔の左右の向き（ヨー）を求め、視点を回す速さを決める。pyray は使わない。

センサーの向き q は「センサーの座標 → 世界の座標」（世界は Z が上。input.imu_udp）。
正面を向いて静止したときの向きを基準にし、そこから「真上の軸まわりにどれだけ回ったか」をヨーとする。
真上の軸は重力でわかるので、センサーをどう付けても校正は正面を向くだけでよい。
"""

import math

from game.retarget import q_conj, q_mul

TURN_DEADZONE_DEG = 8.0  # これより小さく横を向いても視点は回らない（正面のゆらぎ・ドリフトを無視する）
TURN_FULL_DEG = 30.0  # これ以上横を向くと、視点がいちばん速く回る


class HeadCalibration:
    def __init__(self):
        self.rest_q = None  # 正面を向いたときのセンサーの向き

    @property
    def ready(self):
        return self.rest_q is not None

    def set_rest(self, q):
        self.rest_q = q

    def yaw(self, q):
        """正面から左右にどれだけ向いたか [度]。左を向くと +"""
        x, y, z, w = q_mul(q, q_conj(self.rest_q))  # 正面を向いた姿勢からの回転（世界の座標）
        # 回転のうち、真上の軸まわりの成分（ひねり）だけを取り出す。うなずき・首をかしげる動きは入らない
        deg = math.degrees(2.0 * math.atan2(z, w))
        return (deg + 180.0) % 360.0 - 180.0


def head_turn(yaw_deg):
    """視点を回す量 -1〜1（左が +）"""
    over = abs(yaw_deg) - TURN_DEADZONE_DEG
    return 0.0 if over <= 0 else math.copysign(min(1.0, over / (TURN_FULL_DEG - TURN_DEADZONE_DEG)), yaw_deg)
