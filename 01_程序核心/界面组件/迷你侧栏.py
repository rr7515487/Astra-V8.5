# -*- coding: utf-8 -*-
"""迷你状态面板（直式）：贴在游戏视窗右边，地方比较大，放得下效率曲线和日志。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403

PAGES = (("快速开始", "快速开始"), ("定点挂机", "定点挂机"), ("平台巡逻", "平台巡逻"), ("抢怪模式", "抢怪模式"),
         ("捡掉落物", "共用·捡掉落物"), ("按键喝水", "共用·按键喝水"), ("人物定位", "共用·人物定位"), ("进阶设定", "共用·进阶"))


class MiniSide:
    W = 310

    def __init__(self, app):
        self.app = app
        self.work_area = mini_work_area(app.root)
        w = self.win = tk.Toplevel(app.root)
        w.protocol("WM_DELETE_WINDOW", app.hide_mini)     # 按迷你面板的 ✕：回大画面（以前直接关掉，主视窗也不见）
        w.title("视觉系")
        w.attributes("-alpha",app.prefs.get("mini_opacity",100)/100)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=C["border"])
        self._blink = False
        self.follow = True
        self._next_follow = 0.0
        self._log_n = None
        self._chart_img = None
        bg, card = C["bg"], C["card"]
        body = tk.Frame(w, bg=bg)
        body.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self.body = body

        def lab(parent, text="", fg=None, size=10, bold=False, font="Microsoft YaHei UI", **kw):
            return tk.Label(parent, text=text, bg=parent["bg"], fg=fg or C["fg"],
                            font=(font, size, "bold" if bold else "normal"), **kw)

        # 标题（可拖动）
        top = tk.Frame(body, bg=C["side"])
        top.pack(fill=tk.X)
        self.t_title = lab(top, "", "white", 10, True, anchor="w")
        self.t_title.pack(side=tk.LEFT, padx=8, pady=4, fill=tk.X, expand=True)
        self.t_rec = lab(top, "● 待机", C["muted"], 9)
        self.t_rec.pack(side=tk.RIGHT, padx=8)
        for wd in (top, self.t_title, self.t_rec):
            wd.bind("<ButtonPress-1>", self._drag_start)
            wd.bind("<B1-Motion>", self._drag)
            wd.bind("<Double-Button-1>", lambda e: self._set_follow(True))
        sub = tk.Frame(body, bg=bg)
        sub.pack(fill=tk.X, padx=10, pady=(4, 0))
        self.t_map = lab(sub, "", C["muted"], 9, anchor="w")
        if hasattr(app,"v_topo_mobs"):
            ttk.Checkbutton(sub,text="怪物点",variable=app.v_topo_mobs).pack(side=tk.RIGHT)
        self.t_map.pack(side=tk.LEFT)

        # 实时画面（缩小版，带标注；⚙ 里可以关）
        v = app.vars.get("MINI_SHOW_VIEW") if hasattr(app, "vars") else None
        try:
            self.show_view = bool(v[0].get()) if v else True
        except Exception:
            self.show_view = True
        vm = app.vars.get("MINI_VIEW_MODE") if hasattr(app, "vars") else None
        try:
            self.view_mode = vm[0].get() or "平台图"
        except Exception:
            self.view_mode = "平台图"
        self.cv_view = tk.Canvas(body, height=260, bg=C["plot"], highlightthickness=0, cursor="hand2")
        self.cv_view.bind("<Button-1>", lambda e: app.hide_mini())
        if self.show_view:
            self.cv_view.pack(fill=tk.X, padx=6, pady=(6, 0))

        # 经验卡
        ec = tk.Frame(body, bg=card, highlightthickness=0)
        ec.pack(fill=tk.X, padx=6, pady=(6, 4))
        tk.Label(ec,textvariable=self.app.exp_identity,bg=card,fg=C["fg"],font=("Microsoft YaHei UI",9,"bold")).pack(anchor="w",padx=8)
        hr = tk.Frame(ec, bg=card)
        hr.pack(fill=tk.X, padx=8, pady=(6, 0))
        lab(hr, "平均 /小时", C["muted"], 9).pack(side=tk.LEFT)
        lab(hr, "近1分折算 /小时", C["muted"], 9).pack(side=tk.RIGHT)
        vr = tk.Frame(ec, bg=card)
        vr.pack(fill=tk.X, padx=8)
        self.l_avg = lab(vr, "—", C["fg"], 20, True)
        self.l_avg.pack(side=tk.LEFT)
        lab(vr, "/h", C["muted"], 9).pack(side=tk.LEFT, anchor="s", pady=(0, 6))
        lab(vr, "/h", C["muted"], 9).pack(side=tk.RIGHT, anchor="s", pady=(0, 6))
        self.l_1m = lab(vr, "—", C["cyan"], 20, True)
        self.l_1m.pack(side=tk.RIGHT)
        tk.Label(ec,textvariable=self.app.exp_minute,bg=card,fg=C["cyan"]).pack(anchor="e",padx=8)
        self.cv = tk.Canvas(ec, height=56, bg=card, highlightthickness=0)
        self.cv.pack(fill=tk.X, padx=6, pady=(2, 2))
        pr = tk.Frame(ec, bg=card)
        pr.pack(fill=tk.X, padx=8)
        lab(pr, "升级进度", C["muted"], 9).pack(side=tk.LEFT)
        self.l_pct = lab(pr, "—", C["cyan"], 10, True, font="Consolas")
        self.l_pct.pack(side=tk.RIGHT)
        self.pb = tk.Canvas(ec, height=8, bg=card, highlightthickness=0)
        self.pb.pack(fill=tk.X, padx=8, pady=(2, 3))
        er = tk.Frame(ec, bg=card)
        er.pack(fill=tk.X, padx=8, pady=(0, 6))
        self.l_eta = lab(er, "", C["fg"], 9)
        self.l_eta.pack(side=tk.LEFT)
        self.l_gain = lab(er, "", C["fg"], 9)
        self.l_gain.pack(side=tk.RIGHT)

        # 状态卡
        sc = tk.Frame(body, bg=card, highlightthickness=0)
        sc.pack(fill=tk.X, padx=6, pady=4)
        self.l_state = lab(sc, "", C["teal_t"], 13, True, anchor="w")
        self.l_state.pack(fill=tk.X, padx=8, pady=(5, 0))
        self.l_where = lab(sc, "", C["link"], 9, anchor="w", justify="left", wraplength=self.W - 30)
        self.l_where.pack(fill=tk.X, padx=8)
        self.l_pos = lab(sc, "", C["muted"], 9, anchor="w")
        self.l_pos.pack(fill=tk.X, padx=8)
        self.l_counts = lab(sc, "", C["fg"], 9, anchor="w", justify="left", wraplength=self.W - 30)
        self.l_counts.pack(fill=tk.X, padx=8, pady=(3, 0))
        self.l_note = lab(sc, "", C["muted"], 9, anchor="w")
        self.l_note.pack(fill=tk.X, padx=8)
        self.l_lie = lab(sc, "", C["fg"], 9, anchor="w")
        self.l_lie.pack(fill=tk.X, padx=8, pady=(0, 5))

        # 底部：时间＋按钮（先 pack 在底部，日志才会占中间剩下的空间）
        bt = tk.Frame(body, bg=bg)
        bt.pack(side=tk.BOTTOM, fill=tk.X, padx=6, pady=(2, 6))
        tr = tk.Frame(body, bg=bg)
        tr.pack(side=tk.BOTTOM, fill=tk.X, padx=10)
        self.l_sess = lab(tr, "⏱ 00:00:00", C["cyan"], 11, True, font="Consolas")
        self.l_sess.pack(side=tk.LEFT)
        self.l_total = lab(tr, "", C["violet"], 9)
        self.l_total.pack(side=tk.RIGHT)
        self.b_pause = ttk.Button(bt, text="⏸ 暂停", style="Orange.TButton", command=app.toggle_pause)
        self.b_pause.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        ttk.Button(bt, text="■ 停止", style="Red.TButton", command=app.stop_bot).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        mb = ttk.Menubutton(bt, text="⚙", width=3)
        m = tk.Menu(mb, tearoff=0, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
        import 界面组件.桌面工作流 as desktop50
        desktop50.mini(self,m)
        m.add_command(label="前置 UU 远程",command=lambda:desktop50.uu(app))
        m.add_command(label="运行状态",command=lambda:desktop50.watch(app))
        m.add_command(label="窗口透明度…",command=lambda:app.open_opacity(self.win))
        m.add_separator()
        for t, p in PAGES:
            m.add_command(label=t, command=lambda p_=p: app.open_page_from_mini(p_))
        m.add_separator()
        m.add_command(label="测谎 / 事件记录", command=app.open_records)
        m.add_command(label="上面显示：平台图 / 游戏画面（切换）", command=self.switch_view_mode)
        m.add_command(label="显示 / 隐藏上面的图", command=self.toggle_view)
        m.add_command(label="改成横条（贴在游戏下方）", command=lambda: app.switch_mini_dock("下方"))
        mb["menu"] = m
        mb.pack(side=tk.LEFT, padx=2)
        self.b_rec = ttk.Button(bt, text="⏹" if getattr(app, "recorder", None) and app.recorder.on else "⏺",
                                width=3, command=app.toggle_record)
        self.b_rec.pack(side=tk.LEFT, padx=2)
        _g = bool(app.vars["GRAB_ON"][0].get()) if "GRAB_ON" in app.vars else True
        self.b_grab = ttk.Button(bt, text="抢✓" if _g else "抢", width=4, command=app.toggle_grab)
        self.b_grab.pack(side=tk.LEFT, padx=2)
        ttk.Button(bt, text="⤢", width=3, command=app.hide_mini).pack(side=tk.LEFT, padx=2)

        # 日志（占剩下的空间）
        lf = tk.Frame(body, bg=card, highlightthickness=0)
        lf.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)
        lab(lf, "运行日志", C["muted"], 9).pack(anchor="w", padx=8, pady=(3, 0))
        self.txt = tk.Text(lf, bg=C["plot"], fg=C["fg"], relief="flat", font=("Microsoft YaHei UI", 9),
                           wrap="word", highlightthickness=0, cursor="arrow", height=3)
        self.txt.pack(fill=tk.BOTH, expand=True, padx=4, pady=(2, 4))
        self._lf = lf
        self.txt.tag_configure("warn", foreground=C["orange_t"])
        self.txt.tag_configure("err", foreground=C["red_t"])
        self.txt.tag_configure("time", foreground=C["muted"])
        self.place()

    def switch_view_mode(self):
        self.view_mode = "游戏画面" if self.view_mode == "平台图" else "平台图"
        try:
            self.app.vars["MINI_VIEW_MODE"][0].set(self.view_mode)
            self.app.save_config(quiet=True)
        except Exception:
            pass
        self.cv_view.config(height=260 if self.view_mode == "平台图" else 172)
        self._fit()

    def toggle_view(self):
        self.show_view = not self.show_view
        try:
            self.app.vars["MINI_SHOW_VIEW"][0].set(self.show_view)
            self.app.save_config(quiet=True)
        except Exception:
            pass
        if self.show_view:
            self.cv_view.pack(fill=tk.X, padx=6, pady=(6, 0), after=self.t_map.master)
        else:
            self.cv_view.pack_forget()
        self._fit()

    # ---------------- 位置 ----------------
    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _set_follow(self, on):
        self.follow = on
        if on:
            self._geo = None
            self.place()
            self.app.log("迷你面板：恢复贴在游戏视窗右边")

    def place(self, only_if_moved=False):
        """贴在游戏视窗右边（高度跟视窗一样）；放不下就靠萤幕右边。远端游戏放萤幕右边。"""
        if not only_if_moved:
            self.win.update_idletasks()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        W = self.W
        x = y = h = None
        if not bot.REMOTE_HOST and sys.platform == "win32":
            try:
                from 视觉识别.小地图识别 import get_window_client_rect
                r = get_window_client_rect(self.app._title or bot.WINDOW_KEYWORD)
                if r and r.get("width", 0) > 300:
                    x = r["left"] + r["width"] + 8               # 视窗外框
                    y = r["top"] - 31                             # 对齐标题列
                    h = r["height"] + 31 + 8
            except Exception:
                pass
        if x is None:
            left, top, right, bottom = self.work_area
            W = min(W, right - left)
            h = min(max(560, bottom - top - 80), bottom - top)
            x, y = max(left, right - W - 8), min(top + 32, bottom - h)
        else:
            h = max(560, min(h, sh - 40))
            x = max(0, min(x, sw - W))
            y = max(0, min(y, sh - 40 - h))
        geo = (W, h, int(x), int(y))
        if only_if_moved and geo == getattr(self, "_geo", None):
            return
        self._geo = geo
        self.win.geometry(f"{W}x{h}+{int(x)}+{int(y)}")
        self._fit(h)

    LOG_MIN = 130          # 日志至少留这么高（px）

    def _fit(self, h=None):
        """游戏视窗矮（例如 800×600）时面板放不下全部：先缩曲线图，再缩上面的平台图 / 画面，
        还不够就先藏起上面的图，保证日志至少有 LOG_MIN 高。"""
        try:
            if h is None:
                h = (getattr(self, "_geo", None) or (0, self.win.winfo_height()))[1]
            want_v = 260 if self.view_mode == "平台图" else 172
            self.cv.config(height=92)
            if self.show_view:
                self.cv_view.config(height=want_v)
                if not self.cv_view.winfo_ismapped():
                    self.cv_view.pack(fill=tk.X, padx=6, pady=(6, 0), after=self.t_map.master)
            self.win.update_idletasks()
            need = self.win.winfo_reqheight() - self._lf.winfo_reqheight() + self.LOG_MIN
            over = need - h
            if over <= 0:
                return
            cut = min(over, 40)                               # 曲线图 92 → 最少 52
            self.cv.config(height=92 - cut)
            over -= cut
            if over > 0 and self.show_view:
                vh = want_v - over
                if vh >= 90:
                    self.cv_view.config(height=vh)
                else:
                    self.cv_view.pack_forget()                # 太矮：上面的图先不显示（点 ⚙ 或放大视窗后会再出现）
        except Exception:
            pass

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y()
        if self.follow:
            self.follow = False
            self.app.log("迷你面板：已改成固定位置（双击标题可恢复贴在游戏右边）")

    def _drag(self, e):
        import 界面组件.桌面工作流 as desktop50
        desktop50.snap(self,e)

    # ---------------- 更新 ----------------
    def tick(self):
        now = time.time()
        if self.follow and now >= self._next_follow:
            self._next_follow = now + 0.5
            try:
                self.place(only_if_moved=True)
            except Exception:
                pass
        try:
            self._update_log()
        except Exception:
            pass
        if now >= getattr(self, "_next_update", 0.0):
            self._next_update = now + 1.0
            self.update()

    def _update_log(self):
        allv = getattr(self.app, "log_visible85", getattr(self.app, "log_all", None))
        if allv is None:
            return
        n = len(allv)
        key = (n, allv[-1] if n else "")
        if key == self._log_n:
            return
        self._log_n = key
        lines = list(allv)[-60:]
        self.txt.config(state=tk.NORMAL)
        self.txt.delete("1.0", tk.END)
        for i, ln in enumerate(lines):
            tag = "err" if ("❌" in ln or "错误" in ln) else ("warn" if "⚠" in ln else None)
            ts, rest = (ln[:8], ln[8:]) if len(ln) > 9 and ln[2] == ":" and ln[5] == ":" else ("", ln)
            if ts:
                self.txt.insert(tk.END, ts, "time")
            self.txt.insert(tk.END, rest + ("" if i == len(lines) - 1 else "\n"), tag or ())
        self.txt.see(tk.END)
        self.txt.config(state=tk.DISABLED)

    def _draw_chart(self):
        a = self.app
        es = a.exp_stats
        w = max(60, self.cv.winfo_width())
        h = max(40, self.cv.winfo_height())
        import 数据与分析.经验图表 as exp_chart
        rgb = tuple(int(C["card"][i:i + 2], 16) for i in (1, 3, 5))
        im = exp_chart.render(w, h, list(getattr(es, "curve_pts", [])), es.rate_hour() if es.start else None,
                              bg=rgb, empty_text="开始挂机后约 20 秒出现曲线")
        self._chart_img = ImageTk.PhotoImage(im)
        self.cv.delete("all")
        self.cv.create_image(0, 0, anchor="nw", image=self._chart_img)

    def update(self):
        a = self.app
        md = getattr(a, "md", None)
        mname = (map_name(md.id) or md.name) if md is not None else "未选地图"
        mode = MODE_NAMES.get(a.vars["MODE"][0].get(), "")
        self.t_title.config(text=f"视觉系　{getattr(a, 'plan', '') or a.profile}")
        self.t_map.config(text=f"📍 {mname}　·　{mode}")
        b = a.bot_obj
        st_txt, st_col = a.s_state.cget("text"), a.s_state.cget("fg")
        alarm = False
        if b is not None and getattr(b.motion, "lie_active", False):
            st_txt, st_col, alarm = "测谎中（请手动过关）", C["red_t"], True
        elif b is not None and getattr(b.motion, "map_lost", False):
            st_txt, st_col, alarm = "小地图认不到／出图（已暂停）", C["red_t"], True
        paused = b is not None and b.motion.paused
        if b is None:
            self.t_rec.config(text="● 待机", fg=C["muted"])
        elif alarm:
            self.t_rec.config(text="● 警报", fg=C["red_t"])
        elif paused:
            self.t_rec.config(text="● 暂停", fg=C["orange_t"])
        else:
            m = getattr(bot, "MODE", "fixed")
            nm = {"fixed": "定点", "grab": "抢怪", "platform": "平台巡逻"}.get(m, "")
            self.t_rec.config(text=f"● {nm}挂机中", fg=C["teal_t"])
        import 界面组件.桌面工作流 as desktop50
        desktop50.fold(self,alarm)
        self._blink = (not self._blink) if alarm else False
        self.win.configure(bg="#ff3b3b" if self._blink else C["border"])
        self.b_pause.config(text="▶ 继续" if paused else "⏸ 暂停")
        self.l_state.config(text=st_txt, fg=st_col)
        patrol = getattr(b, "patrol_single_status", "")
        if patrol and not alarm and not b.motion.paused:
            self.l_where.config(text=f"{time.strftime('%H:%M:%S')}  {patrol}")
        else:
            self.l_where.config(text=a.s_next.cget("text"))
        with a.latest_lock:
            st = a.latest[1] if a.latest else None
        if st is not None and getattr(st, "ok", False):
            self.l_pos.config(text=f"位置 ({st.x}, {st.y})" + (f"　P{st.pid}" if st.platform is not None else
                                                              ("　梯子上" if getattr(st, "on_ladder", False) else "　空中")))
        else:
            self.l_pos.config(text="位置：找不到黄点")
        es = a.exp_stats
        self.l_avg.config(text=a.s_exp_avg.cget("text"))
        self.l_1m.config(text=a.s_exp_1m.cget("text"))
        cur = es.cur
        eta = es.eta_sec() if es.start is not None else None
        self.l_eta.config(text="距升级 " + (f"{int(eta // 3600)}小时{int(eta % 3600 // 60):02d}分"
                                           if eta is not None and eta < 3600 * 999 else "—"))
        self.l_gain.config(text=f"经验 +{fmt_num(es.total())}" + (" *" if es.unconfirmed else "")
                           if es.start is not None else "")
        self.l_pct.config(text=f"{cur.pct:.2f}%" if cur is not None else "—")
        a._draw_progress(self.pb, cur.pct if cur is not None else 0)
        try:
            self._draw_chart()
        except Exception:
            log_exception("迷你面板曲线")
        self.l_sess.config(text="⏱ " + a.s_session.cget("text"))
        self.l_total.config(text="累计 " + a.s_total.cget("text"))
        self.l_counts.config(text=a.s_counts.cget("text"))
        self.l_note.config(text=a.s_exp_note.cget("text"))
        lc = getattr(b.motion, "lie_count", 0) if b is not None else 0
        ftxt = ""
        if b is not None and getattr(b, "flower", None) is not None:
            import 战斗与巡逻.增益计时 as buff_clock60
            ftxt = f"　🌸 {buff_clock60.status(b,time.time())[0]}　接了 {b.stats.get('flower', 0)} 次"
        self.l_lie.config(text=f"测谎 {lc} 次{ftxt}", fg=C["orange_t"] if lc else C["fg"])
