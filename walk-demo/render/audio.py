"""効果音と BGM。ゲームの処理が出した出来事（events）を受け取って鳴らす。

音が出ない環境（音声デバイスが無いなど）やファイルが無いときは、何も鳴らさずにそのまま動く。
"""

import math
import os
import random

import pyray as rl

import config

# 攻撃の種類 -> 当たったときの音
HIT_SOUNDS = {
    "punch_jab": "hit_punch", "punch_cross": "hit_punch_heavy", "kick_right": "hit_punch", "kick_left": "hit_punch",
    "kick_mma": "hit_punch_heavy", "kick_crescent": "hit_punch_heavy", "kick_flying": "hit_punch_heavy",
    "sword_attack": "hit_sword", "sword_slash": "hit_sword", "sword_great": "hit_sword", "sword_leap": "hit_sword",
    "pistol": "hit_bullet", "tornado": "hit_wind",
}
# アクションを始めたときの音
ACTION_SOUNDS = {
    "punch_jab": "swing_punch", "punch_cross": "swing_punch", "kick_right": "swing_punch", "kick_left": "swing_punch",
    "kick_mma": "swing_punch", "kick_crescent": "swing_punch", "kick_flying": "swing_punch",
    "sword_attack": "swing_sword", "sword_slash": "swing_sword", "sword_great": "swing_sword",
    "sword_leap": "swing_sword",
    "pistol_reload": "reload_start", "spell_shoot": "magic_circle", "spell_enter": "magic_circle",
}


class Audio:
    def __init__(self):
        self.ok = False
        self.sounds = {}  # 名前 -> [(Sound, 音量, ばらつき), ...]（同じ音を重ねるため複製も入れる）
        self._next = {}
        self.wind = self.bgm = self.menu_bgm = None
        self.bgm_level = 0.0
        self.menu_level = 0.0  # 戦っていないときの BGM の音量（0〜1、フェードする）
        if not config.USE_SOUND:
            return
        rl.init_audio_device()
        if not rl.is_audio_device_ready():
            print("[audio] no audio device: sound disabled")
            return
        self.ok = True
        rl.set_master_volume(config.MASTER_VOLUME)
        for name, (files, volume, jitter) in config.SOUNDS.items():
            entries = []
            for f in files:
                path = os.path.join(config.SOUND_DIR, f)
                if not os.path.isfile(path):
                    print(f"[audio] missing {path}")
                    continue
                base = rl.load_sound(path)
                copies = [base] + [rl.load_sound_alias(base) for _ in range(config.SOUND_COPIES - 1)]
                entries.append((copies, volume, jitter))
            if entries:
                self.sounds[name] = entries
        self.wind = self._load_music(*config.TORNADO_SOUND)
        self.bgm = self._load_music(*config.DANCE_BGM)
        self.menu_bgm = self._load_music(*config.MENU_BGM)

    @staticmethod
    def _load_music(file, volume):
        path = os.path.join(config.SOUND_DIR, file)
        if not os.path.isfile(path):
            print(f"[audio] missing {path}")
            return None
        music = rl.load_music_stream(path)
        music.looping = True
        return music, volume

    def play(self, name, volume=1.0):
        if not self.ok or name not in self.sounds:
            return
        copies, base_volume, jitter = random.choice(self.sounds[name])
        i = self._next.get(id(copies), 0)
        self._next[id(copies)] = (i + 1) % len(copies)
        s = copies[i]
        rl.set_sound_volume(s, base_volume * volume)
        rl.set_sound_pitch(s, 1.0 + random.uniform(-jitter, jitter))
        rl.play_sound(s)

    def handle(self, events):
        """ゲームの出来事から効果音を鳴らす"""
        for ev in events:
            kind = ev[0]
            if kind == "action" and ev[1] in ACTION_SOUNDS:
                self.play(ACTION_SOUNDS[ev[1]])
            elif kind == "shot":
                self.play("pistol_shot" if ev[1] == "pistol" else "spell_cast")
            elif kind == "hit":
                self.play(HIT_SOUNDS.get(ev[1], "hit_punch"))
            elif kind == "reload_done":
                self.play("reload_end")
            elif kind == "weapon":
                self.play("sword_draw" if ev[1] == "sword" else "ui_switch")
            elif kind in ("error", "jump", "land", "step"):
                self.play({"error": "ui_error"}.get(kind, kind))
            elif kind == "dance":
                self.play("ui_toggle")
            elif kind == "down":
                self.play("dummy_down")
            elif kind == "guard":
                self.play("guard")
            elif kind in ("round_start", "match_end"):
                self.play("bell_round")
            elif kind == "ko":
                self.play("bell_ko")
                self.play("dummy_down")
            elif kind == "power":
                self.play("magic_circle")
            elif kind == "power_hit":
                self.play("hit_punch_heavy")
            elif kind == "up":
                self.play("dummy_up")
            elif kind == "flourish":
                self.play("ougi_whoosh", 0.6)
            elif kind.startswith("ougi_"):
                self._ougi(ev)

    def _ougi(self, ev):
        """奥義の音"""
        kind = ev[0]
        if kind == "ougi_hit":
            weapon, last = ev[1], ev[2]
            if last:
                self.play("ougi_final")
                return
            if weapon == "sword":
                self.play("ougi_slash", 0.8)
                self.play("ougi_hit", 0.5)
            elif weapon == "pistol":
                self.play("pistol_shot", 0.8)
                self.play("ougi_hit", 0.6)
            elif weapon == "spell":
                self.play("hit_wind", 0.8)
                self.play("ougi_hit", 0.6)
            else:
                self.play("ougi_hit")
            return
        name = {"ougi_start": "ougi_start", "ougi_dash": "ougi_whoosh", "ougi_prompt": "ougi_prompt",
                "ougi_good": "ougi_good", "ougi_final": "ougi_whoosh", "ougi_seal": "ougi_seal",
                "ougi_fail": "ougi_fail"}.get(kind)
        if name:
            self.play(name)

    def update(self, dt, listener, tornadoes, dancing, dance_time=None):
        """続けて鳴る音：竜巻の風（近いほど大きく）と、踊っている間の BGM（フェードする）
        dance_time: 踊りの今の位置 [s]。DANCE_BGM_SYNC のとき曲の位置をこれに合わせる"""
        if not self.ok:
            return
        if self.wind is not None:
            music, volume = self.wind
            nearest = min((math.hypot(p.x - listener[0], p.z - listener[1]) for p in tornadoes), default=None)
            if nearest is not None and nearest < config.TORNADO_HEAR_DISTANCE:
                if not rl.is_music_stream_playing(music):
                    rl.play_music_stream(music)
                rl.set_music_volume(music, volume * (1.0 - nearest / config.TORNADO_HEAR_DISTANCE))
                rl.update_music_stream(music)
            elif rl.is_music_stream_playing(music):
                rl.stop_music_stream(music)
        if self.bgm is not None:
            music, volume = self.bgm
            step = dt / config.BGM_FADE_TIME
            self.bgm_level = min(1.0, self.bgm_level + step) if dancing else max(0.0, self.bgm_level - step)
            if self.bgm_level > 0.0:
                if not rl.is_music_stream_playing(music):
                    rl.play_music_stream(music)  # 止まっていたら最初から
                rl.set_music_volume(music, volume * self.bgm_level)
                if config.DANCE_BGM_SYNC and dancing and dance_time is not None:
                    length = rl.get_music_time_length(music)
                    target = dance_time % length if length > 0 else 0.0
                    drift = abs(rl.get_music_time_played(music) - target)
                    drift = min(drift, length - drift)  # 曲の終わりと始まりはつながっているので、輪として比べる
                    if drift > config.DANCE_BGM_SYNC_TOLERANCE:
                        rl.seek_music_stream(music, target)
                rl.update_music_stream(music)
            elif rl.is_music_stream_playing(music):
                rl.stop_music_stream(music)

    def update_menu_bgm(self, dt, playing):
        """戦っていないとき（タイトル・キャラクター選び・試合の結果）の BGM。playing=False でフェードアウトして一時停止。
        次に鳴らすときは続きから"""
        if not self.ok or self.menu_bgm is None:
            return
        music, volume = self.menu_bgm
        step = dt / config.MENU_BGM_FADE_TIME
        self.menu_level = min(1.0, self.menu_level + step) if playing else max(0.0, self.menu_level - step)
        if self.menu_level > 0.0:
            if not rl.is_music_stream_playing(music):
                if rl.get_music_time_played(music) > 0.0:
                    rl.resume_music_stream(music)  # 止めたところから
                else:
                    rl.play_music_stream(music)
            rl.set_music_volume(music, volume * self.menu_level)
            rl.update_music_stream(music)
        elif rl.is_music_stream_playing(music):
            rl.pause_music_stream(music)

    def unload(self):
        if not self.ok:
            return
        for entries in self.sounds.values():
            for copies, _, _ in entries:
                for alias in copies[1:]:
                    rl.unload_sound_alias(alias)
                rl.unload_sound(copies[0])
        for m in (self.wind, self.bgm, self.menu_bgm):
            if m is not None:
                rl.unload_music_stream(m[0])
        rl.close_audio_device()
