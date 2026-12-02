"""演出のカメラ。

奥義：顔に寄る → 横から → 肩越し → 斜め上から回り込む（連打の間は短く切り替える）→ 決めのポーズ
試合の始まり：ステージを大きく回って見せる → 相手のアップ → 自分のアップ → 2人を横から → いつものカメラへ
決着：倒れる相手を斜め上からスローで → 勝った方の決めの動き → 勝った方のアップ → （試合の終わりは勝った方のまわりを回る）

カメラを少し傾ける（ロール）と動きのある絵になる。当たった瞬間はカメラを揺らす。
"""

import math
import random

import pyray as rl

import config
from game.fight import END, INTRO as ROUND_INTRO, KO_PHASE
from game.finisher import BEAT, DASH, FAIL, FINAL, INTRO, OUTRO


def _lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def _smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class _Frame:
    """2人の位置から、カメラの置き場所を決めるための道具"""

    def __init__(self, a, d):
        self.A, self.D = (a.x, a.y, a.z), (d.x, d.y, d.z)
        self.fx, self.fz = math.sin(a.yaw), math.cos(a.yaw)  # a の前
        self.sx, self.sz = self.fz, -self.fx  # a の横
        self.mid = _lerp(self.A, self.D, 0.5)

    def at(self, base, f=0.0, s=0.0, up=0.0):
        return (base[0] + self.fx * f + self.sx * s, base[1] + up, base[2] + self.fz * f + self.sz * s)

    def orbit(self, center, radius, angle, up):
        c, s = math.cos(angle), math.sin(angle)
        ox, oz = self.sx * c + self.fx * s, self.sz * c + self.fz * s
        return center[0] + ox * radius, center[1] + up, center[2] + oz * radius


def _facing_frame(ch):
    """1人の前・横（その人の向きで）"""
    return math.sin(ch.yaw), math.cos(ch.yaw)


class CinematicCamera:
    def __init__(self, bounds=None):
        self.bounds = bounds
        self.last_pose = None  # 奥義の outro で戻り始める前の位置

    # ------------------------------------------------------------ 共通
    def _set(self, camera, pos, target, fovy, roll=0.0, shake=(0.0, 0.0, 0.0)):
        pos = self._clamp(pos)
        sx, sy, sz = shake
        camera.position = rl.Vector3(pos[0] + sx, pos[1] + sy, pos[2] + sz)
        camera.target = rl.Vector3(target[0] + sx * 0.5, target[1] + sy * 0.5, target[2] + sz * 0.5)
        camera.fovy = fovy
        camera.up = _rolled_up(pos, target, roll)

    def restore(self, camera):
        camera.fovy = config.CAMERA_FOVY
        camera.up = rl.Vector3(0, 1, 0)
        self.last_pose = None

    @staticmethod
    def _follow(camera):
        return ((camera.position.x, camera.position.y, camera.position.z),
                (camera.target.x, camera.target.y, camera.target.z), config.CAMERA_FOVY, 0.0)

    def _blend(self, camera, shot, follow, k):
        k = _smooth(k)
        pos, target = _lerp(shot[0], follow[0], k), _lerp(shot[1], follow[1], k)
        self._set(camera, pos, target, shot[2] + (follow[2] - shot[2]) * k, shot[3] * (1 - k))

    def _clamp(self, pos):
        x, y, z = pos
        if self.bounds is not None:  # 道場の壁の外に出ない
            x0, x1, z0, z1 = self.bounds
            x, z = min(max(x, x0), x1), min(max(z, z0), z1)
        return x, max(0.25, y), z

    # ------------------------------------------------------------ 奥義
    def apply(self, camera, fin):
        """camera（いつものカメラ。位置は追従済み）を奥義のカメラに置き換える"""
        follow = self._follow(camera)
        if fin.phase == OUTRO:
            self._blend(camera, self.last_pose or follow, follow, fin.time / config.OUGI_OUTRO_TIME)
            return
        shot = self._ougi_shot(fin)
        self.last_pose = shot
        self._set(camera, *shot, shake=self._shake(fin))

    def _ougi_shot(self, fin):
        F = _Frame(fin.attacker.ch, fin.defender.ch)
        A, D, mid, t = F.A, F.D, F.mid, fin.time
        if fin.phase == INTRO:  # 顔に寄っていく（少し傾けて）
            k = _smooth(t / config.OUGI_INTRO_TIME)
            ang = math.radians(28 - 34 * k)
            dist = 1.9 - 0.75 * k
            pos = (A[0] + (F.fx * math.cos(ang) + F.sx * math.sin(ang)) * dist, A[1] + 1.45,
                   A[2] + (F.fz * math.cos(ang) + F.sz * math.sin(ang)) * dist)
            return pos, F.at(A, up=1.38), 38.0, 6.0 - 10.0 * k
        if fin.phase == DASH:  # 横から、詰め寄るのを流し撮り
            k = t / config.OUGI_DASH_TIME
            return F.at(mid, f=-1.2 + 1.5 * k, s=3.4, up=1.5), F.at(mid, up=1.0), 58.0, -8.0
        if fin.phase == BEAT:
            drift = t * 0.35
            shot = fin.beat % 4
            if shot == 0:  # 肩越し（寄っていく）
                return F.at(A, f=-1.5 + drift * 0.4, s=0.75, up=1.7), F.at(D, up=1.15), 46.0, -6.0
            if shot == 1:  # 横から
                return F.orbit(mid, 2.4, 0.15 + drift, 1.55), F.at(mid, up=1.15), 50.0, 9.0
            if shot == 2:  # 相手の後ろから、こちらの顔
                return F.at(D, f=1.6, s=-0.6 - drift * 0.3, up=1.55), F.at(A, up=1.3), 44.0, -5.0
            return F.orbit(mid, 2.6, math.pi + 0.3 - drift, 2.1), F.at(mid, up=1.0), 52.0, 7.0
        if fin.phase == FINAL:
            if t < config.OUGI_FINAL_STRIKE:  # ため：こちらを斜め前から
                return F.at(A, f=1.1, s=0.9, up=1.2), F.at(A, up=1.25), 40.0, -8.0
            if fin.seal_at is None:  # 連打の間：短く切り替える
                cut = int((t - config.OUGI_FINAL_STRIKE) / 0.32) % 3
                k = ((t - config.OUGI_FINAL_STRIKE) % 0.32) / 0.32
                if cut == 0:
                    return F.orbit(mid, 2.3, -0.5 + 0.2 * k, 1.5), F.at(mid, up=1.15), 48.0, 10.0
                if cut == 1:
                    return F.at(D, f=1.4, s=0.7, up=1.4), F.at(A, up=1.25), 42.0, -9.0
                return F.at(A, f=-1.2, s=-0.9, up=1.9), F.at(D, up=1.1), 50.0, 5.0
            if t < fin.seal_at:  # 最後の一撃のあと：斜め上からゆっくり回り込む（スローモーション）
                k = (t - (fin.seal_at - config.OUGI_SEAL_DELAY)) / config.OUGI_SEAL_DELAY
                center = _lerp(A, D, 0.45)
                return F.orbit(center, 3.0, -0.3 + 1.0 * _smooth(k), 1.5), (center[0], center[1] + 1.0, center[2]), \
                    52.0, 12.0 * (1 - k)
            k = _smooth((t - fin.seal_at) / 1.0)  # 決めのポーズ：正面から寄る
            return F.at(A, f=2.0 - 0.45 * k, s=0.35, up=1.4), F.at(A, up=1.25), 40.0, 4.0 * (1 - k)
        if fin.phase == FAIL:  # 横から、よろけるところ
            return F.at(mid, s=3.4, up=1.7), F.at(mid, up=0.9), 52.0, -6.0
        return F.at(A, f=-3.0, up=2.0), F.at(A, up=1.2), config.CAMERA_FOVY, 0.0

    @staticmethod
    def _shake(fin):
        since = fin.total_time - fin.last_hit_time
        strong = fin.phase == FINAL and fin.seal_at is not None  # 最後の一撃のあと
        amp = (0.16 if strong else 0.05) * math.exp(-since * (5.0 if strong else 14.0))
        if fin.phase == FAIL:
            amp = max(amp, 0.05 * math.exp(-fin.time * 6.0))
        if amp < 1e-3:
            return 0.0, 0.0, 0.0
        return tuple(random.uniform(-amp, amp) for _ in range(3))

    # ------------------------------------------------------------ 試合の始まり・終わり
    def apply_match(self, camera, match):
        """試合の始まり・決着・試合の終わりのカメラ。使ったら True"""
        if match.training:
            return False
        follow = self._follow(camera)
        player, rival = match.fighters
        t = match.phase_time
        if match.phase == ROUND_INTRO:
            shot, blend = self._intro_shot(match, player.ch, rival.ch, t)
            if blend > 0.0:
                self._blend(camera, shot, follow, blend)
            else:
                self._set(camera, *shot)
            return True
        if match.phase == KO_PHASE:
            self._set(camera, *self._ko_shot(match, t))
            return True
        if match.phase == END:
            self._set(camera, *self._end_shot(match, t))
            return True
        return False

    def _intro_shot(self, match, p, r, t):
        """(撮り方, いつものカメラへ戻す割合)"""
        F = _Frame(p, r)
        T = match.intro_time
        back = 1.0  # 最後の1秒でいつものカメラへ
        blend = (t - (T - back)) / back if t > T - back else 0.0
        if match.round == 1:
            s_sweep, s_rival, s_player = config.INTRO_SHOTS
            if t < s_sweep:  # ステージを大きく回って見せる
                k = _smooth(t / s_sweep)
                return (F.orbit(F.mid, 7.0 - 1.5 * k, math.radians(150 - 110 * k), 3.6 - 1.6 * k),
                        F.at(F.mid, up=1.0), 50.0, 0.0), 0.0
            if t < s_rival:  # 相手のアップ
                return self._close_up(r, (t - s_sweep) / (s_rival - s_sweep), 7.0), 0.0
            if t < s_player:  # 自分のアップ
                return self._close_up(p, (t - s_rival) / (s_player - s_rival), -7.0), 0.0
            k = (t - s_player) / max(1e-6, T - s_player)  # 2人を横から
            return (F.at(F.mid, f=-0.6 + 0.8 * k, s=4.0, up=1.6), F.at(F.mid, up=1.15), 48.0, -4.0), blend
        k = _smooth(t / max(1e-6, T - back))  # 2ラウンド目から：回り込む
        return (F.orbit(F.mid, 4.5, math.radians(20 + 50 * k), 1.7), F.at(F.mid, up=1.1), 50.0, 5.0), blend

    @staticmethod
    def _close_up(ch, k, roll):
        """1人の顔を正面やや横から、寄りながら（少し上から見下ろす。下から見上げてスカートの中が映らないように）"""
        k = _smooth(k)
        fx, fz = _facing_frame(ch)
        sx, sz = fz, -fx
        dist = 2.2 - 0.6 * k
        side = 0.7 if roll > 0 else -0.7
        pos = (ch.x + fx * dist + sx * side, ch.y + 1.75 + 0.05 * k, ch.z + fz * dist + sz * side)
        return pos, (ch.x, ch.y + 1.3, ch.z), 38.0, roll * (1 - 0.5 * k)

    def _ko_shot(self, match, t):
        w = match.round_winner
        player, rival = match.fighters
        if w is None:  # 引き分け：2人を高い位置から
            F = _Frame(player.ch, rival.ch)
            return F.orbit(F.mid, 5.0, math.radians(60 + t * 10), 3.0), F.at(F.mid, up=0.8), 50.0, 0.0
        loser = rival if w is player else player
        F = _Frame(w.ch, loser.ch)
        slow, _ = config.KO_SLOWMO
        if t < slow and not match.time_up:  # 倒れる相手を斜め上から（スローモーション）
            k = t / slow
            return F.orbit(F.D, 2.6, math.radians(60 + 40 * k), 1.8), F.at(F.D, up=0.6), 45.0, 10.0
        if t < config.KO_VICTORY_AT:  # 勝った方の決めの動き
            k = (t - slow) / max(1e-6, config.KO_VICTORY_AT - slow)
            return F.at(F.A, f=2.6 - 0.3 * k, s=1.2, up=1.2), F.at(F.A, up=1.1), 45.0, -5.0
        k = _smooth((t - config.KO_VICTORY_AT) / 1.5)  # 勝った方のアップ（下から）
        return F.at(F.A, f=2.2 - 0.6 * k, s=0.3, up=1.75), F.at(F.A, up=1.3), 40.0, 4.0

    @staticmethod
    def _end_shot(match, t):
        w = match.match_winner
        player, rival = match.fighters
        center = w.ch if w is not None else player.ch
        ang = t * 0.35
        F = _Frame(center, rival.ch if center is player.ch else player.ch)
        return F.orbit(F.A, 2.9, math.pi / 2 + ang, 1.4), F.at(F.A, up=1.1), 45.0, 0.0


def _rolled_up(pos, target, roll_deg):
    """カメラを roll_deg 度だけ傾けた「上」の向き"""
    if abs(roll_deg) < 1e-3:
        return rl.Vector3(0, 1, 0)
    f = [target[i] - pos[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in f)) or 1.0
    f = [v / n for v in f]
    a = math.radians(roll_deg)
    c, s = math.cos(a), math.sin(a)
    v = (0.0, 1.0, 0.0)
    cross = (f[1] * v[2] - f[2] * v[1], f[2] * v[0] - f[0] * v[2], f[0] * v[1] - f[1] * v[0])
    dot = f[1]
    up = [v[i] * c + cross[i] * s + f[i] * dot * (1 - c) for i in range(3)]
    return rl.Vector3(*up)
