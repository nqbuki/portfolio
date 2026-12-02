import math

import pytest

import config
from game.character import AIR, IDLE, RUN, WALK, Character, camera_relative, turn_toward, wrap_angle
from game.world import Box
from input.base import InputState

DT = 1.0 / 60.0


def step(ch, inp, seconds, camera_yaw=0.0):
    for _ in range(round(seconds / DT)):
        ch.update(inp, DT, camera_yaw)


FORWARD = InputState(move_z=1.0)
FORWARD_RUN = InputState(move_z=1.0, run=True)
NONE = InputState()
JUMP = InputState(jump=True)


# ---------------------------------------------------------------- 加速と最高速
def test_accelerates_gradually():
    ch = Character()
    ch.update(FORWARD, DT)
    assert 0.0 < ch.speed < config.WALK_SPEED
    assert ch.speed == pytest.approx(config.GROUND_ACCEL * DT)


def test_reaches_walk_and_run_top_speed():
    ch = Character()
    step(ch, FORWARD, 1.0)
    assert ch.speed == pytest.approx(config.WALK_SPEED)
    step(ch, FORWARD_RUN, 1.0)
    assert ch.speed == pytest.approx(config.RUN_SPEED)


def test_time_to_top_speed_matches_accel():
    ch = Character()
    t = 0.0
    while ch.speed < config.RUN_SPEED - 1e-9:
        ch.update(FORWARD_RUN, DT)
        t += DT
    assert t == pytest.approx(config.RUN_SPEED / config.GROUND_ACCEL, abs=DT)


def test_decelerates_when_released():
    ch = Character()
    step(ch, FORWARD_RUN, 1.0)
    ch.update(NONE, DT)
    assert ch.speed == pytest.approx(config.RUN_SPEED - config.GROUND_ACCEL * DT)
    step(ch, NONE, 1.0)
    assert ch.speed == 0.0


def test_diagonal_input_is_not_faster():
    ch = Character()
    step(ch, InputState(move_x=1.0, move_z=1.0, run=True), 1.0)
    assert ch.speed == pytest.approx(config.RUN_SPEED)


def test_input_is_camera_relative():
    # カメラが +X を向いている（yaw=90°）とき、「奥」は +X
    wx, wz = camera_relative(0.0, 1.0, math.radians(90))
    assert (wx, wz) == pytest.approx((1.0, 0.0), abs=1e-9)
    # カメラが +Z を向いているとき、「右」は -X（画面の右）
    wx, wz = camera_relative(1.0, 0.0, 0.0)
    assert (wx, wz) == pytest.approx((-1.0, 0.0), abs=1e-9)


# ---------------------------------------------------------------- 向きの補間
def test_turn_toward_is_limited_and_takes_short_way():
    step_ = math.radians(10)
    assert turn_toward(0.0, math.radians(90), step_) == pytest.approx(step_)
    # 170° -> -170° は 20° 回れば届く（反対回りで 340° 回らない）
    a = turn_toward(math.radians(170), math.radians(-170), step_)
    assert abs(wrap_angle(a - math.pi)) < 1e-9  # 180°（= -180°）
    assert turn_toward(0.0, 0.05, step_) == pytest.approx(0.05)


def test_character_turns_smoothly_not_instantly():
    ch = Character()
    back = InputState(move_z=-1.0)  # 真後ろ
    ch.update(back, DT)
    assert abs(math.degrees(ch.yaw)) == pytest.approx(config.TURN_SPEED_DEG * DT)
    step(ch, back, 180.0 / config.TURN_SPEED_DEG)
    assert abs(wrap_angle(ch.yaw - math.pi)) < 1e-6


# ---------------------------------------------------------------- ジャンプと着地
def test_jump_height_and_landing():
    ch = Character()
    ch.update(JUMP, DT)
    assert ch.jumped and not ch.grounded and ch.state == AIR
    peak, t, landed_at = 0.0, DT, None
    while t < 2.0:
        ch.update(NONE, DT)
        t += DT
        peak = max(peak, ch.y)
        if ch.landed:
            landed_at = t
            break
    expected_peak = config.JUMP_SPEED ** 2 / (2 * -config.GRAVITY)
    assert peak == pytest.approx(expected_peak, rel=0.03)
    assert landed_at == pytest.approx(2 * config.JUMP_SPEED / -config.GRAVITY, abs=2 * DT)
    assert ch.grounded and ch.y == 0.0 and ch.vy == 0.0 and ch.state == IDLE


def test_cannot_jump_in_air():
    ch = Character()
    ch.update(JUMP, DT)
    step(ch, NONE, 0.1)
    vy = ch.vy
    ch.update(JUMP, DT)
    assert not ch.jumped
    assert ch.vy < vy  # 重力で減速しただけ（二段ジャンプしない）


def test_air_control_is_limited():
    ch = Character()
    step(ch, FORWARD_RUN, 1.0)
    ch.update(InputState(move_z=1.0, run=True, jump=True), DT)
    step(ch, InputState(move_z=-1.0, run=True), 0.2)  # 空中で逆向きに入れる
    assert not ch.grounded
    assert ch.vz > config.RUN_SPEED - config.AIR_ACCEL * 0.25  # 少ししか変わらない


# ---------------------------------------------------------------- 状態の切り替わり
def test_states_idle_walk_run_air():
    ch = Character()
    assert ch.state == IDLE
    step(ch, FORWARD, 0.5)
    assert ch.state == WALK
    step(ch, FORWARD_RUN, 0.5)
    assert ch.state == RUN
    ch.update(InputState(move_z=1.0, run=True, jump=True), DT)
    assert ch.state == AIR
    step(ch, FORWARD_RUN, 1.0)
    assert ch.grounded and ch.state == RUN
    step(ch, NONE, 1.0)
    assert ch.state == IDLE


def test_walk_run_hysteresis():
    ch = Character()
    ch.state = RUN
    ch.vx, ch.vz = 0.0, (config.RUN_ENTER_SPEED + config.RUN_EXIT_SPEED) / 2
    assert ch._next_state() == RUN  # 走りからは EXIT を下回るまで走り
    ch.state = WALK
    assert ch._next_state() == WALK  # 歩きからは ENTER を超えるまで歩き


def test_reset_returns_to_start():
    ch = Character()
    step(ch, FORWARD_RUN, 1.0)
    ch.reset()
    assert (ch.x, ch.y, ch.z) == tuple(config.START_POSITION)
    assert ch.speed == 0.0 and ch.state == IDLE


# ---------------------------------------------------------------- 箱
BOX = Box(-1.0, 0.0, 2.0, 1.0, 0.5, 4.0)


def test_box_blocks_from_side():
    ch = Character([BOX])
    step(ch, FORWARD_RUN, 2.0)
    assert ch.z == pytest.approx(BOX.min_z - config.CHARACTER_RADIUS, abs=1e-6)
    assert ch.speed == pytest.approx(0.0, abs=1e-6)
    assert ch.state == IDLE


LONG_BOX = Box(-1.0, 0.0, 2.0, 1.0, 0.5, 6.0)


def test_can_jump_onto_box_and_walk_off():
    BOX = LONG_BOX
    ch = Character([BOX])
    step(ch, FORWARD_RUN, 0.3)
    ch.update(InputState(move_z=1.0, run=True, jump=True), DT)
    step(ch, NONE, 1.0)
    assert ch.grounded and ch.y == pytest.approx(BOX.max_y)
    assert BOX.min_z <= ch.z <= BOX.max_z
    step(ch, FORWARD, 5.0)  # 奥の端から歩いて降りる
    assert ch.grounded and ch.y == 0.0 and ch.z > BOX.max_z


# ---------------------------------------------------------------- 攻撃・武器
from game.character import ACTION, AIM  # noqa: E402

ATTACK = InputState(attack=True)


def select(ch, weapon):
    ch.update(InputState(weapon_select=config.WEAPONS.index(weapon)), DT)


def test_attack_stops_movement_and_blocks_jump():
    ch = Character()
    step(ch, FORWARD_RUN, 1.0)
    ch.update(InputState(move_z=1.0, run=True, attack=True), DT)
    assert ch.combat.action == "punch_jab" and ch.combat.action_started == "punch_jab" and ch.state == ACTION
    step(ch, InputState(move_z=1.0, run=True, jump=True), 0.3)
    assert ch.grounded and ch.speed == 0.0
    step(ch, NONE, config.ACTION_TIME["punch_jab"])
    assert ch.combat.action is None and ch.state == IDLE


def test_punch_combo_alternates_and_resets():
    ch = Character()
    ch.update(ATTACK, DT)
    step(ch, NONE, config.ACTION_TIME["punch_jab"])
    ch.update(ATTACK, DT)  # すぐ押す -> ストレート
    assert ch.combat.action == "punch_cross"
    step(ch, NONE, config.ACTION_TIME["punch_cross"])
    ch.update(ATTACK, DT)  # ストレートの次はジャブに戻る
    assert ch.combat.action == "punch_jab"
    step(ch, NONE, config.ACTION_TIME["punch_jab"] + config.PUNCH_COMBO_TIME + 0.1)
    ch.update(ATTACK, DT)  # 間が空いたらジャブから
    assert ch.combat.action == "punch_jab"


def test_attack_input_near_end_is_buffered():
    ch = Character()
    ch.update(ATTACK, DT)
    step(ch, NONE, config.ACTION_TIME["punch_jab"] - config.ATTACK_BUFFER_TIME / 2)
    ch.update(ATTACK, DT)  # 終わり際に押す
    assert ch.combat.action == "punch_jab"
    step(ch, NONE, config.ATTACK_BUFFER_TIME)
    assert ch.combat.action == "punch_cross"


def test_cannot_attack_in_air():
    ch = Character()
    ch.update(JUMP, DT)
    ch.update(ATTACK, DT)
    assert ch.combat.action is None and ch.state == AIR


def test_weapon_select_and_cycle():
    ch = Character()
    assert ch.combat.weapon == config.WEAPONS[0]
    select(ch, "sword")
    assert ch.combat.weapon == "sword"
    ch.update(ATTACK, DT)
    assert ch.combat.action == "sword_attack"
    step(ch, NONE, config.ACTION_TIME["sword_attack"])
    ch.update(InputState(weapon_cycle=1), DT)
    assert ch.combat.weapon == "pistol"
    ch.update(InputState(weapon_cycle=-1), DT)
    assert ch.combat.weapon == "sword"


def test_switch_waits_for_current_action():
    ch = Character()
    ch.update(ATTACK, DT)
    select(ch, "sword")
    assert ch.combat.weapon == "fists" and ch.combat.pending_weapon == "sword"
    step(ch, NONE, config.ACTION_TIME["punch_jab"])
    assert ch.combat.weapon == "sword" and ch.combat.pending_weapon is None


def test_spell_enter_and_exit_actions():
    ch = Character()
    select(ch, "spell")
    assert ch.combat.weapon == "spell" and ch.combat.action == "spell_enter"
    step(ch, NONE, config.ACTION_TIME["spell_enter"])
    select(ch, "fists")  # 魔法をしまう動きの後に素手になる
    assert ch.combat.action == "spell_exit" and ch.combat.weapon == "spell"
    step(ch, NONE, config.ACTION_TIME["spell_exit"])
    assert ch.combat.weapon == "fists"


def test_pistol_ammo_and_reload():
    ch = Character()
    select(ch, "pistol")
    for _ in range(config.PISTOL_AMMO):
        ch.update(ATTACK, DT)
        assert ch.combat.action == "pistol_shoot"
        step(ch, NONE, config.ACTION_TIME["pistol_shoot"])
    assert ch.combat.ammo == 0
    ch.update(ATTACK, DT)  # 弾切れ -> 自動でリロード
    assert ch.combat.action == "pistol_reload"
    step(ch, NONE, config.ACTION_TIME["pistol_reload"])
    assert ch.combat.ammo == config.PISTOL_AMMO
    ch.update(InputState(reload=True), DT)  # 満タンならリロードしない
    assert ch.combat.action is None


def test_shots_spawn_projectiles_forward():
    ch = Character()
    select(ch, "pistol")
    ch.update(ATTACK, DT)
    spawned = []
    for _ in range(30):
        ch.update(NONE, DT)
        spawned += ch.combat.spawned
    assert len(spawned) == 1
    p = spawned[0]
    assert p.kind == "pistol" and p.vz > 0 and abs(p.vx) < 1e-6  # 向いている方（+Z）へ飛ぶ


def test_aim_only_with_pistol_and_faces_camera():
    ch = Character()
    ch.update(InputState(aim=True), DT)
    assert ch.state != AIM  # 素手では構えない
    select(ch, "pistol")
    cam = math.radians(90)
    step(ch, InputState(aim=True, aim_pitch=1.0, move_z=1.0), 1.0, camera_yaw=cam)
    assert ch.state == AIM and ch.speed == 0.0
    assert abs(wrap_angle(ch.yaw - cam)) < 1e-6
    assert ch.combat.aim_pitch == 1.0


# ---------------------------------------------------------------- 踊り
from game.character import DANCE  # noqa: E402


def test_dance_toggle_and_interrupt():
    ch = Character()
    ch.update(InputState(dance=True), DT)
    assert ch.dancing and ch.state == DANCE
    step(ch, NONE, 1.0)
    assert ch.dancing
    ch.update(InputState(dance=True), DT)  # もう一度押すとやめる
    assert not ch.dancing and ch.state == IDLE
    ch.update(InputState(dance=True), DT)
    ch.update(FORWARD, DT)  # 動こうとするとやめる
    assert not ch.dancing
    ch.update(InputState(dance=True), DT)
    ch.update(ATTACK, DT)  # 攻撃してもやめる
    assert not ch.dancing and ch.combat.action == "punch_jab"


def test_cannot_dance_in_air_and_stays_in_place():
    ch = Character()
    step(ch, FORWARD_RUN, 1.0)
    ch.update(InputState(dance=True), DT)
    step(ch, NONE, 0.5)
    assert ch.dancing and ch.speed == 0.0
    ch.update(InputState(dance=True), DT)
    ch.update(JUMP, DT)
    ch.update(InputState(dance=True), DT)
    assert not ch.dancing


def test_sword_combo_cycles_three_swings():
    """剣は続けて押すと 振り下ろし → 横振り → 大剣の斬り → 跳んで斬る"""
    ch = Character()
    select(ch, "sword")
    seen = []
    for _ in range(4):
        ch.update(ATTACK, DT)
        seen.append(ch.combat.action)
        step(ch, NONE, config.ACTION_TIME[ch.combat.action])
    assert seen == ["sword_attack", "sword_slash", "sword_great", "sword_leap"]


def test_kick_combo_and_reset_after_pause():
    ch = Character()
    select(ch, "kick")
    seen = []
    for _ in range(6):  # 右 → 左 → MMA キック → 内回し蹴り → 飛び蹴り → 右
        ch.update(ATTACK, DT)
        seen.append(ch.combat.action)
        step(ch, NONE, config.ACTION_TIME[ch.combat.action])
    assert seen == ["kick_right", "kick_left", "kick_mma", "kick_crescent", "kick_flying", "kick_right"]
    step(ch, NONE, config.PUNCH_COMBO_TIME + 0.1)  # 間が空くと最初から
    ch.update(ATTACK, DT)
    assert ch.combat.action == "kick_right"



def test_flying_kick_moves_forward_like_the_animation():
    """飛び蹴りはアニメーションの中で前へ進んだ分だけ、キャラクターも前へ進む"""
    ch = Character()
    ch.combat.weapon = "kick"
    ch.combat.last_punch, ch.combat.since_action = "kick_crescent", 0.0  # 次が飛び蹴り
    z0 = ch.z
    ch.update(ATTACK, DT)
    assert ch.combat.action == "kick_flying"
    step(ch, NONE, config.ACTION_TIME["kick_flying"])
    assert ch.z - z0 > config.ROOT_MOTION["kick_flying"][-1] * 0.8


# ---------------------------------------------------------------- 頭のセンサー：視点の向きへ体を向ける
def test_face_camera_turns_while_standing():
    ch = Character()
    cam = math.radians(90)
    step(ch, InputState(face_camera=True), 1.0, camera_yaw=cam)
    assert wrap_angle(ch.yaw - cam) == pytest.approx(0.0, abs=1e-6)
    assert ch.speed == pytest.approx(0.0)  # 向きを変えるだけで動かない


def test_without_face_camera_standing_keeps_yaw():
    ch = Character()
    yaw = ch.yaw
    step(ch, NONE, 1.0, camera_yaw=math.radians(90))
    assert ch.yaw == pytest.approx(yaw)
