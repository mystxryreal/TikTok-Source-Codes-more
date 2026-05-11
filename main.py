
# Requires: opencv-python, pillow, numpy  (pip install opencv-python pillow numpy)


import cv2
import numpy as np
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import time
import os



CHARSETS = {
    "detailed": "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
    "blocks":   "█▓▒░ ",
    "classic":  "@#S%?*+;:,. ",
}


def brightness_to_char(value: float, charset: str) -> str:
    chars = CHARSETS.get(charset, CHARSETS["detailed"])
    index = int((1.0 - value / 255.0) * (len(chars) - 1))
    return chars[max(0, min(len(chars) - 1, index))]


def frame_to_ascii(frame_bgr, width, charset):
    h, w = frame_bgr.shape[:2]
    height = max(1, int(width * (h / w) * 0.45))
    small  = cv2.resize(frame_bgr, (width, height), interpolation=cv2.INTER_AREA)
    gray   = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    kernel = np.array([[0,-1,0],[-1,5,-1],[0,-1,0]], dtype=np.float32)
    gray   = np.clip(cv2.filter2D(gray, -1, kernel), 0, 255).astype(np.uint8)
    clahe  = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    gray   = clahe.apply(gray)

    rows = []
    for row in range(height):
        rows.append("".join(brightness_to_char(float(gray[row, col]), charset)
                            for col in range(width)))
    return "\n".join(rows), small   




BG       = "#0a0a0a"
PANEL    = "#111111"
ACCENT   = "#00ff88"
ACCENT2  = "#00ccff"
TEXT     = "#e8e8e8"
DIM      = "#555555"
FONT_MONO = ("Courier New", 7)
FONT_UI   = ("Courier New", 10)
FONT_HEAD = ("Courier New", 13, "bold")


class AsciiApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("▓ ASCII VIDEO CONVERTER ▓")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(900, 620)

        
        self.video_path  = tk.StringVar()
        self.charset_var = tk.StringVar(value="detailed")
        self.width_var   = tk.IntVar(value=100)
        self.fps_var     = tk.DoubleVar(value=0)   # 0 = source fps
        self.playing     = False
        self._thread     = None
        self._stop_evt   = threading.Event()

        self._build_ui()



    def _build_ui(self):
        
        hdr = tk.Frame(self, bg=BG)
        hdr.pack(fill="x", padx=20, pady=(18, 0))

        tk.Label(hdr, text="▓▒░ ASCII VIDEO ░▒▓", font=("Courier New", 18, "bold"),
                 bg=BG, fg=ACCENT).pack(side="left")
        tk.Label(hdr, text="mp4 → shaded ascii animation", font=FONT_UI,
                 bg=BG, fg=DIM).pack(side="left", padx=14, pady=3)

        sep = tk.Frame(self, bg=ACCENT, height=1)
        sep.pack(fill="x", padx=20, pady=(10, 0))

       
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=14)

        self._build_controls(body)
        self._build_preview(body)

    def _build_controls(self, parent):
        left = tk.Frame(parent, bg=PANEL, bd=0, highlightthickness=1,
                        highlightbackground=DIM)
        left.pack(side="left", fill="y", ipadx=14, ipady=14, padx=(0, 12))

        def section(text):
            tk.Label(left, text=text, font=("Courier New", 9, "bold"),
                     bg=PANEL, fg=ACCENT).pack(anchor="w", padx=10, pady=(14, 2))
            tk.Frame(left, bg=DIM, height=1).pack(fill="x", padx=10, pady=(0, 8))

       
        section("① INPUT FILE")
        file_row = tk.Frame(left, bg=PANEL)
        file_row.pack(fill="x", padx=10, pady=(0, 4))

        self._path_lbl = tk.Label(file_row, text="no file selected", font=FONT_UI,
                                   bg="#1a1a1a", fg=DIM, anchor="w",
                                   width=24, relief="flat", padx=6)
        self._path_lbl.pack(side="left", fill="x", expand=True, ipady=5)

        tk.Button(file_row, text="Browse", font=FONT_UI, bg="#1e1e1e",
                  fg=ACCENT, activebackground=ACCENT, activeforeground=BG,
                  relief="flat", cursor="hand2", bd=0,
                  command=self._browse).pack(side="left", padx=(6, 0), ipady=5, ipadx=8)

       
        section("② SETTINGS")

        self._slider("Width (chars)", self.width_var, 40, 200, left)
        self._slider("FPS override (0=auto)", self.fps_var, 0, 30, left, resolution=1)

        tk.Label(left, text="Character set", font=FONT_UI, bg=PANEL, fg=TEXT)\
            .pack(anchor="w", padx=10)
        for name in CHARSETS:
            rb = tk.Radiobutton(left, text=name, variable=self.charset_var, value=name,
                                font=FONT_UI, bg=PANEL, fg=TEXT,
                                selectcolor="#1a1a1a", activebackground=PANEL,
                                activeforeground=ACCENT, cursor="hand2")
            rb.pack(anchor="w", padx=22)

        
        section("③ PLAYBACK")

        self._play_btn = tk.Button(left, text="▶  PLAY", font=FONT_HEAD,
                                   bg=ACCENT, fg=BG,
                                   activebackground="#00cc70", activeforeground=BG,
                                   relief="flat", cursor="hand2", bd=0,
                                   command=self._toggle_play)
        self._play_btn.pack(fill="x", padx=10, pady=(0, 6), ipady=8)

        tk.Button(left, text="⟳  RESTART", font=FONT_UI,
                  bg="#1e1e1e", fg=TEXT,
                  activebackground="#333", activeforeground=TEXT,
                  relief="flat", cursor="hand2", bd=0,
                  command=self._restart).pack(fill="x", padx=10, pady=(0, 6), ipady=6)

        tk.Button(left, text="💾  EXPORT .TXT", font=FONT_UI,
                  bg="#1e1e1e", fg=ACCENT2,
                  activebackground="#1e3040", activeforeground=ACCENT2,
                  relief="flat", cursor="hand2", bd=0,
                  command=self._export).pack(fill="x", padx=10, ipady=6)

        
        tk.Frame(left, bg=DIM, height=1).pack(fill="x", padx=10, pady=(18, 6))
        self._status = tk.Label(left, text="ready", font=("Courier New", 8),
                                bg=PANEL, fg=DIM, anchor="w")
        self._status.pack(anchor="w", padx=10)

        self._progress = ttk.Progressbar(left, mode="determinate", maximum=100)
        self._progress.pack(fill="x", padx=10, pady=(4, 0))

        style = ttk.Style()
        style.theme_use("default")
        style.configure("TProgressbar", troughcolor="#1a1a1a",
                        background=ACCENT, thickness=4)

    def _slider(self, label, var, lo, hi, parent, resolution=1):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(row, text=label, font=FONT_UI, bg=PANEL, fg=TEXT, width=24,
                 anchor="w").pack(side="left")
        val_lbl = tk.Label(row, textvariable=var, font=FONT_UI, bg=PANEL,
                           fg=ACCENT, width=4)
        val_lbl.pack(side="right")
        tk.Scale(parent, variable=var, from_=lo, to=hi, orient="horizontal",
                 resolution=resolution, showvalue=False,
                 bg=PANEL, fg=TEXT, troughcolor="#1a1a1a",
                 highlightthickness=0, activebackground=ACCENT,
                 sliderlength=14, bd=0).pack(fill="x", padx=10, pady=(0, 6))

    def _build_preview(self, parent):
        right = tk.Frame(parent, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        tk.Label(right, text="PREVIEW", font=("Courier New", 8, "bold"),
                 bg=BG, fg=DIM).pack(anchor="w")

        self._text = tk.Text(right, font=FONT_MONO, bg="#050505", fg=ACCENT,
                             insertbackground=ACCENT, relief="flat",
                             wrap="none", state="disabled",
                             highlightthickness=1, highlightbackground=DIM,
                             spacing1=0, spacing2=0, spacing3=0)
        self._text.pack(fill="both", expand=True)

        self._info_lbl = tk.Label(right, text="", font=("Courier New", 8),
                                  bg=BG, fg=DIM, anchor="w")
        self._info_lbl.pack(anchor="w", pady=(3, 0))

 

    def _browse(self):
        path = filedialog.askopenfilename(
            title="Select video file",
            filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv *.webm"),
                       ("All files", "*.*")]
        )
        if path:
            self.video_path.set(path)
            name = os.path.basename(path)
            self._path_lbl.config(text=name[:26] + "…" if len(name) > 26 else name,
                                  fg=TEXT)
            self._set_status(f"loaded: {name}")

    def _set_status(self, msg):
        self._status.config(text=msg)

    def _set_text(self, content):
        self._text.config(state="normal")
        self._text.delete("1.0", "end")
        self._text.insert("1.0", content)
        self._text.config(state="disabled")

    def _toggle_play(self):
        if self.playing:
            self._stop()
        else:
            self._start()

    def _start(self):
        path = self.video_path.get()
        if not path or not os.path.isfile(path):
            messagebox.showerror("Error", "Please select a valid video file first.")
            return
        self._stop_evt.clear()
        self.playing = True
        self._play_btn.config(text="■  STOP", bg="#ff4455",
                              activebackground="#cc3344")
        self._thread = threading.Thread(target=self._play_loop, daemon=True)
        self._thread.start()

    def _stop(self):
        self._stop_evt.set()
        self.playing = False
        self._play_btn.config(text="▶  PLAY", bg=ACCENT,
                              activebackground="#00cc70", fg=BG)

    def _restart(self):
        self._stop()
        time.sleep(0.15)
        self._start()

    def _play_loop(self):
        cap = cv2.VideoCapture(self.video_path.get())
        if not cap.isOpened():
            self.after(0, lambda: messagebox.showerror("Error", "Cannot open video."))
            self._stop()
            return

        source_fps   = cap.get(cv2.CAP_PROP_FPS) or 24.0
        override_fps = self.fps_var.get()
        target_fps   = override_fps if override_fps > 0 else source_fps
        target_fps   = min(target_fps, 30.0)
        frame_dur    = 1.0 / target_fps

        total   = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width   = self.width_var.get()
        charset = self.charset_var.get()
        current = 0

        try:
            while not self._stop_evt.is_set():
                t0 = time.perf_counter()
                ret, frame = cap.read()
                if not ret:
                    break
                current += 1

                ascii_str, _ = frame_to_ascii(frame, width, charset)
                pct = int(100 * current / total) if total > 0 else 0
                info = f"  frame {current}/{total}  {target_fps:.1f}fps  {width}cols  [{charset}]"

               
                snap_ascii = ascii_str
                snap_info  = info
                snap_pct   = pct
                self.after(0, lambda a=snap_ascii, i=snap_info, p=snap_pct:
                           self._update_ui(a, i, p))

                elapsed = time.perf_counter() - t0
                sleep_t = frame_dur - elapsed
                if sleep_t > 0:
                    time.sleep(sleep_t)
        finally:
            cap.release()
            self.after(0, self._stop)
            self.after(0, lambda: self._set_status("playback finished"))

    def _update_ui(self, ascii_str, info, pct):
        self._set_text(ascii_str)
        self._info_lbl.config(text=info)
        self._progress["value"] = pct
        self._set_status(f"playing… {pct}%")

    def _export(self):
        path = self.video_path.get()
        if not path or not os.path.isfile(path):
            messagebox.showerror("Error", "Please select a valid video file first.")
            return

        out_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text file", "*.txt")],
            initialfile="ascii_export.txt"
        )
        if not out_path:
            return

        def run():
            cap = cv2.VideoCapture(path)
            total   = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            width   = self.width_var.get()
            charset = self.charset_var.get()
            self.after(0, lambda: self._set_status("exporting…"))

            with open(out_path, "w", encoding="utf-8") as f:
                idx = 0
                while True:
                    ret, frame = cap.read()
                    if not ret:
                        break
                    idx += 1
                    ascii_str, _ = frame_to_ascii(frame, width, charset)
                    f.write(f"=== FRAME {idx} ===\n{ascii_str}\n\n")
                    pct = int(100 * idx / total) if total > 0 else 0
                    self.after(0, lambda p=pct: self._progress.__setitem__("value", p))

            cap.release()
            self.after(0, lambda: self._set_status(f"exported {idx} frames → {os.path.basename(out_path)}"))
            self.after(0, lambda: messagebox.showinfo("Done", f"Saved {idx} frames to:\n{out_path}"))

        threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":
    app = AsciiApp()
    app.mainloop()
