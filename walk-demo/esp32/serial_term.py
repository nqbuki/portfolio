#!/usr/bin/env python3
"""ESP32 とシリアルで送受信する簡易ターミナル。

使い方:
    python3 serial_term.py                  # /dev/ttyUSB0, 115200bps
    python3 serial_term.py --reset          # 接続時に ESP32 をリセット
    python3 serial_term.py -p /dev/ttyUSB1 -b 9600

入力した行は改行付きで ESP32 に送信される。Ctrl+C で終了。
"""
import argparse
import sys
import threading
import time

import serial


def reader(ser):
    while ser.is_open:
        try:
            data = ser.read(ser.in_waiting or 1)
        except serial.SerialException:
            break
        if data:
            sys.stdout.write(data.decode(errors="replace"))
            sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-p", "--port", default="/dev/ttyUSB0")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("--reset", action="store_true", help="接続時に EN ピンでリセット")
    args = ap.parse_args()

    ser = serial.Serial(args.port, args.baud, timeout=0.1)
    # DTR/RTS が IO0/EN に繋がっているので、両方 Low にしておかないとブートモードに入ることがある
    ser.dtr = False
    ser.rts = False
    if args.reset:
        ser.rts = True
        time.sleep(0.1)
        ser.rts = False

    print(f"--- {args.port} @ {args.baud}bps (Ctrl+C で終了) ---")
    threading.Thread(target=reader, args=(ser,), daemon=True).start()
    try:
        for line in sys.stdin:
            ser.write(line.encode())
    except KeyboardInterrupt:
        pass
    finally:
        ser.close()


if __name__ == "__main__":
    main()
