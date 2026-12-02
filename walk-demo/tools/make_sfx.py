"""奥義の効果音を作る（このデモのために合成した音。素材のライセンスは無い）。

使い方（walk_demo フォルダで）:
    uv run python tools/make_sfx.py
assets/sounds/ougi_*.ogg を作る。ogg にするのに ffmpeg を使う（PATH に無ければ wav のまま置く）。
numpy などは使わず、Python の標準の機能だけで作る。
"""

import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

RATE = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sounds")
rng = random.Random(7)


def silence(sec):
    return [0.0] * int(sec * RATE)


def mix(base, other, at=0.0, gain=1.0):
    start = int(at * RATE)
    need = start + len(other)
    if len(base) < need:
        base.extend([0.0] * (need - len(base)))
    for i, v in enumerate(other):
        base[start + i] += v * gain
    return base


def sweep_sine(f0, f1, sec, decay, curve=3.0):
    """f0 から f1 へ下がる（上がる）正弦波。decay：音が小さくなる速さ"""
    n = int(sec * RATE)
    out, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        k = 1 - math.exp(-curve * t / sec)
        f = f0 + (f1 - f0) * k
        phase += 2 * math.pi * f / RATE
        out.append(math.sin(phase) * math.exp(-decay * t))
    return out


def noise(sec, decay, lowpass=1.0, highpass=0.0):
    """雑音。lowpass / highpass：0〜1（1 でそのまま）。簡単な1次のフィルター"""
    n = int(sec * RATE)
    out, lp, hp_prev, hp = [], 0.0, 0.0, 0.0
    for i in range(n):
        t = i / RATE
        x = rng.uniform(-1, 1)
        lp += (x - lp) * lowpass
        y = lp
        if highpass > 0:
            hp = highpass * (hp + y - hp_prev)
            hp_prev = y
            y = hp
        out.append(y * math.exp(-decay * t))
    return out


def partials(freqs, sec, decays, amps):
    n = int(sec * RATE)
    out = [0.0] * n
    for f, d, a in zip(freqs, decays, amps):
        w = 2 * math.pi * f / RATE
        for i in range(n):
            out[i] += math.sin(w * i) * a * math.exp(-d * i / RATE)
    return out


def envelope(sig, attack=0.005, release=0.05):
    n = len(sig)
    a, r = max(1, int(attack * RATE)), max(1, int(release * RATE))
    for i in range(min(a, n)):
        sig[i] *= i / a
    for i in range(min(r, n)):
        sig[n - 1 - i] *= i / r
    return sig


def reverb(sig, seconds=1.2, wet=0.3):
    """くし形フィルターを重ねた簡単な残響"""
    tail = sig + [0.0] * int(seconds * RATE)
    out = list(tail)
    for delay_ms, fb in ((29.7, 0.77), (37.1, 0.74), (41.1, 0.71), (43.7, 0.69)):
        d = int(delay_ms / 1000 * RATE)
        buf = [0.0] * len(tail)
        for i in range(len(tail)):
            buf[i] = tail[i] + (buf[i - d] * fb if i >= d else 0.0)
        for i in range(len(tail)):
            out[i] += buf[i] * wet / 4
    return out


def taiko(low=70.0, end=45.0, sec=0.9, decay=5.0, skin=0.35):
    """和太鼓の「ドン」：低い音が下がりながら消える ＋ 皮を打つ雑音"""
    s = sweep_sine(low, end, sec, decay)
    mix(s, sweep_sine(low * 2.1, end * 2.0, sec * 0.5, decay * 2.5), gain=0.35)
    mix(s, noise(0.06, 60.0, lowpass=0.25), gain=skin)
    return s


def normalize(sig, peak=0.9):
    m = max(1e-9, max(abs(v) for v in sig))
    return [v / m * peak for v in sig]


def write(name, sig):
    sig = normalize(envelope(sig, 0.001, 0.03))
    tmp = os.path.join(tempfile.mkdtemp(), name + ".wav")
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32767)) for v in sig))
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        dest = os.path.join(OUT, name + ".ogg")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", tmp, "-c:a", "libvorbis", "-q:a", "5", dest], check=True)
    else:
        dest = os.path.join(OUT, name + ".wav")
        shutil.copy(tmp, dest)
    print("wrote", dest)


def main():
    # 奥義の始まり：太鼓の一打 ＋ 高い音がきらきらと上がっていく
    s = taiko(65, 40, 1.4, 3.0, 0.5)
    shimmer = [0.0] * int(1.4 * RATE)
    for f in (1320, 1760, 2640, 3520):
        for i in range(len(shimmer)):
            t = i / RATE
            shimmer[i] += math.sin(2 * math.pi * f * (1 + 0.3 * t) * t + 3 * math.sin(2 * math.pi * 6 * t)) \
                * (t / 1.4) ** 2 * 0.12
    mix(s, shimmer, 0.1)
    write("ougi_start", reverb(s, 1.0, 0.35))

    # 一気に詰め寄る：風を切る音
    n = int(0.5 * RATE)
    w, lp = [], 0.0
    for i in range(n):
        t = i / n
        cut = 0.02 + 0.5 * math.sin(math.pi * t) ** 2
        lp += (rng.uniform(-1, 1) - lp) * cut
        w.append(lp * math.sin(math.pi * t) ** 1.5)
    write("ougi_whoosh", w)

    # 打撃（3種類）：低いドン ＋ 割れるような高い音
    for k, pitch in enumerate((1.0, 0.9, 1.12)):
        s = sweep_sine(110 * pitch, 42 * pitch, 0.45, 9.0)
        mix(s, noise(0.05, 70.0, lowpass=0.9, highpass=0.6), gain=0.9)
        mix(s, sweep_sine(240 * pitch, 160 * pitch, 0.12, 30.0), gain=0.5)
        write(f"ougi_hit_{k}", reverb(s, 0.5, 0.2))

    # 刀の「シャキン」：金属のような高い響き ＋ 振り抜く音
    s = noise(0.12, 25.0, lowpass=0.6, highpass=0.8)
    mix(s, partials([2093, 3371, 5187, 7911], 0.9, [5, 7, 9, 12], [0.5, 0.35, 0.25, 0.15]), 0.06)
    write("ougi_slash", reverb(s, 0.6, 0.25))

    # 合図（輪が出たとき）：拍子木の「カン」
    s = partials([1180, 1770, 2950], 0.18, [38, 45, 60], [0.7, 0.4, 0.2])
    write("ougi_prompt", s)

    # うまく押せた：澄んだ鈴の音
    s = partials([1760, 2637, 4434, 5274], 0.8, [6, 8, 11, 14], [0.6, 0.35, 0.2, 0.1])
    write("ougi_good", reverb(s, 0.5, 0.2))

    # とどめ：大きな太鼓 ＋ 長い残響
    s = taiko(55, 32, 1.8, 2.2, 0.8)
    mix(s, noise(0.5, 6.0, lowpass=0.15), gain=0.6)
    mix(s, sweep_sine(150, 60, 0.5, 6.0), gain=0.5)
    write("ougi_final", reverb(s, 1.8, 0.45))

    # 「見事」の判：太鼓を2回
    s = taiko(80, 50, 0.6, 7.0)
    mix(s, taiko(68, 42, 1.0, 4.5), 0.22)
    write("ougi_seal", reverb(s, 0.8, 0.3))

    # 失敗：下がっていく鈍い音
    n = int(0.9 * RATE)
    s, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        f = 320 * math.exp(-1.6 * t) + 70 + 6 * math.sin(2 * math.pi * 7 * t)
        phase += 2 * math.pi * f / RATE
        s.append((math.sin(phase) + 0.3 * math.sin(2 * phase)) * math.exp(-2.5 * t))
    mix(s, taiko(90, 60, 0.4, 9.0), 0.0, 0.6)
    write("ougi_fail", s)


if __name__ == "__main__":
    sys.exit(main())
