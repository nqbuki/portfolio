"""試合の始まり・決着の画面の演出：上下の黒い帯、ステージの名前、キャラクターの名前のカード、K.O. などの文字。
カードは戦闘画面と同じ見た目（render/menu_ui.py の板・トレースした宝石。値は render/ui_theme.INTRO_CARD）。"""

import pyray as rl

import config
from game.fight import INTRO, KO_PHASE
from render import menu_ui as mu
from render import ui_kit as ui
from render import ui_theme as T

STAGE_NAMES = {"dojo": "道場", "shrine": "夕暮れの社", "rooftop": "夜の屋上", "warehouse": "廃倉庫"}
STAGE_LABEL = "ステージ"
TEXTS = list(STAGE_NAMES.values()) + [STAGE_LABEL]
IT, JP = "it", "jpr"
C = T.INTRO_CARD  # カードの値（板は render/menu_ui.py：4 倍で描いて縮め、1:1 で貼る）


def _c(name):
    return config.CRYSTAL_UI[name]


def cinematic_part(match):
    """いつもの画面表示を消して、演出だけを見せる時間か"""
    if match.training or match.finisher is not None:
        return False
    if match.phase == INTRO:
        return match.message == ""  # 「ROUND n」が出るまで
    return match.phase == KO_PHASE


def draw(match, names, stage, cpu_level_name):
    w, h = rl.get_screen_width(), rl.get_screen_height()
    ui.begin_ui()
    t = match.phase_time
    if match.phase == INTRO:
        _letterbox(w, h, min(1.0, t / 0.3))
        if match.round == 1:
            s_sweep, s_rival, s_player = config.INTRO_SHOTS
            if t < s_sweep:
                _stage_card(stage, w, h, t / s_sweep)
            elif t < s_rival:
                _name_card(names[1], "CPU", cpu_level_name, w, h, (t - s_sweep) / (s_rival - s_sweep), True)
            elif t < s_player:
                _name_card(names[0], "YOU", "", w, h, (t - s_rival) / (s_player - s_rival), False)
    elif match.phase == KO_PHASE:
        _letterbox(w, h, min(1.0, t / 0.2))
        msg = match.message
        if msg:
            big = t < config.KO_VICTORY_AT
            pop = 1.0 + 0.4 * max(0.0, 1.0 - t / 0.15) if big else 1.0
            if big:
                ui.bevel_text(msg, w / 2, h / 2 - 150, 120 * pop, _c("yellow"), shade=_c("pink"))
            else:
                ui.bevel_text(msg, w / 2, h - 64 - 120, 70, _c("text"), shade=_c("mint"))
    ui.end_ui()


def _letterbox(w, h, k):
    bar = int(64 * k)
    rl.draw_rectangle(0, 0, w, bar, rl.Color(0, 0, 0, 255))
    rl.draw_rectangle(0, h - bar, w, bar, rl.Color(0, 0, 0, 255))


def _slide(k):
    """出てくるとき・出ていくときの動き（0〜1。1 で止まっている）"""
    k_in = min(1.0, k / 0.18)
    k_out = min(1.0, (1.0 - k) / 0.12)
    return min(1 - (1 - k_in) ** 3, 1 - (1 - max(0.0, k_out)) ** 3)


def _stage_card(stage, w, h, k):
    """ステージの名前（真ん中下）"""
    move = _slide(k)
    c = C["stage"]
    name = STAGE_NAMES.get(stage, stage.upper())
    cw, ch = c["size"]
    x = round(w / 2 - cw / 2 + (1 - move) * 700)
    y = h - 64 - 140
    mu.panel(x, y, cw, ch, c["accent"], gems=c["gems"])
    mu.text(STAGE_LABEL, x + 44, y + 12, C["font_label"], C["label"], key=JP, outline=False)
    mu.text(name, x + cw / 2 + 14, y + 30, C["font_stage"], "#FFFFFF", key=JP, align="center")


def _name_card(name, tag, sub, w, h, k, right):
    """キャラクターの名前のカード（相手は右から、自分は左から滑り込む）。自分はピンク、相手は水色"""
    move = _slide(k)
    c = C["cpu" if right else "player"]
    cw, ch = c["size"]
    y = h - 64 - 160
    x = round(w - 60 - cw + (1 - move) * 700) if right else round(50 - (1 - move) * 700)
    mu.panel(x, y, cw, ch, c["accent"], gems=c["gems"])
    tw = round(ui.measure(tag, C["font_tag"], IT) + 30)
    mu.chip(x + 40, y + 16, tw, 28, c["tag"])
    top, cap = T.FONT_METRICS[IT]
    mu.text(tag, x + 40 + tw / 2, y + 16 + 14 - C["font_tag"] * (top + cap / 2), C["font_tag"], C["tag_text"],
            align="center", outline=False)
    if sub:
        mu.text(sub, x + 52 + tw + 8, y + 16 + 14 - C["font_tag"] * (top + cap / 2), C["font_tag"], C["sub"])
    size = C["font_name"] if ui.measure(name, C["font_name"], IT) < cw - 100 else C["font_name_small"]
    mu.text(name, x + 46, y + 44, size, "#FFFFFF")
