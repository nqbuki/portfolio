"""対戦：2人の HP・必殺技ゲージ、攻撃の当たり、ラウンドの進行。pyray は使わない。

ラウンドの流れ： intro（ROUND n → FIGHT!）→ fight → ko（決着して少し待つ）→ 次の intro か end（試合終了）

始まりと終わりの演出（キャラクターの動き。カメラは描画側）：
  intro  1ラウンド目：2人とも手ぶり → 相手が武器の決めの動き → 自分が決めの動き → 2人とも構える → FIGHT!
         2ラウンド目から：手ぶり → 構える → FIGHT!（短い）
  ko     倒した瞬間はスローモーション → 勝った方が武器の決めの動き → 喜ぶ
"""

import math

import config
from game.finisher import DONE, Finisher
from game.targets import Popup, column_hits, segment_hits, sphere_hits

INTRO, FIGHT, KO_PHASE, END = "intro", "fight", "ko", "end"


class Fighter:
    """対戦する1人。動きは Character、HP とゲージはここで持つ。"""

    def __init__(self, fid, name, character, is_cpu=False):
        self.id = fid
        self.name = name
        self.ch = character
        self.is_cpu = is_cpu
        self.hp = config.FIGHTER_HP
        self.gauge = 0.0
        self.flash = 0.0  # 攻撃を受けて赤く光る残り時間
        self.since_hit = 99.0  # 最後に攻撃を受けてからの時間（練習では HP の回復に使う）
        self.revive_time = 0.0  # 練習で倒れてから起き上がるまでの残り時間
        self.radius = config.FIGHTER_RADIUS
        self.height = config.CHARACTER_HEIGHT

    # 当たり判定（game.targets の関数）に渡すための形
    @property
    def x(self):
        return self.ch.x

    @property
    def z(self):
        return self.ch.z

    @property
    def standing(self):
        return not self.ch.knocked_out

    def reset_round(self, x, z, yaw_deg):
        self.hp = config.FIGHTER_HP
        self.flash = 0.0
        self.ch.place(x, z, yaw_deg)


class Match:
    def __init__(self, fighters, training=False, spawns=None):
        """training=True：ラウンドも時間切れも無い練習。倒れた相手は起き上がり、HP はしばらくすると戻る"""
        self.fighters = list(fighters)
        self.training = training
        self.spawns = spawns or [config.PLAYER_START, config.CPU_START]
        self.popups = []
        self.events = []  # このフレームに起きたこと（効果音用）
        self.total_damage = 0.0  # 練習：プレイヤーが与えたダメージの合計
        self.combo_hits = 0  # プレイヤーが続けて当てた回数（間が空くと 0 に戻る）
        self.combo_damage = 0.0
        self.combo_timer = 0.0
        self.shown_hits = 0  # 画面に出すコンボ（0 に戻ったあとも少しの間は残す）
        self.shown_damage = 0.0
        self.combo_age = 99.0  # 最後に当ててからの時間
        self.finisher = None  # 奥義の最中なら Finisher
        self.ougi_press = False  # このフレームで攻撃ボタンが押されたか（奥義の輪に合わせる。Session が入れる）
        self.new_match()

    # ------------------------------------------------------------ 進行
    def new_match(self):
        self.round = 0
        self.wins = [0] * len(self.fighters)
        self.match_winner = None
        self.start_round()

    def start_round(self):
        self.round += 1
        self.phase = INTRO
        self.phase_time = 0.0
        self.timer = config.ROUND_TIME
        self.round_winner = None  # None のまま決着したら引き分け
        self.time_up = False
        for f, (x, z, yaw) in zip(self.fighters, self.spawns):
            f.reset_round(x, z, yaw)
        self.popups = []
        self.combo_hits, self.combo_damage, self.combo_timer = 0, 0.0, 0.0
        self.shown_hits, self.combo_age = 0, 99.0
        self.finisher = None
        self.intro_time = config.INTRO_TIME if self.round == 1 else config.INTRO_TIME_SHORT
        self._marks = set()  # 演出で、もう起きたこと
        if self.training:
            self.phase = FIGHT
            return
        for f in self.fighters:
            f.ch.set_pose("taunt", loop=True)
        self.events.append(("round_start", self.round))

    @property
    def world_scale(self):
        """キャラクター・弾・アニメーションの時間の速さ（奥義の一時停止・スローモーション、倒した瞬間のスローモーション）"""
        if self.finisher is not None:
            return self.finisher.world_scale
        slow, scale = config.KO_SLOWMO
        if self.phase == KO_PHASE and not self.time_up and self.round_winner is not None and self.phase_time < slow:
            return scale
        return 1.0

    def skip_intro(self):
        """始まりの演出を飛ばして「FIGHT!」へ"""
        if self.phase == INTRO and self.phase_time < self.intro_time - config.FIGHT_TEXT_TIME:
            self.phase_time = self.intro_time - config.FIGHT_TEXT_TIME
            for f in self.fighters:
                f.ch.set_pose("guard")
            self._marks.update(("rival", "player", "stance"))

    def _stage_intro(self):
        """始まりの演出：決まった時間にキャラクターの動きを切り替える"""
        t = self.phase_time
        player, rival = self.fighters

        def once(name, at):
            if t >= at and name not in self._marks:
                self._marks.add(name)
                return True
            return False

        if self.round == 1:
            s_sweep, s_rival, s_player = config.INTRO_SHOTS
            if once("rival", s_sweep):
                rival.ch.set_pose(config.FLOURISH.get(rival.ch.combat.weapon, "punch_cross"))
                self.events.append(("flourish", rival.id))
            if once("player", s_rival):
                rival.ch.set_pose("guard")
                player.ch.set_pose(config.FLOURISH.get(player.ch.combat.weapon, "punch_cross"))
                self.events.append(("flourish", player.id))
            stance_at = s_player
        else:
            stance_at = self.intro_time - config.FIGHT_TEXT_TIME - config.ROUND_TEXT_TIME
        if once("stance", stance_at):
            for f in self.fighters:
                f.ch.set_pose("guard")

    @property
    def controls_enabled(self):
        return self.phase == FIGHT and self.finisher is None

    @property
    def message(self):
        """画面の真ん中に出す文字"""
        if self.training:
            return ""
        if self.phase == INTRO:
            left = self.intro_time - self.phase_time
            if left <= config.FIGHT_TEXT_TIME:
                return "FIGHT!"
            return f"ROUND {self.round}" if left <= config.FIGHT_TEXT_TIME + config.ROUND_TEXT_TIME else ""
        if self.phase == KO_PHASE:
            text = "TIME UP" if self.time_up else "K.O."
            if self.phase_time > config.KO_VICTORY_AT:
                w = self.round_winner
                text = "DRAW" if w is None else ("YOU WIN" if not w.is_cpu else f"{w.name} WINS")
            return text
        if self.phase == END:
            if self.match_winner is None:
                return "DRAW GAME"
            return "YOU WIN!" if not self.match_winner.is_cpu else "YOU LOSE..."
        return ""

    def filter_input(self, fighter, inp):
        """試合中でなければ操作を受け付けない。必殺技のボタンはここで処理する"""
        if not self.controls_enabled:
            return type(inp)()
        if inp.special and fighter.gauge >= config.GAUGE_MAX and fighter.standing:
            if fighter.is_cpu:  # CPU：次の攻撃1回が強くなる
                fighter.gauge = 0.0
                fighter.ch.combat.power_time = config.POWER_TIME
                self.events.append(("power", fighter.id))
            elif self._can_start_ougi(fighter):  # プレイヤー：奥義
                rival = next(f for f in self.fighters if f is not fighter)
                fighter.gauge = 0.0
                self.finisher = Finisher(fighter, rival, fighter.ch.combat.weapon)
                fighter.ch.combat.cancel()
                fighter.ch.dancing = False
                return type(inp)()
        return inp

    def _can_start_ougi(self, fighter):
        ch = fighter.ch
        rival = next(f for f in self.fighters if f is not fighter)
        return (self.finisher is None and ch.grounded and ch.stun_time <= 0.0 and rival.standing
                and rival.ch.grounded)

    def update(self, dt, projectiles):
        """当たりを調べ、ラウンドを進める。projectiles: 今飛んでいる弾と竜巻（当たったものは alive=False）"""
        self.phase_time += dt
        for f in self.fighters:
            f.flash = max(0.0, f.flash - dt)
        for pop in self.popups:
            pop.age += dt
        self.popups = [p for p in self.popups if p.age < config.POPUP_TIME]

        if self.phase == INTRO:
            self._stage_intro()
            if self.phase_time >= self.intro_time:
                self.phase, self.phase_time = FIGHT, 0.0
                for f in self.fighters:
                    f.ch.clear_pose()
                self.events.append(("fight",))
        elif self.phase == FIGHT and self.finisher is not None:
            self._update_finisher(dt, projectiles)
            self._update_combo(dt)
            if self.training:
                self._update_training(dt)
        elif self.phase == FIGHT and self.training:
            self._resolve(projectiles)
            self._update_combo(dt)
            self._update_training(dt)
        elif self.phase == FIGHT:
            self._resolve(projectiles)
            self._update_combo(dt)
            self.timer = max(0.0, self.timer - dt)
            if self.phase == FIGHT and self.timer <= 0.0:
                self.time_up = True
                a, b = self.fighters
                ra, rb = a.hp / config.FIGHTER_HP, b.hp / config.FIGHTER_HP
                self._finish_round(a if ra > rb else b if rb > ra else None)
        elif self.phase == KO_PHASE:
            self._stage_ko()
            if self.phase_time >= config.KO_TIME:
                best = max(self.wins)
                if best >= config.ROUNDS_TO_WIN:
                    self.phase, self.phase_time = END, 0.0
                    leaders = [f for f, w in zip(self.fighters, self.wins) if w == best]
                    self.match_winner = leaders[0] if len(leaders) == 1 else None
                    self.events.append(("match_end",))
                else:
                    self.start_round()

    # ------------------------------------------------------------ 奥義
    def _update_finisher(self, dt, projectiles):
        fin = self.finisher
        for p in projectiles:  # 奥義の間は飛んでいる弾や竜巻を消す
            p.alive = False
        fin.defender.since_hit = 0.0  # 練習相手の HP が奥義の途中で戻らないように
        fin.update(dt, self.ougi_press)
        for damage, last in fin.hits:
            self._ougi_hit(fin, damage, last)
        self.events.extend(fin.events)
        if fin.phase == DONE:
            self.finisher = None
            d = fin.defender
            if d.ch.knocked_out and not self.training:
                self._finish_round(fin.attacker)

    def _ougi_hit(self, fin, damage, last):
        a, d = fin.attacker, fin.defender
        if d.ch.knocked_out:
            return
        d.hp = max(0.0, d.hp - damage)
        d.since_hit = 0.0
        d.flash = config.TARGET_FLASH_TIME
        self.total_damage += damage
        self.combo_hits += 1
        self.combo_damage += damage
        self.combo_timer = config.COMBO_WINDOW
        self.shown_hits, self.shown_damage, self.combo_age = self.combo_hits, self.combo_damage, 0.0
        dx, dz = d.x - a.x, d.z - a.z
        if last:
            d.ch.take_hit(dx, dz, config.OUGI_FINAL_KNOCK, 1.2)
            if d.hp <= 0.0:
                d.ch.knock_out()
                self.events.append(("ko",))
                if self.training:  # 練習相手は、奥義の演出が終わってから起き上がる
                    d.revive_time = (config.TRAINING["revive_time"] + config.OUGI_SEAL_DELAY + config.OUGI_POSE_TIME
                                     + config.OUGI_OUTRO_TIME)
        else:
            d.ch.take_hit(dx, dz, *config.OUGI_HIT_KNOCK)
        self.popups.append(Popup(d.x, d.height + 0.3, d.z, f"{damage:.0f}"))

    def _update_combo(self, dt):
        self.combo_age += dt
        self.combo_timer -= dt
        if self.combo_timer <= 0.0:
            self.combo_hits, self.combo_damage = 0, 0.0

    def _update_training(self, dt):
        for f in self.fighters:
            f.since_hit += dt
            if f.ch.knocked_out:
                f.revive_time -= dt
                if f.revive_time <= 0.0:  # 起き上がる（その場で）
                    f.reset_round(f.x, f.z, math.degrees(f.ch.yaw))
                    self.events.append(("up",))
            elif f.since_hit >= config.TRAINING["refill_time"] and f.hp < config.FIGHTER_HP:
                f.hp = config.FIGHTER_HP

    def _finish_round(self, winner):
        self.phase, self.phase_time = KO_PHASE, 0.0
        self.round_winner = winner
        self._marks = set()
        if winner is not None:
            self.wins[winner.id] += 1
            winner.ch.combat.cancel()
        self.events.append(("round_end",))

    def _stage_ko(self):
        """終わりの演出：勝った方が武器の決めの動き → 喜ぶ"""
        w = self.round_winner
        if w is None:
            return
        if self.phase_time >= config.KO_FLOURISH_AT and "flourish" not in self._marks:
            self._marks.add("flourish")
            w.ch.set_pose(config.FLOURISH.get(w.ch.combat.weapon, "punch_cross"))
            self.events.append(("flourish", w.id))
        if self.phase_time >= config.KO_VICTORY_AT and "victory" not in self._marks:
            self._marks.add("victory")
            w.ch.clear_pose()
            w.ch.victory = True

    # ------------------------------------------------------------ 当たり
    def _resolve(self, projectiles):
        for a in self.fighters:
            combat = a.ch.combat
            hb = combat.hitbox
            if hb is None:
                continue
            for d in self.fighters:
                if d is a or not d.standing or d.id in combat.melee_hit_ids:
                    continue
                if sphere_hits(hb[0], hb[1], hb[2], hb[3], d):
                    combat.melee_hit_ids.add(d.id)
                    self._hit(a, d, combat.action, combat.melee_damage, d.x - a.x, d.z - a.z, combat.power_attack)

        for p in projectiles:
            if not p.alive:
                continue
            owner = self.fighters[p.owner] if 0 <= p.owner < len(self.fighters) else None
            for d in self.fighters:
                if d.id == p.owner or not d.standing:
                    continue
                if p.is_column:
                    hit = column_hits(p, d)
                else:
                    hit = segment_hits((p.px, p.py, p.pz), (p.x, p.y, p.z), p.radius, d)
                if not hit:
                    continue
                if p.pierce:
                    if p.can_hit(d.id):
                        p.hit_times[d.id] = p.age
                        self._hit(owner, d, p.kind, p.damage, p.vx, p.vz, p.power)
                else:
                    self._hit(owner, d, p.kind, p.damage, p.vx, p.vz, p.power)
                    p.alive = False
                    break

    def _hit(self, attacker, defender, kind, damage, dir_x, dir_z, power):
        knock = config.KNOCKBACK.get(kind, 2.0) * (config.POWER_KNOCK if power else 1.0)
        stun = config.HIT_STUN.get(kind, 0.3) * (1.5 if power else 1.0)
        result = defender.ch.take_hit(dir_x, dir_z, knock, stun)
        if result is None:
            return
        damage *= config.POWER_DAMAGE if power else 1.0
        if result == "guard":
            damage *= config.GUARD_DAMAGE
        defender.hp = max(0.0, defender.hp - damage)
        defender.since_hit = 0.0
        if attacker is not None and not attacker.is_cpu:
            self.total_damage += damage
            self.combo_hits += 1
            self.combo_damage += damage
            self.combo_timer = config.COMBO_WINDOW
            self.shown_hits, self.shown_damage, self.combo_age = self.combo_hits, self.combo_damage, 0.0
        defender.gauge = min(config.GAUGE_MAX, defender.gauge + damage * config.GAUGE_ON_TAKE)
        if attacker is not None:
            attacker.gauge = min(config.GAUGE_MAX, attacker.gauge + damage * config.GAUGE_ON_DEAL)
        text = f"GUARD {damage:.0f}" if result == "guard" else (f"{damage:.0f}!" if power else f"{damage:.0f}")
        self.popups.append(Popup(defender.x, defender.height + 0.3, defender.z, text))
        if result == "guard":
            self.events.append(("guard",))
        else:
            defender.flash = config.TARGET_FLASH_TIME
            self.events.append(("hit", kind, "fighter"))
            if power:
                self.events.append(("power_hit",))
        if defender.hp <= 0.0:
            defender.ch.knock_out()
            self.events.append(("ko",))
            if self.training:
                defender.revive_time = config.TRAINING["revive_time"]
            else:
                self._finish_round(attacker)


def distance(a, b):
    return math.hypot(a.x - b.x, a.z - b.z)


def separate(a, b):
    """2人が重ならないように押し離す（Character どうし）"""
    dx, dz = b.x - a.x, b.z - a.z
    d = math.hypot(dx, dz)
    need = 2 * config.CHARACTER_RADIUS
    if d >= need:
        return
    if d < 1e-6:
        dx, dz, d = 1.0, 0.0, 1.0
    push = (need - d) / 2
    nx, nz = dx / d, dz / d
    a.x -= nx * push
    a.z -= nz * push
    b.x += nx * push
    b.z += nz * push
