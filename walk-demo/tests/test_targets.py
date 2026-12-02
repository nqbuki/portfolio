import math

import pytest

import config
from game.character import Character
from game.projectiles import Projectile, update_projectiles
from game.targets import Arena, Target, column_hits, make_targets, segment_hits, sphere_hits
from input.base import InputState

DT = 1.0 / 60.0


def dummy(x=0.0, z=2.0, tid=0):
    return Target(tid, "dummy", x, z, config.DUMMY_RADIUS, config.DUMMY_HEIGHT, config.DUMMY_HP)


def step(ch, arena, inp, seconds, projectiles=None):
    projectiles = projectiles if projectiles is not None else []
    for _ in range(round(seconds / DT)):
        ch.update(inp, DT)
        projectiles = update_projectiles(projectiles + ch.combat.spawned, DT)
        arena.update(DT, ch.combat, ch, projectiles)
        projectiles = [p for p in projectiles if p.alive]
        inp = InputState()
    return projectiles


# ---------------------------------------------------------------- 判定の形
def test_shapes():
    t = dummy(0.0, 0.0)
    assert sphere_hits(0.5, 1.0, 0.0, 0.3, t) and not sphere_hits(0.7, 1.0, 0.0, 0.3, t)
    assert not sphere_hits(0.0, 2.2, 0.0, 0.3, t)  # 頭より上
    # 速い弾が1フレームで的を通り過ぎても当たる
    assert segment_hits((0.0, 1.0, -3.0), (0.0, 1.0, 3.0), 0.05, t)
    assert not segment_hits((1.0, 1.0, -3.0), (1.0, 1.0, 3.0), 0.05, t)
    col = Projectile("tornado", 0.8, 0.0, 0.0, 0, 0, 0, 10, radius=0.6, height=2.0)
    assert column_hits(col, t)


# ---------------------------------------------------------------- 的
def test_target_hp_down_and_respawn():
    t = dummy()
    assert t.hit(60, 0, 1) and t.hp == 40 and t.flash > 0
    t.hit(60, 0, 1)
    assert t.hp == 0 and not t.standing
    assert not t.hit(10, 0, 1)  # 倒れている間は当たらない
    for _ in range(round(config.TARGET_RESPAWN_TIME / DT) + 1):
        t.update(DT)
    assert t.standing and t.hp == config.DUMMY_HP


def test_target_tilts_and_recovers():
    t = dummy()
    t.hit(10, 0.0, 1.0)
    for _ in range(5):
        t.update(DT)
    assert t.tilt_z > 0.05  # 攻撃の向き（+Z）に傾く
    for _ in range(300):
        t.update(DT)
    assert abs(t.tilt_z) < 1e-3


def test_dancer_never_falls():
    (t,) = make_targets([], (2.0, 5.0))
    for _ in range(50):
        t.hit(100, 1, 0)
    assert t.kind == "dancer" and t.standing


# ---------------------------------------------------------------- 攻撃ごと
def test_punch_hits_once_per_attack():
    ch, arena = Character(), Arena([dummy(0.0, 0.8)])
    step(ch, arena, InputState(attack=True), config.ACTION_TIME["punch_jab"])
    t = arena.targets[0]
    assert t.hp == config.DUMMY_HP - config.MELEE["punch_jab"]["damage"]
    assert len(arena.popups) == 1


def test_melee_misses_target_behind():
    ch, arena = Character(), Arena([dummy(0.0, -0.8)])
    step(ch, arena, InputState(attack=True), config.ACTION_TIME["punch_jab"])
    assert arena.targets[0].hp == config.DUMMY_HP


def test_hitbox_only_during_window():
    ch = Character()
    ch.update(InputState(weapon_select=config.WEAPONS.index("sword")), DT)
    ch.update(InputState(attack=True), DT)
    seen = []
    for _ in range(round(config.ACTION_TIME["sword_attack"] / DT)):
        ch.update(InputState(), DT)
        seen.append(ch.combat.hitbox is not None)
    spec = config.MELEE["sword_attack"]
    first = seen.index(True) * DT
    assert first == pytest.approx(spec["start"], abs=2 * DT)
    assert sum(seen) * DT == pytest.approx(spec["end"] - spec["start"], abs=3 * DT)


def test_bullet_hits_and_disappears():
    ch, arena = Character(), Arena([dummy(0.0, 6.0)])
    ch.update(InputState(weapon_select=config.WEAPONS.index("pistol")), DT)
    ps = step(ch, arena, InputState(attack=True), 0.6)
    assert arena.targets[0].hp == config.DUMMY_HP - config.PROJECTILES["pistol"]["damage"]
    assert ps == []


def test_tornado_pierces_and_ticks():
    ch, arena = Character(), Arena([dummy(0.0, 2.5, 0), dummy(0.0, 4.0, 1)])
    ch.update(InputState(weapon_select=config.WEAPONS.index("spell")), DT)
    step(ch, arena, InputState(), config.ACTION_TIME["spell_enter"])
    step(ch, arena, InputState(attack=True), 3.0)
    spec = config.PROJECTILES["tornado"]
    for t in arena.targets:  # 両方に、何度も当たる
        assert t.hp <= config.DUMMY_HP - 2 * spec["damage"]


# ---------------------------------------------------------------- 魔法：MP・間隔・魔法陣
def ready_spell():
    ch = Character()
    ch.update(InputState(weapon_select=config.WEAPONS.index("spell")), DT)
    for _ in range(round(config.ACTION_TIME["spell_enter"] / DT)):
        ch.update(InputState(), DT)
    return ch


def test_spell_uses_mp_and_shows_circle():
    ch = ready_spell()
    ch.update(InputState(attack=True), DT)
    c = ch.combat
    assert c.action == "spell_shoot"
    assert c.mp == pytest.approx(config.MP_MAX - config.SPELL_MP_COST, abs=0.5)
    mc = c.magic_circle
    assert mc is not None and mc["z"] > ch.z + 0.5 and mc["y"] > 1.0  # 目の前
    spawned = []
    for _ in range(30):
        ch.update(InputState(), DT)
        spawned += c.spawned
    (p,) = spawned
    assert p.kind == "tornado" and p.pierce and math.isclose(p.x, mc["x"]) and math.isclose(p.z, mc["z"])
    assert p.y == ch.y  # 魔法陣の真下の地面から


def test_spell_interval_and_mp_shortage():
    ch = ready_spell()
    c = ch.combat
    ch.update(InputState(attack=True), DT)
    for _ in range(round(config.ACTION_TIME["spell_shoot"] / DT)):
        ch.update(InputState(), DT)
    ch.update(InputState(attack=True), DT)  # 間隔が終わっていない
    assert c.action is None and c.notice[0].startswith("WAIT")
    c.spell_cooldown = 0.0
    c.mp = config.SPELL_MP_COST - 1
    ch.update(InputState(attack=True), DT)  # MP が足りない
    assert c.action is None and c.notice[0] == "NOT ENOUGH MP"


def test_mp_regenerates():
    ch = ready_spell()
    ch.combat.mp = 0.0
    for _ in range(60):
        ch.update(InputState(), DT)
    assert ch.combat.mp == pytest.approx(config.MP_REGEN, abs=0.5)
