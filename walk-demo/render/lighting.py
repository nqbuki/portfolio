"""raylib 公式サンプルの基本ライティング用シェーダー（lighting.vs / lighting.fs）で陰影をつける。
VRM のキャラクターは、アニメ調の塗り（toon.fs：テクスチャの色のまま、光と影の2段階）で描く。

シェーダーを読み込めない環境では何もしない（そのまま描画される）。
"""

import os

import pyray as rl

import config

MAX_LIGHTS = 4  # シェーダー側の MAX_LIGHTS と同じ
LIGHT_DIRECTIONAL = 0


def _glsl_folder():
    version = rl.rl_get_version()
    if version in (rl.RL_OPENGL_33, rl.RL_OPENGL_43):
        return "glsl330"
    if version in (rl.RL_OPENGL_ES_20, rl.RL_OPENGL_ES_30):
        return "glsl100"
    if version == rl.RL_OPENGL_21:  # ARM 用の raylib（ラズパイ）。GLSL 3.30 が使えるならそちら
        return "glsl330" if _glsl_version() >= 330 else "glsl100"
    return None


_glsl_cache = []


def _glsl_version():
    """ドライバーが使える GLSL のバージョン（"3.30" -> 330）。分からなければ 0"""
    if not _glsl_cache:
        version = 0
        try:
            import ctypes
            import ctypes.util
            gl = ctypes.CDLL(ctypes.util.find_library("GL") or "libGL.so.1")
            gl.glGetString.restype = ctypes.c_char_p
            text = gl.glGetString(0x8B8C) or b""  # GL_SHADING_LANGUAGE_VERSION
            major, minor = text.split()[0].decode().split(".")[:2]
            version = int(major) * 100 + int(minor[:2])
        except (OSError, ValueError, AttributeError, IndexError):
            pass
        _glsl_cache.append(version)
    return _glsl_cache[0]


def _floats(values):
    return rl.ffi.new("float[]", list(values))


class Lighting:
    active_shader = None  # begin() から end() までの間の陰影のシェーダー（まとめたメッシュを同じ陰影で描くため）

    def __init__(self):
        self.shader = None
        self.toon = None
        self._active = False  # begin() から end() までの間
        self.outline = None  # 輪郭線のシェーダー（VRM のキャラクター用）
        if not config.USE_LIGHTING:
            return
        folder = _glsl_folder()
        if folder is None:
            print("[lighting] unsupported OpenGL version: lighting disabled")
            return
        vs = os.path.join(config.SHADER_DIR, folder, "lighting.vs")
        fs = os.path.join(config.SHADER_DIR, folder, "lighting.fs")
        if not (os.path.isfile(vs) and os.path.isfile(fs)):
            print(f"[lighting] shader files not found in {folder}: lighting disabled")
            return
        shader = rl.load_shader(vs, fs)
        if not rl.is_shader_valid(shader) or shader.id == rl.rl_get_shader_id_default():
            print("[lighting] shader failed to compile: lighting disabled")
            return
        self.shader = shader
        self.view_loc = rl.get_shader_location(shader, "viewPos")
        shader.locs[rl.SHADER_LOC_VECTOR_VIEW] = self.view_loc
        toon_fs = os.path.join(config.SHADER_DIR, folder, "toon.fs")
        if os.path.isfile(toon_fs):
            toon = rl.load_shader(vs, toon_fs)
            if rl.is_shader_valid(toon) and toon.id != rl.rl_get_shader_id_default():
                self.toon = toon
        ovs = os.path.join(config.SHADER_DIR, folder, "outline.vs")
        ofs = os.path.join(config.SHADER_DIR, folder, "outline.fs")
        if config.TOON_OUTLINE and os.path.isfile(ovs) and os.path.isfile(ofs):
            outline = rl.load_shader(ovs, ofs)
            if rl.is_shader_valid(outline) and outline.id != rl.rl_get_shader_id_default():
                self.outline = outline
                self._outline_width_loc = rl.get_shader_location(outline, "outlineWidth")
                rl.set_shader_value(outline, rl.get_shader_location(outline, "outlineColor"),
                                    _floats(config.TOON_OUTLINE_COLOR), rl.SHADER_UNIFORM_VEC4)
        self.set_lights(config.LIGHTS, config.AMBIENT)
        self._set_toon(config.TOON_LIGHT)
        print(f"[lighting] using {folder}/lighting.vs, lighting.fs" + (", toon.fs" if self.toon else ""))

    def set_lights(self, lights, ambient):
        """光の向き・色と環境光を変える（ステージごと）"""
        if not self.enabled:
            return
        self._set_vec(rl.get_shader_location(self.shader, "ambient"), ambient)
        for i in range(MAX_LIGHTS):
            self._set_light(i, lights[i] if i < len(lights) else None)

    def use_stage(self, stage):
        lights, ambient = config.STAGE_LIGHTS.get(stage, (config.LIGHTS, config.AMBIENT))
        self.set_lights(lights, ambient)
        self._set_toon(config.STAGE_TOON_LIGHT.get(stage, config.TOON_LIGHT))

    def _set_toon(self, light):
        """アニメ調の塗りの光：(光の向き, 光の色, 影の側の明るさ)"""
        if self.toon is None:
            return
        direction, color, shade = light
        sh = self.toon
        rl.set_shader_value(sh, rl.get_shader_location(sh, "toonLightDir"), _floats(direction), rl.SHADER_UNIFORM_VEC3)
        rl.set_shader_value(sh, rl.get_shader_location(sh, "toonLightColor"), _floats(color), rl.SHADER_UNIFORM_VEC4)
        rl.set_shader_value(sh, rl.get_shader_location(sh, "toonShade"), _floats([shade]), rl.SHADER_UNIFORM_FLOAT)

    @property
    def enabled(self):
        return self.shader is not None

    def _set_vec(self, loc, values):
        kind = {3: rl.SHADER_UNIFORM_VEC3, 4: rl.SHADER_UNIFORM_VEC4}[len(values)]
        rl.set_shader_value(self.shader, loc, _floats(values), kind)

    def _set_light(self, i, light):
        loc = lambda name: rl.get_shader_location(self.shader, f"lights[{i}].{name}")
        rl.set_shader_value(self.shader, loc("enabled"), rl.ffi.new("int *", int(light is not None)), rl.SHADER_UNIFORM_INT)
        if light is None:
            return
        direction, color = light
        rl.set_shader_value(self.shader, loc("type"), rl.ffi.new("int *", LIGHT_DIRECTIONAL), rl.SHADER_UNIFORM_INT)
        # 平行光源：position から target へ向かう向き
        self._set_vec(loc("position"), [-d for d in direction])
        self._set_vec(loc("target"), (0.0, 0.0, 0.0))
        self._set_vec(loc("color"), color)

    def apply_to_model(self, model, toon=False):
        """toon=True：アニメ調の塗り（VRM のキャラクター用）"""
        shader = self.toon if toon and self.toon is not None else self.shader
        if shader is not None:
            for i in range(model.materialCount):
                model.materials[i].shader = shader

    def draw_outline(self, model, position, angle_deg, scale):
        """輪郭線：同じモデルを、輪郭線のシェーダー・表の面を描かない設定でもう一度描く"""
        if self.outline is None:
            return
        rl.set_shader_value(self.outline, self._outline_width_loc,
                            _floats([config.TOON_OUTLINE_WIDTH / scale]), rl.SHADER_UNIFORM_FLOAT)
        # cffi の構造体のフィールドは参照なので、id と locs をコピーして覚えておく
        saved = [(model.materials[i].shader.id, model.materials[i].shader.locs) for i in range(model.materialCount)]
        for i in range(model.materialCount):
            model.materials[i].shader = self.outline
        active = self._active
        if active:  # 陰影のシェーダーが有効なままだと輪郭線のシェーダーが使われないことがある
            rl.end_shader_mode()
        rl.rl_enable_backface_culling()
        rl.rl_set_cull_face(rl.RL_CULL_FACE_FRONT)
        rl.draw_model_ex(model, position, rl.Vector3(0, 1, 0), angle_deg, rl.Vector3(scale, scale, scale), rl.WHITE)
        rl.rl_set_cull_face(rl.RL_CULL_FACE_BACK)
        for i, (sid, locs) in enumerate(saved):
            model.materials[i].shader.id = sid
            model.materials[i].shader.locs = locs
        if active:
            rl.begin_shader_mode(self.shader)

    def update(self, camera):
        if self.enabled:
            p = camera.position
            self._set_vec(self.view_loc, (p.x, p.y, p.z))

    def begin(self):
        """これ以降の draw_cube などにも陰影をつける。"""
        if self.enabled:
            rl.begin_shader_mode(self.shader)
            self._active = True
            Lighting.active_shader = self.shader

    def end(self):
        if self.enabled:
            rl.end_shader_mode()
            self._active = False
            Lighting.active_shader = None

    def unload(self):
        if self.enabled:
            rl.unload_shader(self.shader)
        if self.toon is not None:
            rl.unload_shader(self.toon)
        if self.outline is not None:
            rl.unload_shader(self.outline)
