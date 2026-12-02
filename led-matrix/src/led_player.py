# ================= import =================
import pygame, sys, threading, queue, time, subprocess
import cv2, numpy as np
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageFont
import RPi.GPIO as GPIO
from rpi_ws281x import PixelStrip, Color

# ================= LED =================
W = H = 16
LED_COUNT = 256
LED_PIN = 18
LED_FREQ_HZ = 800000
LED_DMA = 10
LED_BRIGHTNESS = 20
LED_INVERT = False
LED_CHANNEL = 0

strip = PixelStrip(
    LED_COUNT, LED_PIN, LED_FREQ_HZ,
    LED_DMA, LED_INVERT, LED_BRIGHTNESS, LED_CHANNEL
)
strip.begin()

canvas = [[(0,0,0) for _ in range(W)] for _ in range(H)]

def send_led():
    for y in range(H):
        for x in range(W):
            lx = (W-1-x) if y % 2 == 0 else x
            i = y * W + lx
            r,g,b = canvas[y][x]
            strip.setPixelColor(i, Color(r,g,b))
    strip.show()

def clear_led():
    for y in range(H):
        for x in range(W):
            canvas[y][x] = (0,0,0)
    send_led()

def draw_char(ch):
    img = Image.new("RGB",(W*8,H*8),(255,255,255))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", H*8
    )
    b = d.textbbox((0,0), ch, font=f)
    d.text(
        ((W*8-(b[2]-b[0]))//2-b[0],
         (H*8-(b[3]-b[1]))//2-b[1]),
        ch,(0,0,0),font=f
    )
    img = img.resize((W,H), Image.LANCZOS)
    p = img.load()
    for y in range(H):
        for x in range(W):
            canvas[y][x] = p[x,y]
    send_led()

# ================= GPIO =================
BTN_NEXT = 17
BTN_OK   = 27
GPIO.setmode(GPIO.BCM)
GPIO.setup(BTN_NEXT, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(BTN_OK,   GPIO.IN, pull_up_down=GPIO.PUD_UP)

# ================= 実行フラグ =================
running_A = False
running_B = False

# ================= プログラムA =================
def run_A():
    global running_A
    running_A = True

    file_queue = queue.Queue()
    dialog_mode = None

    def dialog_thread(mode):
        root=tk.Tk(); root.withdraw()
        if mode=="img":
            p=filedialog.askopenfilename(filetypes=[("PNG","*.png")])
        else:
            p=filedialog.askopenfilename(filetypes=[("Video","*.mp4 *.avi")])
        file_queue.put(p)
        root.destroy()

    def safe_dialog(m):
        threading.Thread(target=dialog_thread,args=(m,),daemon=True).start()

    def load_img(path):
        img=Image.open(path).convert("RGB").resize((W,H),Image.LANCZOS)
        p=img.load()
        for y in range(H):
            for x in range(W):
                canvas[y][x]=p[x,y]
        send_led()

    def play_video(path):
        cap=cv2.VideoCapture(path)
        while cap.isOpened() and running_A:
            ret,f=cap.read()
            if not ret: break
            f=cv2.cvtColor(f,cv2.COLOR_BGR2RGB)
            f=cv2.resize(f,(W,H))
            for y in range(H):
                for x in range(W):
                    canvas[y][x]=tuple(f[y,x])
            send_led()
            time.sleep(0.05)
        cap.release()

    pygame.init()
    screen=pygame.display.set_mode((300,300))
    clock=pygame.time.Clock()

    while running_A:
        if not file_queue.empty():
            p=file_queue.get()
            if p and dialog_mode=="img": load_img(p)
            if p and dialog_mode=="video":
                threading.Thread(target=play_video,args=(p,),daemon=True).start()
            dialog_mode=None

        for e in pygame.event.get():
            if e.type==pygame.QUIT:
                running_A=False
            if e.type==pygame.MOUSEBUTTONDOWN:
                dialog_mode="img"
                safe_dialog("img")

        clock.tick(30)

    pygame.quit()
    clear_led()

# ================= プログラムB =================
def run_B():
    global running_B
    running_B = True

    cap=cv2.VideoCapture(0, cv2.CAP_V4L2)
    while running_B:
        ret,f=cap.read()
        if not ret: continue
        f=cv2.cvtColor(f,cv2.COLOR_BGR2RGB)
        f=cv2.resize(f,(W,H))
        for y in range(H):
            for x in range(W):
                canvas[y][x]=tuple(f[y,x])
        send_led()
        time.sleep(0.03)

    cap.release()
    clear_led()

# ================= モード選択 =================
mode = 0
task = None
draw_char("A")

try:
    while True:
        if GPIO.input(BTN_NEXT)==GPIO.LOW:
            mode = 1 - mode
            draw_char("A" if mode==0 else "B")
            time.sleep(0.3)

        if GPIO.input(BTN_OK)==GPIO.LOW:
            running_A = False
            running_B = False
            time.sleep(0.2)
            if mode==0:
                task=threading.Thread(target=run_A,daemon=True)
            else:
                task=threading.Thread(target=run_B,daemon=True)
            task.start()
            time.sleep(0.5)

        time.sleep(0.05)

except KeyboardInterrupt:
    running_A = running_B = False
    clear_led()
    GPIO.cleanup()
    sys.exit()
