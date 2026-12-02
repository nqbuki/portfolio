import math

import pytest

import config
from game.ai import CpuBrain
from game.character import GUARD, HURT, KO, POSE, VICTORY, Character
from game.fight import END, FIGHT, INTRO, KO_PHASE, Fighter, Match, separate
from game.projectiles import update_projectiles
from game.stage import dojo_walls
from input.base import InputState

DT = 1.0 / 60.0


def make_match():
    walls = dojo_walls()
    you = Fighter(0, "YOU", Character(walls, owner=0))
    cpu = Fighter(1, "CPU", Character(walls, owner=1, assist_angle_deg=180.0), is_cpu=True)
    return Match([you, cpu])


def run(match, seconds, you_input=None, brain=None, projectiles=None):
    """you_input(match) -> InputState。brain があれば CPU を動かす"""
    projectiles = projectiles if projectiles is not None else []
    you, cpu = match.fighters
    for _ in range(round(seconds / DT)):
        inp = match.filter_input(you, you_input(match) if you_input else InputState())
        cinp = brain.decide(cpu, you, DT) if (brain and match.controls_enabled) else InputState()
        cinp = match.filter_input(cpu, cinp)
        you.ch.update(inp, DT, 0.0, target=(cpu.x, cpu.z))
        cpu.ch.update(cinp, DT, 0.0, target=(you.x, you.z))
        separate(you.ch, cpu.ch)
        projectiles = update_projectiles(projectiles + you.ch.combat.spawned + cpu.ch.combat.spawned, DT,
                                         dojo_walls())
        match.update(DT, projectiles)
        projectiles = [p for p in projectiles if p.alive]
        match.events = []
    return projectiles


def to_fight(match):
    run(match, config.INTRO_TIME + DT)
    assert match.phase == FIGHT


def face_to_face(match, gap=0.9):
    you, cpu = match.fighters
    you.ch.place(0.0, 0.0, 0.0)
    cpu.ch.place(0.0, gap, 180.0)


# ---------------------------------------------------------------- ラウンドの流れ
def test_intro_blocks_input_then_fight():
    m = make_match()
    assert m.phase == INTRO and not m.controls_enabled
    assert m.filter_input(m.fighters[0], InputState(attack=True)).attack is False
    to_fight(m)


def test_punch_damages_and_fills_gauge():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    run(m, config.ACTION_TIME["punch_jab"], lambda mm: InputState(attack=True))
    you, cpu = m.fighters
    dmg = config.MELEE["punch_jab"]["damage"]
    assert cpu.hp == pytest.approx(config.FIGHTER_HP - dmg)
    assert you.gauge == pytest.approx(dmg * config.GAUGE_ON_DEAL)
    assert cpu.gauge == pytest.approx(dmg * config.GAUGE_ON_TAKE)


def test_combo_counts_in_vs_and_stays_shown_briefly():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    run(m, config.ACTION_TIME["punch_jab"], lambda mm: InputState(attack=True))
    run(m, config.ACTION_TIME["punch_cross"], lambda mm: InputState(attack=True))
    jab, cross = config.MELEE["punch_jab"]["damage"], config.MELEE["punch_cross"]["damage"]
    assert m.combo_hits == 2 and m.shown_hits == 2
    assert m.shown_damage == pytest.approx(jab + cross)
    run(m, config.COMBO_WINDOW + 0.1)
    assert m.combo_hits == 0  # コンボは切れる
    assert m.shown_hits == 2 and m.combo_age > config.COMBO_WINDOW  # 表示は消えながら残る
    m.start_round()
    assert m.shown_hits == 0 and m.combo_hits == 0  # 次のラウンドでは消える


def test_hit_stuns_knocks_back_and_cancels_attack():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    you, cpu = m.fighters
    cpu.ch.update(InputState(weapon_select=config.WEAPONS.index("sword")), DT)
    cpu.ch.update(InputState(attack=True), DT)  # CPU が剣を振りかぶったところを殴る
    assert cpu.ch.combat.action == "sword_attack"
    run(m, 0.2, lambda mm: InputState(attack=True))
    assert cpu.ch.state == HURT and cpu.ch.combat.action is None
    assert cpu.z > 0.9  # 後ろへ飛ばされた


def test_guard_reduces_damage_from_front_only():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    you, cpu = m.fighters
    cpu.ch.update(InputState(guard=True), DT, target=(you.x, you.z))
    assert cpu.ch.state == GUARD
    assert cpu.ch.take_hit(0.0, 1.0, 2.0, 0.3) == "guard"  # 正面から
    cpu.ch.yaw = 0.0  # 背中を向けている
    assert cpu.ch.take_hit(0.0, 1.0, 2.0, 0.3) == "hit"


def test_guarded_hit_damage():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    you, cpu = m.fighters

    for _ in range(3):
        cpu.ch.update(InputState(guard=True), DT, target=(you.x, you.z))
    you.ch.update(InputState(attack=True), DT, target=(cpu.x, cpu.z))
    for _ in range(round(config.ACTION_TIME["punch_jab"] / DT)):
        cpu.ch.update(InputState(guard=True), DT, target=(you.x, you.z))
        you.ch.update(InputState(), DT, target=(cpu.x, cpu.z))
        m.update(DT, [])
    assert cpu.hp == pytest.approx(config.FIGHTER_HP - config.MELEE["punch_jab"]["damage"] * config.GUARD_DAMAGE)


class _PunchingBrain:
    """必殺技を1回押してから殴り続ける CPU"""

    def __init__(self):
        self.first = True

    def decide(self, me, rival, dt):
        special, self.first = self.first, False
        return InputState(special=special, attack=not special)


def test_cpu_special_makes_next_attack_stronger():
    """CPU の必殺技は、次の攻撃1回を強くする（プレイヤーの V は奥義。test_finisher.py）"""
    m = make_match()
    to_fight(m)
    face_to_face(m)
    you, cpu = m.fighters
    cpu.gauge = config.GAUGE_MAX
    run(m, DT, brain=_PunchingBrain())
    assert cpu.gauge == 0 and cpu.ch.combat.power_time > 0
    brain = _PunchingBrain()
    brain.first = False
    run(m, config.ACTION_TIME["punch_jab"], brain=brain)
    dmg = config.MELEE["punch_jab"]["damage"] * config.POWER_DAMAGE
    assert you.hp == pytest.approx(config.FIGHTER_HP - dmg)
    assert cpu.ch.combat.power_time == 0  # 1回で終わり


def test_ko_round_and_match_end():
    m = make_match()
    to_fight(m)
    face_to_face(m)
    you, cpu = m.fighters
    cpu.hp = 5.0
    run(m, config.ACTION_TIME["punch_jab"], lambda mm: InputState(attack=True))
    assert m.phase == KO_PHASE and m.wins == [1, 0]
    assert cpu.ch.state == KO
    assert m.world_scale < 1.0  # 倒した瞬間はスローモーション
    run(m, config.KO_FLOURISH_AT + DT)
    assert you.ch.state == POSE and you.ch.pose[0] == config.FLOURISH["fists"]  # 武器の決めの動き
    run(m, config.KO_VICTORY_AT - config.KO_FLOURISH_AT)
    assert you.ch.state == VICTORY and m.message == "YOU WIN"
    run(m, config.KO_TIME + config.INTRO_TIME_SHORT)
    assert m.round == 2 and m.phase == FIGHT and cpu.hp == config.FIGHTER_HP and not cpu.ch.knocked_out
    face_to_face(m)
    cpu.hp = 5.0
    run(m, config.ACTION_TIME["punch_jab"], lambda mm: InputState(attack=True))
    run(m, config.KO_TIME + DT)
    assert m.phase == END and m.match_winner is you and m.message == "YOU WIN!"


def test_time_up_goes_to_higher_hp():
    m = make_match()
    to_fight(m)
    m.fighters[0].hp = 40.0
    m.fighters[1].hp = 60.0
    m.timer = 0.05
    run(m, 0.1)
    assert m.phase == KO_PHASE and m.time_up and m.round_winner is m.fighters[1]


def test_own_projectile_does_not_hit_self():
    m = make_match()
    to_fight(m)
    you, cpu = m.fighters
    you.ch.update(InputState(weapon_select=config.WEAPONS.index("pistol")), DT)
    you.ch.place(0.0, 0.0, 0.0)
    cpu.ch.place(0.0, 6.0, 180.0)
    pressed = []

    def once(mm):  # 1回だけ撃つ
        pressed.append(1)
        return InputState(attack=len(pressed) == 1)
    run(m, 0.6, once)
    assert you.hp == config.FIGHTER_HP
    assert cpu.hp == pytest.approx(config.FIGHTER_HP - config.PROJECTILES["pistol"]["damage"])


def test_separate_keeps_fighters_apart():
    a, b = Character(), Character()
    b.x = 0.1
    separate(a, b)
    assert math.hypot(a.x - b.x, a.z - b.z) == pytest.approx(2 * config.CHARACTER_RADIUS)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_cpu_beats_idle_player(level):
    """何もしないプレイヤーに、CPU はどの強さでも試合に勝てる（近づく・持ち替える・攻撃するが動いている）"""
    m = make_match()
    brain = CpuBrain(level=level, seed=1)
    for _ in range(12):
        run(m, 10.0, brain=brain)
        if m.phase == END:
            break
    assert m.phase == END and m.match_winner is m.fighters[1]


def test_ranged_attack_does_not_snap_to_far_side_target():
    """銃・魔法は、相手がほぼ正面にいるときだけ向き直る（カメラを回して別の方向へ撃てる）"""
    ch = Character()
    ch.update(InputState(weapon_select=config.WEAPONS.index("pistol")), DT)
    ch.yaw = math.radians(60)  # 相手（+Z 方向）から 60 度ずれた方を向いている
    ch.update(InputState(attack=True), DT, target=(0.0, 8.0))
    assert ch.yaw == pytest.approx(math.radians(60))
    ch2 = Character()
    ch2.update(InputState(weapon_select=config.WEAPONS.index("pistol")), DT)
    ch2.yaw = math.radians(10)
    ch2.update(InputState(attack=True), DT, target=(0.0, 8.0))
    assert ch2.yaw == pytest.approx(0.0, abs=1e-6)  # ほぼ正面なら向き直る


def test_first_round_intro_poses_and_messages():
    m = make_match()
    you, cpu = m.fighters
    run(m, DT)
    assert you.ch.state == POSE and you.ch.pose == ("taunt", True)  # 2人とも手ぶり
    s_sweep, s_rival, s_player = config.INTRO_SHOTS
    run(m, s_sweep + DT)
    assert cpu.ch.pose[0] == config.FLOURISH[cpu.ch.combat.weapon]  # 相手の決めの動き
    run(m, s_rival - s_sweep)
    assert you.ch.pose[0] == config.FLOURISH[you.ch.combat.weapon]  # 自分の決めの動き
    run(m, s_player - s_rival)
    assert you.ch.pose[0] == "guard" and cpu.ch.pose[0] == "guard"  # 構える
    run(m, m.intro_time - m.phase_time - config.FIGHT_TEXT_TIME + DT)
    assert m.message == "FIGHT!"
    to_fight(m)
    assert you.ch.pose is None and you.ch.state != POSE  # 動ける


def test_skip_intro():
    m = make_match()
    run(m, 0.2)
    m.skip_intro()
    assert m.message == "FIGHT!"
    run(m, config.FIGHT_TEXT_TIME + DT)
    assert m.phase == FIGHT
