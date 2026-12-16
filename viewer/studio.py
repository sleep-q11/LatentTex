"""LatentTex Studio, run from the repository root with python -m viewer.studio."""
import json
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from scripts.studio_job import ARMS, JOBS, NAMES, OUT, SAMPLES, inputs, report, validate
from viewer.studio_preview import Preview
from viewer.studio_channels import board, decompose

BG, PANEL, BUTTON = "#11151c", "#1b212b", "#2a3341"
WHITE, GRAY, GREEN = "#edf2fa", "#abb8ca", "#57e2bd"
FONT = "Microsoft YaHei UI"


def row(parent, **kw):
    f = tk.Frame(parent, bg=parent["bg"])
    f.pack(fill="x", **kw)
    return f


def label(parent, text, size=14, color=WHITE, bold=False, **kw):
    w = tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                 font=(FONT, -size, "bold" if bold else "normal"))
    w.pack(**kw)
    return w


def button(parent, text, cmd, accent=False, **kw):
    b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, pady=6, padx=9,
                  cursor="hand2", fg=BG if accent else WHITE, bg=GREEN if accent else BUTTON,
                  activebackground=WHITE, activeforeground=BG, font=(FONT, -14))
    b.pack(**kw)
    return b


class Studio:
    def __init__(self, root):
        self.root = root
        root.title("LatentTex Studio  ·  RTXNTC")
        root.configure(bg=BG)
        root.geometry("1280x800")
        root.minsize(1030, 665)
        self.gl = Preview()
        self.busy = self.pending = self.play = False
        self.arm = 1
        self.reset_view()
        self.mode, self.model, self.channel = 2, 1, 0
        self.photos = []
        self.entries = {}
        header = row(root, padx=18, pady=11)
        label(header, "LatentTex", 24, GREEN, True, side="left")
        label(header, " Studio", 24, WHITE, True, side="left")
        self.board_button = button(header, "通道分解", self.toggle_board, True, side="left", padx=18)
        self.board_export = button(header, "导出分解图 PNG", self.export_board, side="left")
        self.board_export.pack_forget()
        label(header, "RTXNTC  /  " + self.gl.ctx.info["GL_RENDERER"].split("/")[0],
              13, GRAY, side="right")
        self.status = label(root, "", 13, GREEN, side="bottom", fill="x", padx=18, pady=8)
        left = tk.Frame(root, bg=PANEL, padx=10, pady=10)
        left.pack(side="left", fill="y", padx=(12, 0))
        label(left, "材质库", 17, WHITE, True, anchor="w", pady=(0, 6))
        for name, rel in SAMPLES.items():
            path = OUT / rel
            if not (path / "weighted/stats.json").exists():
                continue
            with Image.open(inputs(path)[0]) as im:
                im.thumbnail((35, 35))
                photo = ImageTk.PhotoImage(im)
                self.photos.append(photo)
                b = button(left, name,
                           lambda d=path, n=name: self.select(d, n), fill="x", pady=2)
                b.configure(image=photo, compound="left", anchor="w", pady=4,
                            text="  " + name + "  " + rel.split("/")[0][-2:].upper())
                self.entries[path] = b
        self.import_button = button(left, "＋ 导入三图并压缩", self.import_maps, fill="x", pady=(10, 5))
        button(left, "打开历史结果", self.history, fill="x")
        label(left, "新任务目标码率  ·  bpp", 12, GRAY, anchor="w", pady=(12, 4))
        self.rate = ttk.Combobox(left, values=("2.5", "3.75", "5.0"), state="readonly", width=16)
        self.rate.current(1)
        self.rate.pack(fill="x")
        self.run = button(left, "开始 AI 压缩", lambda: self.start(inputs(self.folder)),
                          True, fill="x", pady=8)

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True)
        right = tk.Frame(body, bg=PANEL, padx=14, pady=10)
        right.pack(side="right", fill="y", padx=(0, 12))
        label(right, "渲染质量", 17, WHITE, True, anchor="w")
        label(right, "四视角均值   /   512²   ·   LOD 0", 12, GRAY, anchor="w", pady=3)
        self.table = tk.Canvas(right, width=249, height=111, bg=PANEL, highlightthickness=0)
        self.table.pack()
        label(right, "智能加权  /  通道权重", 15, WHITE, True, anchor="w", pady=(7, 3))
        self.bars = tk.Canvas(right, width=249, height=185, bg=PANEL, highlightthickness=0)
        self.bars.pack()
        self.info = label(right, "", 13, GRAY, fill="x", pady=5)
        button(right, "保存预览图 PNG", self.screenshot, True, fill="x", pady=4)
        exports = row(right, pady=3)
        button(exports, "导出 .ntc", self.export, side="left", expand=True, fill="x", padx=(0, 3))
        button(exports, "导出报告", self.export_report, side="left", expand=True, fill="x")
        label(right, "预览使用 SDK 解码贴图", 12, GRAY, anchor="w", pady=4)

        center = tk.Frame(body, bg=BG)
        center.pack(fill="both", expand=True, padx=12)
        self.title = label(center, "", 17, WHITE, True, anchor="w", pady=(0, 7))
        top = row(center, pady=(0, 8))
        self.groups = {}
        self.group(top, "mode", ("原图", "压缩", "分屏", "热力图", "权重对比"))
        self.group(top, "arm", NAMES, "right")
        bottom = row(center, side="bottom", pady=6)
        button(bottom, "复位", self.reset_view, side="right")
        self.spin = button(bottom, "自动旋转", self.toggle, side="right", padx=4)
        label(bottom, "光照", 13, GRAY, side="left")
        self.light = tk.Scale(bottom, from_=-2.5, to=2.5, resolution=.01, orient="horizontal",
                              showvalue=False, bg=BG, troughcolor=BUTTON, activebackground=GREEN,
                              highlightthickness=0, bd=0, command=lambda _: self.request())
        self.light.set(-.55)
        self.light.pack(side="left", fill="x", expand=True, padx=10)
        tools = row(center, side="bottom", pady=6)
        self.group(tools, "model", ("平面", "球体", "斜面", "曲面"))
        self.channels = ttk.Combobox(tools, state="readonly", width=12,
            values=("PBR 着色", "基础颜色", "法线", "ARM", "环境遮蔽", "粗糙度", "金属度"))
        self.channels.current(0)
        self.channels.pack(side="right")
        self.channels.bind("<<ComboboxSelected>>", lambda _: self.change("channel", self.channels.current()))
        self.hint = label(center, "", 12, GRAY, side="bottom", fill="x", pady=4)
        self.canvas = tk.Canvas(center, bg=PANEL, highlightthickness=0, width=1, height=1)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.request)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.sheet = tk.Label(body, bg=BG, bd=0)
        self.sheet.bind("<Configure>", self.queue_board)
        self.board_rows = self.board_timer = None
        root.bind("6", lambda _: self.toggle_board())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<F11>", lambda _: root.attributes("-fullscreen", not root.attributes("-fullscreen")))
        root.bind("<Escape>", lambda _: root.attributes("-fullscreen", False))
        for i in range(5):
            root.bind(str(i+1), lambda _, i=i: self.change("mode", i))
        if self.entries:
            first = next(iter(self.entries))
            self.select(first, next(k for k, v in SAMPLES.items() if OUT / v == first))
        else:
            self.run.configure(state="disabled")
            self.status.configure(text="没有本地样例，请导入三张贴图")

    def toggle_board(self):
        if self.board_rows is not None:
            self.sheet.place_forget()
            self.board_rows = None
            self.board_export.pack_forget()
            self.board_button.configure(text="通道分解")
            if self.resume_spin:
                self.toggle()
        elif hasattr(self, "folder"):
            self.load_board()
            self.resume_spin = self.play
            if self.play:
                self.toggle()
            self.board_button.configure(text="返回 3D")
            self.board_export.pack(side="left")
            self.sheet.place(x=0, y=0, relwidth=1, relheight=1)
            self.sheet.lift()

    def load_board(self):
        self.board_rows = decompose(self.folder, self.data["weights"])
        self.queue_board()

    def queue_board(self, event=None):
        if self.board_timer is not None:
            self.root.after_cancel(self.board_timer)
        self.board_timer = self.root.after(50, self.draw_board)

    def draw_board(self):
        self.board_timer = None
        w, h = self.sheet.winfo_width(), self.sheet.winfo_height()
        if self.board_rows is None or min(w,h) < 10:
            return
        ratio = min(2.1, max(1.2, w/h))
        image = board(self.board_rows, self.name, self.data["side"], (round(1080*ratio),1080))
        image.thumbnail((w,h), Image.Resampling.LANCZOS)
        self.sheet.photo = ImageTk.PhotoImage(image)
        self.sheet.configure(image=self.sheet.photo)

    def export_board(self):
        self.save_as(".png", lambda p: board(self.board_rows, self.name,
                     self.data["side"]).save(p), "channels")

    def group(self, parent, key, values, side="left"):
        box = tk.Frame(parent, bg=BG)
        box.pack(side=side)
        self.groups[key] = [button(box, v, lambda i=i: self.change(key, i), side="left", padx=1)
                            for i, v in enumerate(values)]
        self.highlight(key)

    def highlight(self, key):
        for i, b in enumerate(self.groups[key]):
            b.configure(bg=GREEN if getattr(self, key) == i else BUTTON,
                        fg=BG if getattr(self, key) == i else WHITE)

    def change(self, key, value):
        if self.board_rows is not None:
            self.toggle_board()
        if key == "mode" and value == 4 and self.arm != 1:
            self.change("arm", 1)
        if key == "arm":
            if not hasattr(self, "folder"):
                return
            if self.mode == 4:
                self.mode = 2
                self.highlight("mode")
            self.gl.load(self.folder, ARMS[value])
        setattr(self, key, value)
        if key in self.groups:
            self.highlight(key)
        if hasattr(self, "folder"):
            self.details()
        self.request()

    def select(self, folder, name):
        data = report(folder)
        self.gl.load(folder, ARMS[self.arm])
        self.folder, self.name, self.data = folder, name, data
        if self.board_rows is not None:
            self.load_board()
        for path, b in self.entries.items():
            b.configure(bg="#215349" if folder == path else BUTTON)
        if not self.busy:
            self.run.configure(state="normal")
            self.status.configure(text=f"已载入  ·  {folder}")
        self.details()
        self.request()

    def details(self):
        data = self.data
        stats = data["arms"][ARMS[self.arm]]
        size = stats["bytes"]
        self.title.configure(text=f"{self.name}   /   {data['side']}²    ·    {stats['rate']} bpp   ·   {stats['steps']} 步")
        q = data["quality"]
        gain = q["weighted"]["psnr"] - q["mid"]["psnr"]
        delta = q["weighted"]["flip"] - q["mid"]["flip"]
        self.hint.configure(text={
            3: "误差 ×10  ·  取 RGB 最大绝对差，黄区误差较大",
            4: f"加权相对默认   /   PSNR {gain:+.3f} dB    ·    FLIP {delta:+.5f}（越低越好）"
        }.get(self.mode, "拖动旋转或平移   ·   滚轮缩放   ·   拖动绿线对比   ·   F11 全屏"))
        self.info.configure(text=f"NTC   {size:,} B   /   {8*data['side']**2/size:.1f}×\n相对 8 通道原始 LOD0 字节")
        self.table.delete("all")
        for i, key in enumerate(("", "psnr", "ssim", "flip")):
            for j, x in enumerate((0, 150, 246)):
                v = ("指标", *NAMES)[j] if i == 0 else (("PSNR ↑", "SSIM ↑", "FLIP ↓")[i-1]
                    if j == 0 else format(data["quality"][ARMS[j-1]][key], ".3f" if i == 1 else ".5f"))
                self.table.create_text(x, 13+27*i, text=v, anchor="e" if j else "w",
                    fill=GREEN if j == self.arm+1 else WHITE, font=(FONT, -14))
        self.bars.delete("all")
        for i, (name, value) in enumerate(zip(("颜色 R","颜色 G","颜色 B","法线 X","法线 Y","AO","粗糙度","金属度"), data["weights"])):
            y = 11+i*23
            self.bars.create_text(0, y, text=name, anchor="w", fill=GRAY, font=(FONT,-13))
            self.bars.create_rectangle(63,y-3,197,y+3, fill=BUTTON, width=0)
            self.bars.create_rectangle(63,y-3,63+134*value/max(3,max(data["weights"])),y+3,
                                       fill=(GREEN if i<3 else "#82abff" if i<5 else "#e9af69"), width=0)
            self.bars.create_text(246,y,text=f"{value:.2f}",anchor="e",fill=WHITE,font=(FONT,-13))

    def reset_view(self):
        self.pan, self.zoom, self.split = (0., .04), .83, .5
        if hasattr(self, "light"):
            self.light.set(-.55)
            self.request()

    def request(self, event=None):
        if not self.pending:
            self.pending = True
            self.root.after(12, self.draw)

    def draw(self):
        self.pending = False
        if not hasattr(self, "folder"):
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if min(w,h) < 5:
            return
        self.image = self.gl.frame((w,h), model=self.model, channel=self.channel,
            viewMode=self.mode, zoom=self.zoom, pan=self.pan, split=self.split,
            lightAngle=self.light.get())
        self.photo = ImageTk.PhotoImage(self.image)
        c = self.canvas
        c.delete("all")
        c.create_image(0,0, image=self.photo, anchor="nw")
        if self.mode in (2,4):
            x = w*self.split
            c.create_oval(x-13,h/2-13,x+13,h/2+13,fill=GREEN,outline=BG)
            c.create_text(x,h/2,text="‹ ›",font=("Arial",-16,"bold"),fill=BG)
        left = {0:"原图", 2:"原图", 4:NAMES[0]}.get(self.mode,"")
        for x, anchor, text in [(14,"nw",left),
                                (w-14,"ne",NAMES[self.arm] if self.mode else "")]:
            if text:
                tag = c.create_text(x,12,text=text,anchor=anchor,font=(FONT,-14),fill=WHITE)
                l,t,r,b = c.bbox(tag)
                box = c.create_rectangle(l-6,t-3,r+6,b+3,fill=BG,outline="")
                c.tag_lower(box,tag)

    def press(self, e):
        self.last = e.x, e.y
        self.sliding = self.mode in (2,4) and abs(e.x-self.canvas.winfo_width()*self.split)<18

    def drag(self, e):
        if self.sliding:
            self.split = min(.98,max(.02,e.x/self.canvas.winfo_width()))
        else:
            scale = self.canvas.winfo_height()*self.zoom
            x,y = self.pan
            self.pan = (x-(e.x-self.last[0])/scale, y-(e.y-self.last[1])/scale)
        self.last = e.x, e.y
        self.request()

    def wheel(self, e):
        self.zoom = min(10.,max(.35,self.zoom*1.12**(e.delta/120)))
        self.request()

    def toggle(self):
        self.play = not self.play
        self.spin.configure(text="暂停旋转" if self.play else "自动旋转")
        if self.play:
            self.animate()
        else:
            self.root.after_cancel(self.timer)

    def animate(self):
        self.pan = (self.pan[0]+.0025,self.pan[1])
        self.request()
        self.timer = self.root.after(33,self.animate)

    def import_maps(self):
        if self.busy:
            return
        paths = []
        for title in ("1 / 3   颜色 RGB", "2 / 3   OpenGL 法线 (+Y)", "3 / 3   ARM (AO、粗糙度、金属度)"):
            path = filedialog.askopenfilename(title=title, filetypes=[("8-bit RGB","*.png *.jpg *.jpeg *.tga *.bmp")])
            if not path:
                return
            paths.append(Path(path))
        self.start(paths)

    def start(self, paths):
        if self.busy:
            return
        try:
            validate(paths)
            JOBS.mkdir(exist_ok=True, parents=True)
            self.out = JOBS / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            self.log = self.out.with_suffix(".log")
            with self.log.open("xb") as f:
                self.proc = subprocess.Popen([sys.executable, "-X", "utf8", "-u", "-m",
                    "scripts.studio_job", self.out, self.rate.get(), *paths],
                    stdout=f, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as exc:
            messagebox.showerror("无法开始压缩",str(exc))
            return
        self.busy = True
        self.run.configure(state="disabled", text="压缩中…")
        self.import_button.configure(state="disabled")
        self.poll()

    def poll(self):
        code = self.proc.poll()
        log = self.log.read_text(encoding="utf8",errors="replace")
        if code is None:
            lines = [s for s in log.splitlines() if s.startswith(("正在","RTXNTC"))]
            self.status.configure(text=lines[-1] if lines else "准备输入贴图…")
            self.root.after(300,self.poll)
            return
        self.busy = False
        self.run.configure(state="normal" if hasattr(self,"folder") else "disabled",text="开始 AI 压缩")
        self.import_button.configure(state="normal")
        if code:
            self.status.configure(text=f"任务失败，日志见 {self.log}")
            messagebox.showerror("压缩失败",log[-700:])
        else:
            self.arm = 1
            self.highlight("arm")
            self.select(self.out, "新结果 · "+report(self.out)["source"])
            self.status.configure(text=f"训练、解码与评分完成   /   {self.out}")

    def history(self):
        path = filedialog.askdirectory(title="选择任务目录（包含 report.json）",initialdir=JOBS.resolve())
        if path:
            try:
                d = Path(path)
                self.select(d, report(d)["source"])
            except Exception as exc:
                messagebox.showerror("请选择完整的 Studio 结果目录",str(exc))

    def save_as(self, suffix, write, tag=None):
        if not hasattr(self,"folder"):
            return
        path = filedialog.asksaveasfilename(defaultextension=suffix,
            initialfile=f"{self.folder.name}_{tag or ARMS[self.arm]}{suffix}",
            filetypes=[(suffix[1:].upper(),"*"+suffix)])
        if path:
            try:
                write(Path(path))
                if not self.busy:
                    self.status.configure(text=f"已保存   /   {path}")
            except Exception as exc:
                messagebox.showerror("保存失败",str(exc))

    def export(self):
        self.save_as(".ntc",lambda p: shutil.copyfile(self.folder/ARMS[self.arm]/"material.ntc",p))

    def export_report(self):
        self.save_as(".json",lambda p: p.write_text(json.dumps(self.data,indent=2,ensure_ascii=False),encoding="utf8"))

    def screenshot(self):
        self.save_as(".png",lambda p: self.image.save(p))

    def close(self):
        if self.busy and not messagebox.askyesno("任务运行中","退出窗口后任务会继续运行，稍后可从历史结果打开。继续退出？"):
            return
        self.root.destroy()


if __name__ == "__main__":
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    studio = Studio(root)
    root.state("zoomed")
    root.mainloop()
