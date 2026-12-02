"""手首につけたセンサーの動きが、攻撃のモーションと同じ形かを見分ける。pyray は使わない。

腕の向きを「体から見た 左右の角度 az（右が +）・上下の角度 el（上が +）」で表す
（腕を前にまっすぐ伸ばすと (0, 0)、下ろすと el = -90）。校正は game.arm_pose.ArmCalibration と同じ
（腕を下ろして静止 → 腕を前に上げる）。体から見た加速度（重力を除いたもの）も使う。

モーションの形（MOTIONS の shape）：
  thrust  前へ突く（加速度が前向きに大きい）
  swing   剣の振り：アニメーションの右手の通り道（SWING_PATHS）と同じ向きに、同じくらい大きく振る
  flick   前に向けて止めてから、手首を上へはねる（銃の反動）
  circle  空中に円をかく（魔法陣）
  any     大きく振る（蹴りなど、手の形が決まっていないもの）
"""

import math
from collections import deque

import config
from game.arm_pose import ArmCalibration, DOWN, UP
from game.retarget import q_rotate

# 攻撃 -> (名前, 説明, 形)。説明の「右」「左」は右手のとき（左手なら入れ替える）
MOTIONS = {
    "punch_jab": ("ジャブ", "前へ突く", "thrust"),
    "punch_cross": ("ストレート", "前へ突く", "thrust"),
    "sword_attack": ("袈裟斬り", "右上から左下へ斜めに振る", "swing"),
    "sword_slash": ("横振り", "左から右へ振る", "swing"),
    "sword_great": ("振り下ろし", "右上の頭の上から振り下ろす", "swing"),
    "sword_leap": ("跳び斬り", "真上から真下へ振り下ろす", "swing"),
    "pistol_shoot": ("撃つ", "前に向けて、手首を上へはねる", "flick"),
    "spell_shoot": ("魔法", "空中に円をかく", "circle"),
}
KICK_MOTION = ("キック", "手を大きく振る", "any")
# 剣の振りの右手の通り道 [(az, el), ...]（アニメーションの肩 → 手の向きから。振り始め → 振り終わり）
SWING_PATHS = {
    "sword_attack": [(90, 20), (40, 3), (-10, -17), (-60, -35)],
    "sword_slash": [(-45, 5), (0, -6), (50, -25), (100, -45)],
    "sword_great": [(45, 60), (22, 18), (0, -25), (-25, -60)],
    "sword_leap": [(0, 75), (-3, 20), (-5, -65)],
}

HISTORY_TIME = 2.0  # 覚えておく時間 [s]
TRAIL_TIME = 1.2  # 画面に出す軌跡の長さ [s]
COOLDOWN = 0.35  # 1回出たあと、次を見ない時間 [s]

THRUST_G = 1.5  # 前向きの加速度がこれを超えたら突き [g]
THRUST_RATIO = 0.7  # 加速度のうち前向きがこれ以上の割合
SWING_WINDOW = 0.8  # 振りを探す時間 [s]
SWING_SCALE = 0.75  # 剣：通り道の長さのこれ以上の割合を、同じ向きに動かす
SWING_SPREAD = 0.5  # 剣：向きのずれ（横へのずれ ÷ 進んだ長さ）がこれ以下
SWING_DPS = 150.0  # 振りの最後に、まだこれ以上の速さで回っている
AIM_DEG = 30.0  # 銃：前からこの角度以内を「前に向けている」とする
AIM_TIME = 0.2  # 銃：前に向けている時間
FLICK_DEG = 20.0  # 銃：これ以上上へはねる
FLICK_TIME = 0.25
CIRCLE_TIME = 2.0  # 円：この時間の中で
CIRCLE_TURN_DEG = 330.0  # 円：軌跡がこれ以上まわる
CIRCLE_SIZE_DEG = 40.0  # 円：これ以上の大きさ（直径）
ANY_G = 2.0  # 大きく振る：加速度
ANY_DPS = 500.0  # 大きく振る：角速度


def motion_info(action, side="right"):
    name, text, shape = MOTIONS.get(action, KICK_MOTION)
    if side == "left":
        text = text.replace("右", "\0").replace("左", "右").replace("\0", "左")
    return name, text, shape


def swing_path(action, side="right"):
    """剣の振りの通り道（左手なら左右を入れ替える）。剣の振りでなければ None"""
    path = SWING_PATHS.get(action)
    if path is None:
        return None
    sign = 1.0 if side == "right" else -1.0
    return [(az * sign, el) for az, el in path]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Sample:
    __slots__ = ("t", "az", "el", "af", "al", "au", "w")

    def __init__(self, t, az, el, af, al, au, w):
        self.t, self.az, self.el, self.af, self.al, self.au, self.w = t, az, el, af, al, au, w


class MotionRecognizer:
    def __init__(self, side="right"):
        self.side = side
        self.cal = ArmCalibration()
        self.history = deque()
        self.expected = None  # 今見分けるモーションの形（ゲームの側が毎フレーム入れる。出せないときは None）
        self.path = None  # 剣の振りの通り道（swing_path）
        self.pending = 0  # まだ受け取られていない回数
        self.last_hit = -99.0
        self.hit_time = None  # 最後に合ったときの時刻（画面の「OK」用）

    # ------------------------------------------------------------ 入力
    def body_sample(self, acc, gyro_dps, t, q):
        """センサーの値を、体から見た腕の向きと加速度に直す"""
        fwd = self.cal.forward
        left = _cross(UP, fwd)
        arm = q_rotate(self.cal.delta_world(q), DOWN)
        az = math.degrees(math.atan2(-_dot(arm, left), _dot(arm, fwd)))
        el = math.degrees(math.asin(max(-1.0, min(1.0, arm[2]))))
        a = q_rotate(q, acc)
        lin = (a[0], a[1], a[2] - 1.0)  # 重力を除く
        w = math.sqrt(sum(g * g for g in gyro_dps))
        return Sample(t, az, el, _dot(lin, fwd), _dot(lin, left), lin[2], w)

    def feed(self, acc, gyro_dps, t, q):
        """1サンプルを入れる（校正が済んでいなければ何もしない）。合ったら True"""
        if not self.cal.ready:
            return False
        self.add(self.body_sample(acc, gyro_dps, t, q))
        if self.expected is None or t - self.last_hit < COOLDOWN:
            return False
        if DETECTORS[self.expected](self, list(self.history)):
            self.pending += 1
            self.last_hit = self.hit_time = t
            self.history.clear()
            return True
        return False

    def add(self, s):
        self.history.append(s)
        while self.history and s.t - self.history[0].t > HISTORY_TIME:
            self.history.popleft()

    def take(self):
        if self.pending:
            self.pending -= 1
            return True
        return False

    def trail(self):
        """画面に出す最近の腕の向き [(az, el), ...]（古い順）"""
        if not self.history:
            return []
        now = self.history[-1].t
        return [(s.az, s.el) for s in self.history if now - s.t <= TRAIL_TIME]

    def forward_peak(self, seconds=0.3):
        """最近の前向きの加速度の最大 [g]（突きのメーター用）"""
        if not self.history:
            return 0.0
        now = self.history[-1].t
        return max((s.af for s in self.history if now - s.t <= seconds), default=0.0)

    # ------------------------------------------------------------ 形ごとの見分け方
    def _thrust(self, h):
        s = h[-1]
        total = math.sqrt(s.af * s.af + s.al * s.al + s.au * s.au)
        return s.af > THRUST_G and s.af >= THRUST_RATIO * total and -50.0 <= s.el <= 50.0

    def _window(self, h, seconds):
        now = h[-1].t
        return [s for s in h if now - s.t <= seconds]

    def _swing(self, h):
        """通り道の始まり → 終わりと同じ向きに、同じくらい大きく、速く振ったか"""
        if not self.path:
            return False
        win = [s for s in self._window(h, SWING_WINDOW) if s.el > -80.0]  # 腕を真下に下ろすと左右の角度が決まらない
        if len(win) < 3 or win[-1].w < SWING_DPS:
            return False
        (x0, y0), (x1, y1) = self.path[0], self.path[-1]
        length = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        now = win[-1]
        for s in win[:-1]:
            dx, dy = now.az - s.az, now.el - s.el
            along = dx * ux + dy * uy
            if along >= SWING_SCALE * length and abs(dx * uy - dy * ux) <= SWING_SPREAD * along:
                return True
        return False

    def _flick(self, h):
        now = h[-1].t
        recent = [s for s in h if now - s.t <= FLICK_TIME]
        before = [s for s in h if FLICK_TIME < now - s.t <= FLICK_TIME + AIM_TIME]
        if not before or not recent:
            return False
        aimed = all(abs(s.az) <= AIM_DEG and abs(s.el) <= AIM_DEG for s in before)
        low = min(s.el for s in recent)
        return aimed and recent[-1].el - low >= FLICK_DEG

    def _circle(self, h):
        pts = [(s.az, s.el) for s in h if h[-1].t - s.t <= CIRCLE_TIME and s.el > -60.0]
        if len(pts) < 10:
            return False
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(xs) - min(xs) < CIRCLE_SIZE_DEG or max(ys) - min(ys) < CIRCLE_SIZE_DEG:
            return False
        turned, prev, last = 0.0, None, pts[0]
        for p in pts[1:]:
            dx, dy = p[0] - last[0], p[1] - last[1]
            if math.hypot(dx, dy) < 3.0:  # 細かいゆれは数えない
                continue
            heading = math.atan2(dy, dx)
            if prev is not None:
                turned += (heading - prev + math.pi) % (2 * math.pi) - math.pi
            prev, last = heading, p
        return abs(math.degrees(turned)) >= CIRCLE_TURN_DEG

    def _any(self, h):
        s = h[-1]
        return s.w > ANY_DPS or math.sqrt(s.af * s.af + s.al * s.al + (s.au + 1.0) ** 2) > ANY_G


DETECTORS = {"thrust": MotionRecognizer._thrust, "swing": MotionRecognizer._swing, "flick": MotionRecognizer._flick,
             "circle": MotionRecognizer._circle, "any": MotionRecognizer._any}


def expected_action(combat, combo_time):
    """次に攻撃すると出るアクション（武器と連続攻撃の何段目かで決まる）と、連続攻撃の (何段目, 全部で何段)"""
    w = combat.pending_weapon or combat.weapon
    seq = config.COMBOS.get(w)
    if seq:
        nxt = 0
        in_combo = combat.last_punch in seq and (
            combat.action in seq or (combat.action is None and combat.since_action <= combo_time))
        if in_combo:
            nxt = (seq.index(combat.last_punch) + 1) % len(seq)
        return seq[nxt], (nxt, len(seq))
    return ("pistol_shoot" if w == "pistol" else "spell_shoot"), None
