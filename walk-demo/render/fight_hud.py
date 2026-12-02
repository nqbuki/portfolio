"""対戦の画面表示。仕様は docs/ui-spec.md、値は render/ui_theme.py。

上のバー（自分・タイマー・相手）と操作ガイドの板・縁・結晶は、参考画像（docs/ui_ref）から起こした形
（render/hud_shapes.py）を貼る。ここでは顔・HP とゲージの減り・文字・キーのバッジを描く。
ほかに、右にレーダーと連続ヒット数、真ん中に ROUND / FIGHT! / K.O.、画面の外の相手の矢印。
"""

import math

import pyray as rl

import config
from render import hud_shapes as shapes
from render import ui_kit as ui
from render import ui_theme as T

GUIDE_ALL = [  # 操作ガイド（キー, 説明）。ダンスは出さない
    ("WASD", "移動"),
    ("Shift", "ダッシュ"),
    ("Space", "ジャンプ"),
    ("J", "攻撃"),
    ("K", "構える（銃）"),
    ("F", "ガード"),
    ("V", "奥義（ゲージ満タン）"),
    ("1-5", "武器を選ぶ"),
    ("Q / E", "カメラを回す"),
    ("H", "当たり判定"),
]
GUIDE = GUIDE_ALL
GUIDE_TITLE = "操作ガイド"
GUIDE_HIDE = "閉じる"
GUIDE_SHOW = "操作ガイド"
LEVEL_LABEL = "強さ："
OUGI_LABEL = "奥義"
TRAINING_NOTE = "[R] リセット　　MP・弾は無制限"
SANDBAG_LABEL = "動き："
ALL_TEXT = ["：", OUGI_LABEL, GUIDE_TITLE, GUIDE_HIDE, GUIDE_SHOW, LEVEL_LABEL, TRAINING_NOTE, SANDBAG_LABEL] \
    + [d for _, d in GUIDE_ALL]
IT = "it"  # 英字・数字：太いコンデンスのイタリック
JP = "jpr"  # 日本語：丸ゴシック
M = 12  # 画面の端からの余白
S = ui.SLANT  # 共通の傾き


def _c(name):
    return config.CRYSTAL_UI[name]


class FightHud:
    """portraits：[自分, 相手] の顔アイコン（RenderTexture か None）、names：表示する名前"""

    def __init__(self, portraits, names):
        self.portraits = portraits
        self.names = names
        self.trail = [None, None]  # 減った HP を少し遅れて追いかける帯
        shapes.bake_all()  # 参考画像から起こした板・縁・結晶を画像に描いておく
        # 操作ガイドは中身（見出し・キー・説明）も変わらないので、板と一緒に 1 枚の絵にしておく（毎フレーム描かない）
        shapes.bake_with("guide", self._guide_contents)
        # 顔アイコン：ほかの板と同じく 4 倍で描いて縮め、1:1 で貼る（相手は描く段で左右を反転しておく）
        self.faces = [shapes.bake_textured(tex.texture, shapes.pts(side["sheet"], side["portrait"]), flip_u=(i == 1))
                      if tex is not None else None
                      for i, (tex, side) in enumerate(zip(portraits or [None, None], (T.P1, T.CPU)))]

    # ------------------------------------------------------------ 対戦
    def draw(self, match, cpu_level_name, camera, show_guide=True, show_dance=False):
        ui.begin_ui()
        player, cpu = match.fighters
        shapes.draw("hdr_p1")
        shapes.draw("hdr_cpu")
        shapes.draw("top")
        self._fighter_panel(0, player, False, match.wins[player.id], "P1")
        self._fighter_panel(1, cpu, True, match.wins[cpu.id], "CPU", badge=(LEVEL_LABEL, f"{cpu_level_name} [P]"))
        self._timer(match)
        self._radar(match, camera, [])
        self._combo(match)
        self._guide(show_guide)
        self._message(match)
        _draw_offscreen_arrow(cpu, camera)
        ui.end_ui()

    # ------------------------------------------------------------ 試し打ち場
    def draw_training(self, match, sandbag_mode, camera, boards=(), others=(), show_guide=True):
        """others：レーダーに出す木人・的 [(x, z), ...]"""
        ui.begin_ui()
        player, sandbag = match.fighters
        shapes.draw("hdr_p1")
        shapes.draw("hdr_cpu")
        shapes.draw("top")
        self._fighter_panel(0, player, False, None, "P1")
        self._fighter_panel(1, sandbag, True, None, "BAG", badge=(SANDBAG_LABEL, f"{sandbag_mode} [P]"))
        shapes.text_box("top", T.TIMER["time"], "TRAINING")
        total = f"{match.total_damage:.0f}"
        (x0, y0, x1, y1), *rest = T.TIMER["digits"]
        shrink = {1: 1.0, 2: 1.0, 3: 0.75}.get(len(total), 0.58)  # 桁が多いときは小さく
        mid = (y0 + y1) / 2
        shapes.text_box("top", ((x0, mid - (y1 - y0) * shrink / 2, x1, mid + (y1 - y0) * shrink / 2), *rest), total)
        shapes.text_box("top", T.TIMER["round"], "TOTAL DAMAGE")
        nx, ny = shapes.to_screen("top", *T.TIMER["training_note"])
        ui.text(TRAINING_NOTE, nx, ny, 14, _c("text"), key=JP, align="center", outline=(_c("ink"), 2))
        line = config.TRAINING["range_line"]
        for dz, label in ((5.0, "5m"), (10.0, "10m"), (14.0, "14m")):  # 射撃場の距離
            pos = rl.Vector3(10.8, 0.05, line + dz)
            if _in_front(pos, camera):
                s = rl.get_world_to_screen(pos, camera)
                ui.text(label, s.x, s.y - 10, 22, _c("text"), key=IT, outline=(_c("ink"), 2))
        self._radar(match, camera, others)
        self._combo(match)
        self._guide(show_guide)
        _draw_offscreen_arrow(sandbag, camera)
        ui.end_ui()

    # ------------------------------------------------------------ ヘッダー（docs/ui-spec.md「ヘッダー」）
    # 板・縁・宝石は render/hud_shapes.py の "hdr_p1" / "hdr_cpu"（4 倍で描いて縮めた絵を 1:1）。
    # ここでは顔・帯（満タンの絵を切り抜く）・◇・文字を描く
    def _fighter_panel(self, index, fighter, mirrored, wins, tag, badge=None):
        side = T.CPU if mirrored else T.P1
        sheet = side["sheet"]
        who = "cpu" if mirrored else "p1"
        white = T.rgb(T.COLOR["text_white"])
        face_left = not mirrored
        # 顔（顔の枠の中の白い部分に、描いておいた顔アイコンを 1:1 で）
        shapes.draw_baked(self.faces[index])
        if fighter.flash > 0.0:
            ui.poly(shapes.pts(sheet, side["portrait"]), [(255, 255, 255, 110)])
        # HP：顔の側から ratio まで。減った直後は白い帯が少し残る。少ないときは赤く点滅
        ratio = max(0.0, min(1.0, fighter.hp / config.FIGHTER_HP))
        trail = self.trail[index]
        trail = ratio if trail is None or ratio > trail else max(ratio, trail - 0.5 * rl.get_frame_time())
        self.trail[index] = trail
        low = ratio <= 0.25 and int(rl.get_time() * 4) % 2 == 0
        shapes.draw_band(f"band:{who}:hp:low" if low else f"band:{who}:hp", 0.0, ratio, face_left)
        shapes.draw_band(f"band:{who}:hp:trail", ratio, trail, face_left)
        # 下の細い帯（自分：奥義のゲージ、相手：SP）。満タンのときは黄色く点滅
        g = max(0.0, min(1.0, fighter.gauge / config.GAUGE_MAX))
        full = g >= 1.0
        blink = full and int(rl.get_time() * 6) % 2 == 0
        shapes.draw_band(f"band:{who}:gauge:full" if blink else f"band:{who}:gauge", 0.0, g, face_left)
        # ◇（取ったラウンドの数だけ塗る）
        if wins is not None:
            for i in range(len(side["wins"])):
                shapes.draw_baked(shapes.baked(f"win:{who}:{i}:{int(i < wins)}"))
        # 文字
        shapes.text_box(sheet, side["chip_text"], tag)
        shapes.text_box(sheet, side["name"], self.names[index])
        shapes.text_box(sheet, side["hp_text"], f"HP {fighter.hp:.0f} / {config.FIGHTER_HP:.0f}")
        if fighter.is_cpu:
            power = fighter.ch.combat.power_time > 0
            shapes.text_box(sheet, side["sp_text"], "POWER!" if power else "SP",
                            color=T.rgb(T.COLOR["gauge_full"]) if power else None)
        else:
            c = fighter.ch.combat
            shapes.text_box(sheet, side["mp_text"], f"MP {c.mp:.0f}",
                            color=None if c.mp >= config.SPELL_MP_COST else _c("lavender_dark"))
            if full:
                shapes.text_box(sheet, side["ougi_text"], f"{OUGI_LABEL} [V]", outline=(_c("ink"), 2))
        if badge:  # 「強さ：NORMAL [P]」（参考画像に無い。今までのもの）：今までと同じ画面の位置
            jp, en = badge
            bw = ui.measure(jp, 12, JP) + ui.measure(en, 15, IT) + 24
            bx, by = T.BADGE_SCREEN
            pts = ui.para(bx, by, bw, 18, chamfer=4)
            ui.poly(pts, [_c("base")])
            ui.double_outline(pts, _c("ink"), 1.5)
            jw = ui.text(jp, bx + 12, by + 1, 12, white, key=JP, shadow=False)
            ui.text(en, bx + 12 + jw, by - 1, 15, white, key=IT, shadow=False)

    # ------------------------------------------------------------ タイマー（docs/ui-spec.md「タイマー」）
    def _timer(self, match):
        shapes.text_box("top", T.TIMER["time"], "TIME")
        urgent = match.timer < 10
        shapes.text_box("top", T.TIMER["digits"], f"{math.ceil(match.timer):02d}",
                        color=T.rgb(T.COLOR["timer_urgent"]) if urgent else None)
        shapes.text_box("top", T.TIMER["round"], f"ROUND {match.round}")

    # ------------------------------------------------------------ 真ん中の文字・連続ヒット
    def _message(self, match):
        msg = match.message
        if not msg:
            return
        sw, sh = rl.get_screen_width(), rl.get_screen_height()
        size = 96 if match.phase != "end" else 104
        color = _c("yellow") if msg != "FIGHT!" else _c("pink_light")
        ui.bevel_text(msg, sw / 2, sh / 2 - 140, size, color, shade=_c("pink"))

    def _combo(self, match):
        """右側の「12 HIT / DAMAGE 48」（2回以上続けて当てたとき）"""
        hits, age = match.shown_hits, match.combo_age
        stay = config.COMBO_WINDOW
        if hits < 2 or age > stay + config.UI_COMBO_FADE:
            return
        alpha = 255 if age <= stay else 255 * (1 - (age - stay) / config.UI_COMBO_FADE)
        pop = 1.0 + 0.3 * max(0.0, 1.0 - age / 0.12)  # 当てた瞬間に少し大きく
        rx, y = rl.get_screen_width() - 30, 440  # レーダーの下
        edge = (ui.with_alpha(_c("ink"), alpha), 3)
        hw = ui.text("HIT", rx, y + 26, 34, ui.with_alpha(_c("pink_light"), alpha), key=IT, align="right", outline=edge)
        size = 72 * pop
        ui.bevel_text(str(hits), rx - hw - 8, y + 62 - size, size, ui.with_alpha(_c("text"), alpha), align="right",
                      shade=ui.with_alpha(_c("pink"), alpha), ink=ui.with_alpha(_c("ink"), alpha))
        dmg = f"{match.shown_damage:.0f}"
        dw = ui.text(dmg, rx, y + 66, 26, ui.with_alpha(_c("white"), alpha), key=IT, align="right", outline=edge)
        ui.text("DAMAGE", rx - dw - 8, y + 74, 18, ui.with_alpha(_c("mint_light"), alpha), key=IT, align="right",
                outline=edge)

    # ------------------------------------------------------------ レーダー
    def _radar(self, match, camera, others):
        """右のレーダー：濃紺の円盤、細い白〜淡いラベンダーの輪（外にうっすら光）、十字と同心円2本、N と S に三角"""
        sw, sh = rl.get_screen_width(), rl.get_screen_height()
        r = sh * 0.11  # 直径が画面の高さの約 22%
        cx, cy = sw - M - r - 18, 250 + r  # SELECT / MENU の下
        k = r / config.UI_RADAR_RANGE
        p, t = camera.position, camera.target
        fx, fz = t.x - p.x, t.z - p.z
        n = math.hypot(fx, fz) or 1.0
        fx, fz = fx / n, fz / n

        def to_radar(dx, dz, clamp=True):
            a, b = dx * fx + dz * fz, -dx * fz + dz * fx  # 前, 右（画面の右）
            x, y = b * k, -a * k
            d = math.hypot(x, y)
            if clamp and d > r - 9:
                x, y = x * (r - 9) / d, y * (r - 9) / d
            return cx + x, cy + y

        def on_ring(dx, dz, radius):
            x, y = to_radar(dx, dz, clamp=False)
            d = math.hypot(x - cx, y - cy) or 1.0
            return cx + (x - cx) / d * radius, cy + (y - cy) / d * radius

        # 外のうっすらした光は付けない（ぼやけて見えるため。変更前：ピンクの輪 3 重 (14, 18) (9, 30) (5, 45)）
        rl.draw_circle_gradient(rl.Vector2(int(cx), int(cy)), r, rl.Color(*_c("base_light")), rl.Color(*_c("base_dark")))
        rl.draw_ring(rl.Vector2(cx, cy), r - 0.5, r + 1.8, 0, 360, 120, rl.Color(*_c("lavender")))
        rl.draw_ring(rl.Vector2(cx, cy), r + 1.8, r + 3.2, 0, 360, 120, rl.Color(*_c("ink")))
        grid = rl.Color(*ui.with_alpha(_c("lavender"), 70))
        for rr in (r * 0.66, r * 0.33):
            rl.draw_ring(rl.Vector2(cx, cy), rr - 0.6, rr + 0.6, 0, 360, 96, grid)
        rl.draw_line_ex(rl.Vector2(cx - r, cy), rl.Vector2(cx + r, cy), 1.0, grid)
        rl.draw_line_ex(rl.Vector2(cx, cy - r), rl.Vector2(cx, cy + r), 1.0, grid)
        for sign in (-1, 1):  # 輪の上と下の三角
            y0 = cy + sign * (r + 2)
            tri = [(cx - 6, y0 + sign * 8), (cx + 6, y0 + sign * 8), (cx, y0 - sign * 1)]
            ui.poly(tri, [_c("lavender")])
            ui.outline(tri, _c("ink"), 1.2, glow=False)
        for label, (dx, dz) in (("N", (0, 1)), ("E", (-1, 0)), ("S", (0, -1)), ("W", (1, 0))):  # 方角（北 = +Z）
            x, y = on_ring(dx * 1e3, dz * 1e3, r + 20)
            ui.text(label, x, y - 11, 21, _c("ink"), key=IT, align="center", outline=(_c("white"), 2))
        player, rival = match.fighters
        for ox, oz in others:
            x, y = to_radar(ox - player.x, oz - player.z)
            rl.draw_circle(int(x), int(y), 3, rl.Color(*_c("yellow")))
        x, y = to_radar(rival.x - player.x, rival.z - player.z)
        s = 7 + 1.5 * math.sin(rl.get_time() * 6)
        d = [(x, y - s * 1.4), (x + s, y), (x, y + s * 1.4), (x - s, y)]
        ui.poly([d[0], d[1], d[2]], [_c("pink_light")])
        ui.poly([d[0], d[2], d[3]], [_c("pink")])
        ui.outline(d, _c("white"), 1.3, glow=False)
        yaw = player.ch.yaw
        hx, hy = to_radar(math.sin(yaw) * 1e3, math.cos(yaw) * 1e3, clamp=False)
        ux, uy = hx - cx, hy - cy
        dd = math.hypot(ux, uy) or 1.0
        ux, uy = ux / dd, uy / dd
        tip = (cx + ux * 13, cy + uy * 13)
        left = (cx - ux * 7 - uy * 8, cy - uy * 7 + ux * 8)
        right = (cx - ux * 7 + uy * 8, cy - uy * 7 - ux * 8)
        notch = (cx - ux * 3, cy - uy * 3)
        ui.poly([tip, left, notch], [(60, 214, 255, 255)])
        ui.poly([tip, notch, right], [(180, 242, 255, 255)])
        ui.outline([tip, left, notch, right], _c("white"), 1.3, glow=False)

    # ------------------------------------------------------------ 操作ガイド（docs/ui-spec.md「操作ガイド」）
    def _guide(self, show):
        """板・縁・結晶は参考画像から起こした形（"guide"）。見出し・キーのバッジ・説明はここで描く"""
        G = T.GUIDE
        if not show:  # 閉じたときの小さな札（参考画像に無い。今までのもの）
            x, y, h = G["collapsed"]
            label = f"[G] {GUIDE_SHOW}"
            w = ui.measure(label, 15, JP) + 32
            ui.panel(ui.para(x, y, w, h, chamfer=5), [_c("base")], width=2.0, spikes=0, glow_color=None)
            ui.text(label, x + 16, y + 3, 15, _c("text"), key=JP, outline=(_c("ink"), 1))
            return
        shapes.draw("guide")  # 中身も描いてある（_guide_contents）

    def _guide_contents(self):
        """操作ガイドの見出し・キーのバッジ・説明（画面の座標。shapes.bake_with で板と一緒に 1 枚の絵にする）"""
        G = T.GUIDE
        ink = T.rgb(T.COLOR["guide_text"])
        (x0, y0, x1, y1), _, key, _, angle = G["title"]
        top, cap = T.FONT_METRICS[key]
        sx, sy = shapes.to_screen("guide", x0, y0)
        size = (y1 - y0) * shapes.scale("guide") / cap
        box_w = (x1 - x0) * shapes.scale("guide") * T.TEXT_FIT
        size *= min(1.0, box_w / max(1.0, ui.measure(GUIDE_TITLE, size, key)))  # 箱の幅に収める
        ui.text_rotated(GUIDE_TITLE, sx, sy - size * top, size, ink, angle, key=key, outline_px=size * G["bold"],
                        outline_color=ink)
        shapes.text_box("guide", G["hide"], f"[G] {GUIDE_HIDE}")
        keys = dict(GUIDE_ALL)
        for label, boxes, desc_x in G["rows"]:
            badge_boxes = boxes if isinstance(boxes[0], tuple) else (boxes,)
            labels = [k.strip() for k in label.split("/")] if len(badge_boxes) > 1 else [label]
            for text, box in zip(labels, badge_boxes):
                self._guide_badge(box, text)
            bx0, by0, bx1, by1 = badge_boxes[0]
            cy = (by0 + by1) / 2
            desc_cap = (by1 - by0) * G["desc_cap"]
            shapes.text_box("guide", ((desc_x, cy - desc_cap / 2, desc_x + 1, cy + desc_cap / 2), "left", "jp",
                                      "guide_text"), keys.get(label, ""))

    @staticmethod
    def _guide_badge(box, text):
        """キーのバッジ：紺の八角形（角を切った四角）に白い字"""
        G = T.GUIDE
        x0, y0, x1, y1 = box
        r = G["badge_radius"]
        poly = [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r), (x1 - r, y1), (x0 + r, y1), (x0, y1 - r),
                (x0, y0 + r)]
        ui.poly(shapes.pts("guide", poly), [T.rgb(T.COLOR["guide_badge"])])
        cy = (y0 + y1) / 2
        cap = (y1 - y0) * G["key_cap"]
        shapes.text_box("guide", ((x0, cy - cap / 2, x1, cy + cap / 2), "center", "jp", "guide_badge_text"), text, bold=G["bold"])

    def unload(self):
        for tex in self.portraits:
            if tex is not None:
                rl.unload_render_texture(tex)
        for baked in self.faces:
            if baked is not None:
                rl.unload_texture(baked[0])
        self.faces = [None, None]
        self.portraits = []


def _in_front(pos, camera):
    p, q = camera.position, camera.target
    return (pos.x - p.x) * (q.x - p.x) + (pos.y - p.y) * (q.y - p.y) + (pos.z - p.z) * (q.z - p.z) > 0


def _draw_offscreen_arrow(fighter, camera):
    """相手が画面の外（またはカメラの後ろ）にいるとき、画面の端にその方向の矢印を出す"""
    sw, sh = rl.get_screen_width(), rl.get_screen_height()
    pos = rl.Vector3(fighter.x, 1.0, fighter.z)
    behind = not _in_front(pos, camera)
    s = rl.get_world_to_screen(pos, camera)
    margin = 40
    if not behind and margin < s.x < sw - margin and margin < s.y < sh - margin:
        return
    cx, cy = sw / 2, sh / 2
    dx, dy = s.x - cx, s.y - cy
    if behind:
        dx, dy = -dx, -dy
        if abs(dy) < 1e-3 and abs(dx) < 1e-3:
            dy = 1.0
        dy = abs(dy) + sh  # 後ろにいるときは画面の下に出す
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    # 下は武器のボタンより上までにする（ボタンに重ならないように）
    bottom = sh - config.HUD_MARGIN_BOTTOM - config.HUD_BUTTON_SIZE[1] - 56
    down = bottom - cy
    k = min((sw / 2 - margin) / abs(ux) if abs(ux) > 1e-6 else 1e9,
            (down if uy > 0 else sh / 2 - margin) / abs(uy) if abs(uy) > 1e-6 else 1e9)
    ax, ay = cx + ux * k, cy + uy * k
    size = 22
    tip = (ax + ux * size, ay + uy * size)
    left = (ax - uy * size * 0.7, ay + ux * size * 0.7)
    right = (ax + uy * size * 0.7, ay - ux * size * 0.7)
    ui.panel([tip, left, right], [_c("mint")], width=2.0, spikes=0, glow_color=None)
    ui.text(fighter.name, ax - ux * 34, ay - uy * 34 - 10, 20, _c("text"), key=IT, align="center",
            outline=(_c("ink"), 2))
