"""別の骨組みのモデル用に作られたアニメーションを、自分のモデルの骨に移し替える。pyray は使わない。

姿勢はどちらも「モデル空間」の (位置, 回転, 大きさ) で扱う（raylib のアニメーションと同じ）。

考え方：元の骨が基本姿勢から「どれだけ回ったか」を、対応する自分の骨にも同じだけ回す。
- 基本姿勢の形が違う（元は T ポーズ、自分は腕を下ろしている など）ときは align=True で、
  まず自分の骨の向きを元の基本姿勢の向きにそろえてから回す
- 向いている方向が逆（VRM 0.x は -Z が正面）のときは src_yaw_deg=180 で元を回してから移す
骨の位置は、腰だけ元の動き（体格の比で拡大縮小）を使い、それ以外は親からの骨の長さを保って決める。
"""

import math

# 四元数は (x, y, z, w)。積は raylib の QuaternionMultiply と同じ（親 * 子）。
IDENTITY = (0.0, 0.0, 0.0, 1.0)


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def q_conj(q):
    return (-q[0], -q[1], -q[2], q[3])


def q_rotate(q, v):
    x, y, z, _ = q_mul(q_mul(q, (v[0], v[1], v[2], 0.0)), q_conj(q))
    return (x, y, z)


def q_axis_angle(axis, rad):
    s = math.sin(rad / 2)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(rad / 2))


def q_between(a, b):
    """向き a を向き b に回す最短の回転"""
    la = math.sqrt(sum(x * x for x in a))
    lb = math.sqrt(sum(x * x for x in b))
    if la < 1e-9 or lb < 1e-9:
        return IDENTITY
    a = tuple(x / la for x in a)
    b = tuple(x / lb for x in b)
    d = sum(a[i] * b[i] for i in range(3))
    if d > 0.999999:
        return IDENTITY
    if d < -0.999999:  # 真逆：a に垂直な軸で 180 度
        axis = (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (1.0, 0.0, 0.0)
        c = (a[1] * axis[2] - a[2] * axis[1], a[2] * axis[0] - a[0] * axis[2], a[0] * axis[1] - a[1] * axis[0])
        lc = math.sqrt(sum(x * x for x in c))
        return q_axis_angle(tuple(x / lc for x in c), math.pi)
    c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    q = (c[0], c[1], c[2], 1.0 + d)
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)


def _rotate_pose(r, pose):
    return [(q_rotate(r, t), q_mul(r, q), s) for t, q, s in pose]


def chain_parents(tgt_parents, bone_map, src_parents):
    """骨の位置を決めるときにたどる親。元の骨組みでの親子関係を使う。
    自分のモデルで足の骨が体の根元にぶら下がっている（足だけ別に動かす作りの）ときも、すねから足をたどれるように。"""
    inverse = {}
    for k, s in sorted(bone_map.items()):
        inverse[s] = k  # 同じ元の骨に何本か対応するときは、番号の大きい（下の）骨
    chain = list(tgt_parents)
    for k, s in bone_map.items():
        p = src_parents[s]
        while p >= 0 and p not in inverse:
            p = src_parents[p]
        if p >= 0 and inverse[p] < k and inverse[p] != k:
            chain[k] = inverse[p]
    return chain


def alignment(src_bind, tgt_bind, tgt_parents, bone_map):
    """自分の骨の基本姿勢の向きを、元の基本姿勢の向きにそろえる回転（骨ごと）"""
    children = {}
    for k, p in enumerate(tgt_parents):
        if p >= 0 and k in bone_map:
            children.setdefault(p, []).append(k)
    align = []
    for k in range(len(tgt_bind)):
        parent = tgt_parents[k]
        kids = children.get(k)
        if k in bone_map and kids:
            c = kids[0]
            t_dir = tuple(tgt_bind[c][0][i] - tgt_bind[k][0][i] for i in range(3))
            s_dir = tuple(src_bind[bone_map[c]][0][i] - src_bind[bone_map[k]][0][i] for i in range(3))
            align.append(q_between(t_dir, s_dir))
        else:  # 先端の骨・対応の無い骨は親と同じ
            align.append(align[parent] if parent >= 0 else IDENTITY)
    return align


def retarget(src_bind, src_frames, tgt_bind, tgt_parents, bone_map, align=False, src_yaw_deg=0.0,
             src_parents=None):
    """
    src_bind:    元のモデルの基本姿勢 [(t, q, s), ...]
    src_frames:  元のアニメーション [[(t, q, s), ...], ...]（フレームごと）
    tgt_bind:    自分のモデルの基本姿勢 [(t, q, s), ...]
    tgt_parents: 自分のモデルの骨の親の番号（親が無ければ -1）。親は子より前にあること
    bone_map:    {自分の骨の番号: 元の骨の番号}。対応が無い骨は親と同じだけ回る
    src_parents: 元のモデルの骨の親の番号。渡すと、骨の位置を元の骨組みの親子関係でたどる
    戻り値:      自分のモデル用のアニメーション [[(t, q, s), ...], ...]
    """
    if src_parents is not None:
        tgt_parents = chain_parents(tgt_parents, bone_map, src_parents)
    if src_yaw_deg:
        r = q_axis_angle((0.0, 1.0, 0.0), math.radians(src_yaw_deg))
        src_bind = _rotate_pose(r, src_bind)
        src_frames = [_rotate_pose(r, f) for f in src_frames]
    fix = alignment(src_bind, tgt_bind, tgt_parents, bone_map) if align else [IDENTITY] * len(tgt_bind)

    # 腰：元の骨組みの一番上の骨に対応する骨。その動きは体格の比で拡大縮小する
    hips_src = min(bone_map.values()) if bone_map else None
    hips_bones = {t for t, s in bone_map.items() if s == hips_src}  # 腰と、腰と同じに動かす骨（体の根元など）
    hips = max(hips_bones) if hips_bones else None
    ratio = 1.0
    if hips is not None:
        src_h = src_bind[bone_map[hips]][0][1]
        ratio = tgt_bind[hips][0][1] / src_h if abs(src_h) > 1e-6 else 1.0

    out = []
    for frame in src_frames:
        turns, poses = [], []  # turns: 自分の骨が基本姿勢からどれだけ回ったか
        for k, (bt, bq, bs) in enumerate(tgt_bind):
            parent = tgt_parents[k]
            if k in bone_map:
                s = bone_map[k]
                turn = q_mul(q_mul(frame[s][1], q_conj(src_bind[s][1])), fix[k])
            else:
                turn = turns[parent] if parent >= 0 else IDENTITY
            if k in hips_bones:
                st, sbt = frame[bone_map[k]][0], src_bind[bone_map[k]][0]
                t = tuple(bt[i] + (st[i] - sbt[i]) * ratio for i in range(3))
            elif parent >= 0:
                pt = poses[parent][0]
                offset = q_rotate(turns[parent], tuple(bt[i] - tgt_bind[parent][0][i] for i in range(3)))
                t = tuple(pt[i] + offset[i] for i in range(3))
            else:
                t = bt
            turns.append(turn)
            poses.append((t, q_mul(turn, bq), bs))
        out.append(poses)
    return out


def frame_correction(src_bind_q, tgt_bind_q, fix_q=IDENTITY, src_yaw_deg=0.0):
    """自分の骨の回転に掛けると「元のモデルの同じ骨の回転」になる補正。
    手に持たせる物（剣・銃）の向きを、元のモデル用の設定のまま使うために使う。"""
    if src_yaw_deg:
        src_bind_q = q_mul(q_axis_angle((0.0, 1.0, 0.0), math.radians(src_yaw_deg)), src_bind_q)
    return q_mul(q_mul(q_conj(tgt_bind_q), q_conj(fix_q)), src_bind_q)
