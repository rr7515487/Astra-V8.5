# -*- coding: utf-8 -*-
"""
测谎提醒（独立小程式）
====================
不用挂机脚本，只要测谎提醒的人用。两种用法：
  1. 在玩游戏的那台电脑上执行，盯游戏视窗（标题填『冒险岛』之类）。
  2. 用 UU 远程 / 向日葵看别人电脑时，在你这台执行，盯远端视窗（标题填『UU』之类）。
一出现『谎言探测仪』就响警报、跳出置顶提醒、工作列闪烁。

只看画面、只提醒，不按任何键、不碰对方电脑。
模板用同资料夹的『测谎*.png』（跟视觉系同一套）；认不到可以自己截图存成『测谎xxx.png』放进来。
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
import ctypes
import glob
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import cv2
import numpy as np

APP_NAME = f"测谎提醒 {ASTRA_VERSION}"


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


APP_DIR = app_dir()
CFG = _layout.locate(os.path.join(APP_DIR, "测谎提醒设定.json"))
LOG_DIR = _layout.locate(os.path.join(APP_DIR, "日志", "测谎提醒"))


def imread(fn, flag=cv2.IMREAD_GRAYSCALE):
    try:
        return cv2.imdecode(np.fromfile(fn, np.uint8), flag)
    except Exception:
        return None


# ---------------- Windows：列视窗、抓视窗位置、截图 ----------------
user32 = ctypes.windll.user32 if sys.platform == "win32" else None


def list_windows():
    out = []
    if user32 is None:
        return out
    buf = ctypes.create_unicode_buffer(512)

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            user32.GetWindowTextW(hwnd, buf, 512)
            t = buf.value.strip()
            if t:
                out.append((hwnd, t))
        return True
    user32.EnumWindows(cb, 0)
    return out


def find_window(keyword):
    for h, t in list_windows():
        if keyword and keyword.lower() in t.lower():
            return h, t
    return None, ""


def window_rect(hwnd):
    class R(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
    r = R()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.l, r.t, r.r, r.b


def bring_to_front(hwnd):
    """把视窗拉到最前面（缩小的先还原）。不送任何按键：用 AttachThreadInput 借前景执行绪的权限。"""
    if user32 is None or not hwnd:
        return False
    k32 = ctypes.windll.kernel32
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)                       # SW_RESTORE
        fg = user32.GetForegroundWindow()
        t_fg = user32.GetWindowThreadProcessId(fg, None)
        t_me = k32.GetCurrentThreadId()
        t_tg = user32.GetWindowThreadProcessId(hwnd, None)
        user32.AttachThreadInput(t_me, t_fg, True)
        user32.AttachThreadInput(t_me, t_tg, True)
        try:
            user32.BringWindowToTop(hwnd)
            user32.ShowWindow(hwnd, 5)                       # SW_SHOW
            ok = bool(user32.SetForegroundWindow(hwnd))
        finally:
            user32.AttachThreadInput(t_me, t_fg, False)
            user32.AttachThreadInput(t_me, t_tg, False)
        if not ok:
            # 拿不到前景（Windows 限制）：先设成最上层再取消，至少会盖在别的视窗上面
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)   # HWND_TOPMOST
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)   # HWND_NOTOPMOST
        user32.FlashWindow(hwnd, True)
        return ok
    except Exception:
        return False


def grab(bbox):
    from PIL import ImageGrab
    im = ImageGrab.grab(bbox=bbox, all_screens=True)
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


def grab_window(hwnd, rc):
    """12/02：向视窗本身要画面（PrintWindow＋PW_RENDERFULLCONTENT），被别的视窗盖住也拍得到。
    拍到全黑（有些程式不支援）就退回萤幕撷取（这时被盖住的地方会拍到盖住的东西）。回传 (画面, 方式)。"""
    try:
        gdi32 = ctypes.windll.gdi32
        vp = ctypes.c_void_p
        user32.GetWindowDC.restype = vp
        user32.GetWindowDC.argtypes = [vp]
        user32.ReleaseDC.argtypes = [vp, vp]
        user32.PrintWindow.argtypes = [vp, vp, ctypes.c_uint]
        gdi32.CreateCompatibleDC.restype = vp
        gdi32.CreateCompatibleDC.argtypes = [vp]
        gdi32.CreateCompatibleBitmap.restype = vp
        gdi32.CreateCompatibleBitmap.argtypes = [vp, ctypes.c_int, ctypes.c_int]
        gdi32.SelectObject.restype = vp
        gdi32.SelectObject.argtypes = [vp, vp]
        gdi32.DeleteObject.argtypes = [vp]
        gdi32.DeleteDC.argtypes = [vp]
        gdi32.GetDIBits.argtypes = [vp, vp, ctypes.c_uint, ctypes.c_uint, vp, vp, ctypes.c_uint]
        w, h = rc[2] - rc[0], rc[3] - rc[1]
        hdc_w = user32.GetWindowDC(hwnd)
        hdc = gdi32.CreateCompatibleDC(hdc_w)
        bmp = gdi32.CreateCompatibleBitmap(hdc_w, w, h)
        old = gdi32.SelectObject(hdc, bmp)
        ok = user32.PrintWindow(hwnd, hdc, 2)                 # 2 = PW_RENDERFULLCONTENT（硬体加速的画面也拍得到）

        class BMI(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16),
                        ("bits", ctypes.c_uint16), ("comp", ctypes.c_uint32), ("isize", ctypes.c_uint32),
                        ("xp", ctypes.c_int32), ("yp", ctypes.c_int32), ("used", ctypes.c_uint32), ("imp", ctypes.c_uint32)]
        bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(hdc, bmp, 0, h, ctypes.cast(buf, vp), ctypes.cast(ctypes.byref(bmi), vp), 0)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(hwnd, hdc_w)
        if ok:
            img = np.frombuffer(buf, np.uint8).reshape(h, w, 4)[:, :, :3].copy()
            if img.mean() > 3:                                # 不是全黑才算成功
                return img, "视窗"
    except Exception:
        pass
    return grab(rc), "萤幕"


# ---------------- 比对 ----------------
class LieWatch:
    """远端软体会把对方画面缩放显示，大小不固定：比对 0.45～1.5 倍（每级约 7%），记住上次认到的大小先试。"""
    SCALES = tuple(round(1.05 ** i, 3) for i in range(0, 7)) + tuple(round(1.05 ** -i, 3) for i in range(1, 17))  # 1.0 → 1.34、0.95 → 0.46

    def __init__(self, threshold_title=0.86, threshold_win=0.80):
        self.th_title, self.th_win = threshold_title, threshold_win
        self.tpls = []
        for fn in sorted(glob.glob(_layout.locate(os.path.join(APP_DIR, "测谎*.png")))):
            img = imread(fn)
            if img is None:
                continue
            name = os.path.splitext(os.path.basename(fn))[0]
            self.tpls.append((name, name.startswith("测谎窗口"), img))
        self.best_scale = None
        self.last = (0.0, "")

    def _score(self, g, img, sc):
        t = cv2.resize(img, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        H, W = g.shape
        if t.shape[0] < 6 or t.shape[1] < 16 or t.shape[0] > H or t.shape[1] > W:
            return -1.0, None
        _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED))
        return float(v), (loc[0], loc[1], t.shape[1], t.shape[0])

    def seen(self, frame):
        """先用一半解析度粗找（快 4 倍），像的再用原解析度确认。测谎视窗只会在画面中间：只看中间那块。
        倒数提示只有约 5 秒，一次要在 0.5 秒内看完。"""
        H0, W0 = frame.shape[:2]
        y0, x0 = int(H0 * 0.03), int(W0 * 0.12)
        g = cv2.cvtColor(frame[y0:int(H0 * 0.90), x0:int(W0 * 0.88)], cv2.COLOR_BGR2GRAY)
        half = cv2.resize(g, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        self.box = None
        # 1) 粗找：每个模板找最像的大小（认到过的大小附近先找，够像就不扫全部）
        coarse = []
        for name, big, img in self.tpls:
            th = self.th_win if big else self.th_title
            best = (-1.0, 1.0)
            order = list(self.SCALES)
            if self.best_scale:
                order.sort(key=lambda s: abs(s - self.best_scale))
            for sc in order:
                v, _ = self._score(half, img, sc * 0.5)
                if v > best[0]:
                    best = (v, sc)
                if v >= th + 0.05:
                    break
            coarse.append((name, big, img, th, best[0], best[1]))
        # 2) 像的用原解析度在那个大小附近确认
        res = {}
        best_m, last = -9.0, (0.0, "")
        coarse.sort(key=lambda c: -(c[4] - c[3]))
        for name, big, img, th, cv_, sc0 in coarse:
            v, box, scb = cv_, None, sc0
            if cv_ >= th - 0.10:
                v = -1.0
                for f in (1.0, 0.975, 1.025, 0.95, 1.05):
                    vv, bb = self._score(g, img, round(sc0 * f, 4))
                    if vv > v:
                        v, box, scb = vv, bb, round(sc0 * f, 4)
            res[name] = (v, scb, big, th)
            if v - th > best_m:
                best_m, last = v - th, (v, name)
                if box:
                    self.box = (box[0] + x0, box[1] + y0, box[2], box[3])
            if v >= th and "游戏提示" not in name:   # 够像就马上报，不用把别的模板也确认完
                self.best_scale, self.last = scb, (v, name)
                return True
        title_best = max([r[0] for n, r in res.items() if n.startswith("测谎标题")] or [0.0])
        text_hit = None
        for name, (v, sc, big, th) in sorted(res.items(), key=lambda kv: -(kv[1][0] - kv[1][3])):
            if v < th:
                continue
            if "游戏提示" in name:              # 只有一行字：要再看到标题才算（聊天框白字会误认）
                if text_hit is None:
                    text_hit = (v, name, sc)
                continue
            self.best_scale, self.last = sc, (v, name)
            return True
        if text_hit is not None:
            if title_best >= 0.72:
                self.best_scale, self.last = text_hit[2], text_hit[:2]
                return True
            self.last = (text_hit[0], text_hit[1] + "（没有标题，当成聊天框）")
            return False
        self.last = last
        return False


def alarm_wav(volume=100):
    """内建警报声（wav，在记忆体里产生）。用 wav 播放，Windows『音量合成器』才会出现这个程式、可以单独调音量。"""
    import io
    import wave
    sr = 22050
    t = np.arange(int(sr * 0.3)) / sr
    parts = [np.sin(2 * np.pi * f * t) * np.minimum(1.0, np.minimum(t, t[::-1]) * 60) for f in (1400, 950, 1400, 950)]
    sig = (np.concatenate(parts) * 32000 * max(0, min(100, volume)) / 100).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(sig.tobytes())
    return buf.getvalue()


def beep_loop(stop_evt, sound_file="", volume=100):
    import winsound
    from 界面组件.声音提示 import tone
    data = alarm_wav(volume) if sound_file == "原版警报" else tone(sound_file,volume)
    while not stop_evt.is_set():
        try:
            if sound_file and os.path.exists(_layout.locate(sound_file)):
                winsound.PlaySound(_layout.locate(sound_file), winsound.SND_FILENAME)
            else:
                winsound.PlaySound(_layout.locate(data), winsound.SND_MEMORY)
        except Exception:
            time.sleep(0.5)
        time.sleep(0.2)


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("580x480")
        root.attributes("-topmost", False)
        self.cfg = self._load_cfg()
        self.watch = LieWatch()
        self.running = False
        self.alarm_stop = threading.Event()
        self.alarm_on = False
        self.last_hit = 0.0

        f = ttk.Frame(root, padding=10)
        f.pack(fill=tk.BOTH, expand=True)
        ttk.Label(f, text="盯着一个视窗，一出现测谎就响警报。只看画面、只提醒，不按任何键。\n"
                          "在玩游戏的电脑上：标题填『冒险岛』；用 UU 远程看别人电脑：标题填『UU』（按『列出视窗』挑）。",
                  wraplength=490, foreground="#555").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="要盯的视窗标题含：").grid(row=1, column=0, sticky="w", pady=(10, 2))
        self.v_kw = tk.StringVar(value=self.cfg.get("keyword", "冒险岛"))
        self.cmb = ttk.Combobox(f, textvariable=self.v_kw, width=34)
        self.cmb.grid(row=1, column=1, sticky="ew", pady=(10, 2))
        ttk.Button(f, text="↻ 列出视窗", command=self._refresh).grid(row=1, column=2, padx=4, pady=(10, 2))
        ttk.Label(f, text="检查间隔(秒)：").grid(row=2, column=0, sticky="w")
        self.v_iv = tk.DoubleVar(value=min(0.5, float(self.cfg.get("interval", 0.5))))
        ttk.Spinbox(f, from_=0.5, to=5, increment=0.5, textvariable=self.v_iv, width=6).grid(row=2, column=1, sticky="w")
        ttk.Label(f, text="提示音(.wav，空白＝星光轻铃)：").grid(row=3, column=0, sticky="w")
        self.v_snd = tk.StringVar(value=self.cfg.get("sound", ""))
        sndf = ttk.Frame(f)
        sndf.grid(row=3, column=1, columnspan=2, sticky="ew")
        from 界面组件.声音提示 import CHOICES
        ttk.Combobox(sndf, values=CHOICES, textvariable=self.v_snd).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(sndf, text="…", width=3, command=self._pick_sound).pack(side=tk.LEFT, padx=2)
        ttk.Label(f, text="内建警报音量：").grid(row=4, column=0, sticky="w")
        self.v_vol = tk.IntVar(value=int(self.cfg.get("volume", 100)))
        vf = ttk.Frame(f)
        vf.grid(row=4, column=1, columnspan=2, sticky="ew")
        ttk.Scale(vf, from_=0, to=100, variable=self.v_vol, orient="horizontal").pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.lbl_vol = ttk.Label(vf, text="", width=5)
        self.lbl_vol.pack(side=tk.LEFT, padx=4)
        self.v_vol.trace_add("write", lambda *a: self.lbl_vol.config(text=f"{int(float(self.v_vol.get()))}%"))
        self.lbl_vol.config(text=f"{int(self.v_vol.get())}%")
        self.v_top = tk.BooleanVar(value=self.cfg.get("topmost", False))
        self.v_front = tk.BooleanVar(value=self.cfg.get("front_target", True))
        tf = ttk.Frame(f)
        tf.grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(tf, text="出现测谎时把『被盯的视窗』（游戏 / UU）拉到最前面",
                        variable=self.v_front).pack(anchor="w")
        ttk.Checkbutton(tf, text="出现测谎时把这个提醒视窗也跳到最上面", variable=self.v_top).pack(anchor="w")
        rf = ttk.Frame(f)
        rf.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(rf, text="✂ 框选范围", command=self.pick_region).pack(side=tk.LEFT)
        ttk.Button(rf, text="清除范围", command=self.clear_region).pack(side=tk.LEFT, padx=6)
        ttk.Button(rf, text="🔍 误报测试", command=self.test_now).pack(side=tk.LEFT)
        self.lbl_roi = ttk.Label(rf, text="", foreground="#555")
        self.lbl_roi.pack(side=tk.LEFT, padx=8)
        self.roi = self.cfg.get("roi")                      # (x0, y0, x1, y1) 占视窗的比例；None＝整个视窗
        self._roi_label()
        bf = ttk.Frame(f)
        bf.grid(row=8, column=0, columnspan=3, sticky="w", pady=10)
        self.btn = ttk.Button(bf, text="▶ 开始监看", command=self.toggle)
        self.btn.pack(side=tk.LEFT)
        ttk.Button(bf, text="🔕 停止警报", command=self.stop_alarm).pack(side=tk.LEFT, padx=6)
        ttk.Button(bf, text="🔊 试听", command=self.test_alarm).pack(side=tk.LEFT)
        self.lbl = ttk.Label(f, text="", foreground="#06c", wraplength=490, justify="left")
        self.lbl.grid(row=9, column=0, columnspan=3, sticky="w")
        self.big = tk.Label(f, text="", font=("Microsoft YaHei UI", 20, "bold"), fg="#fff", bg="#c00")
        f.columnconfigure(1, weight=1)
        n = len(self.watch.tpls)
        self._status(f"模板 {n} 个（同资料夹的 测谎*.png）" + ("" if n else "　⚠ 找不到模板，认不到测谎！"))
        self._refresh()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ---- 设定 ----
    def _load_cfg(self):
        import json
        try:
            with open(_layout.locate(CFG), encoding="utf-8") as fp:
                return json.load(fp)
        except Exception:
            return {}

    def _save_cfg(self):
        import json
        try:
            with open(_layout.locate(CFG), "w", encoding="utf-8") as fp:
                json.dump({"keyword": self.v_kw.get(), "interval": float(self.v_iv.get()), "sound": self.v_snd.get(),
                           "topmost": bool(self.v_top.get()), "roi": self.roi, "front_target": bool(self.v_front.get()),
                           "volume": int(float(self.v_vol.get()))}, fp, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _refresh(self):
        self.cmb["values"] = [t for _, t in list_windows()]

    def _status(self, s):
        self.lbl.config(text=s)

    def log(self, s):
        os.makedirs(_layout.locate(LOG_DIR), exist_ok=True)
        with open(os.path.join(LOG_DIR, time.strftime("测谎提醒_%Y%m%d.log")), "a", encoding="utf-8") as fp:
            fp.write(time.strftime("%H:%M:%S ") + s + "\n")

    # ---- 监看 ----
    def toggle(self):
        if self.running:
            self.running = False
            self.btn.config(text="▶ 开始监看")
            self._status("已停止监看")
            return
        if not self.watch.tpls:
            messagebox.showerror(APP_NAME, "找不到测谎模板（测谎*.png），请放在这个程式同一个资料夹。")
            return
        self._save_cfg()
        self.running = True
        self.btn.config(text="⏸ 停止监看")
        self.log(f"开始监看：视窗含『{self.v_kw.get()}』")
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        miss_win = 0
        while self.running:
            t0 = time.time()
            try:
                hwnd, title = find_window(self.v_kw.get().strip())
                if not hwnd:
                    miss_win += 1
                    self.root.after(0, self._status, f"⚠ 找不到标题含『{self.v_kw.get()}』的视窗（视窗关了、或缩到最小？）")
                    if miss_win == 10:
                        self.log("找不到远端视窗")
                else:
                    miss_win = 0
                    rc = window_rect(hwnd)
                    if rc and rc[2] - rc[0] > 50 and rc[3] - rc[1] > 50:
                        self._hwnd = hwnd
                        full, how = grab_window(hwnd, rc)
                        if how != getattr(self, "_how", None):
                            self._how = how
                            self.log("截图方式：视窗撷取（被别的视窗盖住也看得到）" if how == "视窗" else
                                     "截图方式：萤幕撷取（这个视窗不支援视窗撷取：被别的视窗盖住就看不到，请别盖住）")
                        frame = self._crop(full)
                        hit = self.watch.seen(frame)
                        sc, nm = self.watch.last
                        self._hits = (getattr(self, "_hits", 0) + 1) if hit else 0
                        if hit and (self._hits >= 2 or (nm.startswith("测谎窗口") and sc >= 0.90)):  # 连续两次才响；窗口模板很像（倒数提示）就马上响，不等第二次
                            if not self.alarm_on:
                                self._alarm(frame, nm, sc)
                            self.last_hit = time.time()
                        elif self.alarm_on and time.time() - self.last_hit > 5:
                            self.root.after(0, self._status, "测谎视窗已经不见了（警报还在响就按『停止警报』）")
                        self.root.after(0, self._status, (f"🚨 测谎中！（{nm} {sc:.2f}）" if hit else
                                                          f"监看中：{title[:40]}　{time.strftime('%H:%M:%S')}　"
                                                          f"（最像 {nm} {sc:.2f}）"))
            except Exception as e:
                self.root.after(0, self._status, f"⚠ 出错：{e!r}")
            dt = max(0.3, float(self.v_iv.get() or 1.0)) - (time.time() - t0)
            if dt > 0:
                time.sleep(dt)

    # ---- 范围 ----
    def _crop(self, frame):
        if not self.roi:
            return frame
        H, W = frame.shape[:2]
        x0, y0, x1, y1 = self.roi
        a, b = int(x0 * W), int(y0 * H)
        c, d = max(a + 20, int(x1 * W)), max(b + 20, int(y1 * H))
        return frame[b:d, a:c]

    def _roi_label(self):
        self.lbl_roi.config(text="范围：整个视窗" if not self.roi else
                            "范围：已框选（{:.0%}～{:.0%} × {:.0%}～{:.0%}）".format(self.roi[0], self.roi[2], self.roi[1], self.roi[3]))

    def clear_region(self):
        self.roi = None
        self.watch.best_scale = None
        self._roi_label()
        self._save_cfg()

    def _grab_window(self):
        hwnd, title = find_window(self.v_kw.get().strip())
        if not hwnd:
            messagebox.showwarning(APP_NAME, f"找不到标题含『{self.v_kw.get()}』的视窗。")
            return None
        rc = window_rect(hwnd)
        if not rc:
            return None
        return grab_window(hwnd, rc)[0]

    def _image_window(self, frame, title, on_select=None, box=None, note="", roi=None):
        """显示画面；滚轮缩放（以滑鼠位置为中心）、右键拖曳移动、左键拖曳框选（on_select 有给才能框）。"""
        from PIL import Image, ImageTk
        H, W = frame.shape[:2]
        base = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        fit = min(1.0, 900 / W, 560 / H)
        st = {"z": fit, "sel": None}                         # z：画面放大倍率；sel：框（原图座标）
        top = tk.Toplevel(self.root)
        top.title(title)
        top.attributes("-topmost", True)
        if note:
            ttk.Label(top, text=note, wraplength=900, justify="left").pack(anchor="w", padx=6, pady=4)
        ttk.Label(top, text="滚轮：放大 / 缩小（以滑鼠位置为中心）　右键拖曳：移动画面" +
                            ("　左键拖曳：框选" if on_select else ""), foreground="#06c").pack(anchor="w", padx=6)
        zf = ttk.Frame(top)
        zf.pack(anchor="w", padx=6, pady=2)
        lbl_z = ttk.Label(zf, text="")
        body = ttk.Frame(top)
        body.pack(fill=tk.BOTH, expand=True)
        cv = tk.Canvas(body, width=int(W * fit), height=int(H * fit), highlightthickness=0, cursor="crosshair",
                       bg="#222")
        sx = ttk.Scrollbar(body, orient="horizontal", command=cv.xview)
        sy = ttk.Scrollbar(body, orient="vertical", command=cv.yview)
        cv.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        cv.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        def render():
            z = st["z"]
            im = base.resize((max(1, int(W * z)), max(1, int(H * z))), Image.BILINEAR)
            cv._img = ImageTk.PhotoImage(im)
            cv.delete("all")
            cv.create_image(0, 0, anchor="nw", image=cv._img)
            cv.configure(scrollregion=(0, 0, int(W * z), int(H * z)))
            if roi is not None:                               # 绿框：你框选的范围（只在这里面找）
                rx0, ry0, rx1, ry1 = roi[0] * W, roi[1] * H, roi[2] * W, roi[3] * H
                cv.create_rectangle(rx0 * z, ry0 * z, rx1 * z, ry1 * z, outline="#30ff60", width=2, dash=(6, 4))
                cv.create_text(rx0 * z + 4, ry0 * z + 4, anchor="nw", text="框选范围", fill="#30ff60")
            if box is not None:                               # 红框：最像测谎的地方
                x, y, w, h = box
                cv.create_rectangle(x * z, y * z, (x + w) * z, (y + h) * z, outline="#ff3030", width=3)
                cv.create_text(x * z, max(0, y * z - 14), anchor="nw", text="最像测谎的地方", fill="#ff5050")
            if st["sel"]:
                x0, y0, x1, y1 = st["sel"]
                cv.create_rectangle(x0 * z, y0 * z, x1 * z, y1 * z, outline="#ff3030", width=2, tags="sel")
            lbl_z.config(text=f"{z * 100:.0f}%")

        def zoom(f, cx=None, cy=None):
            z0 = st["z"]
            z1 = max(0.2, min(4.0, z0 * f))
            if abs(z1 - z0) < 1e-6:
                return
            if cx is None:                                    # 没给滑鼠位置：以画面中间为准
                cx, cy = cv.winfo_width() / 2, cv.winfo_height() / 2
            ox, oy = cv.canvasx(cx) / z0, cv.canvasy(cy) / z0  # 滑鼠底下那一点（原图座标）
            st["z"] = z1
            render()
            tw, th = W * z1, H * z1
            if tw > 0 and th > 0:
                cv.xview_moveto(max(0.0, (ox * z1 - cx) / tw))
                cv.yview_moveto(max(0.0, (oy * z1 - cy) / th))

        ttk.Button(zf, text="－", width=3, command=lambda: zoom(1 / 1.25)).pack(side=tk.LEFT)
        lbl_z.pack(side=tk.LEFT, padx=6)
        ttk.Button(zf, text="＋", width=3, command=lambda: zoom(1.25)).pack(side=tk.LEFT)
        ttk.Button(zf, text="符合视窗", command=lambda: (st.update(z=fit), render())).pack(side=tk.LEFT, padx=6)
        ttk.Button(zf, text="原尺寸 100%", command=lambda: zoom(1.0 / st["z"])).pack(side=tk.LEFT)

        cv.bind("<MouseWheel>", lambda e: zoom(1.25 if e.delta > 0 else 1 / 1.25, e.x, e.y))
        cv.bind("<Enter>", lambda e: cv.focus_set())         # 滑鼠移进画面就收得到滚轮
        cv.bind("<ButtonPress-3>", lambda e: cv.scan_mark(e.x, e.y))
        cv.bind("<B3-Motion>", lambda e: cv.scan_dragto(e.x, e.y, gain=1))
        render()
        if on_select is None:
            ttk.Button(top, text="关闭", command=top.destroy).pack(pady=6)
            return

        def down(e):
            z = st["z"]
            st["p"] = (cv.canvasx(e.x) / z, cv.canvasy(e.y) / z)

        def move(e):
            if "p" in st:
                z = st["z"]
                x0, y0 = st["p"]
                x1, y1 = cv.canvasx(e.x) / z, cv.canvasy(e.y) / z
                st["sel"] = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
                cv.delete("sel")
                a, b_, c, d = st["sel"]
                cv.create_rectangle(a * z, b_ * z, c * z, d * z, outline="#ff3030", width=2, tags="sel")

        def up(e):
            st.pop("p", None)
            if st["sel"]:
                a, b_, c, d = st["sel"]
                if c - a < 30 or d - b_ < 30:                 # 太小（原图不到 30px）当成没框
                    st["sel"] = None
                    cv.delete("sel")

        def ok():
            if st["sel"]:
                a, b_, c, d = st["sel"]
                on_select((max(0.0, a / W), max(0.0, b_ / H), min(1.0, c / W), min(1.0, d / H)))
            top.destroy()
        cv.bind("<ButtonPress-1>", down)
        cv.bind("<B1-Motion>", move)
        cv.bind("<ButtonRelease-1>", up)
        if self.roi:                                         # 已经框过：先显示原本的框
            x0, y0, x1, y1 = self.roi
            st["sel"] = (x0 * W, y0 * H, x1 * W, y1 * H)
            render()
        bb = ttk.Frame(top)
        bb.pack(pady=6)
        ttk.Button(bb, text="✔ 用这个范围", command=ok).pack(side=tk.LEFT, padx=4)
        ttk.Button(bb, text="取消", command=top.destroy).pack(side=tk.LEFT, padx=4)

    def pick_region(self):
        frame = self._grab_window()
        if frame is None:
            return

        def done(roi):
            self.roi = roi
            self.watch.best_scale = None
            self._roi_label()
            self._save_cfg()
            self.log(f"框选范围：{roi}")
        self._image_window(frame, "框选范围：用滑鼠框出对方的游戏视窗", on_select=done,
                           note="用滑鼠拖一个框，框住『对方的游戏视窗』（测谎视窗会弹在游戏视窗中间）。框大一点没关系，"
                                "不要只框一小块。之后只在这个框里找，桌面上其他东西不会干扰。")

    def test_now(self):
        frame = self._grab_window()
        if frame is None:
            return
        fr = self._crop(frame)
        w = LieWatch()                                         # 用全新的（不受上次记住的大小影响）
        hit = w.seen(fr)
        v, nm = w.last
        th = w.th_win if nm.startswith("测谎窗口") else w.th_title
        box = w.box
        if box is not None and self.roi:
            H, W = frame.shape[:2]
            box = (box[0] + int(self.roi[0] * W), box[1] + int(self.roi[1] * H), box[2], box[3])
        note = (f"现在画面最像测谎的地方：{nm}，相似度 {v:.2f}（门槛 {th:.2f}）→ " +
                ("会认成测谎！如果画面上其实没有测谎，就是误报：把红框那块截图给开发，或用『框选范围』避开它。"
                 if hit else f"不会报警（差 {th - v:.2f}）。绿色虚线是你框的范围；红框是范围里最像测谎的地方（不是范围）。差越多越不会误报，"
                             "差不到 0.05 的话建议用『框选范围』只框游戏视窗。"))
        self.log(f"误报测试：{nm} {v:.2f}（门槛 {th:.2f}）{'会报警' if hit else '不会报警'}")
        self._image_window(frame, "误报测试", box=box, note=note, roi=self.roi)

    def _alarm(self, frame, name, score):
        self.alarm_on = True
        os.makedirs(_layout.locate(LOG_DIR), exist_ok=True)
        fn = os.path.join(LOG_DIR, time.strftime("测谎_%Y%m%d_%H%M%S.jpg"))
        try:
            cv2.imencode(".jpg", frame)[1].tofile(fn)
        except Exception:
            fn = ""
        self.log(f"🚨 出现测谎（{name} {score:.2f}）" + (f"　截图 {fn}" if fn else ""))
        self.alarm_stop.clear()
        threading.Thread(target=beep_loop, args=(self.alarm_stop, self.v_snd.get().strip(), int(float(self.v_vol.get()))), daemon=True).start()
        self.root.after(0, self._show_alarm)

    def _show_alarm(self):
        self.big.config(text=f"🚨 出现测谎！ {time.strftime('%H:%M:%S')}")
        self.big.grid(row=10, column=0, columnspan=3, sticky="ew", pady=8)
        if self.v_front.get() and getattr(self, "_hwnd", None):
            ok = bring_to_front(self._hwnd)
            self.log("已把被盯的视窗拉到最前面" if ok else "想把被盯的视窗拉到最前面，Windows 不让（只能盖在上面＋闪烁）")
        try:
            if self.v_top.get():
                self.root.deiconify()
                self.root.attributes("-topmost", True)
                if not self.v_front.get():
                    self.root.lift()
                self.root.after(3000, lambda: self.root.attributes("-topmost", False))
            hwnd = int(self.root.wm_frame(), 16)
            user32.FlashWindow(hwnd, True)
        except Exception:
            pass

    def _pick_sound(self):
        from tkinter import filedialog
        fn = filedialog.askopenfilename(title="选提示音（.wav）", filetypes=[("WAV 音效", "*.wav")])
        if fn:
            self.v_snd.set(fn)
            self._save_cfg()

    def stop_alarm(self):
        self.alarm_stop.set()
        self.alarm_on = False
        self.big.grid_remove()
        self.log("警报已手动停止")

    def test_alarm(self):
        ev = threading.Event()
        threading.Thread(target=beep_loop, args=(ev, self.v_snd.get().strip(), int(float(self.v_vol.get()))), daemon=True).start()
        self.root.after(2500, ev.set)

    def close(self):
        self.running = False
        self.alarm_stop.set()
        self._save_cfg()
        self.root.destroy()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)        # 高 DPI：截图座标才对
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
