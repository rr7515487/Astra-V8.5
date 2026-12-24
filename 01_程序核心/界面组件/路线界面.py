# -*- coding: utf-8 -*-
"""大图路线编辑视窗。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 界面组件.控件库 import ZoomView


class RouteMapWindow:
    """
    大图编辑巡图路线：
      左键点平台＝加一站（站位就是点的位置）　左键拖曳站点＝调整站位（可拖到别层）
      右键点站点＝删除　滚轮＝缩放　右键拖曳＝移动画面
    """
    SCALE = 0.6           # 世界 px → 底图 px
    R = 11                # 站点圆半径（画布 px）

    def __init__(self, app):
        self.app, self.md = app, app.md
        self.win = tk.Toplevel(app.root)
        self.win.title(f"巡图路线编辑 — {self.md.name} ({self.md.id})")
        width = min(1280, self.win.winfo_screenwidth() - 36)
        height = min(800, self.win.winfo_screenheight() - 90)
        self.win.geometry(f"{width}x{height}")
        self.win.configure(bg=C["bg"])
        self.win.transient(app.root)
        self._drag = None          # [站序, 是否真的拖动]
        self._rdown = None
        self.v_exact = tk.BooleanVar(value=True)
        self.v_boundaries = tk.BooleanVar(value=False)

        top = ttk.Frame(self.win)
        top.pack(fill=tk.X, padx=8, pady=6)
        ttk.Label(top, text="左键点平台＝加站　左键拖站点＝调站位　右键点站点＝删除　滚轮＝缩放　右键拖曳＝移动",
                  foreground=C["link"]).pack(side=tk.LEFT)
        ttk.Button(top, text="完成", style="Teal.TButton", command=self.close).pack(side=tk.RIGHT, padx=2)
        ttk.Button(top, text="适合视窗", command=lambda: self.view.fit()).pack(side=tk.RIGHT, padx=2)
        ttk.Checkbutton(top, text="点哪站哪（记录站位X）", variable=self.v_exact).pack(side=tk.RIGHT, padx=8)

        body = ttk.Frame(self.win)
        body.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.base = self.md.render_topology(self.SCALE, show_boundaries=False, show_minimap=True)
        self.origin = self.md.topo_origin      # 主画面也会重画平台图，所以自己存一份
        self.view = ZoomView(body, self.base, width=900, height=700, overlay=self._overlay)
        self.view.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.view.bind("<ButtonPress-1>", self._l_down)
        self.view.bind("<B1-Motion>", self._l_move)
        self.view.bind("<ButtonRelease-1>", self._l_up)
        self.view.bind("<ButtonPress-3>", self._r_down, add="+")
        self.view.bind("<ButtonRelease-3>", self._r_up)

        side = ttk.Frame(body, width=300)
        side.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        ttk.Label(side, text="站点顺序", font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w")
        ttk.Checkbutton(side, text="显示地形边界", variable=self.v_boundaries,
                        command=self._toggle_boundaries).pack(anchor="w", pady=(3, 0))
        self.lst = tk.Listbox(side, height=18, width=34, bg=C["field"], fg=C["fg"], selectbackground=C["blue"],
                              highlightthickness=0, relief="flat", exportselection=False,
                              font=("Microsoft YaHei UI", 10))
        ttk.Label(side,text="Ctrl + ↑ ↓  调整顺序    Delete  移除",foreground=C["muted"]).pack(anchor="w",pady=4)
        self.lst.pack(fill=tk.BOTH, expand=True, pady=4)
        self.lst.bind("<<ListboxSelect>>", self._list_sel)
        self.lst.bind("<Delete>", lambda e: self._delete())
        self.lst.bind("<Control-Up>", lambda e: (self._move(-1), "break")[1])
        self.lst.bind("<Control-Down>", lambda e: (self._move(1), "break")[1])
        row = ttk.Frame(side)
        row.pack(fill=tk.X)
        for txt, cmd in (("↑ 上移", lambda: self._move(-1)), ("↓ 下移", lambda: self._move(1)),
                         ("✕ 删除", self._delete)):
            ttk.Button(row, text=txt, command=cmd).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)
        row2 = ttk.Frame(side)
        row2.pack(fill=tk.X, pady=2)
        ttk.Button(row2, text="生成路线", command=app._route_auto_patrol).pack(side=tk.LEFT, expand=True, fill=tk.X,
                                                                               padx=1)
        ttk.Button(row2, text="清空", command=app._route_clear).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=1)

        ed = ttk.LabelFrame(side, text="选取的这一站", padding=6)
        ed.pack(fill=tk.X, pady=6)
        self.lbl_sel = ttk.Label(ed, text="（在清单或图上点一站）", foreground=C["muted"])
        self.lbl_sel.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(ed, text="停留秒").grid(row=1, column=0, sticky="w", pady=3)
        self.v_dw = tk.StringVar()
        ttk.Entry(ed, textvariable=self.v_dw, width=8).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(ed, text="空白＝预设", foreground=C["muted"]).grid(row=1, column=2, sticky="w")
        ttk.Button(ed, text="应用停留时间", command=self._apply_dwell).grid(row=2, column=0, columnspan=2,
                                                                      sticky="ew", pady=2)
        ttk.Button(ed, text="回到平台中心", command=self._center).grid(row=2, column=2, sticky="ew", padx=2)
        self.lbl_chain = ttk.Label(side, text="", foreground=C["link"], wraplength=290)
        self.lbl_chain.pack(anchor="w", pady=4)
        ttk.Label(side, text="改完直接关掉也可以，记得回主画面按『保存设定』。",
                  foreground=C["muted"], wraplength=290).pack(anchor="w")

        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.after(80, self.view.fit)
        self.refresh()

    def _toggle_boundaries(self):
        self.base = self.md.render_topology(self.SCALE, show_boundaries=self.v_boundaries.get(),
                                                 show_minimap=True)
        self.view.set_image(self.base)

    # ---------- 座标 ----------
    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _w2c(self, wx, wy):
        x0, y0, sc = self.origin
        return self.view.to_cv((wx - x0) * sc, (wy - y0) * sc)

    def _c2w(self, cx, cy):
        x0, y0, sc = self.origin
        ix, iy = self.view.to_img(cx, cy)
        return ix / sc + x0, iy / sc + y0

    def _plat(self, pid):
        return next((p for p in self.md.platforms if p.id == pid), None)

    def _station_xy(self, it):
        p = self._plat(it["p"])
        if p is None:
            return None
        x = p.center_x if it.get("x") is None else it["x"]
        x = min(max(x, p.x_min), p.x_max)
        return x, p.surface_y_at(x)

    def _hit_station(self, cx, cy):
        best, bd = None, (self.R + 4) ** 2
        for i, it in enumerate(self.app.route):
            xy = self._station_xy(it)
            if xy is None:
                continue
            sx, sy = self._w2c(xy[0], xy[1] - 22)
            d = (sx - cx) ** 2 + (sy - cy) ** 2
            if d <= bd:
                best, bd = i, d
        return best

    def _hit_platform(self, cx, cy):
        wx, wy = self._c2w(cx, cy)
        best, bd = None, 1e9
        for p in self.md.platforms:
            if p.x_min - 20 <= wx <= p.x_max + 20:
                x = min(max(wx, p.x_min), p.x_max)
                d = abs(p.surface_y_at(x) - wy)
                if d < bd:
                    best, bd = p, d
        if best is None or bd > 70:
            return None, None
        inset = min(10, (best.x_max - best.x_min) / 2)
        return best, round(min(max(wx, best.x_min + inset), best.x_max - inset))

    # ---------- 画 ----------
    def _overlay(self, v):
        for p in self.md.platforms:
            x, y = self._w2c(p.x_min, p.y)
            v.create_text(x, y - 6, anchor="sw", text=f"P{p.id}", fill="#ffe14d",
                          font=("Segoe UI", 11, "bold"))
        pts = []
        for i, it in enumerate(self.app.route):
            xy = self._station_xy(it)
            if xy is not None:
                pts.append((i, self._w2c(xy[0], xy[1] - 22)))
        for (_, a), (_, b) in zip(pts, pts[1:]):
            v.create_line(*a, *b, fill="#e078c8", width=2, arrow=tk.LAST, arrowshape=(12, 14, 5))
        sel = self.app._route_sel() if hasattr(self.app, "lst_route") else None
        for i, (x, y) in pts:
            on = i == sel
            r = self.R + (3 if on else 0)
            v.create_oval(x - r, y - r, x + r, y + r, fill="#2f6fd8" if on else "#8c3c8c",
                          outline="white", width=2 if on else 1)
            v.create_text(x, y, text=str(i + 1), fill="white", font=("Segoe UI", 10, "bold"))
        try:
            home = self.app.vars["HOME_PLATFORM"][0].get()
        except (KeyError, tk.TclError):
            home = None
        hp = self._plat(home) if home else None
        if hp:
            raw = self.app.v_home_x.get().strip()
            try:
                configured_x = int(raw) if raw else hp.center_x
            except ValueError:
                configured_x = hp.center_x
            stand_x = min(max(configured_x, hp.x_min), hp.x_max)
            x, y = self._w2c(stand_x, hp.surface_y_at(stand_x))
            label = "定点" if configured_x == stand_x else f"定点 X={configured_x} 超出平台"
            color = "#3ddc97" if configured_x == stand_x else C["orange_t"]
            v.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline="")
            v.create_text(x, y - 7, anchor="s", text=label, fill=color,
                          font=("Microsoft YaHei UI", 10, "bold"))

    def refresh(self, select=None):
        if not self.alive():
            return
        route = self.app.route
        cur = self.app._route_sel() if select is None else select
        self.lst.delete(0, tk.END)
        platforms = {p.id: p for p in self.md.platforms}
        for i, it in enumerate(route):
            xs = "中间" if it.get("x") is None else f"x={it['x']}"
            ds = "预设" if it.get("dwell") is None else f"{it['dwell']:g} 秒"
            p = platforms.get(it["p"])
            bad = "  ⚠没有这层" if p is None else ""
            if p is not None and it.get("x") is not None and not p.x_min <= it["x"] <= p.x_max:
                bad = "  ⚠站位超出平台"
            self.lst.insert(tk.END, f" {i + 1}.  P{it['p']}　站位 {xs}　停留 {ds}{bad}")
            if bad:
                self.lst.itemconfig(i, fg=C["red_t"])
        if cur is not None and 0 <= cur < len(route):
            self.lst.selection_set(cur)
            self.lst.see(cur)
            it = route[cur]
            self.lbl_sel.config(text=f"第 {cur + 1} 站：P{it['p']}　" +
                                     ("平台中间" if it.get("x") is None else f"x={it['x']}"),
                                foreground=C["fg"])
            self.v_dw.set("" if it.get("dwell") is None else f"{it['dwell']:g}")
        else:
            self.lbl_sel.config(text="（在清单或图上点一站）", foreground=C["muted"])
        self.lbl_chain.config(text=" → ".join(f"P{it['p']}" for it in route) or "（路线是空的）")
        self.view.render()

    # ---------- 同步主视窗的选取 ----------
    def _select(self, i):
        self.app.lst_route.selection_clear(0, tk.END)
        if i is not None:
            self.app.lst_route.selection_set(i)
            self.app.lst_route.see(i)
            self.app._route_selected()
        self.refresh(i)

    def _list_sel(self, _e=None):
        s = self.lst.curselection()
        if s:
            self._select(s[0])

    # ---------- 滑鼠 ----------
    def _l_down(self, e):
        i = self._hit_station(e.x, e.y)
        if i is not None:
            self._drag = [i, False]
            self._select(i)
            return
        self._drag = None
        p, x = self._hit_platform(e.x, e.y)
        if p is None:
            return
        it = {"p": p.id, "x": x if self.v_exact.get() else None, "dwell": None}
        self.app.route.append(it)
        self.app._route_refresh(len(self.app.route) - 1)
        self.app.log(f"巡图路线：加入 P{p.id}" + (f" x={x}" if self.v_exact.get() else "（平台中间）"))

    def _l_move(self, e):
        if not self._drag:
            return
        i = self._drag[0]
        p, x = self._hit_platform(e.x, e.y)
        if p is None:
            return
        self._drag[1] = True
        self.app.route[i] = {"p": p.id, "x": x, "dwell": self.app.route[i].get("dwell")}
        self.view.render()

    def _l_up(self, _e):
        if self._drag and self._drag[1]:
            i = self._drag[0]
            it = self.app.route[i]
            self.app._route_refresh(i)
            self.app.log(f"巡图路线：第 {i + 1} 站改成 P{it['p']} x={it['x']}")
        self._drag = None

    def _r_down(self, e):
        self._rdown = (e.x, e.y)

    def _r_up(self, e):
        if not self._rdown:
            return
        dx, dy = e.x - self._rdown[0], e.y - self._rdown[1]
        self._rdown = None
        self.view._pan = None
        if dx * dx + dy * dy > 16:        # 有拖动＝移动画面，不删
            return
        i = self._hit_station(e.x, e.y)
        if i is not None:
            it = self.app.route.pop(i)
            self.app._route_refresh(min(i, len(self.app.route) - 1))
            self.app.log(f"巡图路线：删除第 {i + 1} 站 P{it['p']}")

    # ---------- 按钮 ----------
    def _cur(self):
        s = self.lst.curselection()
        return s[0] if s else None

    def _move(self, d):
        i = self._cur()
        if i is None:
            return
        self._select(i)
        self.app._route_move(d)

    def _delete(self):
        i = self._cur()
        if i is None:
            return
        self._select(i)
        self.app._route_delete()

    def _apply_dwell(self):
        i = self._cur()
        if i is None:
            return
        t = self.v_dw.get().strip()
        try:
            self.app.route[i]["dwell"] = None if not t else max(0.0, float(t))
        except ValueError:
            self.app.log("⚠ 停留秒要填数字")
            return
        self.app._route_refresh(i)

    def _center(self):
        i = self._cur()
        if i is None:
            return
        self.app.route[i]["x"] = None
        self.app._route_refresh(i)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.app._redraw_topo()
