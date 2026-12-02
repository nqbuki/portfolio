"""骨組み（リグ）ごとの骨の名前。共通の呼び名（hips, left_upper_arm ...）で書いておき、
2つのリグの間の対応表を自動で作る。pyray は使わない。

リグ：
  rigify  … human.glb（Quaternius Universal Animation Library。DEF-*）。アニメーションの元
  vrm     … VRoid などの VRM（J_Bip_*）
  umc     … Quaternius Ultimate Modular Characters（Hips, UpperArm.L ...）
  jnt     … 踊りの GLB（*_JNT）
  mixamo  … Mixamo（mixamorig:*）のアニメーション
"""

SIDES = (("left", "L"), ("right", "R"))
FINGERS = ("thumb", "index", "middle", "ring", "little")


def _rigify():
    m = {"hips": "DEF-hips", "spine": "DEF-spine.001", "chest": "DEF-spine.002", "upper_chest": "DEF-spine.003",
         "neck": "DEF-neck", "head": "DEF-head"}
    for side, s in SIDES:
        m.update({f"{side}_shoulder": f"DEF-shoulder.{s}", f"{side}_upper_arm": f"DEF-upper_arm.{s}",
                  f"{side}_lower_arm": f"DEF-forearm.{s}", f"{side}_hand": f"DEF-hand.{s}",
                  f"{side}_upper_leg": f"DEF-thigh.{s}", f"{side}_lower_leg": f"DEF-shin.{s}",
                  f"{side}_foot": f"DEF-foot.{s}", f"{side}_toes": f"DEF-toe.{s}"})
        for f, name in zip(FINGERS, ("thumb", "f_index", "f_middle", "f_ring", "f_pinky")):
            for n in (1, 2, 3):
                m[f"{side}_{f}{n}"] = f"DEF-{name}.0{n}.{s}"
    return m


def _vrm():
    m = {"hips": "J_Bip_C_Hips", "spine": "J_Bip_C_Spine", "chest": "J_Bip_C_Chest",
         "upper_chest": "J_Bip_C_UpperChest", "neck": "J_Bip_C_Neck", "head": "J_Bip_C_Head"}
    for side, s in SIDES:
        m.update({f"{side}_shoulder": f"J_Bip_{s}_Shoulder", f"{side}_upper_arm": f"J_Bip_{s}_UpperArm",
                  f"{side}_lower_arm": f"J_Bip_{s}_LowerArm", f"{side}_hand": f"J_Bip_{s}_Hand",
                  f"{side}_upper_leg": f"J_Bip_{s}_UpperLeg", f"{side}_lower_leg": f"J_Bip_{s}_LowerLeg",
                  f"{side}_foot": f"J_Bip_{s}_Foot", f"{side}_toes": f"J_Bip_{s}_ToeBase"})
        for f, name in zip(FINGERS, ("Thumb", "Index", "Middle", "Ring", "Little")):
            for n in (1, 2, 3):
                m[f"{side}_{f}{n}"] = f"J_Bip_{s}_{name}{n}"
    return m


def _umc():
    # Body は Hips の親で腰まわりの頂点が付いているので、腰と同じに動かす（hips_extra）
    m = {"hips": "Hips", "hips_extra": "Body", "spine": "Abdomen", "chest": "Torso", "upper_chest": "Chest", "neck": "Neck", "head": "Head"}
    for side, s in SIDES:
        m.update({f"{side}_shoulder": f"Shoulder.{s}", f"{side}_upper_arm": f"UpperArm.{s}",
                  f"{side}_lower_arm": f"LowerArm.{s}", f"{side}_hand": f"Wrist.{s}",
                  f"{side}_upper_leg": f"UpperLeg.{s}", f"{side}_lower_leg": f"LowerLeg.{s}",
                  f"{side}_foot": f"Foot.{s}"})
        # 指は動かさない（このモデルの指は人差し指・小指の2本＋親指で関節の数も違い、
        # human.glb の指の動きを移すと手のひらの中で曲がったり反り返ったりする）。指の形は ModelAsset が決める
    return m


def _jnt():
    m = {"hips": "hips_JNT", "spine": "spine_JNT", "chest": "spine1_JNT", "upper_chest": "spine2_JNT",
         "neck": "neck_JNT", "head": "head_JNT"}
    for side, s in (("left", "l"), ("right", "r")):
        m.update({f"{side}_shoulder": f"{s}_shoulder_JNT", f"{side}_upper_arm": f"{s}_arm_JNT",
                  f"{side}_lower_arm": f"{s}_forearm_JNT", f"{side}_hand": f"{s}_hand_JNT",
                  f"{side}_upper_leg": f"{s}_upleg_JNT", f"{side}_lower_leg": f"{s}_leg_JNT",
                  f"{side}_foot": f"{s}_foot_JNT", f"{side}_toes": f"{s}_toebase_JNT"})
        for f, name in zip(FINGERS, ("Thumb", "Index", "Middle", "Ring", "Pinky")):
            for n in (1, 2, 3):
                m[f"{side}_{f}{n}"] = f"{s}_hand{name}{n}_JNT"
    return m


def _mixamo():
    p = "mixamorig:"
    m = {"hips": p + "Hips", "spine": p + "Spine", "chest": p + "Spine1", "upper_chest": p + "Spine2",
         "neck": p + "Neck", "head": p + "Head"}
    for side, s in (("left", "Left"), ("right", "Right")):
        m.update({f"{side}_shoulder": f"{p}{s}Shoulder", f"{side}_upper_arm": f"{p}{s}Arm",
                  f"{side}_lower_arm": f"{p}{s}ForeArm", f"{side}_hand": f"{p}{s}Hand",
                  f"{side}_upper_leg": f"{p}{s}UpLeg", f"{side}_lower_leg": f"{p}{s}Leg",
                  f"{side}_foot": f"{p}{s}Foot", f"{side}_toes": f"{p}{s}ToeBase"})
        for f, name in zip(FINGERS, ("Thumb", "Index", "Middle", "Ring", "Pinky")):
            for n in (1, 2, 3):
                m[f"{side}_{f}{n}"] = f"{p}{s}Hand{name}{n}"
    return m


RIGS = {"rigify": _rigify(), "vrm": _vrm(), "umc": _umc(), "jnt": _jnt(), "mixamo": _mixamo()}


ALIASES = {"hips_extra": "hips"}  # 自分のリグにだけある呼び名 -> 元のリグで対応させる呼び名


def bone_map(src_rig, dst_rig):
    """{自分の骨の名前: 元の骨の名前}（両方のリグにある呼び名だけ）"""
    src, dst = RIGS[src_rig], RIGS[dst_rig]
    out = {}
    for k, name in dst.items():
        k2 = k if k in src else ALIASES.get(k)
        if k2 in src:
            out[name] = src[k2]
    return out


def finger_chains(rig, side):
    """物を握るときに曲げる指：[(関節の骨の名前, ...), ...]（付け根から先へ。親指は最後）"""
    if rig == "umc":  # 人差し指・小指の2本と親指（1番目の骨は手首から始まり、指の付け根までをおおう）
        s = "L" if side == "left" else "R"
        return [(f"Index1.{s}", f"Index2.{s}", f"Index3.{s}", f"Index4.{s}"),
                (f"Pinky1.{s}", f"Pinky2.{s}", f"Pinky3.{s}", f"Pinky4.{s}"), (f"Thumb2.{s}", f"Thumb3.{s}")]
    m = RIGS.get(rig, {})
    out = []
    for f in ("index", "middle", "ring", "little", "thumb"):
        names = tuple(m[k] for k in (f"{side}_{f}1", f"{side}_{f}2", f"{side}_{f}3") if k in m)
        if f == "thumb":
            names = names[1:]  # 親指の付け根は動かさない
        if names:
            out.append(names)
    return out


def bone_name(rig, canonical):
    """共通の呼び名（"right_hand" など）からそのリグの骨の名前"""
    return RIGS[rig].get(canonical)
