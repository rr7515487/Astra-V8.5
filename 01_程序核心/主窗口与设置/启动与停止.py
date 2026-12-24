# -*- coding: utf-8 -*-
"""执行：预览 / 挂机 / 暂停 / 热键 / 迷你状态列 / 远端（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
import 界面组件.预览性能 as perf62
import 界面组件.操作辅助 as ease45
from 界面组件.界面公共组件 import *  # noqa: F401,F403
from 界面组件.迷你界面 import MiniBar
from 界面组件.迷你侧栏 import MiniSide


from 配置与维护 import 运行状态 as _life


def _current85(ui, epoch):
    return not vars(ui).get('_closing') and epoch==getattr(ui,'_source_epoch',0)


def _disconnect85():
    from 连接与构建.远程连接 import disconnect
    disconnect()


class RunMixin:

    def _window_picker(self, parent, refresh_text="刷新"):
        picker = ttk.Combobox(parent, state="readonly", postcommand=self.refresh_windows)
        picker.pack(side=tk.LEFT, fill=tk.X, expand=True)
        picker.bind("<<ComboboxSelected>>", self._win_selected)
        ttk.Button(parent, text=refresh_text, command=self.refresh_windows).pack(side=tk.LEFT, padx=(6, 0))
        return picker

    def refresh_windows(self):
        if vars(self).get("_closing"):return
        if not self._connection_valid():return
        if bot.REMOTE_HOST:
            epoch = getattr(self, "_source_epoch", 0)
            if getattr(self, "_win_busy_epoch", None) == epoch:
                return
            self._win_busy_epoch = epoch
            link = bot.remote_link(self.log)

            def work():
                try:
                    wins = link.windows() if link is not None else []
                except Exception as e:
                    if _current85(self,epoch):
                        self.log(f"⚠ 读不到游戏机的视窗清单：{e}")
                    wins = []
                if _current85(self,epoch):
                    self.ui_q.put(lambda: finish(wins))

            def finish(wins):
                if self._win_busy_epoch == epoch:
                    self._win_busy_epoch = None
                if _current85(self,epoch):
                    self._fill_windows(wins)

            _life.launch85(threading.Thread(target=work,name='Astra窗口枚举',daemon=True))
            return
        self._fill_windows(list_windows())

    def _fill_windows(self, wins):
        import 视觉识别.小地图识别 as _sm
        self._wins = [(h, t) for h, t in wins if "MapleBot" not in t]
        # 双开：标题一样的视窗加上编号和位置，才分得出哪个是哪个
        cnt = {}
        for _, t in self._wins:
            cnt[t] = cnt.get(t, 0) + 1
        seen, labels = {}, []
        for h, t in self._wins:
            if cnt[t] > 1:
                seen[t] = seen.get(t, 0) + 1
                pos = ""
                try:
                    r = _sm.get_window_client_rect(hwnd=h)
                    if r:
                        pos = f"　位置 {r['left']},{r['top']}"
                except Exception:
                    pass
                labels.append(f"〔第{seen[t]}个{pos}〕 {t}")
            else:
                labels.append(t)
        kw = self.vars["WINDOW_KEYWORD"][0].get()
        pin = None if bot.REMOTE_HOST else getattr(_sm, "PINNED_HWND", None)
        idx = next((i for i, (h, _) in enumerate(self._wins) if pin and h == pin), None)
        if idx is None:
            idx = next((i for i, (_, t) in enumerate(self._wins) if kw and kw in t), None)
        for picker in (self.cmb_win, self.q_win):
            picker["values"] = labels
            if idx is not None:
                picker.current(idx)
            else:
                picker.set("")

    def _invalidate_source85(self):
        """Invalidate even when two windows have the same title and map."""
        self.mode="idle"
        with self.latest_lock:
            self._source_epoch=getattr(self,"_source_epoch",0)+1
            self.latest=None
            self.last_arrival=0
            self.atlas_sample85=(0,None)
            self._ring=[]
        _disconnect85()
        return self._source_epoch

    def _win_selected(self, event):
        if self.mode=="bot":
            self._fill_windows(self._wins)
            self.log("运行中未更换游戏窗口，请先停止。")
            return
        i = event.widget.current()
        if 0 <= i < len(self._wins):
            self.cmb_win.current(i)
            self.q_win.current(i)
            hwnd, title = self._wins[i]
            self._invalidate_source85()
            self.vars["WINDOW_KEYWORD"][0].set(title)
            self._title=title
            dup = sum(1 for _, t in self._wins if t == title) > 1
            if not bot.REMOTE_HOST:
                import 视觉识别.小地图识别 as _sm
                _sm.PINNED_HWND = hwnd
                self._evidence_pin=(hwnd,object()) if hwnd else None
                self.home_observer.evidence.buf.clear()
                if dup:
                    try:                                   # 双开：把选中的视窗叫到前面，让你确认是不是要的那个角色
                        import ctypes
                        u = ctypes.windll.user32
                        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
                        u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
                        if u.IsIconic(ctypes.c_void_p(hwnd)):
                            u.ShowWindow(hwnd, 9)
                        u.SetForegroundWindow(hwnd)
                        self.root.after(1200, lambda: (self.root.lift(), self.root.focus_force()))
                    except Exception:
                        pass
            self.log(f"🎮 绑定视窗：{title}" + ("（双开：已锁定选中的这一个，并把它叫到前面给你确认）" if dup else "")
                     + "（记得按保存）")
            try:
                self.start_preview()
            except Exception:
                pass

    def _home_from_combo(self):
        i = self.cmb_home.current()
        if self.md and i >= 0:
            self.vars["HOME_PLATFORM"][0].set(self.md.platforms[i].id)
            if hasattr(self, "q_home"):
                self.q_home.current(i)

    # ---- 远端游戏机 ----
    def _connection_valid(self):
        if self.vars["RUN_MODE"][0].get() == "双机":
            from 连接与构建.远程连接 import validate_lan
            try:
                validate_lan(*(self.vars[k][0].get() for k in ("REMOTE_HOST","REMOTE_PORT","REMOTE_TOKEN")))
            except (ValueError,tk.TclError) as e:
                self.log(f"双机设置无效：{e}，请在基础设置检查 IP、端口和连线码")
                return False
        return True

    def test_remote(self):
        if vars(self).get("_closing"):return False
        if self.mode == "bot":
            messagebox.showinfo("运行方式", "挂机中不能切换，停止后再切。")
            return False
        if not self._connection_valid():
            return False
        cfg = self.save_config(quiet=True)
        if cfg is None:
            return False

        epoch=self._invalidate_source85()
        if not bot.REMOTE_HOST:
            from 连接与构建.远程连接 import disconnect
            disconnect()
            self.lbl_remote.config(text="已切回本机模式（游戏在这台电脑）")
            self.start_preview(_source_epoch=epoch)
            self.refresh_windows()
            return True
        self.lbl_remote.config(text="连线中…")
        self._fill_windows([])
        link = bot.remote_link(self.log)
        title, method = bot.WINDOW_KEYWORD, bot.CAPTURE_METHOD
        self.refresh_windows()

        def work():
            msg = ""
            try:
                if not _current85(self,epoch):return
                t0 = time.monotonic()
                from 连接与构建.远程连接 import RemoteGrabber
                g = RemoteGrabber(link, title, method)
                img = g.grab()
                if not _current85(self,epoch):return
                ms = (time.monotonic() - t0) * 1000
                me, game = link.elevation(title)
                if img is None:
                    msg = f"✅ 已连上 {link.info.get('host', '')}，但截不到游戏画面：确认游戏有开、标题关键字正确"
                else:
                    msg = (f"✅ 已连上 {link.info.get('host', '')}　画面 {img.shape[1]}×{img.shape[0]}　"
                           f"一张约 {ms:.0f} 毫秒")
                if game and not me:
                    msg += "\n⚠ 游戏是系统管理员权限，代理不是：请用系统管理员执行代理"
            except Exception as e:
                msg = f"⚠ 连线失败：{e}\n确认：台式机有开代理、IP/连线码正确、Windows 防火墙允许代理（私人网路）"
            if _current85(self,epoch):
                self.ui_q.put(lambda: finish(msg))

        def finish(msg):
            if not _current85(self,epoch):
                return
            self.log(msg.replace("\n", "　"))
            self.lbl_remote.config(text=msg)
            self.start_preview(_source_epoch=epoch)

        _life.launch85(threading.Thread(target=work,name='Astra连接探测',daemon=True))
        return True

    # =============================================================
    # 背景执行绪：预览 / 挂机
    # =============================================================
    def _on_frame(self, frame, state):
        epoch=getattr(state,"source_epoch85",None)
        if epoch is not None and epoch!=getattr(self,"_source_epoch",0):return
        arrival=time.monotonic()
        tag=None
        observer=getattr(self,"home_observer",None)
        evidence=getattr(observer,"evidence",None)
        if evidence and evidence.buf.source is not None and getattr(self,"_evidence_pin",None):
            from 数据与分析.站位证据 import tag_frame
            tag=tag_frame(self,frame)
        with self.latest_lock:
            if epoch is not None and epoch!=getattr(self,"_source_epoch",0):return
            if frame is not None:
                self.last_arrival=arrival
                self._observed_arrival = (getattr(self,"engine",None),self.last_arrival)
            self._evidence_frame=tag
            self._position_epoch85 = getattr(self,"_source_epoch",0) if epoch is None else epoch
            self.latest = (frame, state)
            self.atlas_sample85 = (getattr(state,"position_time85",arrival),state) if frame is not None else (0,None)
            if hasattr(self,"_preview_event") and (getattr(self,"_view_opt",None) or {}).get("visible",True):
                self._preview_event.set()
            # 测试阶段：留最近 3 秒的画面（每 0.25 秒一张），出事时可以存『之前发生了什么』
            now = time.time()
            ring = getattr(self, "_ring", None)
            if ring is None:
                ring = self._ring = []
            if frame is not None and (not ring or now - ring[-1][0] >= 0.25):
                ring.append((now, frame))
                while ring and now - ring[0][0] > 3.2:
                    ring.pop(0)

    def start_preview(self, _tries=0, _source_epoch=None):
        if vars(self).get('_active_run80') is not None:
            return
        if vars(self).get('_wait_token85') is not None:
            return
        if getattr(self,"_closing",False):return
        if not self._connection_valid():
            return
        current_epoch = getattr(self, "_source_epoch", 0)
        if _source_epoch is None:
            _source_epoch = current_epoch
        if _source_epoch != current_epoch or self.mode == "bot":
            return
        if self.engine and self.engine.is_alive():
            # 上一个预览还在收尾（例如远端截图正在等网路）：等一下再开，不要卡住介面也不要就此不开
            if self.mode != "preview" and _tries < 120:
                self.root.after(250, lambda: self.start_preview(_tries + 1, _source_epoch))
            return
        bot.STOP_EVENT.clear()
        self.mode = "preview"

        def run():
            per = None
            while (self.mode == "preview" and not bot.STOP_EVENT.is_set()
                   and _source_epoch == getattr(self, "_source_epoch", 0)):
                try:
                    started62 = time.monotonic()
                    if per is None or per.md is not self.md:
                        if self.md is None:
                            bot.STOP_EVENT.wait(0.5)
                            continue
                        if per is not None:
                            per.stop_async()
                        per = bot.Perception(self.md, bot.WINDOW_KEYWORD)
                        per.source_epoch85=_source_epoch
                        self._preview_per = per
                    per.grabber.title = self._title or bot.WINDOW_KEYWORD
                    per.grabber.method = self._method
                    st = per.read()
                    if self._dry and time.time() - self._last_dry > 1.0 and st.ok:
                        self._last_dry = time.time()
                        hp = self._home_pid
                        self.log(f"[测试] {st} → 回 P{hp}：{bot.plan_step(self.md, st, hp)}")
                except Exception:
                    log_exception("预览")
                    if bot.STOP_EVENT.wait(1):
                        break
                opt = getattr(self, "_view_opt", None) or {}
                # 主视窗看不到（最小化／迷你状态栏）就慢慢抓；看得到就照『预览流畅度』
                period = 1 / perf62.cadence(opt, opt.get("eco62", True))
                bot.STOP_EVENT.wait(max(.002, period - (time.monotonic() - started62)))
            if per is not None:
                per.stop_async()
        self.engine = threading.Thread(target=run, daemon=True)
        self._engine_kind = "preview"
        self.engine.start()

    def _stop_engine(self):
        if self.mode!="bot":
            self.mode = "idle"
        bot.STOP_EVENT.set()
        if self.engine and self.engine.is_alive():
            return False
        self.mode="idle"
        return True

    def _wait_engine85(self):
        """沿用倒计时取消入口。只有同一请求、同一线程已退出才重新检查启动条件。"""
        if vars(self).get('_wait_token85') is not None:
            return
        token = self._wait_token85 = object()
        worker = self.engine
        epoch = getattr(self, '_source_epoch', 0)
        deadline = time.monotonic() + (.8 if self._engine_kind == 'preview' else 3)
        for button in (self.btn_start, getattr(self, 'q_start', None)):
            if button is not None:
                button.config(text="取消 · 等待线程退出", command=self._cancel_countdown, state=tk.NORMAL)
        self.btn_stop.configure(state=tk.NORMAL)

        def poll():
            if vars(self).get('_wait_token85') is not token:
                return
            self._cd_job = None
            if getattr(self, '_closing', False):
                self._wait_token85 = None
                return
            pending = vars(self).get('_stop_requested85')
            stale = (worker is not self.engine or epoch != getattr(self, '_source_epoch', 0))
            cancelled = stale or (pending and pending.is_set())
            alive = worker.is_alive()
            expired = time.monotonic() >= deadline
            if not cancelled and alive and not expired:
                self._cd_job = self.root.after(20, poll)
                return
            self._wait_token85 = None
            self._restore_start_buttons()
            if cancelled or expired:
                self.log("启动已取消 · 请求失效" if cancelled else "启动已取消 · 等待线程退出超时")
                if worker is self.engine and self.mode != "bot":
                    self.start_preview()
                return
            # 重走原检查，不能直接启动线程或清除停止信号。
            self._launch_bot()
            if self.mode == 'idle' and not vars(self).get('_wait_token85'):
                self.start_preview()

        self._cd_job = self.root.after(20, poll)

    def _sync_start_controls(self):
        if getattr(self,"_cd_job",None) is not None or getattr(self,"_checking85",None):return
        running=self.mode=="bot"
        if not running and hasattr(self,"btn_stop"):self.btn_stop.configure(state=tk.DISABLED)
        dry=self.v_dry.get()
        title="挂机中" if running else "▶ 开始预览（不按键）" if dry else "▶ 开始挂机"
        if vars(self).get('_retiring85'):
            title = "等待线程退出…"
            running = True
        state=tk.DISABLED if running else tk.NORMAL
        changed=False
        for name in ("btn_start","q_start"):
            b=getattr(self,name,None)
            if b is not None and (b.cget("text")!=title or str(b.cget("state"))!=state):
                b.configure(text=title,state=state)
                changed=True
        if changed:
            self.root.after_idle(self._fit_toolbar)

    def _test_mode_changed(self, *_):
        self._dry = bool(self.v_dry.get())
        if self._dry:
            if getattr(self, "_cd_job", None) is not None or getattr(self,"_checking85",None):
                self._cancel_countdown()
            if self.mode == "bot":
                bot.STOP_EVENT.set()
                self.log("已请求停止真实输入；请等待运行结束，测试模式只进行预览。")
        self._sync_start_controls()

    def start_bot(self):
        check = vars(self).get('_check_thread85')
        if check is not None and check.is_alive():
            self.log("等待上次启动检查退出")
            return
        if vars(self).get('_active_run80') is not None:
            return
        if getattr(self,"_closing",False) or getattr(self,"_checking85",None) or getattr(self,"_cd_job",None) is not None:return
        if getattr(getattr(self,"comparison64",None),"mode",None)=="手动":
            self.log("手动采样中，请先在效率对比结束采样")
            return
        if self.v_dry.get():
            self._dry = True
            self.start_preview()
            self.log("测试模式：仅预览，不启动本机或远端按键。")
            return
        if self.md is None:
            messagebox.showerror("地图", "请先选择或下载地图资料")
            return
        gv = lambda k, d="": (self.vars[k][0].get() if k in self.vars else d)
        guard=getattr(self,"_mapcheck60",None)
        if guard and guard.active(str(self.md.id),time.monotonic()):
            if not messagebox.askyesno("地图不匹配",f"画面连续识别为 {guard.warning}，配置为 {guard.label}。\n请核对巡逻路线与怪物模板。仍要使用当前配置吗？",default="no",parent=self.root):
                return False
        if not ease45.preflight(self,True):return False
        yolo_player = (bool(gv("PLAYER_BY_YOLO", False))
                       and bool(str(gv("YOLO_MODEL")).strip()))
        if self.player_det is None and not yolo_player:      # 用 YOLO 认角色时名牌只是备用，可以不设
            messagebox.showerror("模板", "缺少名牌模板：请到『人物定位』框选名牌，或改用 YOLO 模型认角色")
            return
        if not os.path.exists(bot.pick_file(gv("LADDER_TEMPLATE"), "通用梯子.png", "ladder.png")):
            messagebox.showerror("模板", "缺少梯子模板，请到『人物定位』分页设定")
            return
        if not self._connection_valid():
            return False
        import 配置与维护.启动体检 as astra_checks
        try:
            problem = astra_checks.startup_platform_problem(self.md,gv("MODE"),gv("PLAT_STYLE"),
                gv("HOME_PLATFORM",None),gv("GR_HOME_PLATFORM",None),gv("PLAT_PLATFORM",None),
                self.full_patrol_routes.get(str(self.md.id),[]))
        except tk.TclError:
            problem = "平台参数不是有效数值，请在快速开始重新选择。"
        if problem:
            self.log("⚠ "+problem)
            messagebox.showerror("挂机站位",problem,parent=self.root)
            return
        if gv("LOOT_ENABLED",False) and gv("MODE")!="platform":
            from 配置与维护.设置审查 import invalid_loot85
            invalid=invalid_loot85(self.md,self.route)
            if invalid:
                messagebox.showerror("巡图拾取","请修正无效平台所在站点 · "+"、".join(invalid),parent=self.root)
                return
        cfg = self.save_config(quiet=True)
        if cfg is None:
            return
        with self.latest_lock:
            frame = self.latest[0] if self.latest else None
        issues = astra_checks.preflight(frame,time.monotonic()-getattr(self,"last_arrival",0),
            bot.YOLO_MODEL,self.md,bot.USE_HP_CHECK,(bot.HP_BAR_X,bot.MP_BAR_X))
        self.log("启动体检 · "+("；".join(issues) if issues else "预览、地图与模型路径检查通过"))
        import 配置与维护.运行状态 as runtime80
        self._checked80=(getattr(self,"_source_epoch",0),self.md,runtime80.snapshot(cfg))
        token=self._checking85=object()
        if hasattr(self,"btn_stop"):self.btn_stop.configure(state=tk.NORMAL)
        self.btn_start.configure(text="取消检查",command=self._cancel_countdown)
        if hasattr(self,"q_start"):self.q_start.configure(text="取消检查",command=self._cancel_countdown)
        remote=bool(bot.REMOTE_HOST)
        keyword=bot.WINDOW_KEYWORD
        link=bot.remote_link(self.log) if remote else None
        self._checking_link85=link
        def check():
            try:
                if remote:
                    if self._checking85 is not token:return
                    result=link.elevation(keyword) if link and link.sock is not None else (None,None)
                else:
                    from 视觉识别.小地图识别 import Grabber
                    result=bot.elevation_status(Grabber(keyword,"auto").resolve())
            except Exception:
                result=None,None
            if self._checking85 is token and not vars(self).get("_closing"):
                self.ui_q.put(lambda:self._checked_start85(token,*result))
        self._check_thread85 = threading.Thread(target=check,name="Astra-start-check",daemon=True)
        _life.launch85(self._check_thread85)
        self.root.after(10000,lambda:self._check_timeout85(token))

    def _check_timeout85(self,token):
        if getattr(self,"_checking85",None) is token:
            self._cancel_countdown()
            self.log("权限检查超时，请检查连接再启动")

    def _checked_start85(self,token,me,game):
        if getattr(self,"_checking85",None) is not token or getattr(self,"_closing",False):return
        gv=lambda k,d="":self.vars[k][0].get() if k in self.vars else d
        epoch,md,saved=self._checked80
        if (md is not self.md or epoch!=getattr(self,"_source_epoch",0)
                or saved!=getattr(self,"_applied80",saved) or self.v_dry.get()):
            self._cancel_countdown()
            self.log("检查期间设置或来源变化，请重新开始")
            return
        if game and not me:
            if not messagebox.askyesno(
                    "权限不足", "游戏是用『系统管理员』执行的，本程式不是。\n"
                              "Windows 会挡掉送给游戏的按键，角色会完全不动。\n\n"
                              "请关掉本程式，对它按右键 →『以系统管理员身分执行』。\n\n仍要继续吗？"):
                self._cancel_countdown()
                return
        if self._checking85 is not token:return
        self._checking85=None
        self._restore_start_buttons()
        try:
            n = int(self.vars["START_COUNTDOWN"][0].get())
        except (KeyError, tk.TclError, ValueError):
            n = 3
        if gv("MODE")=="platform":
            self.log("启动计划 · "+bot.patrol_plan62(gv,getattr(self,"flower_point",None)))
            warning=bot.flower_warning62(self.md,gv,getattr(self,"flower_point",None))
            if warning:self.log("⚠ "+warning)
        if n > 0:
            self._countdown(n)
        else:
            self._launch_bot()

    def _countdown(self, n, first=True, token=None):
        """开始前倒数（这段时间可以切回游戏）；倒数中再按一次按钮就取消。"""
        if first:
            token=self._count_token85=object()
            if hasattr(self,"btn_stop"):self.btn_stop.configure(state=tk.NORMAL)
            self.log(f"⏳ {n} 秒后开始挂机…（可以切回游戏视窗；按『取消』就不开始）")
        if token is not getattr(self,"_count_token85",None) or getattr(self,"_closing",False):
            return
        if n <= 0:
            self._count_token85=None
            self._cd_job = None
            self._restore_start_buttons()
            self._launch_bot()
            return
        title=f"✕ 取消开始（{n} 秒）"
        self.btn_start.config(text=title, command=self._cancel_countdown, state=tk.NORMAL)
        if hasattr(self, "q_start"):
            self.q_start.config(text=title, command=self._cancel_countdown, state=tk.NORMAL)
        self.root.after_idle(self._fit_toolbar)
        self._cd_job = self.root.after(1000, lambda: self._countdown(n - 1, False, token))

    def _cancel_countdown(self):
        waiting = vars(self).get('_wait_token85') is not None
        self._wait_token85 = None
        link=vars(self).pop('_checking_link85',None)
        active=vars(self).get('_checking85')
        self._count_token85=self._checking85=None
        if active is not None and link is not None:
            from 连接与构建.远程连接 import disconnect
            disconnect(expected=link)
        job = getattr(self, "_cd_job", None)
        if job is not None:
            self.root.after_cancel(job)
        self._cd_job = None
        self._restore_start_buttons()
        self.log("✕ 已取消开始")
        if waiting and not getattr(self, "_closing", False):
            self.root.after_idle(lambda: None if getattr(self, "_closing", False) else self.start_preview())

    def _restore_start_buttons(self):
        self.btn_start.config(command=self.start_bot)
        if hasattr(self, "q_start"):
            self.q_start.config(command=self.start_bot)
        self._sync_start_controls()

    def _launch_bot(self):
        if vars(self).get('_wait_token85') is not None:
            return
        pending=vars(self).get("_stop_requested85")
        if vars(self).get("_closing",False) or (pending and pending.is_set()):return
        if vars(self).get("_active_run80") is not None:
            return
        if getattr(getattr(self,"comparison64",None),"mode",None)=="手动":
            self.log("手动采样中，请先在效率对比结束采样")
            return
        # 倒计时结束后重新从主线程读取开关。测试不创建输入对象。
        dry_run = self.v_dry.get()
        bench25=bool(getattr(self,"v_bench25",None) and self.v_bench25.get())
        if dry_run is True:
            self._dry = True
            self.start_preview()
            self.log("测试模式：已取消真实输入，仅预览。")
            return
        checked=vars(self).get("_checked80")
        if checked is not None:
            epoch,md,approved=checked
            if (epoch!=getattr(self,"_source_epoch",0) or md is not self.md
                    or approved!=getattr(self,"_applied80",approved)):
                self.log("倒计时期间已切换配置或画面来源，请重新启动检查")
                return
        if not self._connection_valid() or (self.vars["RUN_MODE"][0].get()=="双机") != bool(bot.REMOTE_HOST):
            self.log("双机配置未生效，已取消启动")
            self._bot_ended()
            return
        if bot.REMOTE_HOST:
            with self.latest_lock:
                fresh = self.latest is not None and len(self.latest)>0 and self.latest[0] is not None and time.monotonic()-getattr(self,"last_arrival",0)<=2
            if not fresh:
                self.log("双机画面未就绪或已超过 2 秒，请恢复游戏窗口，确认实时预览后重新开始")
                return
        if not self._stop_engine():
            self._wait_engine85()
            return
        if bench25:self.v_bench25.set(False)
        bot.STOP_EVENT.clear()
        self.mode = "bot"
        # Recheck the stop request after the preview has retired.
        if pending and pending.is_set():
            self.mode="idle"
            self.start_preview()
            return
        if not bench25 and not dry_run:
            import 数据与分析.效率对比 as efficiency64
            from 战斗与巡逻.控制入口 import mode_label85
            efficiency64.start(self,mode_label85(bot.MODE,bot.PATROL_STYLE))

        run_epoch=getattr(self,"_source_epoch",0)
        from 配置与维护 import 运行状态 as runtime80
        token = runtime80.begin_run(self)
        if token is None:
            return
        def run():
            try:
                self.bot_obj = bot.Bot(dry_run=dry_run)
                if getattr(self.bot_obj,"per",None) is not None:
                    self.bot_obj.per.source_epoch85=run_epoch
                self.bot_obj.record_transfer = self.recorder.record_transfer
                self.bot_obj.bench25=bench25
                from 配置与维护.状态快照 import sampling
                with sampling(self,bot,token):
                    self.bot_obj.run()
            except Exception as e:
                log_exception("挂机")
                self.log(f"⚠ 挂机发生错误：{e}（详情见 错误记录.log）")
            finally:
                self._finish_worker85(token)
        self.engine = threading.Thread(target=run, daemon=True)
        self._engine_kind = "bot"
        try:
            self.engine.start()
        except Exception:
            if not runtime80.release_run(self, token):
                raise
            self.mode="idle"
            self.engine=None
            self._bot_ended()
            raise
        self.session_start = time.time()
        self._session_mono85 = time.monotonic()
        self.exp_stats.reset()
        self.exp_reader.bar = None
        self._sync_start_controls()
        self.btn_pause.config(state=tk.NORMAL, text="⏸ 暂停")
        self.btn_stop.config(state=tk.NORMAL)
        self.btn_loot_now.config(state=tk.DISABLED if bot.MODE == "platform" else tk.NORMAL)
        self.show_home()
        if getattr(self,"prefs",{}).get("mini62",False) is True:
            self.show_mini()

    def _finish_worker85(self, token):
        from 配置与维护 import 运行状态 as runtime80
        if not runtime80.claim_run(self, token):
            return
        report = None
        worker = self.bot_obj
        try:
            if worker is not None:
                try:
                    self._last_keys = list(worker.kb.history)
                except Exception as exc:
                    self._last_keys = []
                    self.log(f"⚠ 会话收尾 · 读取历史 · {type(exc).__name__}")
                try:
                    report = worker.journal.data(True)
                except Exception as exc:
                    self.log(f"⚠ 会话收尾 · 生成摘要 · {type(exc).__name__}")
        finally:
            runtime80.hold_workers(self, token, worker)
            self.bot_obj = None
            self.ui_q.put(lambda: runtime80.finish(self, token, report, ease45.summary, ended=self._bot_ended))

    def _front_remote(self):
        import 连接与构建.远端焦点 as rf
        field=self.vars.get("ALERT_REMOTE_WINDOW")
        mode=field[0].get() if field else rf.UU
        if mode==rf.OFF:
            self.log("测谎前置已关闭")
            return
        try:
            self.log("远控窗口 · "+rf.bring(mode))
        except Exception as exc:
            self.log(f"远控切换失败，请手动接管 · {exc}")

    def _alert(self, kind):
        """测谎／出图：闪视觉系自己的视窗（双机时游戏不在这台，闪游戏视窗没用）。"""
        self.log(f"🔔 {kind}提醒：请看游戏画面")
        if sys.platform != "win32":
            return
        try:
            import ctypes

            class FLASHWINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                            ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
            wins = [self.root]
            m = getattr(self, "mini", None)
            if m is not None and m.alive():
                wins.append(m.win)
            for w in wins:
                try:
                    hwnd = int(w.wm_frame(), 16)
                except (tk.TclError, ValueError):
                    hwnd = w.winfo_id()
                fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)   # 闪到点它为止
                ctypes.windll.user32.FlashWindowEx(ctypes.byref(fi))
        except Exception:
            log_exception("闪视窗")
        import 连接与构建.远端焦点 as rf
        motion=getattr(getattr(self,"bot_obj",None),"motion",None)
        if rf.eligible(kind,bot.REMOTE_HOST,motion):
            if rf.first_alert(motion):
                # Only brings forward a unique existing view. Failure leaves
                # the in-app alert and manual takeover available.
                self._front_remote()

    # ---------------- 迷你状态列 ----------------
    def show_mini(self,classic=False):
        from 界面组件.迷你面板 import Panel
        m = getattr(self, "mini", None)
        try:
            dock = self.vars["MINI_DOCK"][0].get()
        except Exception:
            dock = "右侧"
        cls = (MiniBar if dock == "下方" else MiniSide) if classic else Panel
        if m is not None and m.alive() and not isinstance(m, cls):
            m.win.destroy()
            m = None
        if m is None or not m.alive():
            m = self.mini = cls(self)
        elif self.root.state() != "iconic":
            m.work_area = mini_work_area(self.root)
        m.win.deiconify()
        m.place()
        m.win.attributes("-topmost", getattr(m,"pin",True))
        m.win.lift()
        m.win.update_idletasks()
        if not m.win.winfo_viewable():
            self.log("⚠ 迷你面板未能显示，保留主窗口")
            self.root.deiconify()
            return

        self.root.iconify()

        def keep_visible():
            if getattr(self, "mini", None) is not m or not m.alive():
                return
            m.win.deiconify()
            m.win.lift()
            m.win.update_idletasks()
            if not m.win.winfo_viewable():
                self.root.deiconify()
                self.log("⚠ 迷你面板未能显示，已恢复主窗口")

        self.root.after_idle(keep_visible)

    def switch_mini_dock(self, dock):
        """迷你面板换位置：右侧（直式）/ 下方（横条）。"""
        self.vars["MINI_DOCK"][0].set(dock)
        self.save_config(quiet=True)
        self.show_mini(True)

    def open_page_from_mini(self, page):
        self.hide_mini()
        self.show_page(page)

    def hide_mini(self):
        m = getattr(self, "mini", None)
        if m is not None and m.alive():
            m.win.destroy()
        self.mini = None
        self.root.deiconify()
        self.root.lift()

    def _bot_ended(self):
        import 数据与分析.效率对比 as efficiency64
        if getattr(getattr(self,"comparison64",None),"mode",None)!="手动":
            efficiency64.finish(self)
        self.home_observer.data.ended=True
        import 数据与分析.历史记录 as astra_history
        astra_history.flush(self,APP_DIR)
        self._exp_previous = None
        if self.session_start:
            self.total_sec += _life.duration85(self)
            self._session_mono85 = None
            self.session_start = None
            self._save_elapsed85()
        self.btn_pause.config(state=tk.DISABLED)
        self.btn_stop.config(state=tk.DISABLED)
        self.btn_loot_now.config(state=tk.DISABLED)
        self.mode = "idle"
        if getattr(self,"_deferred80",False) is True:
            from pathlib import Path
            from 配置与维护.运行状态 import retry_saved
            retry_saved(self, bot, _layout.locate(Path(CONFIG_PATH)))
        self._sync_start_controls()
        if getattr(self, "mini", None) is not None:
            self.hide_mini()
        self.start_preview()

    def stop_bot(self):
        if getattr(self,"_cd_job",None) is not None or getattr(self,"_checking85",None):
            self._cancel_countdown()
        if self.mode != "bot":
            return
        bot.STOP_EVENT.set()
        self.log("■ 停止中…")

    def toggle_pause(self):
        b = self.bot_obj
        if not b:
            self.log("（目前没有在挂机，F11 无作用）")
            return
        b.motion.toggle_pause()
        self.btn_pause.config(text="▶ 继续" if b.motion.paused else "⏸ 暂停")
        self.log("⏸ 暂停" if b.motion.paused else "▶ 继续")

    def loot_now(self):
        if self.bot_obj and bot.MODE != "platform":
            self.bot_obj.next_loot = 0
            self.log("🧹 下一轮立即巡图")

    def use_current_x(self, from_hotkey=False):
        if from_hotkey:
            mode=self.vars["MODE"][0].get()
            full=mode=="platform" and self.vars["PLAT_STYLE"][0].get()=="full"
            if self.mode=="bot" and (mode!=bot.MODE or (mode=="platform" and full!=(bot.PATROL_STYLE=="full"))):
                self.log("当前运行与正在编辑的模式不同，未修改站位")
                return
            if full:
                st=self._cur_pos("全图巡逻",True)
                if st:
                    self.log(f"全图巡逻 · 当前 P{st.pid} x={st.x} · 要加站请在地图编辑中心使用当前位置")
                return
            if mode=="platform":
                return self._plat_use_here("plat",from_hotkey=True)
            if mode=="grab":
                return self._grab_use_here(from_hotkey=True)
        st=self._cur_pos("定点",from_hotkey)
        if st is None:return
        prev=self.v_home_x.get(),self.vars["HOME_PLATFORM"][0].get()
        self.v_home_x.set(str(st.x))
        self.vars["HOME_PLATFORM"][0].set(st.platform.id)
        if self.save_config(quiet=True) is None:
            self.v_home_x.set(prev[0])
            self.vars["HOME_PLATFORM"][0].set(prev[1])
            return
        self._reload_map()
        if self.bot_obj and bot.MODE=="fixed":
            self.bot_obj.home_plat = st.platform
            self.bot_obj.home_x = st.x
            bot.HOME_PLATFORM = st.platform.id
        self.log(f"📍 定点已设为 P{st.pid}（x={st.x}, y={st.platform.y}），已自动保存")
        try:                                   # 12/02：定点离会掉下去的边缘太近 → 提醒（墙那边不算）
            pl = st.platform
            m = getattr(self.bot_obj, "motion", None) if self.bot_obj else None
            near = []
            for sd, ex in (("left", pl.x_min), ("right", pl.x_max)):
                if m is not None and m.edge_is_wall(pl, sd):
                    continue
                if abs(st.x - ex) < int(bot.CAST_EDGE_SAFE or 0):
                    near.append(f"{'左' if sd == 'left' else '右'}边 {abs(st.x - ex)}px")
            if near:
                self.log(f"⚠ 这个定点离边缘太近（{'、'.join(near)}，『放技能离边缘』是 {bot.CAST_EDGE_SAFE}px），"
                         f"容易被撞下去；建议往平台中间挪")
        except Exception:
            pass

    # ---- 全域热键（在游戏视窗里也能按）----
    def _start_hotkeys(self):
        if sys.platform!="win32" or getattr(self,"_closing",False):return
        import ctypes
        import ctypes.wintypes as wt
        from 界面组件.交互规则 import KEYS, bindings, register
        try:
            requested=bindings({k:self.vars[k][0].get() for k,_,_ in KEYS},HOTKEY_CHOICES)
        except ValueError as exc:
            self.log(f"热键设置错误，使用默认绑定 · {exc}")
            requested=bindings({},HOTKEY_CHOICES)
        self._hk_requested85=requested
        if getattr(self,"_hk_owner85",None) and self._hk_owner85.is_alive():
            self._hk_change85.set()
            return
        change=self._hk_change85=threading.Event()
        pending=self._stop_requested85
        def dispatch(action, token):
            if not vars(self).get('_closing') and vars(self).get('_active_run80') is token:
                action()

        def stop_on_ui(token):
            try:dispatch(self.stop_bot, token)
            finally:pending.clear()
        stop=self._hk_stop85=threading.Event()
        actions={1:lambda:self.use_current_x(from_hotkey=True),2:self.toggle_pause,
                 3:self.stop_bot,4:self.toggle_record,5:self.toggle_grab}

        def loop():
            user=ctypes.windll.user32
            msg=wt.MSG()
            active={}
            change.set()
            try:
                while not stop.is_set():
                    if change.is_set():
                        change.clear()
                        desired=self._hk_requested85
                        if active!=desired:
                            active=register(user,desired,active,HOTKEY_CHOICES)
                            self._hk_live85=active
                            self.ui_q.put(self._update_hotkey_label)
                            if active!=desired:
                                self.log("热键未全部生效，请检查占用。当前绑定以状态栏为准")
                    while user.PeekMessageW(ctypes.byref(msg),None,0,0,1):
                        if msg.message==0x0312 and msg.wParam in active:
                            if (msg.lParam>>16)&0xffff!=HOTKEY_CHOICES[active[msg.wParam]]:
                                continue
                            target=actions[msg.wParam]
                            token=vars(self).get('_active_run80')
                            if msg.wParam==3:
                                pending.set()
                                if self.mode=="bot":bot.STOP_EVENT.set()
                                getattr(self,"control_q85",self.ui_q).put(lambda t=token: stop_on_ui(t))
                            else:self.ui_q.put(lambda f=target,t=token: dispatch(f,t))
                    # Sleep until the next input event, but never block a closing owner.
                    user.MsgWaitForMultipleObjects(0,None,False,80,0x04ff)
            finally:
                for hid in active:user.UnregisterHotKey(None,hid)
                self._hk_live85={}

        bot.INTERNAL_HOTKEYS=False
        self._hk_owner85=threading.Thread(target=loop,name="Astra-hotkeys",daemon=True)
        self._hk_owner85.start()

    def toggle_record(self):
        """录影开始 / 停止（停止就存档）。挂机中、预览中都能按。"""
        self.recorder.toggle()
        self._rec_label()

    def _recording_action(self):
        runner = self.bot_obj
        if runner is None or bot.MODE != "platform":
            return ""
        motion = runner.motion
        if motion.paused:
            return "平台巡逻 · 暂停"
        note=getattr(runner,"patrol_note",None)
        if (note and bot.PATROL_STYLE=="full" and bot.SMART_PATROL and not bot.DENSITY_ORDER
                and 0<=time.monotonic()-note[0]<=3):
            return "巡逻判断  "+note[1]+"  |  "+note[2]
        status = getattr(runner, "patrol_single_status", "") or "平台巡逻"
        down = runner.kb.down
        attack = getattr(runner, "_patrol_hold", None)
        keys = []
        if attack is not None and attack[0] in down:
            keys.append("攻击")
        if "left" in down:
            keys.append("左")
        if "right" in down:
            keys.append("右")
        result_at = getattr(motion, "mob_result_captured_at", None)
        age = f"  |  识别帧 {max(0, time.monotonic() - result_at) * 1000:.0f}ms 前" if result_at is not None else ""
        return f"{status}  |  按住：{'＋'.join(keys) or '无攻击／方向键'}{age}"

    def _rec_label(self):
        on = self.recorder.on
        state=getattr(self.recorder,"stage85","idle")
        pending=not on and state in ("recording","finalizing")
        txt = (f"停止并保存录屏   {int(self.recorder.elapsed()) // 60}:{int(self.recorder.elapsed()) % 60:02d}"
               if on else "录屏收尾中…" if pending else "录屏失败 · 重试" if state=="failed" else "开始录屏")
        try:
            self.btn_rec.config(text=txt,state="disabled" if pending else "normal")
        except Exception:
            pass
        mini = getattr(self, "mini", None)
        try:
            if mini is not None and hasattr(mini, "b_rec"):
                mini.b_rec.config(text="⏹" if on else "⏺")
        except Exception:
            pass
        if getattr(self,"_rec_job85",None) is not None:
            self.root.after_cancel(self._rec_job85)
        self._rec_job85=self.root.after(500,self._rec_label) if on or pending else None

    def apply_keys85(self):
        if self.save_config(quiet=True) is not None:
            self.restart_hotkeys()

    def restart_hotkeys(self):
        self._start_hotkeys()
        self._update_hotkey_label()

    def _update_hotkey_label(self):
        from 界面组件.交互规则 import KEYS
        active=getattr(self,"_hk_live85",{})
        text="　".join(f"{active.get(i,'未绑定')} {label}" for i,(_,_,label) in enumerate(KEYS,1))
        self.lbl_hotkeys.config(text="生效热键 · "+text)

    def _stop_hotkeys(self):
        stop=getattr(self,"_hk_stop85",None)
        if stop:stop.set()
