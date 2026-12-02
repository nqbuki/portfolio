# ESP32 (MicroPython) 上で動かす 9DoF Sensor Stick（ADXL345 + ITG-3200 + HMC5883L）の読み取り
# 実行: ~/esp32-venv/bin/mpremote connect /dev/ttyUSB0 run sensor9.py
from machine import I2C, Pin
import math
import struct
import time

SDA, SCL = 21, 22
ACC, GYRO, MAG = 0x53, 0x68, 0x1E

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=400000)
print("I2C scan:", [hex(a) for a in i2c.scan()])

# ADXL345：測定開始・±16g（フル分解能 256 LSB/g）・100Hz
i2c.writeto_mem(ACC, 0x2C, b"\x0a")
i2c.writeto_mem(ACC, 0x31, b"\x0b")
i2c.writeto_mem(ACC, 0x2D, b"\x08")
# ITG-3200：ジャイロの X 軸を時計に使う・±2000dps・ローパス 42Hz・100Hz
i2c.writeto_mem(GYRO, 0x3E, b"\x01")
i2c.writeto_mem(GYRO, 0x16, b"\x1b")
i2c.writeto_mem(GYRO, 0x15, b"\x09")
# HMC5883L：75Hz・±1.3 ガウス（1090 LSB/ガウス）・連続測定
i2c.writeto_mem(MAG, 0x00, b"\x18")
i2c.writeto_mem(MAG, 0x01, b"\x20")
i2c.writeto_mem(MAG, 0x02, b"\x00")
time.sleep_ms(100)


def read():
    ax, ay, az = struct.unpack("<3h", i2c.readfrom_mem(ACC, 0x32, 6))
    t, gx, gy, gz = struct.unpack(">4h", i2c.readfrom_mem(GYRO, 0x1B, 8))
    mx, mz, my = struct.unpack(">3h", i2c.readfrom_mem(MAG, 0x03, 6))  # 並びは X, Z, Y
    return ((ax / 256, ay / 256, az / 256), (gx / 14.375, gy / 14.375, gz / 14.375),
            (mx / 1090, my / 1090, mz / 1090), 35 + (t + 13200) / 280)


while True:
    a, g, m, temp = read()
    heading = math.degrees(math.atan2(m[1], m[0])) % 360  # 平らに置いたときの方位（目安）
    print("acc[g] %6.2f %6.2f %6.2f |a|=%.2f | gyro[dps] %7.1f %7.1f %7.1f | mag[G] %6.3f %6.3f %6.3f |m|=%.2f 方位 %3.0f | %.1fC" % (
        a[0], a[1], a[2], math.sqrt(sum(v * v for v in a)), g[0], g[1], g[2],
        m[0], m[1], m[2], math.sqrt(sum(v * v for v in m)), heading, temp))
    time.sleep_ms(200)
