"""武器の切り替え・攻撃・リロード・構え・MP。pyray は使わない。

アクション（action）は「その間は立ち止まる、決まった長さの動き」。名前はアニメーションの用途名と同じ：
  punch_jab, punch_cross, sword_attack, pistol_shoot, pistol_reload, spell_enter, spell_shoot, spell_exit

当たり判定：
  殴る・剣 … アクション中の決まった時間だけ、キャラクターの前に球の判定が出る（config.MELEE）
  銃       … 弾（Projectile）
  魔法     … 目の前に魔法陣が出て、そこから竜巻（Projectile）が出る。MP を使い、次に撃てるまで間隔がある
"""

import math

import config
from game.projectiles import Projectile

ATTACK_ACTIONS = ("punch_jab", "punch_cross", "kick_right", "kick_left", "kick_mma", "kick_crescent", "kick_flying",
                  "sword_attack", "sword_slash", "sword_great", "sword_leap", "pistol_shoot", "spell_shoot")


def _local_to_world(body, side, height, forward):
    """キャラクターから見た (左右: +が左, 高さ, 前) をワールドの位置に直す"""
    c, s = math.cos(body.yaw), math.sin(body.yaw)
    return body.x + side * c + forward * s, body.y + height, body.z - side * s + forward * c


class Combat:
    def __init__(self, owner=-1):
        self.owner = owner  # 持ち主の番号（自分の弾が自分に当たらないように）
        self.combo_time = config.PUNCH_COMBO_TIME  # 次の攻撃を連続攻撃にする時間（手のセンサーでは長くする）
        self.reset()

    def reset(self):
        self.weapon = config.START_WEAPON
        self.pending_weapon = None  # 切り替え待ちの武器（魔法をしまう動きの後に替わる）
        self.ammo = config.PISTOL_AMMO
        self.mp = config.MP_MAX
        self.spell_cooldown = 0.0  # 次の魔法を撃てるまでの残り時間
        self.action = None
        self.action_time = 0.0
        self.action_started = None  # このフレームで始めたアクション
        self.queued_attack = False  # 攻撃の終わり際に押された次の攻撃
        self.last_punch = None
        self.since_action = 99.0  # 前のアクションが終わってからの時間
        self.aiming = False
        self.aim_pitch = 0.0  # -1（下）〜 0（正面）〜 1（上）
        self.pending_shots = []  # [残り時間, 種類]
        self.spawned = []  # このフレームで出た Projectile
        self.hitbox = None  # 殴る・剣の当たり判定の球 (x, y, z, 半径)。出ていなければ None
        self.melee_damage = 0.0
        self.melee_hit_ids = set()  # このアクションで当たった的（1回の攻撃で同じ的に1度だけ当たる）
        self.magic_circle = None  # 魔法陣 {"x", "y", "z", "yaw", "age"}
        self.notice = None  # 画面に出す一言 (文字, 残り時間)。MP が足りないときなど
        self.events = []  # このフレームに起きたこと（効果音用）。("action", 名前) など
        self.power_time = 0.0  # 必殺技を使ってから、次の攻撃が強くなる残り時間
        self.power_attack = False  # 今のアクションが強くなった攻撃か
        self.wand_tip = None  # 杖の結晶のワールドの位置（描画側が毎フレーム入れる）。無ければ体の前から出す

    @property
    def busy(self):
        return self.action is not None

    @property
    def action_elapsed(self):
        return config.ACTION_TIME[self.action] - self.action_time if self.action else 0.0

    def update(self, inp, dt, grounded, body):
        """body: 判定や弾を出す位置を決めるためのキャラクター（x, y, z, yaw を持つ）"""
        self.action_started = None
        self.spawned = []
        self.events = []
        self.power_time = max(0.0, self.power_time - dt)
        self.mp = min(config.MP_MAX, self.mp + config.MP_REGEN * dt)
        self.spell_cooldown = max(0.0, self.spell_cooldown - dt)
        if self.notice is not None:
            self.notice = (self.notice[0], self.notice[1] - dt) if self.notice[1] > dt else None
        if self.magic_circle is not None:
            self.magic_circle["age"] += dt
            if self.magic_circle["age"] >= config.MAGIC_CIRCLE["life"]:
                self.magic_circle = None
        self._update_shots(dt, body)

        if self.action is not None:
            self.action_time -= dt
            if self.action_time <= 1e-6 or not grounded:  # 小数の誤差で1フレーム遅れないように
                self._finish_action()
        else:
            self.since_action += dt

        self._request_weapon(inp)
        self.aiming = bool(inp.aim) and self.weapon == "pistol" and grounded and self.pending_weapon is None
        if self.aiming:
            self.aim_pitch = min(1.0, max(-1.0, self.aim_pitch + inp.aim_pitch * config.AIM_PITCH_SPEED * dt))

        if grounded:
            if self.action is not None:
                if inp.attack and self.action in ATTACK_ACTIONS and self.action_time <= config.ATTACK_BUFFER_TIME:
                    self.queued_attack = True
            else:
                if self.pending_weapon is not None:
                    self._switch_weapon()
                elif inp.reload and self.weapon == "pistol" and self.ammo < config.PISTOL_AMMO:
                    self._start("pistol_reload")
                elif inp.attack or self.queued_attack:
                    self._attack(body)
                self.queued_attack = False
        else:
            self.queued_attack = False
        self._update_hitbox(body)

    # ------------------------------------------------------------ 武器
    def _request_weapon(self, inp):
        weapons = config.WEAPONS
        target = None
        if inp.weapon_select is not None and 0 <= inp.weapon_select < len(weapons):
            target = weapons[inp.weapon_select]
        elif inp.weapon_cycle:
            base = self.pending_weapon or self.weapon
            target = weapons[(weapons.index(base) + inp.weapon_cycle) % len(weapons)]
        if target is None:
            return
        self.pending_weapon = None if target == self.weapon else target

    def _switch_weapon(self):
        if self.weapon == "spell":
            self._start("spell_exit")  # しまう動きが終わったら替わる（_finish_action）
            return
        self.weapon, self.pending_weapon = self.pending_weapon, None
        self.events.append(("weapon", self.weapon))
        if self.weapon == "spell":
            self._start("spell_enter")

    # ------------------------------------------------------------ アクション
    def _attack(self, body):
        w = self.weapon
        if w in config.COMBOS:  # 殴る・蹴る・剣：続けて押すと順番に違う攻撃
            seq = config.COMBOS[w]
            nxt = 0
            if self.last_punch in seq and self.since_action <= self.combo_time:
                nxt = (seq.index(self.last_punch) + 1) % len(seq)
            self.last_punch = seq[nxt]
            self._start(seq[nxt])
        elif w == "pistol":
            if self.ammo <= 0:
                self._start("pistol_reload")  # 弾切れなら自動でリロード
                return
            self.ammo -= 1
            self._start("pistol_shoot")
            self.pending_shots.append([config.PROJECTILES["pistol"]["delay"], "pistol"])
        elif w == "spell":
            self._cast(body)

    def _cast(self, body):
        if self.spell_cooldown > 0.0:
            self.notice = (f"WAIT {self.spell_cooldown:.1f}s", config.NOTICE_TIME)
            self.events.append(("error",))
            return
        if self.mp < config.SPELL_MP_COST:
            self.notice = ("NOT ENOUGH MP", config.NOTICE_TIME)
            self.events.append(("error",))
            return
        self.mp -= config.SPELL_MP_COST
        self.spell_cooldown = config.SPELL_INTERVAL
        self._start("spell_shoot")
        self.magic_circle = self.circle_at(body)
        self.magic_circle["age"] = 0.0
        self.pending_shots.append([config.PROJECTILES["tornado"]["delay"], "tornado"])

    def circle_at(self, body):
        """魔法陣を出す場所：体の正面（杖の光はそこへ向かって飛ぶ。wand は杖の結晶の位置）"""
        side, height, forward = config.MAGIC_CIRCLE["origin"]
        x, y, z = _local_to_world(body, side, height, forward)
        return {"x": x, "y": y, "z": z, "yaw": body.yaw, "age": 0.0, "wand": self.wand_tip}

    def _start(self, action):
        self.action = self.action_started = action
        self.action_time = config.ACTION_TIME[action]
        self.events.append(("action", action))
        self.power_attack = action in ATTACK_ACTIONS and self.power_time > 0.0
        if self.power_attack:
            self.power_time = 0.0  # 強くなるのは次の攻撃1回だけ
        self.melee_hit_ids = set()

    def cancel(self):
        """攻撃を受けたときなど、今のアクションを途中でやめる"""
        self.action = None
        self.hitbox = None
        self.pending_shots = []
        self.magic_circle = None
        self.queued_attack = False
        self.aiming = False
        self.power_attack = False

    def _finish_action(self):
        if self.action == "pistol_reload":
            self.ammo = config.PISTOL_AMMO
            self.events.append(("reload_done",))
        elif self.action == "spell_exit" and self.pending_weapon is not None:
            self.weapon, self.pending_weapon = self.pending_weapon, None
            self.events.append(("weapon", self.weapon))
        self.action = None
        self.since_action = 0.0

    def _update_hitbox(self, body):
        spec = config.MELEE.get(self.action)
        if spec is None or not spec["start"] <= self.action_elapsed <= spec["end"]:
            self.hitbox = None
            return
        x, y, z = _local_to_world(body, 0.0, spec["height"], spec["forward"])
        self.hitbox = (x, y, z, spec["radius"])
        self.melee_damage = spec["damage"]

    # ------------------------------------------------------------ 弾・竜巻
    def _update_shots(self, dt, body):
        for shot in self.pending_shots:
            shot[0] -= dt
        ready = [s for s in self.pending_shots if s[0] <= 0.0]
        self.pending_shots = [s for s in self.pending_shots if s[0] > 0.0]
        for _, kind in ready:
            self.spawned.append(self._make_projectile(kind, body))
            self.events.append(("shot", kind))

    def _make_projectile(self, kind, body):
        spec = config.PROJECTILES[kind]
        c, s = math.cos(body.yaw), math.sin(body.yaw)
        if kind == "tornado" and self.magic_circle is not None:
            # 魔法陣の真下の地面から出る
            mc = self.magic_circle
            x, y, z = mc["x"], body.y, mc["z"]
            c, s = math.cos(mc["yaw"]), math.sin(mc["yaw"])
        else:
            side, height, forward = spec["origin"]
            x, y, z = _local_to_world(body, side, height, forward)
        pitch = math.radians(config.AIM_PITCH_MAX_DEG) * self.aim_pitch if kind == "pistol" and self.aiming else 0.0
        speed = spec["speed"]
        h = math.cos(pitch) * speed
        return Projectile(kind, x, y, z, s * h, math.sin(pitch) * speed, c * h, spec["range"],
                          damage=spec["damage"], radius=spec["radius"], height=spec.get("height", 0.0),
                          pierce=spec.get("pierce", False), tick=spec.get("tick", 0.0),
                          owner=self.owner, power=self.power_attack)
