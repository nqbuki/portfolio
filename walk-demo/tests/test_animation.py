import pytest

import config
from game.animation import SNAPSHOT, AnimationController
from game.character import AIR, IDLE, RUN, WALK

DT = 1.0 / 60.0
FULL = {"idle": 150, "walk": 80, "run": 40, "jump_start": 80, "jump_air": 150, "jump_land": 76}
REF = {"walk": 0.8, "run": 3.0}


def run(ctrl, state, speed, seconds, jumped=False, landed=False):
    ctrl.update(state, speed, DT, jumped, landed)
    for _ in range(round(seconds / DT) - 1):
        ctrl.update(state, speed, DT)


def test_blends_over_blend_time():
    c = AnimationController(FULL, REF)
    run(c, IDLE, 0.0, 0.5)
    c.update(WALK, 1.0, DT)
    assert c.current.role == "walk" and c.previous.role == "idle"
    assert 0.0 < c.weight < 0.2
    run(c, WALK, 1.0, config.BLEND_TIME - 2 * DT)
    assert c.previous is not None  # まだブレンド中
    run(c, WALK, 1.0, 3 * DT)
    assert c.previous is None and c.weight == 1.0


def test_interrupted_blend_uses_snapshot():
    c = AnimationController(FULL, REF)
    run(c, IDLE, 0.0, 0.5)
    c.update(WALK, 1.0, DT)
    c.update(RUN, 4.0, DT)  # ブレンド途中で次の切り替え
    assert c.previous.role == SNAPSHOT and c.capture_snapshot
    assert c.current.role == "run"


def test_locomotion_rate_follows_speed():
    c = AnimationController(FULL, REF)
    run(c, WALK, 0.8, 0.5)
    assert c.current.rate == pytest.approx(1.0)
    c.update(WALK, 1.2, DT)
    assert c.current.rate == pytest.approx(1.5)
    c.update(WALK, 100.0, DT)
    assert c.current.rate == config.MAX_LOCOMOTION_ANIM_SPEED


def test_walk_to_run_keeps_foot_phase():
    c = AnimationController(FULL, REF)
    run(c, WALK, 0.8, 0.5)
    phase = c.current.frame / FULL["walk"]
    c.update(RUN, 3.0, 0.0)
    assert c.current.frame / FULL["run"] == pytest.approx(phase)


def test_jump_start_then_air_loop():
    c = AnimationController(FULL, REF)
    run(c, IDLE, 0.0, 0.5)
    c.update(AIR, 0.0, DT, jumped=True)
    assert c.current.role == "jump_start" and not c.current.loop
    run(c, AIR, 0.0, 3.0)
    assert c.current.role == "jump_air"


def test_land_then_back_to_idle():
    c = AnimationController(FULL, REF)
    run(c, AIR, 0.0, 0.5, jumped=True)
    c.update(IDLE, 0.0, DT, landed=True)
    assert c.current.role == "jump_land"
    run(c, IDLE, 0.0, config.LAND_ANIM_TIME + DT)
    assert c.current.role == "idle"


def test_land_while_moving_skips_land_anim():
    c = AnimationController(FULL, REF)
    run(c, AIR, 4.0, 0.5, jumped=True)
    c.update(RUN, 4.0, DT, landed=True)
    assert c.current.role == "run"


def test_single_jump_clip_holds_last_pose():
    clips = {"idle": 150, "walk": 80, "run": 40, "jump_start": 30}
    c = AnimationController(clips, REF)
    c.update(AIR, 0.0, DT, jumped=True)
    run(c, AIR, 0.0, 2.0)
    assert c.current.role == "jump_start" and c.current.frame == clips["jump_start"] - 1


def test_no_jump_clip_holds_run_pose():
    clips = {"idle": 150, "walk": 80, "run": 40}
    c = AnimationController(clips, REF)
    run(c, RUN, 4.0, 0.5)
    c.update(AIR, 4.0, DT, jumped=True)
    assert c.current.role == "run" and c.current.hold
    frame = c.current.frame
    run(c, AIR, 4.0, 0.5)
    assert c.current.frame == frame


def test_no_clips_at_all():
    c = AnimationController({}, {})
    c.update(WALK, 1.0, DT)
    assert c.current is None


# ---------------------------------------------------------------- アクション・武器
from game.character import ACTION, AIM  # noqa: E402

ACTION_CLIPS = dict(FULL, punch_jab=52, punch_cross=60, sword_idle=100, sword_attack=92,
                    pistol_idle=100, pistol_shoot=38, aim=1)


def test_action_plays_once_then_blends_back():
    c = AnimationController(ACTION_CLIPS, REF)
    run(c, IDLE, 0.0, 0.5)
    c.update(ACTION, 0.0, DT, action="sword_attack", weapon="sword")
    assert c.current.role == "sword_attack" and not c.current.loop and c.previous.role == "idle"
    assert c.current.rate == config.ACTION_ANIM_SPEED["sword_attack"]
    run(c, ACTION, 0.0, 0.5)
    assert c.current.role == "sword_attack" and c.is_playing("sword_attack")
    c.update(IDLE, 0.0, DT, weapon="sword")
    assert c.current.role == "sword_idle" and c.previous.role == "sword_attack"


def test_weapon_idle_and_fallbacks():
    c = AnimationController(ACTION_CLIPS, REF)
    c.update(IDLE, 0.0, DT, weapon="pistol")
    assert c.current.role == "pistol_idle"
    c.update(IDLE, 0.0, DT, weapon="spell")  # spell_idle が無い -> 普通の待機
    assert c.current.role == "idle"
    c.update(ACTION, 0.0, DT, action="punch_cross")
    assert c.current.role == "punch_cross"
    c2 = AnimationController(dict(FULL, punch_jab=52), REF)
    c2.update(ACTION, 0.0, DT, action="punch_cross")  # ストレートが無い -> ジャブ
    assert c2.current.role == "punch_jab"
    c3 = AnimationController(FULL, REF)
    run(c3, IDLE, 0.0, 0.5)
    c3.update(ACTION, 0.0, DT, action="spell_shoot")  # アニメーションが無い -> 今の動きのまま
    assert c3.current.role == "idle"


def test_aim_state_uses_aim_pose():
    c = AnimationController(ACTION_CLIPS, REF)
    c.update(AIM, 0.0, DT, weapon="pistol")
    assert c.current.role == "aim" and c.current.rate == 0.0
    c = AnimationController(FULL, REF)  # 構えのアニメーションが無い -> 待機
    c.update(AIM, 0.0, DT, weapon="pistol")
    assert c.current.role == "idle"


# ---------------------------------------------------------------- 踊り
from game.character import DANCE  # noqa: E402


def test_dance_restarts_with_blend_at_end():
    c = AnimationController(dict(FULL, dance=120), REF)
    run(c, IDLE, 0.0, 0.5)
    c.update(DANCE, 0.0, DT)
    assert c.current.role == "dance" and c.previous.role == "idle"
    run(c, DANCE, 0.0, 119 / 60.0)  # 最後まで踊る
    assert c.current.role == "dance" and c.previous is not None and c.previous.role == "dance"
    assert c.current.frame < 2.0  # 最初から
    c.update(IDLE, 0.0, DT)  # やめたら待機へ
    assert c.current.role == "idle"


def test_victory_dances_once_then_idles():
    from game.character import VICTORY
    ctrl = AnimationController({"idle": 30, "dance": 20}, {})
    seen = []
    for _ in range(200):
        ctrl.update(VICTORY, 0.0, 1 / 60)
        seen.append(ctrl.current.role)
    assert seen[0] == "dance"
    assert seen[-1] == "idle"  # 踊り終えたら待機
    first_idle = seen.index("idle")
    assert all(r == "idle" for r in seen[first_idle:])  # もう踊らない
