"""Astra 运行仪表与方案管理。"""
from 配置与维护 import 目录布局 as _layout
import json, os, time, zipfile, copy
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog, filedialog
import tkinter as tk
from 界面组件.界面公共组件 import APP_DIR, CONFIG_PATH, C
from 数据与分析.运行指标 import Resources
import 配置与维护.配置存储 as store

BASE = Path(APP_DIR)
CFG = _layout.locate(Path(CONFIG_PATH))
PREF = _layout.locate(BASE/"astra_ui.json")

class PanelMixin:
    def init_panel(self):
        self.resources = Resources()
        self.dirty = False
        self.prefs = {}
        try:
            self.prefs = store.read(PREF)
        except (OSError,ValueError):
            pass
        self._init_opacity()
        self.level = tk.StringVar(value=self.prefs.get("level","精简"))
        self.level.trace_add('write',lambda *_:self._log_refilter())
        self.stars = set(self.prefs.get("stars",[]))
        self.eco = tk.BooleanVar(value=self.prefs.get("eco",False))
        if not self.prefs.get("home_data_rail",True):
            self.show_topology.set(False)
        self.root.bind("<F6>",lambda e:self.open_panel())
        for var,_ in self.vars.values():
            var.trace_add("write",self._mark_setting55)
        for name in ("home_split_v2","settings_split"):
            pane = getattr(self,name)
            def place(event,n=name,p=pane):
                if n in self.prefs and not getattr(p,"placed",False):
                    p.placed = True
                    p.after_idle(lambda:len(p.panes())>1 and p.sashpos(0,int(self.prefs[n])))
            pane.bind("<Map>",place,add="+")
            pane.bind("<ButtonRelease-1>",lambda e,n=name,p=pane:len(p.panes())>1 and self.save_ui(n,p.sashpos(0)),add="+")
        self.root.after(1000,self.sample_panel)

    @staticmethod
    def _opacity(value):
        try:
            return max(30,min(100,round(float(value))))
        except (ValueError,TypeError,OverflowError):
            return 100

    def _init_opacity(self):
        self._opacity_timer = None
        for key in ("main_opacity","mini_opacity"):
            self.prefs[key] = self._opacity(self.prefs.get(key,100))
        self.root.attributes("-alpha",self.prefs["main_opacity"]/100)

    def _flush_opacity(self):
        if getattr(self,"_opacity_timer",None) is not None:
            self.root.after_cancel(self._opacity_timer)
            self._opacity_timer = None
            self.save_ui()

    def _set_opacity(self,key,value):
        percent = self._opacity(value)
        self.prefs[key] = percent
        mini = getattr(self,"mini",None)
        if key == "main_opacity":
            self.root.attributes("-alpha",percent/100)
        elif mini is not None and mini.alive():
            mini.win.attributes("-alpha",percent/100)
        if self._opacity_timer is not None:
            self.root.after_cancel(self._opacity_timer)
        self._opacity_timer = self.root.after(350,self._flush_opacity)
        return percent

    def open_opacity(self,parent=None):
        parent = parent or self.root
        old = getattr(self,"_opacity_popup",None)
        if old is not None and old.winfo_exists():
            if old.master == parent:
                old.deiconify()
                old.lift()
                return
            old.destroy()
        win = self._opacity_popup = tk.Toplevel(parent)
        win.title("窗口透明度")
        win.resizable(False,False)
        win.transient(parent)
        if parent is not self.root:
            win.attributes("-topmost",True)
        body = ttk.Frame(win,padding=(18,14))
        body.pack(fill="both",expand=True)
        ttk.Label(body,text="不透明度",font=("Microsoft YaHei UI",11,"bold")).grid(
            row=0,column=0,columnspan=3,sticky="w")
        ttk.Label(body,text="数值越低越透明，100% 为完全不透明。",foreground=C["muted"]).grid(
            row=1,column=0,columnspan=3,sticky="w",pady=(3,12))
        scales = []
        for row,(key,title) in enumerate((("main_opacity","主窗口"),("mini_opacity","迷你面板")),2):
            ttk.Label(body,text=title).grid(row=row,column=0,sticky="w",pady=8)
            label = ttk.Label(body,text=f"{self.prefs[key]}%",width=5,anchor="e",foreground=C["cyan"])
            label.grid(row=row,column=2)
            def changed(value,k=key,out=label):
                out.configure(text=f"{self._set_opacity(k,value)}%")
            scale = ttk.Scale(body,from_=30,to=100,length=195,orient="horizontal",
                              value=self.prefs[key],command=changed)
            scale.grid(row=row,column=1,padx=10)
            scales.append(scale)
        def reset():
            for slider in scales:
                slider.set(100)
        def close(*_):
            self._flush_opacity()
            win.destroy()
        ttk.Button(body,text="恢复不透明",command=reset).grid(row=4,column=0,columnspan=2,sticky="w",pady=(14,0))
        ttk.Button(body,text="完成",style="Blue.TButton",command=close).grid(
            row=4,column=1,columnspan=2,sticky="e",pady=(14,0))
        win.protocol("WM_DELETE_WINDOW",close)
        win.bind("<Escape>",close)
        win.update_idletasks()
        x = parent.winfo_rootx()+(parent.winfo_width()-win.winfo_reqwidth())//2
        y = parent.winfo_rooty()+(parent.winfo_height()-win.winfo_reqheight())//2
        from 界面组件.界面公共组件 import mini_work_area
        left,top,right,bottom = mini_work_area(parent)
        x = max(left,min(x,right-win.winfo_reqwidth()-12))
        y = max(top+32,min(y,bottom-win.winfo_reqheight()-44))
        win.geometry(f"+{x}+{y}")

    def _mark_setting55(self,*_):
        self.dirty=True
        if hasattr(self,'tree55') and self._cur_page:
            from 界面组件.侧栏导航 import active
            self.tree55.modified.add(active(self))

    def save_ui(self,name=None,value=None):
        if name:
            self.prefs[name] = value
        self.prefs.update(level=self.level.get(),stars=sorted(self.stars),eco=self.eco.get())
        try:
            store.atomic(PREF,json.dumps(self.prefs,ensure_ascii=False).encode())
        except OSError as exc:
            self.log(f"界面偏好保存失败 {exc}")

    def sample_panel(self):
        try:
            b = self.bot_obj
            m = getattr(b,"motion",None)
            per = getattr(b,"per",None) or getattr(self,"_preview_per",None)
            tm = dict(getattr(per,"timing",{}) or {})
            det = getattr(m,"_mobdet",None) or getattr(self,"mob_det",None)
            link = getattr(getattr(b,"kb",None),"link",None)
            age = time.monotonic()-getattr(self,"last_arrival",0) if hasattr(self,"last_arrival") else None
            stale = self.mode=="bot" and age is not None and age>2 and time.monotonic()>=getattr(b,"_starting_until",0)
            if stale and not getattr(self,"was_stale",False):
                self.log("⚠ 画面中断超过 2 秒，请检查抓图或双机连接")
            self.was_stale = stale
            count = getattr(m,"scan_count",None)
            now = time.monotonic()
            alarm=getattr(m,"_pending_alarm",None)
            if alarm:
                m._pending_alarm=None
                if not m.paused:
                    self._alert("运行异常")
                    toast=tk.Toplevel(self.root)
                    toast.title("Astra · 运行提醒")
                    toast.attributes("-topmost",True)
                    ttk.Label(toast,text=alarm,wraplength=340,padding=16).pack()
                    toast.after(8000,toast.destroy)
            def recent(sample):
                return sample[1] if sample and now-sample[0]<2 else None
            scan_fps = None
            if count is not None and getattr(self,"scan_prev",None) is not None and count>=self.scan_prev:
                scan_fps = (count-self.scan_prev)/max(.01,now-self.scan_at)
            self.scan_prev,self.scan_at = count,now
            row = {"时间":time.strftime("%H:%M:%S"),"采集 FPS":tm.get("fps"),"抓图 ms":tm.get("grab"),
                   "小地图 ms":tm.get("minimap"),"YOLO ms":getattr(det,"infer_ms",None),
                   "模板匹配 ms":recent(getattr(getattr(m,"_barrack",None),"cv_sample",None)),
                   "技能决策 ms":recent(getattr(b,"decision_sample",None)),
                   "识别 FPS":scan_fps,"抓图后至推理完成 ms":getattr(m,"scan_ms",None),
                   "最近按键往返 ms":getattr(link,"key_latency_ms",None),"双机 RTT ms":getattr(link,"rtt_ms",None),"界面 ms":getattr(self,"_t_tick",0),
                   "距新帧 ms":age*1000 if age is not None else None,**self.resources.values}
            row = {k:round(float(v),3 if k=="技能决策 ms" else 1) if v is not None and k!="时间" else v for k,v in row.items()}
            self.resources.history.append(row)
            for k,label in self.home_metrics.items():
                val = row.get(k)
                label.configure(text="—" if val is None else f"{val:.0f}")
            shown=sum(t>time.monotonic()-1 for t in getattr(self,"paint25",()))
            text = "画面中断" if stale else f"预览 {shown} FPS"
            self.health.set(("● 未保存   " if self.dirty else "")+text)
            if getattr(self,"panel",None) and self.panel.winfo_exists():
                rows = list(self.resources.history)[-60:]
                pos=self.table.yview()[0]
                self.table.delete(*self.table.get_children())
                for idx,k in enumerate(list(row)[1:]):
                    vals = [r[k] for r in rows if r.get(k)!=None]
                    self.table.insert("","end",tags=("alternate",) if idx%2 else (),values=(k,row[k] if row[k]!=None else "—",round(sum(vals)/len(vals),3 if k=="技能决策 ms" else 1) if vals else "—",max(vals) if vals else "—"))
                self.table.yview_moveto(pos)
                g = self.chart
                g.delete("all")
                for k,color in (("抓图 ms","#7CE4C4"),("YOLO ms","#B8B0FF")):
                    pts = [(i*g.winfo_width()/60,106-min(100,r[k])) for i,r in enumerate(rows) if r.get(k)!=None]
                    if len(pts)>1:
                        g.create_line(*pts,fill=color,width=2)
        finally:
            self.root.after(1000,self.sample_panel)

    def open_panel(self):
        if getattr(self,"panel",None) and self.panel.winfo_exists():
            self.panel.lift()
            return
        win = self.panel = tk.Toplevel(self.root)
        win.title("Astra   /   监控与管理")
        from 界面组件.通用控件 import tool_window
        tool_window(win,(760, 640),(700, 460),escape=True)
        tabs = ttk.Notebook(win)
        tabs.pack(fill="both",expand=True,padx=12,pady=12)
        def tab(title):
            p = ttk.Frame(tabs,padding=12)
            tabs.add(p,text=title)
            return p
        p = tab("性能监控")
        ttk.Checkbutton(p,text="节能预览    降低界面重绘频率，保留识别频率",variable=self.eco,command=self.save_ui).pack(anchor="w")
        cols = ("指标","当前","近一分钟均值","近一分钟峰值")
        self.table = ttk.Treeview(p,columns=cols,show="headings",height=13)
        for col in cols:
            self.table.column(col,width=168,anchor="center")
            self.table.heading(col,text=col)
        scroll=ttk.Scrollbar(p,orient="vertical",command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(in_=p,side="right",fill="y")
        self.table.pack(fill="x",pady=6)
        self.table.tag_configure("alternate",background=C["card"])
        ttk.Label(p,text="最近 60 秒     薄荷绿  抓图     ·     淡紫色  YOLO      /      纵轴 0–100 ms").pack(anchor="w")
        self.chart = tk.Canvas(p,bg=C["plot"],height=112,highlightthickness=0)
        self.chart.pack(fill="both",expand=True)
        p = tab("方案与收藏")
        query = tk.StringVar()
        ttk.Label(p,text="搜索方案    ·    收藏置顶    ·    双击切换").pack(anchor="w")
        ttk.Entry(p,textvariable=query).pack(fill="x",pady=6)
        def listing(p):
            box = tk.Listbox(p,bg=C["side"],fg=C["fg"],font=("Microsoft YaHei UI",11),borderwidth=0,exportselection=False)
            box.pack(fill="both",expand=True,pady=8)
            return box
        box = listing(p)
        names = []
        def refresh(*_):
            names[:] = sorted((n for n in self.plans if query.get().casefold() in n.casefold()),key=lambda n:(n not in self.stars,n))
            box.delete(0,"end")
            for n in names:
                box.insert("end",("★  " if n in self.stars else "    ")+n+("    · 当前" if self.plan==n else ""))
        def act(action):
            if not box.curselection():
                return
            n = names[box.curselection()[0]]
            if action=="收藏":
                self.stars.symmetric_difference_update([n])
                self.save_ui()
            elif action=="切换":
                self.switch_plan(n)
            else:
                new = (simpledialog.askstring("复制方案","新方案名称",initialvalue=n+" 副本",parent=win) or "").strip()
                if not new or any(new.casefold()==x.casefold() for x in self.plans):
                    return
                self.duplicate_plan(n,custom=new,activate=False)
            refresh()
        query.trace_add("write",refresh)
        refresh()
        box.bind("<Double-1>",lambda e:act("切换"))
        for op in ("切换","收藏","复制"):
            ttk.Button(p,text=op,command=lambda a=op:act(a)).pack(side="left",padx=4)
        p = tab("配置恢复")
        import 配置与维护.设置审查 as settings_review85
        ttk.Label(p,text="先比较配置，再恢复到草稿。保留本机连接，保存后才生效。").pack(anchor="w")
        ttk.Button(p,text="查看历史版本与差异",command=lambda:settings_review85.history(self,CFG)).pack(anchor="w",pady=8)
        import 数据与分析.历史记录 as astra_history, 数据与分析.记录复盘 as astra_review
        self._review = astra_review.Replay(self,tab("录像复核"),BASE)
        tabs.bind("<<NotebookTabChanged>>",lambda e: self._review.playing and tabs.select()!=str(self._review.parent) and self._review.toggle())
        astra_history.build(tab("经验对比"),self,BASE)
        p = tab("日志与诊断")
        ttk.Label(p,text="日志显示级别    ·    右键日志切换筛选，双击查看原文").pack(anchor="w")
        level = ttk.Combobox(p,textvariable=self.level,values=["精简","普通","详细","开发者"],state="readonly")
        level.pack(anchor="w",pady=6)
        level.bind("<<ComboboxSelected>>",lambda e:self.save_ui())
        ttk.Label(p,text="最近问题截图    ·    双击打开").pack(anchor="w")
        shots = listing(p)
        files = sorted((_layout.locate(BASE/"日志")).glob("截图_*/*.jpg"),reverse=True)[:100]
        for f in files:
            shots.insert("end",f.parent.name+"   "+f.name)
        shots.bind("<Double-1>",lambda e:shots.curselection() and os.startfile(_layout.locate(files[shots.curselection()[0]])))
        ttk.Label(p,text="共享版只导出汇总数值；原始版含本机日志，请勿外发。").pack(anchor="w")
        ttk.Button(p,text="预览并导出脱敏摘要",command=self.export_diag).pack(anchor="e",pady=6)
        ttk.Button(p,text="仅本地：原始诊断包",command=lambda:self.export_diag(True)).pack(anchor="e",pady=4)

    def export_diag(self, original=False):
        from 配置与维护.诊断导出 import summary,write
        samples=list(self.resources.history)
        if original:
            if not messagebox.askyesno("仅本地，不可外发","原始包含最近 1000 行日志和性能历史，可能含姓名、地址、路径和操作信息。确认仅保存在本地？",default="no",parent=self.panel):
                return
        else:
            preview=json.dumps(summary(samples),ensure_ascii=False,indent=2)
            if not messagebox.askyesno("共享摘要预览",preview+"\n仅导出上面内容？",parent=self.panel):
                return
        prefix="仅本地原始诊断_" if original else "脱敏摘要_"
        fn=filedialog.asksaveasfilename(parent=self.panel,defaultextension=".zip",initialfile=prefix+time.strftime("%Y%m%d_%H%M%S.zip"))
        if fn:
            try:
                write(fn,samples,list(getattr(self,"log_all",())) if original else None)
            except (OSError,ValueError) as exc:
                messagebox.showerror("导出失败",str(exc),parent=self.panel)
