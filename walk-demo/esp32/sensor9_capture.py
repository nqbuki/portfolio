# 軸の向きを調べるために、9DoF Sensor Stick の生の値を 100Hz でシリアルに出す（Pi 側で記録する）
# 1行： ミリ秒,ax,ay,az,gx,gy,gz,mx,my,mz（加速度 g・角速度 dps・地磁気 ガウス。各チップの軸のまま）
from machine import I2C, Pin
import struct
import time

ACC, GYRO, MAG = 0x53, 0x68, 0x1E
i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
i2c.writeto_mem(ACC, 0x2C, b"\x0a")
i2c.writeto_mem(ACC, 0x31, b"\x0b")
i2c.writeto_mem(ACC, 0x2D, b"\x08")
i2c.writeto_mem(GYRO, 0x3E, b"\x01")
i2c.writeto_mem(GYRO, 0x16, b"\x1b")
i2c.writeto_mem(GYRO, 0x15, b"\x09")
i2c.writeto_mem(MAG, 0x00, b"\x18")
i2c.writeto_mem(MAG, 0x01, b"\x20")
i2c.writeto_mem(MAG, 0x02, b"\x00")
time.sleep_ms(100)

next_ms = time.ticks_ms()
while True:
    ax, ay, az = struct.unpack("<3h", i2c.readfrom_mem(ACC, 0x32, 6))
    gx, gy, gz = struct.unpack(">3h", i2c.readfrom_mem(GYRO, 0x1D, 6))
    mx, mz, my = struct.unpack(">3h", i2c.readfrom_mem(MAG, 0x03, 6))
    print("%d,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f,%.4f,%.4f,%.4f" % (
        time.ticks_ms(), ax / 256, ay / 256, az / 256, gx / 14.375, gy / 14.375, gz / 14.375,
        mx / 1090, my / 1090, mz / 1090))
    next_ms = time.ticks_add(next_ms, 10)
    wait = time.ticks_diff(next_ms, time.ticks_ms())
    if wait > 0:
        time.sleep_ms(wait)
    else:
        next_ms = time.ticks_ms()
