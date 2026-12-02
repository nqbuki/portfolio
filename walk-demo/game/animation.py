"""どのアニメーションを、どの位置・速さで再生し、どうブレンドするかを決める。pyray は使わない。

実際にモデルへ姿勢を当てるのは render/character.py。

用途（role）の名前：
  idle, walk, run            ループ
  jump_start, jump_land      1回だけ再生して最後のポーズで止まる
  jump_air                   ループ
  sword_idle, pistol_idle, spell_idle    武器を持っているときの待機（ループ）。無ければ idle
  punch_jab, punch_cross, sword_attack, pistol_shoot, pistol_reload, spell_enter, spell_shoot, spell_exit
                             アクション。1回だけ再生（長さは game.combat 側の ACTION_TIME で決まる）
  dance                      踊り。最後まで踊ったら最初へブレンドでつないで繰り返す。無ければ idle
  hit_chest, hit_head, hit_umc, hit_umc2   攻撃を受けてのけぞる（1回だけ。受けるたびに順番に使う）
  guard                      ガードの構え（最後のポーズで止まる）
  death                      倒れる（最後のポーズで止まる）
  victory                    勝って喜ぶ（ループ）
  taunt                      試合の始まりの手ぶり（ループ）。演出の動き（POSE）では、どの用途でも指定できる
  aim                        銃の構え。pistol_aim_up/neutral/down を狙いの高さで混ぜた姿勢（描画側が作る）
"""

import config
from game.character import ACTION, AIM, AIR, DANCE, GUARD, HURT, IDLE, KO, POSE, RUN, VICTORY, WALK

SNAPSHOT = "_snapshot"  # ブレンド途中で次の切り替えが来たときの「その瞬間の姿勢」
LOCOMOTION = ("walk", "run")
ONE_SHOT = ("jump_start", "jump_land")


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


class Track:
    def __init__(self, role, frame=0.0, loop=True, hold=False):
        self.role = role
        self.frame = frame  # 小数のフレーム位置（raylib がフレーム間を補間する）
        self.rate = 1.0  # 再生速度の倍率
        self.loop = loop
        self.hold = hold  # True ならフレームを進めない（ポーズを保つ）
        self.finished = False


class AnimationController:
    def __init__(self, clip_frames, ref_speed):
        """clip_frames: 用途 -> ループに使うフレーム数。モデルに無い用途は含めない。"""
        self.clip_frames = dict(clip_frames)
        self.ref_speed = dict(ref_speed)
        self.current = None
        self.previous = None
        self.blend_time = 0.0
        self.land_time = 0.0
        self._speed = 0.0
        self.weapon = "fists"
        self.hits = 0  # のけぞりのアニメーションを交互に使うための数
        self.capture_snapshot = False  # True のフレームは、描画側が直前の姿勢を保存する
        self.boost = 1.0  # 攻撃のアニメーションの速さの倍率
        self.victory_danced = False  # 勝って1回踊り終えた（あとは待機）
        self._pose_id = None  # 今再生している演出の動きの番号

    @property
    def weight(self):
        """previous -> current のブレンド率（0 で previous、1 で current）"""
        if self.previous is None:
            return 1.0
        return smoothstep(self.blend_time / config.BLEND_TIME)

    def has(self, role):
        return role in self.clip_frames

    # ------------------------------------------------------------ 選択
    def ground_role(self, state):
        """地上の状態から再生する用途を選ぶ。モデルに無ければ近いもので代用する。"""
        weapon_idle = {"sword": "sword_idle", "pistol": "pistol_idle", "spell": "spell_idle"}.get(self.weapon)
        candidates = {
            IDLE: ([weapon_idle] if weapon_idle else []) + ["idle", "walk"],
            WALK: ["walk", "run", "idle"],
            RUN: ["run", "walk", "idle"],
        }.get(state, ["idle"])
        for role in candidates:
            if self.has(role):
                return role
        return None

    def action_role(self, action):
        """アクションの用途。モデルに無ければ近いもので代用する（無ければ None）。"""
        candidates = {"punch_cross": ["punch_cross", "punch_jab"], "punch_jab": ["punch_jab", "punch_cross"]}
        for role in candidates.get(action, [action]):
            if self.has(role):
                return role
        return None

    def _choose(self, state, jumped, landed, action, hurt=False, pose=None, pose_id=0):
        """(用途, 開始フレーム, ループするか, ポーズを保つか, 必ず切り替えるか) を返す。"""
        cur = self.current.role if self.current else None
        if state == POSE and pose is not None:
            role, loop = pose
            if not self.has(role):
                role, loop = self.ground_role(IDLE), True
            restart = pose_id != self._pose_id
            self._pose_id = pose_id
            return role, 0.0, loop, False, restart

        if state == KO:
            return ("death", 0.0, False, False, False) if self.has("death") else (self.ground_role(IDLE), 0.0, True, False, False)
        if state != VICTORY:
            self.victory_danced = False
        if state == VICTORY:  # 勝ったら1回だけ踊って、踊り終えたら待機（踊りが無ければ喜ぶ動き）
            if cur == "dance" and self.current.finished:
                self.victory_danced = True
            if self.victory_danced:
                return self.ground_role(IDLE), 0.0, True, False, False
            if self.has("dance"):
                return "dance", 0.0, False, False, False
            elif self.has("victory"):
                return "victory", 0.0, True, False, False
            else:
                return self.ground_role(IDLE), 0.0, True, False, False
        if state == HURT:
            if hurt:
                roles = [r for r in ("hit_chest", "hit_umc", "hit_head", "hit_umc2") if self.has(r)]
                if roles:
                    self.hits += 1
                    return roles[self.hits % len(roles)], 0.0, False, False, True
            return None  # のけぞりの途中
        if state == GUARD:
            if self.has("guard"):
                return "guard", 0.0, False, False, False
            state = IDLE

        if state == ACTION:
            role = self.action_role(action) if action else None
            if role is None:
                return None  # アクションの途中（またはモデルにそのアニメーションが無い）：今の動きを続ける
            return role, 0.0, False, False, True
        if state == AIM:
            if self.has("aim"):
                return "aim", 0.0, True, False, False
            state = IDLE
        if state == DANCE:
            if self.has("dance"):
                # 最後と最初のポーズが違う踊りでも飛ばないよう、ループせずに最後まで踊ったら最初へブレンドでつなぐ
                restart = cur == "dance" and self.current.finished
                return "dance", 0.0, False, False, restart
            state = IDLE

        if state == AIR:
            if jumped and self.has("jump_start"):
                skip = config.JUMP_START_SKIP * config.ANIM_SAMPLE_FPS
                return "jump_start", skip, False, False, True
            if cur == "jump_start" and not self.current.finished:
                return None  # 踏み切りを最後まで再生する
            if self.has("jump_air"):
                return "jump_air", 0.0, True, False, False
            if cur == "jump_start":
                return None  # 空中用が無い：踏み切りの最後のポーズを保つ
            fallback = "run" if self.has("run") else self.ground_role(RUN)
            return fallback, None, True, True, False  # ジャンプ用が無い：走りのポーズを保つ

        if landed and self.has("jump_land") and self._speed < config.LAND_ANIM_MAX_SPEED:
            self.land_time = config.LAND_ANIM_TIME
            skip = config.LAND_ANIM_SKIP * config.ANIM_SAMPLE_FPS
            return "jump_land", skip, False, False, True
        if cur == "jump_land" and self.land_time > 0.0 and state == IDLE:
            return None  # 着地の動きを見せている途中
        return self.ground_role(state), 0.0, True, False, False

    def rate_for(self, track, speed):
        role = track.role
        if track.hold or role == SNAPSHOT:
            return 0.0
        if role in LOCOMOTION:
            ref = self.ref_speed.get(role) or 1.0
            r = speed / ref
            return min(config.MAX_LOCOMOTION_ANIM_SPEED, max(config.MIN_LOCOMOTION_ANIM_SPEED, r))
        if role in config.ACTION_TIME:
            return config.ACTION_ANIM_SPEED.get(role, 1.0) * self.boost
        return {
            "idle": config.IDLE_ANIM_SPEED,
            "jump_start": config.JUMP_START_ANIM_SPEED,
            "jump_air": config.JUMP_AIR_ANIM_SPEED,
            "jump_land": config.LAND_ANIM_SPEED,
            "aim": 0.0,
            "dance": config.DANCE_ANIM_SPEED,
            "guard": config.GUARD_ANIM_SPEED,
            "hit_chest": config.HIT_ANIM_SPEED,
            "hit_head": config.HIT_ANIM_SPEED,
            "hit_umc": config.HIT_ANIM_SPEED,
            "hit_umc2": config.HIT_ANIM_SPEED,
            **config.ACTION_ANIM_SPEED,
        }.get(role, config.IDLE_ANIM_SPEED if role.endswith("_idle") else 1.0)

    def is_playing(self, role):
        return any(t is not None and t.role == role for t in (self.current, self.previous))

    # ------------------------------------------------------------ 更新
    def update(self, state, speed, dt, jumped=False, landed=False, action=None, weapon="fists", hurt=False,
               pose=None, pose_id=0, boost=1.0):
        """pose / pose_id：演出の動き（Character.pose）、boost：攻撃のアニメーションの速さの倍率"""
        self.capture_snapshot = False
        self.boost = boost
        self._speed = speed
        self.weapon = weapon
        self.land_time = max(0.0, self.land_time - dt)

        choice = self._choose(state, jumped, landed, action, hurt, pose, pose_id)
        if choice is not None:
            role, start, loop, hold, force = choice
            if role is None:
                self.current = self.previous = None
                return
            if self.current is None:
                self.current = Track(role, start or 0.0, loop, hold)
            elif force or role != self.current.role or hold != self.current.hold:
                self._start_transition(role, start, loop, hold)

        for track in (self.previous, self.current):
            if track is not None and track.role != SNAPSHOT:
                self._advance(track, speed, dt)

        if self.previous is not None:
            self.blend_time += dt
            if self.blend_time >= config.BLEND_TIME:
                self.previous = None

    def _advance(self, track, speed, dt):
        track.rate = self.rate_for(track, speed)
        length = self.clip_frames[track.role]
        track.frame += dt * config.ANIM_SAMPLE_FPS * track.rate
        if track.loop:
            track.frame %= length
        elif track.frame >= length - 1:
            track.frame = float(length - 1)  # 最後のポーズで止める
            track.finished = True

    def _start_transition(self, role, start, loop, hold):
        old = self.current
        if start is None:
            start = old.frame if old.role == role else 0.0  # 同じアニメーションのまま止める
        new = Track(role, start, loop, hold)
        if config.SYNC_LOCOMOTION_PHASE and old.role in LOCOMOTION and role in LOCOMOTION and old.role != role:
            phase = old.frame / self.clip_frames[old.role]
            new.frame = phase * self.clip_frames[role]
        if self.previous is not None:
            # ブレンドの途中で切り替わった：今見えている姿勢を固定して、そこから次へつなぐ
            self.previous = Track(SNAPSHOT)
            self.capture_snapshot = True
        else:
            self.previous = old
        self.current = new
        self.blend_time = 0.0
