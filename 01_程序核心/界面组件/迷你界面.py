# -*- coding: utf-8 -*-
"""迷你状态列。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403


class MiniBar:
    """挂机时的迷你状态列：贴在游戏视窗下方，显示状态、经验、时间、统计，加暂停 / 停止 / 展开。"""
    H_BASE = 172
    LOG_LINES = 5

    def __init__(self, app):
        self.app = app
        self.work_area = mini_work_area(app.root)
        w = self.win = tk.Toplevel(app.root)
        w.protocol("WM_DELETE_WINDOW", app.hide_mini)     # 按迷你面板的 ✕：回大画面（以前直接关掉，主视窗也不见）
        w.title("视觉系 Astra")
        w.attributes("-alpha",app.prefs.get("mini_opacity",100)/100)
        w.overrideredirect(True)                  # 无边框
        w.attributes("-topmost", True)
        w.configure(bg=C["border"])
        body = tk.Frame(w, bg=C["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self._blink = False
        v = app.vars.get("MINI_SHOW_LOG") if hasattr(app, "vars") else None
        try:
            self.show_log = bool(v[0].get()) if v else True
        except Exception:
            self.show_log = True
        self.H = self.H_BASE + (self.LOG_LINES * 17 + 10 if self.show_log else 0)

        # 标题列（可拖动）
        top = tk.Frame(body, bg=C["side"])
        top.pack(fill=tk.X)
        self.t_title = tk.Label(top, text="", bg=C["side"], fg="white", font=("Microsoft YaHei UI", 9, "bold"))
        self.t_title.pack(side=tk.LEFT, padx=8, pady=3)
        self.t_log = tk.Label(top, text="", bg=C["side"], fg=C["muted"], font=("Microsoft YaHei UI", 9), anchor="w")
        self.t_log.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        for wd in (top, self.t_title, self.t_log):
            wd.bind("<ButtonPress-1>", self._drag_start)
            wd.bind("<B1-Motion>", self._drag)
            wd.bind("<Double-Button-1>", lambda e: self._set_follow(True))
        self.follow = True                       # 自动跟着游戏视窗；手动拖开就停止，双击标题列恢复
        self._next_follow = 0.0
        bf = tk.Frame(top, bg=C["side"])
        bf.pack(side=tk.RIGHT, padx=4, pady=2)
        self.b_pause = ttk.Button(bf, text="⏸ 暂停", style="Orange.TButton", width=8, command=app.toggle_pause)
        self.b_pause.pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="■ 停止", style="Red.TButton", width=7, command=app.stop_bot).pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="⤢ 展开", width=7, command=app.hide_mini).pack(side=tk.LEFT, padx=2)
        self.b_log = ttk.Button(bf, text="日志", width=7, command=self.toggle_log)
        self.b_log.pack(side=tk.LEFT, padx=2)
        ttk.Button(bf, text="⇥ 放右边", width=8, command=lambda: app.switch_mini_dock("右侧")).pack(
            side=tk.LEFT, padx=2)
        # 分页捷径：展开大视窗并直接跳到那一页
        nav = tk.Frame(top, bg=C["side"])
        nav.pack(side=tk.RIGHT, padx=6)
        menu = ttk.Menubutton(nav, text="设置 ▾")
        pages = tk.Menu(menu, tearoff=False, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
        import 界面组件.桌面工作流 as desktop50
        desktop50.mini(self,pages)
        pages.add_command(label="前置 UU 远程",command=lambda:desktop50.uu(app))
        pages.add_command(label="运行状态",command=lambda:desktop50.watch(app))
        pages.add_command(label="窗口透明度…",command=lambda:app.open_opacity(self.win))
        pages.add_separator()
        for name in app.pages:
            pages.add_command(label=name, command=lambda page=name: app.open_page_from_mini(page))
        menu.configure(menu=pages)
        menu.pack(side=tk.LEFT, padx=2)
        ttk.Button(nav, text="事件记录", command=app.open_records).pack(side=tk.LEFT, padx=2)


        row = tk.Frame(body, bg=C["bg"])
        row.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        def card(title, weight=1):
            f = tk.Frame(row, bg=C["card"], highlightthickness=0)
            f.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=3)
            tk.Label(f, text=title, bg=C["card"], fg=C["muted"], font=("Microsoft YaHei UI", 8)).pack(
                anchor="w", padx=8, pady=(3, 0))
            return f

        def big(parent, color, size=20):
            l = tk.Label(parent, text="—", bg=C["card"], fg=color, font=("Consolas", size, "bold"))
            return l

        def small(parent, color=None):
            return tk.Label(parent, text="", bg=C["card"], fg=color or C["fg"], font=("Microsoft YaHei UI", 10),
                            anchor="w", justify="left")

        c1 = card("状态")
        self.l_state = tk.Label(c1, text="", bg=C["card"], fg=C["teal_t"], font=("Microsoft YaHei UI", 15, "bold"))
        self.l_state.pack(anchor="w", padx=8)
        self.l_where = small(c1)
        self.l_where.pack(anchor="w", padx=8)
        self.l_pos = small(c1, C["muted"])
        self.l_pos.pack(anchor="w", padx=8)

        c2 = card("经验　均速 /小时 · 近1分折算 /小时")
        tk.Label(c2,textvariable=self.app.exp_identity,bg=C["card"],fg=C["fg"]).pack(anchor="w",padx=8)
        tk.Label(c2,textvariable=self.app.exp_minute,bg=C["card"],fg=C["cyan"]).pack(anchor="e",padx=8)
        r2 = tk.Frame(c2, bg=C["card"])
        r2.pack(fill=tk.X, padx=8)
        self.l_avg = big(r2, C["fg"])
        self.l_avg.pack(side=tk.LEFT)
        self.l_1m = big(r2, C["cyan"])
        self.l_1m.pack(side=tk.LEFT, padx=(14, 0))
        self.cv = tk.Canvas(c2, height=42, bg=C["plot"], highlightthickness=0)
        self.cv.pack(fill=tk.X, padx=8, pady=(2, 0))
        pr = tk.Frame(c2, bg=C["card"])
        pr.pack(fill=tk.X, padx=8, pady=(3, 0))
        self.l_eta = tk.Label(pr, text="", bg=C["card"], fg=C["fg"], font=("Microsoft YaHei UI", 9))
        self.l_eta.pack(side=tk.LEFT)
        self.l_pct = tk.Label(pr, text="", bg=C["card"], fg=C["cyan"], font=("Consolas", 10, "bold"))
        self.l_pct.pack(side=tk.RIGHT)
        self.pb = tk.Canvas(pr, height=9, bg=C["card"], highlightthickness=0)
        self.pb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)

        c3 = card("时间")
        r3 = tk.Frame(c3, bg=C["card"])
        r3.pack(fill=tk.X, padx=8)
        self.l_sess = big(r3, C["cyan"])
        self.l_sess.pack(side=tk.LEFT)
        self.l_total = small(c3, C["violet"])
        self.l_total.pack(anchor="w", padx=8)
        self.l_gain = small(c3)
        self.l_gain.pack(anchor="w", padx=8)

        c4 = card("统计")
        self.l_counts = small(c4)
        self.l_counts.pack(anchor="w", padx=8)
        self.l_note = small(c4, C["muted"])
        self.l_note.pack(anchor="w", padx=8)
        self.l_lie = small(c4)
        self.l_lie.pack(anchor="w", padx=8)

        # 运行日志（最近几行）
        self.logf = tk.Frame(body, bg=C["card"], highlightthickness=0)
        self.txt = tk.Text(self.logf, height=self.LOG_LINES, bg=C["plot"], fg=C["fg"], relief="flat",
                           font=("Microsoft YaHei UI", 9), wrap="none", highlightthickness=0, cursor="arrow")
        self.txt.pack(fill=tk.BOTH, expand=True, padx=4, pady=3)
        self.txt.tag_configure("warn", foreground=C["orange_t"])
        self.txt.tag_configure("err", foreground=C["red_t"])
        self._log_n = -1
        if self.show_log:
            self.logf.pack(fill=tk.X, padx=7, pady=(0, 5))
        self.place()

    def toggle_log(self):
        self.show_log = not self.show_log
        bot.MINI_SHOW_LOG = self.show_log
        try:
            self.app.vars["MINI_SHOW_LOG"][0].set(self.show_log)
        except Exception:
            pass
        self.H = self.H_BASE + (self.LOG_LINES * 17 + 10 if self.show_log else 0)
        if self.show_log:
            self.logf.pack(fill=tk.X, padx=7, pady=(0, 5))
            self._log_n = -1
        else:
            self.logf.pack_forget()
        self._geo = None
        self.place()

    def _update_log(self):
        """把主介面日志的最后几行抄过来（有新的才重画）。"""
        allv = getattr(self.app, "log_visible85", getattr(self.app, "log_all", None))
        if not self.show_log or allv is None:
            return
        n = len(allv)
        last = allv[-1] if n else ""
        key = (n, last)
        if key == self._log_n:
            return
        self._log_n = key
        lines = list(allv)[-self.LOG_LINES:]
        self.txt.config(state=tk.NORMAL)
        self.txt.delete("1.0", tk.END)
        for i, ln in enumerate(lines):
            tag = "err" if ("❌" in ln or "错误" in ln) else ("warn" if "⚠" in ln else None)
            self.txt.insert(tk.END, ln + ("" if i == len(lines) - 1 else "\n"), tag or ())
        self.txt.config(state=tk.DISABLED)

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def _set_follow(self, on):
        self.follow = on
        if on:
            self.place()
            self.app.log("迷你状态列：恢复跟着游戏视窗")

    def place(self, only_if_moved=False):
        """放在游戏视窗正下方；远端游戏或找不到视窗时放在萤幕下方。"""
        if not only_if_moved:
            self.win.update_idletasks()
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        x, y, w = None, None, 1100
        if not bot.REMOTE_HOST and sys.platform == "win32":
            try:
                from 视觉识别.小地图识别 import get_window_client_rect
                r = get_window_client_rect(self.app._title or bot.WINDOW_KEYWORD)
                if r and r.get("width", 0) > 300:
                    x, w = r["left"], max(900, r["width"])
                    y = r["top"] + r["height"] + 4
                    if y + self.H > sh - 40:                  # 下方放不下：叠在游戏视窗底部上面
                        y = sh - 40 - self.H
            except Exception:
                pass
        if x is None:
            left, top, right, bottom = self.work_area
            w = min(w, right - left)
            x, y = left + (right - left - w) // 2, max(top, bottom - self.H - 8)
        else:
            w = min(w, sw)
            x = max(0, min(x, sw - w))
        geo = (int(w), int(x), int(y))
        if only_if_moved and geo == getattr(self, "_geo", None):
            return
        self._geo = geo
        self.win.geometry(f"{w}x{self.H}+{int(x)}+{int(y)}")

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y()
        if self.follow:
            self.follow = False
            self.app.log("迷你状态列：已改成固定位置（双击标题列可恢复跟着游戏视窗）")

    def _drag(self, e):
        import 界面组件.桌面工作流 as desktop50
        desktop50.snap(self,e)

    def tick(self):
        """主介面每 0.12 秒呼叫一次：每 0.5 秒检查要不要跟着游戏视窗移动，每 1 秒更新一次内容。"""
        now = time.time()
        if self.follow and now >= self._next_follow:
            self._next_follow = now + 0.5
            try:
                self.place(only_if_moved=True)
            except Exception:
                pass
        try:
            self._update_log()                    # 日志：每次都看（有新行才重画）
        except Exception:
            pass
        if now >= getattr(self, "_next_update", 0.0):
            self._next_update = now + 1.0
            self.update()

    def update(self):
        a = self.app
        md = getattr(a, "md", None)
        mname = (map_name(md.id) or md.name) if md is not None else "未选地图"
        mode = MODE_NAMES.get(a.vars["MODE"][0].get(), "")
        self.t_title.config(text=f"视觉系 Astra　{getattr(a, 'plan', '') or a.profile}　·　{mname}　·　{mode}")
        self.t_log.config(text=(getattr(a, "last_log", "") or "")[:90])
        st_txt, st_col = a.s_state.cget("text"), a.s_state.cget("fg")
        b = a.bot_obj
        alarm = False
        if b is not None and getattr(b.motion, "lie_active", False):
            st_txt, st_col, alarm = "测谎中（请手动过关）", C["red_t"], True
        elif b is not None and getattr(b.motion, "map_lost", False):
            st_txt, st_col, alarm = "小地图认不到／出图（已暂停）", C["red_t"], True
        self.l_state.config(text=st_txt, fg=st_col)
        # 测谎／出图时外框红色闪烁
        import 界面组件.桌面工作流 as desktop50
        desktop50.fold(self,alarm)
        self._blink = (not self._blink) if alarm else False
        self.win.configure(bg="#ff3b3b" if self._blink else C["border"])
        self.b_pause.config(text="▶ 继续" if (b is not None and b.motion.paused) else "⏸ 暂停")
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
        self.l_avg.config(text=a.s_exp_avg.cget("text"))
        self.l_1m.config(text=a.s_exp_1m.cget("text"))
        es = a.exp_stats
        cur = es.cur
        eta = es.eta_sec() if es.start is not None else None
        self.l_eta.config(text=("距升级 " + (f"{int(eta // 3600)}时{int(eta % 3600 // 60):02d}分"
                                            if eta is not None and eta < 3600 * 999 else "—")))
        self.l_pct.config(text=f"{cur.pct:.2f}%" if cur is not None else "—")
        a._draw_progress(self.pb, cur.pct if cur is not None else 0)
        a._draw_exp_curve(self.cv)
        self.l_sess.config(text=a.s_session.cget("text"))
        self.l_total.config(text="累计 " + a.s_total.cget("text"))
        self.l_gain.config(text=a.s_exp_info.cget("text"))
        self.l_counts.config(text=a.s_counts.cget("text"))
        self.l_note.config(text=a.s_exp_note.cget("text"))
        lc = getattr(b.motion, "lie_count", 0) if b is not None else 0
        ftxt = ""
        if b is not None and getattr(b, "flower", None) is not None:
            import 战斗与巡逻.增益计时 as buff_clock60
            ftxt = f"　🌸 {buff_clock60.status(b,time.time())[0]}　接了 {b.stats.get('flower', 0)} 次"
        self.l_lie.config(text=f"测谎 {lc} 次{ftxt}", fg=C["orange_t"] if lc else C["fg"])
