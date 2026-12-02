"""画面表示の顔アイコン：キャラクターの頭のまわりを、小さな画像（RenderTexture）に1回だけ描いておく。"""

import pyray as rl

import config
from game.rigs import bone_name
from render.character import CharacterRenderer


def _head_height(asset):
    """立ちポーズのときの頭の骨の高さ [m]（骨が見つからなければ身長から決める）"""
    names = [n.lower() for n in asset.bone_names]
    wanted = bone_name(asset.rig, "head")
    index = asset.bone_names.index(wanted) if wanted in asset.bone_names else None
    if index is None:
        index = next((i for i, n in enumerate(names) if n.endswith("head") or n.startswith("head")), None)
    if index is None:
        return config.TARGET_HEIGHT * 0.9
    return asset.model.currentPose[index].translation.y * asset.scale + asset.y_offset


def make_portrait(asset, lighting, tint=None, size=None):
    """顔のアイコン（RenderTexture）。asset が None（モデル無し）なら None"""
    if asset is None:
        return None
    size = size or config.UI_PORTRAIT_SIZE
    idle = asset.roles.get("idle")
    view = CharacterRenderer(asset, lighting)
    if idle is not None:
        rl.update_model_animation(asset.model, asset.anims[idle], 0)
        view.shape_hands("relaxed")
    hy = _head_height(asset) + config.UI_PORTRAIT_LIFT
    cam = rl.Camera3D(rl.Vector3(0, hy, 6.0), rl.Vector3(0, hy, 0), rl.Vector3(0, 1, 0),
                      config.UI_PORTRAIT_ZOOM, rl.CAMERA_ORTHOGRAPHIC)
    tex = rl.load_render_texture(size, size)
    rl.set_texture_filter(tex.texture, rl.TEXTURE_FILTER_BILINEAR)
    lighting.update(cam)
    rl.begin_texture_mode(tex)
    rl.clear_background(rl.Color(0, 0, 0, 0))
    rl.begin_mode_3d(cam)
    view.draw(0.0, 0.0, 0.0, config.UI_PORTRAIT_YAW_DEG, tint)
    rl.end_mode_3d()
    rl.end_texture_mode()
    return tex
