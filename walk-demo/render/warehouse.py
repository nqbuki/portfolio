"""廃倉庫のステージの見た目：写真の素材（Poly Haven, CC0）を貼った床・レンガの壁・鉄の柱と梁・木箱・コンテナ・
シャッター、天窓から差す光の筋と舞うほこり。日の光の影（光から見た深さの画像）を落とす。

使い方（Session）：
  stage = get()                          # 最初に使うときに読み込む（素材・シェーダー・影の画像）
  stage.render_shadows(draw_casters)     # begin_drawing の後・begin_mode_3d の前。影を落とす物を光から描く
  stage.draw_static()                    # begin_mode_3d の中。床・壁・置き物
  stage.draw_glow(time)                  # 半透明の物（光の筋・ほこり）。最後のほうに描く
シェーダーが使えない環境では、色だけの箱で描く。
"""

import math
import os
import random

import pyray as rl

import config
from render.lighting import _glsl_folder

TEX_DIR = "assets/textures/warehouse"
_instance = None


def get():
    global _instance
    if _instance is None:
        _instance = Warehouse()
    return _instance


def unload():
    global _instance
    if _instance is not None:
        _instance.unload()
        _instance = None


def _floats(values):
    return rl.ffi.new("float[]", list(values))


def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


class Warehouse:
    def __init__(self):
        w = self.cfg = config.WAREHOUSE
        self.shader = None
        self.textures = []
        self.models = {}  # 素材の名前 -> 1×1×1 の箱の Model（大きさは描くときに変える）
        self.shadow_fbo = 0
        self.shadow_tex = 0
        folder = _glsl_folder()
        if folder is not None:
            vs = os.path.join(config.SHADER_DIR, folder, "lighting.vs")
            fs = os.path.join(config.SHADER_DIR, folder, "warehouse.fs")
            shader = rl.load_shader(vs, fs)
            if rl.is_shader_valid(shader) and shader.id != rl.rl_get_shader_id_default():
                self.shader = shader
        self.has_shadows = self.shader is not None and folder == "glsl330"
        for name, (base, tile, strength) in w["materials"].items():
            model = rl.load_model_from_mesh(rl.gen_mesh_cube(1.0, 1.0, 1.0))
            diff = self._texture(f"{base}_diff.jpg")
            nor = self._texture(f"{base}_nor_gl.jpg")
            mat = model.materials[0]
            mat.maps[rl.MATERIAL_MAP_ALBEDO].texture = diff
            mat.maps[rl.MATERIAL_MAP_NORMAL].texture = nor
            if self.shader is not None:
                mat.shader = self.shader
            self.models[name] = (model, tile, strength)
        if self.shader is not None:
            sh = self.shader
            self.loc = {k: rl.get_shader_location(sh, k) for k in (
                "tileSize", "normalStrength", "sunDir", "sunColor", "ambientColor", "viewPos", "lightVP",
                "shadowMap", "shadowMapResolution", "fogColor", "fogDensity")}
            sh.locs[rl.SHADER_LOC_MAP_NORMAL] = rl.get_shader_location(sh, "texture1")
            sun_dir, sun_col = w["sun"]
            self._set(self.loc["sunDir"], _norm(sun_dir), rl.SHADER_UNIFORM_VEC3)
            self._set(self.loc["sunColor"], sun_col, rl.SHADER_UNIFORM_VEC3)
            self._set(self.loc["ambientColor"], w["ambient"], rl.SHADER_UNIFORM_VEC3)
            fog_col, fog_density = w["fog"]
            self._set(self.loc["fogColor"], fog_col, rl.SHADER_UNIFORM_VEC3)
            self._set(self.loc["fogDensity"], [fog_density], rl.SHADER_UNIFORM_FLOAT)
            res = rl.ffi.new("int *", w["shadow_resolution"])
            rl.set_shader_value(sh, self.loc["shadowMapResolution"], res, rl.SHADER_UNIFORM_INT)
        if self.has_shadows:
            self._make_shadow_map(w["shadow_resolution"])
        sun = _norm(w["sun"][0])
        k = w["wall_height"] / -sun[1]
        # 天窓：床の光の当たる場所から、光の来る向きへ天井までさかのぼった場所
        self.skylights = [(x - sun[0] * k, z - sun[2] * k, sw, sd) for x, z, sw, sd in w["sun_patches"]]
        self._dust = [(random.uniform(-9, 9), random.uniform(0.3, 6.5), random.uniform(-9, 9),
                       random.uniform(0, math.tau)) for _ in range(140)]

    # ------------------------------------------------------------ 準備
    def _texture(self, file):
        tex = rl.load_texture(os.path.join(TEX_DIR, file))
        rl.gen_texture_mipmaps(tex)
        rl.set_texture_filter(tex, rl.TEXTURE_FILTER_TRILINEAR)
        rl.set_texture_wrap(tex, rl.TEXTURE_WRAP_REPEAT)
        self.textures.append(tex)
        return tex

    def _set(self, loc, values, kind):
        rl.set_shader_value(self.shader, loc, _floats(values), kind)

    def _make_shadow_map(self, size):
        fbo = rl.rl_load_framebuffer()
        tex = rl.rl_load_texture_depth(size, size, False)
        rl.rl_framebuffer_attach(fbo, tex, rl.RL_ATTACHMENT_DEPTH, rl.RL_ATTACHMENT_TEXTURE2D, 0)
        if rl.rl_framebuffer_complete(fbo):
            self.shadow_fbo, self.shadow_tex, self.shadow_size = fbo, tex, size
        else:
            print("[warehouse] shadow map not available")
            rl.rl_unload_framebuffer(fbo)
            self.has_shadows = False

    def _light_camera(self):
        sun_dir = _norm(self.cfg["sun"][0])
        dist = 30.0
        pos = rl.Vector3(-sun_dir[0] * dist, -sun_dir[1] * dist, -sun_dir[2] * dist)
        return rl.Camera3D(pos, rl.Vector3(0, 0, 0), rl.Vector3(0, 0, 1), self.cfg["shadow_area"],
                           rl.CAMERA_ORTHOGRAPHIC)

    # ------------------------------------------------------------ 影
    def render_shadows(self, draw_casters):
        """日の光から見た深さを影の画像に描く。draw_casters()：キャラクターなど動く物を描く関数"""
        if not self.has_shadows:
            return
        rl.rl_draw_render_batch_active()
        rl.rl_enable_framebuffer(self.shadow_fbo)
        rl.rl_viewport(0, 0, self.shadow_size, self.shadow_size)
        rl.rl_clear_color(255, 255, 255, 255)
        rl.rl_clear_screen_buffers()
        cam = self._light_camera()
        rl.begin_mode_3d(cam)
        light_vp = rl.matrix_multiply(rl.rl_get_matrix_modelview(), rl.rl_get_matrix_projection())
        self._draw_shell()  # 壁と天井（日の光は天窓からだけ入る）
        self._draw_props(depth_only=True)
        draw_casters()
        rl.end_mode_3d()
        rl.rl_draw_render_batch_active()
        rl.rl_disable_framebuffer()
        rl.rl_viewport(0, 0, rl.get_render_width(), rl.get_render_height())
        rl.set_shader_value_matrix(self.shader, self.loc["lightVP"], light_vp)

    def _bind_shadow(self, camera):
        if self.shader is None:
            return
        p = camera.position
        self._set(self.loc["viewPos"], (p.x, p.y, p.z), rl.SHADER_UNIFORM_VEC3)
        if not self.has_shadows:
            return
        rl.rl_enable_shader(self.shader.id)
        slot = 10
        rl.rl_active_texture_slot(slot)
        rl.rl_enable_texture(self.shadow_tex)
        rl.rl_set_uniform(self.loc["shadowMap"], rl.ffi.new("int *", slot), rl.SHADER_UNIFORM_INT, 1)
        rl.rl_active_texture_slot(0)

    # ------------------------------------------------------------ 描画
    def _box(self, material, x0, y0, z0, x1, y1, z1):
        model, tile, strength = self.models[material]
        if self.shader is not None:
            self._set(self.loc["tileSize"], [tile], rl.SHADER_UNIFORM_FLOAT)
            self._set(self.loc["normalStrength"], [strength], rl.SHADER_UNIFORM_FLOAT)
        center = rl.Vector3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        rl.draw_model_ex(model, center, rl.Vector3(0, 1, 0), 0.0, rl.Vector3(x1 - x0, y1 - y0, z1 - z0), rl.WHITE)

    def draw_static(self, camera):
        """床・壁・柱・梁・置き物（begin_mode_3d の中で）"""
        self._bind_shadow(camera)
        w = self.cfg
        h, t = w["half_size"], w["wall_thickness"]
        self._box("floor", -h - t, -0.2, -h - t, h + t, 0.0, h + t)
        self._draw_shell()
        self._draw_props(depth_only=False)

    def _draw_shell(self):
        """壁・シャッター・天井（天窓の穴あき）・梁"""
        w = self.cfg
        h, H, t = w["half_size"], w["wall_height"], w["wall_thickness"]
        self._box("wall", -h - t, 0.0, -h - t, h + t, H, -h)
        self._box("wall", -h - t, 0.0, h, h + t, H, h + t)
        self._box("wall", -h - t, 0.0, -h, -h, H, h)
        self._box("wall", h, 0.0, -h, h + t, H, h)
        self._box("shutter", -3.0, 0.0, h - 0.06, 3.0, 4.2, h)  # 奥の大きなシャッター
        self._box("metal", -3.2, 4.2, h - 0.12, 3.2, 4.45, h)  # シャッターの枠
        self._ceiling(h, H, self.skylights)

    def _ceiling(self, h, H, skylights):
        """天井の板。天窓の部分は空けておく（x 方向に並んだ天窓だけを考える）"""
        top, thick = H, 0.25
        xs = sorted({-h, h} | {x - sw / 2 for x, z, sw, sd in skylights} | {x + sw / 2 for x, z, sw, sd in skylights})
        for x0, x1 in zip(xs, xs[1:]):
            mid = (x0 + x1) / 2
            hole = next(((x, z, sw, sd) for x, z, sw, sd in skylights if abs(mid - x) < sw / 2), None)
            if hole is None:
                self._box("metal", x0, top, -h, x1, top + thick, h)
            else:
                _, z, _, sd = hole
                self._box("metal", x0, top, -h, x1, top + thick, z - sd / 2)
                self._box("metal", x0, top, z + sd / 2, x1, top + thick, h)
        for k in range(-4, 5):  # 天井の梁
            z = k * 2.2
            self._box("metal", -h, top - 0.45, z - 0.12, h, top, z + 0.12)

    def _draw_props(self, depth_only):
        w = self.cfg
        for x, z in w["columns"]:
            self._box("metal", x - 0.2, 0.0, z - 0.2, x + 0.2, w["wall_height"], z + 0.2)
        for x, z, sx, sy, sz in w["crates"]:
            self._box("wood", x - sx / 2, 0.0, z - sz / 2, x + sx / 2, sy, z + sz / 2)
        x, z, sx, sy, sz = w["container"]
        self._box("metal", x - sx / 2, 0.0, z - sz / 2, x + sx / 2, sy, z + sz / 2)

    def draw_glow(self, time):
        """天窓から差す光の筋と、光の中を舞うほこり"""
        w = self.cfg
        sun = _norm(w["sun"][0])
        H = w["wall_height"]
        rl.rl_disable_depth_mask()
        rl.begin_blend_mode(rl.BLEND_ADDITIVE)
        for x, z, sw, sd in self.skylights:
            # 天窓の四隅から、日の光の向きに床まで伸ばした柱（上ほど明るい）
            k = H / -sun[1]
            fx, fz = sun[0] * k, sun[2] * k
            top = [(x - sw / 2, z - sd / 2), (x + sw / 2, z - sd / 2), (x + sw / 2, z + sd / 2), (x - sw / 2, z + sd / 2)]
            for i in range(4):
                (ax, az), (bx, bz) = top[i], top[(i + 1) % 4]
                a_top, b_top = rl.Vector3(ax, H, az), rl.Vector3(bx, H, bz)
                a_bot, b_bot = rl.Vector3(ax + fx, 0.02, az + fz), rl.Vector3(bx + fx, 0.02, bz + fz)
                c_top, c_bot = rl.Color(255, 236, 200, 34), rl.Color(255, 236, 200, 6)
                _quad(a_top, b_top, b_bot, a_bot, c_top, c_bot)
        for i, (dx, dy, dz, ph) in enumerate(self._dust):
            px = dx + math.sin(time * 0.15 + ph) * 0.6
            py = (dy + time * 0.05 * (1 + (i % 3))) % 6.8 + 0.2
            pz = dz + math.cos(time * 0.12 + ph) * 0.6
            a = int(70 + 60 * math.sin(time * 1.3 + ph))
            rl.draw_sphere_ex(rl.Vector3(px, py, pz), 0.012, 3, 3, rl.Color(255, 240, 210, max(0, a)))
        rl.end_blend_mode()
        rl.rl_enable_depth_mask()

    def unload(self):
        for model, _, _ in self.models.values():  # 素材とシェーダーは共有なので、下でまとめて片付ける
            mat = model.materials[0]
            mat.maps[rl.MATERIAL_MAP_ALBEDO].texture.id = rl.rl_get_texture_id_default()
            mat.maps[rl.MATERIAL_MAP_NORMAL].texture.id = rl.rl_get_texture_id_default()
            mat.shader.id = rl.rl_get_shader_id_default()
            rl.unload_model(model)
        for tex in self.textures:
            rl.unload_texture(tex)
        if self.shader is not None:
            rl.unload_shader(self.shader)
        if self.shadow_fbo:
            rl.rl_unload_framebuffer(self.shadow_fbo)
            rl.rl_unload_texture(self.shadow_tex)


def _quad(a, b, c, d, top_color, bottom_color):
    """両面の四角形（上の2点 a, b と下の2点 c, d で色を変える）"""
    rl.rl_begin(rl.RL_TRIANGLES)
    for p, col in ((a, top_color), (b, top_color), (c, bottom_color), (a, top_color), (c, bottom_color),
                   (d, bottom_color), (a, top_color), (c, bottom_color), (b, top_color), (a, top_color),
                   (d, bottom_color), (c, bottom_color)):
        rl.rl_color4ub(col.r, col.g, col.b, col.a)
        rl.rl_vertex3f(p.x, p.y, p.z)
    rl.rl_end()
