# -*- coding: utf-8 -*-
"""通用小元件：可缩放画布、框选视窗、多边形编辑。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403


class ZoomView(tk.Canvas):
    """
    可缩放、可拖曳的图片画布。
      滚轮＝以游标为中心缩放　右键拖曳＝移动画面
    座标换算：to_img(画布座标) → 图片座标；to_cv(图片座标) → 画布座标
    """

    def __init__(self, parent, img, width=900, height=600, overlay=None):
        super().__init__(parent, width=width, height=height, bg="#222", highlightthickness=0, cursor="crosshair")
        self.img = img
        self.zoom, self.ox, self.oy = 1.0, 0.0, 0.0
        self.overlay = overlay                 # callable(view)：在图片上面画框、多边形
        self._pan = None
        self.bind("<MouseWheel>", self._wheel)                  # Windows
        self.bind("<Button-4>", lambda e: self._wheel(e, 1))    # Linux
        self.bind("<Button-5>", lambda e: self._wheel(e, -1))
        self.bind("<ButtonPress-3>", self._pan_start)
        self.bind("<B3-Motion>", self._pan_move)
        self.bind("<Configure>", lambda e: self.render())

    def set_image(self, img):
        self.img = img
        self.render()

    def to_img(self, cx, cy):
        return self.ox + cx / self.zoom, self.oy + cy / self.zoom

    def to_cv(self, ix, iy):
        return (ix - self.ox) * self.zoom, (iy - self.oy) * self.zoom

    def fit(self):
        h, w = self.img.shape[:2]
        cw, ch = max(50, self.winfo_width()), max(50, self.winfo_height())
        self.zoom = min(cw / w, ch / h)
        self.ox, self.oy = 0.0, 0.0
        self.render()

    def center_on(self, ix, iy, zoom):
        cw, ch = max(50, self.winfo_width()), max(50, self.winfo_height())
        self.zoom = zoom
        self.ox, self.oy = ix - cw / 2 / zoom, iy - ch / 2 / zoom
        self.render()

    def _wheel(self, e, direction=None):
        d = direction if direction is not None else (1 if e.delta > 0 else -1)
        ix, iy = self.to_img(e.x, e.y)
        self.zoom = max(0.2, min(24.0, self.zoom * (1.25 if d > 0 else 0.8)))
        self.ox, self.oy = ix - e.x / self.zoom, iy - e.y / self.zoom   # 游标下的点保持不动
        self.render()

    def _pan_start(self, e):
        self._pan = (e.x, e.y, self.ox, self.oy)

    def _pan_move(self, e):
        if self._pan:
            x, y, ox, oy = self._pan
            self.ox, self.oy = ox - (e.x - x) / self.zoom, oy - (e.y - y) / self.zoom
            self.render()

    def render(self):
        cw, ch = max(50, self.winfo_width()), max(50, self.winfo_height())
        h, w = self.img.shape[:2]
        # 只把看得到的那一块放大，避免整张图放大很慢
        x0, y0 = int(np.floor(self.ox)), int(np.floor(self.oy))
        x1, y1 = int(np.ceil(self.ox + cw / self.zoom)) + 1, int(np.ceil(self.oy + ch / self.zoom)) + 1
        canvas = np.full((ch, cw, 3), 34, np.uint8)
        sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if sx1 > sx0 and sy1 > sy0:
            part = self.img[sy0:sy1, sx0:sx1]
            pw, ph = int(round((sx1 - sx0) * self.zoom)), int(round((sy1 - sy0) * self.zoom))
            if pw > 0 and ph > 0:
                interp = cv2.INTER_NEAREST if self.zoom >= 1 else cv2.INTER_AREA
                big = cv2.resize(part, (pw, ph), interpolation=interp)
                dx, dy = int(round((sx0 - self.ox) * self.zoom)), int(round((sy0 - self.oy) * self.zoom))
                X0, Y0 = max(0, dx), max(0, dy)
                X1, Y1 = min(cw, dx + pw), min(ch, dy + ph)
                if X1 > X0 and Y1 > Y0:
                    canvas[Y0:Y1, X0:X1] = big[Y0 - dy:Y1 - dy, X0 - dx:X1 - dx]
        self._ph = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._ph)
        self.create_text(8, ch - 8, anchor="sw", fill="#ff0", text=f"{self.zoom * 100:.0f}%")
        if self.overlay:
            self.overlay(self)


class CropWindow:
    """
    框选视窗：自动截一张游戏画面，可以放大缩小、拖曳，用左键拉出选取框。
    """
    TITLES = {"nametag": "名牌（可连下面的徽章）", "body": "整体人物（站着不动时框）",
              "feat_left": "朝左时的特征（脸/帽子）", "feat_right": "朝右时的特征（脸/帽子）",
              "ladder": "一段梯子（含左右直杆、3~4 根横杆）"}

    def __init__(self, app, kind, frame, focus=None, on_done=None):
        self.app, self.kind, self.frame, self.on_done = app, kind, frame, on_done
        self.sel = None          # (x0, y0, x1, y1) 图片座标
        self._drag = None
        self.win = tk.Toplevel(app.root)
        self.win.title(f"框选：{self.TITLES.get(kind, kind)}")
        from 界面组件.通用控件 import tool_window
        tool_window(self.win,(1100, 760),(680, 420),escape=False)
        self.win.transient(app.root)
        top = ttk.Frame(self.win)
        top.pack(fill=tk.X, padx=6, pady=4)
        ttk.Label(top, text="左键拖曳＝框选　滚轮＝放大缩小　右键拖曳＝移动画面").pack(side=tk.LEFT)
        ttk.Button(top, text="取消", command=self.win.destroy).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="下一步 ▶", command=self.done).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="1:1", command=lambda: self._zoom_to(1.0)).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="适合视窗", command=lambda: self.view.fit()).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="↻ 重新截图", command=self.regrab).pack(side=tk.RIGHT, padx=2)
        self.lbl = ttk.Label(self.win, text="尚未框选", foreground=C["link"])
        self.lbl.pack(anchor="w", padx=8)
        self.view = ZoomView(self.win, frame, overlay=self._overlay)
        self.view.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.view.bind("<ButtonPress-1>", self._press)
        self.view.bind("<B1-Motion>", self._move)
        self.view.bind("<ButtonRelease-1>", self._release)
        self.win.bind("<Return>", lambda e: self.done())
        self.win.bind("<Escape>", lambda e: self.win.destroy())
        # 开启时自动放大到角色（或梯子）附近
        self.win.after(80, lambda: self.view.center_on(*focus, 3.0) if focus else self.view.fit())

    def _zoom_to(self, z):
        cw, ch = self.view.winfo_width(), self.view.winfo_height()
        ix, iy = self.view.to_img(cw / 2, ch / 2)
        self.view.center_on(ix, iy, z)

    def regrab(self):
        with self.app.latest_lock:
            if self.app.latest is not None:
                self.frame = self.app.latest[0].copy()
        self.view.set_image(self.frame)

    def _press(self, e):
        self._drag = self.view.to_img(e.x, e.y)

    def _move(self, e):
        if self._drag:
            x0, y0 = self._drag
            x1, y1 = self.view.to_img(e.x, e.y)
            self.sel = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            self.view.render()

    def _release(self, e):
        self._move(e)
        self._drag = None
        if self.sel:
            x0, y0, x1, y1 = [int(round(v)) for v in self.sel]
            self.lbl.config(text=f"已框选 {x1 - x0}×{y1 - y0} px（按『下一步』或 Enter）")

    def _overlay(self, view):
        if self.sel:
            x0, y0, x1, y1 = self.sel
            a, b = view.to_cv(x0, y0)
            c, d = view.to_cv(x1, y1)
            view.create_rectangle(a, b, c, d, outline="#0f0", width=2)

    def done(self):
        if not self.sel:
            messagebox.showinfo("框选", "请先用左键拖出选取框", parent=self.win)
            return
        h, w = self.frame.shape[:2]
        x0, y0, x1, y1 = [int(round(v)) for v in self.sel]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 - x0 < 6 or y1 - y0 < 6:
            messagebox.showinfo("框选", "框选范围太小", parent=self.win)
            return
        self.win.destroy()
        self.on_done(self.frame, (x0, y0, x1 - x0, y1 - y0))


class PolygonEditor:
    """
    多边形标定（可缩放）
      左键＝加顶点　Enter/双击＝闭合　Backspace＝撤销　滚轮＝缩放　右键拖曳＝移动
      「自动去背」＝用四个角的颜色挖掉背景　「整块」＝不挖背景
    """

    def __init__(self, root, img, kind, on_save):
        self.img, self.on_save = img, on_save
        self.pts, self.closed, self.mask = [], False, None
        self.win = tk.Toplevel(root)
        self.win.title("多边形标定")
        from 界面组件.通用控件 import tool_window
        tool_window(self.win,(760, 640),(640, 420),escape=True)
        self.win.transient(root)
        self.win.grab_set()
        tip = {"nametag": "圈住名牌泡泡（可连下面的徽章）", "body": "沿着角色身体外轮廓圈",
               "feat_left": "圈住脸/帽子等朝左时明显的部位", "feat_right": "圈住脸/帽子等朝右时明显的部位"}.get(kind, "")
        ttk.Label(self.win, text=f"{tip}\n左键加点、Enter 或双击闭合、Backspace 撤销、滚轮缩放、右键拖曳移动").pack(
            padx=8, pady=4)
        bf = ttk.Frame(self.win)
        bf.pack(side=tk.BOTTOM, pady=6)
        ttk.Button(bf, text="闭合", command=self.close).pack(side=tk.LEFT, padx=3)
        ttk.Button(bf, text="自动去背", command=self.auto).pack(side=tk.LEFT, padx=3)
        ttk.Button(bf, text="整块（不去背）", command=self.whole).pack(side=tk.LEFT, padx=3)
        ttk.Button(bf, text="重来", command=self.whole).pack(side=tk.LEFT, padx=3)
        ttk.Button(bf, text="保存", style="Blue.TButton", command=self.save).pack(side=tk.LEFT, padx=3)
        ttk.Button(bf, text="取消", command=self.win.destroy).pack(side=tk.LEFT, padx=3)
        self.view = ZoomView(self.win, self._display(), overlay=self._overlay)
        self.view.pack(fill=tk.BOTH, expand=True, padx=8)
        self.view.bind("<Button-1>", self.add)
        self.view.bind("<Double-Button-1>", lambda e: self.close())
        self.win.bind("<Return>", lambda e: self.close())
        self.win.bind("<BackSpace>", lambda e: self.undo())
        self.win.after(80, self.view.fit)

    def _display(self):
        img = self.img.copy()
        if self.mask is not None:                       # 挖掉的部分变暗
            img = np.where(self.mask[..., None] > 0, img, (img * 0.25).astype(np.uint8))
        return img

    def _refresh(self):
        self.view.set_image(self._display())

    def add(self, e):
        if self.closed:
            return
        ix, iy = self.view.to_img(e.x, e.y)
        h, w = self.img.shape[:2]
        self.pts.append((min(w - 1, max(0, int(ix))), min(h - 1, max(0, int(iy)))))
        self.mask = None
        self._refresh()

    def undo(self):
        if self.closed:
            self.closed, self.mask = False, None
        elif self.pts:
            self.pts.pop()
        self._refresh()

    def close(self):
        if len(self.pts) >= 3:
            # 双击会先触发一次单击加点，重复的点去掉
            pts = [p for i, p in enumerate(self.pts) if i == 0 or p != self.pts[i - 1]]
            self.pts, self.closed = pts, True
            self.mask = np.zeros(self.img.shape[:2], np.uint8)
            cv2.fillPoly(self.mask, [np.array(self.pts, np.int32)], 255)
            self._refresh()

    def auto(self):
        self.pts, self.closed = [], False
        self.mask = auto_mask(self.img)
        self._refresh()

    def whole(self):
        self.pts, self.closed, self.mask = [], False, None
        self._refresh()

    def _overlay(self, view):
        pts = [view.to_cv(x + 0.5, y + 0.5) for x, y in self.pts]
        for i, (x, y) in enumerate(pts):
            view.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#0f0", outline="")
            if i:
                view.create_line(*pts[i - 1], x, y, fill="#0f0", width=2)
        if self.closed and len(pts) >= 3:
            view.create_line(*pts[-1], *pts[0], fill="#0f0", width=2)

    def save(self):
        if self.pts and not self.closed:
            self.close()
        self.on_save(self.img, self.mask)
        self.win.destroy()
