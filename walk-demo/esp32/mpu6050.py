# ESP32 (MicroPython) 上で動かす MPU6050 読み取りプログラム
# 実行: ~/esp32-venv/bin/mpremote connect /dev/ttyUSB0 run mpu6050.py
from machine import I2C, Pin
import struct
import time

SDA, SCL = 21, 22
ADDR = 0x68  # AD0 が High なら 0x69

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=400000)
found = i2c.scan()
print("I2C scan:", [hex(a) for a in found])
if ADDR not in found:
    raise SystemExit("MPU6050 が見つからない。配線(VCC/GND/SDA/SCL)を確認")

print("WHO_AM_I =", hex(i2c.readfrom_mem(ADDR, 0x75, 1)[0]))  # 0x68 なら正常
i2c.writeto_mem(ADDR, 0x6B, b"\x00")  # PWR_MGMT_1: スリープ解除
time.sleep_ms(100)

while True:
    ax, ay, az, t, gx, gy, gz = struct.unpack(">7h", i2c.readfrom_mem(ADDR, 0x3B, 14))
    # 既定レンジ: 加速度 ±2g (16384 LSB/g), ジャイロ ±250dps (131 LSB/dps)
    print("acc[g] %6.2f %6.2f %6.2f | gyro[dps] %7.1f %7.1f %7.1f | temp %.1fC" % (
        ax / 16384, ay / 16384, az / 16384,
        gx / 131, gy / 131, gz / 131,
        t / 340 + 36.53))
    time.sleep_ms(200)
