# -*- coding: utf-8 -*-
"""设定页的建立：基本 / 按键 / 人物 / 巡图 / 进阶（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 界面组件.界面布局 import inside,reveal


class PagesMixin:

    def _organize_navigation(self):
        from 界面组件.主题设计 import symbol
        self.nav_images = {n:symbol(self.root,n) for n in ["实时画面",*self.nav_btns]}
        self.btn_home.configure(image=self.nav_images["实时画面"], compound="left")
        primary = ["快速开始", "共用·基本设定","定点挂机","平台巡逻","全图巡逻","抢怪模式"]
        order = [key for key in primary if key in self.nav_btns]
        order += [key for key in self.nav_btns if key not in order]
        for i, key in enumerate(order):
            button = self.nav_btns[key]
            button.configure(text={"共用·按键喝水":"按键与补给","共用·捡掉落物":"掉落拾取","共用·基本设定":"基础设置","共用·进阶":"进阶设置"}.get(key,key.removeprefix("共用·")))
            button.configure(image=self.nav_images[key],compound="left")
            button.grid_configure(row=i//2, column=i%2, pady=(8 if i in (2,3,6,7) else 1,1))
        # 视觉分组变化不改变原有 Alt 数字快捷键。
        keys = ["快速开始","定点挂机","平台巡逻","全图巡逻","抢怪模式"]
        keys += [n for n in self.nav_btns if n not in keys]
        for i, name in enumerate(keys):
            self.root.bind(f"<Alt-Key-{(i+1)%10}>", lambda event, n=name: self.show_page(n), add="+")
        self._page_scroll = {}

    def _build_shortcut_targets(self):
        specs = {
            "快速开始":"设备=游戏在哪|地图=选择挂机地图|模式=选择挂机模式|接花=接花|启动检查=开始前检查",
            "共用·基本设定":"窗口=游戏视窗|双机=双机连接|地图=地图管理|移速与跳跃=角色移速",
            "共用·人物定位":"角色定位=人物识别方式|怪物检测=怪物辨识方式",
            "共用·按键喝水":"按键=通用按键|补给=生命与魔法|会员补给=会员便捷杂货店|转身=转身与范围|增益=定时增益",
            "共用·捡掉落物":"拾取规则=掉落识别与拾取|卷轴门槛=卷轴最低信心|识别确认=同一件要连续",
            "定点挂机":"定点=定点位置|技能=技能清单|归位=站位与归位|无怪=没看到怪|掉台=被撞下去|补漏=定时补漏",
            "抢怪模式":"站位=抢怪站位|技能=技能清单|开关=抢放开关|归位=站位与归位|规则=抢放规则|状态=即时状态",
            "平台巡逻":"范围=平台与范围|技能=技能清单|追怪=攻击与追怪|巡逻选项=巡逻选项",
            "全图巡逻":"路线编辑=巡逻路线",
            "共用·进阶":"绳梯=定位与绳梯|跳跃=起跳、落地|战斗=战斗与掉落|保护=传送门与异常|提示音=测谎/出图提示音|热键=全域热键"
        }
        def controls(p):
            for w in p.winfo_children():
                if w.winfo_manager() or getattr(w,"keep_search",False):
                    if isinstance(w,(ttk.LabelFrame,ttk.Label,tk.Label)):
                        yield w,str(w.cget("text"))
                    yield from controls(w)
        self.jump_targets = {}
        for name,page in self.pages.items():
            entries = list(controls(page))
            buttons = self.jump_targets[name] = []
            for item in specs.get(name,"").split("|"):
                if not item:
                    continue
                title,key = item.split("=")
                target = next((w for w,label in entries if key in label),None)
                if target:
                    buttons.append((title,target))

    def _defer_symbol43(self, widget, label):
        # Windows Tk 8.6 can enumerate fallback fonts for a hidden non-BMP glyph.
        widget._full_label43 = label
        def reveal(event):
            widget.unbind("<Map>", binding)
            widget.configure(text=label)
        binding = widget.bind("<Map>", reveal, add="+")

    def _shortcuts_for(self,name):
        cache=self.__dict__.setdefault("_shortcut_cache",{})
        for child in self.shortcuts.pack_slaves():child.pack_forget()
        if name in cache:
            cache[name].pack(side="left")
            return
        host=cache[name]=ttk.Frame(self.shortcuts)
        host.pack(side="left")
        if name in ("平台巡逻","定点挂机","全图巡逻"):
            import 界面组件.工作台 as studio160
            ttk.Button(host,text="回正路线",style="Jump.TButton",command=lambda:studio160.recovery(self)).pack(side="left")
        for title,target in self.jump_targets[name]:
            ttk.Button(host,text=title,style="Jump.TButton",
                       command=lambda t=target:self._goto_control(name,t)).pack(side="left",padx=2)
        extras = {"全图巡逻":[("加入当前位置",lambda:self._full_route_add(here=True)),("生成路线",self._full_route_generate)],
                  "共用·捡掉落物":[("事件记录",self.open_records),("截图目录",self._open_drop_dir)]}
        for title,action in extras.get(name,[]):
            ttk.Button(host,text=title,style="Jump.TButton",command=action).pack(side="left",padx=2)

    def toggle_sidebar(self):
        if len(self.settings_split.panes())==2:
            self.settings_split.forget(self.sidebar)
            self.sidebar_button.configure(text="展开侧栏")
        else:
            self.settings_split.add(self.sidebar,weight=1)
            self.sidebar_button.configure(text="收起侧栏")
        self.root.after_idle(self._fit_settings_page)

    def _build_index(self, parent):
        panel = tk.Frame(parent, bg=C["side"])
        panel.pack(fill="both", expand=True, pady=6)
        tk.Label(panel, text="查找设置   Ctrl+F", bg=C["side"], fg=C["link"],
                 font="AstraStrong").pack(anchor="w", padx=10, pady=8)
        self.index_query = tk.StringVar()
        rim = tk.Frame(panel,bg=C["border"],padx=2,pady=2)
        rim.pack(fill="x",padx=9)
        entry = ttk.Entry(rim, textvariable=self.index_query,width=10)
        entry.pack(fill="x",expand=True,side="left")
        tk.Button(rim,text="×",command=lambda:self.index_query.set(""),bg=C["field"],fg=C["fg"],relief="flat",cursor="hand2").pack(side="right")
        entry.bind("<FocusIn>",lambda e:rim.configure(bg=C["cyan"]))
        entry.bind("<FocusOut>",lambda e:rim.configure(bg=C["border"]))
        self.index_title = tk.Label(panel, bg=C["side"], fg=C["muted"])
        self.index_title.pack(anchor="w", padx=9, pady=5)
        self.index_list = tk.Listbox(panel, bg=C["side"], fg=C["fg"], relief="flat",
            selectbackground=C["blue"], selectforeground="white", highlightthickness=0,
            exportselection=False, width=18, height=6, activestyle="none")
        self.index_list.pack(fill="both", expand=True, padx=6, pady=4)
        self.index_query.trace_add("write", lambda *_: self._index_refresh())
        self.index_list.bind("<<ListboxSelect>>", self._index_jump)
        def choose(event):
            if self.index_items:
                if not self.index_list.curselection():
                    self.index_list.selection_set(0)
                self._index_jump(event)
            return "break"
        def move(event):
            count=len(self.index_items)
            if count:
                selected=self.index_list.curselection()
                i=((selected[0] if selected else 0)+(1 if event.keysym=="Down" else -1))%count
                self.index_list.selection_clear(0,"end")
                self.index_list.selection_set(i)
                self.index_list.see(i)
            return "break"
        entry.bind("<Down>",move)
        entry.bind("<Up>",move)
        entry.bind("<Return>",choose)
        self.index_list.bind("<Return>",choose)
        self.index_entry85=entry
        entry.bind("<Escape>", lambda e: self.index_query.set(""))
        def focus(event):
            if event.widget.winfo_toplevel() != self.root:
                return
            if not self._cur_page:
                self.show_page("快速开始")
            if len(self.settings_split.panes())==1:
                self.toggle_sidebar()
            entry.focus_set()
            entry.selection_range(0, "end")
            return "break"
        self.root.bind("<Control-f>", focus, add="+")

    def _index_refresh(self,precache=None):
        query = self.index_query.get().strip().casefold()
        if not precache:
            self.index_list.delete(0, "end")
            self.index_items = []
        def visit(widget):
            for child in widget.winfo_children():
                if not child.winfo_manager() and not hasattr(child,"fold_parent") and not getattr(child,"keep_search",False):
                    continue
                if isinstance(child, (ttk.LabelFrame, tk.LabelFrame)) or (isinstance(child, ttk.Label) and child.cget("style") == "Step.TLabel") or (
                        query and isinstance(child, (ttk.Label, tk.Label, ttk.Checkbutton, ttk.Button))):
                    label = str(getattr(child,"_full_label43",None) or child.cget("text")).strip().replace("\n", " ")
                    if label:
                        yield child, label
                yield from visit(child)
        if precache:
            if not query:self._index_cache[precache,False]=list(visit(self.pages[precache]))
            return
        draft=getattr(self,"draft_fields85",None)
        words=query.split()
        def page_title(name):
            return {"共用·基本设定":"基础设置","共用·进阶":"进阶设置","共用·按键喝水":"按键与补给"}.get(name,name.removeprefix("共用·"))
        def matches(text):
            return all(word in text.casefold() for word in words)
        if query and draft:
            for key,items in draft.fields.items():
                caption=draft.names.get(key,key)
                name,control=next(((n,w) for n,w in items if n==self._cur_page),items[0])
                if matches(f"{caption} {key}") or (len(words)>1 and matches(f"{name} {page_title(name)} {caption} {key}")):
                    self.index_items.append((name,control))
                    display=caption if caption==key or query not in key.casefold() else key
                    self.index_list.insert("end",f"{name.removeprefix('共用·')} · {display}")
        for name, page in self.pages.items():
            if not query and name != self._cur_page:
                continue
            if query and (query in name.casefold() or query in page_title(name)):
                self.index_items.append((name, page))
                self.index_list.insert("end", name)
            cache=self.__dict__.setdefault("_index_cache",{})
            key=(name,bool(query))
            if key not in cache:cache[key]=list(visit(page))
            for child, label in cache[key]:
                if query and not (matches(label) or (len(words)>1 and matches(name+" "+page_title(name)+" "+label))):continue
                self.index_items.append((name, child))
                prefix = name.removeprefix("共用·") + " · " if query else ""
                self.index_list.insert("end", prefix + label[:28])
        count = len(self.index_items)
        self.index_title.configure(text=(f"{count} 项  ·  ↑↓ 选择  Enter 定位" if query else f"本页分区  ·  {count}") if count else
                                   ("无匹配  ·  Esc 清空" if query else "输入关键词查找其他页面"))

    def _index_jump(self, event):
        if not self.index_items:
            return
        sel = self.index_list.curselection()
        if event and not sel:
            return
        name, target = self.index_items[sel[0] if event else 0]
        self._goto_control(name,target)

    def _setup_folds(self):
        styles=ttk.Style(self.root)
        styles.configure("Section85.TLabelframe.Label",font="AstraStrong",foreground=C["cyan"])
        styles.configure("Section85.TLabelframe",borderwidth=1,relief="solid")
        for page in self.pages.values():
            for section in page.winfo_children():
                if isinstance(section,ttk.LabelFrame) and not section.cget("style"):
                    section.configure(style="Section85.TLabelframe")
        styles.configure("Closed85.TLabelframe",borderwidth=0,relief="flat")
        self._folds = {}
        for section in (*self.pages["共用·基本设定"].winfo_children(), *self.pages["共用·进阶"].winfo_children()):
            if not isinstance(section,ttk.LabelFrame):
                continue
            rows = [c for c in section.winfo_children() if c.winfo_manager()=="grid"]
            if not rows:
                continue
            title = section.cget("text")
            button = ttk.Button(section,style="Fold.TButton",
                                command=lambda f=section:self._fold_section(f))
            section.configure(labelwidget=button)
            # 保留一行最小尺寸，最后一个参数隐藏后 Tk 仍会重新计算分组高度。
            ttk.Frame(section,width=1,height=1).grid(row=section.grid_size()[1],column=0)
            section.open_style85=section.cget("style")
            section.open_padding85=section.cget("padding")
            self._folds[section] = (button,title,rows)
            for row in rows:
                row.fold_parent = section
            section.initial_open85 = (title.startswith("①") or title.startswith("②") and self.vars["RUN_MODE"][0].get()=="双机"
                                      if section.master is self.pages["共用·基本设定"] else title in ("定位与绳梯","传送门与异常保护"))
            self._fold_section(section,section.initial_open85)

    def _fold_section(self,section,opened=None):
        button,title,rows = self._folds[section]
        if opened is None:
            opened = not rows[0].winfo_manager()
        if not opened and inside(self.root.focus_get(),section):
            button.focus_set()
        for row in rows:
            if opened:
                row.grid()
            else:
                row.grid_remove()
        section.configure(style=section.open_style85 if opened else "Closed85.TLabelframe",
                          padding=section.open_padding85 if opened else 0)
        button.configure(text=("−  " if opened else "+  ")+title)
        if self.pages.get(getattr(self,"_cur_page",None)) is section.master:
            self.root.after_idle(self._fit_settings_page)

    def _goto_control(self,name,target):
        if name=="全图巡逻" and hasattr(self,"select60"):self.select60("巡逻路线")
        self.show_page(name)
        section=next((k for k,w in self.jump_targets.get(name,()) if w is target),None)
        if section:
            self.section55=section
            if hasattr(self,'hub85'):self.hub85.sync(name,section)
        if name=="快速开始" and inside(target,getattr(self,"q_details",None)):
            self._set_quick_details(True)
            self.page_inner.update_idletasks()
            self._fit_settings_page()
            self.page_inner.update_idletasks()
        node = target
        while node is not None:
            if node in self._folds:
                if not self._folds[node][2][0].winfo_manager():
                    self._fold_section(node,True)
                    self.page_inner.update_idletasks()
                break
            node = node.master
        def scroll():
            if self._cur_page == name and target.winfo_exists():
                if isinstance(target,(ttk.Label,tk.Label)):
                    before = target.cget("foreground")
                    if not hasattr(target,"original_fg"):
                        target.original_fg = before
                    target.configure(foreground=C["cyan"])
                    target.after(900,lambda:target.configure(foreground=target.original_fg))
                if isinstance(target,(ttk.Entry,tk.Entry,ttk.Spinbox,tk.Spinbox)):
                    target.focus_set()
                    target.selection_range(0,"end")
                    reveal(self.page_canvas,target)
                y = target.winfo_rooty() - self.page_inner.winfo_rooty()
                self.page_canvas.yview_moveto(max(0, y-12) / max(1, self.page_inner.winfo_height()))
        self.root.after_idle(lambda:self.root.after_idle(scroll))

    def _page_wheel(self, e):
        # 只有游标在设定页上时才卷动设定页
        w = self.root.winfo_containing(e.x_root, e.y_root)
        while w is not None:
            if w is self.page_canvas:
                self.page_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
                return
            if w is getattr(self, "side_canvas", None):             # 左边选单
                self.side_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
                return
            w = getattr(w, "master", None)

    def _cover_home85(self,covered):
        # 保留主页的布局树，同时隔离不可见控件的键盘遍历。
        if not covered:
            for w,value in self.__dict__.pop('_home_tab85',{}).items():
                if w.winfo_exists():w.configure(takefocus=value)
            return
        if inside(self.root.focus_get(),self.home_frame):
            self.btn_home.focus_set()
        saved=self._home_tab85={}
        stack=[self.home_frame]
        while stack:
            w=stack.pop()
            if isinstance(w,tk.Toplevel):continue
            stack.extend(w.winfo_children())
            if isinstance(w,(ttk.Frame,tk.Frame,ttk.Label,tk.Label,ttk.Separator)):continue
            try:value=w.cget('takefocus')
            except tk.TclError:continue
            if str(value)!='0':
                saved[w]=value
                w.configure(takefocus=0)

    def _reveal_editor_focus(self,event):
        w=event.widget
        if getattr(self,'_view_target',None)=='pip' and inside(w,self.home_frame):
            self.btn_home.focus_set()
            return
        for panel in (self.side_canvas,self.page_canvas):
            if w is not panel and inside(w,panel):
                def apply(target=w,canvas=panel):
                    if target.winfo_exists() and self.root.focus_get() is target:
                        reveal(canvas,target)
                self.root.after_idle(apply)
                break

    def _fit_settings_page(self):
        page = self.pages.get(getattr(self, "_cur_page", None))
        if page is None:
            return
        viewport = self.page_canvas.winfo_width()
        required = page.winfo_reqwidth()
        split = self.settings_split
        height=page.winfo_reqheight()
        sig=(page,viewport,required,height,len(split.panes()))
        if sig==getattr(self,"_fit_sig",None):return
        self._fit_sig=sig
        self.page_inner.config(height=max(1,height))
        if (viewport > 10 and required > viewport and len(split.panes())==2
                and "settings_split" not in getattr(self,"prefs",{})):
            pos = split.sashpos(0)
            goal = min(split.winfo_width()-169,pos+required-viewport+2)
            if goal > pos:
                split.sashpos(0,goal)
        self.page_canvas.itemconfigure(self._page_win, width=max(viewport, required))
        if required > viewport:
            self.page_hscroll.grid()
        else:
            self.page_hscroll.grid_remove()

    def show_page(self, name):
        """打开设定页，右侧保留小画面。"""
        if getattr(self,'monitor55',False):
            import 界面组件.界面框架55 as ui55
            ui55.monitor(self,False)
        self.section55=None
        if hasattr(self,'hub85'):self.hub85.sync(name)
        if getattr(self, "_cur_page", None) == name:
            return
        if getattr(self, "_cur_page", None):
            self._page_scroll[self._cur_page] = self.page_canvas.yview()[0]
        start=time.perf_counter()
        from 配置与维护.诊断与恢复 import diag
        if getattr(self,"_cur_page",None):
            old=self.pages[self._cur_page]
            if inside(self.root.focus_get(),old):
                self.btn_home.focus_set()
            old.place_forget()
            self.nav_btns[self._cur_page].configure(style="Nav.TButton")
        self.root.after_idle(lambda:self.root.after(0,lambda:diag.timing(name,(time.perf_counter()-start)*1000)))
        page=self.pages[name]
        if not getattr(page,"_fit_on_resize",False):
            page.bind("<Configure>",lambda e,n=name:self._fit_settings_page() if n==self._cur_page else None,add="+")
            page._fit_on_resize=True
        # 先在不可见的画布窗口内布局，避免首次映射时逐控件重复绘制。
        canvas=self.page_canvas
        if getattr(self,"_view_target","home")=="pip" and not self._page_scroll.get(name,0):
            canvas.itemconfigure(self._page_win,state="hidden")
            def reveal_page():
                if canvas.winfo_exists():canvas.itemconfigure(self._page_win,state="normal")
            if name in ("共用·进阶","共用·基本设定") and 1.1<getattr(self,"_ui_scale85",1)<1.75:
                self.root.after_idle(lambda:self.root.after(0,reveal_page))
            else:
                self.root.after_idle(lambda:self.root.after_idle(reveal_page))
        page.place(x=0,y=0,relwidth=1)
        page.lift()
        self.nav_btns[name].configure(style="NavOn.TButton")
        self.btn_home.configure(style="Nav.TButton")
        self.page_title.config(text=self.nav_btns[name].cget("text"))
        self._shortcuts_for(name)
        self.page_tip.configure(text={
            "快速开始":"先选方案和窗口，首次运行可勾选只看不按。",
            "共用·基本设定":"先确认游戏窗口，按需展开连接与地图。Ctrl+F 查找参数。",
            "共用·人物定位":"对照右侧预览检查角色、朝向与梯子。按 Ctrl+F 查找设置。",
            "共用·按键喝水":"核对键位与血蓝阈值，切换职业前先保存当前设置。",
            "共用·捡掉落物":"先设置识别类别，再检查拾取范围和返回路线。",
            "定点挂机":"确认目标平台和定点，再调整左右容差。安全区由定点和容差共同决定。",
            "抢怪模式":"检查目标范围、技能优先级和返回条件。",
            "平台巡逻":"先选平台，再设左右边界。留空时使用平台安全范围。",
            "全图巡逻":"按访问顺序编辑站点，保存前检查相邻站点和最后一站的返回路径。",
            "共用·进阶":"提示音可直接试听。修改后按 Ctrl+S 保存，F6 查看性能与配置备份。"
        }.get(name,"Ctrl+F 查找设置    ·    Ctrl+S 保存"))

        self._cur_page = name
        self._fit_settings_page()
        if hasattr(self,'draft_fields85'):self.draft_fields85.switch()
        if hasattr(self, "index_query"):
            self._index_refresh()
        if self.page_canvas.xview()[0]:self.page_canvas.xview_moveto(0)
        self.root.after_idle(self._fit_settings_page)
        self.root.after_idle(lambda: self._cur_page == name and self.page_canvas.yview_moveto(self._page_scroll.get(name, 0)))
        if name=="快速开始":
            self._quick_next=0
            self._quick_update()
        if getattr(self, "_view_target", "home") != "pip":
            if not getattr(self,"_home_unmapped85",False):self._cover_home85(True)
            self.set_frame.place(x=0,y=0,relwidth=1,relheight=1)
            self.set_frame.lift()
            self._view_target = "pip"
            self._render_out = None

    def show_home(self):
        """回到大的实时画面。"""
        if getattr(self, "_cur_page", None):
            self._page_scroll[self._cur_page] = self.page_canvas.yview()[0]
            old=self.pages[self._cur_page]
            if inside(self.root.focus_get(),old):
                self.btn_home.focus_set()
            old.place_forget()
        if getattr(self, "_view_target", "home") != "home":
            self.set_frame.place_forget()
            self._cover_home85(False)
            self._view_target = "home"
            self._render_out = None
        if getattr(self,"_home_unmapped85",False):
            self.home_frame.pack(fill="both",expand=True)
            self._home_unmapped85=False
        if self._cur_page in self.nav_btns:
            self.nav_btns[self._cur_page].configure(style="Nav.TButton")
        self.btn_home.configure(style="NavOn.TButton")
        self._cur_page = None
        if getattr(self,"_log_scroll85",False):self._follow_log85()
        if vars(self).pop("_pending_charts85",False):
            self._draw_exp_curve()
            self._draw_progress(self.exp_progress,self._home_exp_pct)
        if vars(self).pop("_pending_topo85",False):self._queue_topo_layout()
        if hasattr(self,'draft_fields85'):self.draft_fields85.switch()
        self.section55=None
        if hasattr(self,'hub85'):self.hub85.render(None,None)

    def open_readme(self, which="使用说明"):
        if which=="使用说明":
            from 界面组件.工作台 import help_page
            return help_page(self)
        names = ("使用说明.txt",) if which in ("文本说明","使用说明") else ("更新日志.txt",)
        for n in names:
            path = _layout.locate(os.path.join(APP_DIR, n))
            if os.path.exists(_layout.locate(path)):
                if sys.platform == "win32":
                    os.startfile(_layout.locate(path))
                return
        messagebox.showinfo(which, f"找不到 {names[0]}")

    def _row(self, parent, r, label, widget, hint=None):
        widget._caption85=label
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=4, pady=3)
        widget.grid(row=r, column=1, sticky="ew", padx=4, pady=3)
        if hint:
            ttk.Label(parent, text=hint, foreground=C["muted"], wraplength=150).grid(row=r, column=2, sticky="w")

    def _hotkey_var85(self,key,default):
        return self.vars[key][0] if key in self.vars else self._var(key,default=default)

    def _var(self, key, kind="str", default=""):
        v = {"str": tk.StringVar, "int": tk.IntVar, "float": tk.DoubleVar, "bool": tk.BooleanVar,
             "optint": tk.StringVar}[kind](value=default)
        self.vars[key] = (v, kind)
        if kind in ('int','float','optint'):
            self.__dict__.setdefault('_defaults85',{})[key]=default if kind=='optint' or default!='' else None
        return v

    def _tab(self, nb, title):
        """建立一个设定页，并在左侧选单加一个按钮。"""
        name = self.PAGE_NAMES.get(title, title)
        f = ttk.Frame(self.page_inner, padding=8)
        f.columnconfigure(1, weight=1)
        self.pages[name] = f
        i = len(self.nav_btns)
        b = ttk.Button(self.nav, text=name, style="Nav.TButton", command=lambda n=name: self.show_page(n))
        b.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
        self.nav_btns[name] = b
        return f

    def _tab_basic(self, nb):
        f = self._tab(nb, "基本")

        def section(r, title):
            lf = ttk.LabelFrame(f, text=title, padding=6)
            lf.grid(row=r, column=0, columnspan=3, sticky="ew", padx=2, pady=(2, 8))
            lf.columnconfigure(1, weight=1)
            return lf

        # ① 游戏视窗
        g = section(0, "① 游戏视窗")
        wf = ttk.Frame(g)
        self.cmb_win = self._window_picker(wf)
        self._row(g, 0, "绑定游戏视窗", wf)
        self._row(g, 1, "标题关键字", ttk.Entry(g, textvariable=self._var("WINDOW_KEYWORD")), "包含即可")
        self._row(g, 2, "画面撷取方式", ttk.Combobox(g, textvariable=self._var("CAPTURE_METHOD", default="auto"),
                                                  values=["auto", "window", "wgc", "screen"], state="readonly", width=10),
                  "wgc=按绑定视窗撷取（Windows 10 1903+）")
        ttk.Checkbutton(g, text="开始挂机时自动切到游戏视窗", variable=self._var("FOCUS_GAME_ON_START", "bool", True)
                        ).grid(row=3, column=0, columnspan=3, sticky="w", padx=4)
        ttk.Label(g, text="切换游戏焦点不会自动收起 Astra。迷你面板可从右上角手动打开。", foreground=C["muted"]).grid(
            row=5, column=0, columnspan=3, sticky="w", padx=4, pady=(2, 0))
        self._row(g, 7, "开始前倒数(秒)", ttk.Spinbox(g, from_=0, to=10, increment=1, width=8,
                                                    textvariable=self._var("START_COUNTDOWN", "int", 3)),
                  "按开始后倒数，让你切回游戏；0=马上开始")
        self._row(g, 6, "预览流畅度", ttk.Combobox(g, textvariable=self._var("PREVIEW_FPS", default="普通"),
                                                values=list(self.PREVIEW_FPS_CHOICES), state="readonly", width=10),
                  "预览上限 8 / 24 / 30 / 45 帧，实际受采集速度影响")

        # ② 双机
        rf = section(1, "② 双机连接 · 游戏机需启动代理")
        self._var("RUN_MODE", default="本机")
        ttk.Label(rf, text="本机／双机在『快速开始』⓪ 或首页画面上方切换；这里只是 IP 等资料。",
                  foreground=C["muted"]).grid(row=9, column=0, columnspan=3, sticky="w")
        ttk.Label(rf, text="IP").grid(row=0, column=0, sticky="w")
        ttk.Entry(rf, textvariable=self._var("REMOTE_HOST", default="")).grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Label(rf, text="仅限可信局域网", foreground=C["muted"]).grid(row=0, column=2, sticky="w")
        ttk.Label(rf, text="连接埠").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(rf, textvariable=self._var("REMOTE_PORT", "int", 47600), width=8).grid(row=1, column=1, sticky="w",
                                                                                        padx=4)
        ttk.Label(rf, text="连线码").grid(row=2, column=0, sticky="w")
        ttk.Entry(rf, textvariable=self._var("REMOTE_TOKEN", default=""), show="*", width=10).grid(row=2, column=1, sticky="w",
                                                                                       padx=4)
        ttk.Button(rf, text="连线 / 测试", command=self.test_remote).grid(row=2, column=2, sticky="e")
        self.lbl_remote = ttk.Label(rf, text="", foreground=C["link"], wraplength=380)
        self.lbl_remote.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # ③ 地图管理
        mf = section(2, "③ 地图管理")
        self.lbl_map = ttk.Label(mf, text="", foreground=C["link"], wraplength=380)
        self.lbl_map.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))
        rn = ttk.Frame(mf)
        self.v_map_zh = tk.StringVar()
        ttk.Entry(rn, textvariable=self.v_map_zh, width=14).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(rn, text="存名称", command=self._save_map_zh).pack(side=tk.LEFT, padx=4)
        self._row(mf, 1, "目前地图中文名", rn)
        ttk.Separator(mf).grid(row=2, column=0, columnspan=3, sticky="ew", pady=6)
        ttk.Label(mf, text="汇入地图：填地图 ID（逗号分开），再选一种来源", foreground=C["fg"]).grid(
            row=3, column=0, columnspan=3, sticky="w")
        ttk.Entry(mf, textvariable=self._var("MAP_PACK", default="101030110, 101030111, 101030112, 105090312, 105090311, 211040200")).grid(
            row=4, column=0, columnspan=3, sticky="ew", pady=(2, 4))
        bt = ttk.Frame(mf)
        bt.grid(row=5, column=0, columnspan=3, sticky="ew")
        for txt, src in (("📦 MXD 地图包（推荐）", "mxd"), ("📦 北斗客户端", "client"), ("⬇ 上网下载", "api")):
            button = ttk.Button(bt, text=txt.lstrip("📦 "), command=lambda s_=src: self.download_pack(source=s_))
            if txt.startswith("📦"):
                self._defer_symbol43(button, txt)
            button.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Label(mf, text="MXD 地图包（maps_json.zip）：主要来源；北斗客户端有同一张图时，会顺便补上中文名、中文怪物名和小地图原图。\n"
                           "北斗客户端：直接读游戏里的地图档，MXD 包里没有的地图用这个。\n"
                           "上网下载：maplestory.io 的原版资料，已经有的地图会跳过；也会顺便下载怪物图、切梯子模板。",
                  foreground=C["muted"], wraplength=390, justify="left").grid(row=6, column=0, columnspan=3,
                                                                              sticky="w", pady=(4, 6))
        rg = ttk.Frame(mf)
        rg.grid(row=10, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(rg, text="按区域汇入").pack(side=tk.LEFT)
        self.v_region_src = tk.StringVar(value="官方客户端")
        cs = ttk.Combobox(rg, textvariable=self.v_region_src, values=["官方客户端", "MXD 地图包", "北斗客户端"],
                          state="readonly", width=11)
        cs.pack(side=tk.LEFT, padx=4)
        cs.bind("<<ComboboxSelected>>", lambda e: self.cmb_region.set(""))
        self.cmb_region = ttk.Combobox(rg, state="readonly", width=34, postcommand=self._region_list)
        self.cmb_region.pack(side=tk.LEFT, padx=4)
        self.v_region_mobs = tk.BooleanVar(value=True)
        ttk.Checkbutton(rg, text="只要有怪的图", variable=self.v_region_mobs).pack(side=tk.LEFT)
        ttk.Button(rg, text="汇入整个区域", command=self.import_region).pack(side=tk.LEFT, padx=4)
        ttk.Label(mf, text="一次汇入一整个区域。官方客户端（怀旧服）有金银岛、天空之城、冰封雪域；其他区域选『北斗客户端』。"
                           "注意：要用跟你玩的游戏同一个来源，小地图大小不同会定位不准。"
                           "已经有的地图不会覆盖；不下载怪物图和梯子模板，用的时候在『人物定位』再下载（用 YOLO 就不用）。",
                  foreground=C["muted"], wraplength=390, justify="left").grid(row=11, column=0, columnspan=3,
                                                                              sticky="w", pady=(2, 0))
        self._row(mf, 7, "北斗客户端资料夹", self._path_row(mf, "CLIENT_DIR", os.path.join("北斗客户端", "BeiDou-Client"),
                                                         self._pick_client))
        self._row(mf, 8, "MXD 地图包", self._path_row(mf, "MXD_JSON", "maps_json.zip", self._pick_mxd))
        self._row(mf, 12, "官方客户端资料夹", self._path_row(mf, "MXD_CLIENT", "D:\\MXD", self._pick_mxd_client),
                  "按区域汇入用")
        self._var("MAP_JSON")
        self._row(mf, 9, "手动选地图档", self._path_row(mf, "MAP_JSON", None, self.pick_map), "一般不用动")
        # 旧介面元件：其他地方还会用到，保留但不显示（选地图、定点平台都在『快速开始』）
        self.v_map_id = tk.StringVar(value="101030112")
        self.cmb_maps = ttk.Combobox(mf, state="readonly", postcommand=self._refresh_local_maps)
        self.cmb_home = ttk.Combobox(mf, state="readonly")
        self.cmb_home.bind("<<ComboboxSelected>>", lambda e: self._home_from_combo())
        self._var("HOME_PLATFORM", "int", 5)
        self._var("MODE", default="fixed")
        self.v_home_x = tk.StringVar(value="")

        # ④ 角色物理
        pf = section(3, "④ 角色移速与跳跃")
        ttk.Label(pf, text="移动速度 %").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        ttk.Spinbox(pf, from_=100, to=140, increment=1, width=6,
                    textvariable=self._var("SPEED_PCT", "int", 100)).grid(row=0, column=1, sticky="w")
        ttk.Label(pf, text="跳跃力 %").grid(row=0, column=2, sticky="w", padx=(12, 4))
        ttk.Spinbox(pf, from_=100, to=123, increment=1, width=6,
                    textvariable=self._var("JUMP_PCT", "int", 100)).grid(row=0, column=3, sticky="w")
        ttk.Checkbutton(pf, text="依移速/跳跃自动计算移动参数（停止提前量、起跳离边缘、跳梯力道）",
                        variable=self._var("AUTO_PHYSICS", "bool", True)).grid(row=2, column=0, columnspan=4,
                                                                               sticky="w", padx=4)
        from 数据与分析.国服数据 import motion, update_ui
        row=ttk.Frame(pf);row.grid(row=4,column=0,columnspan=4,sticky="w")
        ttk.Label(row,text="国服物理参数已加载" if motion() else "资料库不可用，使用兼容参数").pack(side=tk.LEFT)
        ttk.Button(row,text="更新国服资料库",command=lambda:update_ui(self)).pack(side=tk.LEFT,padx=10)
        self.lbl_phys = ttk.Label(pf, text="", foreground=C["link"])
        self.lbl_phys.grid(row=3, column=0, columnspan=4, sticky="w", padx=4, pady=(0, 4))

    def _loot_excl_refresh(self):
        n = len([k for k in (self.vars["LOOT_EXCLUDE"][0].get() or "").split(",") if k.strip()])
        if hasattr(self, "lbl_loot_excl"):
            self.lbl_loot_excl.config(text=f"不捡 {n} 种" if n else "全部都捡")

    def _model_drop_classes(self):
        """从 YOLO 模型的 model_meta.json 读：值钱掉落物的类别名，和每张图会掉哪些（类别编号）。"""
        mp = (self.vars["YOLO_MODEL"][0].get() or "").strip() if "YOLO_MODEL" in self.vars else ""
        if mp and not os.path.isabs(mp):
            mp = _layout.locate(os.path.join(APP_DIR, mp))
        try:
            with open(os.path.join(os.path.dirname(mp), "model_meta.json"), encoding="utf-8") as f_:
                meta = json.load(f_)
        except Exception:
            return {}, {}
        names = {int(k): str(v) for k, v in (meta.get("names") or {}).items()}
        if not meta.get("class_kinds"):
            # 新训练的模型还没分类过：用训练集清单补上 class_kinds（跟挂机启动时做的一样），再读一次
            try:
                import 视觉识别.模型检测 as _yd
                mpath = os.path.join(os.path.dirname(mp), "model_meta.json")
                o = _yd.YoloDetector.__new__(_yd.YoloDetector)
                o.names, o.kind, o.valuable_names, o._drop_idx = dict(names), {}, set(), None
                o._apply_class_kinds(mpath)
                with open(_layout.locate(mpath), encoding="utf-8") as f_:
                    meta = json.load(f_)
            except Exception:
                pass
        kinds = meta.get("class_kinds") or {}
        drops = {i: n for i, n in names.items() if kinds.get(str(i)) == "valuable"}
        self._drop_item_class = meta.get("drop_item_class") or {}
        return drops, meta.get("map_drop_classes") or {}

    def _pick_loot_items(self):
        """列出模型认得的值钱掉落物（这张图会掉的排前面），勾选要捡的；没勾的写进 LOOT_EXCLUDE。"""
        drops, per_map = self._model_drop_classes()
        if not drops:
            messagebox.showinfo("选择要捡的装备", "目前的 YOLO 模型没有『独立的值钱掉落物类别』（或找不到 model_meta.json）。")
            return
        md = getattr(self, "md", None)
        here, src = set(), ""
        if md is not None:
            try:                                           # 本图掉落.json → 国服官方怪物图鉴（MonsterBook）
                import 数据与分析.掉落表 as drop_table
                items, isrc = drop_table.items_for_map(APP_DIR, self._client_dir(), md, self.log)
                items = items or set()
                cmap = getattr(self, "_drop_item_class", {}) or {}
                here = {cmap[str(i)] for i in items if str(i) in cmap}
                src = f"依{isrc}：本图会掉 {len(items)} 种装备/卷轴，模型认得其中 {len(here)} 种" if here else ""
            except Exception:
                here = set()
            if not here:
                here = set(per_map.get(str(md.id), []))
                src = "依训练集生成器的设定（官方怪物图鉴里找不到这张图的怪）" if here else ""
        excl = {k.strip() for k in (self.vars["LOOT_EXCLUDE"][0].get() or "").split(",") if k.strip()}
        w = tk.Toplevel(self.root)
        w.title("选择要捡的装备")
        w.configure(bg=C["bg"])
        w.geometry("460x620")
        ttk.Label(w, text=("这张图会掉的排前面（★）。" + src if here else "找不到这张图的掉落资料，列出全部。")
                  + "\n卷轴不管勾不勾都一定捡。", foreground=C["muted"], wraplength=430,
                  justify="left").pack(anchor="w", padx=10, pady=6)
        top = ttk.Frame(w)
        top.pack(fill=tk.X, padx=10)
        box = ScrolledText(w, bg=C["card"], relief="flat", cursor="arrow")
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
        vs = {}
        order = sorted(drops.items(), key=lambda kv: (kv[0] not in here, kv[1]))
        for i, n in order:
            v = tk.BooleanVar(value=n not in excl)
            vs[n] = v
            cb = tk.Checkbutton(box, text=("★ " if i in here else "　 ") + n, variable=v, bg=C["card"], fg=C["fg"],
                                selectcolor=C["bg"], activebackground=C["card"], anchor="w")
            box.window_create(tk.END, window=cb)
            box.insert(tk.END, "\n")
        box.config(state=tk.DISABLED)

        def set_all(val, only_here=False):
            for i, n in order:
                if not only_here or i in here:
                    vs[n].set(val)
        ttk.Button(top, text="全选", command=lambda: set_all(True)).pack(side=tk.LEFT)
        ttk.Button(top, text="全不选", command=lambda: set_all(False)).pack(side=tk.LEFT, padx=4)
        if here:
            ttk.Button(top, text="只选这张图的", command=lambda: (set_all(False), set_all(True, True))).pack(side=tk.LEFT)

        def ok():
            self.vars["LOOT_EXCLUDE"][0].set(",".join(n for n, v in vs.items() if not v.get()))
            self.save_config(quiet=True)
            w.destroy()
        bf = ttk.Frame(w)
        bf.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Button(bf, text="确定", style="Blue.TButton", command=ok).pack(side=tk.RIGHT)
        ttk.Button(bf, text="取消", command=w.destroy).pack(side=tk.RIGHT, padx=6)

    def _reset_exit_learn(self):
        """清掉梯子校正.json 里『跳下梯子起跳高度』学到的值（exit:…），下次从预设重新学。"""
        p = _layout.locate(os.path.join(APP_DIR, "梯子校正.json"))
        try:
            with open(_layout.locate(p), encoding="utf-8") as f_:
                d = json.load(f_)
        except Exception:
            d = {}
        n = sum(1 for k in d if k.startswith("exit:"))
        d = {k: v for k, v in d.items() if not k.startswith("exit:")}
        try:
            with open(_layout.locate(p), "w", encoding="utf-8") as f_:
                json.dump(d, f_, ensure_ascii=False, indent=1)
        except Exception:
            pass
        self.log(f"🪜 已清掉 {n} 条梯子的起跳高度，下次从预设重新学")

    def _open_drop_dir(self):
        d = _layout.locate(os.path.join(APP_DIR, "掉落截图"))
        os.makedirs(_layout.locate(d), exist_ok=True)
        if sys.platform == "win32":
            os.startfile(_layout.locate(d))

    def _pick_alert_sound(self):
        p = filedialog.askopenfilename(title="选择提示音（.wav）", filetypes=[("WAV 音效", "*.wav"), ("全部", "*.*")])
        if p:
            self.vars["ALERT_SOUND"][0].set(self._rel(p))

    def _test_alert(self):
        bot.alert_beep(2, self.vars["ALERT_SOUND"][0].get())

    def _path_row(self, parent, key, default, picker):
        fr = ttk.Frame(parent)
        v = self.vars[key][0] if key in self.vars else self._var(key, default=default or "")
        ttk.Entry(fr, textvariable=v).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(fr, text="…", width=3, command=picker).pack(side=tk.LEFT, padx=2)
        return fr

    def _tab_keys(self, nb):
        f = self._tab(nb, "按键/技能")      # 共用按键 / 喝水 / 增益（攻击技能在各模式页）

        def keybox(parent, key, default):
            return ttk.Combobox(parent, textvariable=self._var(key, default=default), values=KEY_CHOICES, width=10)

        ttk.Label(f, text="这一页所有模式共用，跟着『方案』走（左上角切换方案）。", foreground=C["link"]).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 4))
        gk = ttk.LabelFrame(f, text="通用按键", padding=6)
        gk.grid(row=1, column=0, columnspan=3, sticky="ew", padx=2, pady=(0, 8))
        gk.columnconfigure(1, weight=1)
        self._row(gk, 0, "跳跃", keybox(gk, "KEY_JUMP", "alt"))
        self._row(gk, 1, "捡取", keybox(gk, "KEY_PICKUP", "z"))

        # 喝水
        hp = ttk.LabelFrame(f, text="生命与魔法补给", padding=6)
        hp.grid(row=5, column=0, columnspan=3, sticky="ew", padx=2, pady=8)
        hp.columnconfigure(1, weight=1)
        ttk.Checkbutton(hp, text="读取 HP/MP 并自动喝水",
                        variable=self._var("USE_HP_CHECK", "bool", False)).grid(row=0, column=0, columnspan=3,
                                                                                sticky="w")
        self._row(hp, 1, "红水键", keybox(hp, "KEY_HP_POT", "delete"))
        self._row(hp, 2, "蓝水键", keybox(hp, "KEY_MP_POT", ""), "空白=不用")
        self._row(hp, 3, "HP 低于喝水", ttk.Spinbox(hp, from_=0.1, to=0.95, increment=0.05,
                                                   textvariable=self._var("HP_POT_BELOW", "float", 0.6), width=8))
        self._row(hp, 4, "MP 低于喝水", ttk.Spinbox(hp, from_=0.1, to=0.95, increment=0.05,
                                                   textvariable=self._var("MP_POT_BELOW", "float", 0.3), width=8))

        # 转身 / 范围余量（所有模式共用）
        supply = ttk.LabelFrame(f, text="会员便捷杂货店 · 火枪 / 标飞", padding=6)
        supply.grid(row=9,column=0,columnspan=3,sticky="ew",pady=8)
        for i,(key,label,default) in enumerate([
            ("ENABLED","启用自动补给",False),("START","启动时检查",False),
            ("ALERT","识别缺弹提示",True),("SHOT","失败留图",True)]):
            ttk.Checkbutton(supply,text=label,variable=self._var("AMMO_"+key,"bool",default)).grid(row=i//2,column=i%2,sticky="w")
        for i,(key,label,low,high,default) in enumerate([
            ("MINUTES","检查间隔（分钟）",1,240,30),("WAIT_MS","操作间隔（毫秒）",500,3000,500),
            ("RETRIES","画面复核重试",0,5,2)],2):
            ttk.Label(supply,text=label).grid(row=i,column=0,sticky="w")
            ttk.Spinbox(supply,from_=low,to=high,width=8,textvariable=self._var("AMMO_"+key,"int",default)).grid(row=i,column=1,sticky="w")
        ttk.Label(supply,text="会花费游戏金币。双机需新版代理，游戏窗口保持前台。").grid(row=5,column=0,columnspan=2,sticky="w")

        sdf = ttk.LabelFrame(f, text="转身与范围余量（所有模式共用）", padding=6)
        sdf.grid(row=6, column=0, columnspan=3, sticky="ew", padx=2, pady=8)
        em = ttk.Frame(sdf)
        em.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(em, text="边缘余量").pack(side=tk.LEFT)
        ttk.Spinbox(em, from_=-60, to=60, increment=5, width=5,
                    textvariable=self._var("SKILL_MOB_MARGIN", "int", 0)).pack(side=tk.LEFT, padx=4)
        ttk.Label(em, text="px（正＝范围边上的怪也算；负＝往里缩。常对着空气放技能就调负）",
                  foreground=C["muted"]).pack(side=tk.LEFT)
        sd = ttk.Frame(sdf)
        sd.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(sd, text="有方向的技能不来回转身：另一边多", variable=self._var("SIDE_STICKY", "bool", True)).pack(side=tk.LEFT)
        ttk.Spinbox(sd, from_=0, to=10, increment=0.5, width=4,
                    textvariable=self._var("SIDE_SWITCH_MORE", "float", 0.5)).pack(side=tk.LEFT, padx=4)
        ttk.Label(sd, text="只以上（隔壁平台的怪算半只）、或有怪贴近").pack(side=tk.LEFT)
        ttk.Spinbox(sd, from_=0, to=150, increment=5, width=4,
                    textvariable=self._var("SIDE_FACE_CLOSE", "int", 40)).pack(side=tk.LEFT, padx=4)
        ttk.Label(sd, text="px 才转身", foreground=C["muted"]).pack(side=tk.LEFT)
        ttk.Label(f, text="攻击技能（主技能、副技能、技能清单、打怪范围）每个模式各自一套，在『定点挂机』『平台巡逻』『抢怪模式』页里设。",
                  foreground=C["link"], wraplength=600).grid(row=2, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 6))

        # 增益技能
        bf = ttk.LabelFrame(f, text="定时增益技能", padding=6)
        bf.grid(row=30, column=0, columnspan=3, sticky="ew", padx=2, pady=8)
        bf.columnconfigure(1, weight=1)
        self.lst_buffs = tk.Listbox(bf, height=4, bg=C["field"], fg=C["fg"], selectbackground=C["blue"],
                                    highlightthickness=0, relief="flat", exportselection=False)
        self.lst_buffs.grid(row=0, column=0, columnspan=8, sticky="ew")
        self.lst_buffs.bind("<<ListboxSelect>>", self._buff_selected)
        self.v_bf_name, self.v_bf_key, self.v_bf_every = tk.StringVar(), tk.StringVar(), tk.StringVar(value="180")
        ttk.Label(bf, text="名称").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Entry(bf, textvariable=self.v_bf_name, width=10).grid(row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Label(bf, text="按键").grid(row=1, column=2, sticky="w", padx=(6, 0), pady=(4, 0))
        ttk.Combobox(bf, textvariable=self.v_bf_key, values=KEY_CHOICES, width=7).grid(row=1, column=3, pady=(4, 0))
        ttk.Label(bf, text="每几秒").grid(row=1, column=4, sticky="w", padx=(6, 0), pady=(4, 0))
        ttk.Entry(bf, textvariable=self.v_bf_every, width=6).grid(row=1, column=5, sticky="w", pady=(4, 0))
        self.v_bf_count = tk.StringVar(value="1")
        ttk.Label(bf, text="次数").grid(row=1, column=6, padx=(6, 0), pady=(4, 0))
        ttk.Spinbox(bf, from_=1, to=10, width=4, textvariable=self.v_bf_count).grid(row=1, column=7, pady=(4, 0))
        bb = ttk.Frame(bf)
        bb.grid(row=2, column=0, columnspan=8, sticky="w", pady=(4, 0))
        ttk.Button(bb, text="＋ 加入", command=self._buff_add).pack(side=tk.LEFT, padx=2)
        ttk.Button(bb, text="✔ 修改选取", command=self._buff_update).pack(side=tk.LEFT, padx=2)
        ttk.Button(bb, text="✕ 删除", command=self._buff_delete).pack(side=tk.LEFT, padx=2)
        ttk.Label(bf, text="开始挂机时和每次到点时，按设定次数执行。三只宠物可填 3，每次按完默认等 0.8 秒。",
                  foreground=C["muted"], wraplength=360).grid(row=3, column=0, columnspan=8, sticky="w", pady=(4, 0))

    def _tab_templates(self, nb):
        page = self._tab(nb, "人物/梯子/怪物")
        # 最上面：人物用什么认（YOLO 模型 或 名牌）
        pm = ttk.LabelFrame(page, text="人物识别方式", padding=6)
        pm.grid(row=0, column=0, columnspan=3, sticky="ew", padx=2, pady=(0, 8))
        pm.columnconfigure(1, weight=1)
        v_py = self._var("PLAYER_BY_YOLO", "bool", True)
        ttk.Radiobutton(pm, text="YOLO 模型（只认得训练过的角色，目前是用冷良训练的）", variable=v_py, value=True).grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(pm, text="名牌 / 人物图片（任何角色都能用，要先在下面框选名牌）", variable=v_py, value=False).grid(
            row=1, column=0, columnspan=3, sticky="w")
        self.lbl_pmode = ttk.Label(pm, text="", foreground=C["link"], wraplength=620)
        self.lbl_pmode.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(pm, text="这个选项跟着角色保存；换别的角色时记得改回名牌。YOLO 模型路径在本页最下面『怪物辨识方式』。",
                  foreground=C["muted"], wraplength=620).grid(row=3, column=0, columnspan=3, sticky="w")
        self.pmode_frame = pm
        f = ttk.Frame(page)
        f.grid(row=1, column=0, columnspan=3, sticky="nsew")
        f.columnconfigure(1, weight=1)
        # 人物三重定位
        ttk.Label(f, text="人物定位（三重）", font=("", 9, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        self.thumbs = {}
        rows = [("NAMETAG_PATH", "① 名牌(+徽章)", "nametag", "player_nametag.png"),
                ("BODY_PATH", "② 整体人物", "body", "player_body.png"),
                ("FEATURE_LEFT_PATH", "③ 特征·朝左(选填)", "feat_left", "feature_left.png"),
                ("FEATURE_RIGHT_PATH", "③ 特征·朝右(选填)", "feat_right", "feature_right.png")]
        self.tpl_files = {kind: fn for _, _, kind, fn in rows}
        self.tpl_keys = {kind: key for key, _, kind, _ in rows}
        box = ttk.Frame(f)
        box.grid(row=1, column=0, columnspan=3, sticky="ew")
        for r, (key, title, kind, fn) in enumerate(rows):
            self._var(key, default=fn if kind == "nametag" else "")
            ttk.Label(box, text=title, width=15).grid(row=r, column=0, sticky="w", padx=2, pady=2)
            th = ttk.Label(box, text="（无）", relief="solid", padding=2, width=10, anchor="center")
            th.grid(row=r, column=1, sticky="w", padx=2)
            self.thumbs[kind] = th
            bf = ttk.Frame(box)
            bf.grid(row=r, column=2, sticky="w")
            ttk.Button(bf, text="框选", width=5, command=lambda k=kind: self.begin_crop(k)).pack(side=tk.LEFT)
            ttk.Button(bf, text="选图", width=5, command=lambda k=key: self.pick_image(k)).pack(side=tk.LEFT)
            ttk.Button(bf, text="清除", width=5, command=lambda k=key: self.clear_template(k)).pack(side=tk.LEFT)
        fr = ttk.Frame(f)
        fr.grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Label(fr, text="身体模板里角色面向").pack(side=tk.LEFT, padx=2)
        ttk.Combobox(fr, textvariable=self._var("BODY_FACING", default=""), values=["left", "right"],
                     state="readonly", width=6).pack(side=tk.LEFT)
        ttk.Checkbutton(fr, text="判断朝向（已面向正确方向就不按方向键）",
                        variable=self._var("USE_FACING", "bool", True)).pack(side=tk.LEFT, padx=8)
        self.lbl_locate = ttk.Label(f, text="定位：—", foreground=C["link"])
        self.lbl_locate.grid(row=3, column=0, columnspan=3, sticky="w", padx=4)
        ttk.Label(f, text="朝向：有身体模板＋设定面向就能判断，特征可以不框。\n"
                          "特征只要标一边（框角色自己的脸/头发），另一边自动镜像。\n"
                          "身体标定时名牌要看得到（会自动记录相对位置）。",
                  foreground=C["muted"]).grid(row=4, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 6))

        # 梯子
        ttk.Label(f, text="梯子模板（平常不用动）", font=("", 9, "bold")).grid(row=5, column=0, columnspan=3,
                                                                    sticky="w", pady=(6, 0))
        lf = ttk.Frame(f)
        lf.grid(row=6, column=0, columnspan=3, sticky="w")
        self._var("LADDER_TEMPLATE", default="通用梯子.png")
        self.lbl_ladder = ttk.Label(lf, text="（无）", relief="solid", padding=2)
        self.lbl_ladder.pack(side=tk.LEFT, padx=2)
        ttk.Button(lf, text="框选", width=5, command=lambda: self.begin_crop("ladder")).pack(side=tk.LEFT)
        ttk.Button(lf, text="选图", width=5, command=lambda: self.pick_image("LADDER_TEMPLATE")).pack(side=tk.LEFT)
        self.tpl_files["ladder"] = "通用梯子.png"
        self.tpl_keys["ladder"] = "LADDER_TEMPLATE"
        lbox = ttk.Frame(f)
        lbox.grid(row=7, column=0, columnspan=3, sticky="w", padx=4)
        self.lbl_map_ladders = ttk.Label(lbox, text="", foreground=C["link"], wraplength=380)
        self.lbl_map_ladders.pack(anchor="w")
        ttk.Label(lbox, text="每条梯子/绳子的模板在『地图包』下载时自动产生，左边这张是找不到时的通用备用。\n"
                             "某一条老是对不准：站到它旁边按『框选』，框一段，就会只换掉那一条的模板。",
                  foreground=C["muted"], wraplength=380).pack(anchor="w")

        # 辨识方式：YOLO 模型
        yf = ttk.LabelFrame(f, text="怪物辨识方式", padding=6)
        yf.grid(row=13, column=0, columnspan=3, sticky="ew", padx=2, pady=(8, 2))
        yf.columnconfigure(1, weight=1)
        choices = ttk.Frame(yf)
        choices.grid(row=0,column=0,columnspan=3,sticky="ew")
        ttk.Checkbutton(yf,text="平台巡逻 · 血条记忆与残血优先",variable=self._var("COMBAT_BARS60","bool",True)).grid(row=12,column=0,columnspan=3,sticky="w")
        ttk.Checkbutton(yf,text="天空楼梯Ⅱ · 艾利杰出现时提醒并记录（人声见更多菜单）",variable=self._var("BOSS_ALERT60","bool",True)).grid(row=13,column=0,columnspan=3,sticky="w")
        source=self._var("MOB_SOURCE",default="auto")
        for val,label in (("auto","自动补充"),("yolo","仅 YOLO"),("cv","仅 OpenCV")):
            ttk.Radiobutton(choices,text=label,value=val,variable=source).pack(side=tk.LEFT,padx=(0,12))
        ttk.Label(yf,text="只影响怪物。自动模式补齐缺类并定期复查漏怪。Ctrl+F6 查看统计。保存后重新开始挂机。",foreground=C["muted"],wraplength=440).grid(row=5,column=1,columnspan=2,sticky="w")
        ttk.Label(yf, text="YOLO 模型").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(yf, textvariable=self._var("YOLO_MODEL", default="")).grid(row=1, column=1, sticky="ew", padx=4)
        ttk.Button(yf, text="选 best.onnx", command=self._pick_yolo).grid(row=1, column=2, sticky="w")
        ttk.Label(yf, text="信心门槛").grid(row=2, column=0, sticky="w")
        ttk.Spinbox(yf, from_=0.1, to=0.95, increment=0.05, width=8,
                    textvariable=self._var("YOLO_CONF", "float", 0.30)).grid(row=2, column=1, sticky="w", padx=4)
        ttk.Label(yf, text="CPU 核心数").grid(row=2, column=2, sticky="w")
        ttk.Spinbox(yf, from_=1, to=8, increment=1, width=4,
                    textvariable=self._var("YOLO_THREADS", "int", 2)).grid(row=2, column=2, sticky="e")
        ttk.Label(yf, text="人物用不用这个模型认：在本页最上面『人物识别方式』选", foreground=C["muted"]).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Label(yf, text="运算").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Combobox(yf, textvariable=self._var("YOLO_DEVICE", default="auto"), values=["auto", "cuda", "directml", "cpu"],
                     state="readonly", width=10).grid(row=4, column=1, sticky="w", padx=4)
        ttk.Label(yf, text="auto 优先 CUDA，其次 DirectML，最后 CPU。保存后重启挂机。", foreground=C["muted"]).grid(
            row=4, column=2, sticky="w")
        ttk.Label(yf, text="同资料夹要有 model_meta.json（训练器会自动产生）。\n"
                           "类别名：含『主角/角色』＝自己（结尾 _左/_右 判断朝向），宠物/玩家/NPC＝忽略，"
                           "金币/掉落＝掉落物，其他＝怪物。", foreground=C["muted"], wraplength=380).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))

        import 界面组件.工作台 as studio160
        studio160.tools(self,yf)
        self._var("MOB_ADDITIONS",default="{}")
        ttk.Button(yf,text="补充本图怪物",command=self._edit_map_monsters).grid(row=9,column=0,sticky="w",pady=4)
        ttk.Label(yf,text="输入怪物名称或 ID，仅对当前方案的这张地图生效。").grid(row=9,column=1,columnspan=2,sticky="w")
        ttk.Checkbutton(yf,text="全图定时巡逻时，整站可见且连续 2 秒确认无怪就提前换站",
                        variable=self._var("PATROL_SKIP_EMPTY_TIMED","bool",False)).grid(row=10,column=0,columnspan=3,sticky="w")

        # 对照当前选择的模型，保留现有预览检测器。
        ttk.Button(yf,text="本图怪物体检",command=self._mob_coverage).grid(row=5,column=0,sticky="w",pady=5)

    def _edit_map_monsters(self):
        import json,re
        from tkinter import simpledialog
        from 视觉识别.怪物名称 import mob_name,_load
        if not getattr(self.md,"id",None):
            messagebox.showinfo("补充怪物","请先选择地图。",parent=self.root)
            return
        key=str(self.md.id)
        var=self.vars["MOB_ADDITIONS"][0]
        data=bot.mob_additions(var.get())
        default="、".join(mob_name(i) for i in sorted(bot.map_monsters(self.md,"{}"))) or "无"
        raw=simpledialog.askstring("补充本图怪物",f"地图 {key}  默认怪物  {default}\n补充名称或 ID，用逗号分隔。留空恢复默认。\n例如 蓝水灵 或 1210103。保存设置后重启挂机生效。",
                initialvalue=", ".join(data.get(key,[])),parent=self.root)
        if raw is None:return
        ids=set()
        for word in re.split(r"[,，、;；\n]+",raw):
            word=word.strip()
            if not word:continue
            matches=[word] if word.isdecimal() else [i for i in _load() if mob_name(i)==word]
            if len(matches)!=1:
                messagebox.showwarning("未修改",f"「{word}」找不到唯一对应怪物，请填写 ID。"+ "、".join(matches[:8]),parent=self.root)
                return
            ids.add(matches[0])
        if ids:data[key]=sorted(ids)
        else:data.pop(key,None)
        var.set(json.dumps(data))
        self._mob_coverage()

    def _mob_coverage(self):
        from pathlib import Path
        from 视觉识别.本地怪物 import LocalMobs
        from 视觉识别.怪物名称 import mob_name
        from 视觉识别.模型检测 import YoloDetector
        ids=bot.map_monsters(self.md,self.vars["MOB_ADDITIONS"][0].get())
        for mid in tuple(ids):
            ids.update(map(str,YoloDetector.MOB_SUMMONS.get(mid,())))
        mode=self.vars["MOB_SOURCE"][0].get()
        if not ids:
            messagebox.showinfo("本图怪物体检","请先选择带有刷怪点的地图。")
            return
        known=set()
        model=self.vars["YOLO_MODEL"][0].get().strip()
        try:
            if mode!="cv" and model and Path(model).is_file() and Path(model).with_name("model_meta.json").is_file():
                known=set(json.loads(Path(model).with_name("model_meta.json").read_bytes()).get("mob_id_class",{}))
            known,needed=bot.mob_sources(ids,known,mode)
            if mode=="auto":needed=ids
            cv=LocalMobs(needed,log=self.log).loaded if needed else set()
        except Exception as e:
            messagebox.showwarning("本图怪物体检",f"读取模型或模板失败 {e}")
            return
        rows=[f"地图 {self.md.id} · {len(ids)} 种怪物",""]
        for title,group in [("YOLO",ids&known),("OpenCV",cv),("当前模式未覆盖",ids-known-cv)]:
            rows.append(f"{title}（{len(group)}）  "+"、".join(f"{mob_name(i)} ({i})" for i in sorted(group)))
        if mode=="auto":rows.append(f"可同帧补检 {len(known & cv)} 种。未覆盖的怪物可在本页下方实机截怪。")
        rows.extend(["","仅检查模型类别表和可加载模板。实际效果请在实时画面勾选「怪物」查看。"])
        messagebox.showinfo("本图怪物体检","\n".join(rows),parent=self.root)

    def open_records(self):
        fn = bot.RECORD_FILE
        if not os.path.exists(_layout.locate(fn)):
            messagebox.showinfo("事件纪录", "还没有任何纪录（出现测谎或发现掉落物时才会记）")
            return
        try:
            os.startfile(os.path.abspath(_layout.locate(fn)))         # 用 Excel / 记事本开
        except Exception as e:
            messagebox.showinfo("事件纪录", f"纪录档在：{os.path.abspath(_layout.locate(fn))}\n（{e}）")

    def _pick_yolo(self):
        p = filedialog.askopenfilename(title="选择 YOLO 模型", filetypes=[("ONNX 模型", "*.onnx")])
        if p:
            self.vars["YOLO_MODEL"][0].set(p)
            self.mob_det = None
            self.mob_tracker = None
            self.save_config(quiet=True)
            self.log(f"🧠 YOLO 模型：{p}")

    def _tab_loot(self, nb):
        page = self._tab(nb, "巡图捡物")
        # ① 看到掉落物就去捡（主要的捡物方式）
        df = ttk.LabelFrame(page, text="掉落识别与拾取 · 需要支持掉落物的模型", padding=6)
        df.grid(row=0, column=0, columnspan=3, sticky="ew", padx=2, pady=(0, 8))
        df.columnconfigure(1, weight=1)
        ttk.Checkbutton(df, text="开启：画面里看到掉落物（装备／卷轴）就走过去，先等宠物捡，宠物没捡就自己按捡取键",
                        variable=self._var("LOOT_ON_DROP", "bool", True)).grid(row=0, column=0, columnspan=3,
                                                                              sticky="w")
        self._row(df, 1, "要捡的类别关键字", ttk.Entry(df, textvariable=self._var(
            "LOOT_DROP_KEYS", default="裝備,装备,卷軸,卷轴,武器,防具,飾品,饰品,valuable,高價值,高价值")), "空白＝全部掉落物")
        self._row(df, 2, "掉落物最低信心", ttk.Spinbox(df, from_=0.3, to=0.95, increment=0.05, width=8,
                                                    textvariable=self._var("LOOT_DROP_CONF", "float", 0.55)),
                  "地上钱很多时被误认，就调高")
        sf2 = ttk.Frame(df)
        ttk.Spinbox(sf2, from_=0.2, to=0.95, increment=0.05, width=6,
                    textvariable=self._var("LOOT_SCROLL_CONF", "float", 0.35)).pack(side=tk.LEFT)
        ttk.Checkbutton(sf2, text="只捡卷轴", variable=self._var("LOOT_ONLY_SCROLL", "bool", False)).pack(
            side=tk.LEFT, padx=(10, 0))
        self._row(df, 5, "卷轴最低信心", sf2, "卷轴一定去捡：优先、不看附近有没有怪、捡不到 1 分钟后再试")
        ttk.Checkbutton(df, text="只捡附近最近有怪的掉落物（没有怪的地方冒出来的多半是认错，例如开着的道具窗口）",
                        variable=self._var("DROP_NEED_MOB", "bool", True)).grid(row=6, column=0, columnspan=3,
                                                                              sticky="w", pady=(2, 0))
        ttk.Checkbutton(df, text="只认这张图会掉的东西（训练集生成器设定里每张图的清单；别张图才掉的类别不算）",
                        variable=self._var("DROP_MAP_ONLY", "bool", True)).grid(row=7, column=0, columnspan=3,
                                                                               sticky="w")
        xr = ttk.Frame(df)
        xr.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        self._var("LOOT_EXCLUDE", default="")
        from 数据与分析.掉落查询 import choose
        ttk.Button(xr, text="本图卷轴与装备", command=lambda: choose(self.root,self.md.id)
                   if self.md else messagebox.showinfo("地图拾取","请先选择地图")).pack(side=tk.LEFT)
        ttk.Button(xr, text="YOLO 类别过滤", command=self._pick_loot_items).pack(side=tk.LEFT)
        self.lbl_loot_excl = ttk.Label(xr, text="", foreground=C["muted"])
        self.lbl_loot_excl.pack(side=tk.LEFT, padx=6)
        self._row(df, 9, "同一件要连续认到几次", ttk.Spinbox(df, from_=2, to=6, increment=1, width=8,
                                                     textvariable=self._var("DROP_STABLE_N", "int", 3)),
                  "而且都认成同一件才去（垃圾常在不同类别间跳）；卷轴 2 次")
        self.vars["LOOT_EXCLUDE"][0].trace_add("write", lambda *a_: self.root.after_idle(self._loot_excl_refresh))
        self.lbl_drop_today = ttk.Label(df, text="今天捡了 0 次", foreground=C["link"])
        self.lbl_drop_today.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        bb2 = ttk.Frame(df)
        bb2.grid(row=3, column=2, sticky="e", pady=(4, 0))
        ttk.Button(bb2, text="事件记录", command=self.open_records).pack(side=tk.LEFT, padx=2)
        ttk.Button(bb2, text="掉落截图", command=self._open_drop_dir).pack(side=tk.LEFT)
        ttk.Label(df, text="只看得到画面里的东西；三种模式都会用。定点挂机要捡远处平台的掉落，可以开『定点挂机』页的『补漏』。",
                  foreground=C["muted"], wraplength=620).grid(row=4, column=0, columnspan=3, sticky="w", pady=(2, 0))

        row = ttk.Frame(df)
        ttk.Checkbutton(row, text="定点模板匹配", variable=self._var("BARRACK_SCROLL","bool",True)).pack(side=tk.LEFT)
        ttk.Checkbutton(row, text="留图（最近100张）", variable=self._var("BARRACK_SAVE","bool",True)).pack(side=tk.LEFT)
        self._row(df,10,"地图掉落库",row,"需开启掉落拾取，使用原尺寸画面")
        row = ttk.Frame(df)
        for label,key,kind,val,lo,hi,step in (
            ("相似度","BARRACK_THRESHOLD","float",0.88,0.75,1,0.01),
            ("连续帧","BARRACK_FRAMES","int",2,2,6,1),
            ("间隔毫秒","BARRACK_MS","int",300,150,1500,50)):
            ttk.Label(row,text=label).pack(side=tk.LEFT)
            ttk.Spinbox(row,width=5,from_=lo,to=hi,increment=step,textvariable=self._var(key,kind,val)).pack(side=tk.LEFT)
        def inspect_templates():
            import 配置与维护.启动体检 as astra_checks
            if self.md is None:
                return messagebox.showinfo("模板体检","请先加载地图")
            try:
                astra_checks.report(self.root,"本图掉落模板体检",astra_checks.template_report(self.md.id))
            except Exception as err:
                messagebox.showerror("模板体检",str(err))
        ttk.Button(df,text="本图模板体检",command=inspect_templates).grid(row=12,column=0,sticky="w",padx=4,pady=4)
        self._row(df,11,"模板匹配",row,"卷轴共用外观，不区分属性")

    def _tab_advanced(self, nb):
        f = self._tab(nb, "进阶")
        ttk.Label(f, text="各模式共用。点击分组标题展开参数，按 Ctrl+F 查找具体设置。",
                  foreground=C["link"]).grid(row=0, column=0, columnspan=3, sticky="w", padx=4, pady=(0, 6))
        items = [
            ("DOT_ABOVE_FEET", "黄点离脚底高度", "int", 52, 0, 120, 1, "小地图黄点比脚底高多少；判断站哪一层用，一般不动"),
            ("LADDER_TOL_X", "梯子判定容差", "int", 24, 4, 60, 2, "离梯子多近算『在梯子上』；常误判在梯子上就调小"),
            ("LADDER_ALIGN_TOL", "主画面对梯容差", "int", 4, 1, 20, 1, "主画面对准梯子差几 px 以内就跳；对不准常抓空就调小"),
            ("EDGE_MARGIN", "跳梯起跳离边缘*", "int", 40, 0, 120, 2, "从平台边缘跳向梯子时离边缘多远起跳"),
            ("EXIT_ABOVE", "离梯起跳高度(比平台高)", "int", 48, 0, 160, 4, "爬梯往旁边平台跳时，比平台高多少才跳"),
            ("WALK_STOP_EARLY", "提早放开方向键*", "int", 10, 0, 60, 2, "走到目标前几 px 放开（有惯性）；常走过头就调大"),
            ("LADDER_JUMP_HOLD", "跳梯方向键时间(秒)*", "float", 0.08, 0.02, 0.6, 0.01, "原地跳梯时方向键按多久；会自动微调"),
            ("CROSS_RUNUP", "跳过去助跑距离", "int", 60, 0, 200, 5, "同层平台之间跳过去要先助跑多远"),
            ("CROSS_TAKEOFF", "跳过去起跳离边缘", "int", 8, 0, 60, 2, "跳过去时离边缘多近起跳；常掉下去就调小"),
            ("POST_LAND_WALK", "落地后往内走(秒)", "float", 0.25, 0.0, 1.5, 0.05, "跳上平台后往里走一点，免得站在边缘被撞下去"),
            # v5.5：原本只能改程式码、偶尔要调的几个，搬到这里
            ("SPEED_BONUS", "移速加成", "int", 0, 0, 40, 5, "跳跃距离不足时调高，频繁越过绳梯时调低"),
            ("ATTACK_HP_MIN", "HP 低于几成先喝水", "float", 0.45, 0.0, 0.9, 0.05, "龙咆哮会扣 HP：低于这个比例先喝水、不放技能"),
            ("LOOT_DROP_WAIT", "走到掉落物旁等(秒)", "float", 5.0, 1.0, 15.0, 0.5, "先等宠物捡，还在就按捡取键"),
            ("DROP_FAIL_COOLDOWN", "捡不到冷却(秒)", "int", 300, 30, 1800, 30, "走到了也按了还在（认错或别人的）：那附近几秒内不再去"),
            ("STATIC_MOB_SECS", "怪不动几秒算背景", "float", 10.0, 0.0, 60.0, 1.0, "同一个位置完全不动就当背景认错（0＝关）"),
            ("PORTAL_GUARD", "传送门旁不按上(px)", "int", 40, 0, 120, 5, "离传送门这么近就不按『上』，免得误入出图（0＝关）"),
            ("MAP_LOST_PAUSE", "小地图认不到就暂停(秒)", "float", 6.0, 0.0, 60.0, 1.0, "误入传送门、掉线时暂停提醒（0＝关）"),
            ("LIE_RESUME_AFTER", "测谎消失后几秒继续", "float", 3.0, 1.0, 30.0, 1.0, "测谎视窗关掉后等几秒才继续挂机"),
            ("EXP_STALL_SEC", "经验零增长告警(秒)", "int", 180, 0, 1800, 30, "0 关闭。暂停、测谎和读数缺失不计时，恢复增长后重新监测"),
        ]
        groups = {1:"定位与绳梯",6:"起跳、落地与移速",12:"战斗与掉落判断",16:"传送门与异常保护"}
        for r, (k, lab, kind, d, lo, hi, inc, hint) in enumerate(items, start=1):
            if r in groups:
                group = self._msec(f,r,groups[r])
            self._row(group, r, lab, ttk.Spinbox(group, from_=lo, to=hi, increment=inc,
                                             textvariable=self._var(k, kind, d), width=8), hint)
        r = len(items) + 1
        self._row(f, r, "同层左右移动", ttk.Combobox(f, textvariable=self._var("CROSS_MODE", default="auto"),
                                                values=["auto", "ladder", "jump"], state="readonly", width=8),
                  "auto=依跳跃距离判断")
        ttk.Checkbutton(f, text="水平座标平滑（依方向键推算小地图格子之间的位置，实验功能）",
                        variable=self._var("X_FILTER", "bool", False)).grid(row=r + 9, column=0, columnspan=3,
                                                                           sticky="w", padx=4)
        nf = ttk.LabelFrame(f, text="实验选项与兼容性")
        nf.grid(row=r + 60, column=0, columnspan=3, sticky="ew", padx=4, pady=(8, 4))
        for i, (k, txt) in enumerate([
                ("X_FILTER2", "位置平滑：依按着的方向键推算小地图格子内的位置；在绳上吸附到绳子"),
                ("LAG_COMP", "双机延迟补偿：起跳 / 放键用『位置＋速度×量到的延迟』（日志有 📶 才会生效）"),
                ("EDGE_BY_SCREEN", "离平台边缘：主画面量（跟小地图差 24px 内才用）"),
                ("FACING_FUSE", "面朝方向：方向键 / YOLO / 模板一起判断，防抖"),
                ("BOX_FACE_CORR", "#46 YOLO 人物框中心按面朝修正（自动学，存 人物框校正.json）"),
                ("NARROW_RULES", "只有窄平台跳窄平台才精细对位"),
                ("CHAIN_SAME_DIR", "连续同方向动作中间不放方向键")]):
            check = ttk.Checkbutton(nf, text=txt.replace("📶", "  "), variable=self._var(k, "bool", True))
            if k=="LAG_COMP":
                self._defer_symbol43(check, txt)
            check.grid(row=i, column=0, sticky="w", padx=4)
        self._row(f, r + 10, "走路离平台边缘(px)", ttk.Spinbox(f, from_=0, to=80, increment=5, width=8,
                                                       textvariable=self._var("WALK_SAFE_MARGIN", "int", 32)),
                  "0=不限制")
        ttk.Checkbutton(f, text="测谎提醒：出现『谎言探测仪』就暂停、响提示音，过关后自动继续",
                        variable=self._var("LIE_WATCH", "bool", True)).grid(row=r + 8, column=0, columnspan=3,
                                                                            sticky="w", padx=4, pady=(6, 0))
        ttk.Checkbutton(f, text="测谎出现时自动录影，结束后保存到日志",
                        variable=self._var("LIE_AUTO_RECORD", "bool", True)).grid(
                            row=r + 11, column=0, columnspan=3, sticky="w", padx=4, pady=(6, 0))
        self._row(f, r + 22, "跳上梯子/绳子方式", ttk.Combobox(f, textvariable=self._var("LADDER_JUMP_STYLE", default="run"),
                                                       values=["run", "hold", "tap"], state="readonly", width=8),
                  "run=边走边跳（不在边缘停）；hold=停下量好再跳；tap=旧版")
        self._row(f, r + 25, "边走边跳：离梯子多远起跳", ttk.Spinbox(f, from_=30, to=150, increment=5, width=8,
                                                       textvariable=self._var("LADDER_RUN_TAKEOFF", "int", 70)),
                  "常跳不到梯子就调小；常跳过头就调大")
        self._row(f, r + 23, "一跳大约多远(px)", ttk.Spinbox(f, from_=40, to=200, increment=5, width=8,
                                                     textvariable=self._var("JUMP_LADDER_REACH", "int", 95)),
                  "新版用：离梯子比这远就先走近再跳")
        ef_ = ttk.Frame(f)
        ttk.Spinbox(ef_, from_=60, to=300, increment=10, width=6,
                    textvariable=self._var("EXIT_MAX_ABOVE", "int", 160)).pack(side=tk.LEFT)
        ttk.Button(ef_, text="重设学到的高度", command=self._reset_exit_learn).pack(side=tk.LEFT, padx=4)
        self._row(f, r + 40, "跳下梯子最高起跳(px)", ef_, "会自动学；不会高过这个，也会离上一层至少 60px")
        import 连接与构建.远端焦点 as rf
        focusbar=ttk.Frame(f)
        focusvar=self._var("ALERT_REMOTE_WINDOW",default=rf.UU)
        picker=ttk.Combobox(focusbar,textvariable=focusvar,state="readonly",width=29)
        def load_sessions():
            try:
                choices=sorted({rf.label(w) for w in rf.windows() if w[2].lower()!="gameviewer.exe" or rf.uu_session(w)})
            except Exception as exc:
                self.log(f"读取远控窗口失败 {exc}")
                choices=[]
            picker.configure(values=[rf.UU,rf.AUTO,rf.OFF]+choices)
        picker.configure(postcommand=load_sessions)
        picker.pack(side=tk.LEFT,fill=tk.X,expand=True)
        ttk.Button(focusbar,text="测试前置",command=self._front_remote).pack(side=tk.LEFT,padx=3)
        self._row(f,r+12,"测谎时前置窗口",focusbar,"仅双机。多台 UU 请指定设备，测试后保存")
        sf = ttk.Frame(f)
        from 界面组件.声音提示 import CHOICES
        ttk.Combobox(sf, width=14, values=CHOICES, textvariable=self._var("ALERT_SOUND", default="")).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(sf, text="…", width=3, command=self._pick_alert_sound).pack(side=tk.LEFT, padx=2)
        ttk.Button(sf, text="试听", width=6, command=self._test_alert).pack(side=tk.LEFT)
        self._row(f, r + 21, "测谎/出图提示音", sf, "默认星光轻铃，可选 WAV")
        self._row(f, r + 17, "抓梯失败几次就清怪", ttk.Spinbox(f, from_=0, to=6, increment=1, width=8,
                                                      textvariable=self._var("CLIMB_BLOCK_FAILS", "int", 2)),
                  "连续抓梯失败几次就先清梯子旁边的怪；0=不清")
        self._row(f, r + 18, "清怪几秒", ttk.Spinbox(f, from_=0, to=5, increment=0.5, width=8,
                                               textvariable=self._var("CLIMB_BLOCK_ATTACK", "float", 1.5)),
                  "抓梯失败时原地打几秒清掉挡路的怪")
        ttk.Button(f, text="打开事件纪录（测谎、掉落）", command=self.open_records).grid(
            row=r + 19, column=0, columnspan=3, sticky="w", padx=4, pady=6)
        self._row(f,r+14,"后台帧率",ttk.Combobox(f,values=["自适应","15","30","45","60"],state="readonly",
                  textvariable=self._var("FPS_POLICY",default="自适应"),width=10),
                  "自适应：定点 30、巡逻 45、跳跃抓绳和抢放窗口 60。保存后重新开始。")
        ttk.Checkbutton(f, text="背景感知（截图＋小地图＋怪物辨识在背景跑，等后摇时也在看）",
                        variable=self._var("ASYNC_PERCEPTION", "bool", True)).grid(row=r + 15, column=0,
                                                                                 columnspan=3, sticky="w", padx=4)
        self._row(f, r + 7, "寻路方式", ttk.Combobox(f, textvariable=self._var("NAV_MODE", default="auto"),
                                                 values=["auto", "graph", "legacy"], state="readonly", width=8),
                  "auto=多梯子地图用导航图")
        ttk.Checkbutton(f, text="落地后回头放主技能清边缘的怪",
                        variable=self._var("CLEAR_AFTER_LANDING", "bool", True)).grid(
            row=r + 1, column=0, columnspan=3, sticky="w", padx=4)
        items = items + [None, None]
        ttk.Label(f, text="* 标星号的参数：『基本』分页勾选自动计算时，会改用移速/跳跃算出的值",
                  foreground=C["muted"]).grid(row=r + 6, column=0, columnspan=3, sticky="w", padx=4)
        hk = ttk.LabelFrame(f, text="全域热键（F12 被 Windows 保留，不能用）")
        hk.grid(row=r + 2, column=0, columnspan=3, sticky="ew", padx=4, pady=6)
        for i, (k, lab, d) in enumerate([("HOTKEY_HOME", "设定定点/巡逻平台", "F9"), ("HOTKEY_PAUSE", "暂停/继续", "F11"),
                                         ("HOTKEY_STOP", "停止挂机", "F10"), ("HOTKEY_REC", "录影 开始/停止", "F7"),
                                         ("HOTKEY_GRAB", "抢怪开关", "F8")]):
            ttk.Label(hk, text=lab).grid(row=i, column=0, sticky="w", padx=4, pady=2)
            ttk.Combobox(hk, textvariable=self._hotkey_var85(k,d), values=list(HOTKEY_CHOICES), state="readonly",
                         width=10).grid(row=i, column=1, sticky="w", padx=4)
        ttk.Button(hk, text="套用热键", command=self.apply_keys85).grid(
            row=5, column=0, columnspan=2, sticky="w", padx=4, pady=4)
        ttk.Button(f, text="打开错误记录", command=lambda: os.startfile(_layout.locate(ERROR_LOG))
                   if os.path.exists(_layout.locate(ERROR_LOG)) else messagebox.showinfo("错误记录", "目前没有错误记录")).grid(
            row=r + 20, column=0, columnspan=3, sticky="w", padx=4, pady=10)
