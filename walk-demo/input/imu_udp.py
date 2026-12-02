"""ESP32 + MPU6050 / 9軸センサーから Wi-Fi(UDP) で届く値を受け取り、センサーの向き（四元数）を計算する。
pyray は使わない。

ESP32 が送るもの：1行 "ミリ秒,ax,ay,az,gx,gy,gz,温度[,mx,my,mz]"（加速度 g・角速度 dps・地磁気 ガウス）
  手：MPU6050（esp32/device/main.py）、頭：9DoF Sensor Stick（esp32/head/main.py。地磁気つき）
最初はブロードキャストで届くので、届いたら送り主に返事をして、直接（ユニキャストで）送ってもらう。

向きの計算は Mahony フィルタ：角速度を積分して回し、静かに動いているときは加速度（重力）の向きで傾きを直す。
地磁気が届くときは、水平の向き（方位）も地磁気で直す（時間がたっても左右の向きがずれない）。
四元数 q は「センサーの座標 → 世界の座標」（世界は Z が上。地磁気があれば X が磁北、無ければ水平の向きは校正で決める）。
"""

import math
import socket
import threading
import time
from collections import deque

from game.retarget import IDENTITY, q_axis_angle, q_between, q_conj, q_mul, q_rotate

PORT = 5005  # 右手のセンサー（esp32/device のセンサー1）
HEAD_PORT = 5006  # 頭のセンサー（esp32/head）
LEFT_HAND_PORT = 5007  # 左手のセンサー（esp32/device のセンサー2）
KP = 1.0  # 加速度で傾きを直す強さ
KP_MAG = 1.0  # 地磁気で方位を直す強さ（大きいほど早く直るが、地磁気の乱れでゆれやすい）
ACC_TRUST = 0.15  # 加速度の大きさが 1g からこれ以上ずれているとき（振っている途中）は傾きを直さない
MAX_DT = 0.1  # 届かなかった分が長すぎるときの積分の上限 [s]
STILL_GYRO_DPS = 2.0  # 静止とみなす角速度のばらつき
BIAS_SAMPLES = 50  # ジャイロのずれ（バイアス）を測るときのサンプル数（100Hz で 0.5 秒）
TIMEOUT = 1.0  # これ以上届かなければ「切れた」とする [s]


def _norm(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v) if n > 1e-9 else None


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def q_from_rows(r):
    """回転行列（行が、世界の X・Y・Z をセンサーの座標で表したもの）を四元数に"""
    (m00, m01, m02), (m10, m11, m12), (m20, m21, m22) = r
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = ((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s)
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        q = (0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        q = ((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s)
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        q = ((m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s)
    return _norm(q)


class MahonyFilter:
    def __init__(self):
        self.q = IDENTITY
        self.ready = False

    def reset_tilt(self, acc, mag=None):
        """加速度（静止しているときは真上を向く）から傾きを決める。地磁気があれば方位も（X が磁北）。
        地磁気が無ければ水平の向きは毎回同じ決め方になる"""
        up = _norm(acc)
        north = None
        if mag is not None and up is not None:
            d = sum(mag[i] * up[i] for i in range(3))
            north = _norm(tuple(mag[i] - d * up[i] for i in range(3)))  # 地磁気の水平の成分
        if north is None:
            self.q = q_between(acc, (0.0, 0.0, 1.0))
        else:
            self.q = q_from_rows((north, _cross(up, north), up))
        self.ready = True

    def update(self, acc, gyro_rad, dt, mag=None):
        if not self.ready:
            self.reset_tilt(acc, mag)
            return
        gx, gy, gz = gyro_rad
        vx, vy, vz = q_rotate(q_conj(self.q), (0.0, 0.0, 1.0))  # 今の向きで考えた「上」（センサーの座標）
        n = math.sqrt(sum(a * a for a in acc))
        if n > 1e-6 and abs(n - 1.0) < ACC_TRUST:
            ax, ay, az = (a / n for a in acc)
            gx += KP * (ay * vz - az * vy)
            gy += KP * (az * vx - ax * vz)
            gz += KP * (ax * vy - ay * vx)
        m = _norm(mag) if mag is not None else None
        if m is not None:
            # 地磁気の向きを、今の向きで考えた地磁気（北と下を向く）と比べる。直すのは方位（上の軸まわり）だけ
            hx, hy, hz = q_rotate(self.q, m)
            wx, wy, wz = q_rotate(q_conj(self.q), (math.hypot(hx, hy), 0.0, hz))
            ex, ey, ez = m[1] * wz - m[2] * wy, m[2] * wx - m[0] * wz, m[0] * wy - m[1] * wx
            k = KP_MAG * (ex * vx + ey * vy + ez * vz)
            gx += k * vx
            gy += k * vy
            gz += k * vz
        w = math.sqrt(gx * gx + gy * gy + gz * gz)
        if w > 1e-9:
            self.q = q_mul(self.q, q_axis_angle((gx / w, gy / w, gz / w), w * dt))
            n = math.sqrt(sum(c * c for c in self.q))
            self.q = tuple(c / n for c in self.q)


class ImuReceiver:
    """別のスレッドで受け取り続ける。orientation() で今の向きを返す"""

    def __init__(self, port=PORT):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("", port))
        self.sock.settimeout(0.2)
        self.port = port
        self.filter = MahonyFilter()
        # 1サンプルごとに呼ぶ関数 (加速度[g], 角速度[dps], 時刻[s], 向き)。lock を持ったまま呼ぶ
        self.on_sample = None
        self.bias = (0.0, 0.0, 0.0)  # dps
        self.recent = deque(maxlen=BIAS_SAMPLES)  # 最近の (加速度, 角速度[dps], 地磁気 or None)
        self.has_mag = False  # 地磁気が届いているか（届いていれば方位がずれない）
        self.lock = threading.Lock()
        self.sender = None
        self.last_ms = None
        self.last_time = 0.0
        self.count = 0
        self.rate = 0.0
        self._rate_t0, self._rate_n = time.monotonic(), 0
        self._auto_bias = True  # 最初に静止していたらジャイロのずれを測る
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            try:
                data, (addr, _) = self.sock.recvfrom(256)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                v = [float(x) for x in data.decode().split(",")]
            except ValueError:
                continue
            if len(v) < 7:
                continue
            if addr != self.sender:  # 返事をして、ここへ直接送ってもらう
                self.sender = addr
                self.sock.sendto(b"hi", (addr, self.port))
            self._feed(int(v[0]), tuple(v[1:4]), tuple(v[4:7]), tuple(v[8:11]) if len(v) >= 11 else None)

    def _feed(self, ms, acc, gyro, mag=None):
        with self.lock:
            dt = 0.0 if self.last_ms is None else min(max((ms - self.last_ms) / 1000.0, 0.0), MAX_DT)
            self.last_ms = ms
            self.has_mag = mag is not None
            self.recent.append((acc, gyro, mag))
            if self._auto_bias and len(self.recent) == BIAS_SAMPLES and self._measure_bias():
                self._auto_bias = False
            g = tuple(math.radians(gyro[i] - self.bias[i]) for i in range(3))
            self.filter.update(acc, g, dt, mag)
            if self.on_sample is not None:
                self.on_sample(acc, tuple(gyro[i] - self.bias[i] for i in range(3)), ms / 1000.0, self.filter.q)
            self.count += 1
            self.last_time = time.monotonic()
            self._rate_n += 1
            now = self.last_time
            if now - self._rate_t0 >= 1.0:
                self.rate = self._rate_n / (now - self._rate_t0)
                self._rate_t0, self._rate_n = now, 0

    def _measure_bias(self):
        """最近のサンプルが静止していれば、角速度の平均をジャイロのずれとする。測れたら True"""
        gyros = [g for _, g, _ in self.recent]
        mean = tuple(sum(g[i] for g in gyros) / len(gyros) for i in range(3))
        spread = max(math.sqrt(sum((g[i] - mean[i]) ** 2 for g in gyros) / len(gyros)) for i in range(3))
        if spread > STILL_GYRO_DPS:
            return False
        self.bias = mean
        return True

    def connected(self):
        return self.count > 0 and time.monotonic() - self.last_time < TIMEOUT

    def orientation(self):
        with self.lock:
            return self.filter.q

    def reset_rest(self):
        """静止している姿勢で呼ぶ：ジャイロのずれを測り直し、向きを決め直す（地磁気が無ければ傾きだけから。
        水平の向きのずれ＝ドリフトが消える）。決め直した向きを返す。静止していなければ None"""
        with self.lock:
            if len(self.recent) < BIAS_SAMPLES or not self._measure_bias():
                return None
            mean = lambda vs: tuple(sum(v[i] for v in vs) / len(vs) for i in range(3))
            mags = [m for _, _, m in self.recent if m is not None]
            self.filter.reset_tilt(mean([a for a, _, _ in self.recent]), mean(mags) if mags else None)
            return self.filter.q

    def close(self):
        self._running = False
        self.sock.close()
