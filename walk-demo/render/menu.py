"""タイトル・キャラクター選び・ステージ選びの画面。

操作：上下左右（W/A/S/D・矢印）で選ぶ、Enter / Space / J / クリックで決定、Esc / Backspace で戻る、P で CPU の強さ。
見た目は戦闘画面と同じ（render/menu_ui.py の板・ui_kit のフォント。値は render/ui_theme.MENU）。
"""

import math
import random

import pyray as rl

import config
from game.stage import FIGHT_STAGES
from render import stage as stage_view
from render import warehouse
from render import menu_ui as mu
from render import ui_kit as ui
from render import ui_theme as T
from render.character import CharacterRenderer, load_character

TITLE_ITEMS = ["VS CPU", "TRAINING", "QUIT"]
STAGE_INFO = {
    "dojo": ("DOJO", "Tatami, shoji and paper lanterns. Walled in."),
    "shrine": ("SHRINE", "A shrine at dusk. Torii gate and falling cherry petals."),
    "rooftop": ("ROOFTOP", "A city rooftop at night. Helipad, neon and skyscrapers."),
    "warehouse": ("WAREHOUSE", "An abandoned warehouse. Brick walls, rusty steel and light from the skylights."),
}
RANDOM = "random"
COLS = 3
PREVIEW_DELAY = 0.25  # カーソルがこの時間止まってから見本のモデルを読み込む [s]（なぞっただけでは読み込まない）
STEP_LABELS = ["キャラ", "相手", "ステージ"]  # 対戦の準備の順番（画面の右上に出す）
PICK_PLAYER = "使うキャラを選んでください"
PICK_CPU = "次は相手（CPU）を選んでください"
YOU_LABEL = "あなた："
LOADING_TEXT = "キャラクターを読み込み中…"
MENU_TEXT = STEP_LABELS + [PICK_PLAYER, PICK_CPU, YOU_LABEL, "→", LOADING_TEXT]  # 画面に出す日本語（フォントの読み込みに使う）
M = T.MENU  # 見た目の値（変更前：STYLE_COLORS・SCREEN_COLORS＝金・赤の差し色、raylib の標準フォント）
FROZEN_FRAME = 0.2  # 前のフレームがこれより長くかかった（読み込みで止まっていた）ときはクリックを使わない [s]


def _pressed(*names):
    return any(rl.is_key_pressed(getattr(rl, "KEY_" + n)) for n in names)


class Menu:
    def __init__(self, lighting, cpu_level=None):
        self.lighting = lighting
        self.cpu_level = config.CPU_LEVEL if cpu_level is None else cpu_level
        self.assets = {}  # 見本のために読み込んだキャラクター（選んだら対戦に渡す）
        self.preview_tex = rl.load_render_texture(460, 600)
        self.frame = 0.0
        self.pending = None  # 次のフレームで読み込むキャラクター（先に LOADING を出すため）
        # キャラクター選びに入ったとき、まだ読んでいないキャラクターを1フレームに1人ずつ読む（読み終わるまで待つ）。
        # 一度読めば、カーソルを動かしても止まらない
        self.preload = None
        self.views = {}  # キャラクター -> CharacterRenderer（手の形を整えるのに使う）
        self.rest = 0.0  # カーソルが今の場所に止まっている時間
        self.reset()

    def reset(self):
        self.screen, self.cursor = "title", 0
        self.mode = self.player_char = self.cpu_char = None

    def back_to_select(self, mode):
        """対戦・試し打ちのあと、キャラクター選びから選び直す"""
        self.mode = mode
        chars = [c["id"] for c in config.CHARACTERS]
        self.screen = "player"
        self.cursor = chars.index(self.player_char) if self.player_char in chars else 0

    # ------------------------------------------------------------ 選ぶもの
    def _items(self):
        if self.screen == "title":
            return TITLE_ITEMS
        if self.screen in ("player", "cpu"):
            return [c["id"] for c in config.CHARACTERS] + [RANDOM]
        return FIGHT_STAGES + [RANDOM]

    def _rects(self):
        """選べる項目の画面上の四角 [(x, y, w, h), ...]"""
        n = len(self._items())
        if self.screen == "title":
            cx, top = rl.get_screen_width() // 2, 330
            return [(cx - 160, top + i * 70, 320, 56) for i in range(n)]
        if self.screen in ("player", "cpu"):
            return [(50 + (i % COLS) * 235, 150 + (i // COLS) * 82, 220, 70) for i in range(n)]
        return [(60, 170 + i * 84, 360, 70) for i in range(n)]

    # ------------------------------------------------------------ 動き
    def update(self, dt):
        """戻り値：None / "quit" / ("start", mode, player, cpu, stage, cpu_level)"""
        self.frame += dt * config.ANIM_SAMPLE_FPS
        if self.pending is not None:  # LOADING を1フレーム出したあとで読み込む
            self._load(self.pending)
            self.pending = None
        if self.screen in ("player", "cpu"):
            if self.preload is None:
                ids = [c["id"] for c in config.CHARACTERS]
                cur = self._items()[self.cursor]
                ids.sort(key=lambda c: c != cur)  # 今選んでいるキャラクターから
                self.preload = [c for c in ids if c not in self.assets]
            if self.preload:
                self._load(self.preload.pop(0))
                return None  # 読み終わるまで操作は受け付けない
        items = self._items()
        n = len(items)
        before = (self.screen, self.cursor)
        cols = COLS if self.screen in ("player", "cpu") else 1
        if _pressed("DOWN", "S"):
            self.cursor = (self.cursor + cols) % n
        if _pressed("UP", "W"):
            self.cursor = (self.cursor - cols) % n
        if cols > 1 and _pressed("RIGHT", "D"):
            self.cursor = (self.cursor + 1) % n
        if cols > 1 and _pressed("LEFT", "A"):
            self.cursor = (self.cursor - 1) % n
        if _pressed("P"):
            self.cpu_level = (self.cpu_level + 1) % len(config.CPU_LEVELS)
        mx, my = rl.get_mouse_x(), rl.get_mouse_y()
        # 読み込みで画面が止まっている間のクリックは、マウスの位置が古いまま届くことがあるので使わない
        frozen = rl.get_frame_time() > FROZEN_FRAME
        clicked = False
        for i, (x, y, w, h) in enumerate(self._rects()):
            if x <= mx < x + w and y <= my < y + h:
                if rl.get_mouse_delta().x or rl.get_mouse_delta().y:
                    self.cursor = i
                if rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT) and not frozen:
                    self.cursor, clicked = i, True
        self.rest = 0.0 if (self.screen, self.cursor) != before else self.rest + dt
        if self.screen in ("player", "cpu") and not clicked:
            cid = items[self.cursor]
            if cid != RANDOM and cid not in self.assets and self.pending is None and self.rest >= PREVIEW_DELAY:
                self.pending = cid
        if _pressed("ESCAPE", "BACKSPACE"):
            return self._back()
        if clicked or _pressed("ENTER", "KP_ENTER", "SPACE", "J"):
            return self._confirm(items[self.cursor])
        return None

    def _back(self):
        if self.screen == "title":
            return "quit"
        order = {"player": "title", "cpu": "player", "stage": "cpu" if self.mode == "vs" else "player"}
        self.screen, self.cursor = order[self.screen], 0
        return None

    def _confirm(self, item):
        chars = [c["id"] for c in config.CHARACTERS]
        if self.screen == "title":
            if item == "QUIT":
                return "quit"
            self.mode = "vs" if item == "VS CPU" else "training"
            self.screen, self.cursor = "player", chars.index(config.PLAYER_CHARACTER)
        elif self.screen == "player":
            self.player_char = random.choice(chars) if item == RANDOM else item
            if self.mode == "training":
                return ("start", "training", self.player_char, config.TRAINING_SANDBAG, "training", self.cpu_level)
            self.screen, self.cursor = "cpu", chars.index(config.CPU_CHARACTER)
        elif self.screen == "cpu":
            self.cpu_char = random.choice(chars) if item == RANDOM else item
            self.screen, self.cursor = "stage", 0
        else:
            stage = random.choice(FIGHT_STAGES) if item == RANDOM else item
            return ("start", "vs", self.player_char, self.cpu_char, stage, self.cpu_level)
        return None

    def _load(self, cid):
        asset = load_character(cid, extras=False)  # 見本は待機の動きだけでよい
        if asset is not None:
            self.lighting.apply_to_model(asset.model, asset.toon)
        self.assets[cid] = asset

    def take_assets(self, ids):
        """選んだキャラクターの読み込み済みモデルを対戦に渡す（対戦が終わると対戦の側で片付ける）。
        残りは次のキャラクター選びのために持っておく"""
        out = {}
        for cid in set(ids):
            if cid in self.assets:
                out[cid] = self.assets.pop(cid)
        self.preload = None  # 次にキャラクター選びに入ったとき、渡した分を読み直す
        return out

    def _view(self, cid, asset):
        view = self.views.get(cid)
        if view is None or view.asset is not asset:
            view = self.views[cid] = CharacterRenderer(asset, self.lighting)
        return view

    def unload_assets(self):
        for asset in self.assets.values():
            if asset is not None:
                asset.unload()
        self.assets = {}

    # ------------------------------------------------------------ 描画（render/menu_ui.py の板。値は ui_theme.MENU）
    def draw(self):
        w, h = rl.get_screen_width(), rl.get_screen_height()
        self._draw_background()
        accent = self.screen if self.screen in M["accent"] else "title"
        if self.screen == "title":
            mu.panel(w / 2 - 330, 92, 660, 128, "title", gems=M["gems_title"])
            mu.text("WALK DEMO", w / 2 + 16, 96, M["font_title"], M["text"], align="center")
            sub = f"3D FIGHTING  -  {len(config.CHARACTERS)} FIGHTERS  -  {len(FIGHT_STAGES)} STAGES  -  TRAINING"
            mu.text(sub, w / 2, 240, M["font_sub"], M["text"], align="center")
        elif self.screen in ("player", "cpu"):
            title = "SELECT YOUR FIGHTER" if self.screen == "player" else "SELECT OPPONENT (CPU)"
            mu.text(title, 50, 52, M["font_heading"], M["text"])
            if self.screen == "player":
                mu.text(PICK_PLAYER, 52, 108, M["font_jp"], M["text"], key="jpr")
            else:  # 相手を選ぶ画面：自分が何を選んだかを出して、前の画面と見分けがつくようにする
                you = self._char_name(self.player_char)
                x = 52 + mu.text(YOU_LABEL, 52, 108, M["font_jp"], M["dim"], key="jpr")
                x += mu.text(you, x, 104, 26, M["accent"]["player"][0]) + 14
                mu.text("→  " + PICK_CPU, x, 108, M["font_jp"], M["text"], key="jpr")
            if self.mode == "vs":
                self._draw_steps(["player", "cpu", "stage"].index(self.screen))
            self._draw_preview()
        else:
            mu.text("SELECT STAGE", 60, 72, M["font_heading"], M["text"])
        items = self._items()
        for i, (x, y, rw, rh) in enumerate(self._rects()):
            selected = i == self.cursor
            mu.panel(x, y, rw, rh, accent, selected)
            if self.screen == "cpu" and items[i] == self.player_char:  # 自分が選んだキャラの印
                mu.chip(x + rw - 64, y + 10, 50, 20, M["you_chip"])
                mu.text("YOU", x + rw - 39, y + 9, 19, M["you_text"], align="center", outline=False)
            label, sub, color = self._label(items[i])
            big = M["font_item"] if self.screen == "title" else M["font_item_small"]
            ty = y + (6 if sub else (rh - big * 0.82) / 2)
            mu.text(label, x + 20, ty, big, M["text_selected"] if selected else M["text"])
            if sub:
                mu.text(sub, x + 16, y + rh - 26, M["font_style"], color)
        hint = "ARROWS / WASD: select   ENTER / SPACE / J / CLICK: decide   ESC / BACKSPACE: back"
        if self.mode == "vs" or self.screen == "title":
            hint += f"   P: CPU LEVEL = {config.CPU_LEVELS[self.cpu_level]['name']}"
        mu.bar(0, h - 40, w, 40, M["outline"], 230)
        mu.bar(0, h - 40, w, 3, M["accent"][accent][0])
        mu.text(hint, 20, h - 33, M["font_hint"], M["text"], outline=False)
        if self.screen == "stage":
            if self.mode == "vs":
                self._draw_steps(2)
            item = items[self.cursor]
            name, desc = STAGE_INFO.get(item, ("RANDOM", "Pick one of the stages at random."))
            mu.text(desc, 60, h - 92, 24, M["text"])
        if self.preload:
            self._draw_preload(w, h)

    def _draw_preload(self, w, h):
        """キャラクターを先に読んでいる間の表示（何人目か）"""
        total = len(config.CHARACTERS)
        done = total - len(self.preload)
        mu.bar(0, 0, w, h, M["dark_bg"], 200)
        mu.panel(w / 2 - 260, h / 2 - 70, 520, 120, "player")
        mu.text(f"{LOADING_TEXT}  {done} / {total}", w / 2 + 10, h / 2 - 50, 24, M["text"], key="jpr", align="center")
        bw = 400
        x, y = (w - bw) / 2 + 10, h / 2 + 4
        mu.bar(x, y, bw, 14, M["fill_selected"])
        if done:
            mu.bar(x, y, round(bw * done / total), 14, M["accent"]["player"][0])

    @staticmethod
    def _char_name(cid):
        return next((c["name"] for c in config.CHARACTERS if c["id"] == cid), str(cid).upper())

    def _draw_steps(self, current):
        """右上の「1 キャラ → 2 相手 → 3 ステージ」。今の段を光らせる"""
        x, y = rl.get_screen_width() - 40, 26
        for i in reversed(range(len(STEP_LABELS))):
            label = f"{i + 1} {STEP_LABELS[i]}"
            on = i == current
            done = i < current
            color = M["text_selected"] if on else M["text"] if done else M["dim"]
            tw = round(ui.measure(label, 19, "jpr") + 34)
            mu.panel(x - tw, y, tw, 32, ["player", "cpu", "stage"][i], on, jags=False)
            mu.text(label, x - tw + 16, y + 5, 19, color, key="jpr", outline=False)
            x -= tw
            if i > 0:
                x -= mu.text("→", x - 10, y + 5, 19, M["dim"], key="jpr", align="right") + 18

    def _label(self, item):
        if self.screen == "title":
            return item, "", M["text"]
        if item == RANDOM:
            return "RANDOM", "?", M["sub_text"]["?"]
        if self.screen in ("player", "cpu"):
            c = next(c for c in config.CHARACTERS if c["id"] == item)
            return c["name"], c["style"], M["sub_text"].get(c["style"], M["dim"])
        return STAGE_INFO[item][0], "", M["text"]

    def _draw_background(self):
        """後ろでステージをゆっくり回して見せる（ステージ選びでは選んでいるステージ）"""
        stage = "dojo"
        if self.screen == "stage":
            item = self._items()[self.cursor]
            stage = item if item in STAGE_INFO else FIGHT_STAGES[int(rl.get_time() / 2) % len(FIGHT_STAGES)]
        a = rl.get_time() * 0.12
        cam = rl.Camera3D(rl.Vector3(math.sin(a) * 9, 4.2, math.cos(a) * 9), rl.Vector3(0, 1.2, 0),
                          rl.Vector3(0, 1, 0), 55, rl.CAMERA_PERSPECTIVE)
        self.lighting.use_stage(stage)
        if stage == "warehouse":  # 日の光の影（動く物は無いので、壁と天井と置き物だけ）
            warehouse.get().render_shadows(lambda: None)
        rl.clear_background(rl.Color(*stage_view.background(stage)))
        self.lighting.update(cam)
        rl.begin_mode_3d(cam)
        stage_view.draw_stage_floor(stage)
        self.lighting.begin()
        stage_view.draw_stage_lit(stage, rl.get_time(), cam)
        self.lighting.end()
        stage_view.draw_stage_glow(stage, rl.get_time())
        rl.end_mode_3d()
        rl.draw_rectangle(0, 0, rl.get_screen_width(), rl.get_screen_height(), rl.Color(0, 0, 0, M["shade"]))

    def _draw_preview(self):
        """右側に、選んでいるキャラクターをゆっくり回して見せる（待機のアニメーション）"""
        x, y = rl.get_screen_width() - 500, 100
        cid = self._items()[self.cursor]
        tex = self.preview_tex
        rl.begin_texture_mode(tex)
        fill = T.rgb(M["fill"])
        rl.clear_background(rl.Color(*fill))
        asset = self.assets.get(cid)
        accent = T.rgb(M["accent"][self.screen][0])
        if asset is not None:
            idle = asset.roles.get("idle")
            if idle is not None:
                anim = asset.anims[idle]
                rl.update_model_animation(asset.model, anim, self.frame % asset.clip_length(idle))
                self._view(cid, asset).shape_hands("relaxed")
            cam = rl.Camera3D(rl.Vector3(0, 1.1, 3.6), rl.Vector3(0, 0.9, 0), rl.Vector3(0, 1, 0), 38,
                              rl.CAMERA_PERSPECTIVE)
            self.lighting.use_stage("dojo")
            self.lighting.update(cam)
            rl.begin_mode_3d(cam)
            rl.draw_circle_3d(rl.Vector3(0, 0, 0), 0.8, rl.Vector3(1, 0, 0), 90, rl.Color(*accent[:3], 160))
            s = asset.scale
            angle = math.sin(rl.get_time() * 0.6) * 35 + asset.yaw_offset
            rl.draw_model_ex(asset.model, rl.Vector3(0, asset.y_offset, 0), rl.Vector3(0, 1, 0), angle,
                             rl.Vector3(s, s, s), rl.WHITE)
            if asset.toon:
                self.lighting.draw_outline(asset.model, rl.Vector3(0, asset.y_offset, 0), angle, s)
            rl.end_mode_3d()
        rl.end_texture_mode()
        src = rl.Rectangle(0, 0, tex.texture.width, -tex.texture.height)
        rl.draw_texture_rec(tex.texture, src, rl.Vector2(x, y), rl.WHITE)
        gem_sheet = "hdr_p1" if self.screen == "player" else "hdr_cpu"
        mu.frame(x, y, tex.texture.width, tex.texture.height, self.screen,
                 gems=tuple((gem_sheet,) + g[1:] for g in M["gems_preview"]))
        if cid == RANDOM:
            mu.text("?", x + 230, y + 240, 110, M["text"], align="center")
        elif asset is None:
            mu.text("LOADING...", x + 230, y + 285, 32, M["text"], align="center")
        else:
            c = next(c for c in config.CHARACTERS if c["id"] == cid)
            nw = round(ui.measure(c["name"], 34, "it") + 40)
            mu.panel(x + 60, y + 24, nw, 46, self.screen, jags=False)
            mu.text(c["name"], x + 78, y + 26, 34, M["text"])
            mu.text(c["style"], x + 66, y + 78, 20, M["sub_text"].get(c["style"], M["dim"]))

    def unload(self):
        self.unload_assets()
        rl.unload_render_texture(self.preview_tex)
        mu.unload()


def draw_loading(text="LOADING..."):
    rl.begin_drawing()
    rl.clear_background(rl.Color(*T.rgb(M["dark_bg"])))
    w, h = rl.get_screen_width(), rl.get_screen_height()
    pw = 420
    mu.panel((w - pw) / 2, h / 2 - 44, pw, 88, "title", gems=M["gems_loading"])
    mu.text(text, w / 2 + 10, h / 2 - 28, 44, M["text"], align="center")
    rl.end_drawing()
