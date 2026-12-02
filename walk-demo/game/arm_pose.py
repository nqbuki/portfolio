"""手首につけたセンサーの向きで、キャラクターの腕を動かす。pyray は使わない。

センサーの向き q（センサーの座標 → 世界の座標。世界は Z が上）から、
「腕を下ろした姿勢（校正したとき）からどれだけ回ったか」を求め、それをモデル空間の回転に直して
肩を中心に腕全体（上腕から先）を回す。

校正は2段階：
  1. 腕を下ろして静止 → rest：このときの向きを基準にする（モデルの待機の腕と同じ姿勢とみなす）
  2. 腕を前にまっすぐ上げる → forward：腕の向きから、世界の座標のどちらが体の「前」かを決める
2回目以降は 1 だけで直せる（センサーの付け方が同じなら「前」の向きは変わらない）。
"""

import math

from game.pose_synth import rotate_subtree
from game.retarget import q_conj, q_mul, q_rotate

UP = (0.0, 0.0, 1.0)
DOWN = (0.0, 0.0, -1.0)
MIN_FORWARD_LIFT = 0.5  # 前に上げたとき、腕が水平に対してこれ以上（sin で）向いていないと「前」が決まらない


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _norm(v):
    n = math.sqrt(_dot(v, v))
    return tuple(c / n for c in v) if n > 1e-9 else None


class ArmCalibration:
    def __init__(self):
        self.rest_q = None  # 腕を下ろしたときのセンサーの向き
        self.forward = None  # 体の前（世界の座標・水平）

    @property
    def ready(self):
        return self.rest_q is not None and self.forward is not None

    def set_rest(self, q):
        self.rest_q = q

    def set_forward(self, q):
        """腕を前に上げた姿勢で呼ぶ。前が決まれば True"""
        if self.rest_q is None:
            return False
        arm = q_rotate(self.delta_world(q), DOWN)  # 腕（下ろしたときは真下）が今向いている方向
        horizontal = (arm[0], arm[1], 0.0)
        if math.sqrt(_dot(horizontal, horizontal)) < MIN_FORWARD_LIFT:
            return False
        self.forward = _norm(horizontal)
        return True

    def delta_world(self, q):
        """腕を下ろした姿勢からの回転（世界の座標）"""
        return q_mul(q, q_conj(self.rest_q))

    def delta_model(self, q, axes, mirror=False):
        """腕を下ろした姿勢からの回転を、モデル空間の (軸, 角度[rad]) で返す。
        axes：model_axes() の前・右・上。mirror=True：鏡のように左右を入れ替える"""
        dx, dy, dz, dw = self.delta_world(q)
        s = math.sqrt(dx * dx + dy * dy + dz * dz)
        if s < 1e-9:
            return None, 0.0
        angle = 2.0 * math.atan2(s, dw)
        axis = (dx / s, dy / s, dz / s)
        # 世界の (前, 左, 上) とモデルの (前, 左, 上) を対応させる（どちらも右手系なので回転の軸もそのまま移せる）
        fwd_w = self.forward
        left_w = _cross(UP, fwd_w)
        f, l, u = _dot(axis, fwd_w), _dot(axis, left_w), _dot(axis, UP)
        left_m = tuple(-c for c in axes["right"])
        if mirror:  # 左右の反転：回転の軸は (前, 上) の成分の向きが逆になる
            f, u = -f, -u
        axis_m = tuple(f * axes["fwd"][i] + l * left_m[i] + u * axes["up"][i] for i in range(3))
        return axis_m, angle


def apply_arm(pose, arm_bones, shoulder, axis, angle):
    """pose（モデル空間の [(t, q, s), ...]）の腕（arm_bones：上腕から先の骨）を、肩の関節を中心に回す"""
    if axis is not None:
        rotate_subtree(pose, arm_bones, shoulder, axis, angle)
