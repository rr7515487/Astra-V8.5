# -*- coding: utf-8 -*-
"""巡图 / 巡逻路线编辑、平台图（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 地图与寻路.地图编辑器 import launch as launch_center85
import 地图与寻路.地图拓扑 as astra_topo


class RouteMixin:

    # ---------------- 巡图路线编辑器 ----------------
    def _build_route_editor(self, f, row):
        box = ttk.LabelFrame(f, text="巡图路线（依序走访）", padding=6)
        box.grid(row=row, column=0, columnspan=3, sticky="ew", padx=2, pady=4)
        box.columnconfigure(0, weight=1)
        self.lst_route = tk.Listbox(box, height=7, bg=C["field"], fg=C["fg"], selectbackground=C["blue"],
                                    highlightthickness=0, relief="flat", exportselection=False,
                                    font=("Consolas", 10))
        self.lst_route.grid(row=0, column=0, sticky="nsew")
        self.lst_route.bind("<<ListboxSelect>>", self._route_selected)
        side = ttk.Frame(box)
        side.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        for txt, cmd in (("↑ 上移", lambda: self._route_move(-1)), ("↓ 下移", lambda: self._route_move(1)),
                         ("✕ 删除", self._route_delete), ("清空", self._route_clear),
                         ("每层走一遍", self._route_auto)):
            ttk.Button(side, text=txt, command=cmd, width=10).pack(fill=tk.X, pady=1)

        ed = ttk.Frame(box)
        ed.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(ed, text="平台").grid(row=0, column=0, sticky="w")
        self.v_rt_p = tk.StringVar()
        self.cmb_rt_p = ttk.Combobox(ed, textvariable=self.v_rt_p, width=6, state="readonly")
        self.cmb_rt_p.grid(row=0, column=1, padx=3)
        ttk.Label(ed, text="站位X").grid(row=0, column=2, sticky="w")
        self.v_rt_x = tk.StringVar()
        ttk.Entry(ed, textvariable=self.v_rt_x, width=7).grid(row=0, column=3, padx=3)
        ttk.Label(ed, text="停留秒").grid(row=0, column=4, sticky="w")
        self.v_rt_d = tk.StringVar()
        ttk.Entry(ed, textvariable=self.v_rt_d, width=6).grid(row=0, column=5, padx=3)
        btns = ttk.Frame(ed)
        btns.grid(row=1, column=0, columnspan=6, sticky="w", pady=(4, 0))
        ttk.Button(btns, text="＋ 加到最后", command=lambda: self._route_add("end")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="插到选取前", command=lambda: self._route_add("before")).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="✔ 修改选取", command=self._route_update).pack(side=tk.LEFT, padx=2)
        ttk.Button(btns, text="加入目前位置", command=self._route_add_here).pack(side=tk.LEFT, padx=2)
        ttk.Button(box, text="一键生成巡逻路线（照怪物出生点，自动排最短一圈）", style="Teal.TButton",
                   command=self._route_auto_patrol).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(box, text="地图编辑中心 · 巡图拾取", style="Blue.TButton",
                   command=self.open_route_map).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.lbl_route = ttk.Label(box, text="", foreground=C["link"], wraplength=320)
        self.lbl_route.grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Label(box, text="站位X、停留秒留空＝平台中间 / 用上面的预设停留时间。\n"
                            "地图编辑中心可预览回程、估算耗时和优化顺序。",
                  foreground=C["muted"]).grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self._route_refresh()
        if "HOME_PLATFORM" in self.vars:
            self.vars["HOME_PLATFORM"][0].trace_add("write", lambda *_: self._route_refresh())

    def _plat_ids(self):
        return [p.id for p in self.md.platforms] if getattr(self, "md", None) else []

    def _route_refresh(self, select=None):
        if not hasattr(self, "lst_route"):
            return
        ids = set(self._plat_ids())
        self.lst_route.delete(0, tk.END)
        for i, it in enumerate(self.route):
            xs = "中间" if it.get("x") is None else f"x={it['x']}"
            ds = "预设" if it.get("dwell") is None else f"{it['dwell']:g}秒"
            bad = "  ⚠ 本图没有这层" if ids and it["p"] not in ids else ""
            self.lst_route.insert(tk.END, f"{i + 1:>2}. P{it['p']:<3} 站位 {xs:<7} 停留 {ds}{bad}")
            if bad:
                self.lst_route.itemconfig(i, fg=C["red_t"])
        if select is not None and 0 <= select < len(self.route):
            self.lst_route.selection_set(select)
            self.lst_route.see(select)
        self.cmb_rt_p["values"] = [f"P{i}" for i in sorted(ids)]
        chain = " → ".join(f"P{it['p']}" for it in self.route) or "（空的，巡图时不会出发）"
        try:
            home = self.vars["HOME_PLATFORM"][0].get() if "HOME_PLATFORM" in self.vars else None
        except tk.TclError:
            home = None
        tail = ""
        if self.route and home and self.route[-1]["p"] != home:
            tail = f"\n提示：最后一站不是定点 P{home}，巡完会再自己走回去。"
        self.lbl_route.config(text=chain + tail)
        self._redraw_topo()

    def _route_sel(self):
        s = self.lst_route.curselection()
        return s[0] if s else None

    def _route_selected(self, _e=None):
        i = self._route_sel()
        if i is None:
            return
        it = self.route[i]
        self.v_rt_p.set(f"P{it['p']}")
        self.v_rt_x.set("" if it.get("x") is None else str(it["x"]))
        self.v_rt_d.set("" if it.get("dwell") is None else f"{it['dwell']:g}")

    def _route_form(self):
        p = self.v_rt_p.get().strip().upper().lstrip("P")
        if not p.isdigit():
            raise ValueError("请先选平台")
        it = {"p": int(p), "x": None, "dwell": None}
        x, d = self.v_rt_x.get().strip(), self.v_rt_d.get().strip()
        if x:
            it["x"] = int(float(x))
            pl = next((q for q in self.md.platforms if q.id == it["p"]), None) if self.md else None
            if pl and not (pl.x_min <= it["x"] <= pl.x_max):
                raise ValueError(f"x={it['x']} 不在 P{it['p']} 范围 {pl.x_min}~{pl.x_max}")
        if d:
            it["dwell"] = max(0.0, float(d))
        return it

    def _route_add(self, where="end", item=None):
        try:
            it = item or self._route_form()
        except ValueError as e:
            self.log(f"⚠ 巡图路线：{e}")
            return
        i = self._route_sel()
        if where == "before" and i is not None:
            self.route.insert(i, it)
            sel = i
        else:
            self.route.append(it)
            sel = len(self.route) - 1
        self._route_refresh(sel)

    def _route_update(self):
        i = self._route_sel()
        if i is None:
            self.log("⚠ 巡图路线：先在清单里点一站")
            return
        try:
            self.route[i] = self._route_form()
        except ValueError as e:
            self.log(f"⚠ 巡图路线：{e}")
            return
        self._route_refresh(i)

    def _route_add_here(self):
        st=self._cur_pos("巡图路线",True)
        if st is None:return
        self._route_add("end", {"p": st.pid, "x": int(st.x), "dwell": None})
        self.log(f"巡图路线：加入 P{st.pid} x={st.x}")

    def _route_move(self, d):
        i = self._route_sel()
        if i is None or not (0 <= i + d < len(self.route)):
            return
        self.route[i], self.route[i + d] = self.route[i + d], self.route[i]
        self._route_refresh(i + d)

    def _route_delete(self):
        i = self._route_sel()
        if i is None:
            return
        del self.route[i]
        self._route_refresh(min(i, len(self.route) - 1))

    def _route_clear(self):
        self.route = []
        self._route_refresh()
        self.log("巡图路线：已清空")

    def _route_auto_patrol(self):
        """照地图的怪物出生点自动排巡逻路线（并切到巡逻模式）。"""
        if not getattr(self, "md", None):
            self.log("⚠ 先在『基本设定』载入地图")
            return
        self.save_config(quiet=True)
        from 地图与寻路.寻路层 import NavGraph
        try:
            g = NavGraph(self.md, bot.physics(), bot.EXIT_ABOVE)
            st = self._cur_pos("路线起点",True)
            start = st.pid if (st is not None and st.ok and st.platform is not None) else None
            stations = g.auto_patrol(cover_x=int(bot.ATTACK_RANGE_X), start_pid=start,
                                     cover_y=int(bot.ATTACK_RANGE_Y))
        except Exception as e:
            log_exception("自动巡逻路线")
            self.log(f"⚠ 生成失败：{e}")
            return
        if not stations:
            self.log("⚠ 这张地图资料里没有怪物出生点，请用大图手动点站")
            return
        self.route = [{"p": s_["p"], "x": s_["x"], "dwell": None} for s_ in stations]
        self._route_refresh(0)
        total = sum(s_["mobs"] for s_ in stations)
        self.log(f"🤖 捡东西路线已生成：{len(stations)} 站，涵盖 {total} 个怪物出生点　"
                 + " → ".join(f"P{s_['p']}" for s_ in stations))
        self.save_config(quiet=True)

    def _route_auto(self):
        """由上到下走访定点以外的每一层，最后回定点。"""
        if not getattr(self, "md", None):
            self.log("⚠ 巡图路线：先载入地图")
            return
        home = self.vars["HOME_PLATFORM"][0].get()
        has_home = any(p.id == home for p in self.md.platforms)
        st = [{"p": p.id, "x": p.center_x, "dwell": None} for p in self.md.platforms if p.id != home]
        if has_home:
            hp = next(p for p in self.md.platforms if p.id == home)
            st.append({"p": home, "x": hp.center_x, "dwell": None})
        try:
            from 地图与寻路.寻路层 import NavGraph
            self.save_config(quiet=True)
            g = NavGraph(self.md, bot.physics(), bot.EXIT_ABOVE)
            st = g.order_stations(st, start_pid=None, fixed_last=has_home)
        except Exception as e:
            log_exception("每层走一遍")
            self.log(f"⚠ 排序失败，改用由上往下：{e}")
        self.route = [{"p": s_["p"], "x": None, "dwell": None} for s_ in st]
        self._route_refresh()
        self.log("巡图路线：每层走一遍（照实际路程排最短一圈），最后回定点。")

    def _atlas_reset(self):
        self._atlas_view = (1.,0,0)
        self._redraw_topo()

    def _atlas_toggle(self):
        self._atlas_base = not self._atlas_base
        self.atlas_base_btn.config(text="纯拓扑" if self._atlas_base else "看底图")
        self._redraw_topo()

    def _atlas_edit_toggle(self):
        self._atlas_edit = not self._atlas_edit
        self.atlas_edit_btn.config(text="结束加站" if self._atlas_edit else "全图加站")
        self.atlas_hint.config(text="点平台加站 · 记得保存设置" if self._atlas_edit else "滚轮缩放 · 右拖平移")
        self._redraw_topo()

    def _atlas_pick(self, e):
        if not self._atlas_edit:
            return self._topo_click()
        if self.md and self.md.platforms and self._topo_map:
            pid = astra_topo.pick(self.md,self._topo_map[2],e.x,e.y)
            if pid is not None:
                self._full_route_add(pid=pid)
                n = len(self.full_patrol_routes[str(self.md.id)])
                self.atlas_hint.config(text=f"第 {n} 站 P{pid} · 请保存设置")
                self._redraw_topo()

    def _atlas_zoom(self, e):
        z,x,y = self._atlas_view
        nz = min(8,max(1,z*1.25**(1 if e.delta>0 else -1)))
        if nz == 1:
            return self._atlas_reset()
        a,b = e.x-self.topo.winfo_width()/2,e.y-self.topo.winfo_height()/2
        self._atlas_view = (nz,a+(x-a)*nz/z,b+(y-b)*nz/z)
        self._redraw_topo()

    def _atlas_drag(self, e):
        a,b,(z,x,y) = self._atlas_down
        self._atlas_view = (z,x+e.x-a,y+e.y-b)
        self._redraw_topo()

    def _topo_click(self, _e=None):
        self.open_route_map()

    def open_route_map(self):
        if not getattr(self, "md", None):
            self.log("⚠ 先在『基本设定』载入地图，才能编辑巡图路线")
            return
        return launch_center85(self,source='loot')

    def _compose_topo(self, st, size, show_mobs=False):
        """背景执行绪：画好右边的平台图（回传给主执行绪贴）。Tk 变数由呼叫端先读好传进来。"""
        if self.topo_base is None or self.md is None:
            return None
        self._topo_st = st
        md = self.md
        if not md or not md.platforms:
            return None
        runner = getattr(self, "bot_obj", None)
        if runner is not None and runner.md.id != md.id:
            runner = None
        route = tuple(getattr(self,"full_patrol_routes",{}).get(str(md.id),()))
        rows85=None
        if not self._atlas_edit and bot.MODE == "fixed":
            rows85=tuple((it['p'],it.get('x')) for it in getattr(self,'route',()) if isinstance(it,dict))
            route=tuple(p for p,x in rows85)
        if not self._atlas_edit and getattr(runner,"_full_patrol_route",None):
            route = None
        opt = dict(getattr(self,"_view_opt",None) or {}, topo_mobs=show_mobs)
        mobs = self._topo_points(md, st, getattr(runner,"motion",None), opt) if runner is self.bot_obj else []
        return astra_topo.draw(md,size,self._atlas_view,self._atlas_base,st,mobs,route,runner,bot.MODE=="fixed",hs_zone=opt.get("hs_zone"),rows85=rows85 if route else None)

    def _queue_topo_layout(self, event=None):
        if getattr(self, "_topo_layout_pending", False):
            return
        self._topo_layout_pending = True
        def refresh():
            self._topo_layout_pending = False
            if self.topo.winfo_ismapped():
                self._redraw_topo()
        self.topo.after_idle(refresh)

    def _draw_topo(self, st):
        """主执行绪立刻重画（改路线、点平台时用）。"""
        if getattr(self,"_view_target","home")!="home":
            self._pending_topo85=True
            return
        size = self.topo.winfo_width(), self.topo.winfo_height()
        if min(size) < 50 or not self.topo.winfo_ismapped():
            return
        out = self._compose_topo(st, size, self.v_topo_mobs.get())
        if out is not None:
            self._present_topo(out)

    def _present_topo(self, out):
        if getattr(self,"_view_target","home")!="home":
            self._pending_topo85=True
            return
        timg, tw, ox, s, origin = out
        # 后台帧可能在窗口调整前生成，不能覆盖已按新尺寸绘制的地图。
        if not self.topo.winfo_ismapped() or timg.shape[:2] != (self.topo.winfo_height(), self.topo.winfo_width()):
            return
        if not getattr(self,"_atlas_edit",False) and hasattr(self,"atlas_hint"):
            import 地图与寻路.地图导航规则 as atlas85, time
            motion=getattr(getattr(self,"bot_obj",None),"motion",None)
            stamp,why,plan=getattr(motion,"atlas_plan85",(0,"",()))
            hint="滚轮缩放 · 右拖"
            if time.monotonic()-stamp < 2:
                hint=why + (" "+atlas85.action(plan[0])+"→"+atlas85.name(plan[0].to) if plan else "")
            if self.atlas_hint.cget("text")!=hint:
                self.atlas_hint.config(text=hint)
        self._topo_map = (ox, s, origin)
        self._topo_photo = ImageTk.PhotoImage(Image.fromarray(timg))
        self.topo.delete("all")
        self.topo.create_image(tw // 2, 0, anchor="n", image=self._topo_photo)

    def _redraw_topo(self):
        if getattr(self, "topo_base", None) is not None and hasattr(self, "topo"):
            try:
                self._draw_topo(getattr(self, "_topo_st", None))
            except Exception:
                pass
