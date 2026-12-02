import math

import pytest

from game.retarget import q_axis_angle, q_conj, q_mul, q_rotate
from input.imu_udp import MahonyFilter

UP = (0.0, 0.0, 1.0)
DIP = math.radians(49)  # 日本の地磁気の伏角（下向き）
FIELD = (0.45 * math.cos(DIP), 0.0, -0.45 * math.sin(DIP))  # 世界の座標（X が磁北）


def readings(q):
    """センサーの向き q のとき、静止したセンサーが測る (加速度, 地磁気)"""
    inv = q_conj(q)
    return q_rotate(inv, UP), q_rotate(inv, FIELD)


TRUE = q_mul(q_axis_angle((0.0, 0.0, 1.0), math.radians(130)), q_axis_angle((1.0, 0.0, 0.0), math.radians(-35)))


def same_rotation(a, b):
    return all(q_rotate(a, v) == pytest.approx(q_rotate(b, v), abs=1e-3) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))


def heading_error_deg(f):
    fwd = q_rotate(f.q, (1.0, 0.0, 0.0))
    want = q_rotate(TRUE, (1.0, 0.0, 0.0))
    return (math.degrees(math.atan2(fwd[1], fwd[0]) - math.atan2(want[1], want[0])) + 180) % 360 - 180


def test_reset_with_mag_finds_the_full_orientation():
    f = MahonyFilter()
    f.reset_tilt(*readings(TRUE))
    assert same_rotation(f.q, TRUE)


def test_mag_corrects_heading_drift():
    f = MahonyFilter()
    acc, mag = readings(TRUE)
    f.reset_tilt(acc, mag)
    f.q = q_mul(q_axis_angle(UP, math.radians(60)), f.q)  # 方位だけ 60 度ずれた
    for _ in range(1500):  # 100Hz で 15 秒
        f.update(acc, (0.0, 0.0, 0.0), 0.01, mag)
    assert abs(heading_error_deg(f)) < 2.0
    assert q_rotate(f.q, acc) == pytest.approx(UP, abs=1e-3)  # 傾きは変わらない


def test_without_mag_heading_stays():
    f = MahonyFilter()
    acc, mag = readings(TRUE)
    f.reset_tilt(acc, mag)
    f.q = q_mul(q_axis_angle(UP, math.radians(60)), f.q)
    for _ in range(500):
        f.update(acc, (0.0, 0.0, 0.0), 0.01)
    assert heading_error_deg(f) == pytest.approx(60, abs=0.5)
