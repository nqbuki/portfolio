import pytest

import config
from game.character import HURT, Character
from game.fight import FIGHT, KO_PHASE, Fighter, Match
from game.finisher import BEAT, DONE, FAIL, FINAL
from game.stage import dojo_walls
from input.base import InputState

DT = 1.0 / 60.0


def make_match(training=False):
    walls = dojo_walls()
    you = Fighter(0, "YOU", Character(walls, owner=0))
    cpu = Fighter(1, "CPU", Character(walls, owner=1, assist_angle_deg=180.0), is_cpu=True)
    m = Match([you, cpu], training=training)
    if not training:
        for _ in range(round((config.INTRO_TIME + DT) / DT)):
            m.update(DT, [])
    assert m.phase == FIGHT
    you.ch.place(0.0, 0.0, 0.0)
    cpu.ch.place(0.0, 3.0, 180.0)
    return m


def step(m, press_when=lambda m: False, special=False):
    """1フレーム進める。press_when(m) が True のフレームに攻撃ボタンを押す"""
    you, cpu = m.fighters
    press = press_when(m)
    m.ougi_press = press
    inp = m.filter_input(you, InputState(attack=press, special=special))
    you.ch.update(inp, DT, 0.0, target=(cpu.x, cpu.z))
    cpu.ch.update(InputState(), DT, 0.0, target=(you.x, you.z))
    m.update(DT, [])
    m.events = []


def start_ougi(m):
    you = m.fighters[0]
    you.gauge = config.GAUGE_MAX
    step(m, special=True)
    assert m.finisher is not None
    assert you.gauge == 0.0


def perfect(m):
    fin = m.finisher
    return fin is not None and fin.phase == BEAT and fin.ring is not None and fin.ring <= 0.0


def run_until_done(m, press_when=lambda m: False, limit=20.0):
    seen = set()
    for _ in range(round(limit / DT)):
        if m.finisher is None:
            return seen
        seen.add(m.finisher.phase)
        step(m, press_when)
    raise AssertionError("奥義が終わらない")


def test_needs_full_gauge():
    m = make_match()
    step(m, special=True)
    assert m.finisher is None


def test_cpu_special_is_still_power_up():
    m = make_match()
    cpu = m.fighters[1]
    cpu.gauge = config.GAUGE_MAX
    m.filter_input(cpu, InputState(special=True))
    assert m.finisher is None and cpu.ch.combat.power_time > 0.0


def test_perfect_ougi_deals_big_damage_and_pauses_timer():
    m = make_match()
    start_ougi(m)
    timer = m.timer
    seen = run_until_done(m, perfect)
    you, cpu = m.fighters
    assert FINAL in seen and FAIL not in seen
    expected = config.OUGI_BEAT_DAMAGE * config.OUGI_BEATS + config.OUGI_FINAL_DAMAGE
    assert cpu.hp == pytest.approx(config.FIGHTER_HP - expected)
    assert m.timer == timer  # 奥義の間は時間が止まる
    assert m.shown_hits >= config.OUGI_BEATS  # 連撃の数
    assert m.controls_enabled  # 終わったらまた操作できる
    assert you.ch.z > 1.0  # 相手の前まで詰め寄った
    assert cpu.ch.z > 3.0  # とどめで吹き飛んだ


def test_pressing_too_early_fails_and_attacker_stumbles():
    m = make_match()
    start_ougi(m)
    while m.finisher.phase != BEAT:
        step(m)
    step(m, lambda m: True)  # 輪が出た直後に押す
    fin = m.finisher
    assert fin.phase == FAIL and fin.success is False
    you, cpu = m.fighters
    assert you.ch.state == HURT
    assert cpu.hp == config.FIGHTER_HP  # 1回も当たっていない
    run_until_done(m)
    assert m.finisher is None


def test_not_pressing_fails_after_some_hits():
    m = make_match()
    start_ougi(m)
    fin = m.finisher
    run_until_done(m, lambda m: perfect(m) and m.finisher.beat < 2)  # 2回だけ押して、あとは押さない
    assert fin.success is False and fin.results == [True, True, False]
    cpu = m.fighters[1]
    assert cpu.hp == pytest.approx(config.FIGHTER_HP - 2 * config.OUGI_BEAT_DAMAGE)


def test_ougi_can_knock_out_and_win_the_round():
    m = make_match()
    you, cpu = m.fighters
    cpu.hp = 30.0
    start_ougi(m)
    run_until_done(m, perfect)
    assert cpu.ch.knocked_out and cpu.hp == 0.0
    assert m.phase == KO_PHASE and m.round_winner is you


def test_ougi_in_training_revives_sandbag():
    m = make_match(training=True)
    _, bag = m.fighters
    bag.hp = 20.0
    start_ougi(m)
    run_until_done(m, perfect)
    assert bag.ch.knocked_out and bag.revive_time > 0.0
    assert m.finisher is None and m.phase == FIGHT


def test_attack_animations_play_during_ougi():
    """奥義の連続技で、攻撃のアニメーションが本当に再生される（立ったまま当たらない）"""
    from game.animation import AnimationController
    roles = ["idle", "walk", "run", "punch_jab", "punch_cross", "sword_attack", "pistol_shoot", "spell_shoot",
             "hit_chest", "hit_head", "death"]
    ctrl = AnimationController({r: 30 for r in roles}, {"walk": 1.0, "run": 3.0})
    m = make_match()
    start_ougi(m)
    you = m.fighters[0]
    played, last_track = [], None
    for _ in range(round(15.0 / DT)):
        if m.finisher is None:
            break
        step(m, perfect)
        c = you.ch.combat
        ctrl.update(you.ch.state, you.ch.speed, DT, False, False, c.action_started, c.weapon, you.ch.hurt_started)
        cur = ctrl.current
        if cur is not None and cur is not last_track and cur.role.startswith("punch"):
            played.append(cur.role)  # 新しい攻撃の動きが始まった
        last_track = cur
    moves = config.OUGI["fists"]
    expected = len(moves["beat"]) * config.OUGI_BEATS + len(moves["final"])
    assert len(played) >= expected
    assert "punch_jab" in played and "punch_cross" in played


@pytest.mark.parametrize("weapon", list(config.OUGI))
def test_every_weapon_ougi_deals_full_damage(weapon):
    m = make_match()
    m.fighters[0].ch.combat.weapon = weapon
    start_ougi(m)
    run_until_done(m, perfect)
    expected = config.OUGI_BEAT_DAMAGE * config.OUGI_BEATS + config.OUGI_FINAL_DAMAGE
    assert m.fighters[1].hp == pytest.approx(config.FIGHTER_HP - expected)
