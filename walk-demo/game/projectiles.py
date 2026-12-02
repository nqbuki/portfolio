"""弾と竜巻。まっすぐ進み、箱に当たるか射程を超えたら消える。pyray は使わない。

弾（pistol）  ：小さな球。的に当たったら消える。
竜巻（tornado）：地面を進む円柱。的を通り抜け、同じ的には tick 秒ごとに何度も当たる。
"""

import math
from dataclasses import dataclass, field


@dataclass
class Projectile:
    kind: str
    x: float
    y: float  # 弾は中心の高さ、竜巻は足元の高さ
    z: float
    vx: float
    vy: float
    vz: float
    range: float
    damage: float = 0.0
    radius: float = 0.05
    height: float = 0.0  # 0 より大きければ円柱（竜巻）。y から y + height まで
    pierce: bool = False  # 的を通り抜けるか
    tick: float = 0.0  # 通り抜ける場合、同じ的に再び当たるまでの間隔 [s]
    traveled: float = 0.0
    age: float = 0.0
    alive: bool = True
    px: float = 0.0  # 1フレーム前の位置（速い弾の当たり判定に使う）
    py: float = 0.0
    pz: float = 0.0
    hit_times: dict = field(default_factory=dict)  # 的の番号 -> 最後に当たった age
    owner: int = -1  # 撃った人の番号（自分には当たらない）
    power: bool = False  # 必殺技で強くなった弾

    def __post_init__(self):
        self.px, self.py, self.pz = self.x, self.y, self.z

    @property
    def is_column(self):
        return self.height > 0.0

    def update(self, dt, boxes=()):
        self.px, self.py, self.pz = self.x, self.y, self.z
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        self.age += dt
        self.traveled += math.sqrt(self.vx ** 2 + self.vy ** 2 + self.vz ** 2) * dt
        if self.traveled >= self.range or (not self.is_column and self.y <= 0.0):
            self.alive = False
            return
        cy = self.y + self.height / 2  # 竜巻は真ん中の高さで箱と判定する
        for b in boxes:
            if b.min_x <= self.x <= b.max_x and b.min_y <= cy <= b.max_y and b.min_z <= self.z <= b.max_z:
                self.alive = False
                return

    def can_hit(self, target_id):
        """通り抜ける弾が、この的にまた当たってよいか"""
        last = self.hit_times.get(target_id)
        return last is None or self.age - last >= self.tick


def update_projectiles(projectiles, dt, boxes=()):
    """動かして、消えたものを取り除いたリストを返す。"""
    for p in projectiles:
        p.update(dt, boxes)
    return [p for p in projectiles if p.alive]
