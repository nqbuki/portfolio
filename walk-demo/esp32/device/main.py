# 手のセンサー用 ESP32 で起動時に自動実行: Wi-Fi 接続 → 2つのセンサーの値を UDP で送信
#   センサー1: MPU6050（AD0 なし、アドレス 0x68）→ ポート UDP_PORTS[0]
#   センサー2: MPU6500（AD0 を 3.3V、アドレス 0x69）→ ポート UDP_PORTS[1]
# 送る内容: "ミリ秒,ax,ay,az,gx,gy,gz,温度"（加速度 g・角速度 dps）
from machine import I2C, Pin
import network
import socket
import struct
import time

from wifi_config import SSID, PASSWORD, UDP_PORTS

SDA, SCL = 21, 22
SENSORS = (0x68, 0x69)
INTERVAL_MS = 10  # 100Hz
ACC_LSB = 8192  # ±4g
GYRO_LSB = 32.8  # ±1000dps（手を振ると ±250dps では振り切れる）


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Wi-Fi 接続中:", SSID)
        wlan.connect(SSID, PASSWORD)
        for _ in range(30):
            if wlan.isconnected():
                break
            time.sleep(1)
    if not wlan.isconnected():
        raise RuntimeError("Wi-Fi に接続できない")
    print("Wi-Fi 接続:", wlan.ifconfig())
    return wlan


wlan = connect_wifi()
ip, mask = wlan.ifconfig()[0:2]
# サブネットのブロードキャストアドレス (例: 172.20.10.15)
bcast = ".".join(str(int(a) | (255 - int(m))) for a, m in zip(ip.split("."), mask.split(".")))

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=400000)
found = i2c.scan()
temp_of = {}  # アドレス -> 温度の計算式（チップで違う）
for addr in SENSORS:
    if addr not in found:
        print("センサーが見つからない:", hex(addr))
        continue
    i2c.writeto_mem(addr, 0x6B, b"\x00")  # スリープ解除
    time.sleep_ms(100)
    i2c.writeto_mem(addr, 0x1A, b"\x03")  # ローパスフィルタ 44Hz
    i2c.writeto_mem(addr, 0x1B, b"\x10")  # ジャイロ ±1000dps
    i2c.writeto_mem(addr, 0x1C, b"\x08")  # 加速度 ±4g
    who = i2c.readfrom_mem(addr, 0x75, 1)[0]
    if who == 0x70:  # MPU6500
        i2c.writeto_mem(addr, 0x1D, b"\x03")  # 加速度のローパスフィルタ 44Hz
        temp_of[addr] = lambda t: t / 333.87 + 21
    else:  # MPU6050
        temp_of[addr] = lambda t: t / 340 + 36.53
    print("センサー", hex(addr), "WHO_AM_I", hex(who))

# センサーごとに1つのソケット。最初はブロードキャストで送り、受け手から何か届いたらその相手に直接送る
# （Wi-Fi のブロードキャストは取りこぼしが多い）
links = []  # [アドレス, ソケット, 送信先]
for addr, port in zip(SENSORS, UDP_PORTS):
    if addr not in temp_of:
        continue
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind(("0.0.0.0", port))
    sock.setblocking(False)
    links.append([addr, sock, (bcast, port)])
    print("送信先:", hex(addr), (bcast, port))

next_ms = time.ticks_ms()
while True:
    if not wlan.isconnected():
        wlan = connect_wifi()
    now = time.ticks_ms()
    for link in links:
        addr, sock, dest = link
        try:
            _, src = sock.recvfrom(64)
            if src[0] != dest[0]:
                link[2] = dest = (src[0], dest[1])
                print("送信先:", hex(addr), dest)
        except OSError:
            pass
        try:
            ax, ay, az, t, gx, gy, gz = struct.unpack(">7h", i2c.readfrom_mem(addr, 0x3B, 14))
        except OSError:  # 線がゆるんだときなど：このセンサーだけ飛ばす
            continue
        msg = "%d,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f,%.1f" % (
            now,
            ax / ACC_LSB, ay / ACC_LSB, az / ACC_LSB,
            gx / GYRO_LSB, gy / GYRO_LSB, gz / GYRO_LSB,
            temp_of[addr](t))
        try:
            sock.sendto(msg.encode(), dest)
        except OSError as e:
            print("送信失敗:", e)
    # 処理にかかった時間を引いて、一定の間隔で送る
    next_ms = time.ticks_add(next_ms, INTERVAL_MS)
    wait = time.ticks_diff(next_ms, time.ticks_ms())
    if wait > 0:
        time.sleep_ms(wait)
    else:
        next_ms = time.ticks_ms()
