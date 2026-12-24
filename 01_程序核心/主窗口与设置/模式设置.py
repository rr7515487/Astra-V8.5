# -*- coding: utf-8 -*-
"""三种挂机模式各自的设定页：定点挂机 / 平台巡逻 / 抢怪（从 主窗口与设置/页面管理.py 拆出来的 App 方法）。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403

MODE_PAGES = {"fixed": "定点挂机", "grab": "抢怪模式", "platform": "平台巡逻"}


class ModesMixin:

    # ---------------- 共用小工具 ----------------
    def _msec(self, page, r, title):
        lf = ttk.LabelFrame(page, text=title, padding=6)
        lf.grid(row=r, column=0, columnspan=3, sticky="ew", padx=2, pady=(2, 8))
        lf.columnconfigure(1, weight=1)
        return lf

    def _mspin(self, parent, r, key, label, kind, d, lo, hi, inc, hint=None):
        self._row(parent, r, label, ttk.Spinbox(parent, from_=lo, to=hi, increment=inc, width=8,
                                                textvariable=self._var(key, kind, d)), hint)

    def _mode_head(self, page, mode, text):
        """页面最上面：这页给哪个模式用＋『改用这个模式』按钮。"""
        bar = ttk.Frame(page)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", padx=2, pady=(0, 8))
        bar.columnconfigure(0, weight=1)
        ttk.Label(bar, text=text, foreground=C["muted"], wraplength=520, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        lab = ttk.Label(bar, text="")
        lab.grid(row=0, column=0, sticky="w")
        btn = ttk.Button(bar, text="改用这个模式", command=lambda m=mode: self._set_mode(m))
        btn.grid(row=0, column=1, sticky="e")
        ttk.Button(bar, text="说明", command=lambda m=mode: self.show_help(m)).grid(
            row=0, column=2, sticky="e", padx=(6, 0))
        if not hasattr(self, "_mode_heads"):
            self._mode_heads = {}
        self._mode_heads[mode] = (lab, btn)

    def show_help(self, key):
        """弹出这个模式的使用说明（怎么用、怎么调、看日志判断）。"""
        import 界面组件.模式帮助 as mode_help
        names = {"fixed": "定点挂机", "platform": "平台巡逻", "grab": "抢怪模式"}
        w = tk.Toplevel(self.root)
        w.title(f"使用说明：{names.get(key, key)}")
        w.geometry("640x620")
        w.configure(bg=C["bg"])
        t = ScrolledText(w, wrap="word", font=("Microsoft YaHei UI", 10), bg=C["field"],
                         fg=C["fg"], insertbackground=C["fg"], relief="flat", padx=10, pady=8)
        t.pack(fill=tk.BOTH, expand=True)
        t.insert("1.0", mode_help.help_text(key))
        t.config(state="disabled")
        ttk.Button(w, text="关闭", command=w.destroy).pack(pady=6)

    def _set_mode(self, mode):
        if mode == "full":
            self.vars["PLAT_STYLE"][0].set("full")
            mode = "platform"
        elif mode == "platform" and self.vars["PLAT_STYLE"][0].get() == "full":
            self.vars["PLAT_STYLE"][0].set("sweep")
        self.vars["MODE"][0].set(mode)
        if hasattr(self, "_quick_mode_changed"):
            return self._quick_mode_changed()

    def _mode_heads_refresh(self):
        cur = self.vars["MODE"][0].get() if "MODE" in self.vars else "fixed"
        if cur == "platform" and self.vars["PLAT_STYLE"][0].get() == "full":
            cur = "full"
        for m, (lab, btn) in getattr(self, "_mode_heads", {}).items():
            if m == cur:
                lab.config(text="✅ 目前用这个模式", foreground=C["teal_t"])
                btn.grid_remove()
            else:
                lab.config(text="")
                btn.grid()

    def _fight_rows(self, parent, p, start):
        """巡逻打法（平台巡逻）。p：参数前缀（PLAT_）。"""
        r = start
        ttk.Label(parent, text="打法").grid(row=r, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(parent, textvariable=self._var(p + "STYLE", default="anchor"), values=["anchor", "sweep"],
                     state="readonly", width=8).grid(row=r, column=1, sticky="w", padx=4)
        ttk.Label(parent, text="anchor=站定打 / sweep=单平台来回扫", foreground=C["muted"]).grid(
            row=r, column=2, sticky="w")
        r += 1
        ttk.Checkbutton(parent, text="技能打不到的同层怪走过去打（不超出安全线 / 巡逻范围）",
                        variable=self._var(p + "APPROACH", "bool", True)).grid(row=r, column=0, columnspan=3,
                                                                               sticky="w", padx=4)
        r += 1
        ttk.Checkbutton(parent, text="追怪时看怪的走向：远离就多走一点，迎面走来就少走、原地等它进来",
                        variable=self._var(p + "CHASE_LEAD", "bool", True)).grid(row=r, column=0, columnspan=3,
                                                                                 sticky="w", padx=4)
        r += 1
        for k, lab, kind, d, lo, hi, inc, hint in (
                ("CHASE_TIMEOUT", "追一只怪最多(秒)", "float", 2.0, 0.5, 10, 0.1, "还没进攻击范围就放弃"),
                ("CHASE_STALL", "距离没缩短几秒就放弃", "float", 0.6, 0.2, 5, 0.1, "怪同向走/追不上"),
                ("CHASE_IGNORE", "放弃后几秒不追它", "float", 6.0, 1, 60, 1, "走进范围照打"),
                ("MAX_HITS", "同一只打几次不死就忽略", "int", 15, 3, 60, 1, "防误判空挥"),
                ("MAX_HIT_SECS", "同一只打几秒不死就忽略", "float", 4.0, 0, 30, 0.5, "0＝只看次数；血厚的怪调大"),
                ("SHIFT_EVERY", "换站位间隔(秒)", "float", 30.0, 0, 120, 1, "原地太久会掉伤害；0=不换"),
                ("SHIFT_DIST", "换站位距离(px)", "int", 40, 10, 150, 5, "站位左右轮流")):
            self._mspin(parent, r, p + k, lab, kind, d, lo, hi, inc, hint)
            r += 1
        return r

    def _cur_pos(self, what, from_hotkey=False, *, rope=False):
        from 界面组件.交互规则 import position
        st,msg=position(self,rope)
        if msg:
            self.log(f"⚠ {what}设定失败：{msg}")
            if not from_hotkey:
                messagebox.showinfo(what, msg)
            return None
        return st

    # ---------------- 🎯 定点挂机 ----------------
    def _tab_fixed(self, nb):
        page = self._tab(nb, "定点挂机")
        self._mode_head(page, "fixed", "站在一个位置打怪，被撞下去会自己走回来。快速开始选『定点挂机』时用这页的设定。")

        g = self._msec(page, 1, "① 定点位置")
        self.lbl_fixed_pos = ttk.Label(g, text="", foreground=C["link"])
        self.lbl_fixed_pos.grid(row=0, column=0, columnspan=2, sticky="w", padx=4)
        ttk.Button(g, text="用目前位置（同 F9）", command=self.use_current_x).grid(row=0, column=2, sticky="e")
        ttk.Label(g, text="在游戏里站到想挂的位置按 F9 最快；也可以在『快速开始』从清单选平台。",
                  foreground=C["muted"]).grid(row=1, column=0, columnspan=3, sticky="w", padx=4, pady=(2, 0))

        self._build_attack_block(page, 2, "fixed", "② 技能（定点挂机自己一套）")
        combo = self._msec(page, 11, "定点技能循环")
        ttk.Checkbutton(combo, text="试验：枪连击护身后接两次龙咆哮（技能清单需配置两招）",
                        variable=self._var("FIXED_ROAR_COMBO", "bool", False)).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=4)

        s = self._msec(page, 12, "③ 站位与归位")
        self._row(s, 0, "没怪时面向", ttk.Combobox(s, textvariable=self._var("ATTACK_FACING", default="left"),
                                               values=["left", "right"], state="readonly", width=8),
                  "没看到怪时朝这边放")
        self._mspin(s, 1, "HOME_TOLERANCE", "归位容差(px)", "int", 40, 10, 200, 4,
                    "离定点多远才走回去；小地图1格≈16；太小会来回小碎步")
        self._mspin(s, 2, "HOME_TOL_WALL", "　往墙那边容差(px)", "int", 150, 10, 400, 10,
                    "被撞向『墙』那边（掉不下去）偏多远才走回；比上面小就用上面的")
        self._mspin(s, 3, "HOME_TOL_DROP", "　往悬崖那边容差(px)", "int", 50, 10, 200, 5,
                    "被撞向『会掉下去的边缘』那边，偏超过就马上走回；比上面大就用上面的")
        self._mspin(s, 4, "HOME_SETTLE", "归位冷却(秒)", "float", 2.5, 0, 10, 0.5,
                    "刚走回定点的几秒内，被撞开不到容差 2 倍先不走回去；0＝关")
        self._mspin(s, 5, "SHIFT_EVERY", "换站位间隔(秒)", "float", 30.0, 0, 120, 1, "原地太久会掉伤害；0=不换")
        self._mspin(s, 6, "SHIFT_DIST", "换站位距离(px)", "int", 40, 10, 150, 5, "以定点为中心左右轮流")

        ttk.Checkbutton(s, text="靠墙走打（启用后暂停定时换站位）",
                        variable=self._var("WALL_WALK_ON", "bool", False)).grid(
            row=7, column=0, columnspan=3, sticky="w", padx=4, pady=(6, 2))
        self._row(s, 8, "靠墙方向", ttk.Combobox(s, textvariable=self._var("WALL_WALK_SIDE", default="右"),
                                                values=("左", "右"), state="readonly", width=8),
                  "地图数据确认这一侧有墙才启用")
        self._mspin(s, 9, "WALL_WALK_EVERY", "位移间隔(秒)", "int", 40, 30, 50, 1, "到点后向内退一步再回墙边")
        self._mspin(s, 10, "WALL_WALK_DIST", "退步距离(px)", "int", 32, 24, 120, 4, "会按平台宽度限制")

        idle = self._msec(page, 13, "④ 没看到怪时")
        ttk.Checkbutton(idle, text="画面上没怪就少放技能（需要怪物辨识）",
                        variable=self._var("ATTACK_ONLY_IF_MOBS", "bool", False)).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=4)
        self._mspin(idle, 1, "ATTACK_IDLE_EVERY", "没怪时多久放一次(秒)", "float", 5.0, 1, 60, 1, "照顾画面外的平台")

        rb = self._msec(page, 14, "⑤ 被撞下去时")
        ttk.Checkbutton(rb, text="回定点的路上不放技能（越快回去越好；不勾＝路上会先清怪再爬梯子）",
                        variable=self._var("RETURN_NO_FIGHT", "bool", True)).grid(row=0, column=0, columnspan=3,
                                                                                sticky="w", padx=4)
        self._mspin(rb, 1, "CLEAR_BEFORE_LADDER", "上梯前清怪次数", "int", 1, 0, 5, 1, "0＝不清")

        f = self._msec(page, 15, "⑥ 定时补漏与拾取路线")
        ttk.Checkbutton(f, text="定时绕一圈全图捡东西（看到掉落物就去捡已经够用的话，不用开）",
                        variable=self._var("LOOT_ENABLED", "bool", False)).grid(row=0, column=0, columnspan=3,
                                                                               sticky="w")
        self.v_loot_min = tk.DoubleVar(value=3.0)
        self.v_loot_max = tk.DoubleVar(value=5.0)
        self._row(f, 1, "最短间隔(分钟)", ttk.Spinbox(f, from_=0.5, to=120, increment=0.5,
                                                    textvariable=self.v_loot_min, width=8))
        self._row(f, 2, "最长间隔(分钟)", ttk.Spinbox(f, from_=0.5, to=120, increment=0.5,
                                                    textvariable=self.v_loot_max, width=8), "每次在范围内随机")
        self._row(f, 3, "捡物方式", ttk.Combobox(f, textvariable=self._var("LOOT_MODE", default="pet"),
                                              values=["pet", "walk"], state="readonly", width=8),
                  "pet=宠物捡 / walk=边走边捡")
        self.v_dwell_min = tk.DoubleVar(value=3.0)
        self.v_dwell_max = tk.DoubleVar(value=5.0)
        self._row(f, 4, "每层停留最短(秒)", ttk.Spinbox(f, from_=0, to=60, increment=0.5,
                                                    textvariable=self.v_dwell_min, width=8))
        self._row(f, 5, "每层停留最长(秒)", ttk.Spinbox(f, from_=0, to=60, increment=0.5,
                                                    textvariable=self.v_dwell_max, width=8),
                  "pet 模式；这是『最多』停多久：地上看不到东西、也没怪，停 0.8 秒就走")
        self._row(f, 6, "巡图时打怪", ttk.Combobox(f, textvariable=self._var("LOOT_FIGHT", default="none"),
                                               values=["none", "dwell", "all"], state="readonly", width=8),
                  "none=不打最快 / dwell=停留时 / all=全程")
        self._mspin(f, 7, "LOOT_PRECLEAR", "出发前清场次数", "int", 1, 0, 5, 1, "在定点放几次主技能再出发")
        self._mspin(f, 8, "LOOT_MAX_SEC", "巡图基础限时(秒)", "float", 60.0, 0, 600, 5, "0 不限，按站点检查，回程另计")
        rf = ttk.LabelFrame(f, text="补漏路线", padding=6)          # v5.5：全图巡逻删掉，路线编辑搬到这里
        rf.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        rf.columnconfigure(1, weight=1)
        self.route = normalize_route(bot.LOOT_ROUTE)
        self._build_route_editor(rf, 0)
        self.lbl_next_loot = ttk.Label(f, text="下次补漏巡图：—", foreground=C["link"])
        self.lbl_next_loot.grid(row=10, column=0, columnspan=3, sticky="w", padx=4, pady=6)
        ttk.Checkbutton(f, text="宠物拾取跳过近期经过的站位（严格按表除外）",
                        variable=self._var("LOOT_SKIP_SEEN", "bool", True)).grid(row=11, column=0, columnspan=3,
                                                                                sticky="w")
        self._mspin(f, 12, "LOOT_VIEW_FRESH", "『最近站过』＝几秒内", "float", 90.0, 10, 600, 10, "超过就照样去看一眼")
        import 战斗与巡逻.巡图拾取 as follow
        self._row(f,13,"执行策略",ttk.Combobox(f,textvariable=self._var("LOOT_POLICY85",default=follow.FOLLOW),
                  values=follow.MODES,state="readonly",width=12),"智能跟随保留顺序，严格按表不跳站，动态规划允许重排")
        ttk.Checkbutton(f,text="自动延长限时（预计用时 × 1.25 + 8 秒，至少保留基础限时）",
                        variable=self._var("LOOT_AUTO_TIME85","bool",True)).grid(row=14,column=0,columnspan=3,sticky="w")

        self.vars["HOME_PLATFORM"][0].trace_add("write", lambda *a: self.root.after_idle(self._fixed_pos_refresh))
        self.v_home_x.trace_add("write", lambda *a: self.root.after_idle(self._fixed_pos_refresh))

    def _fixed_pos_refresh(self):
        if not hasattr(self, "lbl_fixed_pos"):
            return
        try:
            hp = self.vars["HOME_PLATFORM"][0].get()
        except tk.TclError:
            hp = None
        hx = self.v_home_x.get().strip()
        self.lbl_fixed_pos.config(text=f"定点：P{hp}　" + (f"x={hx}" if hx else "（平台中间）"))

    # ---------------- 🧭 平台巡逻 ----------------
    def _tab_full_patrol(self, nb):
        page = self._tab(nb, "全图巡逻")
        self._mode_head(page, "full", "左键打开地图编辑中心，右键设置停留，滚轮缩放，Shift 拖选单平台范围，Ctrl 点击避让。按怪量顺序刷忽略秒数，怪多优先可跳站。两项都关则按原路线计时。")
        box = self._msec(page, 1, "巡逻路线")
        box.columnconfigure(0, weight=3)
        box.columnconfigure(1, weight=1)
        layers = ttk.Frame(box)
        layers.grid(row=0, column=0, columnspan=3, sticky="w", padx=4, pady=4)
        self.v_bench25=tk.BooleanVar(value=False)
        ttk.Checkbutton(layers,text="下次仅跑路线（15分钟）",variable=self.v_bench25).pack(side=tk.RIGHT,padx=6)
        ttk.Button(layers,text="分层选站",command=self._layer_loop).pack(side=tk.LEFT)
        self.density25=self._var("DENSITY_ORDER","bool",False)
        smart25=self._var("SMART_PATROL","bool",False)
        hybrid=self._var("HYBRID_LOOP85","bool",False)

        def change(mode,other):
            hybrid.set(False)
            if mode.get():other.set(False)
            self._full_route_refresh()
        for title,mode,other in [("按怪量顺序刷",self.density25,smart25),("怪多优先",smart25,self.density25)]:
            ttk.Checkbutton(layers,text=title,variable=mode,command=lambda v=mode,o=other:change(v,o)).pack(side=tk.LEFT,padx=5)
        ttk.Label(box, text="点地图打开编辑中心 · 拖动右侧列表换序").grid(
            row=5, column=0, sticky="w", padx=4)
        self.full_route_platform = ttk.Combobox(box, state="readonly", width=9)
        self.full_route_platform.grid(row=5, column=1, sticky="ew", padx=4)
        ttk.Button(box, text="添加平台", command=self._full_route_add).grid(row=5, column=2, padx=4)
        self.full_route_canvas = tk.Canvas(box, height=322, width=320, bg=C["field"],
                                          highlightthickness=0, cursor="crosshair")
        self.full_route_canvas.grid(row=1, column=0, sticky="nsew", padx=4, pady=6)
        self.full_route_canvas.bind("<Configure>", lambda event: self._full_route_draw())
        from 地图与寻路.地图编辑器 import launch
        self.full_route_canvas.bind("<Button-1>", lambda _:launch(self))
        self.full_route_canvas.bind("<Button-3>",self._full_route_click)
        self.full_route_canvas.bind("<MouseWheel>",self._zoom45)
        import 界面组件.桌面工作流 as desktop50
        desktop50.bind_map(self)
        self.full_route_canvas.bind("<Control-Button-1>",lambda e:desktop50.exclude(self,e))
        listing = ttk.Frame(box)
        self.parts60=(page,box,listing,layers,smart25)
        listing.grid(row=1, column=1, columnspan=2, sticky="nsew", padx=4, pady=6)
        from 地图与寻路.路线预览 import COLORS
        legend=ttk.Frame(listing)
        legend.pack(side="bottom",fill="x",pady=4)
        for n,(label,color) in enumerate(COLORS.items()):
            ttk.Label(legend,text="━ "+label,foreground=color).grid(row=n//3,column=n%3,sticky="w",padx=2)
        ttk.Label(legend,text="┄ 回程").grid(row=1,column=2,sticky="w")
        self.route_detail=ttk.Label(listing,wraplength=185,justify="left")
        self.route_detail.pack(side="bottom",fill="x",pady=5)
        scroll = ttk.Scrollbar(listing, orient="vertical")
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.full_route_list = tk.Listbox(listing, width=18, exportselection=False, yscrollcommand=scroll.set,
                                          bg=C["field"], fg=C["fg"])
        self.full_route_list.pack(fill=tk.BOTH, expand=True)
        scroll.configure(command=self.full_route_list.yview)
        self.full_route_list.bind("<ButtonPress-1>", self._full_route_drag_start)
        self.full_route_list.bind("<ButtonRelease-1>", self._full_route_drag_end)
        self.full_route_list.bind("<<ListboxSelect>>", lambda event: self._full_route_draw())
        row = ttk.Frame(box)
        row.grid(row=2, column=0, columnspan=3, sticky="w")
        for label, action in (("用当前位置", lambda: self._full_route_add(here=True)),
                              ("上移", lambda: self._full_route_edit(-1)),
                              ("下移", lambda: self._full_route_edit(1)),
                              ("删除", lambda: self._full_route_edit(0)),
                              ("填入自动路线", self._full_route_generate)):
            ttk.Button(row, text=label, command=action).pack(side=tk.LEFT, padx=3)
        timing = ttk.Frame(box)
        timing.grid(row=4, column=0, columnspan=3, sticky="w", padx=4, pady=3)
        from 界面组件.桌面工具 import track
        for title,step in [('撤销',-1),('重做',1)]:
            ttk.Button(timing,text=title,width=6,command=lambda n=step:track(self,n)).pack(side=tk.LEFT,padx=2)
        ttk.Button(timing, text="设置本站停留秒数", command=self._full_route_set_time).pack(side=tk.LEFT)
        ttk.Label(timing, text="  选右侧站点后设置，留空沿用原规则。", foreground=C["muted"]).pack(side=tk.LEFT)
        self.full_route_hint = ttk.Label(box, foreground=C["muted"])
        self.full_route_hint.grid(row=3, column=0, columnspan=2, sticky="w", padx=4, pady=5)
        import 地图与寻路.地形分析 as astra_terrain,地图与寻路.地图编辑器 as atlas_editor85
        ops=ttk.Frame(box)
        ops.grid(row=3,column=2,sticky="e",padx=4)
        ttk.Button(ops,text="平台用途",command=lambda:atlas_editor85.launch(self,tab=1)).pack(side="left")
        ttk.Button(ops,text="移动状态图",command=lambda:astra_terrain.show(self)).pack(side="left",padx=3)
        ttk.Button(ops,text="路线体检",command=self._audit_full_route).pack(side="left")

    def _full_route_times(self, key, route):
        times = self.full_patrol_dwells.setdefault(key, [None] * len(route))
        if len(times) != len(route):
            times[:] = [None] * len(route)
        return times

    def _full_route_dump_times(self):
        from 地图与寻路.路线收益 import valid_plan
        result = {}
        for key, route in self.full_patrol_routes.items():
            times = self.full_patrol_dwells.get(key, [])
            guide=valid_plan(getattr(self,'route_guides85',{}).get(key),route)
            if len(times) == len(route) and (guide or any(t is not None for t in times)):
                result[key] = {"route": list(route), "seconds": list(times)}
                if guide:result[key]['guide85']=guide
        return result

    def _full_route_set_time(self):
        selected = self.full_route_list.curselection()
        if not selected or self.md is None:
            return messagebox.showinfo("本站停留", "请先在右侧列表选中一个站点。")
        key = str(self.md.id)
        route = self.full_patrol_routes.get(key, [])
        index = selected[0]
        if not 0 <= index < len(route):
            return
        times = self._full_route_times(key, route)
        current = times[index]
        value = simpledialog.askstring(
            "本站停留", f"第 {index + 1} 站 · P{route[index]} 到站停留秒数（0.1–3600）\n"
            "留空恢复原规则。计时包含暂停，换站等当前动作结束；中断优先。",
            initialvalue="" if current is None else str(current), parent=self.root)
        if value is None:
            return
        try:
            seconds = float(value.strip()) if value.strip() else None
            if seconds is not None and not 0.1 <= seconds <= 3600:
                raise ValueError
        except ValueError:
            return messagebox.showerror("本站停留", "请填 0.1 至 3600 之间的秒数，或留空。")
        if self.md is None or str(self.md.id) != key or self.full_patrol_routes.get(key) is not route:
            return
        times[index] = seconds
        self.dirty = True
        self._full_route_refresh(index)

    def _full_route_refresh(self, selected=None):
        if hasattr(self,'tools24'):
            from 界面组件.桌面工具 import track
            track(self)
        if not hasattr(self, "full_route_list"):
            return
        md = getattr(self, "md", None)
        self.full_route_platform["values"] = tuple(f"P{p.id}" for p in md.platforms) if md else ()
        if self.full_route_platform.get() not in self.full_route_platform["values"]:
            self.full_route_platform.set("")
        self.full_route_list.delete(0, tk.END)
        route = getattr(self, "full_patrol_routes", {}).get(str(md.id), []) if md else []
        times = self._full_route_times(str(md.id), route) if route else []
        for index, (pid, seconds) in enumerate(zip(route, times), 1):
            label = "" if seconds is None else f" · {seconds:g} 秒"
            if getattr(self,"density25",None) and self.density25.get():label=" · 按怪量"
            self.full_route_list.insert(tk.END, f"{index}. P{pid}{label}")
        if selected is not None and 0 <= selected < len(route):
            self.full_route_list.selection_set(selected)
            self.full_route_list.see(selected)
        self.full_route_hint.config(text=f"{len(route)} 个手动站点" if route else
                                    "当前地图将使用自动路线" if md else "请先载入地图")
        self._full_route_draw()

    def _full_route_draw(self):
        canvas = self.full_route_canvas
        if hasattr(self,'sync60'):
            self.sync60()
            self.zoom_label60.set(f"{getattr(self,'zoom45',1):.0%}")
            self.health60.config(text="等待路线",foreground=C["muted"])
        canvas.delete("all")
        self._full_route_transform = None
        md = getattr(self, "md", None)
        if md is None or not md.platforms or canvas.winfo_width() < 24:
            return
        cached = getattr(self, "_full_route_topo", None)
        if cached is None or cached[0] is not md:
            self.zoom45=1;self.pan45=(0,0)
            img, (wx, wy, scale) = md.render_topology(0.35, show_minimap=True, return_origin=True)
            cached = self._full_route_topo = (md, Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)), wx, wy, scale)
        _, image, wx, wy, scale = cached
        width, height = canvas.winfo_width(), canvas.winfo_height()
        zoom = min((width - 16) / image.width, (height - 16) / image.height)
        if zoom <= 0:
            return
        zoom*=getattr(self,"zoom45",1)
        iw, ih = max(1, round(image.width * zoom)), max(1, round(image.height * zoom))
        x0, y0 = (width - iw) / 2, (height - ih) / 2
        dx,dy=getattr(self,"pan45",(0,0))
        x0+=dx;y0+=dy
        self._full_route_photo = ImageTk.PhotoImage(image.resize((iw, ih), Image.Resampling.LANCZOS))
        canvas.create_image(x0, y0, image=self._full_route_photo, anchor="nw")
        sx, sy = scale * iw / image.width, scale * ih / image.height
        self._full_route_transform = (x0, y0, wx, wy, sx, sy)
        route = getattr(self, "full_patrol_routes", {}).get(str(md.id), [])
        platforms = {p.id: p for p in md.platforms}
        for pid in getattr(md,"avoid50",()):
            p=platforms.get(pid)
            if p:
                x=x0+(p.center_x-wx)*sx;y=y0+(p.surface_y_at(p.center_x)-wy)*sy
                canvas.create_text(x,y-9,text="✕",fill="#ff625d")
        marks = {}
        for i, pid in enumerate(route, 1):
            p = platforms.get(pid)
            if p is None:
                continue
            x = x0 + (p.center_x - wx) * sx
            y = y0 + (p.surface_y_at(p.center_x) - wy) * sy
            marks.setdefault(pid, (x, y, []))[2].append(str(i))
        from 地图与寻路.寻路层 import NavGraph
        import 地图与寻路.路线预览 as route_preview
        selected = self.full_route_list.curselection()
        idx=selected[0] if selected and selected[0]<len(route) else 0
        if route:
            ph=bot.physics(md)
            tele=bot.teleport_skill()
            signature=(id(md),tuple(route),frozenset(getattr(md,"avoid50",())),str(ph),str(tele),bot.EXIT_ABOVE,bot.LAYER_COST)
            if getattr(self,"_preview_signature",None)!=signature:
                from 地图与寻路.平台分析 import preview
                graph=NavGraph(preview(md),ph,bot.EXIT_ABOVE,layer_cost=float(bot.LAYER_COST),tele=tele)
                self._preview_legs=route_preview.plan(graph,route)
                self._preview_signature=signature
            legs=self._preview_legs
            route_preview.draw(canvas,legs,lambda x,y:(x0+(x-wx)*sx,y0+(y-wy)*sy),idx)
            missing=[detail for _,detail in legs if "未找到路径" in detail]
            if hasattr(self,'health60'):
                self.health60.config(text=f"⚠ {len(missing)} 段未连通" if missing else ("✓ 路线连通" if len(route)>1 else "单站巡逻"),
                                     foreground="#ffb657" if missing else "#60e5c2")
            label="回程" if idx==len(route)-1 and len(route)>1 else "本站"
            detail=label+"预览 · "+legs[idx][1]
            if missing and missing[0]!=legs[idx][1]: detail+="\n⚠ "+missing[0]
            self.route_detail.config(text=detail)
        else:
            self.route_detail.config(text="添加站点后显示路径")
        active = route[selected[0]] if selected and selected[0] < len(route) else None
        for pid, (x, y, numbers) in marks.items():
            color="#ffe17a" if pid==active else "#60e5c2"
            r=max(10,5*len("/".join(numbers))+4)
            canvas.create_oval(x-r,y-23,x+r,y-3,outline=color,width=2,fill="#102429")
            canvas.create_text(x, y - 13, text="/".join(numbers), fill=color,
                               font=("Microsoft YaHei UI", 9, "bold"))

    def _zoom45(self,event):
        old=getattr(self,'zoom45',1)
        self.zoom45=max(1,min(4,old*(1.2 if event.delta>0 else 1/1.2)))
        if self.zoom45==1:self.pan45=(0,0)
        else:
            c=self.full_route_canvas
            self.pan45=tuple(x-(x-p)*self.zoom45/old for x,p in zip((event.x-c.winfo_width()/2,event.y-c.winfo_height()/2),getattr(self,'pan45',(0,0))))
        self._full_route_draw()

    def _full_route_click(self, event):
        transform = self._full_route_transform
        if transform is None:
            return
        x0, y0, wx, wy, sx, sy = transform
        x = wx + (event.x - x0) / sx
        y = wy + (event.y - y0) / sy
        def distance(platform):
            px = min(max(x, platform.x_min), platform.x_max)
            return ((x - px) * sx) ** 2 + ((y - platform.surface_y_at(px)) * sy) ** 2
        platform = min(self.md.platforms, key=distance)
        if distance(platform) <= 12 ** 2:
            route=self.full_patrol_routes.get(str(self.md.id),[])
            if platform.id in getattr(self.md,"avoid50",()) and platform.id not in route:
                return messagebox.showinfo("避让平台","Ctrl 点击取消避让后再添加。")
            if platform.id in route:
                self._full_route_refresh(route.index(platform.id))
                if getattr(event,'num',1)==3:self._full_route_set_time()
                else:self._full_route_edit(0)
            elif getattr(event,'num',1)==1:self._full_route_add(pid=platform.id)

    def _full_route_drag_start(self, event):
        listing = self.full_route_list
        index = listing.nearest(event.y)
        bounds = listing.bbox(index)
        self._full_route_drag = index if bounds and bounds[1] <= event.y < bounds[1] + bounds[3] else None

    def _full_route_drag_end(self, event):
        index = getattr(self, "_full_route_drag", None)
        self._full_route_drag = None
        if index is None or self.md is None:
            return
        route = self.full_patrol_routes.get(str(self.md.id), [])
        target = self.full_route_list.nearest(event.y)
        if index != target and 0 <= min(index, target) <= max(index, target) < len(route):
            times = self._full_route_times(str(self.md.id), route)
            times.insert(target, times.pop(index))
            route.insert(target, route.pop(index))
            self._full_route_refresh(target)

    def _full_route_add(self, here=False, pid=None):
        if self.md is None:
            return
        if here:
            st = self._cur_pos("全图巡逻")
            if st is None or st.on_ladder or st.platform is None:
                return
            pid = st.pid
        elif pid is None:
            value = self.full_route_platform.get()
            if not value:
                return
            pid = int(value[1:])
        route = self.full_patrol_routes.setdefault(str(self.md.id), [])
        self._full_route_times(str(self.md.id), route).append(None)
        route.append(pid)
        self._full_route_refresh(len(route) - 1)

    def _full_route_edit(self, delta):
        selected = self.full_route_list.curselection()
        if not selected or self.md is None:
            return
        route = self.full_patrol_routes.get(str(self.md.id), [])
        index = selected[0]
        if not 0 <= index < len(route):
            return
        times = self._full_route_times(str(self.md.id), route)
        if delta == 0:
            del times[index]
            del route[index]
            index = min(index, len(route) - 1)
        elif 0 <= index + delta < len(route):
            times[index], times[index + delta] = times[index + delta], times[index]
            route[index], route[index + delta] = route[index + delta], route[index]
            index += delta
        self._full_route_refresh(index)

    def _audit_full_route(self):
        if self.md is None:
            return messagebox.showinfo("路线体检","请先加载地图")
        import 配置与维护.启动体检 as astra_checks
        route = getattr(self,"full_patrol_routes",{}).get(str(self.md.id),[])
        try:
            from 地图与寻路.平台分析 import preview,station
            md=preview(self.md)
            skipped=[i for i in route if not station(md,i)]
            lines=astra_checks.audit(md,[i for i in route if i not in skipped],details=True)
            if skipped:lines=['不作战斗站 '+', '.join('P'+str(i) for i in skipped),*lines]
        except Exception as err:
            return messagebox.showerror("路线体检",str(err))
        astra_checks.report(self.root,"路线体检 · 含返回首站",["按平台中心和已生效参数估算，不改变路线。",*lines])

    def _layer_loop(self):
        from 战斗与巡逻.巡逻分层 import layers_for,compile_loop
        from 地图与寻路.寻路层 import NavGraph
        md=self.md
        if not md:
            messagebox.showinfo("分层巡逻","请先载入地图。")
            return
        key=str(md.id)
        old=self.full_patrol_routes.get(key,[])
        groups=layers_for(md,old,self.full_patrol_dwells.get(key,[]))
        if not groups:
            messagebox.showinfo("分层巡逻","未找到适合站立的平台，请用地图手动加站。")
            return
        win=tk.Toplevel(self.full_route_canvas)
        win.title(f"分层巡逻 · {md.name}  {key}")
        win.transient(self.full_route_canvas.winfo_toplevel())
        win.geometry("640x470")
        win.configure(bg=C["bg"])
        ttk.Label(win,text="从上往下编号。按怪量时只选层，定时模式下同层秒数平分。").pack(anchor="w",padx=12,pady=10)
        rows=[]
        bar=ttk.Frame(win)
        bar.pack(side="bottom",fill="x",padx=10,pady=10)
        area=ttk.Frame(win)
        area.pack(fill="both",expand=True,padx=10)
        canvas=tk.Canvas(area,bg=C["bg"],highlightthickness=0)
        scroll=ttk.Scrollbar(area,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        canvas.pack(fill="both",expand=True)
        table=ttk.Frame(canvas)
        item=canvas.create_window(0,0,anchor="nw",window=table)
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(item,width=e.width))
        table.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        win.bind("<MouseWheel>",lambda e:canvas.yview_scroll(-int(e.delta/120),"units"))
        def move(row,delta):
            i=rows.index(row)
            j=i+delta
            if not 0<=j<len(rows):return
            rows[i],rows[j]=rows[j],rows[i]
            for idx,r in enumerate(rows):r[0].grid(row=idx,column=0,sticky="ew")
        table.columnconfigure(0,weight=1)
        for layer,ids,spawn,checked,seconds in groups:
            f=ttk.Frame(table)
            f.grid(row=len(rows),column=0,sticky="ew",pady=4)
            enabled=tk.BooleanVar(win,value=checked)
            secs=tk.StringVar(win,value=f"{seconds:g}")
            row=(f,ids,enabled,secs,spawn)
            rows.append(row)
            f.columnconfigure(1,weight=1)
            ttk.Checkbutton(f,text=f"第 {layer} 层",variable=enabled).grid(row=0,column=0)
            title="  ".join(f"P{x}" for x in ids)
            ttk.Label(f,text=title if spawn else title+"  · 无刷怪点记录",wraplength=235).grid(row=0,column=1,sticky="w")
            if not self.density25.get():
                ttk.Spinbox(f,from_=1,to=3600,textvariable=secs,width=6).grid(row=0,column=2)
                ttk.Label(f,text=" 秒  ").grid(row=0,column=3)
            for col,(label,delta) in enumerate([("↑",-1),("↓",1)],4):
                ttk.Button(f,text=label,width=3,command=lambda r=row,d=delta:move(r,d)).grid(row=0,column=col,padx=2)
        def apply():
            if self.md is not md:
                win.destroy()
                return
            try:
                route,times=compile_loop([(ids,v.get()) for _,ids,on,v,_ in rows if on.get()],
                                         NavGraph(md,bot.physics(),bot.EXIT_ABOVE))
            except ValueError as exc:
                messagebox.showwarning("分层巡逻",str(exc),parent=win)
                return
            if old and not messagebox.askyesno("替换本图路线","用以下循环替换当前地图的路线？\n"+" → ".join(f"P{p}" for p in route),parent=win):return
            self.full_patrol_routes[key]=route
            self.full_patrol_dwells[key]=times
            self._set_mode("full")
            self._full_route_refresh(0)
            self.full_route_hint.config(text=f"已生成 {len(route)} 站循环，请保存设置")
            win.destroy()
        def select_spawns():
            for _,_,enabled,_,spawn in rows:enabled.set(spawn)
        ttk.Button(bar,text="只选刷怪平台",command=select_spawns).pack(side="left")
        ttk.Button(bar,text="生成循环路线",command=apply).pack(side="right")
        ttk.Button(bar,text="取消",command=win.destroy).pack(side="right",padx=5)
        win.grab_set()

    def _full_route_generate(self):
        from 地图与寻路.地图编辑器 import launch
        editor=launch(self)
        if (getattr(editor,'source',None) is self.md and hasattr(editor,'generate')
                and editor.owner==editor.identity() and editor.mode_key=='full' and editor.tab==0):
            return editor.generate()

    def _tab_platform(self, nb):
        page = self._tab(nb, "平台巡逻")
        self._mode_head(page, "platform", "只在一个平台上巡逻：范围内来回走、看到怪就打，被撞下去会自己回来。"
                                          "适合怪分布在一整层的图。")
        g = self._msec(page, 1, "① 平台与范围")
        self._var("PLAT_PLATFORM", "optint", "")
        self.v_plat_disp = tk.StringVar()
        self.cmb_plat = ttk.Combobox(g, textvariable=self.v_plat_disp, state="readonly")
        self.cmb_plat.bind("<<ComboboxSelected>>", lambda e: self._plat_picked(self.cmb_plat))
        self._row(g, 0, "巡逻平台", self.cmb_plat)
        ttk.Button(g, text="用目前位置", command=lambda: self._plat_use_here("plat")).grid(row=0, column=2, sticky="e")
        for r, (k, lab, which, hint) in enumerate((("PLAT_X_MIN", "范围左界 x", "min", "空白＝平台左边安全线"),
                                                   ("PLAT_X_MAX", "范围右界 x", "max", "空白＝平台右边安全线"),
                                                   ("PLAT_X", "站位 x", "x", "anchor 打法站这里；空白＝范围中间")), start=1):
            fr = ttk.Frame(g)
            ttk.Entry(fr, textvariable=self._var(k, "optint", ""), width=8).pack(side=tk.LEFT)
            ttk.Button(fr, text="目前位置", command=lambda w=which: self._plat_use_here(w)).pack(side=tk.LEFT, padx=4)
            ttk.Button(fr, text="清除", width=5, command=lambda k_=k: self.vars[k_][0].set("")).pack(side=tk.LEFT)
            self._row(g, r, lab, fr, hint)
        self.lbl_plat_info = ttk.Label(g, text="", foreground=C["link"], wraplength=600)
        self.lbl_plat_info.grid(row=4, column=0, columnspan=3, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(g, text="F9：平台巡逻模式时，按 F9 会把『目前站的平台』设为巡逻平台。",
                  foreground=C["muted"]).grid(row=5, column=0, columnspan=3, sticky="w", padx=4)

        ttk.Checkbutton(g, text="仅锁定巡逻平台的怪物（同步过滤标框，掉落识别不变）",
                        variable=self._var("PLAT_ONLY_MOBS","bool",True)).grid(
                            row=6,column=0,columnspan=3,sticky="w",padx=4,pady=5)
        self._build_attack_block(page, 2, "platform", "② 技能（平台巡逻自己一套）")

        s = self._msec(page, 12, "③ 攻击与追怪策略")
        self._fight_rows(s, "PLAT_", 0)

        o = self._msec(page, 13, "④ 巡逻选项")
        ttk.Label(o, text="平台巡逻由宠物捡物", foreground=C["muted"]).grid(row=0, column=0, columnspan=3, sticky="w", padx=4)
        ttk.Checkbutton(o, text="被撞下去、回巡逻平台的路上不放技能（越快回去越好）",
                        variable=self._var("PLAT_RETURN_NO_FIGHT", "bool", True)).grid(row=1, column=0, columnspan=3,
                                                                                     sticky="w", padx=4)
        for k in ("PLAT_PLATFORM", "PLAT_X_MIN", "PLAT_X_MAX", "PLAT_X"):
            self.vars[k][0].trace_add("write", lambda *a: self.root.after_idle(self._plat_refresh))

    def _plat_values(self):
        md = getattr(self, "md", None)
        return [f"P{p.id}  x {p.x_min}~{p.x_max}  y={p.y}" for p in md.platforms] if md else []

    def _plat_picked(self, cmb):
        md = getattr(self, "md", None)
        i = cmb.current()
        if md is None or i < 0:
            return
        pid = md.platforms[i].id
        if str(self.vars["PLAT_PLATFORM"][0].get()) != str(pid):
            self.vars["PLAT_PLATFORM"][0].set(str(pid))
            for k in ("PLAT_X_MIN", "PLAT_X_MAX", "PLAT_X"):        # 换平台：范围、站位重设成整个平台
                self.vars[k][0].set("")
        self._set_mode("platform")

    def _plat_use_here(self, which, from_hotkey=False):
        st = self._cur_pos("平台巡逻", from_hotkey)
        if st is None:
            return
        v = self.vars
        before={k:v[k][0].get() for k in ("MODE","PLAT_STYLE","PLAT_PLATFORM","PLAT_X_MIN","PLAT_X_MAX","PLAT_X")}
        cur = str(v["PLAT_PLATFORM"][0].get())
        if which == "plat" or cur != str(st.platform.id):
            if cur != str(st.platform.id):
                for k in ("PLAT_X_MIN", "PLAT_X_MAX", "PLAT_X"):
                    v[k][0].set("")
            v["PLAT_PLATFORM"][0].set(str(st.platform.id))
        key = {"min": "PLAT_X_MIN", "max": "PLAT_X_MAX", "x": "PLAT_X"}.get(which)
        if key:
            v[key][0].set(str(int(st.x)))
        if self._set_mode("platform") is None:
            for k,val in before.items():v[k][0].set(val)
            self._quick_mode_view()
            return
        self.log(f"🧭 平台巡逻：P{st.platform.id}" + (f" {({'min': '左界', 'max': '右界', 'x': '站位'})[which]} x={st.x}"
                                                      if key else "") + "，已自动保存")

    def _plat_refresh(self):
        """巡逻平台的下拉选单、范围说明跟着设定更新。"""
        vals = self._plat_values()
        md = getattr(self, "md", None)
        raw = str(self.vars["PLAT_PLATFORM"][0].get()).strip() if "PLAT_PLATFORM" in self.vars else ""
        idx = -1
        if md is not None and raw:
            idx = next((i for i, p in enumerate(md.platforms) if str(p.id) == raw), -1)
        for cmb in (getattr(self, "cmb_plat", None), getattr(self, "q_plat", None)):
            if cmb is None:
                continue
            cmb["values"] = vals
            if idx >= 0:
                cmb.current(idx)
            else:
                cmb.set("")
        lab = getattr(self, "lbl_plat_info", None)
        txt = "还没选巡逻平台"
        if idx >= 0:
            p = md.platforms[idx]
            m = int(bot.WALK_SAFE_MARGIN) if p.x_max - p.x_min > bot.WALK_SAFE_MARGIN * 3 else 0
            g = lambda k: (str(self.vars[k][0].get()).strip() or None)
            a = g("PLAT_X_MIN") or f"{p.x_min + m}（安全线）"
            b = g("PLAT_X_MAX") or f"{p.x_max - m}（安全线）"
            x = g("PLAT_X") or "范围中间"
            txt = f"P{p.id}：在 x {a} ~ {b} 之间巡逻，站位 {x}"
        elif raw:
            txt = f"P{raw} 不在这张地图上，请重选"
        if lab is not None:
            lab.config(text=txt, foreground=C["link"] if idx >= 0 else C["orange_t"])
        ql = getattr(self, "q_plat_info", None)
        if ql is not None:
            ql.config(text=txt)

