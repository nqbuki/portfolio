"""キャラクターの位置・速度・向き・接地・状態。pyray は使わない。"""

import math

import config
from game.combat import ATTACK_ACTIONS, Combat
from input.base import InputState

IDLE = "idle"
WALK = "walk"
RUN = "run"
AIR = "air"
ACTION = "action"  # 攻撃・リロードなど（その場で止まる）
AIM = "aim"  # 銃を構えている（その場で止まり、カメラの向きを向く）
DANCE = "dance"  # 踊っている（その場で）
GUARD = "guard"  # ガードしている
HURT = "hurt"  # 攻撃を受けてのけぞっている（操作できない）
KO = "ko"  # 倒れた
VICTORY = "victory"  # 勝って喜んでいる
POSE = "pose"  # 試合の始まり・終わりの演出の動き（set_pose で決めたアニメーション。操作できない）


def wrap_angle(a):
    """角度 [rad] を -pi〜pi に収める。"""
    return (a + math.pi) % (2 * math.pi) - math.pi


def turn_toward(current, target, max_step):
    """current から target へ、最大 max_step [rad] だけ近い向きに回す。"""
    diff = wrap_angle(target - current)
    if abs(diff) <= max_step:
        return wrap_angle(target)
    return wrap_angle(current + math.copysign(max_step, diff))


def move_toward(vx, vz, tx, tz, max_step):
    """速度ベクトル (vx, vz) を (tx, tz) へ最大 max_step だけ近づける。"""
    dx, dz = tx - vx, tz - vz
    dist = math.hypot(dx, dz)
    if dist <= max_step or dist == 0.0:
        return tx, tz
    return vx + dx / dist * max_step, vz + dz / dist * max_step


def root_motion_at(track, t):
    """ROOT_MOTION の表（0.1 秒ごと）から、t 秒のときに進んだ距離 [m]"""
    k = t / 0.1
    i = int(k)
    if i >= len(track) - 1:
        return track[-1]
    return track[i] + (track[i + 1] - track[i]) * (k - i)


def camera_relative(move_x, move_z, camera_yaw):
    """入力（カメラから見た左右・前後）をワールドの XZ 方向に直す。長さは最大 1。"""
    fx, fz = math.sin(camera_yaw), math.cos(camera_yaw)  # カメラの前方
    rx, rz = -fz, fx  # カメラの右方向
    wx = fx * move_z + rx * move_x
    wz = fz * move_z + rz * move_x
    length = math.hypot(wx, wz)
    if length > 1.0:
        wx, wz = wx / length, wz / length
    return wx, wz


class Character:
    def __init__(self, boxes=(), owner=-1, start=None, start_yaw_deg=None, assist_angle_deg=None):
        self.boxes = list(boxes)  # game.world.Box のリスト
        self.combat = Combat(owner)
        self.start = start if start is not None else config.START_POSITION
        self.start_yaw_deg = config.START_YAW_DEG if start_yaw_deg is None else start_yaw_deg
        # 攻撃を始めたとき、この角度以内にいる相手の方へ向き直る（CPU は 180 で必ず向く）
        self.assist_angle = math.radians(config.ASSIST_ANGLE_DEG if assist_angle_deg is None else assist_angle_deg)
        self.reset()

    def reset(self):
        self.x, self.y, self.z = self.start
        self.vx = self.vy = self.vz = 0.0
        self.yaw = math.radians(self.start_yaw_deg)  # 0 で +Z を向く
        self.grounded = True
        self.floor_y = 0.0  # 真下の床の高さ
        self.air_time = 0.0
        self.jumped = False  # このフレームでジャンプした
        self.landed = False  # このフレームで着地した
        self.combat.reset()
        self.dancing = False
        self.step_distance = 0.0  # 前の足音から進んだ距離
        self.events = []  # このフレームに起きたこと（効果音用）。武器・攻撃のものも含む
        self.stun_time = 0.0  # のけぞって操作できない残り時間
        self.block_time = 0.0  # ガードで受け止めて固まっている残り時間
        self.guarding = False
        self.knocked_out = False
        self.victory = False
        self.hurt_started = False  # このフレームで攻撃を受けた（アニメーション用）
        self.target = None  # 相手の位置 (x, z)。向き直りとガードの向きに使う
        self.pose = None  # 演出の動き (用途, ループするか)。None なら普段どおり
        self.pose_id = 0  # 新しい演出の動きを始めるたびに増える（同じ動きでも最初から再生するため）
        self.anim_boost = 1.0  # 攻撃のアニメーションの速さの倍率（奥義の間は速くなる）
        self.state = IDLE

    @property
    def speed(self):
        """水平方向の速さ [m/s]"""
        return math.hypot(self.vx, self.vz)

    def floor_height(self, x, z, max_y):
        """(x, z) に立ったときの床の高さ。上面が max_y 以下の箱だけを床とみなす。"""
        foot = config.FOOT_RADIUS
        floor = 0.0
        for b in self.boxes:
            if b.max_y <= max_y and b.max_y > floor and \
                    b.min_x - foot <= x <= b.max_x + foot and b.min_z - foot <= z <= b.max_z + foot:
                floor = b.max_y
        return floor

    def update(self, inp, dt, camera_yaw=0.0, target=None):
        self.jumped = self.landed = False
        self.hurt_started = False
        self.target = target
        was_grounded = self.grounded
        self.stun_time = max(0.0, self.stun_time - dt)
        self.block_time = max(0.0, self.block_time - dt)
        if self.knocked_out or self.victory or self.stun_time > 0.0 or self.pose is not None:
            inp = InputState()  # 倒れている・勝った・のけぞっている・演出の間は操作できない
        self.guarding = self.block_time > 0.0 or (
            bool(inp.guard) and self.grounded and not self.combat.busy and not self.dancing)
        if self.guarding:
            inp = InputState(guard=True)  # ガード中は動けず攻撃もできない
        self.combat.update(inp, dt, self.grounded, self)
        self._assist_turn()
        was_dancing = self.dancing
        self._update_dance(inp)
        held = (self.combat.busy or self.combat.aiming or self.dancing or self.guarding or self.pose is not None
                or self.stun_time > 0.0 or self.knocked_out or self.victory)  # その場で止まっている

        if inp.jump and self.grounded and not held:
            self.vy = config.JUMP_SPEED
            self.grounded = False
            self.jumped = True

        self._move_horizontal(inp, dt, camera_yaw, held)
        self._root_motion(dt)
        self.x += self.vx * dt
        self.z += self.vz * dt
        self._collide_sides()
        self._move_vertical(dt)

        if self.grounded and not was_grounded:
            self.landed = True
        self.air_time = 0.0 if self.grounded else self.air_time + dt
        self.state = self._next_state()
        self._collect_events(dt, was_dancing)

    def _collect_events(self, dt, was_dancing):
        ev = list(self.combat.events)
        if self.jumped:
            ev.append(("jump",))
        if self.landed:
            ev.append(("land",))
        if self.dancing != was_dancing:
            ev.append(("dance", self.dancing))
        # 足音：歩幅ぶん進むごとに1歩
        if self.state in (WALK, RUN):
            self.step_distance += self.speed * dt
            stride = config.FOOTSTEP_DISTANCE[self.state]
            if self.step_distance >= stride:
                self.step_distance -= stride
                ev.append(("step", self.state))
        else:
            self.step_distance = config.FOOTSTEP_DISTANCE[WALK] * 0.5  # 歩き出してすぐ1歩目が鳴るように
        self.events = ev

    # ------------------------------------------------------------ 対戦
    def place(self, x, z, yaw_deg):
        """ラウンドの始めに立ち位置へ戻す（武器はそのまま）"""
        weapon = self.combat.weapon
        self.start, self.start_yaw_deg = (x, 0.0, z), yaw_deg
        self.reset()
        self.combat.weapon = weapon

    def _target_angle(self):
        if self.target is None:
            return None, None
        dx, dz = self.target[0] - self.x, self.target[1] - self.z
        return math.atan2(dx, dz), math.hypot(dx, dz)

    def _assist_turn(self):
        """攻撃を始めたとき、だいたい相手の方を向いていれば相手へ向き直る"""
        if self.combat.action_started not in ATTACK_ACTIONS:
            return
        angle, dist = self._target_angle()
        if angle is None:
            return
        melee = self.combat.weapon in ("fists", "kick", "sword")
        reach = config.ASSIST_RANGE["melee" if melee else "ranged"]
        limit = self.assist_angle if melee or self.assist_angle >= math.pi             else min(self.assist_angle, math.radians(config.ASSIST_ANGLE_RANGED_DEG))
        if dist <= reach and abs(wrap_angle(angle - self.yaw)) <= limit:
            self.yaw = angle

    def take_hit(self, dir_x, dir_z, knock, stun):
        """攻撃を受けた。dir: 攻撃が進む向き。前からの攻撃をガードしていれば "guard"、受けたら "hit"、
        すでに倒れていれば None を返す"""
        if self.knocked_out:
            return None
        length = math.hypot(dir_x, dir_z) or 1.0
        dx, dz = dir_x / length, dir_z / length
        facing = (math.sin(self.yaw), math.cos(self.yaw))
        from_front = -(facing[0] * dx + facing[1] * dz) >= math.cos(math.radians(config.GUARD_ANGLE_DEG) / 2)
        if self.guarding and from_front:
            self.block_time = config.GUARD_STUN
            self.vx, self.vz = dx * knock * 0.3, dz * knock * 0.3
            return "guard"
        self.stun_time = stun
        self.vx, self.vz = dx * knock, dz * knock
        self.combat.cancel()
        self.dancing = False
        self.guarding = False
        self.hurt_started = True
        self.state = HURT
        return "hit"

    def set_pose(self, role, loop=False):
        """演出の動きを始める（role：アニメーションの用途名）"""
        self.pose = (role, loop)
        self.pose_id += 1
        self.combat.cancel()
        self.dancing = False

    def clear_pose(self):
        self.pose = None

    def knock_out(self):
        self.knocked_out = True
        self.stun_time = 0.0
        self.combat.cancel()
        self.state = KO

    def _update_dance(self, inp):
        """踊りのボタンで踊る/やめる。動こうとしたり、攻撃などを始めたりしてもやめる。"""
        c = self.combat
        interrupted = (math.hypot(inp.move_x, inp.move_z) > config.INPUT_DEADZONE or inp.jump
                       or c.busy or c.aiming or c.pending_weapon is not None or not self.grounded)
        if self.dancing:
            if inp.dance or interrupted:
                self.dancing = False
        elif inp.dance and not interrupted:
            self.dancing = True

    def _move_horizontal(self, inp, dt, camera_yaw, held):
        if held:
            # 攻撃中・構え中などは移動の入力を受け付けず、その場で止まる（吹き飛ばされた勢いは少しずつ止まる）
            stunned = self.stun_time > 0.0 or self.block_time > 0.0 or self.knocked_out
            friction = config.KNOCK_FRICTION if stunned else config.GROUND_ACCEL
            self.vx, self.vz = move_toward(self.vx, self.vz, 0.0, 0.0, friction * dt)
            if self.combat.aiming and not self.combat.busy:
                self.yaw = turn_toward(self.yaw, camera_yaw, math.radians(config.AIM_TURN_SPEED_DEG) * dt)
            elif self.guarding:
                angle, _ = self._target_angle()  # ガードは相手の方を向く
                if angle is not None:
                    self.yaw = turn_toward(self.yaw, angle, math.radians(config.TURN_SPEED_DEG) * dt)
            return
        wx, wz = camera_relative(inp.move_x, inp.move_z, camera_yaw)
        amount = math.hypot(wx, wz)
        has_input = amount > config.INPUT_DEADZONE
        top = config.RUN_SPEED if inp.run else config.WALK_SPEED
        if self.grounded:
            tx, tz = (wx * top, wz * top) if has_input else (0.0, 0.0)
            self.vx, self.vz = move_toward(self.vx, self.vz, tx, tz, config.GROUND_ACCEL * dt)
        elif has_input:
            # 空中：入力があるときだけ少しずつ向きを変えられる（離すと勢いを保つ）
            top = max(top, self.speed)
            self.vx, self.vz = move_toward(self.vx, self.vz, wx * top, wz * top, config.AIR_ACCEL * dt)
        if has_input or inp.face_camera:
            target_yaw = math.atan2(wx, wz) if has_input else camera_yaw
            turn = config.TURN_SPEED_DEG if self.grounded else config.AIR_TURN_SPEED_DEG
            self.yaw = turn_toward(self.yaw, target_yaw, math.radians(turn) * dt)

    def _root_motion(self, dt):
        """アニメーションの中で前へ進む攻撃（飛び蹴りなど。ROOT_MOTION）は、その分だけ前へ進む"""
        c = self.combat
        track = config.ROOT_MOTION.get(c.action)
        if track is None or self.stun_time > 0.0 or dt <= 0.0:
            return
        speed = config.ACTION_ANIM_SPEED.get(c.action, 1.0) * self.anim_boost
        t1 = c.action_elapsed * speed
        t0 = max(0.0, t1 - dt * speed)
        step = root_motion_at(track, t1) - root_motion_at(track, t0)
        self.vx, self.vz = math.sin(self.yaw) * step / dt, math.cos(self.yaw) * step / dt

    def _collide_sides(self):
        """箱の側面にぶつかったら押し戻し、壁に向かう速度を消す。"""
        r = config.CHARACTER_RADIUS
        for b in self.boxes:
            # 足元より上にあり、体と高さが重なっている箱だけ
            if b.max_y <= self.y + config.STEP_TOLERANCE or b.min_y >= self.y + config.CHARACTER_HEIGHT:
                continue
            cx = min(max(self.x, b.min_x), b.max_x)
            cz = min(max(self.z, b.min_z), b.max_z)
            dx, dz = self.x - cx, self.z - cz
            dist = math.hypot(dx, dz)
            if dist >= r:
                continue
            if dist > 1e-9:
                nx, nz = dx / dist, dz / dist
                push = r - dist
            else:
                # 中心が箱の中に入った：いちばん近い側面から外へ出す
                exits = [
                    (self.x - b.min_x, -1.0, 0.0), (b.max_x - self.x, 1.0, 0.0),
                    (self.z - b.min_z, 0.0, -1.0), (b.max_z - self.z, 0.0, 1.0),
                ]
                depth, nx, nz = min(exits)
                push = depth + r
            self.x += nx * push
            self.z += nz * push
            into = self.vx * nx + self.vz * nz
            if into < 0.0:
                self.vx -= into * nx
                self.vz -= into * nz

    def _move_vertical(self, dt):
        self.floor_y = self.floor_height(self.x, self.z, self.y + config.STEP_TOLERANCE)
        if self.grounded:
            if self.y > self.floor_y + 1e-4:  # 足元の床が無くなった（段差から落ちる）
                self.grounded = False
            else:
                self.y = self.floor_y
                return
        # 重力一定なので厳密に積分する（フレームレートでジャンプの高さが変わらない）
        self.y += (self.vy + 0.5 * config.GRAVITY * dt) * dt
        self.vy += config.GRAVITY * dt
        if self.y <= self.floor_y and self.vy <= 0.0:
            self.y = self.floor_y
            self.vy = 0.0
            self.grounded = True

    def _next_state(self):
        if self.knocked_out:
            return KO
        if self.pose is not None:
            return POSE
        if self.victory:
            return VICTORY
        if self.stun_time > 0.0:
            return HURT
        if self.combat.busy:
            return ACTION
        if self.combat.aiming:
            return AIM
        if self.guarding:
            return GUARD
        if self.dancing:
            return DANCE
        if not self.grounded:
            # ジャンプしたらすぐ、段差から落ちたときは少し浮いてから空中状態にする
            if self.state == AIR or self.vy > 0.0 or self.air_time >= config.AIR_ENTER_DELAY:
                return AIR
        s = self.speed
        st = self.state
        if st == RUN:
            if s >= config.RUN_EXIT_SPEED:
                return RUN
            return WALK if s >= config.WALK_EXIT_SPEED else IDLE
        if st == WALK:
            if s >= config.RUN_ENTER_SPEED:
                return RUN
            return WALK if s >= config.WALK_EXIT_SPEED else IDLE
        # IDLE（または着地直後）
        if s >= config.RUN_ENTER_SPEED:
            return RUN
        return WALK if s >= config.WALK_ENTER_SPEED else IDLE
