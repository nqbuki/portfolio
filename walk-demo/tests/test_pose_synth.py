import math

import pytest

from game.pose_synth import curl_fingers, model_axes, rotate_subtree

# 3つの骨がまっすぐ下に並んだ脚：0 腰 -> 1 もも（y=1）-> 2 すね（y=0）
PARENTS = [-1, 0, 1]
IDQ = (0.0, 0.0, 0.0, 1.0)


def leg():
    return [((0.0, 2.0, 0.0), IDQ, (1, 1, 1)), ((0.0, 1.0, 0.0), IDQ, (1, 1, 1)), ((0.0, 0.0, 0.0), IDQ, (1, 1, 1))]


def test_rotate_subtree_moves_children_around_joint():
    pose = leg()
    right = model_axes(0.0)["right"]  # (-1, 0, 0)
    rotate_subtree(pose, [1, 2], 1, right, math.radians(90))  # ももを前へ 90 度
    assert pose[1][0] == pytest.approx((0.0, 1.0, 0.0))  # 関節は動かない
    assert pose[2][0] == pytest.approx((0.0, 1.0, 1.0), abs=1e-9)  # すねは前（+Z）へ
    assert pose[0][0] == pytest.approx((0.0, 2.0, 0.0))  # 親は動かない


def test_model_axes_follow_yaw_offset():
    assert model_axes(0.0)["fwd"] == pytest.approx((0.0, 0.0, 1.0))
    assert model_axes(180.0)["fwd"] == pytest.approx((0.0, 0.0, -1.0), abs=1e-9)


def test_curl_fingers_bends_each_joint():
    pose = {0: ((0.0, 0.0, 0.0), IDQ, (1, 1, 1)), 1: ((0.0, 0.0, 1.0), IDQ, (1, 1, 1)),
            2: ((0.0, 0.0, 2.0), IDQ, (1, 1, 1))}
    curl_fingers(pose, [([0, 1], [2])], (1.0, 0.0, 0.0), (90.0, 0.0))
    assert pose[2][0] == pytest.approx((0.0, -2.0, 0.0), abs=1e-9)  # 付け根で 90 度曲がって下を向く
