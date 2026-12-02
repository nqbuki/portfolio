import math

import pytest

from game.arm_pose import ArmCalibration, apply_arm
from game.pose_synth import model_axes
from game.retarget import IDENTITY, q_axis_angle, q_between, q_mul, q_rotate
from input.imu_udp import MahonyFilter

# センサーの付け方（センサーの座標 -> 腕の座標）。わざと半端な向きにしておく
MOUNT = q_mul(q_axis_angle((0.0, 1.0, 0.0), math.radians(70)), q_axis_angle((1.0, 0.0, 0.0), math.radians(-25)))
HEADING = math.radians(130)  # 体の前が世界の座標でどちらを向いているか（センサーは知らない）
FWD_W = (math.cos(HEADING), math.sin(HEADING), 0.0)
LEFT_W = (-math.sin(HEADING), math.cos(HEADING), 0.0)


def sensor_q(arm_rot):
    """腕を下ろした姿勢から arm_rot（世界の座標）だけ回したときのセンサーの向き"""
    rest_arm = q_axis_angle((0.0, 0.0, 1.0), HEADING)
    return q_mul(q_mul(arm_rot, rest_arm), MOUNT)


def raise_toward(direction):
    return q_between((0.0, 0.0, -1.0), direction)


def calibrated():
    cal = ArmCalibration()
    cal.set_rest(sensor_q(IDENTITY))
    assert cal.set_forward(sensor_q(raise_toward(FWD_W)))
    return cal


def arm_direction_in_model(cal, q, mirror=False):
    axes = model_axes(0.0)
    axis, angle = cal.delta_model(q, axes, mirror)
    down = (0.0, -1.0, 0.0)
    return down if axis is None else q_rotate(q_axis_angle(axis, angle), down)


def test_forward_is_found_from_raised_arm():
    cal = calibrated()
    assert cal.forward == pytest.approx(FWD_W, abs=1e-6)


def test_forward_needs_arm_lifted():
    cal = ArmCalibration()
    cal.set_rest(sensor_q(IDENTITY))
    assert not cal.set_forward(sensor_q(IDENTITY))
    assert not cal.ready


@pytest.mark.parametrize("world_dir, model_dir", [
    (FWD_W, (0.0, 0.0, 1.0)),  # 前に上げる -> モデルの前（+Z）
    (tuple(-c for c in LEFT_W), (-1.0, 0.0, 0.0)),  # 右に上げる -> モデルの右（-X）
    ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),  # 真上
])
def test_arm_follows_sensor(world_dir, model_dir):
    cal = calibrated()
    got = arm_direction_in_model(cal, sensor_q(raise_toward(world_dir)))
    assert got == pytest.approx(model_dir, abs=1e-6)


def test_mirror_swaps_left_and_right():
    cal = calibrated()
    right = tuple(-c for c in LEFT_W)
    assert arm_direction_in_model(cal, sensor_q(raise_toward(right)), mirror=True) == pytest.approx((1.0, 0.0, 0.0), abs=1e-6)
    assert arm_direction_in_model(cal, sensor_q(raise_toward(FWD_W)), mirror=True) == pytest.approx((0.0, 0.0, 1.0), abs=1e-6)


def test_twist_is_kept():
    """腕のねじれ（前腕まわりの回転）も伝わる"""
    cal = calibrated()
    axis, angle = cal.delta_model(sensor_q(q_axis_angle((0.0, 0.0, 1.0), math.radians(40))), model_axes(0.0))
    assert axis == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)
    assert math.degrees(angle) == pytest.approx(40)


def test_apply_arm_rotates_around_shoulder():
    idq = (0.0, 0.0, 0.0, 1.0)
    pose = [((0.0, 1.5, 0.0), idq, (1, 1, 1)), ((0.0, 1.2, 0.0), idq, (1, 1, 1)), ((0.0, 0.9, 0.0), idq, (1, 1, 1))]
    apply_arm(pose, [0, 1, 2], 0, (1.0, 0.0, 0.0), math.radians(-90))  # 下ろした腕を前へ
    assert pose[0][0] == pytest.approx((0.0, 1.5, 0.0))
    assert pose[2][0] == pytest.approx((0.0, 1.5, 0.6), abs=1e-9)


def test_mahony_finds_tilt_from_gravity():
    f = MahonyFilter()
    f.reset_tilt((0.0, 0.0, 1.0))  # 平らに置いたと思っている
    tilted = (math.sin(math.radians(30)), 0.0, math.cos(math.radians(30)))  # 本当は 30 度傾いている
    for _ in range(1000):  # 100Hz で 10 秒
        f.update(tilted, (0.0, 0.0, 0.0), 0.01)
    assert q_rotate(f.q, tilted) == pytest.approx((0.0, 0.0, 1.0), abs=1e-3)


def test_mahony_integrates_gyro():
    f = MahonyFilter()
    f.reset_tilt((0.0, 0.0, 1.0))
    for _ in range(100):  # Z まわりに 90 度/秒 で 1 秒
        f.update((0.0, 0.0, 1.0), (0.0, 0.0, math.radians(90)), 0.01)
    assert q_rotate(f.q, (1.0, 0.0, 0.0)) == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)
