"""CPU の考え：近づく・攻撃する・ガードする・離れる・武器を持ち替える。pyray は使わない。

毎フレーム InputState を作る（キーボードと同じ形）。Character にはカメラの向き 0 として渡すので、
ワールドの向き (wx, wz) は move_x = -wx, move_z = wz になる。
"""

import math
import random

import config
from game.combat import ATTACK_ACTIONS
from input.base import InputState

MELEE_REACH = {"fists": 1.1, "kick": 1.2, "sword": 1.5}


class CpuBrain:
    def __init__(self, level=None, seed=None):
        self.rng = random.Random(seed)
        self.level = config.CPU_LEVEL if level is None else level
        self.think_time = 0.0
        self.intent = "approach"  # approach / attack / guard / retreat / strafe / shoot / idle
        self.intent_time = 0.0
        self.strafe_dir = 1.0
        self.press_attack = False
        self.press_special = False
        self.weapon_wish = None
        self.since_switch = 0.0

    @property
    def params(self):
        return config.CPU_LEVELS[self.level]

    def cycle_level(self):
        self.level = (self.level + 1) % len(config.CPU_LEVELS)

    def decide(self, me, foe, dt):
        """me, foe: game.fight.Fighter。この CPU の今フレームの入力を返す"""
        self.think_time -= dt
        self.intent_time -= dt
        self.since_switch += dt
        if self.think_time <= 0.0:
            self.think_time = self.params["reaction"] * self.rng.uniform(0.7, 1.3)
            self._think(me, foe)
        return self._act(me, foe)

    # ------------------------------------------------------------ 考える
    def _think(self, me, foe):
        p = self.params
        c = me.ch.combat
        dx, dz = foe.x - me.x, foe.z - me.z
        d = math.hypot(dx, dz)
        foe_attacking = foe.ch.combat.busy and foe.ch.combat.action in ATTACK_ACTIONS

        # 武器：遠ければ銃か魔法、近ければ素手か剣
        if self.since_switch > 3.0 and not c.busy:
            if d > 6.0:
                can_spell = c.mp >= config.SPELL_MP_COST
                wish = "spell" if can_spell and self.rng.random() < 0.5 else "pistol"
            elif d < 3.0:
                wish = self.rng.choice(["sword", "fists", "kick"])
            else:
                wish = c.weapon
            if wish != c.weapon and self.rng.random() < 0.6:
                self.weapon_wish = wish
                self.since_switch = 0.0

        if me.gauge >= config.GAUGE_MAX and self.rng.random() < p["special"]:
            self.press_special = True

        if foe_attacking and d < 3.5 and self.rng.random() < p["guard"]:
            self._set("guard", self.rng.uniform(0.4, 0.8))
            return
        if self.intent == "guard" and self.intent_time > 0.0:
            return

        melee = c.weapon in MELEE_REACH
        if melee:
            reach = MELEE_REACH[c.weapon]
            if d > reach + 0.3:
                self._set("approach", 0.5)
            elif self.rng.random() < p["aggression"]:
                self._set("attack", 0.2)
            else:
                self._set("retreat" if self.rng.random() < 0.4 else "strafe", self.rng.uniform(0.4, 0.9))
        else:
            if d < 4.0:
                self._set("retreat", 0.6)
            elif d > 14.0:
                self._set("approach", 0.6)
            elif self.rng.random() < p["aggression"]:
                self._set("shoot", 0.3)
            else:
                self._set("strafe", self.rng.uniform(0.5, 1.0))

    def _set(self, intent, duration):
        if intent == "strafe" and self.intent != "strafe":
            self.strafe_dir = self.rng.choice((-1.0, 1.0))
        if intent in ("attack", "shoot"):
            self.press_attack = True
        self.intent, self.intent_time = intent, duration

    # ------------------------------------------------------------ 動く
    def _act(self, me, foe):
        s = InputState()
        dx, dz = foe.x - me.x, foe.z - me.z
        d = math.hypot(dx, dz) or 1.0
        fx, fz = dx / d, dz / d
        c = me.ch.combat

        if self.weapon_wish is not None:
            if self.weapon_wish in config.WEAPONS and self.weapon_wish != c.weapon:
                s.weapon_select = config.WEAPONS.index(self.weapon_wish)
            self.weapon_wish = None
            return s
        if self.press_special:
            s.special = True
            self.press_special = False

        wx = wz = 0.0
        if self.intent == "guard" and self.intent_time > 0.0:
            s.guard = True
        elif self.intent == "approach":
            wx, wz = fx, fz
            s.run = d > 4.0
        elif self.intent == "retreat":
            wx, wz = -fx, -fz
        elif self.intent == "strafe":
            wx, wz = -fz * self.strafe_dir * 0.8 + fx * 0.2, fx * self.strafe_dir * 0.8 + fz * 0.2
        if self.press_attack:
            if c.weapon == "pistol" and c.ammo <= 0:
                s.reload = True
            else:
                s.attack = True
            self.press_attack = False
        s.move_x, s.move_z = -wx, wz
        return s
