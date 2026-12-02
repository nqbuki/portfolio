"""1回分の遊び（CPU との対戦 / 試し打ち場）：キャラクター・ステージを読み込み、毎フレーム動かして描く。"""

import math

import pyray as rl

import config
from game.ai import CpuBrain
from game.animation import AnimationController
from game.character import Character
from game.fight import Fighter, Match, separate
from game.projectiles import update_projectiles
from game.stage import camera_bounds, spawn_points, stage_boxes
from game.targets import Arena, make_targets
from input.base import InputState
from input.keyboard import any_down, any_pressed
from render import effects, fight_hud, hud, ougi_fx, scene, stage_fx, ui_kit
from render import stage as stage_view
from render.character import CharacterRenderer, load_character
from render import warehouse
from render.cinematic import CinematicCamera
from render.portrait import make_portrait

SANDBAG_MODES = ["STAND", "GUARD", "FIGHT"]  # 試し打ち場の練習相手の動き


def _wand_glow(combat):
    """杖の結晶の光り方（0〜1）：魔法を撃つ動きの間と、魔法陣が出ている間に光る"""
    glow = 0.0
    if combat.action in ("spell_shoot", "spell_enter"):
        glow = 0.6
    mc = combat.magic_circle
    if mc is not None:
        glow = max(glow, 1.0 - mc["age"] / config.MAGIC_CIRCLE["life"] * 0.6)
    return glow


class Body:
    """画面に出す1人分：動き（Character）・アニメーション・見た目をまとめたもの"""

    def __init__(self, character, char_id, lighting, asset=None, tint=None):
        self.ch = character
        self.char_id = char_id
        self.asset = asset if asset is not None else load_character(char_id)
        if self.asset is not None:
            self.asset.load_extras()  # キャラクター選びで読んだ見本には、蹴りなどの動きがまだ無い
        self.view = CharacterRenderer(self.asset, lighting)
        self.ctrl = AnimationController(self.view.clip_frames(), self.asset.ref_speed if self.asset else {})
        self.tint = tint
        if self.asset is not None:
            lighting.apply_to_model(self.asset.model, self.asset.toon)

    def recolor(self, material_colors):
        """色違いにする（材質の番号 -> 色）"""
        if self.asset is None:
            return
        model = self.asset.model
        for index, color in material_colors.items():
            if index < model.materialCount:
                model.materials[index].maps[rl.MATERIAL_MAP_ALBEDO].color = rl.Color(*color)

    def animate(self, dt):
        ch, c = self.ch, self.ch.combat
        self.ctrl.update(ch.state, ch.speed, dt, ch.jumped, ch.landed, c.action_started, c.weapon, ch.hurt_started,
                         ch.pose, ch.pose_id, ch.anim_boost)
        # 体の姿勢の計算（重い）：画質が low のときは anim_every フレームに 1 回。動きが切り替わる瞬間・構えている間は毎回
        self._anim_tick = getattr(self, "_anim_tick", id(self) % 2) + 1  # 2 人で計算するフレームをずらす
        every = config.QUALITY_PRESETS[config.QUALITY]["anim_every"]
        if every <= 1 or self._anim_tick % every == 0 or self.ctrl.capture_snapshot or self.ctrl.is_playing("aim"):
            self.view.apply(self.ctrl, c.aim_pitch, grip=c.weapon == "spell" and not ch.dancing and not ch.victory)
        # 魔法は杖の結晶から出す（今の姿勢での結晶の位置を、攻撃の処理に教える）
        c.wand_tip = self.view.wand_tip(ch.x, ch.y, ch.z, math.degrees(ch.yaw)) if c.weapon == "spell" else None

    def draw(self, flash=0.0):
        ch = self.ch
        base = self.tint or config.MODEL_TINT  # 攻撃を受けた瞬間は赤く光らせる
        tint = tuple(int(base[i] + (255 - base[i] if i == 0 else -base[i] * 0.7) * flash) for i in range(3)) + (255,)
        yaw = math.degrees(ch.yaw)
        self.view.draw(ch.x, ch.y, ch.z, yaw, tint)
        if ch.combat.weapon == "sword":  # さやは剣を選んでいるときだけ腰に下げる
            self.view.draw_sheath(ch.x, ch.y, ch.z, yaw, with_sword=ch.dancing or ch.knocked_out or ch.victory)
        if not ch.dancing and not ch.knocked_out and not ch.victory:  # 踊り・決着のあとは手に何も持たない
            self.view.draw_prop(ch.combat.weapon, ch.x, ch.y, ch.z, yaw, _wand_glow(ch.combat))

    def draw_shadow(self):
        ch = self.ch
        sx, sz = self.view.shadow_xz(ch.x, ch.z, math.degrees(ch.yaw))
        scene.draw_shadow(sx, sz, ch.y - ch.floor_y, ch.floor_y)

    def dance_time(self):
        cur = self.ctrl.current
        return cur.frame / config.ANIM_SAMPLE_FPS if cur and cur.role == "dance" else None

    def unload(self):
        if self.asset is not None:
            self.asset.unload()


class Session:
    """mode: "vs"（CPU と対戦）/ "training"（試し打ち場）"""

    def __init__(self, mode, player_char, cpu_char, stage, lighting, audio, cpu_level=None, assets=None):
        assets = dict(assets or {})
        self.mode, self.stage = mode, stage
        self.lighting, self.audio = lighting, audio
        lighting.use_stage(stage)
        self.boxes = stage_boxes(stage)
        training = mode == "training"
        t = config.TRAINING
        self.arena = Arena(make_targets(t["dummies"] if training else [], None, t["targets"] if training else ()))
        self.dummies = [x for x in self.arena.targets if x.kind == "dummy"]
        self.boards = [x for x in self.arena.targets if x.kind == "board"]
        obstacles = self.boxes + [x.obstacle for x in self.dummies]

        (px, pz, pyaw), (cx, cz, cyaw) = spawn_points(stage)
        self.player = Body(Character(obstacles, owner=0, start=(px, 0.0, pz), start_yaw_deg=pyaw), player_char,
                           lighting, assets.pop(player_char, None))
        mirror = cpu_char == player_char
        self.cpu = Body(Character(obstacles, owner=1, start=(cx, 0.0, cz), start_yaw_deg=cyaw, assist_angle_deg=180.0),
                        cpu_char, lighting, None if mirror else assets.pop(cpu_char, None),
                        tint=config.MIRROR_TINT if mirror and cpu_char != "mannequin" else None)
        if cpu_char == "mannequin":  # マネキンどうしは青く塗り替える
            self.cpu.recolor(config.CPU_MATERIAL_COLORS)
        self.bodies = [self.player, self.cpu]
        names = ("YOU", "SANDBAG" if training else "CPU")
        self.match = Match([Fighter(0, names[0], self.player.ch), Fighter(1, names[1], self.cpu.ch, is_cpu=True)],
                           training=training, spawns=list(spawn_points(stage)))
        self.brain = CpuBrain(level=cpu_level)
        self.sandbag_mode = 0
        self.cam = scene.FollowCamera((px, 0.0, pz), camera_bounds(stage))
        self.cine = CinematicCamera(camera_bounds(stage))  # 奥義のカメラ
        self.cine_on = False
        self._last_phase = None  # ラウンドの始まりを見つけるため
        portraits = [make_portrait(b.asset, lighting, b.tint) for b in self.bodies]
        names = [config.CHARACTERS[[c["id"] for c in config.CHARACTERS].index(cid)]["name"]
                 if cid in [c["id"] for c in config.CHARACTERS] else cid for cid in (player_char, cpu_char)]
        self.hud_view = fight_hud.FightHud(portraits, names)
        self.show_guide = config.UI_GUIDE_DEFAULT
        hud.set_dance_button(False)  # DANCE のボタンは出さない（試し打ち場の B キーはそのまま）
        self.projectiles = []
        self.show_debug = self.show_hitboxes = False

    def dancer(self):
        """踊っている人（踊りのボタン、または勝って踊っている）。踊りの曲を鳴らすのに使う"""
        for b in self.bodies:
            if b.ch.dancing or (b.ch.victory and b.dance_time() is not None):
                return b
        return None

    @property
    def character(self):
        return self.player.ch

    # ------------------------------------------------------------ 動き
    def update(self, dt, controls):
        """戻り値：None / "menu"（タイトルへ）/ "select"（キャラクター選びへ）"""
        keys = controls.keys
        match, ch = self.match, self.character
        clicked = None
        if rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT):
            b = hud.button_at(rl.get_mouse_x(), rl.get_mouse_y())
            clicked = b if isinstance(b, str) and b != "dance" else None
        if clicked == "menu" or any_pressed(keys["menu"]):
            return "menu"
        if clicked == "select" or any_pressed(keys["select"]):
            return "select"
        if any_pressed(keys["guide"]):
            self.show_guide = not self.show_guide
        if any_pressed(keys["reset"]):
            self.projectiles.clear()
            match.new_match()
            for t in self.dummies:
                t.hp, t.down_time = t.max_hp, 0.0
            self.cam.snap((ch.x, ch.y, ch.z))
        if any_pressed(keys["debug"]):
            self.show_debug = not self.show_debug
        if any_pressed(keys["hitbox"]):
            self.show_hitboxes = not self.show_hitboxes
        if any_pressed(keys["cpu_level"]):
            if self.mode == "training":
                self.sandbag_mode = (self.sandbag_mode + 1) % len(SANDBAG_MODES)
            else:
                self.brain.cycle_level()
        if match.phase == "intro" and any_pressed(keys["confirm"]):  # 始まりの演出を飛ばす
            match.skip_intro()
        if match.phase == "end" and (clicked == "rematch" or any_pressed(keys["confirm"])):
            self.projectiles.clear()
            match.new_match()

        you, foe = match.fighters
        raw = controls.poll()
        if self.mode == "vs":  # CPU との対戦では踊らない
            raw.dance = False
        match.ougi_press = raw.attack  # 奥義の輪に合わせて押したか
        inp = match.filter_input(you, raw)  # V で奥義が始まることがある
        fin = match.finisher
        wdt = dt * match.world_scale  # 奥義の一時停止・スローモーション、倒した瞬間のスローモーション
        foe_inp = InputState() if fin is not None else self._opponent_input(foe, you, dt)
        you.ch.update(inp, wdt, self.cam.yaw, target=(foe.x, foe.z))
        foe.ch.update(foe_inp, wdt, 0.0, target=(you.x, you.z))
        separate(you.ch, foe.ch)
        if self.mode == "training" and config.TRAINING["infinite"]:  # 試し打ち場では MP と弾が減らない
            for b in self.bodies:
                b.ch.combat.mp = config.MP_MAX
                b.ch.combat.ammo = config.PISTOL_AMMO

        spawned = [p for b in self.bodies for p in b.ch.combat.spawned]
        self.projectiles = update_projectiles(self.projectiles + spawned, wdt, self.boxes)
        match.update(dt, self.projectiles)
        self.arena.update(wdt, ch.combat, ch, self.projectiles)
        self.projectiles = [p for p in self.projectiles if p.alive]
        for b in self.bodies:
            b.animate(wdt)

        events = [e for b in self.bodies for e in b.ch.events] + self.arena.events + match.events
        match.events = []
        self.audio.handle(events)
        dancer = self.dancer()
        self.audio.update(dt, (ch.x, ch.z), [p for p in self.projectiles if p.is_column], dancer is not None,
                          dancer.dance_time() if dancer else None)
        rotate = float(any_down(keys["camera_left"])) - float(any_down(keys["camera_right"])) + raw.camera_turn
        rotate = max(-1.0, min(1.0, rotate))
        if match.phase == "intro" and self._last_phase != "intro":  # ラウンドの始め：いつものカメラを自分の後ろへ
            self.cam.yaw = ch.yaw
            self.cam.snap((ch.x, ch.y, ch.z))
        self._last_phase = match.phase
        self.cam.update((ch.x, ch.y, ch.z), rotate, dt)
        if match.finisher is not None:
            self.cine.apply(self.cam.camera, match.finisher)
            self.cine_on = True
        elif self.cine.apply_match(self.cam.camera, match):
            self.cine_on = True
        elif self.cine_on:
            self.cine.restore(self.cam.camera)
            self.cine_on = False

    def _opponent_input(self, foe, you, dt):
        if not self.match.controls_enabled:
            return InputState()
        if self.mode == "training":
            mode = SANDBAG_MODES[self.sandbag_mode]
            if mode == "STAND":
                return InputState()
            if mode == "GUARD":
                return InputState(guard=True)
        return self.match.filter_input(foe, self.brain.decide(foe, you, dt))

    # ------------------------------------------------------------ 描画
    def draw(self):
        cam, match, ch = self.cam, self.match, self.character
        t = rl.get_time()
        if self.stage == "warehouse":  # 日の光の影：先に光から見た深さを描いておく
            warehouse.get().render_shadows(self._draw_shadow_casters)
        rl.clear_background(rl.Color(*stage_view.background(self.stage)))
        self.lighting.update(cam.camera)
        rl.begin_mode_3d(cam.camera)
        if self.stage == "training":
            scene.draw_ground()
        else:
            stage_view.draw_stage_floor(self.stage)
        self.lighting.begin()
        stage_view.draw_stage_lit(self.stage, t, cam.camera)
        for i, b in enumerate(self.bodies):
            b.draw(match.fighters[i].flash / config.TARGET_FLASH_TIME)
        for d in self.dummies:
            effects.draw_dummy(d)
        self.lighting.end()
        stage_view.draw_stage_glow(self.stage, t)
        # 半透明のもの（影・光・竜巻）は不透明なものを描いた後に描く
        real_shadows = self.stage == "warehouse" and warehouse.get().has_shadows
        for b in self.bodies:
            if not real_shadows:  # 本物の影が落ちるステージでは、足元の丸い影は描かない
                b.draw_shadow()
        for d in self.dummies:
            if d.standing:
                scene.draw_shadow(d.x, d.z, 0.0, 0.0)
        for b in self.bodies:
            if b.ch.combat.power_time > 0.0:
                effects.draw_power_aura(b.ch.x, b.ch.y, b.ch.z, t)
        scene.draw_projectiles([p for p in self.projectiles if not p.is_column])
        for p in self.projectiles:
            if p.is_column:
                effects.draw_tornado(p)
        for b in self.bodies:
            if b.ch.combat.magic_circle is not None:
                effects.draw_magic_circle(b.ch.combat.magic_circle)
        fin = match.finisher
        if fin is not None:
            ougi_fx.draw_3d(fin)
        if self.show_hitboxes:
            rl.rl_disable_depth_test()
            effects.draw_hitboxes(ch, ch.combat, self.arena.targets + [match.fighters[1]], self.projectiles)
            effects.draw_hitboxes(self.cpu.ch, self.cpu.ch.combat, [], [])
            rl.rl_enable_depth_test()
        rl.end_mode_3d()

        hud.EXTRA_BUTTONS.clear()
        if fin is not None:  # 奥義の間は、いつもの表示を消して演出だけを出す
            ougi_fx.draw_2d(fin)
            return
        if stage_fx.cinematic_part(match):  # 試合の始まり・決着の演出
            ui_kit.begin_smooth()
            stage_fx.draw(match, self.hud_view.names, self.stage, self.brain.params["name"])
            ui_kit.end_smooth()
            return
        effects.draw_hp_bars(self.dummies, cam.camera)
        effects.draw_popups(self.arena.popups + match.popups, cam.camera)
        ui_kit.begin_smooth()  # 画面表示は2倍の大きさで描いて縮める（ぎざぎざにならないように）
        if self.mode == "training":
            others = [(t.x, t.z) for t in self.arena.targets]
            self.hud_view.draw_training(match, SANDBAG_MODES[self.sandbag_mode], cam.camera, self.boards, others,
                                        self.show_guide)
        else:
            self.hud_view.draw(match, self.brain.params["name"], cam.camera, self.show_guide, show_dance=False)
        hud.draw(ch.combat, ch.dancing)  # 武器のボタンはいちばん手前に
        self._draw_buttons()
        ui_kit.end_smooth()
        if self.show_hitboxes:
            rl.draw_text("HITBOX VIEW (H)", rl.get_screen_width() - 200, rl.get_screen_height() - 90, 18,
                         rl.Color(255, 80, 80, 255))
        if self.show_debug:
            _draw_debug(ch, self.player.ctrl, cam)

    def _draw_shadow_casters(self):
        """影を落とす動く物（キャラクターと手に持つ物）"""
        for i, b in enumerate(self.bodies):
            b.draw(0.0)

    def _draw_buttons(self):
        """右上の MENU / SELECT（いつでも）と、試合が終わったときの真ん中の大きなボタン"""
        w, h = rl.get_screen_width(), rl.get_screen_height()
        top = 128
        hud.text_button("select", "SELECT [Backspace]", w - 344, top, 172, 26)
        hud.text_button("menu", "MENU [M]", w - 156, top, 120, 26)
        if self.match.phase == "end":
            cx, cy = w // 2, h // 2 + 40
            hud.text_button("rematch", "REMATCH  [Space / J / Enter]", cx - 430, cy, 380, 54, highlight=True)
            hud.text_button("select", "CHARACTER SELECT", cx - 25, cy, 250, 54)
            hud.text_button("menu", "TITLE", cx + 250, cy, 130, 54)

    def unload(self):
        self.hud_view.unload()
        for b in self.bodies:
            b.unload()


def _draw_debug(ch, ctrl, cam):
    lines = [
        f"FPS {rl.get_fps()}",
        f"state {ch.state}   speed {ch.speed:.2f} m/s   weapon {ch.combat.weapon}"
        + (f"   action {ch.combat.action} {ch.combat.action_time:.2f}s" if ch.combat.action else ""),
        f"pos ({ch.x:.2f}, {ch.y:.2f}, {ch.z:.2f})   yaw {math.degrees(ch.yaw):.0f}   cam {math.degrees(cam.yaw):.0f}",
    ]
    if ctrl.current is not None:
        c = ctrl.current
        lines.append(f"anim {c.role} frame {c.frame:.1f} x{c.rate:.2f}")
        if ctrl.previous is not None:
            p = ctrl.previous
            lines.append(f"  from {p.role} frame {p.frame:.1f}  blend {ctrl.weight:.2f}")
    rl.draw_rectangle(5, 95, 430, 22 * len(lines) + 10, rl.Color(0, 0, 0, 120))
    for i, text in enumerate(lines):
        rl.draw_text(text, 12, 102 + 22 * i, 18, rl.RAYWHITE)
