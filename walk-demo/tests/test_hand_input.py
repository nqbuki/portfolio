import time

import pytest

from game.combat import Combat
from game.retarget import IDENTITY
from input.base import InputState
from input.hand import HandInput


class Inner:
    keys = {"hand_calibrate": []}

    def poll(self):
        return InputState()


def receiving(h, on=True):
    """受信中とみなす（on=False：届いていない）"""
    h.imu.count = 1 if on else 0
    h.imu.last_time = time.monotonic() + 3600 if on else 0.0


@pytest.fixture
def hand():
    h = HandInput(Inner(), {"right": 0, "left": 0})  # 空いているポートで受け取る（届くものは無い）
    for x in h.hands.values():
        x.motion.cal.set_rest(IDENTITY)
        x.motion.cal.forward = (1.0, 0.0, 0.0)
        receiving(x)
    yield h
    h.close()


def active_sides(h):
    return [x.side for x in h.active]


def test_each_attack_uses_the_hand_of_the_animation(hand):
    c = Combat()
    hand.bind(c)
    assert active_sides(hand) == ["left"]  # ジャブは左手
    assert hand.hands["left"].motion.expected == "thrust" and hand.hands["right"].motion.expected is None
    c.last_punch, c.action = "punch_jab", "punch_jab"
    hand.bind(c)
    assert active_sides(hand) == ["right"]  # ストレートは右手
    c.weapon, c.action, c.last_punch = "sword", None, None
    hand.bind(c)
    assert active_sides(hand) == ["right"]
    c.weapon = "spell"
    hand.bind(c)
    assert active_sides(hand) == ["left"]
    c.weapon = "kick"
    hand.bind(c)
    assert sorted(active_sides(hand)) == ["left", "right"]  # キックはどちらでも


def test_only_one_sensor_does_everything(hand):
    receiving(hand.hands["left"], False)
    c = Combat()
    hand.bind(c)  # ジャブ（本当は左手）
    assert active_sides(hand) == ["right"]
    assert hand.guide()["sensors"] == {"右手": True, "左手": False}


def test_switching_from_sword_to_pistol_does_not_crash(hand):
    c = Combat()
    c.weapon = "sword"
    hand.bind(c)
    c.weapon = "pistol"  # bind のあと、同じフレームの中で武器が替わる
    assert hand.guide()["steps"] is not None  # まだ前のフレームの案内（次のフレームで替わる）
    hand.bind(c)
    info = hand.guide()
    assert info["name"] == "撃つ" and info["steps"] is None and info["hand"] == "右手"


def test_spell_is_not_recognized_while_waiting(hand):
    c = Combat()
    c.weapon = "spell"
    c.spell_cooldown = 1.0
    hand.bind(c)
    assert hand.hands["left"].motion.expected is None
    assert hand.guide()["waiting"]
    c.spell_cooldown = 0.0
    hand.bind(c)
    assert hand.hands["left"].motion.expected == "circle"


def test_hit_while_idle_attacks_only_once(hand):
    hand.bind(Combat())
    hand.hands["left"].motion.pending = 1
    assert hand.poll().attack
    assert not hand.poll().attack  # 待っていなければ1回だけ


def test_hit_during_attack_is_held_until_next_attack_starts(hand):
    c = Combat()
    c.action, c.action_time = "punch_jab", 0.5  # 前の攻撃の途中
    hand.bind(c)
    hand.hands["right"].motion.pending = 1
    assert hand.poll().attack
    assert hand.poll().attack  # 終わるまで出し続ける
    c.action_started = "punch_cross"  # 次の攻撃が始まった
    assert not hand.poll().attack
