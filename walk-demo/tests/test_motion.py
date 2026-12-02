import math

import pytest

from game.combat import Combat
from game.motion import DETECTORS, SWING_PATHS, MotionRecognizer, Sample, expected_action, motion_info, swing_path
from game.retarget import IDENTITY, q_axis_angle, q_between, q_conj, q_mul, q_rotate

DT = 0.01


def recognizer(side="right", action=None):
    r = MotionRecognizer(side)
    r.path = swing_path(action, side) if action else None
    r.cal.set_rest(IDENTITY)
    r.cal.forward = (1.0, 0.0, 0.0)  # 体の前は世界の +X、左は +Y
    return r


def path(points, seconds, w=300.0, start=0.0, acc=(0.0, 0.0, 0.0)):
    """(az, el) の点を順に、seconds 秒かけて直線でつないだサンプル"""
    out = []
    n = round(seconds / DT)
    segs = len(points) - 1
    for i in range(n + 1):
        k = i / n * segs
        j = min(int(k), segs - 1)
        f = k - j
        az = points[j][0] + (points[j + 1][0] - points[j][0]) * f
        el = points[j][1] + (points[j + 1][1] - points[j][1]) * f
        out.append(Sample(start + i * DT, az, el, *acc, w))
    return out


def detects(r, shape, samples):
    hits = 0
    for s in samples:
        r.add(s)
        if DETECTORS[shape](r, list(r.history)):
            hits += 1
    return hits > 0


@pytest.mark.parametrize("action", sorted(SWING_PATHS))
def test_sword_swings_follow_the_animation_path(action):
    assert detects(recognizer(action=action), "swing", path(SWING_PATHS[action], 0.45))


@pytest.mark.parametrize("action", sorted(SWING_PATHS))
def test_sword_swing_the_other_way_is_not_found(action):
    assert not detects(recognizer(action=action), "swing", path(SWING_PATHS[action][::-1], 0.45))


def test_sword_swing_must_be_big_enough():
    p = SWING_PATHS["sword_slash"]
    half = [p[0], ((p[0][0] + p[-1][0]) / 2, (p[0][1] + p[-1][1]) / 2)]  # 半分しか振らない
    assert not detects(recognizer(action="sword_slash"), "swing", path(half, 0.3))


def test_sword_swing_in_another_direction_is_not_found():
    # 袈裟斬り（右上 -> 左下）を待っているときに、横振り（左 -> 右）をしても出ない
    assert not detects(recognizer(action="sword_attack"), "swing", path(SWING_PATHS["sword_slash"], 0.45))


def test_slow_swing_is_not_found():
    assert not detects(recognizer(action="sword_leap"), "swing", path(SWING_PATHS["sword_leap"], 0.45, w=50.0))


def test_swing_for_left_hand_is_mirrored():
    left = swing_path("sword_slash", "left")
    assert left[0][0] == -SWING_PATHS["sword_slash"][0][0]
    assert detects(recognizer("left", "sword_slash"), "swing", path(left, 0.45))
    assert not detects(recognizer("left", "sword_slash"), "swing", path(SWING_PATHS["sword_slash"], 0.45))


def test_thrust():
    r = recognizer()
    still = path([(0, 0), (0, 0)], 0.2, w=10.0)
    punch = path([(0, 0), (0, 0)], 0.05, w=10.0, start=0.21, acc=(2.0, 0.1, 0.2))
    assert detects(r, "thrust", still + punch)
    side_push = path([(0, 0), (0, 0)], 0.05, w=10.0, start=0.21, acc=(0.3, 2.0, 0.0))
    assert not detects(recognizer(), "thrust", still + side_push)
    weak = path([(0, 0), (0, 0)], 0.05, w=10.0, start=0.21, acc=(1.0, 0.0, 0.0))  # 小さい突きでは出ない
    assert not detects(recognizer(), "thrust", still + weak)


def test_flick_needs_aim_first():
    aim = path([(5, 0), (5, 0)], 0.3, w=20.0)
    flick = path([(5, 0), (5, 25)], 0.1, w=200.0, start=0.31)
    assert detects(recognizer(), "flick", aim + flick)
    low = path([(5, -70), (5, -70)], 0.3, w=20.0)  # 腕を下ろしたまま上へ振っても撃たない
    assert not detects(recognizer(), "flick", low + path([(5, -70), (5, -45)], 0.1, start=0.31))


def test_circle():
    pts = [(30 * math.cos(a), 10 + 30 * math.sin(a)) for a in [i * math.pi / 8 for i in range(17)]]
    assert detects(recognizer(), "circle", path(pts, 1.2))
    assert not detects(recognizer(), "circle", path([(-40, 0), (40, 0), (-40, 0)], 1.2))  # 往復は円ではない


def test_feed_end_to_end_with_sensor_orientation():
    """センサーの向き（四元数）から：腕を上げてから振り下ろすと合う"""
    r = MotionRecognizer()
    mount = q_axis_angle((0.0, 1.0, 0.0), math.radians(40))
    r.cal.set_rest(mount)
    raise_fwd = q_mul(q_between((0, 0, -1), (1, 0, 0)), mount)
    assert r.cal.set_forward(raise_fwd)
    r.expected, r.path = "swing", swing_path("sword_leap")
    hit = False
    for i in range(41):  # 腕を上 75 度から下 -65 度へ 0.4 秒で（跳び斬り）
        el = math.radians(75 - 140 * i / 40)
        arm = (math.cos(el), 0.0, math.sin(el))
        q = q_mul(q_between((0, 0, -1), arm), mount)
        acc = q_rotate(q_conj(q), (0.0, 0.0, 1.0))  # 重力だけ（センサーの座標）
        hit |= r.feed(acc, (0.0, 300.0, 0.0), i * DT, q)
    assert hit and r.take() and not r.take()


def test_expected_action_follows_combo():
    c = Combat()
    assert expected_action(c, 1.0) == ("punch_jab", (0, 2))
    c.last_punch, c.action = "punch_jab", "punch_jab"
    assert expected_action(c, 1.0) == ("punch_cross", (1, 2))
    c.action, c.since_action = None, 2.0  # 間が空いたら最初から
    assert expected_action(c, 1.0)[0] == "punch_jab"
    c.weapon = "spell"
    assert expected_action(c, 1.0) == ("spell_shoot", None)


def test_motion_info_mirrors_text_for_left_hand():
    assert motion_info("sword_attack")[1] == "右上から左下へ斜めに振る"
    assert motion_info("sword_attack", "left")[1] == "左上から右下へ斜めに振る"


def test_small_circle_is_not_found():
    pts = [(12 * math.cos(a), 10 + 12 * math.sin(a)) for a in [i * math.pi / 8 for i in range(17)]]
    assert not detects(recognizer(), "circle", path(pts, 1.2))
