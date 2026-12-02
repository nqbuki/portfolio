import pytest

import config
from game.character import Character
from game.fight import FIGHT, Fighter, Match
from game.stage import FIGHT_STAGES, spawn_points, stage_boxes
from input.base import InputState

DT = 1.0 / 60.0


@pytest.mark.parametrize("stage", FIGHT_STAGES + ["training"])
def test_spawns_are_free_and_walls_hold(stage):
    boxes = stage_boxes(stage)
    for x, z, _yaw in spawn_points(stage):
        assert not any(b.min_x <= x <= b.max_x and b.min_z <= z <= b.max_z for b in boxes)
    ch = Character(boxes, start=(spawn_points(stage)[0][0], 0.0, spawn_points(stage)[0][1]))
    for _ in range(int(12 / DT)):  # 12 秒走り続けても外に出ない
        ch.update(InputState(move_z=-1.0, run=True), DT)
    assert abs(ch.z) < 16.0 and abs(ch.x) < 16.0


def training_match():
    boxes = stage_boxes("training")
    a, b = spawn_points("training")
    you = Fighter(0, "YOU", Character(boxes, owner=0))
    bag = Fighter(1, "SANDBAG", Character(boxes, owner=1), is_cpu=True)
    return Match([you, bag], training=True, spawns=[a, b])


def face(m):
    you, bag = m.fighters
    you.ch.place(0.0, 0.0, 0.0)
    bag.ch.place(0.0, 0.9, 180.0)


def run(m, seconds, first=None):
    you, bag = m.fighters
    for i in range(round(seconds / DT)):
        inp = m.filter_input(you, first if (i == 0 and first) else InputState())
        you.ch.update(inp, DT, 0.0, target=(bag.x, bag.z))
        bag.ch.update(InputState(), DT, 0.0, target=(you.x, you.z))
        m.update(DT, [])


def test_training_has_no_rounds_or_timer():
    m = training_match()
    assert m.phase == FIGHT and m.controls_enabled and m.message == ""
    run(m, 1.0)
    assert m.timer == config.ROUND_TIME


def test_training_combo_and_total():
    m = training_match()
    face(m)
    run(m, config.ACTION_TIME["punch_jab"], InputState(attack=True))
    run(m, config.ACTION_TIME["punch_cross"], InputState(attack=True))
    jab, cross = config.MELEE["punch_jab"]["damage"], config.MELEE["punch_cross"]["damage"]
    assert m.combo_hits == 2 and m.combo_damage == pytest.approx(jab + cross)
    assert m.total_damage == pytest.approx(jab + cross)
    run(m, 2.0)
    assert m.combo_hits == 0  # 間が空くとコンボは切れる（合計は残る）
    assert m.total_damage == pytest.approx(jab + cross)


def test_sandbag_refills_and_revives():
    m = training_match()
    face(m)
    bag = m.fighters[1]
    run(m, config.ACTION_TIME["punch_jab"], InputState(attack=True))
    assert bag.hp < config.FIGHTER_HP
    run(m, config.TRAINING["refill_time"] + 0.1)
    assert bag.hp == config.FIGHTER_HP  # しばらく攻撃しないと全回復
    face(m)  # 1回目のパンチで飛ばされたので向かい合わせに戻す
    bag.hp, bag.since_hit = 1.0, 0.0
    run(m, config.ACTION_TIME["punch_jab"], InputState(attack=True))
    assert bag.ch.knocked_out and m.phase == FIGHT  # 倒れても試合は終わらない
    run(m, config.TRAINING["revive_time"] + 0.1)
    assert not bag.ch.knocked_out and bag.hp == config.FIGHTER_HP


def test_characters_config_is_consistent():
    ids = [c["id"] for c in config.CHARACTERS]
    assert len(ids) == len(set(ids))
    assert config.PLAYER_CHARACTER in ids and config.CPU_CHARACTER in ids and config.TRAINING_SANDBAG in ids
    from game.rigs import RIGS
    for c in config.CHARACTERS:
        assert c.get("rig", "rigify") in RIGS
