"""キーボードとマウスの入力。キーの割り当ては config.KEYS で変えられる。"""

import pyray as rl

import config
from input.base import InputSource, InputState


def _keys(names):
    return [getattr(rl, "KEY_" + name) for name in names]


def any_down(keys):
    return any(rl.is_key_down(k) for k in keys)


def any_pressed(keys):
    return any(rl.is_key_pressed(k) for k in keys)


class KeyboardInput(InputSource):
    def __init__(self, ui_button_at=None):
        """ui_button_at(x, y): 画面上のボタン（武器の番号、または "dance"。無ければ None）を返す関数。
        ボタンの上での左クリックは攻撃ではなく、そのボタンの操作になる。"""
        self.keys = {action: _keys(names) for action, names in config.KEYS.items()}
        self.ui_button_at = ui_button_at

    def poll(self):
        k = self.keys
        s = InputState()
        s.move_x = float(any_down(k["right"])) - float(any_down(k["left"]))
        s.move_z = float(any_down(k["forward"])) - float(any_down(k["back"]))
        s.run = any_down(k["run"])
        s.jump = any_pressed(k["jump"])
        s.reload = any_pressed(k["reload"])
        s.aim = any_down(k["aim"]) or (config.MOUSE_RIGHT_AIM and rl.is_mouse_button_down(rl.MOUSE_BUTTON_RIGHT))
        s.aim_pitch = float(any_down(k["aim_up"])) - float(any_down(k["aim_down"]))

        for i in range(len(config.WEAPONS)):
            name = f"weapon_{i + 1}"
            if name in k and any_pressed(k[name]):
                s.weapon_select = i
        if any_pressed(k["weapon_next"]):
            s.weapon_cycle = 1
        wheel = rl.get_mouse_wheel_move() if config.MOUSE_WHEEL_WEAPON else 0.0
        if wheel:
            s.weapon_cycle = -1 if wheel > 0 else 1

        s.dance = any_pressed(k["dance"])
        s.guard = any_down(k["guard"])
        s.special = any_pressed(k["special"])
        s.attack = any_pressed(k["attack"])
        if config.MOUSE_LEFT_ATTACK and rl.is_mouse_button_pressed(rl.MOUSE_BUTTON_LEFT):
            button = self.ui_button_at(rl.get_mouse_x(), rl.get_mouse_y()) if self.ui_button_at else None
            if button is None:
                s.attack = True
            elif button == "dance":
                s.dance = True
            elif isinstance(button, int):
                s.weapon_select = button
            # それ以外（MENU / SELECT / REMATCH）は画面側で処理する
        return s
