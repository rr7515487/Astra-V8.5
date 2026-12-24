# -*- coding: utf-8 -*-
"""介面：『抢怪』分页（#42）。抢怪模式只在定点挂机时生效，所有设定都在这一页。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403

# 国服官方怀旧客户端（D:\\MXD）满级数值；动作时间：龙咆哮＝银龙枪慢 8＋极速实测，冰咆哮＝magic2 动作 240+60+420ms
GRAB_JOBS = {
    "龙骑·龙咆哮": {"GRAB_RX": 400, "GRAB_UP": 350, "GRAB_DOWN": 250, "GRAB_CAP": 15, "GRAB_ANIM": 1.5, "GRAB_CD": 2.0,
                  "GRAB_LEAD": 1.0,
                  "note": "龙咆哮（1311006）30 级：800×600（左右 400、上 350、下 250）、最多 15 只、240%、扣 HP 30%、MP 30、冷却 2 秒、"
                          "HP 50% 以上才能放。按下约 1.0 秒出伤害。"},
    "冰雷·冰咆哮": {"GRAB_RX": 200, "GRAB_UP": 150, "GRAB_DOWN": 150, "GRAB_CAP": 6, "GRAB_ANIM": 0.72, "GRAB_CD": 0.0,
                  "GRAB_LEAD": 0.3,
                  "note": "冰咆哮（2211002）30 级：400×300（左右 200、上 150、下 150）、最多 6 只、魔攻 90、MP 50、冰冻 2 秒、没有冷却。"
                          "动作 0.72 秒；出伤害时间是推算的（约 0.3 秒），实测抢不到 / 放空再调提前量。"},
}


class GrabMixin:
    def _tab_grab(self, nb):
        page = self._tab(nb, "抢怪模式")
        self._mode_head(page, "grab", "独立模式：站一个位置打，怪物整批定时刷新时，在预计刷新前先放大范围技能（龙咆哮 / 冰咆哮），"
                                      "伤害刚好落在怪冒出来那一刻。站位、技能、归位都是这一页自己的一套（空白的照定点挂机）。")
        g = self._msec(page, 1, "① 抢怪站位")
        self._row(g, 0, "站位平台", ttk.Entry(g, textvariable=self._var("GR_HOME_PLATFORM", "optint", ""), width=8),
                  "空白＝跟定点挂机同一个平台")
        self._row(g, 1, "站位 x", ttk.Entry(g, textvariable=self._var("GR_HOME_X", "optint", ""), width=8),
                  "空白＝跟定点挂机同一个 x（定点也空白就站平台中间）")
        ttk.Button(g, text="用目前位置（抢怪模式时按 F9 也可以）", command=self._grab_use_here).grid(
            row=2, column=0, columnspan=3, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(g, text="站在出生点多的地方（开启时日志会写龙咆哮 / 冰咆哮范围内有几个出生点）。",
                  foreground=C["muted"]).grid(row=3, column=0, columnspan=3, sticky="w", padx=4)

        self._build_attack_block(page, 2, "grab", "② 平常打怪的技能（抢怪模式自己一套；还没对时、不抢的时候用）")

        sw = self._msec(page, 12, "③ 抢放开关")
        ttk.Checkbutton(sw, text="抢放开（关掉＝照定点挂机那样打，不抢刷新；挂机中随时可以切换）",
                        variable=self._var("GRAB_ON", "bool", True), command=self._grab_apply).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=4)
        self._row(sw, 1, "抢放开关热键", ttk.Combobox(sw, textvariable=self._hotkey_var85("HOTKEY_GRAB","F8"),
                                                values=list(HOTKEY_CHOICES), state="readonly", width=10),
                  "改了按『进阶 → 套用热键』或重开")

        hs = self._msec(page, 13, "④ 站位与归位")
        self._mspin(hs, 0, "GR_HOME_TOLERANCE", "归位容差(px)", "int", 40, 10, 200, 4, "离站位超过就走回去")
        self._mspin(hs, 1, "GR_HOME_SETTLE", "归位冷却(秒)", "float", 2.5, 0, 10, 0.5, "刚站定被撞开一点先照打")
        self._mspin(hs, 2, "GR_SHIFT_EVERY", "换站位间隔(秒)", "float", 30.0, 0, 120, 1, "0＝不换")
        self._mspin(hs, 3, "GR_SHIFT_DIST", "换站位距离(px)", "int", 40, 10, 150, 5, "以站位为中心左右轮流")
        self._row(hs, 4, "没怪时面向", ttk.Combobox(hs, textvariable=self._var("GR_ATTACK_FACING", default="left"),
                                               values=["left", "right"], state="readonly", width=8))

        sk = self._msec(page, 14, "⑤ 抢放技能与职业预设")
        cb = ttk.Combobox(sk, textvariable=self._var("GRAB_JOB", default="龙骑·龙咆哮"), values=list(GRAB_JOBS) + ["自定义"],
                          state="readonly", width=14)
        cb.bind("<<ComboboxSelected>>", lambda e: self._grab_job_pick())
        self._row(sk, 0, "职业 / 技能", cb, "切换后下面范围、动作、冷却、提前量自动换成该技能的值")
        self._row(sk, 1, "龙咆哮按键", ttk.Combobox(sk, textvariable=self._var("GRAB_KEY_DK", default=""),
                                                   values=[""] + list(KEY_CHOICES), width=10), "空白＝用定点页的主技能")
        self._row(sk, 2, "冰咆哮按键", ttk.Combobox(sk, textvariable=self._var("GRAB_KEY_IL", default=""),
                                                   values=[""] + list(KEY_CHOICES), width=10), "空白＝用定点页的主技能")
        self._row(sk, 3, "自定义按键", ttk.Combobox(sk, textvariable=self._var("GRAB_KEY", default=""),
                                                   values=[""] + list(KEY_CHOICES), width=10), "选『自定义』时用这个")
        self._mspin(sk, 4, "GRAB_RX", "范围：左右(px)", "int", 400, 50, 1200, 10, "龙咆哮 400／冰咆哮 200")
        self._mspin(sk, 5, "GRAB_UP", "范围：往上(px)", "int", 350, 0, 800, 10, "脚底往上；龙咆哮 350／冰咆哮 150")
        self._mspin(sk, 6, "GRAB_DOWN", "范围：往下(px)", "int", 250, 0, 800, 10, "脚底往下；龙咆哮 250／冰咆哮 150")
        self._mspin(sk, 7, "GRAB_CAP", "最多打几只", "int", 15, 1, 15, 1, "龙咆哮 15／冰咆哮 6")
        self._mspin(sk, 8, "GRAB_ANIM", "出招动作(秒)", "float", 1.5, 0.3, 5, 0.05, "龙咆哮慢 8＋极速 1.5／冰咆哮 0.72")
        self._mspin(sk, 9, "GRAB_CD", "冷却(秒)", "float", 2.0, 0, 30, 0.5, "龙咆哮 2／冰咆哮 无")
        self.lbl_grab_job = ttk.Label(sk, text="", foreground=C["muted"], wraplength=560, justify="left")
        self.lbl_grab_job.grid(row=10, column=0, columnspan=3, sticky="w", padx=4, pady=(4, 0))
        self.root.after(300, self._grab_job_note)

        rl = self._msec(page, 15, "⑥ 抢放规则")
        self._mspin(rl, 0, "GRAB_LEAD", "提前量(秒)", "float", 1.0, 0.1, 2.0, 0.05,
                    "预计刷新前几秒按；龙咆哮约 1.0、冰咆哮约 0.3。抢不到调大、放空调小")
        self._mspin(rl, 1, "GRAB_MIN", "最少几只", "int", 3, 1, 15, 1, "这一波范围内预计刷不到这么多就不抢")
        ttk.Label(rl, text="测试注意：\n"
                           "① 开启后前 15～20 秒在数刷新（对时），这段照平常打；对上后日志写『⚔ 已对时：刷新周期 X 秒』才开始抢。\n"
                           "② 抢不到（别人先打到）→ 提前量调大，每次 +0.05～0.1；常放空（放了怪才冒出来）→ 调小，每次 −0.05～0.1。",
                  foreground=C["orange_t"], wraplength=560, justify="left").grid(row=2, column=0, columnspan=3,
                                                                                 sticky="w", padx=4, pady=(6, 0))

        stf = self._msec(page, 16, "⑦ 即时状态")
        self.lbl_grab = ttk.Label(stf, text="（还没开始）", foreground=C["link"], justify="left")
        self.lbl_grab.grid(row=0, column=0, columnspan=3, sticky="w", padx=4)
        self.root.after(1000, self._grab_status_loop)
        self.root.after(3000, self._window_guard)

    def _grab_use_here(self, from_hotkey=False):
        st = self._cur_pos("抢怪站位", from_hotkey)
        if st is None:
            return
        prev={k:self.vars[k][0].get() for k in ("GR_HOME_PLATFORM","GR_HOME_X")}
        self.vars["GR_HOME_PLATFORM"][0].set(str(st.platform.id))
        self.vars["GR_HOME_X"][0].set(str(int(st.x)))
        if self.save_config(quiet=True) is None:
            for k,val in prev.items():self.vars[k][0].set(val)
            return
        if self.bot_obj and bot.MODE == "grab":            # 挂机中也立即生效
            self.bot_obj.home_plat = st.platform
            self.bot_obj.home_x = st.x
            bot.HOME_PLATFORM = st.platform.id
        self.log(f"⚔ 抢怪站位设为 P{st.platform.id} x={st.x}，已自动保存")

    def _grab_job_pick(self):
        job = self.vars["GRAB_JOB"][0].get()
        p = GRAB_JOBS.get(job)
        if p:
            for k, v in p.items():
                if k in self.vars:
                    self.vars[k][0].set(v)
            self.log(f"⚔ 抢怪技能换成 {job}（范围 / 动作 / 冷却 / 提前量已填国服数值）")
        self._grab_job_note()
        self._grab_apply()

    def _grab_job_note(self):
        try:
            job = self.vars["GRAB_JOB"][0].get()
            p = GRAB_JOBS.get(job)
            self.lbl_grab_job.config(text=p["note"] if p else "自定义：下面数值自己填，按键用『自定义按键』。")
        except Exception:
            pass

    def _grab_apply(self):
        on = bool(self.vars["GRAB_ON"][0].get())
        for k in ("GRAB_JOB", "GRAB_KEY", "GRAB_KEY_DK", "GRAB_KEY_IL", "GRAB_CAP", "GRAB_RX", "GRAB_UP", "GRAB_DOWN", "GRAB_ANIM", "GRAB_CD", "GRAB_LEAD", "GRAB_MIN"):
            try:
                setattr(bot, k, self.vars[k][0].get())
            except Exception:
                pass
        bot.GRAB_ON = on
        if not on:
            bot.GRAB_STATUS.clear()
            eng = getattr(self, "bot_obj", None)
            if eng is not None and hasattr(eng, "_grab"):
                eng._grab = None                     # 下次开启重新对时
        self.log(f"⚔ 抢放：{'开' if on else '关（照定点那样打）'}" + ("" if bot.MODE == "grab" else "（要选『抢怪模式』才会抢）"))
        self._grab_btn_refresh()
        try:
            self.save_config(quiet=True)
        except Exception:
            pass

    def toggle_grab(self):
        v = self.vars["GRAB_ON"][0]
        v.set(not bool(v.get()))
        self._grab_apply()

    def _grab_btn_refresh(self):
        on = bool(self.vars["GRAB_ON"][0].get()) if "GRAB_ON" in self.vars else True
        mini = getattr(self, "mini", None)
        try:
            if mini is not None and hasattr(mini, "b_grab"):
                mini.b_grab.config(text="抢✓" if on else "抢")
        except Exception:
            pass

    def _window_guard(self):
        """保险：主视窗藏起来、迷你面板又不在 → 把主视窗叫回来（不然程式在跑却看不到任何视窗）。"""
        try:
            m = getattr(self, "mini", None)
            if self.root.state() == "withdrawn" and (m is None or not m.alive()):
                self.mini = None
                self.root.deiconify()
                self.root.lift()
                self.log("↺ 迷你面板不见了，已经回到大画面")
        except Exception:
            pass
        self.root.after(2000, self._window_guard)

    def _grab_status_loop(self):
        try:
            on = bool(self.vars["GRAB_ON"][0].get()) and self.vars["MODE"][0].get() == "grab"
            s = dict(bot.GRAB_STATUS)
            if not on:
                txt = "没在抢：要在『快速开始』选『抢怪模式』（或本页上面『改用这个模式』），抢放开关也要开"
            elif not s:
                txt = "抢怪模式：开（开始挂机后显示状态）"
            elif not s.get("synced"):
                txt = f"对时中：已看到 {s.get('waves', 0)} 波刷新（对上前照平常打）\n范围内出生点 {s.get('points', 0)} 个"
            else:
                ni = s.get("next_in")
                txt = (f"✅ 已对时：刷新周期 {s['period']:.1f} 秒　下一波 {ni:.1f} 秒后\n" if ni is not None else
                       f"✅ 已对时：刷新周期 {s['period']:.1f} 秒\n") + \
                      (f"范围内出生点 {s.get('points', 0)} 个，这一波预计刷 {s.get('expected', 0)} 只\n"
                       f"抢放成功 {s.get('hits', 0)} 次　放空 {s.get('misses', 0)} 次")
            self.lbl_grab.config(text=txt)
        except Exception:
            pass
        self.root.after(500, self._grab_status_loop)
