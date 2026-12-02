import qrcode
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from io import BytesIO
from datetime import datetime
import os
import tkinter as tk
from tkinter import messagebox

def generate_qr():
    raw_url = url_entry.get().strip()
    if not raw_url:
        messagebox.showerror("エラー", "URL入れてや")
        return

    base_url = raw_url.rsplit("=", 1)[0]
    prefix = prefix_entry.get()
    ids = []

    # ID生成
    if id_mode.get() == "auto":
        try:
            count = int(count_entry.get())
            digits = int(digit_entry.get())
        except ValueError:
            messagebox.showerror("エラー", "数字入れてや")
            return
        ids = [f"{prefix}{i:0{digits}d}" for i in range(1, count + 1)]
    else:
        lines = manual_text.get("1.0", tk.END).strip().splitlines()
        if not lines:
            messagebox.showerror("エラー", "ID書いてや")
            return
        ids = [prefix + l if manual_prefix.get() else l for l in lines]

    try:
        cols = int(col_entry.get())
        if cols <= 0:
            raise ValueError
    except ValueError:
        messagebox.showerror("エラー", "列数は正の数字やで")
        return

    layout = layout_mode.get()
    output = output_mode.get()

    os.makedirs("qrcode", exist_ok=True)
    path = f"qrcode/{datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"

    wb = Workbook()
    ws = wb.active

    row = 1
    index = 0

    for id_text in ids:
        full_url = base_url + "=" + id_text

        if output == "qr":
            qr_img = qrcode.make(full_url)
            bio = BytesIO()
            qr_img.save(bio, format="PNG")
            bio.seek(0)
            img = Image(bio)
            img.width = img.height = 100

        # 縦並び
        if layout == "vertical":
            pair = (index % cols) * 2
            col_main = chr(ord("A") + pair)
            col_sub = chr(ord(col_main) + 1)

            ws.row_dimensions[row].height = 75
            ws.column_dimensions[col_main].width = 18
            ws.column_dimensions[col_sub].width = 30

            if output == "qr":
                ws.add_image(img, f"{col_main}{row}")
                ws[f"{col_sub}{row}"] = id_text
            else:
                ws[f"{col_main}{row}"] = full_url
                ws[f"{col_sub}{row}"] = id_text

            if index % cols == cols - 1:
                row += 1
            index += 1

        # 横並び
        else:
            col = chr(ord("A") + index)
            ws.column_dimensions[col].width = 30

            if output == "qr":
                ws.row_dimensions[1].height = 75
                ws.add_image(img, f"{col}1")
                ws[f"{col}2"] = id_text
            else:
                ws[f"{col}1"] = full_url
                ws[f"{col}2"] = id_text

            index += 1

    wb.save(path)
    messagebox.showinfo("完了", f"保存したで\n{path}")

# ===== GUI =====
root = tk.Tk()
root.title("QR一括作成")

tk.Label(root, text="URL").grid(row=0, column=0)
url_entry = tk.Entry(root, width=60)
url_entry.grid(row=0, column=1, columnspan=4)

id_mode = tk.StringVar(value="auto")
tk.Radiobutton(root, text="自動", variable=id_mode, value="auto").grid(row=1, column=0)
tk.Radiobutton(root, text="手入力", variable=id_mode, value="manual").grid(row=1, column=1)

tk.Label(root, text="個数").grid(row=2, column=0)
count_entry = tk.Entry(root, width=5)
count_entry.grid(row=2, column=1)

tk.Label(root, text="桁数").grid(row=2, column=2)
digit_entry = tk.Entry(root, width=5)
digit_entry.insert(0, "2")
digit_entry.grid(row=2, column=3)

tk.Label(root, text="接頭辞").grid(row=3, column=0)
prefix_entry = tk.Entry(root, width=20)
prefix_entry.grid(row=3, column=1, columnspan=3)

manual_prefix = tk.BooleanVar(value=False)
tk.Checkbutton(root, text="手入力でも接頭辞を付ける",
               variable=manual_prefix).grid(row=4, column=0, columnspan=4)

tk.Label(root, text="手入力ID（1行1つ）").grid(row=5, column=0, columnspan=4)
manual_text = tk.Text(root, width=60, height=5)
manual_text.grid(row=6, column=0, columnspan=4)

layout_mode = tk.StringVar(value="vertical")
tk.Radiobutton(root, text="縦並び", variable=layout_mode, value="vertical").grid(row=7, column=0)
tk.Radiobutton(root, text="横並び", variable=layout_mode, value="horizontal").grid(row=7, column=1)

tk.Label(root, text="列数").grid(row=7, column=2)
col_entry = tk.Entry(root, width=5)
col_entry.insert(0, "2")
col_entry.grid(row=7, column=3)

output_mode = tk.StringVar(value="qr")
tk.Radiobutton(root, text="QRコード", variable=output_mode, value="qr").grid(row=8, column=0)
tk.Radiobutton(root, text="URL文字列", variable=output_mode, value="url").grid(row=8, column=1)

tk.Button(root, text="生成", command=generate_qr,
          width=30).grid(row=9, column=0, columnspan=4, pady=10)

root.mainloop()
