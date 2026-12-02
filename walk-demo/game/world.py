"""空間に置く箱（当たり判定用の軸平行な直方体）。pyray は使わない。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float
    color: tuple = (180, 180, 180, 255)


def make_boxes(specs):
    """config.BOXES の (中心x, 中心z, 幅x, 高さy, 奥行きz, 色) から Box を作る。地面に置く。"""
    boxes = []
    for cx, cz, sx, sy, sz, color in specs:
        boxes.append(Box(cx - sx / 2, 0.0, cz - sz / 2, cx + sx / 2, sy, cz + sz / 2, tuple(color)))
    return boxes
