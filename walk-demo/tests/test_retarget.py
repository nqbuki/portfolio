import math

import pytest

from game.retarget import IDENTITY, q_mul, q_rotate, retarget


def q_axis(axis, deg):
    a = math.radians(deg) / 2
    s = math.sin(a)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(a))


ONE = (1.0, 1.0, 1.0)

# 元：腰(高さ1) -> 上腕(左へ0.5) -> 前腕(さらに0.5)
SRC_BIND = [((0, 1, 0), IDENTITY, ONE), ((0.5, 1, 0), IDENTITY, ONE), ((1.0, 1, 0), IDENTITY, ONE)]
# 自分：根元(0) -> 腰(高さ2) -> 上腕(1.0) -> 前腕(さらに1.0)。体格は2倍、基本姿勢の回転も違う
TB_ROT = q_axis((0, 0, 1), 30)
TGT_BIND = [((0, 0, 0), IDENTITY, ONE), ((0, 2, 0), TB_ROT, ONE), ((1, 2, 0), TB_ROT, ONE), ((2, 2, 0), TB_ROT, ONE)]
TGT_PARENTS = [-1, 0, 1, 2]
MAP = {1: 0, 2: 1, 3: 2}


def approx(a, b):
    assert a == pytest.approx(b, abs=1e-6)


def test_bind_pose_maps_to_bind_pose():
    (out,) = retarget(SRC_BIND, [SRC_BIND], TGT_BIND, TGT_PARENTS, MAP)
    for (t, q, _), (bt, bq, _) in zip(out, TGT_BIND):
        approx(t, bt)
        approx(q, bq)


def test_rotation_and_positions_follow_source():
    up = q_axis((0, 0, 1), 90)  # 上腕を90度上げる（左へ伸びていた腕が上を向く）
    frame = [SRC_BIND[0], ((0.5, 1, 0), up, ONE), ((0.5, 1.5, 0), up, ONE)]
    (out,) = retarget(SRC_BIND, [frame], TGT_BIND, TGT_PARENTS, MAP)
    approx(out[2][0], (1, 2, 0))  # 肩の位置は変わらない
    approx(out[3][0], (1, 3, 0))  # 前腕の付け根は肩の真上（自分の骨の長さ 1.0）
    approx(out[3][1], q_mul(up, TB_ROT))  # 回転は「回った分 x 自分の基本姿勢」
    approx(q_rotate(out[2][1], (1, 0, 0)), q_rotate(q_mul(up, TB_ROT), (1, 0, 0)))


def test_hips_motion_scaled_by_body_size():
    frame = [((0.1, 0.9, 0), IDENTITY, ONE), SRC_BIND[1], SRC_BIND[2]]
    (out,) = retarget(SRC_BIND, [frame], TGT_BIND, TGT_PARENTS, MAP)
    approx(out[1][0], (0.2, 1.8, 0))  # 体格が2倍なので動きも2倍
    approx(out[0][0], (0, 0, 0))  # 対応の無い根元は動かない


# ---------------------------------------------------------------- 基本姿勢の形・向きが違うとき
from game.retarget import alignment, q_between  # noqa: E402
from game.rigs import RIGS, bone_map  # noqa: E402


def test_q_between():
    q = q_between((1, 0, 0), (0, 1, 0))
    approx(q_rotate(q, (1, 0, 0)), (0, 1, 0))
    approx(q_rotate(q_between((1, 0, 0), (-1, 0, 0)), (1, 0, 0)), (-1, 0, 0))


def test_align_arms_down_target_to_t_pose_source():
    # 自分は腕を真下に下ろした基本姿勢：上腕(1,2,0) -> 前腕の付け根(1,1,0)
    down = [((0, 0, 0), IDENTITY, ONE), ((0, 2, 0), IDENTITY, ONE), ((1, 2, 0), IDENTITY, ONE), ((1, 1, 0), IDENTITY, ONE)]
    (out,) = retarget(SRC_BIND, [SRC_BIND], down, TGT_PARENTS, MAP, align=True)
    approx(out[3][0], (2, 2, 0))  # 元の T ポーズと同じく横に伸びる（自分の骨の長さ 1.0）
    fix = alignment(SRC_BIND, down, TGT_PARENTS, MAP)
    approx(q_rotate(fix[2], (0, -1, 0)), (1, 0, 0))


def test_src_yaw_turns_motion_for_backward_facing_model():
    fwd = q_axis(((0, 0, 1)), 90)  # 上腕を上げる
    frame = [((0.0, 1.0, 0.3), IDENTITY, ONE), ((0.5, 1, 0), fwd, ONE), ((0.5, 1.5, 0), fwd, ONE)]
    (out,) = retarget(SRC_BIND, [frame], TGT_BIND, TGT_PARENTS, MAP, src_yaw_deg=180)
    approx(out[1][0], (0, 2, -0.6))  # 腰が前（+Z）に出る動きは、後ろ向きのモデルでは -Z へ


def test_rig_tables_map_main_bones():
    for rig in ("vrm", "umc", "jnt"):
        m = bone_map("rigify", rig)
        assert RIGS[rig]["hips"] in m and RIGS[rig]["right_hand"] in m and RIGS[rig]["left_upper_leg"] in m
    assert bone_map("rigify", "vrm")["J_Bip_R_Hand"] == "DEF-hand.R"
