#!/usr/bin/env python3
"""ESP32 から Wi-Fi(UDP) で送られてくる MPU6050 の値を受信して表示する。

使い方:
    python3 udp_receiver.py
"""
import socket

PORT = 5005

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind(("", PORT))
print(f"UDP {PORT} で待受中 (Ctrl+C で終了)")

sender = None
try:
    while True:
        data, (addr, _) = sock.recvfrom(1024)
        if addr != sender:  # 返事をして、ここへ直接送ってもらう（ブロードキャストより取りこぼしが少ない）
            sender = addr
            sock.sendto(b"hi", (addr, PORT))
        ms, ax, ay, az, gx, gy, gz, temp = data.decode().split(",")
        print(f"[{addr}] acc[g] {float(ax):6.2f} {float(ay):6.2f} {float(az):6.2f} | "
              f"gyro[dps] {float(gx):7.1f} {float(gy):7.1f} {float(gz):7.1f} | temp {temp}C")
except KeyboardInterrupt:
    pass
