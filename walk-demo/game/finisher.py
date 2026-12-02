"""奥義：ゲージが満タンのときに出す、演出つきの連続攻撃。pyray は使わない。

流れ（phase）：
  intro  技の名前を見せる（カメラが顔に寄る）
  dash   相手の前まで一気に詰め寄る
  beat   輪が縮んでいき、重なったところで攻撃ボタン。うまく押せたら当たる。OUGI_BEATS 回くり返す
  final  とどめの一撃（スローモーション →「見事」）
  fail   早すぎ・遅すぎで失敗。こちらがよろける
  outro  カメラがいつもの位置に戻る
時間は本当の時間（dt）で進める。world_scale は「キャラクターや弾の時間の速さ」で、描画側（Session）が使う。
"""

import math

import config
from game.character import ACTION

INTRO, DASH, BEAT, FINAL, FAIL, OUTRO, DONE = "intro", "dash", "beat", "final", "fail", "outro", "done"


class Finisher:
    def __init__(self, attacker, defender, weapon):
        """attacker / defender：game.fight.Fighter"""
        self.attacker, self.defender = attacker, defender
        self.weapon = weapon if weapon in config.OUGI else "fists"
        self.spec = config.OUGI[self.weapon]
        self.phase = INTRO
        self.time = 0.0  # 今の phase に入ってからの時間
        self.total_time = 0.0
        self.beat = 0  # 今の輪の番号（0 から）
        self.results = []  # 輪ごとに True（うまく押せた）
        self.pressed = False  # 今の輪でもう押したか
        self.hit_count = 0  # 当たった回数（連撃の数）
        self.damage = 0.0  # 与えたダメージの合計
        self.success = None  # 最後まで決まったら True、失敗したら False
        self.fail_reason = None  # 失敗したわけ："early"（早すぎ）/ "late"（遅れた）
        self.events = []  # このフレームに起きたこと（効果音・演出用）
        self.hits = []  # このフレームに当たった攻撃 [(ダメージ, とどめか)]（Match がダメージにする）
        self._pending = []  # これから当たる攻撃 [残り時間, ダメージ, とどめか]
        self._swings = []  # これから始める攻撃の動き [残り時間, アクション]
        self.seal_at = None  # 「見事」の判を押す時間（とどめの演出の始まりから）。最後の一撃が当たると決まる
        self.slow_time = 0.0  # 時間がゆっくりになっている残り時間
        self.slow_scale = 1.0
        self.last_hit_time = -99.0  # 最後に当たった時刻（演出用、total_time で）
        self.dash_from = (attacker.x, attacker.z)
        self._marks = set()  # とどめの演出で、もう起きたこと
        self.events.append(("ougi_start", self.weapon))
        attacker.ch.anim_boost = config.OUGI_ANIM_SPEED  # 奥義の攻撃は速く
        self._face_each_other()

    # ------------------------------------------------------------ 状態
    @property
    def active(self):
        return self.phase != DONE

    @property
    def world_scale(self):
        """キャラクター・弾・アニメーションの時間の速さ（当たった瞬間の一時停止、とどめのスローモーション）"""
        return self.slow_scale if self.slow_time > 0.0 else 1.0

    @property
    def ring(self):
        """今の輪の縮み具合：1（出たところ）〜 0（重なった）〜 負（遅れた）。輪が出ていなければ None"""
        if self.phase != BEAT or self.pressed:
            return None
        return 1.0 - self.time / config.OUGI_RING_TIME

    @property
    def in_window(self):
        """今押せば成功する時間か"""
        if self.phase != BEAT or self.pressed:
            return False
        t = self.time - config.OUGI_RING_TIME
        return -config.OUGI_EARLY <= t <= config.OUGI_LATE

    # ------------------------------------------------------------ 更新
    def update(self, dt, attack_pressed):
        if self.total_time > 0.0:  # 最初のフレームは、始めたときの出来事（ougi_start）を残す
            self.events = []
        self.hits = []
        wdt = dt * self.world_scale  # 攻撃の動きと当たりは、キャラクターと同じ時間で進める
        self.time += dt
        self.total_time += dt
        self.slow_time = max(0.0, self.slow_time - dt)
        self._update_swings(wdt)
        self._update_pending(wdt)
        if self.phase == INTRO:
            self._hold_defender()
            if self.time >= config.OUGI_INTRO_TIME:
                self._enter(DASH)
                self.events.append(("ougi_dash",))
        elif self.phase == DASH:
            self._hold_defender()
            self._dash(min(1.0, self.time / config.OUGI_DASH_TIME))
            if self.time >= config.OUGI_DASH_TIME:
                self._enter(BEAT)
                self.events.append(("ougi_prompt", self.beat))
        elif self.phase == BEAT:
            self._hold_defender()
            self._keep_reach()
            self._update_beat(attack_pressed)
        elif self.phase == FINAL:
            self._hold_defender()
            if self.seal_at is None:  # 最後の一撃で吹き飛んだ相手は追わない
                self._keep_reach()
            if self.time >= config.OUGI_FINAL_STRIKE and "final" not in self._marks:
                self._marks.add("final")
                self._strike(self.spec["final"], config.OUGI_FINAL_DAMAGE, final=True)
                self.events.append(("ougi_final",))
            if self.seal_at is not None:
                if self.time >= self.seal_at and "seal" not in self._marks:
                    self._marks.add("seal")
                    self.events.append(("ougi_seal",))
                if self.time >= self.seal_at + config.OUGI_POSE_TIME:
                    self._enter(OUTRO)
        elif self.phase == FAIL:
            if self.time >= config.OUGI_FAIL_TIME:
                self._enter(OUTRO)
        elif self.phase == OUTRO:
            if self.time >= config.OUGI_OUTRO_TIME:
                self._enter(DONE)

    def _enter(self, phase):
        self.phase, self.time = phase, 0.0
        if phase in (FAIL, OUTRO, DONE):
            self.attacker.ch.anim_boost = 1.0

    def _update_beat(self, attack_pressed):
        if self.pressed:  # 当たった後：連続技が終わって少し待ってから次の輪へ
            if not self._swings and not self._pending and self.total_time - self.last_hit_time >= config.OUGI_AFTER_HIT:
                self.beat += 1
                self.pressed = False
                if self.beat >= config.OUGI_BEATS or self.defender.hp <= 0.0:
                    self._enter(FINAL)
                else:
                    self._enter(BEAT)
                    self.events.append(("ougi_prompt", self.beat))
            return
        if attack_pressed:
            if self.in_window:
                self.results.append(True)
                self.pressed = True
                self.time = 0.0
                self._strike(self.spec["beat"], config.OUGI_BEAT_DAMAGE)
                self.events.append(("ougi_good", self.beat))
            else:
                self._fail("early")
            return
        if self.time - config.OUGI_RING_TIME > config.OUGI_LATE:
            self._fail("late")

    def _fail(self, reason):
        self.results.append(False)
        self.success = False
        self.fail_reason = reason
        self._enter(FAIL)
        self.events.append(("ougi_fail", reason))
        a, d = self.attacker, self.defender
        d.ch.stun_time = 0.0  # 相手は立ち直る
        dx, dz = a.x - d.x, a.z - d.z
        a.ch.take_hit(dx, dz, config.OUGI_FAIL_KNOCK, config.OUGI_FAIL_STUN)  # こちらがよろける

    def _strike(self, moves, damage, final=False):
        """連続技を予約する。moves：[(アクション, 当たる回数), ...]。damage を当たる回数で分ける"""
        gap = self.spec["gap"]
        total = sum(n for _, n in moves)
        count = 0
        for i, (action, hits) in enumerate(moves):
            start = i * gap
            self._swings.append([start, action])
            contact = start + config.OUGI_CONTACT.get(action, 0.15) / config.OUGI_ANIM_SPEED
            for j in range(hits):
                count += 1
                self._pending.append([contact + j * config.OUGI_MULTI_GAP, damage / total, final and count == total])
        if final:
            self.success = True

    def _update_swings(self, dt):
        for s in self._swings:
            s[0] -= dt
        ready = [s for s in self._swings if s[0] <= 0.0]
        self._swings = [s for s in self._swings if s[0] > 0.0]
        for _, action in ready:
            self._swing(action)

    def _swing(self, action):
        """攻撃の動きを1つ始める（アニメーションが最初から再生されるように、状態も攻撃中にする）"""
        ch = self.attacker.ch
        combat = ch.combat
        combat.cancel()
        combat._start(action)
        combat.pending_shots = []  # 本物の弾や竜巻は出さない（演出で見せる）
        ch.state = ACTION
        if action == "spell_shoot":
            combat.magic_circle = combat.circle_at(ch)

    def _update_pending(self, dt):
        for p in self._pending:
            p[0] -= dt
        ready = [p for p in self._pending if p[0] <= 0.0]
        self._pending = [p for p in self._pending if p[0] > 0.0]
        for _, damage, last in ready:
            self.hit_count += 1
            self.damage += damage
            self.last_hit_time = self.total_time
            self.hits.append((damage, last))
            if last:  # とどめが決まった瞬間からスローモーション
                self.slow_time, self.slow_scale = config.OUGI_SLOWMO
                self.seal_at = self.time + config.OUGI_SEAL_DELAY
            elif self.phase == BEAT and self.slow_time <= 0.0:
                self.slow_time, self.slow_scale = config.OUGI_HITSTOP
            self.events.append(("ougi_hit", self.weapon, last))

    # ------------------------------------------------------------ 立ち位置
    def _face_each_other(self):
        a, d = self.attacker.ch, self.defender.ch
        dx, dz = d.x - a.x, d.z - a.z
        a.yaw = math.atan2(dx, dz)
        d.yaw = math.atan2(-dx, -dz)

    def _hold_defender(self):
        """相手は奥義の間、攻撃もガードもできない"""
        d = self.defender.ch
        d.combat.cancel()
        d.block_time = 0.0
        if self.phase in (INTRO, DASH):
            self._face_each_other()

    def _dash(self, k):
        a, d = self.attacker.ch, self.defender.ch
        dx, dz = d.x - self.dash_from[0], d.z - self.dash_from[1]
        dist = math.hypot(dx, dz) or 1.0
        ux, uz = dx / dist, dz / dist
        end = (d.x - ux * config.OUGI_REACH, d.z - uz * config.OUGI_REACH)
        e = 1 - (1 - k) ** 3  # 最後にゆっくり止まる
        a.x = self.dash_from[0] + (end[0] - self.dash_from[0]) * e
        a.z = self.dash_from[1] + (end[1] - self.dash_from[1]) * e
        a.vx = a.vz = 0.0
        a.yaw = math.atan2(ux, uz)

    def _keep_reach(self):
        """打たれて下がった相手に、間合いを保ってついていく"""
        a, d = self.attacker.ch, self.defender.ch
        dx, dz = d.x - a.x, d.z - a.z
        dist = math.hypot(dx, dz)
        if dist > config.OUGI_REACH + 0.05:
            step = dist - config.OUGI_REACH
            a.x += dx / dist * step * 0.5
            a.z += dz / dist * step * 0.5
        if dist > 1e-6:
            a.yaw = math.atan2(dx, dz)
