import pygame, sys
from PIL import Image, ImageDraw, ImageFont
import threading
import queue
import tkinter as tk
from tkinter import filedialog
from rpi_ws281x import PixelStrip, Color
import pyttsx3
import concurrent.futures
import time
import os
import subprocess

# ------------------------------------------------------------
#                WS2812B (NeoPixel) LED設定
# ------------------------------------------------------------
LED_COUNT = 256        # 16×16 = 256
LED_PIN = 18
LED_FREQ_HZ = 800000
LED_DMA = 10
LED_BRIGHTNESS = 20
LED_INVERT = False
LED_CHANNEL = 0

try:
    strip = PixelStrip(LED_COUNT, LED_PIN, LED_FREQ_HZ,
                       LED_DMA, LED_INVERT, LED_BRIGHTNESS, LED_CHANNEL)
    strip.begin()
    LED_READY = True
except Exception as e:
    print("LED初期化失敗：LED出力は無効になります。\n", e)
    LED_READY = False

# ------------------------------------------------------------
#        Tkinter ダイアログ（フリーズ防止）
# ------------------------------------------------------------
file_queue = queue.Queue()
dialog_mode = None

def dialog_thread(mode):
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    if mode == "open":
        path = filedialog.askopenfilename(filetypes=[("PNG files", "*.png")])
    else:
        path = filedialog.asksaveasfilename(defaultextension=".png",
                                            filetypes=[("PNG files", "*.png")])
    file_queue.put(path)
    root.destroy()

def safe_open_file():
    threading.Thread(target=dialog_thread, args=("open",), daemon=True).start()
def safe_save_file():
    threading.Thread(target=dialog_thread, args=("save",), daemon=True).start()

# ------------------------------------------------------------
#        キャンバスと文字列キュー
# ------------------------------------------------------------
W, H = 16, 16
HR = 8
canvas = [[(0,0,0) for _ in range(W)] for _ in range(H)]
text_queue = queue.Queue()
last_char_time = 0
CHAR_INTERVAL = 300  # ms

# ------------------------------------------------------------
#                  音声読み上げ
# ------------------------------------------------------------


def func1(texts):
    subprocess.run(["espeak-ng", "-v", "ja", texts])

# ------------------------------------------------------------
#               高解像度文字描画 → 16x16縮小
# ------------------------------------------------------------
def draw_char_highres(ch):
    img = Image.new("RGB", (W*HR, H*HR), (255,255,255))
    draw = ImageDraw.Draw(img)
    font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    font_size = H*HR
    font = ImageFont.truetype(font_path, font_size)
    bbox = draw.textbbox((0,0), ch, font=font)
    tw = bbox[2]-bbox[0]
    th = bbox[3]-bbox[1]
    x = (W*HR - tw)//2 - bbox[0]
    y = (H*HR - th)//2 - bbox[1]
    draw.text((x,y), ch, fill=(0,0,0), font=font)
    img_small = img.resize((W,H), Image.LANCZOS)
    return img_small

def func2(texts):
    os.makedirs("img", exist_ok=True)
    time.sleep(0.5)
    for num, ch in enumerate(texts):
        img_small = draw_char_highres(ch)
        img_small.save(f"img/jp_{num}.png")
        text_queue.put((num, ch, img_small))
        print(ch)
        time.sleep(0.1)

# ------------------------------------------------------------
#                   LED送信
# ------------------------------------------------------------
def send_to_led():
    if not LED_READY:
        return
    try:
        for y in range(H):
            for x in range(W):
                led_x = (W-1-x) if y % 2 == 0 else x
                led_index = y*W + led_x
                r,g,b = canvas[y][x]
                strip.setPixelColor(led_index, Color(r,g,b))
        strip.show()
    except Exception as e:
        print("LED送信エラー:", e)

# ------------------------------------------------------------
#                     Pygame UI
# ------------------------------------------------------------
pygame.init()
CELL = 25
GAP = 3
PANEL_W = 160
SCREEN = pygame.display.set_mode((W*(CELL+GAP)+PANEL_W, H*(CELL+GAP)+40))
pygame.display.set_caption("16×16 LED ドットエディタ（高解像度文字対応）")
font = pygame.font.SysFont("SimHei", 22)

colors = [
    (255,255,255),(255,0,0),(0,255,0),(0,0,255),
    (255,255,0),(255,0,255),(0,255,255),(0,0,0)
]
selected = colors[0]
mouse_mode = None

def draw_ui():
    SCREEN.fill((50,50,50))
    for y in range(H):
        for x in range(W):
            px = x*(CELL+GAP)+10
            py = y*(CELL+GAP)+10
            pygame.draw.rect(SCREEN, canvas[y][x], (px, py, CELL, CELL))

    base_x = W*(CELL+GAP)+20
    for i, c in enumerate(colors):
        cx = base_x + (i%2)*40
        cy = 30 + (i//2)*40
        pygame.draw.rect(SCREEN, c, (cx,cy,30,30))
        if c==selected:
            pygame.draw.rect(SCREEN, (255,255,255), (cx-3,cy-3,36,36), 2)

    btn_y_start = 30 + 4*40 + 30
    btn_text = ["upload","delete","save"]
    for i,text in enumerate(btn_text):
        by = btn_y_start + i*50
        rect = pygame.Rect(base_x, by, 120, 40)
        pygame.draw.rect(SCREEN, (80,80,120), rect, border_radius=6)
        surf = font.render(text, True, (255,255,255))
        SCREEN.blit(surf, surf.get_rect(center=rect.center))

def grid_pos(x,y):
    gx = (x-10)//(CELL+GAP)
    gy = (y-10)//(CELL+GAP)
    if 0<=gx<W and 0<=gy<H:
        return gx, gy
    return None

# ------------------------------------------------------------
#                   画像読み込み
# ------------------------------------------------------------
def load_image(path):
    img1 = Image.open(path).convert("RGB")
    img = img1.resize((16,16), Image.LANCZOS)
    p = img.load()
    for y in range(H):
        for x in range(W):
            canvas[y][x] = p[x,y]
    send_to_led()
    print("読み込み:", path)

def save_image_file(path):
    texts = input("表示・読み上げる文字列を入力: ")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        executor.submit(func1, texts)
        executor.submit(func2, texts)

# ------------------------------------------------------------
#                   メインループ
# ------------------------------------------------------------
clock = pygame.time.Clock()
while True:
    if not file_queue.empty():
        path = file_queue.get()
        if path:
            if dialog_mode=="open":
                load_image(path)
            elif dialog_mode=="save":
                save_image_file(path)
        dialog_mode = None

    current_time = pygame.time.get_ticks()
    if not text_queue.empty() and current_time - last_char_time > CHAR_INTERVAL:
        num, ch, img_small = text_queue.get()
        p = img_small.load()
        for y in range(H):
            for x in range(W):
                canvas[y][x] = p[x,y]
        send_to_led()
        last_char_time = current_time

    mx,my = pygame.mouse.get_pos()
    left,_,right = pygame.mouse.get_pressed()
    for e in pygame.event.get():
        if e.type==pygame.QUIT:
            pygame.quit()
            sys.exit()
        if e.type==pygame.MOUSEBUTTONDOWN:
            x,y = e.pos
            base_x = W*(CELL+GAP)+20
            if e.button==1:
                mouse_mode="draw"
            elif e.button==3:
                mouse_mode="erase"

            for i,c in enumerate(colors):
                cx = base_x+(i%2)*40
                cy = 30+(i//2)*40
                if cx<=x<=cx+30 and cy<=y<=cy+30:
                    selected=c

            btn_y_start = 30+4*40+30
            if base_x<=x<=base_x+120:
                if btn_y_start<=y<=btn_y_start+40:
                    dialog_mode="open"
                    safe_open_file()
                elif btn_y_start+50<=y<=btn_y_start+90:
                    canvas = [[(0,0,0) for _ in range(W)] for _ in range(H)]
                    send_to_led()
                elif btn_y_start+100<=y<=btn_y_start+140:
                    dialog_mode="save"
                    safe_save_file()

            pos = grid_pos(x,y)
            if pos:
                px,py = pos
                canvas[py][px] = selected if mouse_mode=="draw" else (0,0,0)
                send_to_led()

        if e.type==pygame.MOUSEBUTTONUP:
            mouse_mode=None

    pos = grid_pos(mx,my)
    if pos and mouse_mode:
        px,py = pos
        canvas[py][px] = selected if mouse_mode=="draw" else (0,0,0)
        send_to_led()

    draw_ui()
    pygame.display.flip()
    clock.tick(60)

