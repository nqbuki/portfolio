"""raylib で読めない GLB / glTF / VRM を読める形に直して、GLB として別ファイルに保存する。

  uv run python tools/fix_glb.py 入力(.glb/.gltf/.vrm) 出力.glb [--drop-colors] [--bind-from-ibm] [--drop-mesh=名前] [--compact] [--prune-joints] [--shrink-textures=1024]

いつも直す内容：
- 1頂点に5本以上の骨が効いている（JOINTS_1 / WEIGHTS_1 がある）
  raylib 6.0 は4本までしか扱えず、JOINTS_1 で JOINTS_0 が上書きされてモデルが消える。
  効きの大きい上位4本に絞り、合計が1になるよう直す。
- スキン（骨のセット）が2つ以上ある
  メッシュが使っていないスキンを消す。
- 中身の無いアニメーション（Mixamo の FBX を変換すると入る "Take 001" など）
  raylib が読むときに困るので消す。

オプション：
--drop-colors   頂点の色（COLOR_0）を消す。raylib は頂点の色を掛けるので、黒や透明の頂点色があると
                体が見えなくなる（VRoid の一部のモデル）
--bind-from-ibm 骨の基本姿勢を、メッシュを骨に付けたときの姿勢（inverseBindMatrices）に合わせる。
                raylib はノードの姿勢を基本姿勢として使うため、この2つが違うモデル（腕を下ろした姿勢で
                書き出されたもの）では手足が引き伸ばされる（Quaternius Ultimate Modular Characters）
--drop-mesh=名前 その名前のメッシュを表示しない（モデルに付いている小物を外す。複数指定できる）
--compact       部品ごとに使っている頂点だけを持たせ、表情（morph target）と使われていないデータを消す。
                VRoid の VRM は全部品が1つの頂点データを共有しているため、raylib で読むと頂点の数が
                何十倍にもなり、アニメーションがとても重くなる（1人 70 万頂点 -> 数万頂点）
--shrink-textures=N  色の画像（baseColor）だけを残して N×N 以下に縮める。法線・発光・陰影などの画像は
                使わないので外す（中身を 1×1 の画像にする）。VRM は大きな画像がたくさん入っていて、
                読み込みに時間がかかる（キャラクター選びで画面が止まる）
--prune-joints  骨が 256 本以上あるとき、頂点の付いていない骨をスキンから外す。raylib は頂点の骨の番号を
                0〜255 でしか持てず、それより後ろの骨に付いた頂点（足など）がねじれるため
"""

import base64
import json
import math
import struct
import sys

COMPONENT = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}


def read_glb(path):
    data = open(path, "rb").read()
    magic, _version, _length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise SystemExit(f"{path} は GLB ではありません")
    offset, doc, binary = 12, None, b""
    while offset < len(data):
        size, kind = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8 : offset + 8 + size]
        if kind == 0x4E4F534A:  # JSON
            doc = json.loads(chunk)
        elif kind == 0x004E4942:  # BIN
            binary = bytearray(chunk)
        offset += 8 + size
    return doc, binary


def read_any(path):
    """GLB / VRM（中身は GLB）/ glTF（バッファを data URI で埋め込んだもの）を読む"""
    if path.lower().endswith(".gltf"):
        doc = json.load(open(path, encoding="utf-8"))
        buffers = doc.get("buffers", [])
        if len(buffers) != 1 or not buffers[0].get("uri", "").startswith("data:"):
            raise SystemExit("バッファが1つで埋め込み（data URI）の glTF だけに対応しています")
        binary = bytearray(base64.b64decode(buffers[0]["uri"].split(",", 1)[1]))
        buffers[0].pop("uri")
        buffers[0]["byteLength"] = len(binary)
        return doc, binary
    return read_glb(path)


def drop_colors(doc):
    n = 0
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            if prim["attributes"].pop("COLOR_0", None) is not None:
                n += 1
    if n:
        print(f"  頂点の色を消しました（{n} か所）")
    return n


# ---------------------------------------------------------------- 4x4 行列（glTF と同じ列優先、m[列*4+行]）
def m_mul(a, b):
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def m_inverse(m):
    """アフィン変換（最後の行が 0 0 0 1）の逆行列"""
    a = [[m[c * 4 + r] for c in range(3)] for r in range(3)]  # 3x3 部分 a[r][c]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    inv = [[0.0] * 3 for _ in range(3)]
    for r in range(3):
        for c in range(3):
            rows = [i for i in range(3) if i != c]
            cols = [j for j in range(3) if j != r]
            minor = a[rows[0]][cols[0]] * a[rows[1]][cols[1]] - a[rows[0]][cols[1]] * a[rows[1]][cols[0]]
            inv[r][c] = (-1) ** (r + c) * minor / det
    t = [m[12], m[13], m[14]]
    it = [-sum(inv[r][k] * t[k] for k in range(3)) for r in range(3)]
    out = [0.0] * 16
    for c in range(3):
        for r in range(3):
            out[c * 4 + r] = inv[r][c]
    out[12], out[13], out[14], out[15] = it[0], it[1], it[2], 1.0
    return out


def m_from_trs(node):
    if "matrix" in node:
        return list(node["matrix"])
    tx, ty, tz = node.get("translation", (0, 0, 0))
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    r = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w),
         2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w),
         2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]
    return [r[0] * sx, r[1] * sx, r[2] * sx, 0, r[3] * sy, r[4] * sy, r[5] * sy, 0,
            r[6] * sz, r[7] * sz, r[8] * sz, 0, tx, ty, tz, 1]


def m_to_trs(m):
    t = [m[12], m[13], m[14]]
    s = [math.sqrt(m[c * 4] ** 2 + m[c * 4 + 1] ** 2 + m[c * 4 + 2] ** 2) or 1.0 for c in range(3)]
    r = [[m[c * 4 + row] / s[c] for c in range(3)] for row in range(3)]  # r[row][col]
    tr = r[0][0] + r[1][1] + r[2][2]
    if tr > 0:
        k = math.sqrt(tr + 1.0) * 2
        q = ((r[2][1] - r[1][2]) / k, (r[0][2] - r[2][0]) / k, (r[1][0] - r[0][1]) / k, 0.25 * k)
    elif r[0][0] > r[1][1] and r[0][0] > r[2][2]:
        k = math.sqrt(1.0 + r[0][0] - r[1][1] - r[2][2]) * 2
        q = (0.25 * k, (r[0][1] + r[1][0]) / k, (r[0][2] + r[2][0]) / k, (r[2][1] - r[1][2]) / k)
    elif r[1][1] > r[2][2]:
        k = math.sqrt(1.0 + r[1][1] - r[0][0] - r[2][2]) * 2
        q = ((r[0][1] + r[1][0]) / k, 0.25 * k, (r[1][2] + r[2][1]) / k, (r[0][2] - r[2][0]) / k)
    else:
        k = math.sqrt(1.0 + r[2][2] - r[0][0] - r[1][1]) * 2
        q = ((r[0][2] + r[2][0]) / k, (r[1][2] + r[2][1]) / k, 0.25 * k, (r[1][0] - r[0][1]) / k)
    n = math.sqrt(sum(v * v for v in q))
    return t, [v / n for v in q], s


def bind_from_ibm(doc, binary):
    """骨のノードの姿勢を、inverseBindMatrices から求めた姿勢に置き換える"""
    skins = doc.get("skins", [])
    if not skins or "inverseBindMatrices" not in skins[0]:
        return 0
    skin = skins[0]
    acc = doc["accessors"][skin["inverseBindMatrices"]]
    view = doc["bufferViews"][acc["bufferView"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride") or 64
    joints = skin["joints"]
    world = {j: m_inverse(list(struct.unpack_from("<16f", binary, start + i * stride))) for i, j in enumerate(joints)}
    nodes = doc["nodes"]
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i

    def node_world(i):  # 骨でないノードは今の姿勢のまま
        if i in world:
            return world[i]
        m = m_from_trs(nodes[i])
        return m_mul(node_world(parent[i]), m) if i in parent else m

    for j in joints:
        p = parent.get(j)
        local = m_mul(m_inverse(node_world(p)), world[j]) if p is not None else world[j]
        t, q, s = m_to_trs(local)
        node = nodes[j]
        node.pop("matrix", None)
        node["translation"], node["rotation"], node["scale"] = t, q, s
    print(f"  骨の基本姿勢を inverseBindMatrices に合わせました（{len(joints)} 本）")
    return 1


def drop_mesh(doc, name):
    n = 0
    for node in doc.get("nodes", []):
        if "mesh" in node and doc["meshes"][node["mesh"]].get("name") == name:
            node.pop("mesh")
            node.pop("skin", None)
            n += 1
    if n:
        print(f"  メッシュ {name} を外しました")
    return n


# ---------------------------------------------------------------- 部品ごとに頂点を分ける
TYPE_SIZE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
COMP = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}


def _read_acc(doc, binary, index):
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    fmt = COMP[acc["componentType"]]
    n = TYPE_SIZE[acc["type"]]
    size = struct.calcsize(fmt) * n
    stride = view.get("byteStride") or size
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    return [struct.unpack_from(f"<{n}{fmt}", binary, start + i * stride) for i in range(acc["count"])], acc


def _add_acc(doc, binary, values, comp, typ, normalized=False, with_minmax=False):
    """値を binary の最後に足して、新しい bufferView と accessor を作る（番号を返す）"""
    fmt = COMP[comp]
    pad = -len(binary) % 4
    binary.extend(b"\0" * pad)
    offset = len(binary)
    for v in values:
        binary.extend(struct.pack(f"<{len(v)}{fmt}", *v))
    doc["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": len(binary) - offset})
    acc = {"bufferView": len(doc["bufferViews"]) - 1, "componentType": comp, "count": len(values), "type": typ}
    if normalized:
        acc["normalized"] = True
    if with_minmax and values:
        acc["min"] = [min(v[i] for v in values) for i in range(len(values[0]))]
        acc["max"] = [max(v[i] for v in values) for i in range(len(values[0]))]
    doc["accessors"].append(acc)
    return len(doc["accessors"]) - 1


def compact_primitives(doc, binary):
    """部品（primitive）ごとに、使っている頂点だけの頂点データを作り直す。
    VRoid の VRM は全部品が1つの大きな頂点データを共有していて、raylib は部品ごとにそれを丸ごと写すため、
    頂点の数が何十倍にもなりアニメーションがとても重くなる。表情（morph target）も raylib は使わないので消す。"""
    before = after = 0
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            prim.pop("targets", None)
            if "indices" not in prim:
                continue
            idx, _ = _read_acc(doc, binary, prim["indices"])
            idx = [i[0] for i in idx]
            used = sorted(set(idx))
            remap = {old: new for new, old in enumerate(used)}
            before += doc["accessors"][prim["attributes"]["POSITION"]]["count"]
            after += len(used)
            for name, a in list(prim["attributes"].items()):
                vals, acc = _read_acc(doc, binary, a)
                prim["attributes"][name] = _add_acc(doc, binary, [vals[i] for i in used], acc["componentType"],
                                                   acc["type"], acc.get("normalized", False), name == "POSITION")
            comp = 5123 if len(used) < 65536 else 5125
            prim["indices"] = _add_acc(doc, binary, [(remap[i],) for i in idx], comp, "SCALAR")
        mesh.pop("extras", None)
    if before:
        print(f"  部品ごとの頂点の数の合計：{before} -> {after}")
    return 1 if before else 0


def drop_unused_data(doc, binary):
    """どこからも使われていない accessor・bufferView を消して、binary を詰め直す"""
    used_acc = set()
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            used_acc.update(prim["attributes"].values())
            if "indices" in prim:
                used_acc.add(prim["indices"])
            for t in prim.get("targets", []):
                used_acc.update(t.values())
    for skin in doc.get("skins", []):
        if "inverseBindMatrices" in skin:
            used_acc.add(skin["inverseBindMatrices"])
    for anim in doc.get("animations", []):
        for s in anim["samplers"]:
            used_acc.update((s["input"], s["output"]))
    acc_map = {old: new for new, old in enumerate(sorted(used_acc))}
    accessors = [doc["accessors"][i] for i in sorted(used_acc)]
    used_view = {a["bufferView"] for a in accessors if "bufferView" in a}
    used_view.update(img["bufferView"] for img in doc.get("images", []) if "bufferView" in img)
    view_map = {}
    new_bin = bytearray()
    views = []
    for old in sorted(used_view):
        v = dict(doc["bufferViews"][old])
        new_bin.extend(b"\0" * (-len(new_bin) % 4))
        start = v.get("byteOffset", 0)
        data = binary[start:start + v["byteLength"]]
        v["byteOffset"] = len(new_bin)
        new_bin.extend(data)
        view_map[old] = len(views)
        views.append(v)
    for a in accessors:
        if "bufferView" in a:
            a["bufferView"] = view_map[a["bufferView"]]
    for img in doc.get("images", []):
        if "bufferView" in img:
            img["bufferView"] = view_map[img["bufferView"]]
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            prim["attributes"] = {k: acc_map[v] for k, v in prim["attributes"].items()}
            if "indices" in prim:
                prim["indices"] = acc_map[prim["indices"]]
            if "targets" in prim:
                prim["targets"] = [{k: acc_map[v] for k, v in t.items()} for t in prim["targets"]]
    for skin in doc.get("skins", []):
        if "inverseBindMatrices" in skin:
            skin["inverseBindMatrices"] = acc_map[skin["inverseBindMatrices"]]
    for anim in doc.get("animations", []):
        for s in anim["samplers"]:
            s["input"], s["output"] = acc_map[s["input"]], acc_map[s["output"]]
    vrm = doc.get("extensions", {}).get("VRM")
    if vrm:  # 表情（morph target）を消したので、表情の設定も空にする
        for group in vrm.get("blendShapeMaster", {}).get("blendShapeGroups", []):
            group["binds"] = []
    old_size = len(binary)
    doc["accessors"], doc["bufferViews"] = accessors, views
    doc["buffers"] = [{"byteLength": len(new_bin)}]
    binary[:] = new_bin
    print(f"  使われていないデータを消しました：{old_size // 1024} KB -> {len(new_bin) // 1024} KB")
    return 1


# ---------------------------------------------------------------- 骨の数を減らす
def prune_joints(doc, binary):
    """頂点が付いていない骨をスキンから外して、骨の番号を 256 未満に収める。
    raylib は頂点ごとの骨の番号を 0〜255 でしか持てないので、骨が 256 本以上あるモデル（揺れ物の骨が多い VRM）では、
    256 番より後ろの骨に付いた頂点が別の骨に付いてしまい、足などがねじれる。
    頂点が付いている骨、その親たち、人の形の骨（J_Bip_*・VRM の humanoid）は残す。"""
    skins = doc.get("skins", [])
    if not skins:
        return 0
    joints = skins[0]["joints"]
    if len(joints) <= 256:
        return 0
    nodes = doc["nodes"]
    parent = {}
    for i, n in enumerate(nodes):
        for c in n.get("children", []):
            parent[c] = i
    used = set()
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            if "JOINTS_0" not in prim["attributes"]:
                continue
            js, _ = _read_acc(doc, binary, prim["attributes"]["JOINTS_0"])
            ws, _ = _read_acc(doc, binary, prim["attributes"]["WEIGHTS_0"])
            for jj, ww in zip(js, ws):
                used.update(joints[x] for x, w in zip(jj, ww) if w > 0)
    keep = set(used)
    humanoid = doc.get("extensions", {}).get("VRM", {}).get("humanoid", {}).get("humanBones", [])
    keep.update(b["node"] for b in humanoid)
    keep.update(j for j in joints if nodes[j].get("name", "").startswith("J_Bip_"))
    for j in list(keep):  # 親もたどれるように残す
        p = parent.get(j)
        while p is not None:
            if p in joints:
                keep.add(p)
            p = parent.get(p)
    new_joints = [j for j in joints if j in keep]
    if len(new_joints) > 256:
        print(f"  骨を減らしても {len(new_joints)} 本あり、256 本に収まりません")
        return 0
    index = {j: i for i, j in enumerate(new_joints)}
    remap = [index.get(j, 0) for j in joints]
    for mesh in doc.get("meshes", []):  # 頂点の骨の番号を付け直す
        for prim in mesh["primitives"]:
            if "JOINTS_0" not in prim["attributes"]:
                continue
            ai = prim["attributes"]["JOINTS_0"]
            js, acc = _read_acc(doc, binary, ai)
            ws, _ = _read_acc(doc, binary, prim["attributes"]["WEIGHTS_0"])
            values = [tuple(remap[x] if w > 0 else 0 for x, w in zip(jj, ww)) for jj, ww in zip(js, ws)]
            prim["attributes"]["JOINTS_0"] = _add_acc(doc, binary, values, acc["componentType"], "VEC4")
    for skin in skins:  # どのスキンも同じ骨の並びにする（VRoid はスキンが3つで中身は同じ）
        if "inverseBindMatrices" in skin:
            mats, _ = _read_acc(doc, binary, skin["inverseBindMatrices"])
            by_joint = dict(zip(skin["joints"], mats))
            skin["inverseBindMatrices"] = _add_acc(doc, binary, [by_joint[j] for j in new_joints], 5126, "MAT4")
        skin["joints"] = list(new_joints)
    print(f"  頂点の付いていない骨を外しました：{len(joints)} -> {len(new_joints)} 本")
    return 1


def write_glb(path, doc, binary):
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    binary = bytes(binary) + b"\0" * (-len(binary) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def accessor_view(doc, index):
    """VEC4 アクセサの (各要素の書式, 要素の大きさ, 先頭位置, 間隔, 個数)"""
    acc = doc["accessors"][index]
    if acc.get("sparse") or acc["type"] != "VEC4":
        raise SystemExit("この形式の JOINTS/WEIGHTS には対応していません")
    view = doc["bufferViews"][acc["bufferView"]]
    fmt, size = COMPONENT[acc["componentType"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride") or size * 4
    return fmt, size, start, stride, acc["count"], acc.get("normalized", False)


def read_vec4(doc, binary, index):
    fmt, _size, start, stride, count, normalized = accessor_view(doc, index)
    scale = {"B": 255.0, "H": 65535.0}.get(fmt, 1.0) if normalized else 1.0
    return [tuple(v / scale for v in struct.unpack_from("<4" + fmt, binary, start + i * stride)) for i in range(count)]


def write_vec4(doc, binary, index, values):
    fmt, _size, start, stride, _count, normalized = accessor_view(doc, index)
    scale = {"B": 255.0, "H": 65535.0}.get(fmt, 1.0) if normalized else 1.0
    for i, v in enumerate(values):
        packed = [round(x * scale) if fmt != "f" else x for x in v]
        struct.pack_into("<4" + fmt, binary, start + i * stride, *packed)


def limit_influences(doc, binary):
    changed = 0
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            attrs = prim["attributes"]
            if "JOINTS_1" not in attrs:
                continue
            j_sets = [read_vec4(doc, binary, attrs[f"JOINTS_{n}"]) for n in range(8) if f"JOINTS_{n}" in attrs]
            w_sets = [read_vec4(doc, binary, attrs[f"WEIGHTS_{n}"]) for n in range(8) if f"WEIGHTS_{n}" in attrs]
            joints_out, weights_out = [], []
            for v in range(len(j_sets[0])):
                pairs = []
                for js, ws in zip(j_sets, w_sets):
                    pairs.extend(zip(js[v], ws[v]))
                pairs = sorted((p for p in pairs if p[1] > 0.0), key=lambda p: -p[1])[:4]
                total = sum(w for _, w in pairs) or 1.0
                pairs += [(0, 0.0)] * (4 - len(pairs))
                joints_out.append(tuple(int(j) for j, _ in pairs))
                weights_out.append(tuple(w / total for _, w in pairs))
            write_vec4(doc, binary, attrs["JOINTS_0"], joints_out)
            write_vec4(doc, binary, attrs["WEIGHTS_0"], weights_out)
            for n in range(1, 8):
                attrs.pop(f"JOINTS_{n}", None)
                attrs.pop(f"WEIGHTS_{n}", None)
            changed += 1
            print(f"  {mesh.get('name')}: 骨の影響を1頂点4本までに絞りました（{len(joints_out)} 頂点）")
    return changed


def drop_unused_skins(doc):
    skins = doc.get("skins", [])
    used = sorted({n["skin"] for n in doc.get("nodes", []) if "skin" in n})
    if len(skins) <= 1 or len(used) == len(skins):
        return 0
    remap = {old: new for new, old in enumerate(used)}
    doc["skins"] = [skins[i] for i in used]
    for n in doc["nodes"]:
        if "skin" in n:
            n["skin"] = remap[n["skin"]]
    print(f"  使われていないスキンを {len(skins) - len(used)} 個消しました")
    return 1


def _png_1x1():
    """1x1 の透明な PNG"""
    import pyray as rl
    im = rl.gen_image_color(1, 1, rl.Color(255, 255, 255, 0))
    size = rl.ffi.new("int *")
    ptr = rl.export_image_to_memory(im, ".png", size)
    data = bytes(rl.ffi.buffer(ptr, size[0]))
    rl.mem_free(ptr)
    rl.unload_image(im)
    return data


def shrink_textures(doc, binary, max_size):
    """色の画像だけ残して max_size 以下に縮める（raylib の画像の読み書きを使う）"""
    import pyray as rl
    rl.set_trace_log_level(rl.LOG_WARNING)
    used = set()
    for mat in doc.get("materials", []):
        for key in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            mat.pop(key, None)
        pbr = mat.get("pbrMetallicRoughness", {})
        pbr.pop("metallicRoughnessTexture", None)
        if "baseColorTexture" in pbr:
            used.add(doc["textures"][pbr["baseColorTexture"]["index"]].get("source"))
    tiny = _png_1x1()
    shrunk = dropped = 0
    for i, img in enumerate(doc.get("images", [])):
        if "bufferView" not in img:
            continue
        view = doc["bufferViews"][img["bufferView"]]
        start = view.get("byteOffset", 0)
        data = bytes(binary[start:start + view["byteLength"]])
        if i not in used:
            new, img["mimeType"] = tiny, "image/png"
            dropped += 1
        else:
            ext = ".png" if data[1:4] == b"PNG" else ".jpg"
            im = rl.load_image_from_memory(ext, data, len(data))
            if max(im.width, im.height) <= max_size:
                rl.unload_image(im)
                continue
            k = max_size / max(im.width, im.height)
            rl.image_resize(rl.ffi.addressof(im), max(1, round(im.width * k)), max(1, round(im.height * k)))
            size = rl.ffi.new("int *")
            ptr = rl.export_image_to_memory(im, ".png", size)
            new = bytes(rl.ffi.buffer(ptr, size[0]))
            rl.mem_free(ptr)
            rl.unload_image(im)
            img["mimeType"] = "image/png"
            shrunk += 1
        binary.extend(bytes(-len(binary) % 4))
        view["byteOffset"], view["byteLength"] = len(binary), len(new)
        binary.extend(new)
    print(f"  画像：{shrunk} 枚を {max_size} 以下に縮め、使わない {dropped} 枚を外しました")
    return shrunk + dropped


def drop_empty_animations(doc):
    anims = doc.get("animations", [])
    keep = [a for a in anims if a.get("channels")]
    if len(keep) == len(anims):
        return 0
    for a in anims:
        if not a.get("channels"):
            print(f"  中身の無いアニメーション '{a.get('name')}' を消しました")
    doc["animations"] = keep
    return len(anims) - len(keep)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opts = [a for a in sys.argv[1:] if a.startswith("--")]
    if len(args) != 2:
        raise SystemExit(__doc__)
    src, dst = args
    doc, binary = read_any(src)
    print(f"{src}:")
    changed = limit_influences(doc, binary) + drop_unused_skins(doc) + drop_empty_animations(doc)
    if "--drop-colors" in opts:
        changed += drop_colors(doc)
    if "--bind-from-ibm" in opts:
        changed += bind_from_ibm(doc, binary)
    for opt in opts:
        if opt.startswith("--drop-mesh="):
            changed += drop_mesh(doc, opt.split("=", 1)[1])
    if "--prune-joints" in opts:
        changed += prune_joints(doc, binary)
    shrink = [o for o in opts if o.startswith("--shrink-textures")]
    if shrink:
        changed += shrink_textures(doc, binary, int(shrink[0].split("=", 1)[1]) if "=" in shrink[0] else 1024)
    if "--compact" in opts:
        changed += compact_primitives(doc, binary)
    if "--compact" in opts or "--prune-joints" in opts or shrink:
        changed += drop_unused_data(doc, binary)
    if not changed:
        print("  直すところはありませんでした")
    write_glb(dst, doc, binary)
    print(f"-> {dst}")


if __name__ == "__main__":
    main()
