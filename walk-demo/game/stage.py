"""ステージの当たり判定（壁・柵・置き物）と立ち位置。pyray は使わない。見た目は render/stage.py。

dojo     ：四方を壁で囲んだ和風の道場
shrine   ：夕暮れの神社の境内（低い柵で囲む）
rooftop  ：夜のビルの屋上（手すりで囲み、室外機と貯水タンクがある）
warehouse：廃倉庫（レンガの壁で囲み、木箱・コンテナ・鉄の柱がある。写真の素材を貼ったリアル寄りのステージ）
training ：試し打ち場（木人・的・練習相手）
field    ：最初に作った広場（箱と木人と踊り手）
"""

import config
from game.world import Box, make_boxes

FIGHT_STAGES = ["dojo", "shrine", "rooftop", "warehouse"]


def _ring(half, height, thickness):
    """正方形の囲い（内側の半分の大きさ half）"""
    h, t, H = half, thickness, height
    return [
        Box(-h - t, 0.0, -h - t, h + t, H, -h),  # 手前（-Z）
        Box(-h - t, 0.0, h, h + t, H, h + t),  # 奥（+Z）
        Box(-h - t, 0.0, -h, -h, H, h),  # 右（-X）
        Box(h, 0.0, -h, h + t, H, h),  # 左（+X）
    ]


def dojo_walls():
    d = config.DOJO
    return _ring(d["half_size"], d["wall_height"], d["wall_thickness"])


def stage_boxes(stage):
    if stage == "dojo":
        return dojo_walls()
    if stage == "shrine":
        s = config.SHRINE
        # 柵（見た目より高くして、ジャンプで越えられないように）と、奥の拝殿・石灯籠
        boxes = _ring(s["half_size"], 2.5, 0.3)
        hx, hz, w, d = s["hall"]
        boxes.append(Box(hx - w / 2, 0.0, hz - d / 2, hx + w / 2, 4.0, hz + d / 2))
        for x, z in s["lanterns"]:
            boxes.append(Box(x - 0.35, 0.0, z - 0.35, x + 0.35, 1.6, z + 0.35))
        return boxes
    if stage == "rooftop":
        r = config.ROOFTOP
        boxes = _ring(r["half_size"], 2.5, 0.2)
        for x, z, w, h, d in r["units"]:
            boxes.append(Box(x - w / 2, 0.0, z - d / 2, x + w / 2, h, z + d / 2))
        return boxes
    if stage == "warehouse":
        w = config.WAREHOUSE
        boxes = _ring(w["half_size"], w["wall_height"], w["wall_thickness"])
        for x, z, sx, sy, sz in w["crates"] + [w["container"]]:
            boxes.append(Box(x - sx / 2, 0.0, z - sz / 2, x + sx / 2, sy, z + sz / 2))
        for x, z in w["columns"]:
            boxes.append(Box(x - 0.2, 0.0, z - 0.2, x + 0.2, w["wall_height"], z + 0.2))
        return boxes
    if stage == "training":
        t = config.TRAINING
        return _ring(t["half_size"], 2.5, 0.3) + make_boxes(t["boxes"])
    return make_boxes(config.BOXES)


def camera_bounds(stage):
    """カメラが出てはいけない範囲 (min_x, max_x, min_z, max_z)。無ければ None"""
    if stage == "dojo":
        h = config.DOJO["half_size"] - config.DOJO["camera_margin"]
        return (-h, h, -h, h)
    if stage == "warehouse":
        h = config.WAREHOUSE["half_size"] - config.WAREHOUSE["camera_margin"]
        return (-h, h, -h, h)
    return None


def spawn_points(stage):
    """(プレイヤー, 相手) の立ち位置 (x, z, 向き[deg])"""
    if stage == "training":
        return config.TRAINING["player_start"], config.TRAINING["sandbag_start"]
    return config.PLAYER_START, config.CPU_START
