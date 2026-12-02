"""会場に立って踊り続けるキャラクター（操作はしない）。"""

import math
import os

import pyray as rl

import config
from game.animation import smoothstep
from game.world import Box
from render.character import ModelAsset


class Dancer:
    def __init__(self, settings):
        self.settings = settings
        self.asset = None
        self.x, self.y, self.z = settings["position"]
        self.yaw = settings["yaw_deg"]
        path = settings["path"]
        if not os.path.isfile(path):
            print(f"[dancer] {path} not found: no dancer")
            return
        asset = ModelAsset(path, settings)
        index = asset.anim_index.get(settings["anim"])
        if index is None:
            print(f"[dancer] animation '{settings['anim']}' not found: no dancer")
            asset.unload()
            return
        self.asset = asset
        # 踊りの一覧：(アニメーション, ループに使うフレーム数, 再生速度)
        self.dances = {"default": (asset.anims[index], asset.clip_length(index), settings["anim_speed"])}
        self._extra = []  # 追加で読み込んだアニメーション（後で解放する）
        together = settings.get("together")
        if together and os.path.isfile(together["path"]):
            count = rl.ffi.new("int *")
            ptr = rl.load_model_animations(together["path"], count)
            self._extra.append((ptr, count[0]))
            for i in range(count[0]):
                if rl.ffi.string(ptr[i].name).decode() == together["anim"]:
                    a = ptr[i]
                    self.dances["together"] = (a, max(1, a.keyframeCount - 1), together["anim_speed"])
        self.mode = "default"
        self.frame = 0.0
        self.blend_from = None  # つなぐ元の姿勢 (アニメーション, フレーム)。ループのつなぎ目と踊りの切り替えで使う
        self.blend_time = 0.0

    def set_together(self, on):
        """操作キャラクターと一緒に踊る踊りに切り替える / 元の踊りに戻す。"""
        mode = "together" if on and "together" in self.dances else "default"
        if self.asset is None or mode == self.mode:
            return
        anim, _, _ = self.dances[self.mode]
        self._start_blend(anim, self.frame)
        self.mode = mode
        self.frame = 0.0  # 最初から（操作キャラクターと始まりがそろう）

    def _start_blend(self, anim, frame):
        self.blend_from = (anim, frame)
        self.blend_time = 0.0

    @property
    def obstacle(self):
        """操作キャラクターがすり抜けないための見えない箱"""
        r = self.settings["radius"]
        return Box(self.x - r, 0.0, self.z - r, self.x + r, config.TARGET_HEIGHT, self.z + r)

    def update(self, dt):
        if self.asset is None:
            return
        anim, length, speed = self.dances[self.mode]
        self.frame += dt * config.ANIM_SAMPLE_FPS * speed
        if self.frame >= length - 1:
            # 最後まで踊ったら最初に戻る。最後と最初のポーズが違うので、少し時間をかけてつなぐ
            self._start_blend(anim, float(length - 1))
            self.frame = 0.0
        if self.blend_from is not None:
            self.blend_time += dt
            w = smoothstep(self.blend_time / self.settings["loop_blend_time"])
            src, src_frame = self.blend_from
            rl.update_model_animation_ex(self.asset.model, src, src_frame, anim, self.frame, w)
            if self.blend_time >= self.settings["loop_blend_time"]:
                self.blend_from = None
        else:
            rl.update_model_animation(self.asset.model, anim, self.frame)

    def draw(self, flash=0.0):
        """flash: 0〜1。攻撃が当たったとき赤く光らせる"""
        if self.asset is None:
            return
        tint = rl.Color(255, int(255 - 190 * flash), int(255 - 200 * flash), 255)
        s = self.asset.scale
        rl.draw_model_ex(
            self.asset.model,
            rl.Vector3(self.x, self.y + self.asset.y_offset, self.z),
            rl.Vector3(0, 1, 0),
            self.yaw + self.asset.yaw_offset,
            rl.Vector3(s, s, s),
            tint,
        )

    def hips_xz(self):
        """影を置く位置（踊りで腰が動くので、それに合わせる）"""
        if self.asset is None or self.asset.model.currentPose == rl.ffi.NULL:
            return self.x, self.z
        t = self.asset.model.currentPose[0].translation
        s = self.asset.scale
        a = math.radians(self.yaw + self.asset.yaw_offset)
        lx, lz = t.x * s, t.z * s
        return self.x + lx * math.cos(a) + lz * math.sin(a), self.z - lx * math.sin(a) + lz * math.cos(a)

    def unload(self):
        if self.asset is not None:
            for ptr, count in self._extra:
                rl.unload_model_animations(ptr, count)
            self.asset.unload()
