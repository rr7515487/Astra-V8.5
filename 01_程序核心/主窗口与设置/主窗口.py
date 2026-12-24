# -*- coding: utf-8 -*-
"""
MapleBot 图形介面
=================
  左侧：设定分页（基本 / 按键 / 模板 / 巡图 / 进阶）＋ 控制按钮
  右上：即时画面（小地图框、黄点、角色框、梯子、怪物框）＋ 平台图（YOU 标记）
  下方：日志

执行：python 主窗口与设置/主窗口.py
所有设定按「保存设定」写入 config.json（和 战斗与巡逻/核心运行.py 共用）。

程式拆成几个档案：
  界面组件/界面公共组件.py   共用 import / 常数 / 小工具
  app_*.py       App 的各部分（Mixin）
  界面组件/迷你界面.py / 界面组件/控件库.py / 界面组件/路线界面.py  独立视窗与元件
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 主窗口与设置.快速开始 import QuickMixin
from 主窗口与设置.页面管理 import PagesMixin
from 主窗口与设置.技能设置 import SkillsMixin
from 主窗口与设置.路线设置 import RouteMixin
from 主窗口与设置.地图设置 import MapsMixin
from 主窗口与设置.角色方案 import ProfilesMixin
from 主窗口与设置.画面预览 import ViewMixin
from 主窗口与设置.启动与停止 import RunMixin
from 主窗口与设置.统计页面 import StatsMixin
from 主窗口与设置.模式设置 import ModesMixin
from 主窗口与设置.抢怪设置 import GrabMixin
from 主窗口与设置.攻击设置 import AttackMixin


from 界面组件.状态面板 import PanelMixin
from 界面组件.界面基础 import switch, toast
import 界面组件.主题设计 as astra_design
from pathlib import Path
import 配置与维护.配置存储 as astra_store

class App(PanelMixin, QuickMixin, ModesMixin, GrabMixin, AttackMixin, PagesMixin, SkillsMixin, RouteMixin, MapsMixin, ProfilesMixin, ViewMixin, RunMixin, StatsMixin):
    def __init__(self, root):
        self.root = root
        ensure_defaults()
        root.title(f"{APP_NAME} {APP_VERSION}")
        width = min(1480, root.winfo_screenwidth() - 32)
        height = min(870, root.winfo_screenheight() - 90)
        root.geometry(f"{width}x{height}")
        dpi = root.winfo_fpixels("1i") / 96
        root.minsize(min(max(960,round(640*dpi)),width), min(max(560,min(720,round(440*dpi))),height))
        self._icon_img = None
        try:
            ico = resource("icon.ico")
            if os.path.exists(_layout.locate(ico)) and sys.platform == "win32":
                root.iconbitmap(ico)
            png = resource("icon.png")
            if os.path.exists(_layout.locate(png)):
                self._icon_img = ImageTk.PhotoImage(Image.open(_layout.locate(png)).resize((40, 40), Image.LANCZOS))
                root.iconphoto(True, ImageTk.PhotoImage(Image.open(_layout.locate(png)).resize((64, 64), Image.LANCZOS)))
        except Exception:
            log_exception("载入图示")
        self.total_sec = 0.0             # 累计挂机秒数（存在 config.json）
        self.session_start = None
        self.skills = []
        self.exp_reader = ExpReader()
        self.exp_stats = ExpStats()
        self._exp_next = 0.0
        self._exp_log_t = 0.0

        from 界面组件.预览性能 import TimedQueue
        from 界面组件.预览性能 import LogQueue
        self.log_q = LogQueue()
        self.control_q85 = TimedQueue('控制')
        self._stop_requested85 = threading.Event()
        self.queue_peak85 = (0,0)
        self.ui_q = TimedQueue('界面')        # 背景执行绪要做的介面动作，丢进来由主执行绪执行
        self._dry = False                # 主执行绪快取的值，给背景执行绪读（Tk 变数不能跨执行绪读）
        self._title = ""
        self._home_pid = 5
        self._method = "auto"
        self._grab_used = ""
        self._hk_prev = False
        self.latest = None              # (frame, state)
        self.latest_lock = threading.Lock()
        from 数据与分析.录像记录 import Recorder
        self.recorder = Recorder(lambda: self.latest, lambda: getattr(self, "last_log", ""), self.log,
                                 get_action=self._recording_action, draw_frame=self._draw_recording_combat,
                                 raw85=True, remember85=True, journal85=lambda:getattr(self.bot_obj,"journal",None))
        self.engine = None              # 背景执行绪
        self.mode = "idle"              # idle / preview / bot
        self.bot_obj = None
        self.md = None
        self.topo_base = None
        self.player_det = None
        self.ladder_finder = None
        self.mob_hits, self.mob_busy = [], False
        self.mob_lock = threading.Lock()
        self.mob_world = []
        self.crop_mode = None           # "nametag" / "ladder"
        self.crop_start = None
        self.crop_frame = None
        self.view_scale = 1.0
        self._photo = self._topo_photo = None
        self._last_dry = 0.0

        bot.LOG_FN = lambda m: self.log_q.put(m)
        bot.ON_FRAME = self._on_frame
        bot.ALERT_FN = lambda kind: self.ui_q.put(lambda: self._alert(kind))

        self.vars = {}
        self.body_offset = None
        self.buffs = []
        self.profiles, self.profile = {}, "龙骑"
        self.plans, self.plan = {}, ""
        beat("建立介面")
        self._build_ui()
        if sys.platform == "win32":
            root.bind("<Configure>", self._display_change85, add="+")
        self._wins = []
        beat("读取设定")
        self._load_config()
        self.init_panel()
        self.layout85()
        from 配置与维护.设置草稿 import Draft
        self.draft_fields85=Draft(self)
        if hasattr(self,'level'):
            import 界面组件.界面框架55 as ui55
            ui55.restore_layout(self)
            import 界面组件.通用控件 as look85
            look85.restore(self)
        from 界面组件.桌面工具 import Tools
        self.tools24=Tools(self,APP_DIR)
        self._full_route_refresh()
        self.root.after(4000,self.tools24.poll)
        from 数据与分析.复盘工具 import background_check
        import 界面组件.操作辅助 as ease45
        self.root.after_idle(lambda:ease45.install(self))
        self.root.after(15000,lambda:background_check(self,APP_DIR))
        import 配置与维护.数据补写 as pending_csv
        self.root.after_idle(lambda: pending_csv.retry(APP_DIR,self.log))
        self._run_mode_last = self.vars["RUN_MODE"][0].get()
        self._run_mode_view()
        self.vars["BODY_FACING"][0].trace_add("write", lambda *a_: self._reload_templates())
        self.refresh_windows()
        beat("载入地图")
        self._reload_map()
        beat("载入模板")
        self._reload_templates()
        beat("启动预览")
        if self.md is None:
            self.show_page("快速开始")              # 还没选地图：先到快速开始
        elif self._home_unmapped85:
            self.home_frame.pack(fill="both",expand=True)
            self._home_unmapped85=False
        self.start_preview()
        self._start_hotkeys()
        self._update_hotkey_label()
        try:                                         # 12/02：托盘图示（迷你面板被挡住也叫得回来）
            from 界面组件.系统托盘 import Tray
            self.tray = Tray(root, self.show_from_tray, on_pause=self.toggle_pause, on_stop=self.stop_bot)
        except Exception:
            self.tray = None
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        if self.player_det is None:
            self.log("👋 第一次使用：请先到『人物定位』用『框选』截取你的角色名牌，再到『基本设定』选择游戏视窗。")
        self._pump_job85 = self.root.after(30, self._pump85)
        self.root.after(100, self._tick)

    # =============================================================
    # UI
    # =============================================================
    # =============================================================
    # 深色主题
    # =============================================================
    def _theme(self):
        r = self.root
        r.configure(bg=C["bg"])
        r.option_add("*Font", ("Microsoft YaHei UI", 9))
        r.option_add("*TCombobox*Listbox.background", C["field"])
        r.option_add("*TCombobox*Listbox.foreground", C["fg"])
        r.option_add("*TCombobox*Listbox.selectBackground", C["blue"])
        st = ttk.Style()
        st.theme_use("clam")
        st.configure(".", background=C["page"], foreground=C["fg"], fieldbackground=C["field"],
                     bordercolor=C["border"], lightcolor=C["border"], darkcolor=C["border"],
                     troughcolor=C["bg"], selectbackground=C["blue"], selectforeground="white",
                     insertcolor=C["fg"], arrowcolor=C["fg"])
        for w in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton"):
            st.configure(w, background=C["page"], foreground=C["fg"])
        # 勾选框：未勾＝深色空框，勾选＝蓝底白勾（clam 主题的勾勾颜色是 indicatorforeground）
        for sty, bg_ in (("TCheckbutton", C["page"]), ("Side.TCheckbutton", C["side"]), ("View.TCheckbutton", C["bg"]),
                         ("Card.TCheckbutton", C["card"])):
            st.configure(sty, background=bg_, foreground=C["fg"], indicatorbackground=C["field"],
                         indicatorforeground=C["field"], upperbordercolor=C["muted"], lowerbordercolor=C["muted"],
                         indicatormargin=(0, 0, 6, 0), padding=2)
            st.map(sty, background=[("active", bg_)],
                   indicatorbackground=[("selected", C["blue"]), ("active", C["btn_hi"])],
                   indicatorforeground=[("selected", "white")],
                   upperbordercolor=[("selected", C["blue"])], lowerbordercolor=[("selected", C["blue"])])
        st.configure("TLabelframe", background=C["page"], bordercolor=C["border"])
        st.configure("TLabelframe.Label", background=C["page"], foreground=C["link"],
                     font=("Microsoft YaHei UI", 10, "bold"))
        st.configure("TLabelframe", padding=(9, 6), relief="solid", borderwidth=1)
        for w in ("TEntry", "TCombobox", "TSpinbox"):
            st.configure(w, fieldbackground=C["field"], foreground=C["fg"], background=C["card"],
                         arrowcolor=C["fg"], padding=3)
        st.map("TCombobox", fieldbackground=[("readonly", C["field"])], foreground=[("readonly", C["fg"])],
               selectbackground=[("readonly", C["field"])], selectforeground=[("readonly", C["fg"])])
        st.configure("Step.TLabel", background=C["page"], foreground="white", font=("Microsoft YaHei UI", 12, "bold"))
        st.configure("Card.TFrame", background=C["card"])
        st.configure("Card.TLabel", background=C["card"], foreground=C["fg"])
        st.configure("CardMuted.TLabel", background=C["card"], foreground=C["muted"])
        st.configure("Card.TRadiobutton", background=C["card"], foreground=C["fg"],
                     indicatorbackground=C["field"], indicatorforeground=C["field"], padding=4)
        st.map("Card.TRadiobutton", background=[("active", C["card"])], foreground=[("selected", "white")],
               indicatorbackground=[("selected", C["blue"])], indicatorforeground=[("selected", "white")])
        st.configure("Mode.TRadiobutton", background=C["card"], foreground=C["fg"], indicatorbackground=C["field"],
                     indicatorforeground=C["field"], font=("Microsoft YaHei UI", 11, "bold"), padding=4)
        st.map("Mode.TRadiobutton", background=[("active", C["card"])],
               indicatorbackground=[("selected", C["blue"])], indicatorforeground=[("selected", "white")],
               foreground=[("selected", "white")])
        st.configure("TSeparator", background=C["border"])
        st.configure("TPanedwindow", background=C["bg"])
        st.configure("TNotebook",background=C["bg"],borderwidth=0)
        st.configure("TNotebook.Tab",background=C["side"],foreground=C["muted"])
        st.configure("Jump.TButton", width=0)
        astra_design.apply(r, st)



    def _display_change85(self, event):
        if event.widget is not self.root or getattr(self, "_display_idle85", None):
            return
        self._display_idle85 = self.root.after_idle(self._sync_display85)

    def _sync_display85(self):
        # System-aware Tk uses virtualized work coordinates. Windows already
        # scales the client image on other monitors, so avoid double scaling.
        self._display_idle85 = None
        if not self.root.winfo_viewable():
            return
        try:
            import ctypes
            import win32api
            handle = win32api.MonitorFromWindow(self.root.winfo_id(), 2)
            work = win32api.GetMonitorInfo(handle)["Work"]
            factor = ctypes.c_int()
            if ctypes.windll.shcore.GetScaleFactorForMonitor(int(handle), ctypes.byref(factor)):
                factor.value = 0
        except (ImportError, AttributeError, OSError):
            return
        dpi = round(self.root.winfo_fpixels("1i"))
        state = (int(handle), work, factor.value, dpi)
        if state == getattr(self, "_display_state85", None):
            return
        self._display_state85 = state
        self._ui_scale85 = scale = max(1., dpi / 96)
        if hasattr(self,"tree55") and self.tree55.scale85 != scale:
            self.tree55.scale85 = scale
            self.tree55.layout()
        x, y, right, bottom = work
        width, height = max(1, right-x-32), max(1, bottom-y-48)
        self.root.minsize(min(max(960, round(640*scale)), width),
                          min(max(560, min(720, round(440*scale))), height))
        if self.root.state() == "normal":
            w, h = self.root.winfo_width(), self.root.winfo_height()
            if w > width or h > height:
                self.root.geometry(f"{min(w,width)}x{min(h,height)}")
        self._fit_toolbar()
        self._fit_cards85()

    def _fit_toolbar(self,*_):
        toolbar=self._toolbar
        if toolbar.winfo_width()<=1:return
        pri,tools=self._toolbar_primary,self._toolbar_tools
        width=toolbar.winfo_width()-2*int(toolbar.cget("padx"))
        # Use the actual Tk font metrics, including the localized status string.
        head = self._brand85
        link = self.link55
        scale = self._ui_scale85
        narrow = width < round(1160 * scale)
        if narrow != getattr(self, "_narrow85", None):
            self._narrow85 = narrow
            self.cmb_plan.configure(width=13 if narrow else 16)
            self.map55.configure(width=9 if narrow else 12)
        if narrow:
            if link.winfo_manager(): link.pack_forget()
        elif not link.winfo_manager():
            link.pack(side="left",padx=6)
        # At high DPI move the complete scheme group above the commands.
        # Use measured button widths, including translated or running captions.
        action_width = sum(w.winfo_reqwidth()+6 for w in self._actions85)
        split = width < head.winfo_reqwidth()+action_width+20
        if split != getattr(self, "_brand_split85", None):
            self._brand_split85 = split
            head.grid_configure(row=0,columnspan=5 if split else 1,pady=(0,5 if split else 0))
            pri.columnconfigure(0,weight=0 if split else 1)
            pri.columnconfigure(4,weight=1 if split else 0)
            for i,widget in enumerate(self._actions85):
                widget.grid_configure(row=int(split),column=i+int(not split))
            toolbar.after_idle(self._fit_toolbar)
        row = int(pri.winfo_reqwidth()+tools.winfo_reqwidth()+6>width)
        if int(tools.grid_info().get("row",-1))!=row:
            pri.grid_configure(columnspan=2 if row else 1)
            tools.grid_configure(row=row,column=1 if not row else 0,columnspan=1 if not row else 2,pady=(3 if row else 0,0))

    def _build_ui(self):
        self._theme()
        import 界面组件.界面框架55 as ui55
        outer = tk.Frame(self.root, bg=C["bg"])
        outer.pack(fill=tk.BOTH, expand=True)

        self._ui_scale85 = max(1., self.root.winfo_fpixels("1i") / 96)
        toolbar = tk.Frame(outer, bg=C["side"], padx=12, pady=7)
        toolbar.pack(side=tk.TOP, fill=tk.X)
        self._toolbar=toolbar
        self._toolbar_primary=primary=tk.Frame(toolbar,bg=C["side"])
        self._brand85 = head = tk.Frame(primary, bg=C["side"])
        if self._icon_img is not None:
            tk.Label(head, image=self._icon_img, bg=C["side"]).pack(side=tk.LEFT, padx=(0, 8))
        tbox = tk.Frame(head, bg=C["side"])
        tbox.pack(side=tk.LEFT)
        tk.Label(tbox, text="Astra", bg=C["side"], fg="white", font="AstraBrand").pack(side="left")
        tk.Label(tbox, text=APP_VERSION, bg=C["btn"], fg=C["muted"], padx=5,pady=2).pack(side="left",padx=4)
        ui55.header(self,head)

        head.grid(row=0,column=0,padx=(0,12),sticky="w")
        self.btn_start = astra_design.ActionButton(primary, text="▶ 开始挂机", style="Blue.TButton", command=self.start_bot)
        self.btn_pause = astra_design.ActionButton(primary, text="⏸ 暂停", style="Orange.TButton", command=self.toggle_pause,
                                    state=tk.DISABLED)
        self.btn_stop = astra_design.ActionButton(primary, text="■ 停止", style="Red.TButton", command=self.stop_bot, state=tk.DISABLED)
        for i,button in enumerate((self.btn_start, self.btn_pause, self.btn_stop),1):
            button.grid(row=0,column=i,padx=(0,6))
        self.v_dry = tk.BooleanVar(value=False)
        self.v_dry.trace_add("write", self._test_mode_changed)
        dry = ttk.Checkbutton(primary,text="只看不按",variable=self.v_dry,style="Side.TCheckbutton")
        dry.grid(row=0,column=4,padx=(4,0))
        self._actions85 = (self.btn_start,self.btn_pause,self.btn_stop,dry)

        self._toolbar_tools=tools=tk.Frame(toolbar,bg=C["side"])
        from 界面组件.管理中心 import open_center
        self.root.bind("<Control-F7>",lambda e:open_center(self,APP_DIR))
        for title,action in (("监控与管理",self.open_panel),
                             ("保存设置",self._save_or_retry85)):
            b=ttk.Button(tools,text=title,width=0,command=action,style="Teal.TButton" if title=="保存设置" else "TButton")
            b.pack(side=tk.LEFT,padx=(4,0))
            if title=='保存设置':self.save85=b
        self.more_tools=ttk.Menubutton(tools,text="更多",width=4,takefocus=True)
        menu=tk.Menu(self.more_tools,tearoff=0)
        import 数据与分析.复盘工具 as review40
        import 界面组件.操作辅助 as ease45
        import 界面组件.预览性能 as perf62
        import 界面组件.语音提醒 as voice_alert62
        for event,(_,_,default) in voice_alert62.OPTIONS.items():
            self._var(voice_alert62.key(event),"bool",default)
        import 数据与分析.运行观测 as pulse85
        menu.add_command(label="日志筛选与会话记录",command=self._log_menu85)
        menu.add_command(label="运行监控与状态时间线",command=lambda:pulse85.panel(self))
        menu.add_command(label="中文人声提醒",command=lambda:voice_alert62.panel(self))
        menu.add_command(label="运行性能与启动偏好",command=lambda:perf62.open_panel(self))
        ease45.commands(self,menu)
        menu.add_command(label="实时画面浮窗",command=lambda:review40.floating(self))
        menu.add_command(label="核对国服资源更新",command=lambda:review40.inspect_client(self,APP_DIR))
        menu.add_command(label="深度核对技能与地图",command=lambda:review40.inspect_client(self,APP_DIR,True))
        menu.add_command(label="迷你面板",command=self.show_mini)
        menu.add_command(label="经典面板 · 预览与日志",command=lambda:self.show_mini(True))
        menu.add_command(label="透明度",command=self.open_opacity)
        menu.add_separator()
        def phone_panel():
            from mobile85.pair import main as open_phone
            open_phone(self.root, vars(self).get("_mobile85"))
        menu.add_command(label="手机配对与权限",command=phone_panel)
        menu.add_command(label="教程中心 · F1",command=self.open_readme)
        menu.add_command(label="更新日志",command=lambda:self.open_readme("更新日志"))
        self.more_tools.configure(menu=menu)
        self.more_tools.pack(side=tk.LEFT,padx=(6,0))
        toolbar.columnconfigure(0,weight=1)
        primary.grid(row=0,column=0,sticky="ew")
        tools.grid(row=0,column=1,sticky="e")
        self.health = tk.StringVar()
        # Keep the live preview status available without competing for toolbar width.

        toolbar.bind("<Configure>",self._fit_toolbar,add="+")
        primary.bind("<Configure>",self._fit_toolbar,add="+")
        tools.bind("<Configure>",self._fit_toolbar,add="+")
        tk.Frame(outer,height=1,bg=C["border"]).pack(fill="x")
        # ---------------- 左：状态 / 统计 / 控制 / 选单 ----------------
        side_box = tk.Frame(outer, bg=C["side"], width=270)
        side_box.pack(side=tk.LEFT, fill=tk.Y)
        side_box.pack_propagate(False)
        self.btn_home = ttk.Button(side_box, text="实时画面", style="NavOn.TButton", command=self.show_home)
        self.btn_home.pack(fill=tk.X, padx=10, pady=(10, 2))
        self.nav = tk.Frame(side_box, bg=C["side"])
        self.nav.pack(fill=tk.X, padx=8, pady=(0, 6))
        self.nav.columnconfigure(0, weight=1, uniform="nav")
        self.nav.columnconfigure(1, weight=1, uniform="nav")

        # 操作固定在侧栏上方，统计区可滚动。
        ctl=tk.Frame(side_box,bg=C["side"])
        ctl.pack(fill=tk.X,padx=10,pady=(0,4))
        self.btn_rec=ttk.Button(ctl,text="开始录屏",command=self.toggle_record)
        from 数据与分析.录像档位 import menu as record_menu85
        self.btn_rec.bind("<Button-3>",lambda e:record_menu85(e,self.recorder),add="+")
        self.btn_rec.bind("<Shift-F10>",lambda e:record_menu85(e,self.recorder),add="+")
        self.btn_loot_now=ttk.Button(ctl,text="立即补漏巡图",style="Purple.TButton",
                                     command=self.loot_now,state=tk.DISABLED)
        for i,button in enumerate((self.btn_rec,self.btn_loot_now)):
            ctl.columnconfigure(i,weight=1,uniform="actions")
            button.grid(row=0,column=i,sticky="ew",padx=2)
        # 导航固定，状态和统计可以单独滚动。
        self.side_canvas = tk.Canvas(side_box, bg=C["side"], highlightthickness=0, width=258)
        side_sb = ttk.Scrollbar(side_box, orient=tk.VERTICAL, command=self.side_canvas.yview)
        self.side_canvas.configure(yscrollcommand=side_sb.set)
        side_sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.side_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        side = tk.Frame(self.side_canvas, bg=C["side"])
        _sw = self.side_canvas.create_window(0, 0, anchor="nw", window=side)
        side.bind("<Configure>", lambda e: self.side_canvas.configure(scrollregion=self.side_canvas.bbox("all")))
        self.side_canvas.bind("<Configure>", lambda e: self.side_canvas.itemconfigure(_sw, width=e.width))
        def card(title):
            f = tk.Frame(side, bg=C["card"], highlightthickness=0)
            f.pack(fill=tk.X, padx=10, pady=3)
            tk.Label(f, text=title, bg=C["card"], fg=C["fg"], font=("Microsoft YaHei UI", 9, "bold")).pack(
                anchor="w", padx=10, pady=(6, 2))
            return f

        c0 = card("方案")
        plrow = tk.Frame(c0, bg=C["card"])
        plrow.pack(fill=tk.X, padx=10, pady=(0, 4))
        ttk.Label(plrow,textvariable=self.v_plan,width=14).pack(side=tk.LEFT)
        self.btn_plan = ttk.Menubutton(plrow, text="管理", width=5)
        plm = tk.Menu(self.btn_plan, tearoff=0, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
        plm.add_command(label="复制当前方案",command=self.duplicate_plan)
        plm.add_command(label="把目前设定存成新方案（同一个角色）", command=self.new_plan)
        plm.add_command(label="新方案：换另一个角色（名牌、技能要重设）", command=lambda: self.new_plan(fresh_role=True))
        plm.add_command(label="覆盖保存到目前方案", command=self.overwrite_plan)
        plm.add_command(label="改名", command=self.rename_plan)
        plm.add_command(label="删除", command=self.delete_plan)
        plm.add_separator()
        plm.add_command(label="导出方案包（参数＋名牌/人物图/模型）…", command=self.export_plan)
        plm.add_command(label="从档案导入方案…", command=self.import_plan_dialog)
        self.btn_plan["menu"] = plm
        self.btn_plan.pack(side=tk.LEFT, padx=(4, 0))
        # 角色档还在（方案里会记是哪个角色），只是不另外显示；切方案就会切角色
        prow = tk.Frame(c0, bg=C["card"])
        tk.Label(prow, text="角色", bg=C["card"], fg=C["muted"], width=4, anchor="w").pack(side=tk.LEFT)
        self.v_profile = tk.StringVar()
        self.cmb_profile = ttk.Combobox(prow, textvariable=self.v_profile, state="readonly", width=12)
        self.cmb_profile.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.cmb_profile.bind("<<ComboboxSelected>>", lambda e: self.switch_profile(self.v_profile.get()))
        self.btn_prof = ttk.Menubutton(prow, text="管理", width=5)
        pm = tk.Menu(self.btn_prof, tearoff=0, bg=C["card"], fg=C["fg"], activebackground=C["blue"])
        pm.add_command(label="新增角色（复制目前设定）", command=self.new_profile)
        pm.add_command(label="改名", command=self.rename_profile)
        pm.add_command(label="删除", command=self.delete_profile)
        self.btn_prof["menu"] = pm
        self.btn_prof.pack(side=tk.LEFT, padx=(4, 0))
        plrow.pack_configure(pady=(0, 8))
        self.v_mode_disp = tk.StringVar(value=MODE_NAMES["fixed"])
        self.cmb_mode = ttk.Combobox(c0, textvariable=self.v_mode_disp, state="readonly",
                                     values=list(MODE_NAMES.values()))
        self.cmb_mode.bind("<<ComboboxSelected>>", lambda e: self._mode_from_combo())   # 不显示，模式改在『快速开始』选
        self.cmb_mode.bind("<<ComboboxSelected>>", lambda e: self._mode_from_combo())

        c1 = card("实时状态")
        self.s_state = tk.Label(c1, text="待机", bg=C["card"], fg=C["teal_t"], font="AstraTitle")
        self.s_state.pack(anchor="w", padx=10)
        self.s_pos = tk.Label(c1, text="位置：—", bg=C["card"], fg=C["fg"], justify="left")
        self.s_pos.pack(anchor="w", padx=10)
        self.s_loc = tk.Label(c1, text="定位：—", bg=C["card"], fg=C["muted"], justify="left", wraplength=210)
        self.s_loc.pack(anchor="w", padx=10, pady=(0, 8))

        c2 = card("运行统计")
        grid = tk.Frame(c2, bg=C["card"])
        grid.pack(fill=tk.X, padx=10, pady=(0, 8))
        tk.Label(grid, text="本次挂机", bg=C["card"], fg=C["muted"]).grid(row=0, column=0, sticky="w")
        tk.Label(grid, text="累计挂机", bg=C["card"], fg=C["muted"]).grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.s_session = tk.Label(grid, text="00:00:00", bg=C["card"], fg=C["cyan"], font="AstraTimer")
        self.s_session.grid(row=1, column=0, sticky="w")
        self.s_total = tk.Label(grid, text="00:00:00", bg=C["card"], fg=C["violet"], font="AstraTimer")
        self.s_total.grid(row=1, column=1, sticky="w", padx=(16, 0))
        self.s_counts = tk.Label(grid, text="装备 0 次　卷轴 0 次　归位 0 次　回平台 0 次",
                                 bg=C["card"], fg=C["fg"], wraplength=210, justify="left")
        self.s_counts.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.s_next = tk.Label(grid, text="补漏巡图：—", bg=C["card"], fg=C["link"])
        self.s_next.grid(row=3, column=0, columnspan=2, sticky="w")
        self.s_buff=tk.Label(grid,text="增益：—",bg=C["card"],fg=C["muted"],wraplength=210,justify="left")
        self.s_buff.grid(row=4,column=0,columnspan=2,sticky="w")
        self.lbl_hotkeys = tk.Label(side, text="", bg=C["side"], fg=C["muted"], wraplength=230, justify="left")
        self.lbl_hotkeys.pack(anchor="w", padx=12, pady=8)

        # 右边主区域：『实时画面』和『设定页』二选一（设定页打开时，右侧留一个小画面）
        self.main = tk.Frame(outer, bg=C["bg"])
        self.main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.set_frame = tk.Frame(self.main, bg=C["bg"])

        # ---------------- 设定页（可卷动） ----------------
        self.settings_split = settings = ttk.PanedWindow(self.set_frame, orient=tk.HORIZONTAL)
        settings.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        mid = tk.Frame(settings, bg=C["page"], width=690)
        mid.pack_propagate(False)
        settings.add(mid, weight=3)
        trow = tk.Frame(mid, bg=C["page"])
        trow.pack(fill=tk.X, padx=12, pady=(10, 4))
        ttk.Button(trow, text="← 返回画面", command=self.show_home).pack(side=tk.LEFT, padx=(0, 10))
        self.page_title = tk.Label(trow, text="", bg=C["page"], fg="white", font="AstraTitle")
        self.page_title.pack(side=tk.LEFT)
        ttk.Button(trow,text="回到顶部",command=lambda:self.page_canvas.yview_moveto(0)).pack(side=tk.RIGHT,padx=4)
        ttk.Button(trow,text="收起侧栏",command=self.toggle_sidebar).pack(side=tk.RIGHT)
        self.sidebar_button = trow.winfo_children()[-1]
        import 界面组件.工作台 as studio160
        ttk.Button(trow,text="本页教程",width=9,command=lambda:studio160.help_page(self)).pack(side="right",padx=3)
        self.root.bind("<F1>",lambda e:studio160.help_page(self))
        self.root.bind("<Control-F6>",lambda e:studio160.report(self))
        self.recheck85=ttk.Button(trow,text="复检",width=5,command=self._quick_show_checklist)
        self._cur_page=None
        self._var("RECOVERY_PATH",default="")
        studio160.pulse(self)
        self.page_tip = tk.Label(mid,anchor="w",bg=C["page"],fg=C["muted"])
        self.page_tip.pack(fill="x",padx=16,pady=(0,6))
        self.page_tip.bind("<Configure>",lambda e:self.page_tip.configure(wraplength=max(250,e.width-4)))
        self.shortcuts = ttk.Frame(mid)
        self.shortcuts.pack(fill="x",padx=14,pady=(0,6))
        holder = tk.Frame(mid, bg=C["page"])
        holder.pack(fill=tk.BOTH, expand=True)
        self.page_canvas = tk.Canvas(holder, bg=C["page"], highlightthickness=0)
        sb = ttk.Scrollbar(holder, orient=tk.VERTICAL, command=self.page_canvas.yview)
        self.page_hscroll = ttk.Scrollbar(holder, orient=tk.HORIZONTAL, command=self.page_canvas.xview)
        self.page_canvas.configure(yscrollcommand=sb.set, xscrollcommand=self.page_hscroll.set)
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.page_canvas.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.page_hscroll.grid(row=1, column=0, sticky="ew")
        self.page_hscroll.grid_remove()
        self.page_inner = ttk.Frame(self.page_canvas)
        self._page_win = self.page_canvas.create_window(0, 0, anchor="nw", window=self.page_inner)
        self.page_inner.bind("<Configure>", lambda e: self.page_canvas.configure(
            scrollregion=self.page_canvas.bbox("all")))
        self.page_canvas.bind("<Configure>", lambda e: self._fit_settings_page())
        self.root.bind("<FocusIn>",self._reveal_editor_focus,add="+")
        mid.bind_all("<MouseWheel>", self._page_wheel, add="+")
        # 12/02：滚轮卷页面时，游标刚好停在数字框 / 下拉框上会把数值改掉 → 这些框不吃滚轮，改成卷页面
        def _no_wheel(e):
            try:
                if e.widget is self.root.focus_get():
                    return None                           # 先点过这个框（有游标在里面）：滚轮照样改数值
            except Exception:
                pass
            self._page_wheel(e)
            return "break"
        for cls in ("TSpinbox", "TCombobox", "Spinbox", "Scale", "TScale"):
            self.root.bind_class(cls, "<MouseWheel>", _no_wheel)
        self.pages, self.nav_btns = {}, {}

        nb = None
        quick = self._tab(nb, "快速开始")
        self._tab_basic(nb)            # 共用：基本设定
        self._tab_templates(nb)        # 共用：人物定位 / 怪物辨识
        self._tab_keys(nb)             # 共用：按键 / 喝水 / 增益
        self._tab_loot(nb)             # 共用：捡掉落物
        self._tab_fixed(nb)            # 模式：定点挂机（含自己的技能）
        self._tab_grab(nb)             # 模式：抢怪（定点挂机加挂）
        self._tab_platform(nb)         # 模式：平台巡逻（含自己的技能）
        self._tab_full_patrol(nb)
        self._tab_advanced(nb)         # 共用：进阶
        import 界面组件.界面框架60 as ui60
        ui60.editor(self,*self.parts60)
        self._build_quick(quick)
        self._organize_navigation()
        ui55.nav(self,side_box,ctl,side_sb,menu)
        self._build_shortcut_targets()
        self._setup_folds()
        self._index_cache={}
        def warm():
            # show_page already builds and caches each shortcut strip on first use.
            # Avoid creating and repacking invisible Tk buttons before the first frame.
            todo=iter(self.pages)
            def step():
                n=next(todo,None)
                if n is not None:
                    self._index_refresh(precache=n)
                    self.root.after(30,step)
            step()
        self.root.after_idle(warm)
        # 顶栏统一保存，页面保留 Ctrl+S。
        self.root.bind("<Control-s>", lambda event: self.save_config(), add="+")

        # 设定页右边：小画面（挂机时边调边看）
        self.sidebar = pipf = tk.Frame(settings, bg=C["bg"], width=242)
        pipf.pack_propagate(False)
        settings.add(pipf, weight=1)
        ttk.Button(pipf, text="打开实时画面", command=self.show_home).pack(anchor="w")
        self.pip = tk.Canvas(pipf, bg=C["plot"], height=118, highlightthickness=1, highlightbackground=C["border"],
                             cursor="hand2")
        self.pip.pack(fill=tk.X, pady=(4, 4))
        self.pip.bind("<Configure>", lambda e: e.width > 60 and abs(self.pip.winfo_reqheight() - int(e.width * 9 / 16))
                      > 4 and self.pip.configure(height=int(e.width * 9 / 16)))
        self.pip.bind("<Button-1>", lambda e: self.show_home())

        self._build_index(pipf)
        # ---------------- 实时画面 + 日志 ----------------
        self.home_frame = home = tk.Frame(self.main,bg=C["bg"])
        self._view_target = "home"
        self._home_unmapped85 = True
        status = tk.Frame(home,bg=C["side"])
        status.pack(side="bottom",fill="x",padx=6,pady=(2,5))
        self.home_metrics = {}
        self._metric_cells85 = []
        for k in ("采集 FPS","识别 FPS","抓图 ms","YOLO ms","双机 RTT ms","内存 MB","整卡 GPU %"):
            cell = tk.Frame(status,bg=C["side"])
            cell.pack(side="left",expand=True,pady=4)
            self._metric_cells85.append(cell)
            tk.Label(cell,text=k,bg=C["side"],fg=C["muted"]).pack(side="left")
            value = tk.Label(cell,text="—",bg=C["side"],fg=C["cyan"],font=("Consolas",11,"bold"))
            value.pack(side="left",padx=4)
            for widget in (cell,*cell.winfo_children()):
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>",lambda e:self.open_panel())
            self.home_metrics[k] = value

        self._rail_host85 = host = tk.Frame(home,bg=C["bg"],width=302)
        viewport = tk.Canvas(host,bg=C["bg"],highlightthickness=0,width=1,height=1)
        track = ttk.Scrollbar(host,command=viewport.yview)
        viewport.configure(yscrollcommand=track.set)
        viewport.pack(side="left",fill="both",expand=True)
        self.home_rail = rail = tk.Frame(viewport,bg=C["bg"])
        item = viewport.create_window(0,0,window=rail,anchor="nw")
        def fit_cards(event=None):
            # Reserve space for the map even if the cards overflow.
            need = rail.winfo_reqheight() + (64 if self.map_box.winfo_manager() else 0)
            height = viewport.winfo_height()
            if need>height and not track.winfo_manager():
                track.pack(side="right",fill="y",before=viewport)
            elif need<=height and track.winfo_manager():
                track.pack_forget()
                viewport.yview_moveto(0)
            size = (viewport.winfo_width(),max(height,need))
            if getattr(viewport,"card_size",None)!=size:
                viewport.card_size=size
                viewport.itemconfigure(item,width=size[0],height=size[1])
                viewport.configure(scrollregion=(0,0,*size))
        viewport.bind("<Configure>",fit_cards)
        rail.bind("<Configure>",fit_cards)
        self._fit_cards85 = fit_cards
        from 数据与分析.站位观察 import HomeObserver
        self.home_observer=HomeObserver(home,rail,C)
        from 数据与分析.站位证据 import EvidenceBar
        self.home_observer.evidence=EvidenceBar(self.home_observer.bar,self.home_observer,self,APP_DIR,C,bot.STOP_EVENT.is_set)
        host.pack(side="right",fill="y",padx=(2,6),pady=6)
        host.pack_propagate(False)
        def resize_rail(e):
            # Automatic collapse must not change the user's saved preference.
            small = e.width < 565*self._ui_scale85
            if small != getattr(self, "_rail_small85", False):
                self._rail_small85 = small
                restore = getattr(self, "_rail_auto85", False)
                self._rail_auto85 = small and self.show_topology.get()
                if self._rail_auto85 or (restore and not small):
                    self._auto_layout85 = True
                    try:
                        self.show_topology.set(not small)
                    finally:
                        self._auto_layout85 = False
            width = min(max(244, int(e.width*.39)), max(268, min(380, int(e.width*.24)), round(246*self._ui_scale85)))
            if int(host.cget("width"))!=width:
                host.configure(width=width)
        home.bind("<Configure>",resize_rail)
        self.home_exp = ef = tk.Frame(rail, bg=C["card"])
        ef.pack(side=tk.BOTTOM,fill=tk.X, padx=10, pady=(8, 10))
        ef.columnconfigure((0, 1), weight=1)
        tk.Label(ef, text="本次均值 / 时", bg=C["card"], fg=C["muted"]).grid(row=0, column=0, sticky="w")
        tk.Label(ef, text="近 1 分 / 时", bg=C["card"], fg=C["muted"]).grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.s_exp_avg = tk.Label(ef, text="—", bg=C["card"], fg=C["fg"], font="AstraTitle")
        self.s_exp_avg.grid(row=1, column=0, sticky="w")
        self.s_exp_1m = tk.Label(ef, text="—", bg=C["card"], fg=C["cyan"], font="AstraTitle")
        self.s_exp_1m.grid(row=1, column=1, sticky="w", padx=(16, 0))
        self.exp_canvas = tk.Canvas(ef, width=216, height=64, bg=C["plot"], highlightthickness=0)
        self.exp_canvas.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 5))
        self.exp_canvas.bind("<Configure>", lambda _event: self._draw_exp_curve())
        self.s_exp_info = tk.Label(ef, text="本次 —　近5分 —", bg=C["card"], fg=C["fg"], justify="left")
        self.s_exp_info.grid(row=3, column=0, columnspan=2, sticky="w")
        self.s_exp_pct = tk.Label(ef, text="升级进度 —", bg=C["card"], fg=C["muted"])
        self.s_exp_pct.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.exp_progress = tk.Canvas(ef, width=216, height=8, bg=C["card"], highlightthickness=0)
        self.exp_progress.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 3))
        self.exp_progress.bind("<Configure>", lambda _event: self._draw_progress(self.exp_progress, self._home_exp_pct))
        self._home_exp_pct = None
        self.exp_canvas.bind("<Map>",lambda e:self._draw_exp_curve(),add="+")
        self.exp_progress.bind("<Map>",lambda e:self._draw_progress(self.exp_progress,self._home_exp_pct),add="+")
        self.s_exp_eta = tk.Label(ef, text="距升级 —", bg=C["card"], fg=C["link"], justify="left")
        self.s_exp_eta.grid(row=6, column=0, columnspan=2, sticky="w")
        nrow = tk.Frame(ef, bg=C["card"])
        nrow.grid(row=7, column=0, columnspan=2, sticky="ew")
        self.s_exp_note = tk.Label(nrow, text="", bg=C["card"], fg=C["muted"], wraplength=196, justify="left")
        self.s_exp_note.pack(side=tk.LEFT)
        ttk.Button(nrow, text="重置", width=5, command=self.reset_exp).pack(side=tk.RIGHT)

        self.exp_identity = tk.StringVar(value="等级待识别 · 点击设置职业")
        self.exp_minute = tk.StringVar(value="— 经验/分")
        header=tk.Label(rail,textvariable=self.exp_identity,font=("Microsoft YaHei UI",10,"bold"),fg="white",bg=C["card"],anchor="w",cursor="hand2")
        header.pack(side="bottom",fill="x",padx=10)
        header.bind("<Button-1>",lambda e:self._edit_identity())
        tk.Label(ef,textvariable=self.exp_minute,bg=C["card"],fg=C["cyan"]).grid(row=4,column=1,sticky="e")
        self.s_exp_pct.grid_configure(columnspan=1)
        self.map_box = tk.Frame(rail,bg=C["card"])
        self.map_box.pack(fill="both",expand=True)
        maphead = tk.Frame(self.map_box,bg=C["card"])
        maphead.pack(fill="x",padx=10,pady=6)
        tk.Label(maphead,text="地图拓扑",fg=C["link"],bg=C["card"],font=("Microsoft YaHei UI",11,"bold")).pack(side="left")
        self._atlas_view = (1.,0,0)
        self._atlas_base = False
        self._atlas_edit = False
        ttk.Button(maphead,text="补漏",width=5,command=self._topo_click).pack(side="right")
        ttk.Button(maphead,text="复位",width=5,command=self._atlas_reset).pack(side="right",padx=3)
        self.atlas_base_btn = ttk.Button(maphead,text="看底图",width=6,command=self._atlas_toggle)
        self.atlas_base_btn.pack(side="right")
        bar = tk.Frame(self.map_box,bg=C["card"])
        bar.pack(fill="x",padx=8,pady=(0,4))
        self.atlas_edit_btn = ttk.Button(bar,text="全图加站",width=9,command=self._atlas_edit_toggle)
        self.atlas_edit_btn.pack(side="left")
        from 地图与寻路.地图编辑器 import launch as edit_atlas85
        ttk.Button(bar,text="地图编辑中心",width=12,command=lambda: edit_atlas85(self,"loot" if bot.MODE=="fixed" else "full")).pack(side="left",padx=3)
        self.v_topo_mobs = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar,text="怪物点",variable=self.v_topo_mobs,command=self._redraw_topo).pack(side="right")
        self.atlas_hint = tk.Label(bar,text="滚轮缩放 · 右拖",bg=C["card"],fg=C["muted"])
        self.atlas_hint.pack(side="left",padx=4)
        # Let compact topology commands wrap before clipping labels.
        for group in (maphead,bar):
            commands=group.winfo_children()
            if group is maphead:commands=commands[:1]+commands[:0:-1]
            if group is bar:
                commands=commands[:-1]
                self.atlas_hint.pack_forget()
            for command in commands:
                command.pack_forget()
                if isinstance(command,ttk.Button):command.configure(width=0)
            def arrange(event,widgets=commands,host=group):
                if getattr(host,'_flow85',None)==event.width:return
                host._flow85=event.width
                row=col=used=0
                for widget in widgets:
                    size=widget.winfo_reqwidth()+4
                    if col and (row or used+size>event.width):
                        row+=1
                        used=col=0
                    widget.grid(row=row,column=col,columnspan=len(widgets) if row else 1,padx=2,pady=1,sticky="w")
                    used+=size
                    col+=1
                if host is bar:
                    self.atlas_hint.grid(row=row+1,column=0,columnspan=len(widgets),sticky="w")
                    self.atlas_hint.configure(wraplength=max(100,event.width-8),font="AstraSmall")
            group.bind("<Configure>",arrange,add="+")
        self.home_split = right = ttk.PanedWindow(home, orient=tk.VERTICAL)
        right.pack(fill=tk.BOTH, expand=True)
        self.home_split_v2 = right

        view = tk.Frame(right, bg=C["bg"])
        right.add(view, weight=3)
        top = tk.Frame(view, bg=C["bg"])
        top.pack(fill=tk.X, padx=9, pady=(6, 3))
        tk.Label(top, text="实时画面", bg=C["bg"], fg=C["fg"], font="AstraTitle").pack(
            side=tk.LEFT)
        tk.Label(top, text="运行", bg=C["bg"], fg=C["muted"]).pack(side=tk.LEFT, padx=(12, 2))
        self.cmb_runmode = ttk.Combobox(top, textvariable=self.vars["RUN_MODE"][0], values=["本机", "双机"],
                                        state="readonly", width=5)
        self.cmb_runmode.pack(side=tk.LEFT)
        self.v_show_mobs = tk.BooleanVar(value=False)
        self.v_show_ladder = tk.BooleanVar(value=True)
        self.v_show_plat = tk.BooleanVar(value=False)
        self.v_show_range = tk.BooleanVar(value=False)
        self.v_show_drops = tk.BooleanVar(value=False)
        self.lbl_status = tk.Label(top, text="状态：待机", bg=C["bg"], fg=C["fg"], anchor="w",
                                   font=("Microsoft YaHei UI", 9, "bold"))
        self.expand55=ttk.Button(top,text="专注模式",width=0,style="Teal.TButton",command=lambda:ui55.monitor(self,not getattr(self,"monitor55",False)))
        self.expand55.pack(side="right")
        self.lbl_status.configure(width=1, bg=C["side"],padx=8,pady=3)
        self.lbl_status.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(12, 0))
        overlays = tk.Frame(view, bg=C["bg"])
        overlays.pack(fill=tk.X, padx=8, pady=(0, 3))
        self.overlay_bar = overlays
        for txt, var in (("怪物", self.v_show_mobs), ("梯子", self.v_show_ladder),
                         ("平台边界", self.v_show_plat), ("攻击范围", self.v_show_range),
                         ("掉落物", self.v_show_drops)):
            switch(overlays, txt, var).pack(side=tk.LEFT,padx=2)
        self.route_info = tk.StringVar()
        self.route_label = tk.Label(overlays, textvariable=self.route_info, bg=C["bg"], fg=C["cyan"],width=1,anchor="w")
        canv_row = tk.Frame(view, bg=C["bg"])
        canv_row.pack(fill=tk.BOTH, expand=True, padx=8)
        self.canvas = tk.Canvas(canv_row, height=180, width=280, bg=C["plot"], highlightthickness=1, highlightbackground=C["border"],
                                cursor="crosshair")
        self.canvas.bind("<ButtonPress-1>", self._crop_press)
        self.canvas.bind("<B1-Motion>", self._crop_drag)
        self.canvas.bind("<ButtonRelease-1>", self._crop_release)
        self.topo = tk.Canvas(self.map_box, bg=C["plot"], width=1,height=48, highlightthickness=1,
                              highlightbackground=C["border"])
        self.topo.pack(fill="both",expand=True,padx=8,pady=(0,8))
        def empty_topology(event):
            if not self.topo.winfo_viewable():return
            self.topo.delete("empty85")
            if getattr(self,'md',None) is None:
                self.topo.create_text(self.topo.winfo_width()//2,self.topo.winfo_height()//2,
                                      text="选择地图后显示拓扑",fill=C["muted"],font="AstraSmall",tags="empty85")
        self.topo.bind("<Configure>",empty_topology,add="+")
        self.topo.bind("<Map>",empty_topology,add="+")
        self.show_topology = tk.BooleanVar(value=True)
        def display_topology(*_):
            if self.show_topology.get():
                self._rail_host85.pack(side="right",fill="y",padx=(2,6),pady=6,before=self.home_split)
            else:
                self._rail_host85.pack_forget()
            if not getattr(self,"_auto_layout85",False) and hasattr(self,"prefs"):
                self._rail_auto85 = False
                self.save_ui("home_data_rail",self.show_topology.get())
        self.show_topology.trace_add("write",display_topology)
        self.rail_switch = switch(overlays,"数据栏",self.show_topology)
        self.rail_switch.pack(side="right")
        self.route_label.pack(side="left",fill="x",expand=True)
        def fit_overlays(event):
            compact = event.width < 590*self._ui_scale85
            if getattr(self,"_compact_overlays",None)==compact:
                return
            self._compact_overlays = compact
            for widget in overlays.winfo_children():
                if widget is self.route_label:
                    continue
                for child in widget.winfo_children():
                    if isinstance(child,tk.Label):
                        if not hasattr(child,"full_label"):
                            child.full_label = child.cget("text")
                        label = child.full_label
                        child.config(text={"平台边界":"平台","攻击范围":"范围","掉落物":"掉落"}.get(label,label)
                                     if compact else label)
                        widget.repaint()
        overlays.bind("<Configure>",fit_overlays)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.topo.bind("<Map>", self._queue_topo_layout)
        self.topo.bind("<Configure>", self._queue_topo_layout)
        self.topo.bind("<Button-1>", self._atlas_pick)
        self.topo.bind("<MouseWheel>", self._atlas_zoom)
        self.topo.bind("<Button-3>", lambda e: setattr(self,"_atlas_down",(e.x,e.y,self._atlas_view)))
        self.topo.bind("<B3-Motion>", self._atlas_drag)
        self.topo.bind("<Double-Button-3>", lambda e: self._atlas_reset())
        self.topo.configure(cursor="hand2")
        self._topo_map = None

        logf = tk.Frame(right, bg=C["bg"])
        self.log55=logf
        right.add(logf, weight=1)
        def size_preview(event=None):
            if right.winfo_height()<180 or len(right.panes())<2:return
            def fit_sash():
                if not right.winfo_exists() or len(right.panes())<2:return
                height = right.winfo_height()
                if height<180:return
                minimum = min(height//2, log_header.winfo_reqheight()+round(44*self._ui_scale85)+16)
                # Preserve the user sash on width-only changes (sidebar or focus).
                signature=height
                if getattr(right,"_fit_signature85",None)==signature:
                    return
                right._fit_signature85=signature
                stored = getattr(self,"prefs",{}).get("home_split_v2")
                target = int(stored) if isinstance(stored,(int,float)) else height-max(minimum,min(152,height//5))
                right.sashpos(0,max(100,min(height-minimum,target)))
            right.after_idle(fit_sash)
        right.bind("<Configure>",size_preview,add="+")
        log_header = hdr = tk.Frame(logf, bg=C["side"],padx=4,pady=2)
        hdr.pack(fill=tk.X, padx=6, pady=(4, 2))
        tabs = ui55.tabs(self,hdr,menu)
        filters = tk.Frame(hdr,bg=C["side"])
        filters.pack(side="right",fill="x",expand=True)
        def fit_filters(event):
            if getattr(event.widget,"_fit_width85",None)==event.width:return
            event.widget._fit_width85=event.width
            short = event.width < 600*self._ui_scale85
            for key,button in self.tabs55.items():
                label = key[:2] if short else key
                if button.cget("text")!=label:button.configure(text=label)
            stacked = event.width < tabs.winfo_reqwidth()+filters.winfo_reqwidth()+14
            side = "bottom" if stacked else "right"
            if filters.pack_info()["side"] != side:
                filters.pack_configure(side=side,pady=(4 if stacked else 0,0))
                tabs.pack_configure(side="top" if stacked else "left", anchor="w")
                size_preview()
        hdr.bind("<Configure>",fit_filters)
        hdr = filters
        ttk.Button(hdr,text="选项",width=5,command=self._log_menu85).pack(side="right")
        from 数据与分析.日志分级 import Book
        from collections import deque
        self.log_book85=Book()
        self.log_ids85=deque(maxlen=3000)
        self.log_visible85=deque(maxlen=3000)
        self.log_follow85=tk.BooleanVar(value=True)
        self.log_alert85=tk.BooleanVar(value=False)
        self.v_log_find = tk.StringVar()
        self.v_log_kind = tk.StringVar(value="全部")
        
        kc = ttk.Combobox(hdr, textvariable=self.v_log_kind, values=list(self.LOG_KINDS), state="readonly", width=6)
        kc.pack(side=tk.LEFT)
        kc.bind("<<ComboboxSelected>>", lambda e: self._log_refilter())
        ttk.Label(hdr, text="搜索",background=C["side"],foreground=C["muted"]).pack(side=tk.LEFT, padx=(8, 2))
        fe = ttk.Entry(hdr, textvariable=self.v_log_find, width=7)
        fe.pack(side=tk.LEFT,fill="x",expand=True,padx=(0,5))
        def search_log(*_):
            if getattr(self, "_search_timer", None):
                self.root.after_cancel(self._search_timer)
            self._search_timer = self.root.after(200, self._log_refilter)
        self.v_log_find.trace_add("write", search_log)
        self.txt_log = ScrolledText(logf, width=30,height=5, font=("Consolas", 10), bg=C["plot"], fg=C["muted"],
                                    insertbackground="white", relief="flat", borderwidth=0)
        for tag,key in (("regular","muted"),("detail","trace"),("warning","orange_t"),
                        ("error","red_t"),("event","cyan"),("gain","teal_t"),("nav","violet")):
            self.txt_log.tag_configure(tag,foreground=C[key])
        from 界面组件.日志工具 import details
        self.txt_log.bind('<Button-3>',self._log_menu85)
        self.txt_log.bind('<Double-1>',lambda event:self.root.after_idle(lambda:details(self)))
        self.txt_log.configure(padx=12,pady=7,spacing1=2,spacing3=2,wrap="word")
        self.txt_log.vbar.pack_forget()
        scroll = ttk.Scrollbar(self.txt_log.frame,command=self.txt_log.yview)
        scroll.pack(side="right",fill="y",before=self.txt_log._w)
        self.txt_log.configure(yscrollcommand=scroll.set)
        self.txt_log.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        def follow_log(event=None):
            if self.log_follow85.get() and getattr(self,"_log_scroll85",False) and self._view_target=="home" and self.txt_log.winfo_viewable():
                self.txt_log.see(tk.END)
                self._log_scroll85=False
        self._follow_log85=follow_log
        self.txt_log.bind("<Map>",follow_log,add="+")
        ui55.dashboard(self,view,header,status,ef,menu)

    PAGE_NAMES = {"基本": "共用·基本设定", "按键/技能": "共用·按键喝水", "人物/梯子/怪物": "共用·人物定位",
                  "巡图捡物": "共用·捡掉落物", "进阶": "共用·进阶", "抢怪": "抢怪模式"}

    # =============================================================
    # 设定读写
    # =============================================================
    def _load_config(self):
        cfg = {}
        present = os.path.exists(_layout.locate(CONFIG_PATH))
        if present:
            try:
                cfg = astra_store.read(_layout.locate(Path(CONFIG_PATH)))
            except Exception:
                log_exception("读取 config.json")
                raise RuntimeError("配置在启动期间损坏，已停止；请重新打开程序恢复备份。")
        self._revision85 = astra_store.Revision(cfg, present)
        self.total_sec = self._revision85.seconds
        try:                                              # 旧版根目录地图迁移
            import 地图与寻路.地图库 as map_lib
            n = map_lib.migrate_root(APP_DIR, cfg)
            if n:
                self.log(f"🗂 {n} 张地图已整理到「地图数据」")
        except Exception:
            log_exception("整理地图库")
        self._apply_loaded(cfg)
        self.plans = dict(cfg.get("PLANS") or {})
        if int(cfg.get("CFG_VER", 1) or 1) < 3:
            for pd in self.plans.values():
                if pd.get("LADDER_JUMP_STYLE") == "hold":
                    pd["LADDER_JUMP_STYLE"] = "run"
        self.plan = cfg.get("PLAN") if cfg.get("PLAN") in self.plans else ""
        self._import_plan_files()
        self._plan_refresh_combo()
        fp = getattr(self, "_first_plan", None)
        if not self.plan and fp in self.plans:
            # 第一次有方案：直接套用（例如原始码资料夹的 config.json 比较旧，备份的方案才是调好的）
            self.root.after(400, lambda: self.switch_plan(fp))

    def _apply_loaded(self, cfg):
        cfg=astra_store.normalize(cfg)
        if not cfg.get("FPS_POLICY"):
            old=str(cfg.get("PERCEPT_FPS",30)).split(".")[0]
            cfg=dict(cfg,FPS_POLICY=old if old in ("45","60") else "自适应")
        """把一份设定（config.json 或方案）套到介面上。"""
        from 地图与寻路.地图库 import resolve_map
        for item in [cfg,*((cfg.get("PLANS") or {}).values())]:
            if isinstance(item,dict) and isinstance(item.get("MAP_JSON"),str):
                item["MAP_JSON"]=resolve_map(APP_DIR,item["MAP_JSON"])
        if "RUN_MODE" not in cfg and "REMOTE_HOST" in cfg:
            cfg["RUN_MODE"] = "双机" if (cfg.get("REMOTE_HOST") or "").strip() else "本机"
        migrate_defaults85(cfg)
        for key, (v, kind) in self.vars.items():
            val = cfg.get(key, getattr(bot, key, None))
            if key=="LOOT_POLICY85":
                from 战斗与巡逻.巡图拾取 import policy
                val=policy(cfg.get(key))
            if key=="LOOT_AUTO_TIME85":val=cfg.get(key,True)
            if key in ("DYNAMIC_SKILLS40","HYBRID_LOOP85"):val=cfg.get(key) is True
            if val is None:
                if kind == "optint":
                    val = ""                      # 可留空的数字：None＝空白
                else:
                    val = v.get()                 # 设定档和程式都没有 → 保留介面上的预设值
            try:
                v.set(val)
            except tk.TclError:
                pass
        self.body_offset = cfg.get("BODY_TAG_OFFSET", bot.BODY_TAG_OFFSET)
        if not hasattr(self, "_revision85"):
            self.total_sec = float(cfg.get("TOTAL_RUN_SEC", 0) or 0)
        hx = cfg.get("HOME_X", bot.HOME_X)
        self.v_home_x.set("" if hx is None else str(hx))
        le = cfg.get("LOOT_EVERY", list(bot.LOOT_EVERY))
        self.v_loot_min.set(round(le[0] / 60, 2))
        self.v_loot_max.set(round(le[1] / 60, 2))
        self.route = normalize_route(cfg.get("LOOT_ROUTE", bot.LOOT_ROUTE))
        self.avoid50={str(k):[v for v in values if type(v) is int] for k,values in (cfg.get("AVOID50") or {}).items() if isinstance(values,list)}
        if getattr(self,'md',None):self.md.avoid50=set(self.avoid50.get(str(self.md.id),[]))
        from 战斗与巡逻.巡逻控制 import thresholds
        self.hold60=thresholds(cfg.get("SMART_HOLD60"))
        self.saved60=thresholds(self.hold60)
        import 界面组件.界面框架60 as ui60
        ui60.baseline(self)
        self.full_patrol_routes = {str(k): list(v) for k, v in cfg.get("FULL_PATROL_ROUTES", {}).items()}
        from 地图与寻路.路线收益 import valid_plan
        dwell_data=cfg.get('FULL_PATROL_DWELLS')
        self.route_guides85={key:dict(route=list(route),guide85=guide)
            for key,route in self.full_patrol_routes.items()
            if isinstance(dwell_data,dict) and (guide:=valid_plan(dwell_data.get(key),route))}
        self.full_patrol_dwells = {
            key: bot.full_stop_times(cfg.get("FULL_PATROL_DWELLS"), key, route)
            for key, route in self.full_patrol_routes.items()
        }
        self._full_route_refresh()
        self._route_refresh()
        dw = cfg.get("LOOT_DWELL", list(bot.LOOT_DWELL))
        self.v_dwell_min.set(dw[0])
        self.v_dwell_max.set(dw[1])
        self.flower_point = cfg.get("FLOWER_POINT", bot.FLOWER_POINT)
        lv=bot.holy_symbol.level(cfg.get("FLOWER_LEVEL"),cfg.get("FLOWER_DURATION",120))
        self.vars["FLOWER_LEVEL"][0].set(lv)
        if lv:self.q_hs_lv.current(30-lv)
        else:self.q_hs_lv.set("")
        self.buffs = [dict(b) for b in cfg.get("BUFFS", [])]
        self._buff_refresh()
        self._skills_load(cfg)
        profs = cfg.get("PROFILES")
        if not profs:
            name = cfg.get("PROFILE") or "龙骑"
            profs = {name: self._profile_snapshot()}       # 旧设定档：目前的设定就是第一个角色
        self.profiles = profs
        self.profile = cfg.get("PROFILE") if cfg.get("PROFILE") in profs else next(iter(profs))
        self._profile_apply(self.profiles[self.profile])
        self._profile_refresh_combo()
        self._mode_to_combo()
        for fn in ("_fixed_pos_refresh", "_plat_refresh", "_mode_heads_refresh"):
            if hasattr(self, fn):
                getattr(self, fn)()

        if hasattr(self,'draft_fields85'):self.draft_fields85.checkpoint()

    def collect_config(self):
        import 配置与维护.设置审查 as review
        draft=getattr(self,"draft_fields85",None)
        if draft and hasattr(draft,"warning"):
            for key,raw in draft.values().items():
                if raw!=draft.base[key] and (reason:=draft.warning(key,raw)):
                    page,control=draft.fields[key][0]
                    self._goto_control(page,control)
                    raise ValueError(f"{draft.names.get(key,key)} · {reason}")
        review.validate(self)
        cfg = {}
        for key, (v, kind) in self.vars.items():
            try:
                val = v.get()
            except tk.TclError:
                raise ValueError(f"{key} 的数值格式不对")
            if kind == "str":
                val = val.strip() or None
            elif kind == "optint":
                try:
                    val = int(float(str(val).strip())) if str(val).strip() else None
                except ValueError:
                    raise ValueError(f"{key} 要填数字（或留空）")
            if key in ("TAG_DX","TAG_DY") and abs(val)>80:
                raise ValueError("脚底偏移必须在 -80 至 80 之间")
            if isinstance(val,float) and not review.math.isfinite(val):raise ValueError(f'{key} 必须是有限数字')
            cfg[key] = val
        if cfg.get('MODE')=='platform' and cfg.get('PLAT_STYLE')!='full' and getattr(self,'md',None):
            from 配置与维护.设置草稿 import BOUND,area
            if cfg.get('PLAT_PLATFORM') is not None and any(cfg.get(k) is not None for k in BOUND):
                area(self)
        from 界面组件.交互规则 import bindings
        bindings(cfg,HOTKEY_CHOICES)
        cfg["BODY_TAG_OFFSET"] = self.body_offset
        cfg["TOTAL_RUN_SEC"] = int(self.total_sec)
        hx = self.v_home_x.get().strip()
        cfg["HOME_X"] = int(float(hx)) if hx else None
        lo, hi = float(self.v_loot_min.get()), float(self.v_loot_max.get())
        if hi < lo:
            lo, hi = hi, lo
        cfg["LOOT_EVERY"] = [int(lo * 60), int(hi * 60)]
        d0, d1 = float(self.v_dwell_min.get()), float(self.v_dwell_max.get())
        cfg["LOOT_DWELL"] = [min(d0, d1), max(d0, d1)]
        cfg=astra_store.normalize(cfg,strict=True)
        cfg["LOOT_ROUTE"] = [dict(it) for it in self.route]
        cfg["AVOID50"]={k:list(v) for k,v in self.avoid50.items() if v}
        cfg["FULL_PATROL_ROUTES"] = {key: list(route) for key, route in self.full_patrol_routes.items() if route}
        from 战斗与巡逻.巡逻控制 import thresholds
        cfg["SMART_HOLD60"]=thresholds(getattr(self,"hold60",{}))
        cfg["FULL_PATROL_DWELLS"] = self._full_route_dump_times()
        cfg["BUFFS"] = [dict(b) for b in self.buffs]
        self._skills_dump(cfg)
        cfg["FLOWER_POINT"] = getattr(self, "flower_point", None)
        self.profiles[self.profile] = self._profile_snapshot()
        cfg["PROFILES"] = {k: dict(v) for k, v in self.profiles.items()}
        cfg["PROFILE"] = self.profile
        cfg["PROFILE_NAME"] = self.profile
        cfg["CFG_VER"] = 4
        cfg["SCROLL_CONF_V4"] = True
        cfg["SIDE_V5"] = True                      # 卷轴门槛已经照新预设升级过（之后你改回 0.5 也不会再动）
        if getattr(self, "plan", "") in getattr(self, "plans", {}):
            self.plans[self.plan] = self._plan_from(cfg)      # 目前的方案跟着设定一起存
        cfg["PLANS"] = {k: dict(v) for k, v in getattr(self, "plans", {}).items()}
        cfg["PLAN"] = getattr(self, "plan", "")
        return cfg

    def apply_config(self, cfg):
        vars(bot).update(astra_store.runtime_values(cfg, vars(bot)))
        bot.apply_mode_overrides()                       # 平台巡逻 / 抢怪各用自己那套参数

    def _write_config85(self, path, changes, *, existing=False):
        rev = getattr(self, "_revision85", None)
        if rev is None:
            # 允许离线窗口使用自定义加载器。
            rev = astra_store.Revision(astra_store.read(path) if path.exists() else {}, path.exists())
            self._revision85 = rev
        saved = astra_store.update(path, changes, existing=existing,
                                   revision=rev, elapsed=getattr(self, "total_sec", rev.seconds))
        if saved is not None:
            self.total_sec = rev.seconds
        return saved

    def _save_elapsed85(self):
        # Do not persist unsaved UI edits as a side effect of ending a session.
        try:
            path=_layout.locate(Path(CONFIG_PATH))
            App._write_config85(self, path, {}, existing=True)
        except Exception as exc:
            self.log(f"累计时长未写入 · {type(exc).__name__}")

    def _save_or_retry85(self):
        if getattr(self, "_apply_error85", None) and not getattr(self, "dirty", False):
            from 配置与维护.运行状态 import retry_saved
            if retry_saved(self, bot, _layout.locate(Path(CONFIG_PATH))):
                self.log("已重新载入保存的设置")
                toast(self.root, "设置已生效")
            return
        self.save_config()

    def save_config(self, quiet=False):
        previous_plans=dict(getattr(self,"plans",{}))
        previous_profiles=dict(getattr(self,"profiles",{}))
        try:
            cfg = self.collect_config()
        except (ValueError,OverflowError,tk.TclError) as e:
            self.plans,self.profiles=previous_plans,previous_profiles
            messagebox.showerror("设定错误", str(e))
            return None
        try:
            path = _layout.locate(Path(CONFIG_PATH))
            cfg = App._write_config85(self, path, cfg)
            self._config_status85 = 'saved_pending'
        except Exception as exc:
            self.plans,self.profiles=previous_plans,previous_profiles
            self.dirty=True
            self._config_status85 = 'save_failed'
            if isinstance(exc, BlockingIOError):
                messagebox.showerror("未保存", f"{exc}。编辑仍保留，请先记录改动，再重新打开最新配置核对。")
                return None
            messagebox.showerror("未保存",f"配置未保存（{type(exc).__name__}），请检查文件权限、占用和磁盘空间。")
            return None
        try:
            from 战斗与巡逻.巡逻控制 import thresholds
            self.saved60=thresholds(getattr(self,"hold60",{}))
            import 界面组件.界面框架60 as ui60
            ui60.baseline(self)
            if hasattr(self,'draft_fields85'):self.draft_fields85.checkpoint()
            self.dirty = False
            if hasattr(self,'tree55'):self.tree55.modified.clear()
        except Exception as exc:
            log_exception("已保存，界面状态同步失败")
        if hasattr(self,'draft45'):
            import 界面组件.操作辅助 as ease45
            try:
                if ease45.scope(self)==self.draft45:ease45.track(self,True)
            except Exception:log_exception("更新草稿")
        template_keys = ("TAG_DX","TAG_DY","BODY_TAG_OFFSET","NAMETAG_PATH","BODY_PATH",
                         "FEATURE_LEFT_PATH","FEATURE_RIGHT_PATH","BODY_FACING","LADDER_TEMPLATE")
        applied = vars(self).get('_applied80') or {}
        changed = any(k in cfg and cfg[k] != applied.get(k,getattr(bot,k,None)) for k in template_keys)
        if getattr(self,"mode",None)=="bot":
            self._deferred80=True
            self._apply_error85=None
            if not quiet:
                self.log("设置已保存。本次运行保持原参数，停止后载入新设置。")
                toast(self.root,"设置已保存 · 停止后载入")
            return cfg
        import 配置与维护.运行状态 as runtime80
        if not runtime80.commit_saved(self, bot, cfg,
                refresh=changed or bool(getattr(self, "_deferred80", False))):
            return None
        if not quiet:
            self.log("💾 设定已保存")
            toast(self.root,"✓  设置已保存")
        return cfg

    def _can_close_records(self):
        import 数据与分析.历史记录 as astra_history
        astra_history.flush(self,APP_DIR)
        import 配置与维护.数据补写 as pending_csv
        if (pending_csv.retry(APP_DIR,self.log) or getattr(self,"_exp_batch",None)) and not messagebox.askyesno(
                "暂存未完成","磁盘仍不可写，部分记录仅在内存。退出会丢失，仍然退出吗？",default="no",parent=self.root):
            return False
        return True

    def on_close(self, *, records_checked=False):
        if getattr(self,"_closing",False):return
        if getattr(self,"_cd_job",None) is not None or getattr(self,"_checking85",None):self._cancel_countdown()
        if getattr(self,"dirty",False):
            if isinstance(self.root,tk.Tk) and self.root.winfo_viewable():
                from 配置与维护.方案管理 import prompt
                choice=prompt(self.root,"未保存的设置","退出前保存当前设置？放弃更改将丢失本次编辑。","保存并退出",discard=True)
            else:
                choice=messagebox.askyesnocancel("未保存的设置","退出前保存当前设置？选择否会放弃未保存的更改。",parent=self.root)
            if choice is None or (choice and self.save_config(quiet=True) is None):return
        if not records_checked and not self._can_close_records():
            return
        from 配置与维护.运行状态 import close_step85
        from 连接与构建.远程连接 import disconnect
        self._closing = True
        self._checking85 = None
        self._source_epoch = getattr(self,'_source_epoch',0)+1
        bot.STOP_EVENT.set()
        self.resources.stop.set()
        self.recorder.on=False
        wake = vars(self).get('_preview_event')
        if wake is not None:
            wake.set()
        if getattr(self,'mode',None)!='bot':
            close_step85(self,'取消连接',disconnect)
        close_step85(self,'注销热键',self._stop_hotkeys)
        if getattr(self,'_pump_job85',None) is not None:
            close_step85(self,'取消泵',lambda:self.root.after_cancel(self._pump_job85))
            self._pump_job85 = None
        def save_window():
            if self.root.state()=='normal':
                self.prefs['position85']=[self.root.winfo_x(),self.root.winfo_y()]
                self.save_ui('size55',[self.root.winfo_width(),self.root.winfo_height()])
        close_step85(self,'窗口偏好',save_window)
        close_step85(self,'透明度',self._flush_opacity)
        close_step85(self,'释放证据',lambda:self.home_observer.evidence.buf.clear())
        self._close_started85=time.monotonic()
        self._finish_close85()

    def _finish_close85(self):
        from 配置与维护.运行状态 import pending_workers
        if vars(self).get('_destroying85') or vars(self).get('_close_poll85'):
            return
        threads = [vars(self).get(k) for k in (
            'engine', '_hk_owner85', '_mob_worker62', '_render_th',
            '_aux_thread85', '_exp_thread85', '_check_thread85')]
        threads.extend((getattr(self.recorder, '_th', None),
                        getattr(vars(self).get('resources'), 'worker85', None)))
        threads.extend(vars(self).get('_shots85', ()))
        pending = [th.name for th in threads if th and th.is_alive()]
        # 先观察引擎退出，再检查它交还的子线程，避免读到交接前的空列表。
        pending.extend(pending_workers(self))
        from 配置与维护.运行状态 import outstanding85
        if not pending and vars(self).get('_closing'):
            # Leave the control connection available until the engine releases inputs.
            from 连接与构建.远程连接 import disconnect
            disconnect()
        pending.extend(t.name for t in outstanding85() if t not in threads)
        self._exit_pending85 = tuple(pending)
        if pending and hasattr(vars(self).get('log_q'),'seal'):
            self._dispatch85()
        if pending:
            if time.monotonic()-self._close_started85>4:
                self._close_started85=time.monotonic()
                self.root.title("正在安全退出 · 等待 "+"、".join(pending))
                self.log("仍在等待线程退出 · "+"、".join(pending))
            if vars(self).get('_closing'):
                def poll():
                    self._close_poll85 = False
                    self._finish_close85()
                self._close_poll85 = True
                self.root.after(100, poll)
            else:
                self.root.after(100,self._finish_close85)
            return
        if not vars(self).get('_finalized85'):
            self._finalized85 = True
            from 配置与维护.运行状态 import close_step85
            close_step85(self,'资源收尾',self._finish_resources85)
        if hasattr(vars(self).get('log_q'), 'seal') and not self._finish_logs85():
            self._close_poll85 = True
            def poll_logs():
                self._close_poll85 = False
                self._finish_close85()
            self.root.after(40,poll_logs)
            return
        self._exit_confirmed85 = not vars(self).get('_close_errors85') and vars(self).get('_logs_complete85',True)
        self._destroying85 = True
        self.root.destroy()

    def _finish_resources85(self):
        import 数据与分析.效率对比 as efficiency64
        from 配置与维护.运行状态 import close_step85, duration85
        close_step85(self,'统计收尾',lambda:efficiency64.finish(self))
        if self.session_start:
            self.total_sec += duration85(self)
            self._session_mono85 = self.session_start = None
            close_step85(self,'累计时长',self._save_elapsed85)
        if getattr(self, "tray", None) is not None:
            close_step85(self,'关闭托盘',self.tray.close)
        self.mode="idle"

    def show_from_tray(self):
        try:
            self.root.deiconify()
            self.root.state("normal")
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        except Exception:
            pass


def bind_ui85(root):
    # Tk variables in unreachable reference cycles can be finalized by any
    # allocating thread. Transfer ownership without invoking Tcl from that thread.
    import queue,threading,tkinter
    from 连接与构建 import 远程连接 as link
    owner=threading.get_ident()
    pending=queue.SimpleQueue()
    original=tkinter.Variable.__del__
    interp=root.tk
    def dispose(var):
        if threading.get_ident()!=owner and getattr(var,'_tk',None) is interp:
            pending.put(var)
        else:
            original(var)
    def drain():
        while not pending.empty():
            try:original(pending.get_nowait())
            except tkinter.TclError:pass
    def pulse():
        nonlocal timer
        link._ui_tick85=time.monotonic()
        drain()
        timer=root.after(100,pulse)
    def close():
        nonlocal pulse
        pulse=None  # release the scheduled closure on its owning thread
        if tkinter.Variable.__del__ is dispose:
            tkinter.Variable.__del__=original
        try:root.after_cancel(timer)
        except tkinter.TclError:pass
        drain()
        link._ui_tick85=None
    timer=None
    tkinter.Variable.__del__=dispose
    pulse()
    return close


def _ui_watchdog():
    import faulthandler  # noqa: F401
    dumped_for = None
    while True:
        time.sleep(1.0)
        lag = time.time() - _HEARTBEAT[0]
        if lag < 3.0:
            dumped_for = None
            continue
        if dumped_for == _HEARTBEAT[0]:
            continue
        dumped_for = _HEARTBEAT[0]
        try:
            names = {t.ident: t.name for t in threading.enumerate()}
            out = [f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')} 介面卡住 {lag:.1f} 秒（最后在：{_HEARTBEAT[1]}）====\n"]
            for tid, fr in sys._current_frames().items():
                out.append(f"--- 执行绪 {names.get(tid, tid)} ---\n")
                out.extend(traceback.format_stack(fr)[-8:])
            with open(_layout.locate(ERROR_LOG), "a", encoding="utf-8") as f:
                f.writelines(out)
            print("".join(out), flush=True)
        except Exception:
            pass


def main():
    if "--offline-smoke" in sys.argv[1:]:
        from 离线验证.界面交互检查 import run
        return run(App)
    try:
        from 配置与维护.运行会话 import startup_x71
        from pathlib import Path
        startup_x71(_layout.locate(Path(__file__).resolve().parents[1]/'运行分析'))
    except Exception:
        pass
    crash_file = None
    enabled_here = False
    try:
        import faulthandler
        from pathlib import Path
        if not faulthandler.is_enabled():
            crash_dir = _layout.locate(Path(__file__).resolve().parent.parent / "日志")
            crash_dir.mkdir(exist_ok=True)
            crash_file = (crash_dir / "原生崩溃.log").open("ab")
            faulthandler.enable(file=crash_file, all_threads=True)
            enabled_here = True
    except (OSError, RuntimeError):
        pass
    try:
        return _run_desktop()
    finally:
        if enabled_here:
            faulthandler.disable()
        if crash_file is not None:
            crash_file.close()


def _run_desktop():
    threading.Thread(target=_ui_watchdog, daemon=True, name="看门狗").start()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)    # 高 DPI 萤幕字不模糊
        except Exception:
            pass
    root = tk.Tk()
    if getattr(bot, "_CONFIG_ERROR", None):
        # 必须在 App、默认资源释放、地图迁移、预览和热键之前终止启动。
        root.withdraw()
        try:
            path = _layout.locate(Path(CONFIG_PATH))
            damaged = astra_store.current(path)
            if messagebox.askyesno("配置异常", "当前配置不可用，未启动。要选择本地备份恢复并退出吗？原文件会另存。"):
                recent=astra_store.recovery_candidate(path)
                chosen=recent if recent and messagebox.askyesno("可用备份",f"使用最近通过结构检查的 {recent.name}？选择否可手动挑选。") else filedialog.askopenfilename(parent=root, title="选择配置备份",
                    initialdir=str(path.with_name("配置备份")), filetypes=[("配置备份", "*.json")])
                if chosen:
                    data = astra_store.read(Path(chosen))
                    if any(not isinstance(item, dict) for field in ("PLANS", "PROFILES") for item in data.get(field, {}).values()):
                        raise ValueError("角色或方案条目格式错误")
                    if not data or not any(k in data for k in ("CFG_VER","MAP_JSON","PLANS","PROFILES")):
                        raise ValueError("不是有效的项目配置备份")
                    if messagebox.askyesno("确认恢复", "使用所选备份替换当前配置并退出？"):
                        astra_store.save(path, data, expected=damaged)
                        messagebox.showinfo("恢复成功", "请重新打开程序。")
        except Exception as exc:
            messagebox.showerror("恢复失败", str(exc))
        finally:
            root.destroy()
        return
    # 12/02：不小心开了两个视觉系，两个同时操作同一个角色（互相把对方的按键当成『手动操作』而暂停、
    # 一个要去捡东西一个要回定点，跳梯成功率掉到 4/55）。已经开着一个就先问。
    if sys.platform == "win32":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.CreateMutexW.restype = ctypes.c_void_p
            root._single = k32.CreateMutexW(None, False, "Local\\VisualBot_视觉系_单一执行")
            if k32.GetLastError() == 183:                     # ERROR_ALREADY_EXISTS
                root.withdraw()
                if not messagebox.askyesno(
                        "视觉系已经开着",
                        "已经有一个视觉系在执行了。\n\n两个视觉系操作同一个角色会互相干扰"
                        "（乱跳、跳梯一直失败、一直『暂停结束』）。\n\n"
                        "只有本机双开、两个视觉系各自绑定不同的游戏视窗时才需要再开一个。\n\n还是要再开一个吗？",
                        default="no", icon="warning"):
                    root.destroy()
                    return
                root.deiconify()
        except Exception:
            pass
    try:
        app=App(root)
    except Exception:
        log_exception("启动")
        messagebox.showerror("启动失败", f"详情见 {ERROR_LOG}")
        raise
    mobile = None
    try:
        from mobile85.lifecycle import attach
        mobile = attach(app, "--mobile-readonly" in sys.argv[1:])
    except Exception:
        log_exception("手机只读启动")
    unbind85=bind_ui85(root)
    try:
        root.mainloop()
    finally:
        unbind85()
        if mobile is not None and not mobile.close():
            print("移动服务退出异常")


if __name__ == "__main__":
    main()
