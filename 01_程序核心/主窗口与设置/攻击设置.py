# -*- coding: utf-8 -*-
"""
每个模式各自一套技能（方案 B）：定点挂机、平台巡逻、抢怪各有自己的
主技能 / 副技能 / 技能清单 / 近身打怪范围 / 放技能离边缘。
参数名：定点用本来的（KEY_ATTACK…、SKILLS），平台巡逻加 PLAT_、抢怪加 GR_。
技能清单的编辑器每页一份；共用 app_skills 的那些函式，按钮按下时切换到那一页的『情境』。
"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403
import 战斗与巡逻.核心运行 as bot
from 数据与分析.职业预设 import OPTIONS as JOB_PRESET_OPTIONS, make_preset, merge_preset
import sqlite3

SK_PREFIX = {"fixed": "", "grab": "GR_", "platform": "PLAT_"}
SK_LIST_KEY = {"fixed": "SKILLS", "grab": "GR_SKILLS", "platform": "PLAT_SKILLS"}


class AttackMixin:
    # ---------------- 情境切换 ----------------
    def _sk_init_store(self):
        if not hasattr(self, "skills_by"):
            self.skills_by = {"fixed": getattr(self, "skills", []), "grab": [], "platform": []}
        if not hasattr(self, "_sk_ed"):
            self._sk_ed = {}
        if not hasattr(self, "_sk_mode"):
            self._sk_mode = "fixed"

    def _sk_use(self, mode):
        """把 app_skills 那些函式用到的 self.lst_skills / sk_vars / skills… 指向这个模式。"""
        self._sk_init_store()
        ed = self._sk_ed.get(mode)
        if ed is None:
            return
        self._sk_mode = mode
        self.lst_skills, self.sk_vars, self.sk_face = ed["lst"], ed["vars"], ed["face"]
        self.lbl_simple, self.simple_frame = ed["lbl"], ed["sf"]
        self.skills = self.skills_by[mode]

    def _sk_do(self, mode, fn, *a):
        self._sk_init_store()
        self._sk_use(mode)
        try:
            return fn(*a)
        finally:
            self.skills_by[mode] = self.skills
            self._sk_use("fixed")

    def _sk_pre(self):
        return SK_PREFIX.get(getattr(self, "_sk_mode", "fixed"), "")

    def _skills_load(self, src):
        """src：config / 方案 / 角色档 dict。"""
        self._sk_init_store()
        base = [dict(k) for k in src.get("SKILLS", [])]
        self.skills_by = {"fixed": base,
                          "grab": [dict(k) for k in src.get("GR_SKILLS", base)],
                          "platform": [dict(k) for k in src.get("PLAT_SKILLS", base)]}
        # 12/01 拿掉『简易设定』：清单是空的旧设定 → 把原本的主 / 副技能转进清单（不会弄丢）
        for m, pre in SK_PREFIX.items():
            if not self.skills_by.get(m):
                conv = bot.simple_to_skills(lambda k, p_=pre: src.get(p_ + k, src.get(k)))
                if conv:
                    self.skills_by[m] = conv
                    if hasattr(self, "log"):
                        self.log(f"⇩ {m} 模式的技能清单是空的：已把原本的主 / 副技能转进清单（{len(conv)} 招）")
        self.skills = self.skills_by["fixed"]
        self._skills_refresh_all()

    def _skills_dump(self, dst):
        self._sk_init_store()
        self.skills_by["fixed"] = self.skills if getattr(self, "_sk_mode", "fixed") == "fixed" else self.skills_by["fixed"]
        for m, k in SK_LIST_KEY.items():
            dst[k] = [dict(x) for x in self.skills_by.get(m, [])]
        return dst

    def _skills_refresh_all(self):
        for m in list(getattr(self, "_sk_ed", {})):
            self._sk_do(m, self._skill_refresh)


    def _add_job_preset(self, mode, job):
        self._sk_init_store()
        if mode not in self.skills_by or self.mode=="bot" or getattr(self,"_cd_job",None):
            return
        try:
            preset=make_preset(job)
        except (ValueError,KeyError,sqlite3.Error) as e:
            messagebox.showerror("职业技能预设",str(e),parent=self.root)
            return
        merged,added=merge_preset(self.skills_by[mode],preset)
        if added:
            self.skills_by[mode]=merged
            if self._sk_mode==mode:self.skills=merged
            self.dirty=True
            self._skills_refresh_all()
        self.log(f"职业技能预设：新增 {added} 招，跳过 {len(preset)-added} 招重复项。新增技能请核对等级和游戏按键后再使用。")

    def _view_skills(self):
        """预览画面画攻击框：用目前模式那一套（绘图执行绪也会叫：只读主执行绪先存好的模式，不碰 Tk 变数）。"""
        self._sk_init_store()
        m = getattr(self, "_view_mode", "fixed")
        lst = self.skills_by.get(m if m in SK_PREFIX else "fixed", [])
        if m == getattr(self, "_sk_mode", "fixed"):
            lst = self.skills
        return [r for r in lst if r.get("enabled",True)]

    def _view_prefix(self):
        m = self.vars["MODE"][0].get() if "MODE" in self.vars else "fixed"
        return SK_PREFIX.get(m, "")

    # ---------------- 介面：一个模式的技能区块 ----------------
    def _build_attack_block(self, page, row, mode, title):
        """在模式页里放『这个模式自己的技能』：简易主 / 副技能、技能清单、近身打怪范围、放技能离边缘。"""
        self._sk_init_store()
        p = SK_PREFIX[mode]
        box = self._msec(page, row, title)

        def keybox(parent, key, default):
            return ttk.Combobox(parent, textvariable=self._var(p + key, default=default), values=KEY_CHOICES, width=10)

        ttk.Label(box, text="这一套只给这个模式用（第一次会照原本的设定复制一份，再改成这个模式要用的）。",
                  foreground=C["link"], wraplength=600).grid(row=0, column=0, columnspan=3, sticky="w", padx=4)

        # 技能清单
        kf = ttk.LabelFrame(box, text="技能清单（默认按顺序优先，只使用清单内按键）", padding=6)
        kf.grid(row=1, column=0, columnspan=3, sticky="ew", padx=2, pady=6)
        kf.columnconfigure(0, weight=1)
        lst = tk.Listbox(kf, height=4, bg=C["field"], fg=C["fg"], selectbackground=C["blue"],
                         highlightthickness=0, relief="flat", exportselection=False)
        lst.grid(row=0, column=0, columnspan=8, sticky="ew")
        lst.bind("<<ListboxSelect>>", lambda e, m=mode: self._sk_do(m, self._skill_selected))
        sv = {k: tk.StringVar(value=d) for k, d in (
            ("name", ""), ("key", ""), ("type", "群攻"), ("rx", "150"), ("up", "60"), ("down", "30"), ("back", "30"),
            ("min", "1"), ("cd", "0"), ("wait", "0.7"))}
        face = tk.BooleanVar(value=True)
        g = ttk.Frame(kf)
        g.grid(row=1, column=0, columnspan=8, sticky="w", pady=(4, 0))
        items = (("名称", "name", 10, None), ("按键", "key", 7, KEY_CHOICES), ("类型", "type", 6, ["群攻", "单体", "控场", "瞬移"]),
                 ("水平范围", "rx", 5, None), ("往上", "up", 5, None), ("往下", "down", 5, None),
                 ("身后", "back", 5, None), ("至少几只", "min", 4, None),
                 ("冷却秒", "cd", 5, None), ("放完等秒", "wait", 5, None))
        for i, (lab, k, w, vals) in enumerate(items):
            r_, c_ = divmod(i, 4)
            ttk.Label(g, text=lab).grid(row=r_, column=c_ * 2, sticky="w", padx=(0 if c_ == 0 else 8, 2), pady=1)
            wd = (ttk.Combobox(g, textvariable=sv[k], values=vals, width=w,
                               state="readonly" if k == "type" else "normal") if vals else
                  ttk.Entry(g, textvariable=sv[k], width=w))
            wd.grid(row=r_, column=c_ * 2 + 1, sticky="w", pady=1)
        ttk.Label(g,text="技能等级").grid(row=2,column=4,sticky="w",padx=(8,2))
        level=ttk.Combobox(g,width=7,state="disabled",height=12)
        level.grid(row=2,column=5,sticky="w")
        level.bind("<<ComboboxSelected>>",lambda e,m=mode:self._sk_do(m,self._change_skill_level))
        ttk.Checkbutton(g, text="有方向（放之前先转向怪；不勾＝左右都打）", variable=face).grid(
            row=3, column=0, columnspan=6, sticky="w")
        kb = ttk.Frame(kf)
        kb.grid(row=2, column=0, columnspan=8, sticky="w", pady=(4, 0))
        jp=ttk.Frame(kf)
        jp.grid(row=3,column=0,columnspan=8,sticky='w',pady=(5,0))
        ttk.Label(jp,text='按职业一键加入挂机技能：').pack(side=tk.LEFT)
        choices=ttk.Combobox(jp,state='readonly',values=list(JOB_PRESET_OPTIONS),width=26)
        choices.set('选择职业')
        choices.pack(side=tk.LEFT,padx=4)
        def add_job(_event):
            job=JOB_PRESET_OPTIONS.get(choices.get())
            if job:self._add_job_preset(mode,job)
            choices.set('选择职业')
        choices.bind('<<ComboboxSelected>>',add_job)
        ttk.Label(jp,text='只新增，不替换；按键留空').pack(side=tk.LEFT,padx=4)
        for txt, fn, arg in (("＋ 加入", self._skill_add, None), ("✔ 修改选取", self._skill_update, None),
                             ("✕ 删除", self._skill_delete, None), ("↑", self._skill_move, -1), ("↓", self._skill_move, 1)):
            cmd = (lambda m=mode, f=fn: self._sk_do(m, f)) if arg is None else \
                (lambda m=mode, f=fn, a=arg: self._sk_do(m, f, a))
            ttk.Button(kb, text=txt, command=cmd, width=len(txt) + 4 if len(txt) > 1 else 3).pack(side=tk.LEFT, padx=2)
        from 数据与分析.国服数据 import picker
        ttk.Button(kb,text="国服技能库",width=11,command=lambda m=mode:self._sk_do(m,picker,self)).pack(side=tk.LEFT,padx=2)
        from 数据与分析.技能目录 import inspect_draft
        ttk.Button(jp,text="参数来源",width=9,command=lambda m=mode:self._sk_do(m,inspect_draft,self)).pack(side=tk.LEFT)
        pm_ = ttk.Menubutton(kb, text="职业预设")
        pmenu = tk.Menu(pm_, tearoff=0, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
        from 数据与分析.职业目录 import add_menu
        add_menu(pmenu,self._edit_identity,C)
        from 战斗与巡逻.升级技能 import MENUS, PRESETS
        for branch, entries in MENUS.items():
            submenu = tk.Menu(pmenu, tearoff=0, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
            for label, job in entries:
                submenu.add_command(label=label, command=lambda j=job, m=mode: self._sk_do(m, self._skill_preset, j))
            pmenu.add_cascade(label=branch,menu=submenu)
        if mode == "platform":
            pmenu.add_command(label="远程走位 · 设置瞬移或激退射击…",
                command=lambda m=mode:self._sk_do(m,self._ranged_move))
        pmenu.add_separator()
        for job in SKILL_PRESETS:
            if job in PRESETS:
                continue
            pmenu.add_command(label=job, command=lambda j=job, m=mode: self._sk_do(m, self._skill_preset, j))
        pm_["menu"] = pmenu
        pm_.pack(side=tk.LEFT, padx=6)
        ttk.Label(kf, text="默认从上往下找第一个『冷却好了、范围内怪数够』的技能。范围以角色脚底为准（游戏像素）："
                           "水平＝往前多远（不分方向就是左右各）、往上 / 往下、身后＝背后贴身多近也算。"
                           "平台和全图巡逻：冷却与等待都填 0 可长按。放完等秒＝设置的按键间隔，不代表实测后摇；冷却秒＝技能冷却。「国服怀旧」只设置职业显示，不填技能；原技能预设仍可单独选择。",
                  foreground=C["muted"], wraplength=600, justify="left").grid(row=4, column=0, columnspan=8,
                                                                               sticky="w", pady=(4, 0))

        # 简易主 / 副技能
        # 12/01 拿掉『简易设定』：参数照旧建立（存档、旧方案转换用），但不显示；一律用上面的技能清单
        sf = ttk.LabelFrame(box, text="简易设定（已停用）", padding=6)
        sf.columnconfigure(1, weight=1)
        lbl = ttk.Label(sf, text="", foreground=C["orange_t"], wraplength=560)
        lbl.grid(row=0, column=0, columnspan=3, sticky="w")
        self._row(sf, 1, "主技能", keybox(sf, "KEY_ATTACK", "a"), "范围技（龙咆哮等）")
        self._row(sf, 2, "主技能间隔(秒)", ttk.Spinbox(sf, from_=0.2, to=30, increment=0.1, width=8,
                                                     textvariable=self._var(p + "ATTACK_INTERVAL", "float", 1.0)),
                  "放完多久再放；太短按键会被吃掉，太长打得慢")
        self._row(sf, 3, "主技能左右范围(px)", ttk.Spinbox(sf, from_=50, to=1200, increment=10, width=8,
                                                       textvariable=self._var(p + "ATTACK_RANGE_X", "int", 450)),
                  "怪离角色左右多远内才放（国服龙咆哮 400）")
        self._var(p + "ATTACK_RANGE_Y", "int", 250)
        udf = ttk.Frame(sf)
        ttk.Label(udf, text="往上").pack(side="left")
        ttk.Spinbox(udf, from_=0, to=800, increment=10, width=6,
                    textvariable=self._var(p + "ATTACK_RANGE_UP", "int", 250)).pack(side="left", padx=(2, 8))
        ttk.Label(udf, text="往下").pack(side="left")
        ttk.Spinbox(udf, from_=0, to=800, increment=10, width=6,
                    textvariable=self._var(p + "ATTACK_RANGE_DOWN", "int", 250)).pack(side="left", padx=2)
        self._row(sf, 4, "主技能上下范围(px)", udf, "脚底往上 / 往下多远的怪也算（龙咆哮：上 350、下 250）")
        self._row(sf, 5, "主技能最少怪数", ttk.Spinbox(sf, from_=1, to=10, increment=1, width=8,
                                                    textvariable=self._var(p + "ATTACK_MIN_MOBS", "int", 1)),
                  "范围内不到这么多只就改用副技能（省药 / 省 HP）")
        ttk.Checkbutton(sf, text="主技能有方向（放之前先转向怪；龙咆哮这种全范围技能就取消）",
                        variable=self._var(p + "ATTACK_DIRECTIONAL", "bool", True)).grid(
            row=6, column=0, columnspan=3, sticky="w", padx=4)
        self._row(sf, 7, "主技能后硬直(秒)", ttk.Spinbox(sf, from_=0, to=10, increment=0.5, width=8,
                                                     textvariable=self._var(p + "ATTACK_STUN", "float", 0.0)),
                  "放完自己会被定住几秒（巡逻时多等这么久再走）；一般 0")
        self._row(sf, 8, "副技能", keybox(sf, "KEY_SKILL2", "d"), "近身 / 单体补刀；空白＝不用")
        self._row(sf, 9, "副技能间隔(秒)", ttk.Spinbox(sf, from_=0.2, to=10, increment=0.1, width=8,
                                                     textvariable=self._var(p + "SKILL2_INTERVAL", "float", 0.7)),
                  "副技能放完多久再放")
        ttk.Button(sf, text="⇩ 把主 / 副技能转成技能清单", command=lambda m=mode: self._sk_do(m, self._skills_from_simple)).grid(
            row=10, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # 近身打怪范围、放技能离边缘
        ttk.Label(box, text="补刀（怪挡路、贴脸、清梯口、捡东西时）：用清单里第一个『单体』技能；清单里没有单体就用第一招。",
                  foreground=C["muted"], wraplength=600).grid(row=2, column=0, columnspan=3, sticky="w", padx=4)
        fr_ = ttk.LabelFrame(box, text="近身打怪范围（补刀、路上打怪、追怪用）与安全", padding=6)
        fr_.grid(row=3, column=0, columnspan=3, sticky="ew", padx=2, pady=6)
        fr_.columnconfigure(1, weight=1)
        self._row(fr_, 0, "近身左右范围(px)", ttk.Spinbox(fr_, from_=50, to=800, increment=10, width=8,
                                                      textvariable=self._var(p + "FIGHT_RANGE", "int", 300)),
                  "这么近的怪才补刀 / 路上会停下来打")
        self._row(fr_, 1, "近身高度容差(px)", ttk.Spinbox(fr_, from_=10, to=300, increment=10, width=8,
                                                      textvariable=self._var(p + "FIGHT_Y_RANGE", "int", 70)),
                  "怪脚底跟自己差这么多以内才算同一层")
        self._row(fr_, 2, "放技能离边缘至少(px)", ttk.Spinbox(fr_, from_=0, to=200, increment=10, width=8,
                                                       textvariable=self._var(p + "CAST_EDGE_SAFE", "int", 60)),
                  "太靠平台边缘先往里走再放（放技能有硬直，背后被撞会掉下去）；0＝不管")

        if mode=="platform":
            ttk.Checkbutton(kf,text="动态选技能（平台巡逻） · 根据覆盖数量和等待时间选择，同分按列表顺序",variable=self._var("DYNAMIC_SKILLS40","bool",False)).grid(row=5,column=0,columnspan=8,sticky="w",pady=4)
        import 界面组件.操作辅助 as ease45
        ttk.Button(jp,text="技能表",width=9,command=lambda:ease45.skill_table(self,mode)).pack(side=tk.LEFT,padx=3)
        lst.bind("<Double-1>",lambda e:ease45.skill_table(self,mode))
        self._sk_ed[mode] = {"level": level, "lst": lst, "vars": sv, "face": face, "lbl": lbl, "sf": sf}
        self.skills_by.setdefault(mode, [])
        self._sk_do(mode, self._skill_refresh)
        return box
