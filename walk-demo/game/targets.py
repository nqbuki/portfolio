"""攻撃を当てる的（木人・踊り手）と当たり判定。pyray は使わない。

的は「縦の円柱」（中心 x, z、半径、高さ）として判定する。
"""

import math
from dataclasses import dataclass

import config
from game.world import Box


@dataclass
class Target:
    id: int
    kind: str  # "dummy"（木人）/ "dancer"（踊り手。倒れない）
    x: float
    z: float
    radius: float
    height: float
    max_hp: float = None  # None なら倒れない
    hp: float = 0.0
    flash: float = 0.0  # 当たったとき赤く光る残り時間
    tilt_x: float = 0.0  # 当たって傾いている量（向きつき）
    tilt_z: float = 0.0
    tilt_vx: float = 0.0
    tilt_vz: float = 0.0
    down_time: float = 0.0  # 倒れている残り時間（0 なら立っている）

    def __post_init__(self):
        if self.max_hp is not None:
            self.hp = self.max_hp

    @property
    def standing(self):
        return self.down_time <= 0.0

    @property
    def obstacle(self):
        """キャラクターがすり抜けないための箱"""
        r = self.radius
        return Box(self.x - r, 0.0, self.z - r, self.x + r, self.height, self.z + r)

    def hit(self, damage, dir_x, dir_z):
        """攻撃が当たった。dir: 攻撃が進む向き（この向きに傾く）。当たったら True"""
        if not self.standing:
            return False
        self.flash = config.TARGET_FLASH_TIME
        length = math.hypot(dir_x, dir_z) or 1.0
        self.tilt_vx += dir_x / length * config.TARGET_KNOCK
        self.tilt_vz += dir_z / length * config.TARGET_KNOCK
        if self.max_hp is not None:
            self.hp = max(0.0, self.hp - damage)
            if self.hp <= 0.0:
                self.down_time = config.TARGET_RESPAWN_TIME
        return True

    def update(self, dt):
        self.flash = max(0.0, self.flash - dt)
        # 傾きはばねで元に戻る
        k, d = config.TARGET_SPRING, config.TARGET_DAMPING
        self.tilt_vx += (-k * self.tilt_x - d * self.tilt_vx) * dt
        self.tilt_vz += (-k * self.tilt_z - d * self.tilt_vz) * dt
        self.tilt_x += self.tilt_vx * dt
        self.tilt_z += self.tilt_vz * dt
        if self.down_time > 0.0:
            self.down_time -= dt
            if self.down_time <= 0.0:
                self.down_time = 0.0
                self.hp = self.max_hp  # 起き上がる
                return True
        return False


@dataclass
class Popup:
    """当たったところに浮かぶダメージの数字"""
    x: float
    y: float
    z: float
    text: str
    age: float = 0.0


# ---------------------------------------------------------------- 判定
def sphere_hits(cx, cy, cz, r, t):
    """球と的（円柱）が重なるか"""
    return math.hypot(cx - t.x, cz - t.z) <= r + t.radius and cy + r >= 0.0 and cy - r <= t.height


def segment_hits(p0, p1, r, t):
    """太さ r の線分（速い弾の1フレームの移動）と的が重なるか"""
    dx, dz = p1[0] - p0[0], p1[2] - p0[2]
    length2 = dx * dx + dz * dz
    s = 0.0 if length2 < 1e-12 else max(0.0, min(1.0, ((t.x - p0[0]) * dx + (t.z - p0[2]) * dz) / length2))
    x, y, z = (p0[i] + (p1[i] - p0[i]) * s for i in range(3))
    return math.hypot(x - t.x, z - t.z) <= r + t.radius and -r <= y <= t.height + r


def column_hits(p, t):
    """円柱（竜巻）と的が重なるか"""
    return math.hypot(p.x - t.x, p.z - t.z) <= p.radius + t.radius and p.y <= t.height and p.y + p.height >= 0.0


class Arena:
    def __init__(self, targets):
        self.targets = list(targets)
        self.popups = []
        self.events = []  # このフレームに起きたこと（効果音用）。("hit", 攻撃, 的の種類) / ("down",) / ("up",)

    def update(self, dt, combat, body, projectiles):
        """攻撃と的の当たりを調べてダメージを与え、的と数字を動かす。"""
        self.events = []
        hb = combat.hitbox
        if hb is not None:
            for t in self.targets:
                if t.id not in combat.melee_hit_ids and sphere_hits(hb[0], hb[1], hb[2], hb[3], t):
                    if t.hit(combat.melee_damage, t.x - body.x, t.z - body.z):
                        self._popup(t, combat.melee_damage)
                        self._hit_event(combat.action, t)
                    combat.melee_hit_ids.add(t.id)

        for p in projectiles:
            if not p.alive:
                continue
            for t in self.targets:
                if not t.standing:
                    continue
                if p.is_column:
                    hit = column_hits(p, t)
                else:
                    hit = segment_hits((p.px, p.py, p.pz), (p.x, p.y, p.z), p.radius, t)
                if not hit:
                    continue
                if p.pierce:
                    if p.can_hit(t.id) and t.hit(p.damage, p.vx, p.vz):
                        p.hit_times[t.id] = p.age
                        self._popup(t, p.damage)
                        self._hit_event(p.kind, t)
                else:
                    if t.hit(p.damage, p.vx, p.vz):
                        self._popup(t, p.damage)
                        self._hit_event(p.kind, t)
                    p.alive = False
                    break

        for t in self.targets:
            if t.update(dt):
                self.events.append(("up",))
        for pop in self.popups:
            pop.age += dt
        self.popups = [pop for pop in self.popups if pop.age < config.POPUP_TIME]

    def _hit_event(self, attack, t):
        self.events.append(("hit", attack, t.kind))
        if not t.standing:
            self.events.append(("down",))

    def _popup(self, t, damage):
        self.popups.append(Popup(t.x, t.height + 0.3, t.z, f"{damage:.0f}"))


def make_targets(dummies, dancer_pos=None, boards=()):
    """木人（と踊り手・射撃場の的）から的を作る。"""
    targets = [
        Target(i, "dummy", x, z, config.DUMMY_RADIUS, config.DUMMY_HEIGHT, config.DUMMY_HP)
        for i, (x, z) in enumerate(dummies)
    ]
    if dancer_pos is not None:
        targets.append(Target(len(targets), "dancer", dancer_pos[0], dancer_pos[1],
                              config.DANCER_HURT_RADIUS, config.TARGET_HEIGHT, None))
    for x, z in boards:  # 射撃場の的（倒れない。高さ 1.5m あたりの板）
        targets.append(Target(len(targets), "board", x, z, 0.5, 2.05, None))
    return targets
