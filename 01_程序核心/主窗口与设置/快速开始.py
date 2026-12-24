# -*- coding: utf-8 -*-
"""『快速开始』页：选地图、选模式、接花、开始前检查（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 地图与寻路.地图名称 import display_map_name


from 界面组件.主题设计 import ActionButton

class QuickMixin:

    # =============================================================
    # 快速开始：① 选地图 → ② 选模式 → ③ 检查 → 开始
    # =============================================================
    def _build_quick(self, f):
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=0)
        overview=ttk.Frame(f)
        overview.grid(row=0,column=0,sticky="ew",pady=(0,10))
        overview.columnconfigure(0,weight=1)
        plan=ttk.Frame(overview,style="Card.TFrame",padding=(12,8))
        plan.grid(row=0,column=0,sticky="ew")
        plan.columnconfigure(1,weight=1)
        self.q_heading85=ttk.Label(plan,text="01   选择方案",style="Card.TLabel")
        self.q_heading85.grid(row=0,column=0,sticky="w")
        self.q_plan=ttk.Combobox(plan,textvariable=self.v_plan,state="readonly",width=20)
        import 配置与维护.方案管理 as plans60
        plans60.bind_picker(self,self.q_plan)
        self.q_plan.grid(row=0,column=1,sticky="ew",padx=(8,0))
        self.q_plan.bind("<<ComboboxSelected>>",lambda e:self._quick_choose_plan())
        self.q_context=ttk.Label(plan,text="",style="CardMuted.TLabel",wraplength=420,justify="left")
        self.q_context.grid(row=1,column=0,columnspan=2,sticky="w",pady=(6,0))
        style=ttk.Style(f)
        style.configure("Summary85.TButton",anchor="w",padding=(12,8),font="AstraStrong")
        style.configure("Compact.Summary85.TButton",padding=(5,3),font="AstraSmall")
        style.map("Summary85.TButton",foreground=[("!disabled",C["cyan"])],
                  background=[("active",C["field"]),("!disabled",C["card"])])
        cards=ttk.Frame(overview)
        cards.grid(row=1,column=0,sticky="ew",pady=(8,2))
        self.q_summary=[]
        for i,title in enumerate(("运行环境","挂机地图","挂机模式")):
            cards.columnconfigure(i,weight=1,uniform="summary")
            button=ttk.Button(cards,text=title+"  ›",width=9,style="Summary85.TButton",
                              command=lambda j=i:self._goto_control("快速开始",(b0,b1,b2)[j]))
            button.grid(row=0,column=i,sticky="nsew",padx=(0 if i==0 else 4,0 if i==2 else 4))
            self.q_summary.append((button,title))
        status=ttk.Frame(overview,style="Card.TFrame",padding=(12,8))
        status.grid(row=2,column=0,sticky="ew",pady=(6,0))
        status.columnconfigure(0,weight=1)
        self.q_ready=ttk.Label(status,text="02   启动检查   等待检查",style="Card.TLabel")
        self.q_ready.grid(row=0,column=0,sticky="w")
        ttk.Button(status,text="全部检查",command=self._quick_show_checklist).grid(row=0,column=1,sticky="e")
        self.q_notice=ttk.Label(status,text="",style="CardMuted.TLabel",wraplength=420,justify="left")
        self.q_notice.grid(row=1,column=0,columnspan=2,sticky="w",pady=(3,0))
        action=ttk.Frame(overview,style="Card.TFrame",padding=(12,8))
        action.grid(row=3,column=0,sticky="ew",pady=(6,0))
        action.columnconfigure(0,weight=1)
        action_title=ttk.Label(action,text="03   预览或启动",style="Card.TLabel")
        action_title.grid(row=0,column=0,sticky="w")
        dry=ttk.Checkbutton(action,text="只看不按",variable=self.v_dry,style="Card.TCheckbutton")
        dry.grid(row=0,column=1,sticky="e")
        self.q_start=ActionButton(action,text="▶ 开始挂机",style="Blue.TButton",command=self.start_bot)
        self.q_start.grid(row=1,column=0,sticky="w",pady=(4,0))
        self.q_details_toggle=ttk.Button(action,text="展开详细设置",command=self._set_quick_details)
        self.q_details_toggle.grid(row=1,column=1,sticky="e",pady=(4,0))
        def fit_summary(event):
            width=max(160,event.width-32)
            if width==getattr(self,"_quick_wrap85",None):return
            self._quick_wrap85=width
            for label in (self.q_notice,self.q_context):
                label.configure(wraplength=width)
            tight=event.width<620*self._ui_scale85
            self._quick_dense85=tight and self._ui_scale85>=1.75
            if self._quick_dense85:
                self.q_context.grid_remove()
            else:
                self.q_context.grid()
            self._summary_text85()
            for card in (plan,status,action):
                card.configure(padding=(8,4) if tight else (12,8))
            for button,_ in self.q_summary:
                button.configure(style="Compact.Summary85.TButton" if tight else "Summary85.TButton")
            if tight and width>=305*self._ui_scale85:
                action_title.grid_remove()
                self.q_start.grid_configure(row=0)
                dry.grid_configure(column=1,padx=4)
                self.q_details_toggle.grid_configure(row=0,column=2)
            else:
                action_title.grid()
                self.q_start.grid_configure(row=1)
                dry.grid_configure(column=1,padx=0)
                self.q_details_toggle.grid_configure(row=1,column=1)
        overview.bind("<Configure>",fit_summary,add="+")
        self.q_details=details=ttk.Frame(f)
        details.keep_search=True
        details.grid(row=1,column=0,sticky="ew")
        details.grid_remove()
        details.columnconfigure(0,weight=1)

        def step(r, num, title, sub=None):
            h = ttk.Frame(details)
            h.grid(row=r, column=0, sticky="ew", pady=(14 if r else 2, 4))
            caption = ttk.Label(h, text=f"{num if num!='🌸' else '  '}  {title}", style="Step.TLabel")
            if num=='🌸':
                self._defer_symbol43(caption, f"{num}  {title}")
            caption.pack(side=tk.LEFT)
            if sub:
                ttk.Label(h, text=sub, foreground=C["muted"]).pack(side=tk.LEFT, padx=8)
            box = ttk.Frame(details, style="Card.TFrame", padding=10)
            box.grid(row=r + 1, column=0, sticky="ew")
            box.columnconfigure(1, weight=1)
            return box

        # ⓪ 游戏在哪台电脑
        b0 = step(0, "⓪", "游戏在哪台电脑")
        rm = self.vars["RUN_MODE"][0]
        rr = ttk.Frame(b0, style="Card.TFrame")
        rr.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(rr, text="本机（游戏在这台）", variable=rm, value="本机", style="Card.TRadiobutton").pack(
            side=tk.LEFT)
        ttk.Radiobutton(rr, text="双机（游戏在另一台，那台开『视觉系 Astra代理』）", variable=rm, value="双机",
                        style="Card.TRadiobutton").pack(side=tk.LEFT, padx=(12, 0))
        self.q_remote = ttk.Frame(b0, style="Card.TFrame")
        self.q_remote.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(self.q_remote, text="IP", style="Card.TLabel").pack(side=tk.LEFT)
        ttk.Entry(self.q_remote, textvariable=self.vars["REMOTE_HOST"][0], width=15).pack(side=tk.LEFT, padx=4)
        ttk.Label(self.q_remote, text="连线码", style="Card.TLabel").pack(side=tk.LEFT, padx=(6, 0))
        ttk.Entry(self.q_remote, textvariable=self.vars["REMOTE_TOKEN"][0], show="*", width=8).pack(side=tk.LEFT, padx=4)
        ttk.Button(self.q_remote, text="连线", command=self.test_remote).pack(side=tk.LEFT, padx=4)

        ttk.Label(b0, text="游戏窗口", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(8, 0))
        windows = ttk.Frame(b0, style="Card.TFrame")
        windows.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(8, 0))
        self.q_win = self._window_picker(windows, refresh_text="刷新窗口")

        # ① 地图
        b1 = step(2, "①", "选择挂机地图")
        self.q_maps = ttk.Combobox(b1, state="readonly", postcommand=self._refresh_local_maps)
        self.q_maps.grid(row=0, column=0, sticky="ew")
        ttk.Button(b1, text="从地图库选…", command=self.open_map_library).grid(row=0, column=1, sticky="e",
                                                                              padx=(6, 0))
        b1.columnconfigure(0, weight=1)
        b1.columnconfigure(1, weight=0)
        self.q_maps.bind("<<ComboboxSelected>>", lambda e: self._quick_pick_map())
        self.q_mapinfo = ttk.Label(b1, text="", style="CardMuted.TLabel", wraplength=390, justify="left")
        self.q_mapinfo.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        imp = ttk.Frame(b1, style="Card.TFrame")
        imp.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(imp, text="清单里没有？输入地图 ID：", style="CardMuted.TLabel").pack(side=tk.LEFT)
        self.q_import_id = tk.StringVar()
        ttk.Entry(imp, textvariable=self.q_import_id, width=11).pack(side=tk.LEFT, padx=4)
        ttk.Button(imp, text="汇入", command=self._quick_import).pack(side=tk.LEFT)

        # ② 模式
        b2 = step(4, "②", "选择挂机模式")
        mv = self.vars["MODE"][0]
        ttk.Radiobutton(b2, text="定点挂机", value="fixed", variable=mv, style="Mode.TRadiobutton",
                        command=self._quick_mode_changed).grid(row=0, column=0, sticky="w")
        ttk.Label(b2, text="站在一个位置打怪，被打下去会自己走回来", style="CardMuted.TLabel").grid(
            row=0, column=1, sticky="w")
        ttk.Radiobutton(b2, text="平台巡逻", value="platform", variable=mv, style="Mode.TRadiobutton",
                        command=lambda: self._set_mode("platform")).grid(row=1, column=0, sticky="w")
        ttk.Label(b2, text="在一个平台上来回巡逻打怪，被撞下去会自己回来", style="CardMuted.TLabel").grid(
            row=1, column=1, sticky="w")
        ttk.Radiobutton(b2, text="⚔  抢怪模式", value="grab", variable=mv, style="Mode.TRadiobutton",
                        command=self._quick_mode_changed).grid(row=3, column=0, sticky="w")
        ttk.Label(b2, text="站一个位置，算准怪物刷新时间提前放大招（龙咆哮 / 冰咆哮）", style="CardMuted.TLabel").grid(
            row=3, column=1, sticky="w")
        self.q_grab = ttk.Frame(b2, style="Card.TFrame")
        self.q_grab.columnconfigure(1, weight=1)
        ttk.Label(self.q_grab, text="抢怪平台", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.q_grab_platform = ttk.Combobox(self.q_grab, state="readonly")
        self.q_grab_platform.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.q_grab_platform.bind("<<ComboboxSelected>>",
                                  lambda e: self._quick_platform_picked(self.q_grab_platform.current(), "grab"))
        ttk.Button(self.q_grab, text="抢怪站位和技能参数", command=lambda: self.show_page("抢怪模式")).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # 定点的设定
        self.q_fixed = ttk.Frame(b2, style="Card.TFrame")
        self.q_fixed.columnconfigure(1, weight=1)
        ttk.Label(self.q_fixed, text="定点平台", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        self.q_home = ttk.Combobox(self.q_fixed, state="readonly")
        self.q_home.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.q_home.bind("<<ComboboxSelected>>", lambda e: self._quick_home_picked())
        ttk.Label(self.q_fixed, text="定点 X", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=3)
        hx = ttk.Frame(self.q_fixed, style="Card.TFrame")
        hx.grid(row=1, column=1, sticky="w", padx=(6, 0))
        ttk.Entry(hx, textvariable=self.v_home_x, width=8).pack(side=tk.LEFT)
        ttk.Button(hx, text="用目前位置", command=self.use_current_x).pack(side=tk.LEFT, padx=4)
        ttk.Label(self.q_fixed, text="最快：在游戏里站到想挂的位置，按 F9，平台和 X 会一起设好。",
                  style="CardMuted.TLabel", wraplength=380).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(self.q_fixed, text="补漏：定时全图捡（看到掉落物就去捡在『捡掉落物』页）",
                        variable=self.vars["LOOT_ENABLED"][0], style="Card.TCheckbutton").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Button(self.q_fixed, text="⚙ 定点挂机的详细参数", command=lambda: self.show_page("定点挂机")).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # 平台巡逻的设定
        self.q_platf = ttk.Frame(b2, style="Card.TFrame")
        self.q_platf.columnconfigure(1, weight=1)
        ttk.Label(self.q_platf, text="巡逻平台", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        self.q_plat = ttk.Combobox(self.q_platf, state="readonly")
        self.q_plat.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.q_plat.bind("<<ComboboxSelected>>", lambda e: self._plat_picked(self.q_plat))
        qp = ttk.Frame(self.q_platf, style="Card.TFrame")
        qp.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Button(qp, text="用目前位置", command=lambda: self._plat_use_here("plat")).pack(side=tk.LEFT)
        ttk.Button(qp, text="⚙ 范围、打法等详细参数", command=lambda: self.show_page("平台巡逻")).pack(
            side=tk.LEFT, padx=6)
        self.q_plat_info = ttk.Label(self.q_platf, text="", style="CardMuted.TLabel", wraplength=380)
        self.q_plat_info.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        ttk.Label(b2, text="平台图（点击平台编号选择）", style="Card.TLabel").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(8, 3))
        self.q_platform_map = tk.Canvas(b2, bg=C["field"], height=270, width=300, highlightthickness=0)
        self.q_platform_map.grid(row=6, column=0, columnspan=2, sticky="ew")
        self.q_platform_map.bind("<Configure>", self._quick_draw_platforms)
        for key in ("MODE", "HOME_PLATFORM", "PLAT_PLATFORM", "GR_HOME_PLATFORM"):
            self.vars[key][0].trace_add("write", lambda *_: self._queue_platform_draw())

        # 接花
        bf = step(6, "🌸", "接花（神圣祈祷）", "有死花帮你放花时用")
        ttk.Checkbutton(bf, text="启用接花：花快到期就走去死花旁边吃，吃完回来继续打",
                        variable=self._var("FLOWER_ENABLED", "bool", False), style="Card.TCheckbutton").grid(
            row=0, column=0, columnspan=4, sticky="w")
        fp = ttk.Frame(bf, style="Card.TFrame")
        fp.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(4, 2))
        ttk.Button(fp,text="地图选点",command=self.pick_flower_on_map).pack(side=tk.LEFT,padx=3)
        ttk.Button(fp, text="用当前位置", command=self.set_flower_point).pack(side=tk.LEFT)
        def preview_flower():
            from 地图与寻路.地图编辑器 import launch
            editor=launch(self,tab=5)
            if getattr(editor,'source',None) is self.md and hasattr(editor,'flower_path') and editor.owner==editor.identity():
                from 地图与寻路.地图预览 import home
                h=home(self,editor.graph)
                if h:editor.start.set('P'+str(h['p']))
                editor.flower_path()
        ttk.Button(fp,text='接花预览',command=preview_flower).pack(side=tk.LEFT)
        self.q_flower_pt = ttk.Label(fp, text="", style="CardMuted.TLabel")
        self.q_flower_pt.pack(side=tk.LEFT, padx=8)
        lvf = ttk.Frame(bf, style="Card.TFrame")
        lvf.grid(row=7, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Label(lvf, text="死花的神圣祈祷等级", style="Card.TLabel").pack(side=tk.LEFT)
        self.q_hs_lv = ttk.Combobox(lvf, state="readonly", width=12,
                                    values=[f"Lv.{i}（{bot.holy_symbol.duration(i)} 秒）" for i in range(30, 0, -1)])
        self.q_hs_lv.pack(side=tk.LEFT, padx=6)
        level=self._var("FLOWER_LEVEL","int",0)
        def pick_level(event):
            level.set(30-self.q_hs_lv.current())
            self.vars["FLOWER_DURATION"][0].set(bot.holy_symbol.duration(level.get()))
        self.q_hs_lv.bind("<<ComboboxSelected>>",pick_level)
        ttk.Checkbutton(bf,text="范围接花（优先原地或本层，向内预留 32 px）",
                        variable=self._var("FLOWER_RANGE","bool",True),
                        style="Card.TCheckbutton").grid(row=8,column=0,columnspan=4,sticky="w")
        ttk.Label(lvf, text="按等级填持续时间，可手调放花周期", style="CardMuted.TLabel").pack(side=tk.LEFT)
        ttk.Checkbutton(bf,text="自动估算出发时间（含换层、步行和爬绳）",
                        variable=self._var("FLOWER_AUTO","bool",True),style="Card.TCheckbutton").grid(row=9,column=0,columnspan=4,sticky="w")
        ttk.Label(bf,text="过点再等(秒)",style="Card.TLabel").grid(row=10,column=0,sticky="w")
        ttk.Spinbox(bf,from_=1,to=30,width=7,textvariable=self._var("FLOWER_GRACE","int",5)).grid(row=10,column=1,sticky="w",padx=6)
        ttk.Label(bf,text="错过预计放花时间后最多再等多久",style="CardMuted.TLabel").grid(row=10,column=2,sticky="w")
        for r_, (lab, key, d, lo, hi, hint) in enumerate((
                ("放花周期(秒)", "FLOWER_DURATION", 120, 30, 3600, "死花两次放花隔多久"),
                ("手动最少提前(秒)", "FLOWER_LEAD", 15, 1, 300, "关闭自动估算后生效，远途仍会提前"),
                ("到点最多等(秒)", "FLOWER_WAIT_MAX", 130, 5, 3600, "总等待上限，未校时最多试等 8 秒")), start=2):
            ttk.Label(bf, text=lab, style="Card.TLabel").grid(row=r_, column=0, sticky="w", pady=2)
            ttk.Spinbox(bf, from_=lo, to=hi, increment=1, width=7,
                        textvariable=self._var(key, "int", d)).grid(row=r_, column=1, sticky="w", padx=6)
            ttk.Label(bf, text=hint, style="CardMuted.TLabel").grid(row=r_, column=2, sticky="w")
        ttk.Checkbutton(bf, text="等花的时候继续放主技能", variable=self._var("FLOWER_ATTACK_WAIT", "bool", True),
                        style="Card.TCheckbutton").grid(row=5, column=0, columnspan=4, sticky="w")
        ttk.Label(bf, text="点地图选祭司位置，或站到祭司所在位置记录。紫框为技能范围，绿框为站位判定范围。自动选点还会避开边缘。"
                           "右上角 BUFF 列要看得到，程式靠花的图示判断有没有吃到。", style="CardMuted.TLabel",
                  wraplength=390, justify="left").grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))

        ttk.Checkbutton(bf,text="读取花图标秒数，连续帧校时（分钟阶段显示估算）",
                        variable=self._var("FLOWER_DIGITS60","bool",True),style="Card.TCheckbutton").grid(row=11,column=0,columnspan=4,sticky="w")
        ttk.Checkbutton(bf,text="单平台巡逻时允许跨层接花（默认关闭，接完返回）",
                        variable=self._var("FLOWER_CROSS62","bool",False),style="Card.TCheckbutton").grid(row=12,column=0,columnspan=4,sticky="w")
        # ③ 检查
        b3 = step(8,"✓","开始前检查","确认画面、人物和站位；首次建议只看不按")
        self.q_check_list=b3
        self.q_checks = []
        for i in range(15):
            lab = ttk.Label(b3, text="", style="Card.TLabel")
            lab.grid(row=i, column=0, columnspan=2, sticky="w", pady=1)
            btn = ttk.Button(b3, text="去设定", width=7)
            btn.grid(row=i, column=2, sticky="e", pady=1)
            self.q_checks.append((lab, btn))

        # 详细设置保留原选项，不在首屏重复。
        sf = step(10,"▸","迷你面板")
        ttk.Label(sf,text="默认保留主窗口，可在「更多 → 运行性能与启动偏好」开启自动迷你面板。",
                  foreground=C["link"],wraplength=410).grid(row=2,column=0,sticky="w",pady=4)
        md_ = ttk.Frame(sf)
        md_.grid(row=3, column=0, sticky="w")
        ttk.Label(md_, text="经典面板位置").pack(side=tk.LEFT)
        ttk.Combobox(md_, textvariable=self._var("MINI_DOCK", default="右侧"), values=["右侧", "下方"],
                     state="readonly", width=5).pack(side=tk.LEFT, padx=4)
        ttk.Label(md_, text="右侧显示曲线和日志，下方显示横条", foreground=C["muted"]).pack(side=tk.LEFT)
        vf_ = ttk.Frame(sf)
        vf_.grid(row=5, column=0, sticky="w")
        ttk.Checkbutton(vf_, text="经典面板上面显示", variable=self._var("MINI_SHOW_VIEW", "bool", True)).pack(side=tk.LEFT)
        ttk.Combobox(vf_, textvariable=self._var("MINI_VIEW_MODE", default="平台图"), values=["平台图", "游戏画面"],
                     state="readonly", width=8).pack(side=tk.LEFT, padx=4)
        ttk.Label(vf_, text="平台图：线条＋点，小也看得清；点一下就展开主视窗", foreground=C["muted"]).pack(side=tk.LEFT)
        ttk.Checkbutton(sf, text="横条模式下面也显示运行日志（最近 5 行）",
                        variable=self._var("MINI_SHOW_LOG", "bool", True)).grid(row=4, column=0, sticky="w")
        ttk.Label(details, text="其他细节（按键、技能、人物辨识、巡图路线…）在左边『设定选单』里，设一次就会记住。",
                  foreground=C["muted"], wraplength=400).grid(row=12, column=0, sticky="w", pady=(6, 0))
        self.vars["MODE"][0].trace_add("write", lambda *a: self.root.after_idle(self._quick_mode_view))
        self._quick_next = 0.0
        self._quick_mode_view()
        self.vars["RUN_MODE"][0].trace_add("write", lambda *a: self.root.after_idle(self._run_mode_changed))
        self._run_mode_view()

    def _summary_text85(self):
        dense=getattr(self,"_quick_dense85",False)
        heading="01   方案 · "+str(self.profile)[:6] if dense else "01   选择方案"
        if self.q_heading85.cget("text")!=heading:self.q_heading85.configure(text=heading)
        for (button,title),value in zip(self.q_summary,getattr(self,"_summary_values85",())):
            limit=8 if dense else 12
            text=title+"  ›\n"+(value if len(value)<=limit else value[:limit-1]+"…")
            if button.cget("text")!=text:button.configure(text=text)

    def _quick_choose_plan(self):
        self.switch_plan(self.v_plan.get())
        self._quick_next=0
        self._quick_update()

    def _set_quick_details(self,opened=None):
        details=self.q_details
        if opened is None:opened=not bool(details.winfo_manager())
        if opened:
            details.grid()
        else:
            from 界面组件.界面布局 import inside
            if inside(self.root.focus_get(),details):self.q_details_toggle.focus_set()
            details.grid_remove()
        self.q_details_toggle.configure(text="收起详细设置" if opened else "展开详细设置")
        if self._cur_page=="快速开始":
            self.root.after_idle(self._fit_settings_page)
            if not opened:
                self._page_scroll["快速开始"]=0
                self.page_canvas.yview_moveto(0)

    def _quick_show_checklist(self):
        self.show_page("快速开始")
        self.recheck85.pack_forget()
        self._set_quick_details(True)
        self._quick_next=0
        self._quick_update()
        self._goto_control("快速开始",self.q_check_list)

    def _run_mode_view(self):
        if self.vars["RUN_MODE"][0].get() == "双机":
            self.q_remote.grid()
        else:
            self.q_remote.grid_remove()

    def _run_mode_changed(self):
        """本机 ↔ 双机：存设定、关掉旧连线、重新开预览。"""
        var = self.vars["RUN_MODE"][0]
        mode = var.get()
        last = getattr(self, "_run_mode_last", mode)
        if mode == last:
            self._run_mode_view()
            return
        if self.mode == "bot":
            var.set(last)
            self._run_mode_view()
            messagebox.showinfo("运行方式", "挂机中不能切换，停止后再切。")
            return
        self._run_mode_view()
        if self.test_remote():
            self._run_mode_last = mode
            self.log(f"🖥 运行方式：{mode}" + ("" if mode == "本机" else f"（{self.vars['REMOTE_HOST'][0].get() or '还没填 IP'}）"))

        else:
            var.set(last)
            self._run_mode_view()

    def pick_flower_on_map(self):
        import 地图与寻路.地图拓扑 as astra_topo
        from PIL import Image,ImageTk
        md=self.md
        if not md or not md.platforms:
            messagebox.showinfo("地图选点","请先载入地图。")
            return
        lv=self.vars["FLOWER_LEVEL"][0].get()
        if not lv:
            messagebox.showinfo("地图选点","请先选择祭司的神圣祈祷等级。")
            return
        w=tk.Toplevel(self.q_flower_pt)
        w.title(f"祭司位置 · {md.name} · 神圣祈祷 Lv.{lv}")
        w.transient(self.q_flower_pt.winfo_toplevel())
        w.geometry(f"{min(920,w.winfo_screenwidth()-60)}x{min(720,w.winfo_screenheight()-100)}")
        w.configure(bg=C["bg"])
        bar=ttk.Frame(w)
        bar.pack(fill="x",padx=10,pady=8)
        mode=tk.StringVar(w,value="自动")
        for name in ("自动","平台","绳梯"):
            ttk.Radiobutton(bar,text=name,value=name,variable=mode).pack(side="left",padx=4)
        ttk.Label(bar,text="点祭司脚下或绳梯高度 · 滚轮缩放 · 右键拖动 · 紫框技能范围 · 绿框站位判定").pack(side="left",padx=8)
        bottom=ttk.Frame(w)
        bottom.pack(side="bottom",fill="x",padx=10,pady=8)
        info=ttk.Label(bottom,text="点击地图选择位置")
        info.pack(side="left")
        cv=tk.Canvas(w,bg=C["field"],highlightthickness=0,cursor="crosshair")
        cv.pack(fill="both",expand=True,padx=10)
        point=getattr(self,"flower_point",None)
        if not bot.holy_symbol.valid(md,point):point=None
        view=[1,0,0]
        def render(event=None):
            size=(cv.winfo_width(),cv.winfo_height())
            if min(size)<20:return
            z=bot.holy_symbol.zone(md,point,lv)
            rgb,*_,cv.origin=astra_topo.draw(md,size,view,True,None,[],(),None,False,hs_zone=z)
            cv.photo=ImageTk.PhotoImage(Image.fromarray(rgb),master=cv)
            cv.delete("all")
            cv.create_image(0,0,anchor="nw",image=cv.photo)
            if z:
                ox,oy,k=cv.origin
                x,y=(z.x-ox)*k,(z.y-oy)*k
                cv.create_oval(x-6,y-6,x+6,y+6,outline="white",width=2,fill="#aa48c4")
                label=f"L{point['rope']}" if point.get('rope') else f"P{point['p']}"
                info.config(text=f"{label}   X {z.x}   Y {z.y:.0f}    Lv.{lv}  范围 {2*z.rx} × {2*z.ry}    站位 {2*z.rx-64} × {2*z.ry-64}")
            else:info.config(text="请点在平台或绳梯上")
            save.config(state="normal" if z else "disabled")
        def select(e):
            nonlocal point
            point=bot.holy_symbol.pick_anchor(md,cv.origin,e.x,e.y,mode.get())
            render()
        def zoom(e):
            factor=max(1,min(8,view[0]*(1.25 if e.delta>0 else .8)))/view[0]
            for i,d in enumerate((e.x-cv.winfo_width()/2,e.y-cv.winfo_height()/2),1):
                view[i]=(view[i]-d)*factor+d
            view[0]*=factor
            if view[0]==1:view[1:]=[0,0]
            render()
        def pan(e):
            x,y=cv.drag
            view[1]+=e.x-x
            view[2]+=e.y-y
            cv.drag=e.x,e.y
            render()
        def apply():
            if self.md is not md or not point:return
            self.flower_point=point
            self.vars["FLOWER_RANGE"][0].set(True)
            self.save_config(quiet=True)
            self.log(f"🌸 地图选定祭司位置 {point}")
            w.destroy()
        save=ttk.Button(bottom,text="保存祭司位置",command=apply,state="disabled")
        save.pack(side="right")
        ttk.Button(bottom,text="取消",command=w.destroy).pack(side="right",padx=6)
        cv.bind("<Configure>",render)
        cv.bind("<Button-1>",select)
        cv.bind("<MouseWheel>",zoom)
        cv.bind("<Button-3>",lambda e:setattr(cv,"drag",(e.x,e.y)))
        cv.bind("<B3-Motion>",pan)
        w.grab_set()

    def set_flower_point(self):
        st=self._cur_pos("接花点",rope=True)
        if st is None:return
        prev=getattr(self,"flower_point",None),self.vars["FLOWER_RANGE"][0].get()
        if st.on_ladder:
            if not st.ladder:
                messagebox.showinfo("接花点","尚未识别绳梯，请稍后再试。")
                return
            self.vars["FLOWER_RANGE"][0].set(True)
            self.flower_point=dict(p=None,rope=st.ladder.id,x=int(st.ladder.x),y=int(st.y),map=str(self.md.id))
        else:
            self.flower_point=dict(p=st.pid,x=int(st.x),map=str(self.md.id))
        if self.save_config(quiet=True) is None:
            self.flower_point=prev[0]
            self.vars["FLOWER_RANGE"][0].set(prev[1])
            return
        self.log(f"🌸 祭司位置已记录 {self.flower_point}")

    def _quick_mode_view(self):
        if not hasattr(self, "q_fixed"):
            return
        mode = self.vars["MODE"][0].get()
        frames = {"fixed": self.q_fixed, "grab": self.q_grab, "platform": self.q_platf}
        for m, fr in frames.items():
            if m == (mode if mode in frames else "fixed"):
                fr.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            else:
                fr.grid_remove()
        self._mode_to_combo()
        if hasattr(self, "_mode_heads_refresh"):
            self._mode_heads_refresh()
        if mode == "platform" and hasattr(self, "_plat_refresh"):
            self._plat_refresh()

    def _quick_mode_changed(self):
        self._quick_mode_view()
        self.log(f"模式：{MODE_NAMES.get(self.vars['MODE'][0].get())}")
        return self.save_config(quiet=True)

    def _quick_pick_map(self):
        i = self.q_maps.current()
        if i < 0:
            return
        self.cmb_maps.current(i)
        self._pick_local_map()

    def _select_map_file(self, fn):
        self._refresh_local_maps()
        for i, (f_, _) in enumerate(self._maps_cache):
            if f_ == fn:
                self.cmb_maps.current(i)
                self._pick_local_map()
                return

    def _queue_platform_draw(self):
        if getattr(self, "_platform_draw_pending", False):
            return
        self._platform_draw_pending = True
        self.root.after_idle(self._quick_draw_platforms)

    def _quick_draw_platforms(self, _event=None):
        self._platform_draw_pending = False
        canvas = self.q_platform_map
        canvas.delete("all")
        self._quick_minimap_image = None
        md = self.md
        if md is None or not md.platforms:
            self.q_grab_platform["values"] = ()
            self.q_grab_platform.set("")
            canvas.create_text(12, 12, anchor="nw", text="请先选择地图", fill=C["muted"])
            return

        mode = self.vars["MODE"][0].get()
        grab_pid = self.vars["GR_HOME_PLATFORM"][0].get()
        home_pid = self.vars["HOME_PLATFORM"][0].get()
        selected = {"fixed": home_pid, "platform": self.vars["PLAT_PLATFORM"][0].get(),
                    "grab": grab_pid or home_pid}.get(mode)
        vals = self._plat_values()
        self.q_grab_platform["values"] = vals
        grab_index = next((i for i, p in enumerate(md.platforms) if str(p.id) == str(grab_pid)), None)
        if grab_index is None:
            self.q_grab_platform.set(f"沿用定点平台 P{home_pid}" if not grab_pid else "请选择本图平台")
        else:
            self.q_grab_platform.current(grab_index)

        left = min(p.x_min for p in md.platforms)
        right = max(p.x_max for p in md.platforms)
        ys = [y for p in md.platforms for seg in p.segments for y in (seg["y1"], seg["y2"])]
        top, bottom = min(ys), max(ys)
        if md.canvas is not None:
            left, top = min(left, -md.center_x), min(top, -md.center_y)
            right, bottom = max(right, md.world_w - md.center_x), max(bottom, md.world_h - md.center_y)
        width, height = max(80, canvas.winfo_width()), max(80, canvas.winfo_height())
        scale = min((width - 44) / max(1, right - left), (height - 48) / max(1, bottom - top))
        x0 = (width - (right - left) * scale) / 2
        y0 = (height - (bottom - top) * scale) / 2
        def xy(x, y):
            return x0 + (x - left) * scale, y0 + (y - top) * scale

        if md.canvas is not None:
            bg = np.full((height, width, 3), (37, 24, 17), np.uint8)
            md.paint_minimap(bg, *xy(0, 0), scale)
            self._quick_minimap_image = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB)), master=canvas)
            canvas.create_image(0, 0, anchor="nw", image=self._quick_minimap_image)

        for ladder in md.ladders:
            canvas.create_line(*xy(ladder.x, ladder.y1), *xy(ladder.x, ladder.y2), fill="#8c6940", dash=(3, 3))
        for i, platform in enumerate(md.platforms):
            color = C["cyan"] if str(platform.id) == str(selected) else C["fg"]
            tag = f"platform_{i}"
            for seg in platform.segments:
                canvas.create_line(*xy(seg["x1"], seg["y1"]), *xy(seg["x2"], seg["y2"]),
                                   fill=color, width=3, tags=tag)
            x, y = xy(platform.center_x, platform.surface_y_at(platform.center_x))
            canvas.create_text(x, y - 9, text=f"P{platform.id}", fill=color, tags=tag,
                               font=("Microsoft YaHei UI", 9, "bold"))
            canvas.tag_bind(tag, "<Button-1>", lambda e, n=i, m=mode: self._quick_platform_picked(n, m))

    def _quick_home_picked(self):
        self._quick_platform_picked(self.q_home.current(), "fixed")

    def _quick_platform_picked(self, index, mode):
        if self.md is None or not 0 <= index < len(self.md.platforms):
            return
        pid = self.md.platforms[index].id
        if mode == "platform":
            self.q_plat.current(index)
            self._plat_picked(self.q_plat)
        elif mode == "grab":
            if str(self.vars["GR_HOME_PLATFORM"][0].get()) != str(pid):
                self.vars["GR_HOME_PLATFORM"][0].set(str(pid))
                self.vars["GR_HOME_X"][0].set("")
            self.save_config(quiet=True)
        elif mode == "fixed":
            self.q_home.current(index)
            self.cmb_home.current(index)
            if self.vars["HOME_PLATFORM"][0].get() != pid:
                self.vars["HOME_PLATFORM"][0].set(pid)
                self.v_home_x.set("")
            self.save_config(quiet=True)

    def _quick_import(self):
        mid = self.q_import_id.get().strip()
        if not mid.isdigit():
            messagebox.showerror("汇入地图", "请输入数字地图 ID，例如 101030112")
            return
        cd = self._client_dir()
        mxd = (self.vars["MXD_JSON"][0].get() or "").strip()
        if mxd and not os.path.isabs(mxd):
            mxd = _layout.locate(os.path.join(APP_DIR, mxd))
        src = "api"
        if mxd and os.path.exists(_layout.locate(mxd)):                      # MXD 包优先，包里没有才用客户端
            try:
                from 连接与构建.客户端导入 import MxdSource
                if mid in MxdSource(mxd).names:
                    src = "mxd"
            except Exception:
                pass
        if src == "api" and os.path.isdir(os.path.join(cd or "", "Data", "Map")):
            src = "client"
        self.download_pack(source=src, ids=[mid], select=mid)

    def _quick_update(self):
        """每秒更新一次『快速开始』的地图资讯、路线、检查清单。"""
        if not hasattr(self, "q_checks") or time.time() < self._quick_next:
            return
        if getattr(self,'_cur_page',None)!='快速开始' and self._quick_next:
            return
        self._quick_next = time.time() + 1.0
        md = getattr(self, "md", None)
        # 地图资讯
        if md is None:
            self.q_mapinfo.config(text="还没选地图")
        else:
            cn = {}
            for m in md.mobs:
                cn.setdefault(str(m["id"]), m.get("name") or mob_name(str(m["id"])))
            names = "、".join(cn[k] for k in sorted(cn)) if cn else "无"
            ropes = sum(1 for l in md.ladders if not l.is_ladder)
            self.q_mapinfo.config(text=f"平台 {len(md.platforms)} 个　梯子 {len(md.ladders) - ropes}　绳子 {ropes}"
                                       f"　怪物：{names}")
        fpnt = getattr(self, "flower_point", None)
        anchor=(f"L{fpnt['rope']} y={fpnt['y']}" if fpnt.get("rope") else f"P{fpnt['p']} x={fpnt['x']}") if fpnt else "还没设定"
        self.q_flower_pt.config(text="祭司位置："+anchor)
        # 检查清单
        with self.latest_lock:
            lt = self.latest
        st = lt[1] if lt and 0<=time.monotonic()-getattr(self,'last_arrival',0)<2 else None
        _m=self.vars['MODE'][0].get()
        self._view_mode=_m
        texture=getattr(st,'map_texture_score',None)
        if md and md.canvas is not None and texture is not None and texture<.30:
            self.q_mapinfo.config(text=self.q_mapinfo.cget('text')+f'  底图差异较大（{texture:.2f}），请核对选图')
        import 配置与维护.启动检查 as launch85
        findings=launch85.results(self)
        checks=[]
        for i,(lab,btn) in enumerate(self.q_checks):
            if i>=len(findings):
                lab.grid_remove()
                btn.grid_remove()
                continue
            level,title,page,key=findings[i]
            if key=='YOLO_MODEL' and hasattr(self,'lbl_pmode'):
                self.lbl_pmode.config(text=title+' · '+self.s_loc.cget('text'))
            txt=('正常','需确认','必须处理')[level]+'  '+title
            lab.config(text=txt,foreground=(C['teal_t'],C['orange_t'],'#ff8585')[level],wraplength=485)
            lab.grid()
            checks.append((not level,txt,page))
            if level or key=='YOLO_MODEL':
                if getattr(btn,"_destination",None)!=(page,key):
                    btn.config(command=lambda p=page,k=key:launch85.goto(self,p,k))
                    btn._destination=(page,key)
                btn.grid()
            else:btn.grid_remove()
        mode=MODE_NAMES.get(_m,_m)
        if _m=="platform" and self.vars["PLAT_STYLE"][0].get()=="full":mode="全图巡逻"
        map_label=(display_map_name(md.id,md.name) or str(md.id)) if md else "未选地图"
        if _m=="platform":
            mode=bot.patrol_plan62(lambda k,d=None:self.vars[k][0].get() if k in self.vars else d,
                                   getattr(self,"flower_point",None))
        self.q_context.configure(text=f"角色  {self.profile}   ·   {map_label}   ·   {mode}   ·   {self.vars['RUN_MODE'][0].get()}",wraplength=getattr(self,"_quick_wrap85",420))
        self._summary_values85=(self.vars["RUN_MODE"][0].get(),map_label,mode)
        self._summary_text85()
        outstanding=[(txt,page) for ok,txt,page,*_ in checks if not ok]
        self.q_ready.configure(foreground=C["orange_t"] if outstanding else C["teal_t"],text=f"02   启动检查   {len(checks)-len(outstanding)}/{len(checks)} 项已通过")
        self.q_notice.configure(text="；".join(txt for txt,_ in outstanding[:2]) if outstanding else "未发现缺项",
                                foreground=C["orange_t"] if outstanding else C["teal_t"])
        self._sync_start_controls()
