"""動かない物（ステージの壁・柱など、draw_cube の箱の集まり）を、最初に 1 つのメッシュにまとめておき、毎フレーム 1 回で描く。

毎フレーム何百回も draw_cube を呼ぶ Python の重さ（ラズパイで特に重い）をなくす。見た目は同じ（同じ箱・同じ色・同じ陰影の
シェーダー）。draw_cube 以外の描き方（円柱など）は、覚えておいて毎フレームそのまま描く。

    mesh = static_mesh.build(draw_walls)   # 最初に 1 回（ウィンドウを開いたあと）
    mesh.draw(lighting_shader)            # 毎フレーム（lighting.begin() の中で）
"""

import array

import pyray as rl

# 箱の 6 つの面：(法線, 面の上の 2 つの向き u, v（u × v = 法線、反時計回りが表）)
_FACES = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
          ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
          ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]


class StaticMesh:
    def __init__(self, cubes, others):
        self.others = others  # [(関数, 引数)]：毎フレームそのまま描く
        self.mesh = None
        self.material = None
        if cubes:
            self.mesh = _make_mesh(cubes)
            self.material = rl.load_material_default()

    def draw(self, shader=None):
        """shader：陰影のシェーダー（None なら raylib の標準）"""
        if self.mesh is not None:
            if shader is not None:
                self.material.shader = shader
            rl.draw_mesh(self.mesh[0], self.material, rl.matrix_identity())
        for fn, args in self.others:
            fn(*args)

    def unload(self):
        if self.mesh is not None:
            rl.unload_mesh(self.mesh[0])
            self.mesh = None


def build(draw_fn, *args):
    """draw_fn(*args) が描く箱を集めて StaticMesh にする（その間は画面に何も描かない）"""
    cubes, others = [], []
    real = {name: getattr(rl, name) for name in ("draw_cube", "draw_cylinder_ex", "draw_cylinder", "draw_sphere_ex")}

    def cube(pos, w, h, l, color):
        cubes.append(((pos.x, pos.y, pos.z), (w, h, l), (color.r, color.g, color.b, color.a)))

    def keep(name):
        return lambda *a: others.append((real[name], a))

    rl.draw_cube = cube
    for name in real:
        if name != "draw_cube":
            setattr(rl, name, keep(name))
    try:
        draw_fn(*args)
    finally:
        for name, fn in real.items():
            setattr(rl, name, fn)
    return StaticMesh(cubes, others)


def _make_mesh(cubes):
    verts, norms, cols, idx = array.array("f"), array.array("f"), array.array("B"), array.array("H")
    for (cx, cy, cz), (w, h, l), color in cubes:
        half = (w / 2, h / 2, l / 2)
        for n, u, v in _FACES:
            base = len(verts) // 3
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = [(n[i] + su * u[i] + sv * v[i]) * half[i] for i in range(3)]
                verts.extend((cx + p[0], cy + p[1], cz + p[2]))
                norms.extend(n)
                cols.extend(color)
            idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))
    mesh = rl.ffi.new("Mesh *")  # 0 で埋めた構造体（使わない項目は NULL）
    mesh.vertexCount = len(verts) // 3
    mesh.triangleCount = len(idx) // 3
    mesh.vertices = rl.ffi.cast("float *", _copy(verts))
    mesh.normals = rl.ffi.cast("float *", _copy(norms))
    mesh.colors = rl.ffi.cast("unsigned char *", _copy(cols))
    mesh.indices = rl.ffi.cast("unsigned short *", _copy(idx))
    rl.upload_mesh(mesh, False)
    return mesh


def _copy(arr):
    """raylib が持つメモリ（UnloadMesh で解放される）に写す"""
    data = arr.tobytes()
    ptr = rl.mem_alloc(len(data))
    rl.ffi.memmove(ptr, data, len(data))
    return ptr
