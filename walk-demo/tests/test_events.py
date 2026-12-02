"""効果音のもとになる出来事（events）が正しく出るか"""
import config
from game.character import Character
from game.targets import Arena, Target
from input.base import InputState

DT = 1.0 / 60.0


def collect(ch, inp, seconds, arena=None):
    ev = []
    for _ in range(round(seconds / DT)):
        ch.update(inp, DT)
        ev += ch.events
        if arena is not None:
            arena.update(DT, ch.combat, ch, [])
            ev += arena.events
        inp = InputState(move_x=inp.move_x, move_z=inp.move_z, run=inp.run)  # 押した瞬間のものは1回だけ
    return ev


def names(ev):
    return [e[0] for e in ev]


def test_footsteps_follow_distance():
    ch = Character()
    ev = collect(ch, InputState(move_z=1.0), 3.0)
    steps = names(ev).count("step")
    expected = ch.z / config.FOOTSTEP_DISTANCE["walk"]
    assert abs(steps - expected) <= 1.5
    run = Character()
    ev = collect(run, InputState(move_z=1.0, run=True), 3.0)
    assert names(ev).count("step") < run.z / config.FOOTSTEP_DISTANCE["walk"]  # 走りは歩幅が広い
    assert collect(Character(), InputState(), 1.0) == []  # 止まっていれば何も鳴らない


def test_jump_and_land_events():
    ev = names(collect(Character(), InputState(jump=True), 1.0))
    assert ev.count("jump") == 1 and ev.count("land") == 1 and ev.index("jump") < ev.index("land")


def test_weapon_attack_and_reload_events():
    ch = Character()
    ev = collect(ch, InputState(weapon_select=config.WEAPONS.index("pistol")), 0.1)
    assert ("weapon", "pistol") in ev
    ev = collect(ch, InputState(attack=True), 0.5)
    assert ("action", "pistol_shoot") in ev and ("shot", "pistol") in ev
    ev = collect(ch, InputState(reload=True), config.ACTION_TIME["pistol_reload"] + 0.1)
    assert ("action", "pistol_reload") in ev and ("reload_done",) in ev


def test_spell_error_event():
    ch = Character()
    collect(ch, InputState(weapon_select=config.WEAPONS.index("spell")), config.ACTION_TIME["spell_enter"] + 0.1)
    ch.combat.mp = 0.0
    ev = collect(ch, InputState(attack=True), 0.1)
    assert ("error",) in ev


def test_hit_down_and_up_events():
    t = Target(0, "dummy", 0.0, 0.8, 0.3, 1.7, max_hp=5.0)
    arena = Arena([t])
    ev = collect(Character(), InputState(attack=True), config.ACTION_TIME["punch_jab"], arena)
    assert ("hit", "punch_jab", "dummy") in ev and ("down",) in ev
    ev = []
    for _ in range(round((config.TARGET_RESPAWN_TIME + 0.1) / DT)):
        arena.update(DT, Character().combat, Character(), [])
        ev += arena.events
    assert ("up",) in ev


def test_dance_toggle_event():
    ev = collect(Character(), InputState(dance=True), 0.1)
    assert ("dance", True) in ev
