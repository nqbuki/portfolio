"""両手首につけたセンサー（ESP32 から Wi-Fi で届く）で攻撃する入力。キーボードの入力に足して使う。

次に出る攻撃（武器と連続攻撃の何段目か）と同じ形に、その攻撃で使う手を動かすと、その攻撃が出る（game.motion）。
使う手はアニメーションと同じ（ACTION_HAND。ジャブ・魔法は左手、それ以外は右手、キックはどちらでも）。
片方のセンサーしか届いていなければ、届いている方の手で全部の攻撃を出す。
武器はいつもどおり 1〜5 キー・画面下のボタンで選ぶ。
校正：両腕を下ろして静止 → U、両腕を前にまっすぐ上げる → U。そのあと U は向きのずれの直し（両腕を下ろして静止）。
"""

import pyray as rl

import config
from game.motion import MotionRecognizer, expected_action, motion_info, swing_path
from input.base import InputSource
from input.imu_udp import LEFT_HAND_PORT, PORT, ImuReceiver
from input.keyboard import any_pressed

HAND_COMBO_TIME = 1.2  # 手の動きは時間がかかるので、連続攻撃にする時間を長くする [s]
HOLD_TIME = 1.0  # 前の攻撃の途中で合ったときに、攻撃を出せるようになるまで待つ時間 [s]
# 攻撃で使う手（アニメーションの手の動きから。書いていないものは右手）。"both"：どちらの手でもよい
ACTION_HAND = {"punch_jab": "left", "spell_shoot": "left",
               **{a: "both" for a in config.COMBOS["kick"]}}
SIDE_NAMES = {"right": "右手", "left": "左手"}

TEXTS = {
    "wait": "手のセンサー：受信を待っています",
    "lost": "手のセンサー：受信が途切れています",
    "rest": "手のセンサー：両腕を下ろして静止し、U を押す",
    "forward": "手のセンサー：両腕を前にまっすぐ上げて、U を押す",
    "moving": "手のセンサー：動いています。静止してからもう一度",
    "low": "手のセンサー：腕をもっと前に上げてからもう一度",
    "hands": "右手左手で",
}


class Hand:
    """片手分：受け取りとモーションの見分け"""

    def __init__(self, side, port):
        self.side = side
        self.imu = ImuReceiver(port)
        self.motion = MotionRecognizer(side)
        self.imu.on_sample = self.motion.feed

    def connected(self):
        return self.imu.connected()


class HandInput(InputSource):
    def __init__(self, inner, ports=None):
        """inner：元の入力（キーボード、または頭のセンサーを足したもの）。ports：{"right": 右手のポート, "left": 左手のポート}"""
        ports = ports or {"right": PORT, "left": LEFT_HAND_PORT}
        self.inner = inner
        self.hands = {side: Hand(side, port) for side, port in ports.items()}
        self.combat = None
        self.next_action, self.combo, self.steps = None, None, None
        self.active = []  # 次の攻撃を見分ける手（Hand のリスト）
        self.wait = None  # 今は攻撃を出せない理由（魔法の間隔・MP）。出せるときは None
        self.hold = 0.0  # 合ったあと、攻撃を出し続ける残り時間（前の攻撃が終わるのを待つ）
        self.message, self.message_time = None, 0.0

    @property
    def keys(self):
        return self.inner.keys

    def _ready_hands(self):
        return [h for h in self.hands.values() if h.connected() and h.motion.cal.ready]

    def bind(self, combat):
        """毎フレーム、自分のキャラクターの攻撃の状態を渡す（次に出す攻撃を決めるため）"""
        self.combat = combat
        self.active = []
        if combat is None:
            self.next_action = self.combo = self.steps = None
        else:
            combat.combo_time = HAND_COMBO_TIME
            self.next_action, self.combo = expected_action(combat, HAND_COMBO_TIME)
            weapon = combat.pending_weapon or combat.weapon
            self.steps = config.COMBOS.get(weapon) if self.combo else None
            self.wait = None
            if weapon == "spell" and combat.spell_cooldown > 0.0:
                self.wait = f"あと {combat.spell_cooldown:.1f} 秒"
            elif weapon == "spell" and combat.mp < config.SPELL_MP_COST:
                self.wait = "MP が足りない"
            ready = self._ready_hands()
            want = ACTION_HAND.get(self.next_action, "right")
            self.active = [h for h in ready if want in ("both", h.side)] or ready  # 片手だけなら、その手で
        for h in self.hands.values():
            on = h in self.active and not self.wait  # 魔法を撃てないあいだは見分けない（あとでまとめて出ないように）
            with h.imu.lock:
                h.motion.expected = motion_info(self.next_action, h.side)[2] if on else None
                h.motion.path = swing_path(self.next_action, h.side) if on else None

    def poll(self):
        s = self.inner.poll()
        dt = rl.get_frame_time()
        self.message_time -= dt
        if any_pressed(self.keys["hand_calibrate"]):
            self._calibrate()
        hit = False
        for h in self.hands.values():
            with h.imu.lock:  # pending は受け取りのスレッドでも書き換えるので
                hit = h.motion.take() or hit
        c = self.combat
        if hit:
            s.attack = True
            self.hold = HOLD_TIME if c is not None and c.busy else 0.0
        elif self.hold > 0.0:
            # 前の攻撃の途中で合ったとき：終わり際に受け付けられて次の攻撃が始まるまで出し続ける
            self.hold -= dt
            if c is None or c.action_started is not None:
                self.hold = 0.0
            else:
                s.attack = True
        return s

    def _calibrate(self):
        """つながっている手をまとめて校正する。腕を下ろす段か、前に上げる段かは、まだ済んでいない段で決める"""
        hands = [h for h in self.hands.values() if h.connected()]
        if not hands:
            return
        if any(h.motion.cal.rest_q is None for h in hands) or all(h.motion.cal.ready for h in hands):
            for h in hands:  # 腕を下ろした姿勢
                q = h.imu.reset_rest()
                if q is None:
                    self.message, self.message_time = TEXTS["moving"], 2.0
                    continue
                with h.imu.lock:
                    h.motion.cal.set_rest(q)
                    h.motion.history.clear()
        else:
            for h in hands:
                if h.motion.cal.ready:
                    continue
                with h.imu.lock:
                    ok = h.motion.cal.set_forward(h.imu.filter.q)
                if not ok:
                    self.message, self.message_time = TEXTS["low"], 2.0

    def status(self):
        """画面に出す案内（無ければ None）"""
        inner = self.inner.status() if hasattr(self.inner, "status") else None
        if inner:
            return inner
        if self.message_time > 0:
            return self.message
        hands = [h for h in self.hands.values() if h.connected()]
        if not hands:
            received = any(h.imu.count for h in self.hands.values())
            return TEXTS["lost"] if received else TEXTS["wait"]
        if any(h.motion.cal.rest_q is None for h in hands):
            return TEXTS["rest"]
        if not all(h.motion.cal.ready for h in hands):
            return TEXTS["forward"]
        return None

    def guide(self):
        """案内パネルに出すもの。校正が済んでいなければ None"""
        if not (self.active and self.next_action):
            return None
        h = self.active[0]
        name, text, shape = motion_info(self.next_action, h.side)
        with h.imu.lock:
            trail = h.motion.trail()
            peak = h.motion.forward_peak()
        flash = False
        for other in self.hands.values():
            with other.imu.lock:
                hit, hist = other.motion.hit_time, other.motion.history
                flash = flash or (hit is not None and bool(hist) and hist[-1].t - hit < 0.5)
        steps = None
        if self.steps:
            steps = [motion_info(a, h.side)[0] for a in self.steps], self.combo[0]
        hand = "・".join(SIDE_NAMES[x.side] for x in self.active)
        return {"name": name, "hand": hand, "text": self.wait or text, "shape": shape,
                "path": swing_path(self.next_action, h.side), "trail": trail, "peak": peak, "steps": steps,
                "waiting": self.wait is not None, "flash": flash,
                "sensors": {SIDE_NAMES[x.side]: x.connected() for x in self.hands.values()}}

    def close(self):
        for h in self.hands.values():
            h.imu.close()
        if hasattr(self.inner, "close"):
            self.inner.close()
