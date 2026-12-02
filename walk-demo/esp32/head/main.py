# 頭のセンサー用 ESP32 で起動時に自動実行：9DoF Sensor Stick（ADXL345 + ITG-3200 + HMC5883L）の値を UDP で送る
# 送る内容: "ミリ秒,ax,ay,az,gx,gy,gz,温度,mx,my,mz"（加速度 g・角速度 dps・地磁気 ガウス）
# 先頭の8つは手のセンサー（MPU6050）と同じ並びなので、Pi 側は同じ受け取り方で読める。地磁気は加速度と同じ軸にそろえて送る
from machine import I2C, Pin
import network
import socket
import struct
import time

from wifi_config import SSID, PASSWORD, UDP_PORT

SDA, SCL = 21, 22
ACC, GYRO, MAG = 0x53, 0x68, 0x1E
INTERVAL_MS = 10  # 100Hz
ACC_LSB = 256  # ADXL345 フル分解能
GYRO_LSB = 14.375  # ITG-3200
MAG_LSB = 1090  # HMC5883L ±1.3 ガウス
# 地磁気のずれ（基板の磁気。センサーをいろいろな向きに回したデータから求めた。HMC5883L の軸のまま）
MAG_OFFSET = (0.071, -0.0902, 0.0072)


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
bcast = ".".join(str(int(a) | (255 - int(m))) for a, m in zip(ip.split("."), mask.split(".")))

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=400000)
i2c.writeto_mem(ACC, 0x2C, b"\x0a")  # 100Hz
i2c.writeto_mem(ACC, 0x31, b"\x0b")  # ±16g・フル分解能
i2c.writeto_mem(ACC, 0x2D, b"\x08")  # 測定開始
i2c.writeto_mem(GYRO, 0x3E, b"\x01")  # ジャイロの X 軸を時計に使う
i2c.writeto_mem(GYRO, 0x16, b"\x1b")  # ±2000dps・ローパス 42Hz
i2c.writeto_mem(GYRO, 0x15, b"\x09")  # 100Hz
i2c.writeto_mem(MAG, 0x00, b"\x18")  # 75Hz
i2c.writeto_mem(MAG, 0x01, b"\x20")  # ±1.3 ガウス
i2c.writeto_mem(MAG, 0x02, b"\x00")  # 連続測定
time.sleep_ms(100)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
sock.bind(("0.0.0.0", UDP_PORT))
sock.setblocking(False)
# 最初はブロードキャストで送り、受け手から何か届いたらその相手に直接送る（Wi-Fi のブロードキャストは取りこぼしが多い）
dest = (bcast, UDP_PORT)
print("送信先:", dest)

next_ms = time.ticks_ms()
while True:
    if not wlan.isconnected():
        wlan = connect_wifi()
    try:
        _, addr = sock.recvfrom(64)
        if addr[0] != dest[0]:
            dest = (addr[0], UDP_PORT)
            print("送信先:", dest)
    except OSError:
        pass
    ax, ay, az = struct.unpack("<3h", i2c.readfrom_mem(ACC, 0x32, 6))
    t, gx, gy, gz = struct.unpack(">4h", i2c.readfrom_mem(GYRO, 0x1B, 8))
    mx, mz, my = struct.unpack(">3h", i2c.readfrom_mem(MAG, 0x03, 6))  # 並びは X, Z, Y
    mx, my, mz = mx / MAG_LSB - MAG_OFFSET[0], my / MAG_LSB - MAG_OFFSET[1], mz / MAG_LSB - MAG_OFFSET[2]
    msg = "%d,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f,%.1f,%.4f,%.4f,%.4f" % (
        time.ticks_ms(),
        ax / ACC_LSB, ay / ACC_LSB, az / ACC_LSB,
        gx / GYRO_LSB, gy / GYRO_LSB, gz / GYRO_LSB,
        35 + (t + 13200) / 280,
        my, -mx, mz)  # 地磁気の軸を加速度・角速度の軸にそろえる（Z まわりに 90 度）
    try:
        sock.sendto(msg.encode(), dest)
    except OSError as e:
        print("送信失敗:", e)
    next_ms = time.ticks_add(next_ms, INTERVAL_MS)
    wait = time.ticks_diff(next_ms, time.ticks_ms())
    if wait > 0:
        time.sleep_ms(wait)
    else:
        next_ms = time.ticks_ms()
