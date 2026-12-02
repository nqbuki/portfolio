"""画面下の武器ボタン（クリックでも武器を選べる）と、MENU / SELECT などの押せるボタン。

武器ボタン・対戦の画面の SELECT / MENU：参考画像（docs/ui_ref）から起こした形（render/hud_shapes.py）に、
番号・名前の文字を描く（アイコンは参考画像の形のまま）。値は render/ui_theme.py（docs/ui-spec.md）。
選んでいる武器ボタンは黄色の縁、少し大きく手前に（参考画像に無い。今までのもの）。
CPU との対戦では DANCE のボタンを出さない（set_dance_button(False)）。
"""

import pyray as rl

import config
from render import hud_shapes as shapes
from render import menu_ui as mu
from render import ui_kit as ui
from render import ui_theme as T

DANCE_GAP = 22  # 武器ボタンと DANCE ボタンの間
IT = "it"
NUM_W = 24  # 番号の部分の幅
# 武器ごとの差し色（種類の区別。選んでいるかどうかは黄色の縁で表す）
KIND_COLORS = {"fists": "pink", "kick": "pink", "sword": "pink", "pistol": "blue", "spell": "pink"}
_show_dance = True


def set_dance_button(show):
    """DANCE のボタンを出すか（CPU との対戦では出さない）"""
    global _show_dance
    _show_dance = show


def _c(name):
    return config.CRYSTAL_UI[name]


def button_rects():
    """武器ボタンの位置 [(x, y, w, h), ...]（config.WEAPONS の順）"""
    return _layout()[0]


def dance_rect():
    return _layout()[1]


def _layout():
    if not _show_dance:  # 武器ボタンの当たりの四角：参考画像から起こした形を囲む四角
        return [tuple(shapes.bounds(f"weapon{i}")) for i in range(len(config.WEAPONS))], None
    w, h = config.HUD_BUTTON_SIZE
    gap = config.HUD_BUTTON_GAP
    n = len(config.WEAPONS)
    total = n * w + (n - 1) * gap + ((DANCE_GAP + w) if _show_dance else 0)
    x0 = (rl.get_screen_width() - total) // 2
    y = rl.get_screen_height() - config.HUD_MARGIN_BOTTOM - h
    weapons = [(x0 + i * (w + gap), y, w, h) for i in range(n)]
    return weapons, ((x0 + total - w, y, w, h) if _show_dance else None)


EXTRA_BUTTONS = {}  # 名前 -> (x, y, w, h)。対戦の画面のボタン（MENU / SELECT / REMATCH）。描くときに登録する


def button_at(mx, my):
    """画面の (mx, my) にあるボタン：武器の番号、"dance"、または EXTRA_BUTTONS の名前。無ければ None。"""
    def inside(r):
        return r is not None and r[0] <= mx < r[0] + r[2] and r[1] <= my < r[1] + r[3]
    for name, r in EXTRA_BUTTONS.items():
        if inside(r):
            return name
    for i, r in enumerate(button_rects()):
        if inside(r):
            return i
    return "dance" if inside(dance_rect()) else None


def _button(x, y, w, h, kind, selected, hover, seed, number=None, index=0):
    """武器ボタン1つ：濃紺の本体の後ろに色の板（左端は左下へ、右端は右上へ羽のようにはねる）、白い二重の縁、
    左上に五角形の宝石と番号。色は 1, 3, 5 がピンク、2, 4 が水色。選んでいるときは黄色の縁と光・黄色の文字、約 10% 大きく"""
    if selected:
        cx, cy = x + w / 2, y + h / 2
        w, h = w * 1.1, h * 1.1
        x, y = cx - w / 2, cy - h / 2
    accent = _c("pink") if index % 2 == 0 else _c("mint")
    light = _c("pink_light") if index % 2 == 0 else _c("mint_light")
    edge = _c("yellow") if selected else _c("white")
    s = h * ui.SLANT
    out = w * 0.09  # はみ出す量
    # 後ろの色の部分：本体の下から帯がのぞき、本体の背面から右上へとがって飛び出す
    ui.panel(ui.para(x - 1, y + h - 12, w - 2, 19, chamfer=3), [accent, light, light, light, accent, accent], outline_color=edge,
             width=2.0, glow_color=_c("yellow") if selected else None, highlight=False, rough=False)
    spike = [(x + w * 0.45 + s, y + 5), (x + w + s + 16, y - 16), (x + w + s * 0.55 - 2, y + h * 0.5)]
    ui.panel(spike, [accent, light, accent], outline_color=edge, width=2.0, glow_color=None, highlight=False,
             rough=False)
    body = ui.para(x + 3, y + 3, w - 6, h - 6, chamfer=5)
    top = _c("base_light") if hover else _c("base")
    ui.panel(body, [top, top, _c("base"), _c("base_dark"), _c("base_dark"), top], outline_color=edge,
             width=2.5, glow_color=_c("yellow") if selected else _c("pink"))
    if number is not None:  # 番号：枠の左上の角に半分重ねた五角形の宝石
        gem = ui.mix(accent, _c("white"), 0.35) if selected else accent
        ui.gem5(x + s + 2, y + 3, 14, gem, tall=1.4)
        ui.text(number, x + s + 2, y + 3 - 9, 17, _c("white"), key=IT, align="center", outline=(_c("ink"), 1.5))
    return x, y, w, h


def text_button(name, label, x, y, w, h, highlight=False):
    """押せるボタンを描いて EXTRA_BUTTONS に登録する"""
    themed = T.TEXT_BUTTONS.get(label)
    if themed is not None:  # 対戦の画面の SELECT / MENU：参考画像の形・位置で描く
        _themed_text_button(name, label, themed)
        return
    EXTRA_BUTTONS[name] = (x, y, w, h)
    hover = button_at(rl.get_mouse_x(), rl.get_mouse_y()) == name
    # 試合が終わったときのボタン（REMATCH・CHARACTER SELECT・TITLE）：戦闘画面以外と同じ板（render/menu_ui.py）
    # （変更前：ui_kit の白い二重の縁・光・手続きの結晶）。強調するボタンと、マウスが乗ったボタンは薄い黄色の縁
    M = T.MENU
    ui.begin_ui()
    mu.panel(x, y, w, h, "player" if highlight else "cpu", selected=highlight or hover,
             gems=M["gems_button"] if highlight else ())
    size = 23 if h >= 44 else 17
    top, cap = T.FONT_METRICS[IT]
    mu.text(label, x + w / 2 + h * M["slant"] / 2, y + h / 2 - size * (top + cap / 2), size,
            M["text_selected"] if highlight or hover else M["text"], align="center")
    ui.end_ui()


def _themed_text_button(name, label, spec):
    sheet = spec["sheet"]
    x0, y0, x1, y1 = spec["hit"]
    sx0, sy0 = shapes.to_screen(sheet, x0, y0)
    sx1, sy1 = shapes.to_screen(sheet, x1, y1)
    EXTRA_BUTTONS[name] = (sx0, sy0, sx1 - sx0, sy1 - sy0)
    hover = button_at(rl.get_mouse_x(), rl.get_mouse_y()) == name
    ui.begin_ui()
    shapes.draw(sheet)
    # マウスが乗っているときは文字を黄色に（参考画像に無い。今までのもの）
    color = T.rgb(T.COLOR["selected"]) if hover else None
    for word, box in spec["parts"]:
        shapes.text_box(sheet, (box,) + tuple(spec["text"][1:]), word, color=color)
    ui.end_ui()


def _weapon_button(i, weapon, selected, combat):
    """武器ボタン1つ（docs/ui-spec.md「武器ボタン」）：形（アイコンを含む）→ 名前 → 小さい文字（札）"""
    sheet = f"weapon{i}"
    spec = T.WEAPON[i]
    zoom = T.SELECTED_SCALE if selected else 1.0
    cx, cy = shapes.center(sheet)
    shapes.draw(sheet, selected)
    rl.rl_draw_render_batch_active()
    rl.rl_push_matrix()
    rl.rl_translatef(cx, cy, 0)
    rl.rl_scalef(zoom, zoom, 1)
    rl.rl_translatef(-cx, -cy, 0)
    (lcx, lcy), cap, angle = spec["label"]
    label = config.WEAPON_LABELS.get(weapon, weapon.upper())
    shapes.text_center(sheet, (lcx, lcy), cap, label, IT, T.rgb(spec["label_color"]), angle,
                       bold=T.WEAPON_V3["label_bold"])
    sub = _sub_label(combat, weapon)
    if sub:  # 小さい文字：名前の下に、濃い紫の札に白い字（見やすく）
        b = T.WEAPON_V3["sub_badge"]
        sx, sy = shapes.to_screen(sheet, lcx, lcy)
        bx, by = round(sx + b["offset"][0]), round(sy + b["offset"][1])
        tw = ui.measure(sub, b["size"], IT)
        w, h = round(tw + 2 * b["pad"][0]), b["height"]
        x0, y0 = bx - w // 2, by - h // 2
        sl = b["slant"]
        ui.poly([(x0 + sl, y0), (x0 + w + sl, y0), (x0 + w - sl, y0 + h), (x0 - sl, y0 + h)], [T.rgb(b["fill"])])
        top, cap = T.FONT_METRICS[IT]
        ui.text(sub, bx, by - b["size"] * (top + cap / 2), b["size"], T.rgb(b["text"]), key=IT, align="center",
                shadow=False)
    rl.rl_draw_render_batch_active()
    rl.rl_pop_matrix()


def draw(combat, dancing=False):
    mouse = (rl.get_mouse_x(), rl.get_mouse_y())
    hover = button_at(*mouse)
    shown = combat.pending_weapon or combat.weapon  # 切り替え中は次の武器を光らせる
    ui.begin_ui()
    items = [(i, r, config.WEAPONS[i]) for i, r in enumerate(button_rects())]
    items.sort(key=lambda it: it[2] == shown)  # 選んでいるボタンを最後に（手前に）描く
    for i, (x, y, w, h), weapon in items:
        if not _show_dance:  # 対戦の画面：参考画像の形
            _weapon_button(i, weapon, weapon == shown, combat)
            continue
        selected = weapon == shown
        bx, by, bw, bh = _button(x, y, w, h, weapon, selected, hover == i, 40 + i, str(i + 1), index=i)
        label = config.WEAPON_LABELS.get(weapon, weapon.upper())
        sub = _sub_label(combat, weapon)
        cx = bx + bw / 2 + bh * ui.SLANT * 0.5
        ui.text(label, cx, by + (3 if sub else 10), 22, _c("yellow") if selected else _c("text"), key=IT,
                align="center", outline=(_c("ink"), 1.5))
        if sub:
            ui.text(sub, cx - 3, by + bh - 26, 12, _c("lavender"), key=IT, align="center", outline=(_c("ink"), 1))
    r = dance_rect()
    if r is not None:
        x, y, w, h = r
        bx, by, bw, bh = _button(x, y, w, h, "dance", dancing, hover == "dance", 60, "B")
        cx = bx + bw / 2 + bh * ui.SLANT * 0.5
        ui.text("DANCING" if dancing else "DANCE", cx, by + 8, 27, _c("yellow") if dancing else _c("text"), key=IT,
                align="center", shadow=False)
        ui.text("B / click: stop" if dancing else "sway dance", cx - 3, by + bh - 28, 14, _c("lavender"), key=IT,
                align="center", shadow=False)

    hy = button_rects()[0][1] - 28
    if combat.notice is not None:
        text, left = combat.notice
        alpha = int(255 * min(1.0, left / 0.3))
        ui.text(text, rl.get_screen_width() / 2, rl.get_screen_height() / 2 - 120, 42,
                (255, 140, 170, alpha), key=IT, align="center", outline=(ui.with_alpha(_c("ink"), alpha), 3))
    if combat.aiming:
        text = f"AIM  {combat.aim_pitch * config.AIM_PITCH_MAX_DEG:+.0f} deg   (Up / Down)"
        ui.text(text, rl.get_screen_width() / 2, hy - 36, 26, _c("yellow"), key=IT, align="center",
                outline=(_c("ink"), 2))
    ui.end_ui()


def _sub_label(combat, weapon):
    if weapon == "spell":
        if combat.spell_cooldown > 0.0:
            return f"WAIT {combat.spell_cooldown:.1f}s"
        return f"MP {config.SPELL_MP_COST:.0f}"
    if weapon == "pistol":
        if combat.action == "pistol_reload":
            return "RELOADING..."
        return f"AMMO {combat.ammo}/{config.PISTOL_AMMO}"
    return ""
