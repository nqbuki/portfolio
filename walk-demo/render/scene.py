"""地面・箱・影・カメラの描画。"""

import math

import pyray as rl

import config


class FollowCamera:
    """キャラクターの後方上空からなめらかに追従するカメラ。"""

    def __init__(self, target, bounds=None):
        self.bounds = bounds  # カメラが出てはいけない範囲 (min_x, max_x, min_z, max_z)。道場の壁の内側
        self.yaw = math.radians(config.CAMERA_START_YAW_DEG)
        self.camera = rl.Camera3D(
            rl.Vector3(0, 0, 0), rl.Vector3(0, 0, 0), rl.Vector3(0, 1, 0), config.CAMERA_FOVY, rl.CAMERA_PERSPECTIVE
        )
        self.focus = list(target)
        self.snap(target)

    def _desired_position(self):
        fx, fy, fz = self.focus
        # yaw=0 のときカメラは -Z 側にいて +Z 方向を見る
        return (
            fx - math.sin(self.yaw) * config.CAMERA_DISTANCE,
            fy + config.CAMERA_HEIGHT - config.CAMERA_TARGET_HEIGHT,
            fz - math.cos(self.yaw) * config.CAMERA_DISTANCE,
        )

    def snap(self, target):
        self.focus = [target[0], target[1] + config.CAMERA_TARGET_HEIGHT, target[2]]
        self._apply()

    def update(self, target, rotate, dt):
        self.yaw += math.radians(config.CAMERA_ROTATE_SPEED_DEG) * rotate * dt
        goal = (target[0], target[1] + config.CAMERA_TARGET_HEIGHT, target[2])
        k = 1.0 - math.exp(-config.CAMERA_FOLLOW_SHARPNESS * dt)
        for i in range(3):
            self.focus[i] += (goal[i] - self.focus[i]) * k
        self._apply()

    def _apply(self):
        px, py, pz = self._desired_position()
        if self.bounds is not None:  # 壁の外に出ないように（壁の向こうから見ないように）
            x0, x1, z0, z1 = self.bounds
            px, pz = min(max(px, x0), x1), min(max(pz, z0), z1)
        self.camera.position = rl.Vector3(px, py, pz)
        self.camera.target = rl.Vector3(*self.focus)


def draw_ground():
    half = config.GROUND_SIZE / 2
    tile = config.GROUND_TILE
    n = int(config.GROUND_SIZE / tile)
    color_a = rl.Color(*config.GROUND_COLOR_A)
    color_b = rl.Color(*config.GROUND_COLOR_B)
    size = rl.Vector2(tile, tile)
    for ix in range(n):
        for iz in range(n):
            center = rl.Vector3(-half + (ix + 0.5) * tile, 0.0, -half + (iz + 0.5) * tile)
            rl.draw_plane(center, size, color_a if (ix + iz) % 2 == 0 else color_b)


def draw_boxes(boxes):
    for b in boxes:
        center = rl.Vector3((b.min_x + b.max_x) / 2, (b.min_y + b.max_y) / 2, (b.min_z + b.max_z) / 2)
        sx, sy, sz = b.max_x - b.min_x, b.max_y - b.min_y, b.max_z - b.min_z
        rl.draw_cube(center, sx, sy, sz, rl.Color(*b.color))
        rl.draw_cube_wires(center, sx, sy, sz, rl.Color(60, 60, 60, 120))


def draw_projectiles(projectiles):
    """弾は進む向きに伸びた細い線、魔法は光る玉で描く。"""
    for p in projectiles:
        spec = config.PROJECTILES[p.kind]
        color = rl.Color(*spec["color"])
        pos = rl.Vector3(p.x, p.y, p.z)
        if spec["length"] > 0.0:
            speed = max(1e-6, (p.vx ** 2 + p.vy ** 2 + p.vz ** 2) ** 0.5)
            k = spec["length"] / speed
            tail = rl.Vector3(p.x - p.vx * k, p.y - p.vy * k, p.z - p.vz * k)
            rl.draw_cylinder_ex(tail, pos, spec["radius"] * 0.3, spec["radius"], 6, color)
        else:
            rl.draw_sphere(pos, spec["radius"] * 0.55, rl.Color(255, 255, 255, 255))
            rl.draw_sphere(pos, spec["radius"], rl.Color(color.r, color.g, color.b, 120))


def draw_shadow(x, z, height_above, floor_y):
    """足元の丸い影。高いほど小さく薄くする。"""
    t = min(1.0, max(0.0, height_above / config.SHADOW_FADE_HEIGHT))
    scale = 1.0 - (1.0 - config.SHADOW_MIN_SCALE) * t
    alpha = int(config.SHADOW_ALPHA * (1.0 - 0.8 * t))
    rl.draw_cylinder(
        rl.Vector3(x, floor_y + 0.01, z), config.SHADOW_RADIUS * scale, config.SHADOW_RADIUS * scale, 0.005, 24,
        rl.Color(0, 0, 0, alpha),
    )
