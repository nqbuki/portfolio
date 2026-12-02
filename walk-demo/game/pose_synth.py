"""骨を関節の位置を中心に回す道具（杖を握る手の指を曲げるのに使う）。pyray は使わない。

姿勢は「モデル空間の (位置, 回転, 大きさ) のリスト（または辞書）」（raylib の keyframePoses と同じ）。
ある骨を関節の位置を中心に回すと、その先の骨（指なら先の関節）もいっしょに回る。
向きはキャラクターから見た向き："fwd"（前）, "right"（右）, "up"（上）（model_axes）。
"""

import math

from game.retarget import q_axis_angle, q_mul, q_rotate


def children_table(parents):
    kids = [[] for _ in parents]
    for i, p in enumerate(parents):
        if p >= 0:
            kids[p].append(i)
    return kids


def subtree(kids, root):
    out, stack = [], [root]
    while stack:
        b = stack.pop()
        out.append(b)
        stack.extend(kids[b])
    return out


def rotate_subtree(pose, bones, pivot_bone, axis, rad):
    """pose（[(t, q, s), ...]）の bones を、pivot_bone の位置を中心に axis まわりに rad 回す"""
    if abs(rad) < 1e-6:
        return
    r = q_axis_angle(axis, rad)
    px, py, pz = pose[pivot_bone][0]
    for b in bones:
        t, q, s = pose[b]
        v = q_rotate(r, (t[0] - px, t[1] - py, t[2] - pz))
        pose[b] = ((px + v[0], py + v[1], pz + v[2]), q_mul(r, q), s)


def model_axes(yaw_offset_deg):
    """モデル空間でのキャラクターの 前・右・上"""
    off = math.radians(yaw_offset_deg)
    fwd = (-math.sin(off), 0.0, math.cos(off))
    right = (-fwd[2], 0.0, fwd[0])
    return {"fwd": fwd, "right": right, "up": (0.0, 1.0, 0.0)}


def curl_fingers(pose, chains, axis, angles):
    """指を曲げる（物を握る）。chains：指ごとの骨の番号のリスト（付け根から先へ）と、その先の骨。
    angles：関節ごとの角度 [度]。axis：曲げる軸（モデル空間）"""
    for joints, tip_bones in chains:
        for k, joint in enumerate(joints):
            bones = joints[k:] + tip_bones
            rotate_subtree(pose, bones, joint, axis, math.radians(angles[min(k, len(angles) - 1)]))
