# -*- coding: utf-8 -*-
"""地图：载入、汇入、下载、本机地图清单、怪物模板（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
from 界面组件.界面公共组件 import *  # noqa: F401,F403


import 地图与寻路.地图库 as map_lib
from 地图与寻路.地图名称 import display_map_name, map_list_label

class MapsMixin:

    # =============================================================
    # 地图 / 模板
    # =============================================================
    def _reload_map(self):
        path = map_lib.resolve_map(APP_DIR,self.vars["MAP_JSON"][0].get())
        if path and self.vars["MAP_JSON"][0].get()!=path:self.vars["MAP_JSON"][0].set(path)
        try:
            self.md = MapData(path)
            self.md.avoid50=set(getattr(self,"avoid50",{}).get(str(self.md.id),[]))
            self._atlas_view = (1.,0,0)
            self._topo_map = None
            if getattr(self, "_atlas_edit", False):
                self._atlas_edit = False
                self.atlas_edit_btn.config(text="全图加站")
                self.atlas_hint.config(text="滚轮缩放 · 右拖平移")
        except Exception as e:
            self.md = None
            self.lbl_map.config(text=f"⚠ 读不到地图：{e}", foreground=C["red_t"])
            self.cmb_home["values"] = []
            self.topo_base = None
            self._full_route_refresh()
            if hasattr(self, "q_platform_map"):
                self.q_home["values"] = ()
                self.q_home.set("")
                self._plat_refresh()
                self._queue_platform_draw()
            return
        n_l = len(self.md.ladders)
        warn = ""
        if n_l != 1:
            try:
                from 地图与寻路.寻路层 import NavGraph
                g = NavGraph(self.md, bot.physics(), bot.EXIT_ABOVE)
                ids = [p.id for p in self.md.platforms]
                bad = sorted({b for a in ids[:1] for b in ids if b != a and g.path(("P", a), b) is None})
                info = f"\n{n_l} 条梯子/绳子，使用导航图寻路"
                warn = info + (f"；⚠ 这些平台算不出路：{', '.join('P%d' % b for b in bad)}" if bad else "")
            except Exception as e:
                warn = f"\n⚠ 导航图建立失败：{e}"
        zh = map_name(self.md.id)
        if hasattr(self, "v_map_zh"):
            self.v_map_zh.set(zh)
        map_id = os.path.splitext(os.path.basename(path))[0]
        if not map_id.isdecimal():map_id=str(self.md.id)
        title = display_map_name(map_id, self.md.name) or '未命名地图'
        self.lbl_map.config(text=f"{title} ({map_id})　平台 {len(self.md.platforms)} 个　"
                                 f"小地图 {self.md.canvas_w}×{self.md.canvas_h}{warn}",
                            foreground=C["orange_t"] if "⚠" in warn else C["link"])
        vals = [f"P{p.id}  x {p.x_min}~{p.x_max}  y={p.y}" for p in self.md.platforms]
        self.cmb_home["values"] = vals
        if hasattr(self, "q_home"):
            self.q_home["values"] = vals
            self.q_home.set("")
        hp = self.vars["HOME_PLATFORM"][0].get()
        for i, p in enumerate(self.md.platforms):
            if p.id == hp:
                self.cmb_home.current(i)
                if hasattr(self, "q_home"):
                    self.q_home.current(i)
        if hasattr(self, "_plat_refresh"):
            self._plat_refresh()
        if hasattr(self, "q_maps"):
            self._refresh_local_maps()
        if hasattr(self, "q_platform_map"):
            self._queue_platform_draw()
        self.topo_base, _ = self.md.render_topology(0.3, show_minimap=True, return_origin=True)
        bot.MAP_JSON = path
        if hasattr(self,"full_patrol_routes"):
            from 配置与维护.启动体检 import startup_platform_problem
            def current(key):
                return self.vars[key][0].get() if key in self.vars else None
            try:
                issue=startup_platform_problem(self.md,current("MODE"),current("PLAT_STYLE"),
                    current("HOME_PLATFORM"),current("GR_HOME_PLATFORM"),current("PLAT_PLATFORM"),
                    self.full_patrol_routes.get(str(self.md.id),[]))
                if issue:self.log("换图检查 · "+issue)
            except (tk.TclError,ValueError,TypeError):
                self.log("换图检查 · 平台配置无法读取，请重新选择站点")
        self._ladder_status()
        self._route_refresh()
        self._full_route_refresh()

    def pick_map(self):
        p = filedialog.askopenfilename(title="选择地图 JSON", filetypes=[("地图资料", "*.json"), ("全部", "*.*")])
        if p:
            self.vars["MAP_JSON"][0].set(self._rel(p))
            self._reload_map()

    @staticmethod
    def _rel(p):
        try:
            r = _layout.relative(p, APP_DIR)
            return r if not r.startswith("..") else p
        except ValueError:
            return p

    # ---- 下载（背景执行绪，避免卡住介面）----
    def _approve_map(self, mid):
        done = threading.Event()
        answer = []
        def ask():
            try:
                if not getattr(self, "_closing", False) and not done.is_set():
                    answer.append(messagebox.askyesno("同 ID 地图", f"{mid}.json 与导入内容不同。先备份旧图，再替换常用地图？\n取消将保留原图。不更改地图库。", default="no", parent=self.root))
            finally:
                done.set()
        self.ui_q.put(ask)
        if not done.wait(180):
            done.set()
            return False
        return bool(answer and answer[0])

    def _download(self, url, dest, done=None):
        def work():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "MapleBot"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
                from 配置与维护.资源安全 import commit_map
                if commit_map(map_lib.primary_dir(APP_DIR,dest), os.path.splitext(dest)[0], data, MapData, self._approve_map) == "cancel":
                    self.log("已取消地图导入")
                    return
                self.log(f"⬇ 已下载 {os.path.basename(dest)}（{len(data) // 1024} KB）")
                if done:
                    self.ui_q.put(done)
            except Exception as e:
                self.log(f"⚠ 下载失败 {url}：{e}")
        threading.Thread(target=work, daemon=True).start()

    def download_map(self):
        mid = self.v_map_id.get().strip()
        if not mid.isdigit():
            messagebox.showerror("地图 ID", "请输入数字地图 ID")
            return
        dest = f"{mid}.json"

        def done():
            self.vars["MAP_JSON"][0].set(dest)
            self._reload_map()
        self.log(f"⬇ 下载地图 {mid}…")
        self._download(f"{API}/map/{mid}", dest, done)

    # ---- 本机已有的地图 ----
    def _local_maps(self):
        cache = getattr(self, "_map_label_cache", {})
        out = []
        for fn in sorted(set(os.listdir(_layout.locate(APP_DIR))) | set(os.listdir(map_lib.data_dir(APP_DIR))), key=lambda n: (len(n), n)):
            if fn.endswith(".json") and fn[:-5].isdigit():
                path = os.path.join(map_lib.primary_dir(APP_DIR,fn), fn)
                try:
                    mt = os.path.getmtime(_layout.locate(path))
                except OSError:
                    continue
                name = cache.get(fn, (None, ("", "")))[1] if cache.get(fn, (None,))[0] == mt else None
                if name is None:                       # 只有新的 / 改过的才重读（区域汇入后会有很多张）
                    name = ("", "")
                    try:
                        with open(_layout.locate(path), encoding="utf-8-sig") as fp:
                            d = json.load(fp)
                        name = (str(d.get('name') or '').strip(), str(d.get('streetName') or '').strip())
                    except Exception:
                        pass
                    cache[fn] = (mt, name)
                out.append((fn, map_list_label(fn[:-5], *name)))
        self._map_label_cache = cache
        return out

    # ---- 按区域汇入（MXD 包）----
    def _mxd_path(self):
        mxd = (self.vars["MXD_JSON"][0].get() or "").strip()
        if mxd and not os.path.isabs(mxd):
            mxd = _layout.locate(os.path.join(APP_DIR, mxd))
        return mxd if mxd and os.path.exists(_layout.locate(mxd)) else None

    def _client_ok(self):
        cd = self._client_dir()
        return cd if os.path.isdir(os.path.join(cd or "", "Data")) else None

    def _region_src(self):
        v = self.v_region_src.get() if getattr(self, "v_region_src", None) else ""
        return {"北斗客户端": "client", "官方客户端": "official"}.get(v, "mxd")

    def _pick_mxd_client(self):
        d = filedialog.askdirectory(title="选官方怀旧服客户端资料夹（例如 D:\\MXD）")
        if d:
            self.vars["MXD_CLIENT"][0].set(d)

    def _official_store(self):
        """官方客户端的地图包读进记忆体（约 60MB；第一次几秒钟，之后重复用）。"""
        root = (self.vars["MXD_CLIENT"][0].get() or "").strip() if "MXD_CLIENT" in self.vars else ""
        if not root or not os.path.isdir(_layout.locate(root)):
            return None
        st = getattr(self, "_off_store", None)
        if st is None or st[0] != root:
            from 连接与构建.客户端资源 import MapStore
            self.log("📦 读取官方客户端的地图资料（第一次要几秒钟）…")
            store = MapStore(root, log=self.log)
            if not store.blobs:
                self.log("⚠ 在官方客户端里找不到地图资料（StreamingAssets\\aa\\w\\json_*.bundle）")
                return None
            self._off_store = st = (root, store)
        return st[1]

    def _official_map(self, store, mid, names=None, mobs=None):
        """官方客户端一张地图 → 视觉系地图 dict（不补北斗的小地图原图：两边常常不一样）。"""
        from 连接与构建.客户端资源 import to_mxd_dict
        from 连接与构建.客户端导入 import convert
        o = convert(to_mxd_dict(mid, store.tree(mid)), None)
        st_nm = (names or {}).get(int(mid))
        if st_nm:
            o["streetName"], o["name"] = st_nm
        for m in o["mobs"]:
            if (mobs or {}).get(m["id"]):
                m["name"] = mobs[m["id"]]
        o["source"] = "mxd_official"
        o["canvasNote"] = "官方客户端直读（无原图，用尺寸推算，能正常定位）"
        return o

    def _region_list(self):
        """下拉选单打开时才算（要读整个包 / 客户端）；算过就记住。"""
        from 地图与寻路.地图区域 import region_label
        src = self._region_src()
        cd = self._client_ok()
        if src == "official":
            store = self._official_store()
            if store is None:
                self.cmb_region["values"] = ["（找不到官方客户端的地图资料）"]
                self._regions = []
                return
            if getattr(self, "_regions_key", None) != ("official", id(store)):
                import collections
                from 地图与寻路.地图区域 import region_of, region_name
                names = {}
                if cd:
                    try:
                        from 连接与构建.资源导出 import map_names
                        names = map_names(cd)
                    except Exception:
                        names = {}
                g = collections.defaultdict(list)
                for mid in store.ids():
                    g[region_of(mid)].append(mid)
                self._regions = [(k, region_name(k, [(names.get(int(m)) or ("", ""))[0] for m in ids]), len(ids), None)
                                 for k, ids in sorted(g.items())]
                self._regions_key = ("official", id(store))
            self.cmb_region["values"] = [region_label(k, nm, n, m) for k, nm, n, m in self._regions]
            return
        if src == "mxd":
            mxd = self._mxd_path()
            if mxd is None:
                self.cmb_region["values"] = ["（找不到 MXD 地图包）"]
                self._regions = []
                return
            key = ("mxd", mxd, os.path.getmtime(_layout.locate(mxd)))
        else:
            if cd is None:
                self.cmb_region["values"] = ["（找不到北斗客户端资料夹）"]
                self._regions = []
                return
            key = ("client", cd)
        if getattr(self, "_regions_key", None) != key:
            try:
                if src == "mxd":
                    from 连接与构建.客户端导入 import regions
                    self._regions = [(k, nm, n, m) for k, nm, n, m in regions(self._mxd_path(), cd)]
                else:
                    from 地图与寻路.地图区域 import client_regions
                    self._regions = [(k, nm, n, None) for k, nm, n in client_regions(cd)]
            except Exception as e:
                self.log(f"⚠ 读地图来源失败：{e}")
                self._regions = []
            self._regions_key = key
        self.cmb_region["values"] = [region_label(k, nm, n, m) for k, nm, n, m in self._regions]

    def import_region(self):
        i = self.cmb_region.current()
        regs = getattr(self, "_regions", [])
        src = self._region_src()
        if i < 0 or i >= len(regs):
            messagebox.showinfo("按区域汇入", "先在下拉选单选一个区域")
            return
        key, rname = regs[i][0], regs[i][1]
        only = bool(self.v_region_mobs.get())
        cd = self._client_ok()
        mxd = self._mxd_path()
        self.log(f"📦 开始汇入区域「{rname}」（{ {'mxd': 'MXD 地图包', 'client': '北斗客户端', 'official': '官方客户端'}[src]}，"
                 f"{'只要有怪的图' if only else '全部'}）…")

        def work():
            ok = bad = skip = 0
            names = mobn = {}
            try:
                if src == "official":
                    from 地图与寻路.地图区域 import region_of
                    store = self._official_store()
                    ids = [m for m in store.ids() if region_of(m) == key]
                    if cd:
                        from 连接与构建.资源导出 import map_names, mob_names
                        names, mobn = map_names(cd), mob_names(cd)
                elif src == "mxd":
                    from 连接与构建.客户端导入 import region_ids
                    ids = region_ids(mxd, key, only)
                else:
                    from 地图与寻路.地图区域 import client_region_ids
                    ids = client_region_ids(cd, key)
            except Exception as e:
                self.log(f"⚠ 读地图来源失败：{e}")
                return
            import 地图与寻路.地图库 as map_lib
            LIB = map_lib.lib_dir(APP_DIR)                 # 区域汇入一律存进『地图库』
            new = [m for m in ids if not os.path.exists(os.path.join(map_lib.primary_dir(APP_DIR,f"{m}.json"), f"{m}.json"))
                   and not os.path.exists(os.path.join(LIB, f"{m}.json"))]
            self.log(f"   这个区域 {len(ids)} 张，已经有 {len(ids) - len(new)} 张（不覆盖），要处理 {len(new)} 张")
            from 配置与维护.资源安全 import commit_map
            for k, mid in enumerate(new, 1):
                try:
                    if src == "official":
                        dd = self._official_map(store, mid, names, mobn)
                        if not dd.get("miniMap") or (only and not dd.get("mobs")):
                            dd = None
                            skip += 1
                    elif src == "mxd":
                        from 连接与构建.客户端导入 import import_maps
                        done, _ = import_maps(mxd, [mid], LIB, cd)
                        dd = done[0][1] if done else None
                    else:
                        from 连接与构建.资源导出 import export_map
                        dd = export_map(cd, mid)
                        if dd.get("miniMap") is None or (only and not dd.get("mobs")):
                            dd = None                      # 没小地图（不能定位）或没怪：跳过
                            skip += 1
                    if dd is not None:
                        if src!="mxd" and commit_map(LIB,mid,dd,MapData,lambda _:False)=="cancel":
                            self.log(f"{mid} 已出现不同版本，保留原件")
                            skip += 1
                            continue
                        ok += 1
                        if dd.get("name"):
                            set_map_name(mid, dd["name"])
                    elif src == "mxd":
                        bad += 1
                except Exception as e:
                    bad += 1
                    self.log(f"   ⚠ {mid} 汇入失败：{e}")
                if k % 10 == 0 or k == len(new):
                    self.log(f"   …{k}/{len(new)}")
            self.log(f"✅ 区域「{rname}」汇入完成：{ok} 张" + (f"，跳过 {skip} 张（没怪或没小地图）" if skip else "")
                     + (f"，失败 {bad} 张" if bad else "") + "。存在『地图库』：快速开始 ①『从地图库选…』就能用。")
            self.ui_q.put(self._refresh_local_maps)
        threading.Thread(target=work, daemon=True).start()

    def _save_map_zh(self):
        if not self.md:
            return
        set_map_name(self.md.id, self.v_map_zh.get())
        self._manual_map_label=(self.md.id,self.v_map_zh.get()[:50],time.strftime("%H:%M:%S"))
        self.log(f"🗺 地图 {self.md.id} 名称：{self.v_map_zh.get() or '（清除）'}")
        self._refresh_local_maps()
        self._reload_map()

    def _refresh_local_maps(self):
        self._maps_cache = self._local_maps()
        self.cmb_maps["values"] = [t for _, t in self._maps_cache]
        if hasattr(self, "q_maps"):
            self.q_maps["values"] = [t for _, t in self._maps_cache]
        cur = os.path.basename(self.vars["MAP_JSON"][0].get() or "")
        for i, (fn, _) in enumerate(self._maps_cache):
            if fn == cur:
                self.cmb_maps.current(i)
                if hasattr(self, "q_maps"):
                    self.q_maps.current(i)

    def _pick_local_map(self):
        i = self.cmb_maps.current()
        if i < 0:
            return
        fn = self._maps_cache[i][0]
        if not self._change_map85(map_lib.resolve_map(APP_DIR,fn),self.root):
            self._refresh_local_maps()

    def _change_map85(self,selected,parent):
        import 配置与维护.设置审查 as review
        before=review.snapshot85(self)
        if not before:return False
        fn=os.path.basename(selected)
        try:
            md=MapData(_layout.locate(os.path.join(APP_DIR,selected)))
        except Exception as exc:
            messagebox.showerror("选用地图失败",str(exc),parent=parent)
            return False
        matches=[n for n,p in self.plans.items() if n!=self.plan and p.get("PROFILE")==self.profile
                 and os.path.basename(p.get("MAP_JSON") or "")==fn]
        if matches:
            use=messagebox.askyesnocancel("匹配方案","、".join(matches)+"\n是否切换同角色方案？选择否仅修改当前方案的地图。",parent=parent)
            if use is None:return False
            if use:
                name=matches[0] if len(matches)==1 else simpledialog.askstring("选择匹配方案","请输入方案名\n"+"、".join(matches),parent=parent)
                if name not in matches or not self.switch_plan(name):return False
                self.tools24.store.recent(fn)
                return True
        invalid=review.invalid_loot85(md,self.route)
        if invalid and not messagebox.askyesno("检查拾取路线","第 "+"、".join(invalid)+" 站的平台不在新图内。保留原路线并切图？启用巡图前需修正。",parent=parent,default="no"):
            return False
        prev=self.v_map_id.get()
        self.vars["MAP_JSON"][0].set(selected)
        self._reload_map()
        if self.md is None or self.save_config(quiet=True) is None:
            review.rollback85(self,before)
            self.v_map_id.set(prev)
            return False
        self.v_map_id.set(fn[:-5])
        self.mob_det=self.mob_tracker=None
        self._refresh_local_maps()
        self.tools24.store.recent(fn)
        self.log(f"🗺 选用地图 · {display_map_name(fn[:-5]) or fn[:-5]}（{selected}）")
        return True

    # ---- 地图库 ----
    def open_map_library(self):
        """选择地图来源，保留两份文件；检查是否有到不了的平台。"""
        import 地图与寻路.地图库 as map_lib
        items = map_lib.lib_maps(APP_DIR)
        if not items:
            messagebox.showinfo("地图库", "地图库是空的。到『基本设定』③『按区域汇入』汇入一整区的地图。")
            return
        from 地图与寻路.地图区域 import region_of, region_name
        w = tk.Toplevel(self.root)
        from 数据与分析.复盘工具 import coverage
        coverage40=coverage(APP_DIR,items)
        w.title("从地图库选地图")
        w.configure(bg=C["bg"])
        w.geometry("740x620")
        top = ttk.Frame(w)
        top.pack(fill=tk.X, padx=10, pady=8)
        import 界面组件.收益界面 as yield_ui60
        ttk.Button(top,text="收益评估",command=lambda:yield_ui60.open_panel(self,w)).pack(side=tk.RIGHT,padx=4)
        ttk.Label(top, text="搜寻（名称 / ID）").pack(side=tk.LEFT)
        q = tk.StringVar()
        ent = ttk.Entry(top, textvariable=q)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        lb = tk.Listbox(w, bg=C["card"], fg=C["fg"], selectbackground=C["blue"], relief="flat",
                        font=("Microsoft YaHei UI", 10), activestyle="none")
        lb.pack(fill=tk.BOTH, expand=True, padx=10)
        import 界面组件.操作辅助 as ease45
        rows = []
        group=tk.StringVar(w,value='全部')
        filt=ttk.Combobox(top,width=7,state='readonly',values=['全部','收藏','最近'],textvariable=group)
        filt.pack(side='right')
        def fill(*_):
            options=self.tools24.store.data
            fav=options.get('stars',[])
            recent=options.get('recent',[])
            lb.delete(0, tk.END)
            rows.clear()
            key = q.get().strip()
            last_reg = None
            source=items
            if group.get()=='最近':source=sorted((x for x in items if x[0] in recent),key=lambda x:recent.index(x[0]))
            for fn, st, nm in source:
                if group.get()=='收藏' and fn not in fav:continue
                mid = fn[:-5]
                lab = map_list_label(mid,nm,st)+"    "+coverage40.get(fn,"CV 索引不可用")
                if key and key not in lab:
                    continue
                reg = {"876015000": "魔法密林", "993000400": "冰封雪域 / 废矿区"}.get(mid) or region_name(region_of(mid), [st])
                if reg != last_reg:
                    lb.insert(tk.END, f"── {reg} ──")
                    lb.itemconfig(tk.END, fg=C["muted"])
                    rows.append(None)
                    last_reg = reg
                lb.insert(tk.END, ("★ " if fn in fav else "    ") + lab)
                rows.append(fn)
        q.trace_add("write", fill)
        group.trace_add('write',fill)
        fill()

        def pick(*_):
            sel = lb.curselection()
            fn = rows[sel[0]] if sel else None
            if not fn:
                return
            try:
                selected = map_lib.use_from_lib(APP_DIR, fn, lambda name:
                    messagebox.askyesnocancel("同名地图", f"{name} 两份内容不同。是：使用地图库；否：使用常用地图；取消：保持原选择。", parent=w))
                if not selected:
                    return
            except Exception as exc:
                messagebox.showerror("选用地图失败", str(exc), parent=w)
                return
            if not self._change_map85(selected,w):return
            w.destroy()

            def chk(f=selected):
                try:
                    n, ex = map_lib.unreachable(APP_DIR, f)
                    if n:
                        self.log(f"⚠ 这张图有 {n} 个平台从 P1 走不到（例如 {', '.join('P%d' % i for i in ex)}）："
                                 "多半是装饰台子 / 只能跳下去的地方；定点、巡逻别选这些平台")
                except Exception:
                    pass
            threading.Thread(target=chk, daemon=True).start()
        lb.bind("<Double-Button-1>", pick)
        bf = ttk.Frame(w)
        bf.pack(fill=tk.X, padx=10, pady=8)
        ttk.Label(bf, text=f"共 {len(items)} 张　双击或按『使用这张』", foreground=C["muted"]).pack(side=tk.LEFT)
        def chosen():
            return rows[lb.curselection()[0]] if lb.curselection() else None
        def favorite():
            if chosen():self.tools24.store.favorite(chosen());fill()
        ttk.Button(bf,text='★ 收藏 / 取消',command=favorite).pack(side='left')
        ttk.Button(bf,text='预览与怪物',command=lambda:ease45.inspect_map(w,chosen())).pack(side='left')
        ttk.Button(bf, text="使用这张", style="Blue.TButton", command=pick).pack(side=tk.RIGHT)
        ent.focus_set()

    # ---- 地图包：批次下载 ----
    def _pick_client(self):
        d = filedialog.askdirectory(title="选游戏客户端资料夹（里面有 Data 资料夹的那层）")
        if d:
            self.vars["CLIENT_DIR"][0].set(d)

    def _pick_mxd(self):
        p = filedialog.askopenfilename(title="选 MXD 地图包（maps_json.zip）",
                                       filetypes=[("zip", "*.zip"), ("全部", "*.*")])
        if p:
            self.vars["MXD_JSON"][0].set(p)

    def _client_dir(self):
        d = (self.vars["CLIENT_DIR"][0].get() or "").strip()
        if d and not os.path.isabs(d):
            d = _layout.locate(os.path.join(APP_DIR, d))
        return d

    def download_pack(self, source="api", ids=None, select=None):
        if ids is None:
            raw = self.vars["MAP_PACK"][0].get().replace("，", ",").replace(" ", ",")
            ids = [x for x in (t.strip() for t in raw.split(",")) if x.isdigit()]
        if not ids:
            messagebox.showerror("地图包", "请填地图 ID，例如 101030112, 105090312")
            return
        self.save_config(quiet=True)
        client = self._client_dir() if source == "client" else None
        mxd = None
        if source == "mxd":
            mxd = (self.vars["MXD_JSON"][0].get() or "").strip()
            if mxd and not os.path.isabs(mxd):
                mxd = _layout.locate(os.path.join(APP_DIR, mxd))
            if not mxd or not os.path.exists(_layout.locate(mxd)):
                messagebox.showerror("MXD 地图包", f"找不到：\n{mxd}\n\n请选 maps_json.zip 或解压后的资料夹。")
                return
        if source == "client" and not os.path.isdir(os.path.join(client or "", "Data", "Map")):
            messagebox.showerror("客户端", f"这个资料夹里没有 Data\\Map：\n{client}\n\n请选游戏客户端的资料夹。")
            return

        def get(url):
            req = urllib.request.Request(url, headers={"User-Agent": "MapleBot"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()

        local_client_dir = self._client_dir() if mxd else None
        def work():
            from 配置与维护.资源安全 import commit_map
            n_map = n_mob = 0
            accepted = set()
            for mid in ids:
                dest = os.path.join(map_lib.primary_dir(APP_DIR,f"{mid}.json"), f"{mid}.json")
                try:
                    if mxd:
                        from 连接与构建.客户端导入 import MxdSource, convert
                        original = MxdSource(mxd).load(mid)
                        if original is None:
                            self.log(f"MXD 地图包里没有 {mid}")
                            continue
                        d = convert(original, local_client_dir if os.path.isdir(local_client_dir or "") else None)
                    elif client:
                        from 连接与构建.资源导出 import export_map
                        d = export_map(client, mid)
                    elif os.path.exists(_layout.locate(dest)):
                        with open(_layout.locate(dest),encoding="utf-8-sig") as existing:
                            d = json.load(existing)
                    else:
                        d = json.loads(get(f"{API}/map/{mid}").decode("utf-8-sig"))
                    result = commit_map(os.path.dirname(dest),mid,d,MapData,self._approve_map)
                    if result == "cancel":
                        self.log(f"地图 {mid} 已取消，原图未改。")
                        continue
                    accepted.add(str(mid))
                    n_map += int(result == "written")
                    self.log(f"地图 {mid}：" + ("已校验保存" if result == "written" else "内容相同，保留原件"))
                    if result == "written" and d.get("name"):
                        set_map_name(mid, d["name"])
                except Exception as e:
                    self.log(f"⚠ 地图 {mid} 下载失败：{e}")
                    continue
                zh = map_name(mid)
                if not zh:
                    zh = lookup_online(mid)
                    if zh:
                        set_map_name(mid, zh)
                mobs = sorted({str(m["id"]) for m in d.get("mobs", [])})
                if client or mxd:
                    cn = {str(m["id"]): m.get("name") for m in d.get("mobs", []) if m.get("name")}
                    self.log("   怪物：" + ("、".join(f"{cn.get(i, i)}({i})" for i in mobs) if mobs else "无"))
                else:
                    self.log(f"   {zh or ''}（{d.get('streetName', '')} - {d.get('name', '')}）：怪物 "
                             + ("、".join(mob_label(i) for i in mobs) if mobs else "无"))
                # 梯子模板：从整张地图渲染图切出每条梯子
                if d.get("ladderRopes"):
                    have = [fn for fn in (os.listdir(_layout.locate("ladders")) if os.path.isdir(_layout.locate("ladders")) else [])
                            if fn.startswith(f"{mid}_L")]
                    if not have:
                        try:
                            self.log(f"   ⬇ 下载地图渲染图（切梯子模板，比较大，请稍等）…")
                            req = urllib.request.Request(f"{API}/map/{mid}/render", headers={"User-Agent": "MapleBot"})
                            with urllib.request.urlopen(req, timeout=180) as r:
                                png = r.read()
                            img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
                            from 视觉识别.梯子模板 import build_templates
                            saved = build_templates(d, img, "ladders", log=self.log)
                            self.log(f"   🪜 梯子模板 {len(saved)}/{len(d['ladderRopes'])} 条")
                        except Exception as e:
                            self.log(f"   ⚠ 梯子模板失败（不影响使用，会改用通用模板）：{e}")
            self.log(f"✅ 地图包完成：新下载地图 {n_map} 张。地图仅保存在本机。")
            self.ui_q.put(self._refresh_local_maps)
            self.ui_q.put(self._ladder_status)
            if select and str(select) in accepted and os.path.exists(os.path.join(map_lib.primary_dir(APP_DIR,f"{select}.json"), f"{select}.json")):
                self.ui_q.put(lambda: self._select_map_file(f"{select}.json"))
        threading.Thread(target=work, daemon=True).start()

    def _ladder_status(self):
        if not hasattr(self, "lbl_map_ladders"):
            return
        if not self.md or not self.md.ladders:
            self.lbl_map_ladders.config(text="本图没有梯子/绳子")
            return
        from 视觉识别.梯子模板 import load_templates
        n = len(load_templates(self.md.id))
        tot = len(self.md.ladders)
        self.lbl_map_ladders.config(
            text=f"本图梯子/绳子模板：{n}/{tot} 条" + ("" if n >= tot else "（缺的会用通用模板；到『基本设定』按地图包『全部下载』补）"),
            foreground=C["link"] if n >= tot else C["orange_t"])
