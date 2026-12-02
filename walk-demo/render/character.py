"""キャラクターモデルの読み込みとアニメーション再生（pyray を使う側）。"""

import marshal
import math
import os
import zlib
from array import array

import pyray as rl

import config
from game.animation import SNAPSHOT
from game.retarget import (IDENTITY, alignment, chain_parents, frame_correction, q_axis_angle, q_between, q_mul,
                           q_rotate,
                           retarget)
from game.rigs import bone_map as rig_bone_map
from game.rigs import bone_name, finger_chains
from game.pose_synth import children_table, model_axes, rotate_subtree, subtree
from render import sword_model, wand


class ModelAsset:
    """GLB/glTF/VRM のモデルとアニメーションを読み込み、表示用に整える。

    settings（config.MODEL_SETTINGS の1つ、または character_settings() で作ったもの）：
      rig             骨組みの種類（game.rigs）。既定 "rigify"
      anims           用途 -> このファイルの中のアニメーション名
      anim_from       別のファイルのアニメーションを骨組みを移し替えて使う
                      {"file", "rig", "anims": 用途 -> 名前, "align", "src_yaw_deg"}
      retarget_anims  用途ごとに別のファイルから移し替える {用途: {"file", "anim", "rig", ...}}
      props / props_rig  手に持たせる物（骨は共通の呼び名 "right_hand" など）と、その向きの設定がどのリグ用か
    """

    def __init__(self, path, settings, extras=True):
        """extras=False：retarget_anims（蹴り・攻撃を受ける動きなど、あとから足した動き）をまだ読まない。
        キャラクター選びの見本は待機の動きだけでよいので速く読める。対戦の前に load_extras() を呼ぶ"""
        self.path = path
        self.rig = settings.get("rig", "rigify")
        self.model = rl.load_model(path)
        self.scale = 1.0
        self.y_offset = 0.0
        self.yaw_offset = settings.get("yaw_offset_deg", 0.0)
        self.ref_speed = settings.get("ref_speed", {})
        self.toon = settings.get("toon", False)  # アニメ調の塗りで描く（VRM）

        count = rl.ffi.new("int *")
        self._anims_ptr = rl.load_model_animations(path, count)
        self.anim_count = count[0]
        self.anims = [self._anims_ptr[i] for i in range(self.anim_count)]
        self.anim_index = {
            rl.ffi.string(a.name).decode("utf-8", "replace"): i for i, a in enumerate(self.anims)
        }
        self.bone_names = _bone_names(self.model)

        self._fit_height()
        if self.anim_count:
            self._print_animations()
        if settings.get("remove_root_motion", True):
            self._remove_root_motion()
        self.roles = self._resolve_roles(settings.get("anims", {}))
        self._keep = []  # 移し替えたアニメーションのメモリ（ffi）を持っておく
        self._fix = {}  # 移し替えで使った、骨ごとの基本姿勢のそろえ（手に持つ物の向きの補正に使う）
        self._source_bind = {}  # 元のリグの骨の名前 -> 基本姿勢の回転
        self._src_yaw = 0.0
        src = settings.get("anim_from")
        if src:
            self._add_retargeted(src["file"], src["rig"], src["anims"], src.get("align", False),
                                 src.get("src_yaw_deg", 0.0), remember=True)
        self._extra_specs = settings.get("retarget_anims", {})
        self.extras_loaded = False
        self._setup_props(settings.get("props", {}), settings.get("props_rig", self.rig))
        shadow = settings.get("shadow_bone")
        self.shadow_bone = self._bone_index(bone_name(self.rig, shadow) or shadow) if shadow else None
        if extras:
            self.load_extras()

    def load_extras(self):
        """あとから足した動き（retarget_anims）を読む。2回目からは何もしない"""
        if self.extras_loaded:
            return
        for role, spec in self._extra_specs.items():
            self._add_retargeted(spec["file"], spec["rig"], {role: spec["anim"]}, spec.get("align", False),
                                 spec.get("src_yaw_deg", 0.0), in_place=spec.get("in_place", False))
        self.extras_loaded = True

    # ------------------------------------------------------------ 読み込み時の整形
    def _fit_height(self):
        box = rl.get_model_bounding_box(self.model)
        height = box.max.y - box.min.y
        if height > 1e-6:
            self.scale = config.TARGET_HEIGHT / height
        self.y_offset = -box.min.y * self.scale
        print(f"[model] {self.path}: height {height:.3f} -> scale {self.scale:.4f}")

    def _print_animations(self):
        print(f"[model] animations: {self.anim_count}")
        for i, a in enumerate(self.anims):
            name = rl.ffi.string(a.name).decode("utf-8", "replace")
            secs = (a.keyframeCount - 1) / config.ANIM_SAMPLE_FPS
            print(f"  {i:3d}  {name:32s} frames={a.keyframeCount:4d}  ({secs:.2f}s)")

    def _bone_index(self, name):
        if name in self.bone_names:
            return self.bone_names.index(name)
        print(f"[model] warning: bone '{name}' not found")
        return None

    def _root_bone(self):
        skel = self.model.skeleton
        if config.ROOT_MOTION_BONE in self.bone_names:
            return self.bone_names.index(config.ROOT_MOTION_BONE)
        for i in range(skel.boneCount):
            if skel.bones[i].parent < 0:
                return i
        return 0

    def _remove_root_motion(self):
        """ルートボーンの水平移動（ルートモーション）を全フレームで打ち消す。

        raylib はアニメーションの姿勢をモデル空間で持っているので、
        ルートボーンが先頭フレームからずれた分を全ボーンから引けばその場で動く。
        """
        if self.model.skeleton.boneCount == 0:
            return
        root = self._root_bone()
        for a in self.anims:
            poses = a.keyframePoses
            base = poses[0][root].translation
            bx, bz = base.x, base.z
            drift = max(
                max(abs(poses[j][root].translation.x - bx), abs(poses[j][root].translation.z - bz))
                for j in range(a.keyframeCount)
            )
            if drift < 1e-4:
                continue
            for j in range(a.keyframeCount):
                pose = poses[j]
                dx = pose[root].translation.x - bx
                dz = pose[root].translation.z - bz
                for k in range(a.boneCount):
                    pose[k].translation.x -= dx
                    pose[k].translation.z -= dz
            print(f"[model] root motion removed: {rl.ffi.string(a.name).decode()} (max {drift:.2f})")

    def _resolve_roles(self, mapping):
        roles = {}
        for role, name in mapping.items():
            if name is None:
                continue
            if name in self.anim_index:
                roles[role] = self.anim_index[name]
            else:
                print(f"[model] warning: animation '{name}' for '{role}' not found")
        if roles:
            print("[model] roles:", {r: mapping[r] for r in roles})
        return roles

    # ------------------------------------------------------------ 別のリグからの移し替え
    def _add_retargeted(self, path, src_rig, clips, align, src_yaw_deg, remember=False, in_place=False):
        """別の骨組みのモデル用のアニメーションを、このモデルの骨に移し替えて用途に加える。
        結果は assets/cache に保存し、次からはそれを読む（移し替えの計算に数秒かかるため）。"""
        if not os.path.isfile(path):
            print(f"[model] {path} not found: no {sorted(clips)} animations")
            return
        cache = _cache_path(self.path, path, src_rig, self.rig, clips, align, src_yaw_deg, in_place)
        data = _read_cache(cache)
        if data is None:
            data = self._compute_retarget(path, src_rig, clips, align, src_yaw_deg, in_place)
            _write_cache(cache, data)
        if remember:  # 手に持つ物の向きの補正に使う
            self._fix = data["fix"]
            self._source_bind = data["src_bind"]
            self._src_yaw = src_yaw_deg
        for role, (name, bones, flat) in data["anims"].items():
            self.anims.append(self._make_animation(f"{name}*", bones, flat))
            self.roles[role] = len(self.anims) - 1

    def _compute_retarget(self, path, src_rig, clips, align, src_yaw_deg, in_place=False):
        src = rl.load_model(path)
        src_names = _bone_names(src)
        src_bind = [_tqs(src.skeleton.bindPose[i]) for i in range(src.skeleton.boneCount)]
        src_parents = [src.skeleton.bones[i].parent for i in range(src.skeleton.boneCount)]
        rl.unload_model(src)
        skel = self.model.skeleton
        tgt_bind = [_tqs(skel.bindPose[i]) for i in range(skel.boneCount)]
        parents = [skel.bones[i].parent for i in range(skel.boneCount)]
        table = rig_bone_map(src_rig, self.rig)
        bmap = {self.bone_names.index(t): src_names.index(s)
                for t, s in table.items() if s in src_names and t in self.bone_names}
        chain = chain_parents(parents, bmap, src_parents)
        fix = alignment(_yawed(src_bind, src_yaw_deg), tgt_bind, chain, bmap) if align \
            else [IDENTITY] * len(tgt_bind)
        count = rl.ffi.new("int *")
        src_ptr = rl.load_model_animations(path, count)
        by_name = {rl.ffi.string(src_ptr[i].name).decode(): src_ptr[i] for i in range(count[0])}
        anims = {}
        for role, name in clips.items():
            anim = by_name.get(name)
            if anim is None:
                print(f"[model] animation '{name}' not found in {path}")
                continue
            frames = retarget(
                src_bind,
                [[_tqs(anim.keyframePoses[j][i]) for i in range(anim.boneCount)] for j in range(anim.keyframeCount)],
                tgt_bind, parents, bmap, align=align, src_yaw_deg=src_yaw_deg, src_parents=src_parents)
            if in_place:
                hips = min(bmap, key=lambda t: (bmap[t], -t))  # 元の一番上の骨（腰）に対応する骨
                frames = _remove_travel(frames, hips)
            flat = array("f", (v for frame in frames for t, q, s in frame for v in (*t, *q, *s)))
            anims[role] = (name, len(tgt_bind), flat)
        rl.unload_model_animations(src_ptr, count[0])
        print(f"[model] retargeted {len(anims)} animations ({src_rig} -> {self.rig}): {len(bmap)} bones")
        return {"anims": anims, "fix": {i: fix[i] for i in range(len(fix))},
                "src_bind": {name: src_bind[i][1] for i, name in enumerate(src_names)}}

    def _make_animation(self, name, bones, flat):
        """移し替えた姿勢（float を 10 個ずつ：位置3・回転4・大きさ3）から raylib のアニメーションを作る"""
        frames = len(flat) // (bones * 10)
        size = bones * 10 * 4  # Transform 1つは float 10 個
        raw = flat.tobytes()
        poses = [rl.ffi.new("Transform[]", bones) for _ in range(frames)]
        for j, pose in enumerate(poses):
            rl.ffi.memmove(pose, raw[j * size:(j + 1) * size], size)
        table = rl.ffi.new("Transform *[]", poses)
        anim = rl.ffi.new("ModelAnimation *")
        anim.name = name.encode()[:31]
        anim.boneCount = bones
        anim.keyframeCount = frames
        anim.keyframePoses = table
        self._keep += [poses, table, anim]
        return anim[0]

    def _setup_props(self, props, props_rig):
        """手に持たせる物：骨の番号と、向きの補正（元のリグ用の向きの設定をこのモデルでも使うため）"""
        self.props = props
        self.prop_bones, self.prop_fix = {}, {}
        skel = self.model.skeleton
        for weapon, spec in props.items():
            canonical = spec["bone"]
            index = self._bone_index(bone_name(self.rig, canonical) or canonical)
            if index is None:
                continue
            self.prop_bones[weapon] = index
            src_q = self._source_bind.get(bone_name(props_rig, canonical) or "")
            if props_rig != self.rig and src_q is not None:
                tgt_q = _tqs(skel.bindPose[index])[1]
                self.prop_fix[weapon] = frame_correction(src_q, tgt_q, self._fix.get(index, IDENTITY), self._src_yaw)

    # ------------------------------------------------------------ 情報
    def clip_length(self, index):
        """ループ再生に使うフレーム数（最後のフレームは先頭と同じなので除く）。"""
        return max(1, self.anims[index].keyframeCount - 1)

    def unload(self):
        if self.anim_count:
            rl.unload_model_animations(self._anims_ptr, self.anim_count)
        rl.unload_model(self.model)


def _yawed(pose, deg):
    if not deg:
        return pose
    r = q_axis_angle((0.0, 1.0, 0.0), math.radians(deg))
    return [(q_rotate(r, t), q_mul(r, q), s) for t, q, s in pose]


CACHE_VERSION = 7


def _remove_travel(frames, hips):
    """アニメーションの中で前後左右に進む動き（腰の水平の移動）を消して、その場の動きにする。上下の動きは残す。
    最後のフレームで最初の位置へ飛んで戻るもの（Mixamo）は、そのフレームを捨てる"""
    x0, _, z0 = frames[0][hips][0]
    if len(frames) > 2:
        (ax, _, az), (bx, _, bz) = frames[-2][hips][0], frames[-1][hips][0]
        if math.hypot(bx - ax, bz - az) > 0.3:
            frames = frames[:-1]
    out = []
    for frame in frames:
        hx, _, hz = frame[hips][0]
        dx, dz = hx - x0, hz - z0
        out.append([((t[0] - dx, t[1], t[2] - dz), q, s) for t, q, s in frame])
    return out


def _cache_path(model_path, src_path, src_rig, rig, clips, align, yaw, in_place=False):
    def stamp(p):
        st = os.stat(p)
        return f"{st.st_size}-{int(st.st_mtime)}"
    key = repr((CACHE_VERSION, model_path, stamp(model_path), src_path, stamp(src_path), src_rig, rig,
                sorted(clips.items()), align, yaw, in_place))
    name = os.path.splitext(os.path.basename(model_path))[0]
    return os.path.join(config.CACHE_DIR, f"{name}_{zlib.crc32(key.encode()):08x}.bin")


def _read_cache(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            raw = marshal.loads(zlib.decompress(f.read()))
        anims = {}
        for role, (name, bones, blob) in raw["anims"].items():
            flat = array("f")
            flat.frombytes(blob)
            anims[role] = (name, bones, flat)
        return {"anims": anims, "fix": raw["fix"], "src_bind": raw["src_bind"]}
    except (OSError, ValueError, EOFError, KeyError, TypeError, zlib.error):
        return None


def _write_cache(path, data):
    raw = {"anims": {role: (name, bones, flat.tobytes()) for role, (name, bones, flat) in data["anims"].items()},
           "fix": data["fix"], "src_bind": data["src_bind"]}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(zlib.compress(marshal.dumps(raw), 1))
    except OSError as e:
        print(f"[model] could not write cache {path}: {e}")


def _bone_names(model):
    skel = model.skeleton
    return [rl.ffi.string(skel.bones[i].name).decode() for i in range(skel.boneCount)]


def _tqs(tr):
    t, q, s = tr.translation, tr.rotation, tr.scale
    return (t.x, t.y, t.z), (q.x, q.y, q.z, q.w), (s.x, s.y, s.z)


def load_character_asset():
    """MODEL_PATHS の最初に見つかったモデル（踊り手などの古い使い方用）"""
    for path in config.MODEL_PATHS:
        if os.path.isfile(path):
            name = os.path.basename(path)
            return ModelAsset(path, config.MODEL_SETTINGS.get(name, {}))
    print("[model] no model file found: drawing a capsule instead")
    return None


def character_entry(char_id):
    return next((c for c in config.CHARACTERS if c["id"] == char_id), config.CHARACTERS[0])


def character_settings(entry):
    """config.CHARACTERS の1人分から ModelAsset の設定を作る。
    human.glb 以外は、human.glb のアニメーション・手に持つ物・歩幅の設定をそのまま移し替えて使う。"""
    base = config.MODEL_SETTINGS[os.path.basename(config.ANIM_SOURCE)]
    if entry["file"] == config.ANIM_SOURCE:
        return base
    back = entry.get("facing_back", False)
    align = entry.get("align", False)
    settings = {
        "rig": entry["rig"],
        "toon": entry.get("toon", entry["rig"] == "vrm"),
        "yaw_offset_deg": 180.0 if back else 0.0,
        "remove_root_motion": False,
        "ref_speed": base["ref_speed"],
        "shadow_bone": "hips",
        "props": base["props"],
        "props_rig": "rigify",
        "anim_from": {"file": config.ANIM_SOURCE, "rig": "rigify", "anims": base["anims"],
                      "align": align, "src_yaw_deg": 180.0 if back else 0.0},
        # 同じリグのモデルから借りる動き（UMC の蹴りなど）は、移し替えずにそのモデル自身の動きを使う
        "anims": {role: spec["anim"] for role, spec in base.get("retarget_anims", {}).items()
                  if spec["rig"] == entry["rig"]},
        "retarget_anims": {role: dict(spec, align=spec.get("align", False) or align, src_yaw_deg=180.0 if back else 0.0)
                           for role, spec in base.get("retarget_anims", {}).items() if spec["rig"] != entry["rig"]},
    }
    return settings


def load_character(char_id, extras=True):
    """選んだキャラクターを読み込む。ファイルが無ければ None（カプセルで代用）。
    extras=False：あとから足した動きを読まない（キャラクター選びの見本用。対戦の前に load_extras()）"""
    entry = character_entry(char_id)
    if not os.path.isfile(entry["file"]):
        print(f"[model] {entry['file']} not found: drawing a capsule instead")
        return None
    return ModelAsset(entry["file"], character_settings(entry), extras)


class CharacterRenderer:
    """モデル（無ければカプセル）を描く。アニメーションの選び方は game.animation が決める。"""

    def __init__(self, asset, lighting=None):
        self.asset = asset
        self.lighting = lighting  # 輪郭線を描くのに使う（アニメ調のモデルだけ）
        if asset is None:
            return
        n = asset.model.skeleton.boneCount
        # ブレンド途中で次の切り替えが来たときに、その瞬間の姿勢を入れておく1フレームだけのアニメーション
        self._snap, self._snap_pose, self._snap_keep = self._pose_buffer(n)
        # 銃の構え：上・正面・下の3つを狙いの高さで混ぜた姿勢を入れておく
        self._aim, self._aim_pose, self._aim_keep = self._pose_buffer(n)
        # 杖を握る手：今の姿勢の左手の指を曲げたもの
        self._grip, self._grip_pose, self._grip_keep = self._pose_buffer(n)
        self._grip_chains = self._finger_bones("left")
        hand = asset.prop_bones.get("spell")
        parents = [asset.model.skeleton.bones[i].parent for i in range(n)]
        self._hand_bones = subtree(children_table(parents), hand) if hand is not None else []
        self._hand_shapes = self._load_hand_shapes(asset)

    def _load_hand_shapes(self, asset):
        """HAND_SHAPES：そのモデル自身のアニメーションから、手の骨に対する指の骨の位置と回転を取っておく。
        {形: [(手の骨, [(指の骨, 手から見た位置, 手から見た回転), ...]), ...]}"""
        spec = config.HAND_SHAPES.get(asset.rig)
        if not spec:
            return {}
        skel = asset.model.skeleton
        parents = [skel.bones[i].parent for i in range(skel.boneCount)]
        kids = children_table(parents)
        hands = [asset.bone_names.index(n) for n in (bone_name(asset.rig, "left_hand"), bone_name(asset.rig, "right_hand"))
                 if n in asset.bone_names]
        shapes = {}
        for shape, (clip, at) in spec.items():
            index = asset.anim_index.get(clip)
            if index is None:
                continue
            anim = asset.anims[index]
            frame = anim.keyframePoses[round(at * (anim.keyframeCount - 1))]
            out = []
            for h in hands:
                ht, hq, _ = _tqs(frame[h])
                inv = (-hq[0], -hq[1], -hq[2], hq[3])
                fingers = []
                for b in subtree(kids, h):
                    if b == h:
                        continue
                    t, q, _ = _tqs(frame[b])
                    fingers.append((b, q_rotate(inv, tuple(t[i] - ht[i] for i in range(3))), q_mul(inv, q)))
                out.append((h, fingers))
            shapes[shape] = out
        return shapes

    def _finger_bones(self, side):
        """[(指の関節の番号のリスト, その先の骨の番号のリスト), ...]（親指は最後）"""
        a = self.asset
        parents = [a.model.skeleton.bones[i].parent for i in range(a.model.skeleton.boneCount)]
        kids = children_table(parents)
        out = []
        for names in finger_chains(a.rig, side):
            joints = [a.bone_names.index(n) for n in names if n in a.bone_names]
            if joints:
                tips = [b for b in subtree(kids, joints[-1]) if b not in joints]
                out.append((joints, tips))
        return out

    @staticmethod
    def _pose_buffer(bone_count):
        pose = rl.ffi.new("Transform[]", max(1, bone_count))
        frames = rl.ffi.new("Transform *[1]", [pose])
        anim = rl.ffi.new("ModelAnimation *")
        anim.boneCount = bone_count
        anim.keyframeCount = 1
        anim.keyframePoses = frames
        return anim, pose, frames  # frames は anim から参照されるので保持しておく

    def clip_frames(self):
        """用途 -> ループに使うフレーム数（AnimationController に渡す）"""
        if self.asset is None:
            return {}
        frames = {role: self.asset.clip_length(i) for role, i in self.asset.roles.items()}
        if "pistol_aim_neutral" in frames:
            frames["aim"] = 1
        return frames

    def _anim(self, role):
        if role == SNAPSHOT:
            return self._snap[0]
        if role == "aim":
            return self._aim[0]
        return self.asset.anims[self.asset.roles[role]]

    def _copy_pose(self, dest):
        model = self.asset.model
        rl.ffi.memmove(dest, model.currentPose, rl.ffi.sizeof("Transform") * model.skeleton.boneCount)

    def _build_aim_pose(self, pitch):
        roles = self.asset.roles
        other = "pistol_aim_up" if pitch >= 0 else "pistol_aim_down"
        neutral = self.asset.anims[roles["pistol_aim_neutral"]]
        mid = neutral.keyframeCount // 2
        if other in roles:
            a = self.asset.anims[roles[other]]
            rl.update_model_animation_ex(self.asset.model, neutral, mid, a, a.keyframeCount // 2, min(1.0, abs(pitch)))
        else:
            rl.update_model_animation(self.asset.model, neutral, mid)
        self._copy_pose(self._aim_pose)

    def apply(self, ctrl, aim_pitch=0.0, grip=False):
        """AnimationController が決めた姿勢をモデルに当てる。grip=True：左手で杖を握る（指を曲げる）"""
        if self.asset is None or ctrl.current is None:
            return
        model = self.asset.model
        if ctrl.capture_snapshot:
            self._copy_pose(self._snap_pose)  # 直前に見えていた姿勢
        if ctrl.is_playing("aim"):
            self._build_aim_pose(aim_pitch)
        cur, prev = ctrl.current, ctrl.previous
        if prev is None:
            rl.update_model_animation(model, self._anim(cur.role), cur.frame)
        else:
            rl.update_model_animation_ex(
                model, self._anim(prev.role), prev.frame, self._anim(cur.role), cur.frame, ctrl.weight
            )
        roles = [t.role for t in (cur, prev) if t is not None]
        if self._hand_shapes and not any(r in config.KEEP_HAND_ROLES for r in roles):
            relaxed = all(r in config.RELAXED_HAND_ROLES for r in roles)
            self.shape_hands("relaxed" if relaxed else "fist")
        if grip and self._grip_chains and "spell" in self.asset.prop_bones:
            self._apply_grip()

    def shape_hands(self, shape="relaxed"):
        """指の動きが付いていないモデル（HAND_SHAPES）の指を、そのモデル自身の動きの手の形にする。
        アニメーションを当てたあとに呼ぶ（今の手の骨の位置・向きに合わせて指を置く）"""
        hands = self._hand_shapes.get(shape) or next(iter(self._hand_shapes.values()), None)
        if not hands:
            return
        self._copy_pose(self._grip_pose)
        buf = self._grip_pose
        for h, fingers in hands:
            ht, hq, _ = _tqs(buf[h])
            for b, rel_t, rel_q in fingers:
                t = q_rotate(hq, rel_t)
                q = q_mul(hq, rel_q)
                tr = buf[b]
                tr.translation.x, tr.translation.y, tr.translation.z = ht[0] + t[0], ht[1] + t[1], ht[2] + t[2]
                tr.rotation.x, tr.rotation.y, tr.rotation.z, tr.rotation.w = q
        rl.update_model_animation(self.asset.model, self._grip[0], 0)

    def _apply_grip(self):
        """左手で杖を握る：手首を回して、手のひらを横切る向き（人差し指と小指の付け根を結ぶ向き）を杖の柄に
        そろえてから、指を柄のまわりに曲げる"""
        a = self.asset
        self._copy_pose(self._grip_pose)
        buf = self._grip_pose
        pose = {b: _tqs(buf[b]) for b in self._hand_bones}
        hand = a.prop_bones["spell"]
        index, little = pose[_knuckle(self._grip_chains[0][0])][0], pose[_knuckle(self._grip_chains[-2][0])][0]
        wrist = pose[hand][0]
        f = _norm3(tuple((index[i] + little[i]) / 2 - wrist[i] for i in range(3)))  # 指の向き
        a0 = tuple(index[i] - little[i] for i in range(3))
        d = sum(a0[i] * f[i] for i in range(3))
        across = _norm3(tuple(a0[i] - f[i] * d for i in range(3)))  # 手のひらを横切る向き（指の向きに直角）
        axes = model_axes(a.yaw_offset)
        want = _norm3(tuple(axes["up"][i] + axes["fwd"][i] * config.GRIP_TILT for i in range(3)))  # 杖の柄の向き
        r = q_between(across, want)
        px, py, pz = pose[hand][0]
        for b in self._hand_bones:  # 手首を中心に手を回す
            t, q, s = pose[b]
            v = q_rotate(r, (t[0] - px, t[1] - py, t[2] - pz))
            pose[b] = ((px + v[0], py + v[1], pz + v[2]), q_mul(r, q), s)
        sign = config.GRIP_CURL_SIGN_RIG.get(a.rig, config.GRIP_CURL_SIGN)
        axis = tuple(v * sign for v in want)  # 指を曲げる軸 = 杖の柄の向き
        for k, (joints, tips) in enumerate(self._grip_chains):
            thumb = k == len(self._grip_chains) - 1
            angles = config.GRIP_THUMB_ANGLES if thumb else (
                config.GRIP_FINGER_ANGLES if len(joints) <= 3 else config.GRIP_FINGER_ANGLES_4)
            for j, joint in enumerate(joints):
                rotate_subtree(pose, joints[j:] + tips, joint, axis, math.radians(angles[min(j, len(angles) - 1)]))
        for b, (t, q, s) in pose.items():
            tr = buf[b]
            tr.translation.x, tr.translation.y, tr.translation.z = t
            tr.rotation.x, tr.rotation.y, tr.rotation.z, tr.rotation.w = q
        rl.update_model_animation(a.model, self._grip[0], 0)

    def draw(self, x, y, z, yaw_deg, tint=None):
        if self.asset is None:
            self._draw_capsule(x, y, z)
            return
        s = self.asset.scale
        pos = rl.Vector3(x, y + self.asset.y_offset, z)
        rl.draw_model_ex(self.asset.model, pos, rl.Vector3(0, 1, 0), yaw_deg + self.asset.yaw_offset,
                         rl.Vector3(s, s, s), rl.Color(*(tint or config.MODEL_TINT)))
        if self.asset.toon and self.lighting is not None:
            self.lighting.draw_outline(self.asset.model, pos, yaw_deg + self.asset.yaw_offset, s)

    def shadow_xz(self, x, z, yaw_deg):
        """影を置く位置：腰の骨の真下（骨の設定が無ければ立ち位置）"""
        a = self.asset
        if a is None or a.shadow_bone is None:
            return x, z
        t = a.model.currentPose[a.shadow_bone].translation
        yaw = math.radians(yaw_deg + a.yaw_offset)
        lx, lz = t.x * a.scale, t.z * a.scale
        return x + lx * math.cos(yaw) + lz * math.sin(yaw), z - lx * math.sin(yaw) + lz * math.cos(yaw)

    # ------------------------------------------------------------ 手に持つ物
    def _bone_frame(self, prop, x, y, z, yaw_deg):
        """骨の位置（ワールド）と、骨から見た向きをワールドの向きに直す関数を返す。"""
        a = self.asset
        index = a.prop_bones.get(prop)
        if index is None:
            return None, None
        pose = a.model.currentPose[index]
        yaw = math.radians(yaw_deg + a.yaw_offset)
        c, s = math.cos(yaw), math.sin(yaw)

        def to_world(v):  # モデル空間の向き -> ワールドの向き（Y軸まわりに回す）
            return (v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c)

        r = pose.rotation
        rot = (r.x, r.y, r.z, r.w)
        if prop in a.prop_fix:  # 別のリグのモデル：元のモデルの手の向きに直してから使う
            rot = q_mul(rot, a.prop_fix[prop])

        def bone_dir(local):
            return to_world(q_rotate(rot, local))

        t = pose.translation
        hx, hy, hz = to_world((t.x * a.scale, t.y * a.scale, t.z * a.scale))
        return (x + hx, y + a.y_offset + hy, z + hz), bone_dir

    def _bone_world(self, index, x, y, z, yaw_deg):
        a = self.asset
        t = a.model.currentPose[index].translation
        yaw = math.radians(yaw_deg + a.yaw_offset)
        c, s = math.cos(yaw), math.sin(yaw)
        lx, ly, lz = t.x * a.scale, t.y * a.scale, t.z * a.scale
        return x + lx * c + lz * s, y + a.y_offset + ly, z - lx * s + lz * c

    def _palm(self, x, y, z, yaw_deg):
        """左手の (手首, 人差し指の付け根, 小指の付け根) のワールドの位置。指の骨が無ければ None（杖を握れるかの判定）"""
        chains = self._grip_chains
        if len(chains) < 3 or "spell" not in self.asset.prop_bones:
            return None
        wrist = self._bone_world(self.asset.prop_bones["spell"], x, y, z, yaw_deg)
        index = self._bone_world(_knuckle(chains[0][0]), x, y, z, yaw_deg)
        little = self._bone_world(_knuckle(chains[-2][0]), x, y, z, yaw_deg)
        return wrist, index, little

    def wand_pose(self, x, y, z, yaw_deg):
        """杖の (握り, 柄の向き, 頭の前) のワールドの値。杖を持てないモデルなら None。
        柄は手のひらを横切る向き（小指の付け根 → 人差し指の付け根）に、握った指の中を通す"""
        if self.asset is None or "spell" not in self.asset.props:
            return None
        yaw = math.radians(yaw_deg)
        fwd = (math.sin(yaw), 0.0, math.cos(yaw))
        palm = self._palm(x, y, z, yaw_deg)
        if palm is None:  # 指の骨が無いモデル：手の骨の向きから
            hand, bone_dir = self._bone_frame("spell", x, y, z, yaw_deg)
            if hand is None:
                return None
            spec = self.asset.props["spell"]
            g = _along(hand, bone_dir((0, 1, 0)), spec.get("grip_offset", 0.08))
            return (g.x, g.y, g.z), bone_dir(spec["axis"]), fwd
        axis = _norm3((fwd[0] * config.GRIP_TILT, 1.0, fwd[2] * config.GRIP_TILT))  # 杖はほぼまっすぐ立てる
        # 握ったこぶしの穴：曲げた指（親指以外）の関節の真ん中を、杖の柄が通る
        joints = [j for chain, _ in self._grip_chains[:-1] for j in chain]
        pts = [self._bone_world(j, x, y, z, yaw_deg) for j in joints]
        grip = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
        return grip, axis, fwd

    def wand_tip(self, x, y, z, yaw_deg):
        """杖の結晶のワールドの位置（魔法はここから出る）。杖が無ければ None"""
        pose = self.wand_pose(x, y, z, yaw_deg)
        return wand.crystal_position(*pose) if pose else None

    def draw_prop(self, weapon, x, y, z, yaw_deg, glow=0.0):
        """今の武器を手に描く（モデルに武器が無いので、簡単な形で代わりにする）。"""
        if self.asset is None or weapon not in self.asset.props:
            return
        hand, bone_dir = self._bone_frame(weapon, x, y, z, yaw_deg)
        if hand is None:
            return
        spec = self.asset.props[weapon]
        if weapon == "sword":
            self._draw_sword(hand, bone_dir, spec)
        elif weapon == "pistol":
            self._draw_pistol(hand, bone_dir, spec)
        elif weapon == "spell":
            pose = self.wand_pose(x, y, z, yaw_deg)
            if pose:
                wand.draw(*pose, glow=glow, time=rl.get_time())

    def _draw_sword(self, hand, bone_dir, spec):
        grip = _along(hand, bone_dir((0, 1, 0)), spec["grip_offset"])
        blade = bone_dir(spec["axis"])
        guard = _along((grip.x, grip.y, grip.z), blade, 0.07)
        sword_model.draw_sword((guard.x, guard.y, guard.z), blade, bone_dir((0, 1, 0)))

    def _hips_frame(self, x, y, z, yaw_deg):
        """腰の (位置, 前, 右, 上) のワールドの値。腰の骨の回り方に合わせて傾く"""
        a = self.asset
        hips = a.shadow_bone if a.shadow_bone is not None else 0
        q = _tqs(a.model.currentPose[hips])[1]
        qb = _tqs(a.model.skeleton.bindPose[hips])[1]
        delta = q_mul(q, (-qb[0], -qb[1], -qb[2], qb[3]))
        axes = model_axes(a.yaw_offset)
        yaw = math.radians(yaw_deg + a.yaw_offset)
        c, s = math.cos(yaw), math.sin(yaw)

        def to_world(v):
            v = q_rotate(delta, v)
            return v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c

        return (self._bone_world(hips, x, y, z, yaw_deg), to_world(axes["fwd"]), to_world(axes["right"]),
                to_world(axes["up"]))

    def draw_sheath(self, x, y, z, yaw_deg, with_sword):
        """腰の左に下げたさや（剣を持っていないときは剣が入っている）"""
        if self.asset is None or "sword" not in self.asset.props:
            return
        pos, fwd, right, up = self._hips_frame(x, y, z, yaw_deg)
        ox, oy, oz = config.SHEATH_OFFSET  # 左, 上, 前
        mouth = tuple(pos[i] - right[i] * ox + up[i] * oy + fwd[i] * oz for i in range(3))
        dx, dy, dz = config.SHEATH_DIR  # 左, 上, 前
        down = tuple(-right[i] * dx + up[i] * dy + fwd[i] * dz for i in range(3))
        sword_model.draw_sheath(mouth, down, tuple(-f for f in fwd), with_sword)

    def _draw_pistol(self, hand, bone_dir, spec):
        fwd, up = bone_dir(spec["forward"]), bone_dir(spec["up"])
        grip = _along(hand, bone_dir((0, 1, 0)), spec["grip_offset"])
        grip = (grip.x, grip.y, grip.z)
        color = rl.Color(*config.PISTOL_COLOR)
        rl.draw_cylinder_ex(_along(grip, up, -0.05), _along(grip, up, 0.05), 0.022, 0.022, 6, color)  # 握り
        top = _along(grip, up, 0.07)
        top = (top.x, top.y, top.z)
        rl.draw_cylinder_ex(_along(top, fwd, -0.06), _along(top, fwd, 0.16), 0.03, 0.03, 6, color)  # 本体
        rl.draw_cylinder_ex(_along(top, fwd, 0.16), _along(top, fwd, 0.2), 0.012, 0.012, 6, color)  # 銃口

    def _draw_capsule(self, x, y, z):
        r = config.CHARACTER_RADIUS
        h = config.CHARACTER_HEIGHT
        rl.draw_capsule(rl.Vector3(x, y + r, z), rl.Vector3(x, y + h - r, z), r, 16, 8, rl.Color(230, 140, 60, 255))


def _along(base, direction, k):
    return rl.Vector3(base[0] + direction[0] * k, base[1] + direction[1] * k, base[2] + direction[2] * k)


def _norm3(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _knuckle(joints):
    """指の付け根の関節（4つの骨の指は、1番目が手首から始まる骨なので2番目）"""
    return joints[-3] if len(joints) >= 3 else joints[0]
