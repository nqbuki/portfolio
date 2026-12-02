import math

import pytest

from game.head_pose import HeadCalibration, head_turn
from game.retarget import q_axis_angle, q_mul

# センサーの付け方（センサーの座標 -> 頭の座標）。わざと半端な向きにしておく
MOUNT = q_mul(q_axis_angle((1.0, 0.0, 0.0), math.radians(100)), q_axis_angle((0.0, 0.0, 1.0), math.radians(35)))
HEADING = math.radians(-60)  # 正面を向いたとき、顔が世界の座標でどちらを向いているか
LEFT_W = (-math.sin(HEADING), math.cos(HEADING), 0.0)
UP = (0.0, 0.0, 1.0)


def sensor_q(head_rot):
    """正面を向いた姿勢から head_rot（世界の座標）だけ頭を回したときのセンサーの向き"""
    return q_mul(q_mul(head_rot, q_axis_angle(UP, HEADING)), MOUNT)


def turn(deg):  # 左を向くと +
    return q_axis_angle(UP, math.radians(deg))


def look_down(deg):
    return q_axis_angle(LEFT_W, math.radians(deg))


def calibrated():
    cal = HeadCalibration()
    cal.set_rest(sensor_q(turn(0)))
    return cal


@pytest.mark.parametrize("deg", [0, 40, -25, 170, -170])
def test_yaw(deg):
    assert calibrated().yaw(sensor_q(turn(deg))) == pytest.approx(deg, abs=1e-6)


def test_looking_down_does_not_turn():
    assert calibrated().yaw(sensor_q(look_down(30))) == pytest.approx(0, abs=1e-6)


def test_turn_while_looking_down():
    """下を向いたまま首ごと横を向いても、左右の向きだけが出る"""
    assert calibrated().yaw(sensor_q(q_mul(turn(30), look_down(20)))) == pytest.approx(30, abs=1e-6)


def test_head_turn():
    assert head_turn(5) == 0.0  # 正面のゆらぎは無視
    assert head_turn(40) == 1.0  # 左へ大きく向くと、いちばん速く左へ回る
    assert head_turn(-19) == pytest.approx(-0.5)
