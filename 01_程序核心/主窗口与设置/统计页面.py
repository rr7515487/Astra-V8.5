# -*- coding: utf-8 -*-
"""统计：时间、经验、日志（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
from 界面组件.主题设计 import log_tag
import 界面组件.预览性能 as perf62
import 数据与分析.历史记录 as astra_history
from 界面组件.界面公共组件 import *  # noqa: F401,F403


import queue
import threading


from 配置与维护.诊断存储 import Storage, Segments, INDEX


def _storage85(owner):
    if '_storage85' not in vars(owner):
        folder = _layout.locate(os.path.join(APP_DIR, "日志"))
        vars(owner).setdefault('_storage85', Storage(folder))
    return owner._storage85


class LogWriter85:
    """One file owner. Tk is the sole producer of immutable batches."""
    def __init__(self, owner):
        self.owner = owner
        self.jobs = queue.Queue(maxsize=32)
        self.stopping = threading.Event()
        self.errors = self.done = self.sent = self.peak = 0
        self.last_error = ''
        self.thread = threading.Thread(target=self._run,name='Astra日志写入',daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()

    def submit(self, batch):
        self.jobs.put_nowait((perf62.clock(),tuple(batch)))
        self.sent += len(batch)
        self.peak = max(self.peak,self.jobs.qsize())

    def _error(self, exc):
        self.last_error = type(exc).__name__
        self.errors += 1

    def _write(self, batch):
        with perf62.span('日志打开'):
            fp = self.owner._log_fp()
        pending = []
        for line, ticket, hidden in batch:
            if '[操作 ' in line:
                try:
                    with perf62.span('明细写入',ticket):
                        self.owner._write_detail85(line)
                except Exception as exc:
                    self._error(exc)
                else:
                    if hidden:
                        continue
            if isinstance(fp, Segments):
                pending.append(line)
                continue
            try:
                with perf62.span('日志写入',ticket):
                    fp.write(line + "\n")
            except Exception as exc:
                self._error(exc)
        if pending:
            with perf62.span('日志批量写入',batch[0][1]):
                fp.write_lines(pending)
        with perf62.span('日志刷新'):
            fp.flush()

    def _sweep85(self,force=False):
        try:
            store = vars(self.owner).get('_storage85')
            if store and (force or time.monotonic()>=store.due):
                if force:
                    store.sweep(force=True)
                else:
                    store.sweep()
        except Exception as exc:
            self._error(exc)

    def _run(self):
        try:
            while not self.stopping.is_set() or not self.jobs.empty():
                try:
                    stamp,batch = self.jobs.get(timeout=.05)
                except queue.Empty:
                    self._sweep85()
                    continue
                try:
                    perf62.record('后台日志排队',(perf62.clock()-stamp)*1000)
                    self._write(batch)
                except Exception as exc:
                    self._error(exc)
                finally:
                    self.done += len(batch)
                    self.jobs.task_done()
                self._sweep85()
        finally:
            for key in ('_input_detail','_logfile'):
                stream = vars(self.owner).get(key)
                if stream is not None:
                    try:
                        stream.close()
                    except Exception as exc:
                        self._error(exc)
                    setattr(self.owner,key,None)
            self._sweep85(force=True)


class StatsMixin:

    # =============================================================
    # 画面更新
    # =============================================================
    def log(self, msg):
        self.last_log = str(msg)
        self.log_q.put(msg)

    def _diagnose85(self, stage, exc):
        # 只在主线程合并同类事件，不拷贝参数、路径或异常正文。
        key = (stage, type(exc).__name__)
        now = time.monotonic()
        history = vars(self).setdefault('_faults85', {})
        previous, count = history.get(key, (-float('inf'), 0))
        if now - previous < 10:
            history[key] = previous, count + 1
            return
        if len(history) >= 64 and key not in history:
            history.pop(next(iter(history)))
        history[key] = now, 0
        more = f"（另有 {count} 次同类异常）" if count else ""
        self.log(f"⚠ {stage} · {key[1]}{more}")

    def _pump85(self):
        """独立于统计刷新处理 Tk 回调，不在队列积压时持续占用主线程。"""
        due = getattr(self,'_due_o1',None)
        if isinstance(due,float):
            perf62.record('Tk唤醒迟到',(perf62.clock()-due)*1000)
        self._pump_job85 = None
        if getattr(self, '_closing', False):
            return
        try:
            self._controls85()
            deadline = time.monotonic() + .005
            for index in range(32):
                if getattr(self, '_closing', False) or (index and time.monotonic() >= deadline):
                    break
                try:
                    callback = self.ui_q.get_nowait()
                except queue.Empty:
                    break
                try:
                    with perf62.span('界面回调',perf62.ticket(self.ui_q),callback):
                        callback()
                except Exception as exc:
                    self._diagnose85("界面回调", exc)
        finally:
            if not getattr(self, '_closing', False):
                busy = not self.ui_q.empty() or not self.control_q85.empty()
                self._due_o1 = perf62.clock() + (.008 if busy else .030)
                self._pump_job85 = self.root.after(8 if busy else 30, self._pump85)

    def _controls85(self):
        control=getattr(self,"control_q85",None)
        if control is None:return
        deadline = time.monotonic() + .004
        for index in range(16):
            if index and time.monotonic() >= deadline:
                break
            try:callback=control.get_nowait()
            except queue.Empty:break
            try:
                with perf62.span('控制回调',perf62.ticket(control),callback):
                    callback()
            except Exception as exc:
                self._diagnose85("控制回调", exc)
            if getattr(self, '_closing', False):
                break
        a,b=self.queue_peak85
        self.queue_peak85=max(a,self.ui_q.qsize()),max(b,self.log_q.qsize())

    def _tick(self):
        if getattr(self,'_closing',False):return
        _t0 = time.monotonic()
        try:
            # 快取给背景执行绪用的值
            self._dry = self.v_dry.get()
            self._title = self.vars["WINDOW_KEYWORD"][0].get()
            self._method = self.vars["CAPTURE_METHOD"][0].get() or "auto"
            try:
                self._home_pid = self.vars["HOME_PLATFORM"][0].get()
            except tk.TclError:
                pass
            beat("介面工作")
            self.home_observer.observe(self,bot.STOP_EVENT.is_set())
            beat("物理/统计")
            self._update_phys_label()
            self._update_stats()
            beat("经验")
            self._update_exp()
            mobile = vars(self).get('_mobile85')
            if mobile is not None:
                mobile.tick(self)
            if getattr(self,"comparison64",None):
                import 数据与分析.效率对比 as efficiency64
                efficiency64.tick(self)
            beat("快速开始检查")
            self._quick_update()
            if getattr(self,"_cur_page",None) and getattr(self,"draft_fields85",None):
                self.draft_fields85.sync_runtime()
            if getattr(self, "mini", None) is not None and self.mini.alive():
                beat("迷你栏")
                self.mini.tick()
            beat("日志")
            with perf62.span('日志批次'):
                self._drain_log()
            beat("画面设定")
            self._draw()
            beat("待命")
        except Exception:
            log_exception("画面更新")
        _ms = (time.monotonic() - _t0) * 1000
        self._t_tick = max(_ms, getattr(self, "_t_tick", 0.0) * 0.9)   # 最近的最大值（慢慢衰减）
        perf62.metrics.add("状态刷新",_ms)
        if not getattr(self,"_closing",False):
            self.root.after(120, self._tick)

    @staticmethod
    def _hms(sec):
        sec = int(sec)
        return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"

    def _update_stats(self):
        from 配置与维护.状态快照 import present
        channel = vars(self).get('_status85')
        row = channel.read(self) if channel is not None and self.mode=="bot" else None
        self._dashboard_status85=(channel,row)
        from 配置与维护.运行状态 import duration85
        sess = duration85(self) if self.session_start else 0
        def update(widget,value):
            if widget.cget("text") != value:
                widget.config(text=value)
        update(self.s_session,self._hms(sess))
        update(self.s_total,self._hms(self.total_sec + sess))
        lbl = getattr(self,"lbl_drop_today",None)
        drops = self._drops_today() if lbl is not None or row is not None else ""
        if lbl is not None:
            update(lbl,f"今天捡了 {drops} 次（事件记录里的『掉落』）")
        color = C["link"]
        text = {"preview":"预览中","idle":"待机"}.get(self.mode,self.mode)
        counts,action,buff,route = "—","—","增益：—",""
        if self.mode=="bot":
            text,counts,action,buff,route,button = present(row,drops,time.monotonic())
            update(self.btn_pause,button)
            if row is not None:
                color = C["orange_t"] if row.paused else C["teal_t"]
            if getattr(self,"dirty",False) or getattr(self,"_deferred80",False):
                draft=self.vars["MODE"][0].get()
                label={"fixed":"定点","grab":"抢怪","platform":"平台巡逻"}.get(draft,draft)
                if draft=="platform" and self.vars["PLAT_STYLE"][0].get()=="full":label="全图巡逻"
                text+=f"  ·  编辑 {label}（"+("未保存" if self.dirty else "已保存，停止后载入")+"）"
        if self.route_info.get()!=route:
            self.route_info.set(route)
        update(self.s_counts,counts)
        update(self.s_next,action)
        if getattr(self,"s_buff",None) is not None:
            update(self.s_buff,buff)
        if self.s_state.cget("text")!=text or self.s_state.cget("fg")!=color:
            self.s_state.config(text=text,fg=color)

    def _drops_today(self):
        """事件记录.csv 里今天的『掉落』分成装备、卷轴两种，回传显示用的文字（10 秒读一次）。"""
        now = time.time()
        c = getattr(self, "_drops_cache", None)
        if c is not None and now - c[0] < 10:
            return c[1]
        eq = sc = 0
        today = time.strftime("%Y-%m-%d")
        path = _layout.locate(os.path.join(APP_DIR, getattr(bot, "RECORD_FILE", "事件记录.csv")))
        try:
            with open(_layout.locate(path), encoding="utf-8-sig") as f:
                for line in f:
                    parts = line.rstrip("\n").split(",", 4)
                    if len(parts) >= 5 and parts[0].startswith(today) and parts[3] == "掉落":
                        name = parts[4].split(" 信心")[0].strip()
                        if bot.is_scroll(name):
                            sc += 1
                        else:
                            eq += 1
        except OSError:
            pass
        txt = f"装备 {eq} 次　卷轴 {sc} 次"
        self._drops_cache = (now, txt)
        return txt

    # ---------------- 经验统计 ----------------
    def reset_exp(self):
        astra_history.flush(self,APP_DIR)
        self._exp_previous = None
        self.exp_stats.reset()
        self._dashboard_exp85=None
        if self.bot_obj:
            self.bot_obj.motion._progress = None
        self.exp_minute.set("— 经验/分")
        self.exp_reader.bar = None
        self.log("经验统计已重置")

    def _edit_identity(self,job_id=None):
        from 数据与分析.职业目录 import choose
        key="job:"+str(self.profile)
        old=self.prefs.get(key,"")
        value=choose(self.root,old,job_id)
        if value is not None and value!=old:
            self.save_ui(key,value)
            self._identity_status()

    def _identity_status(self):
        import 界面组件.状态显示 as astra_hud
        level,t=getattr(self,"_hud_level",(None,-100))
        lv=f"Lv.{level}" if level and time.monotonic()-t<5 else "等级待识别"
        role=astra_hud.job(self.profile,self.prefs.get("job:"+str(self.profile),""))
        status="暂停" if self.bot_obj and self.bot_obj.motion.paused else "记录中" if self.mode=="bot" else "预览"
        self.exp_identity.set(f"{lv} · {role}   · {status}")

    def _update_exp(self):
        now = time.time()
        if now < self._exp_next:
            return
        self._exp_next = now + 1.0
        self._identity_status()

        r = getattr(self, "_exp_result", None)          # 背景绘图执行绪每秒读一次
        runner = self.bot_obj if self.mode == "bot" else None
        motion = getattr(runner, "motion", None)
        fresh = r is not None and r is not getattr(self, "_exp_used", None)
        es = self.exp_stats
        if motion is not None:
            import 配置与维护.启动体检 as astra_checks
            stamp = time.monotonic()
            suspended = (motion.paused or getattr(motion, "_lie_hit", False)
                         or getattr(motion, "lie_active", False) or self._dry
                         or bot.STOP_EVENT.is_set())
            valid = (fresh and r.ok and r.exp is not None
                     and stamp-getattr(self,"last_arrival",0) <= 2)
            if suspended or (fresh and not valid):
                astra_checks.progress(motion, None, stamp, bot.EXP_STALL_SEC)
        if not fresh:
            return
        self._exp_used = r
        if self.mode == "bot" and not (motion and motion.paused):
            es.feed(r)
            if r.ok and r.exp is not None:
                astra_history.sample(self,es,bot,APP_DIR)
                if motion is not None and valid and not suspended and es.start is not None:
                    motion.combat_exp60=es.total()
                    reason = astra_checks.progress(motion, (es.total(), es.levelups), stamp, bot.EXP_STALL_SEC)
                    if reason:
                        bot.alert_beep(2)
                        bot.record_event("经验零增长", reason, map_id=str(runner.md.id))
        else:
            self._exp_previous = None
        cur = r if r.ok else es.cur
        if es.start is None:
            self._dashboard_exp85=None
            self.exp_minute.set("— 经验/分")
            self.s_exp_avg.config(text="—")
            self.s_exp_1m.config(text="—")
            self.s_exp_info.config(text="开始挂机后才计算")
            self.s_exp_note.config(text="")
        else:
            avg, m1, m5 = es.rate_hour(), es.rate_window(60), es.rate_window(300)
            total=es.total()
            self._dashboard_exp85=(vars(self).get('_status85'),es,total,avg)
            self.s_exp_avg.config(text=fmt_num(avg))
            self.s_exp_1m.config(text=fmt_num(m1))
            self.exp_minute.set(f"{m1/60:,.0f} 经验/分" if m1 is not None else "— 经验/分")
            mark = " *" if es.unconfirmed else ""
            self.s_exp_info.config(text=f"本次 +{fmt_num(total)}{mark}　近5分 {fmt_num(m5)}/h")
            gap = f"漏段 {es.gaps}" + (f"（未确认 {fmt_num(es.unconfirmed)}）" if es.unconfirmed else "")
            self.s_exp_note.config(text=f"{gap}　升级 {es.levelups}　死亡 {es.deaths}")
        self._draw_exp_curve()
        self._home_exp_pct = cur.pct if cur is not None and cur.ok else None
        pct = self._home_exp_pct
        self.s_exp_pct.config(text=f"升级进度 {pct:.2f}%" if pct is not None else "升级进度 —")
        self._draw_progress(self.exp_progress, pct)
        eta = es.eta_sec() if es.start is not None else None
        self.s_exp_eta.config(text=(f"距升级 {int(eta // 3600)}时{int(eta % 3600 // 60):02d}分"
                                    if eta is not None and eta < 3600 * 999 else "距升级 —"))
        # 每分钟写一笔到 经验记录.csv
        if es.start is not None and es.cur is not None and now - self._exp_log_t >= 60:
            self._exp_log_t = now
            self._write_exp_log(es)

    def _draw_exp_curve(self, cv=None, max_pts=180):
        """效率曲线（每 10 秒一点，近 1 分钟的每小时速度）：细金线＋点＋淡出面积＋虚线平均，漏段画斜线。"""
        if (cv is None or cv is getattr(self,"exp_canvas",None)) and (
                getattr(self,"_view_target","home")!="home" or not self.exp_canvas.winfo_viewable()):
            self._pending_charts85=True
            return
        cv = cv or self.exp_canvas
        import 数据与分析.经验图表 as exp_chart
        es = self.exp_stats
        w = max(60, int(cv.winfo_width() or 240))
        h = max(30, int(cv.winfo_height() or 36))
        bgc = cv.cget("bg")
        try:
            rgb = tuple(int(bgc[k:k + 2], 16) for k in (1, 3, 5))
        except Exception:
            rgb = (11, 16, 27)
        pts = list(getattr(es, "curve_pts", []))[-max_pts:]
        summary=getattr(self,'_dashboard_exp85',None)
        if cv is self.exp_canvas and summary and summary[1] is es and summary[0] is vars(self).get('_status85'):
            rate=summary[3]
        else:
            rate=es.rate_hour() if es.start else None
        state=(w,h,rgb,pts,rate)
        if getattr(cv,"_curve85",None)==state:return
        im = exp_chart.render(w, h, pts, rate, bg=rgb,
                              empty_text="收集中…（约 20 秒后出现曲线）")
        img = ImageTk.PhotoImage(im)
        cv._curve85=state
        cv._chart_img = img                                   # 留着参照，不然图会被回收
        cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=img)

    def _draw_progress(self, cv, pct):
        """升级进度：一格一格的金色进度条。"""
        if cv is getattr(self,"exp_progress",None) and (
                getattr(self,"_view_target","home")!="home" or not cv.winfo_viewable()):
            self._pending_charts85=True
            return
        w = int(cv.winfo_width() or 200)
        h = int(cv.winfo_height() or 10)
        state=(w,h,pct)
        if getattr(cv,"_progress85",None)==state:return
        cv._progress85=state
        cv.delete("all")
        n, gap = 24, 2
        bw = (w - gap * (n - 1)) / n
        full = (pct or 0) / 100.0 * n
        for k in range(n):
            x0 = k * (bw + gap)
            frac = min(1.0, max(0.0, full - k))
            cv.create_rectangle(x0, 0, x0 + bw, h, fill=C["border"], outline="")
            if frac > 0:
                cv.create_rectangle(x0, 0, x0 + bw * frac, h, fill=C["cyan"], outline="")

    def _write_exp_log(self, es):
        try:
            import csv
            path = _layout.locate(os.path.join(APP_DIR, "经验记录.csv"))
            new = not os.path.exists(_layout.locate(path))
            mid = getattr(self.md, "id", "") if self.md is not None else ""
            zh = map_name(str(mid)) if mid else ""
            mid = f"{mid} {zh}".strip() if zh and zh != str(mid) else str(mid)
            from 配置与维护.数据补写 import submit
            cur = es.cur
            submit(path,[time.strftime("%Y-%m-%d %H:%M:%S"),getattr(bot,"PROFILE_NAME",""),mid,bot.MODE,
                         cur.exp if cur.exp is not None else "",f"{cur.pct:.2f}",int(es.total()),
                         int(es.rate_hour() or 0),int(es.rate_window(300) or 0),es.gaps,es.levelups,es.deaths],self.log)
        except Exception as exc:
            log_exception("写经验记录")
            self.log(f"⚠ 经验记录未写入（{type(exc).__name__}）")

    def _update_phys_label(self):
        try:
            speed = int(self.vars["SPEED_PCT"][0].get())
            jump = int(self.vars["JUMP_PCT"][0].get())
        except (tk.TclError, ValueError):
            return
        txt = bot.physics_text(preview=(speed,jump))
        if self.lbl_phys.cget("text") != txt:
            self.lbl_phys.config(text=txt)

    # ---------------- 日志：筛选、搜索、导出 ----------------
    LOG_KINDS = {
        "全部": None, "系统": None, "战斗": None, "导航": None, "收益": None, "性能": None, "恢复": None, "明细": None,
        "异常与警告": ("异常退出","崩溃","❌","🚨","失败","Traceback","错误","⚠","暂停","超时","长间隔","掉台","警告"),
        "寻路统计": ("路线统计", "导航落点", "抓绳", "起跳窗"),
        "组合诊断": ("组合诊断", "定点组合", "定点超出安全区"),
        "重要": ("🚨", "🛑", "⚠", "💎", "🌸", "🔔", "❌", "测谎", "出图", "传送门", "📋", "▶", "■"),
        "掉落": ("💎", "捡", "掉落"),
        "测谎/出图": ("测谎", "出图", "🛑", "🔔", "小地图"),
        "走位": ("↔", "↩", "走", "梯", "跳", "寻路", "脱困", "传送门"),
        "技能": ("放", "技能", "🌸", "花"),
    }

    def _log_menu85(self,event=None):
        from 界面组件.日志工具 import popup
        from pathlib import Path
        popup(self,Path(_layout.locate(os.path.join(APP_DIR,"日志"))).parent,event)

    def _new_view85(self):
        from 数据与分析.日志分级 import View
        kind=self.v_log_kind.get()
        return View(self.level.get(),kind,self.v_log_find.get(),self.LOG_KINDS.get(kind),self.log_alert85.get())

    def _log_refilter(self):
        if not hasattr(self,'log_book85'):return
        from collections import deque
        self._view_log85=view=self._new_view85()
        rendered=deque(maxlen=3000)
        for e in self.log_book85.rows:
            result=view.accept(e)
            if result:
                fold,text,tag=result
                first=rendered.pop()[0] if fold and rendered else e.no
                rendered.append((first,e.no,text,tag))
        self.txt_log.delete('1.0',tk.END)
        self.log_ids85.clear()
        self.log_visible85.clear()
        args=[]
        for first,last,text,tag in rendered:
            self.log_ids85.append((first,last))
            self.log_visible85.append(text)
            args.extend((text+'\n',(tag,)))
        if args:self.txt_log.insert(tk.END,*args)
        if self.log_follow85.get():self.txt_log.see(tk.END)

    def _show_event85(self,line):
        owner=id(getattr(self,'bot_obj',None))
        if owner!=getattr(self,'_log_owner85',None):
            self.log_book85.reset_session()
            self._log_owner85=owner
        e=self.log_book85.add(line)
        if not hasattr(self,'_view_log85'):self._view_log85=self._new_view85()
        result=self._view_log85.accept(e)
        if not result:return 0
        fold,text,tag=result
        first=e.no
        if fold and self.log_ids85:
            first=self.log_ids85.pop()[0]
            self.log_visible85.pop()
            self.txt_log.delete('end-2l linestart','end-1c')
        self.log_ids85.append((first,e.no))
        self.log_visible85.append(text)
        self.txt_log.insert(tk.END,text+'\n',(tag,))
        return 1

    def clear_log(self):
        self.txt_log.delete("1.0", tk.END)
        if getattr(self, "log_all", None) is not None:self.log_all.clear()
        self.log_book85.rows.clear()
        self.log_visible85.clear()
        self.log_ids85.clear()
        self._view_log85=self._new_view85()

    def export_log(self):
        allv = list(getattr(self, "log_all", []) or [])
        path = _layout.locate(os.path.join(APP_DIR, time.strftime("运行日志_%Y%m%d_%H%M%S.txt")))
        try:
            with open(_layout.locate(path), "w", encoding="utf-8-sig") as f:
                f.write("\n".join(allv) + "\n")
            self.log(f"💾 日志已导出（{len(allv)} 行）：{path}")
        except OSError as e:
            messagebox.showerror("导出日志", str(e))

    # ---- 日志即时存档 + 出问题自动截图（存在『日志』资料夹，留 14 天）----
    LOG_KEEP_DAYS = 14
    _SHOT_WORDS = ("⚠", "❌", "卡住", "测谎", "出图", "走不动", "认不到",
                   "没去捡", "不去捡", "过去捡", "捡取还在",              # 捡掉落物：发现 / 没捡 / 捡不到都截
                   # 跑图 / 抓梯子 / 寻路出状况
                   "失败", "没抓到", "以为抓到", "没有到", "跳梯没抓到", "落在原平台", "找不到", "对梯", "超时",
                   "掉到", "被撞", "💥", "🔁", "改走别条路", "停用", "重来", "受阻", "上不去", "冲出", "出错",
                   # 抢怪模式
                   "没看到刷新", "放空", "对不上", "抢怪模式：开",
                   # 其他
                   "🔎", "疑似", "暂停", "掉线", "断线", "死亡", "回城",
                   # 测试阶段多存：跳梯 / 抓梯失败、大招没放出来、巡图掉下去
                   "没抓到", "以为抓到", "没放出来", "飞过头", "不够远", "手动操作")

    _SHOT_ROUTINE = ("前面有怪挡路", "走不动", "疑似掉落物", "没去捡", "不去捡", "离边缘不到", "疑似", "掉到")

    def _log_fp(self):
        fp = getattr(self, "_logfile", None)
        if fp is None:
            self._logfile = fp = Segments(_storage85(self),"运行日志")
        return fp

    def _write_detail85(self,line):
        detail = getattr(self, "_input_detail", None)
        if detail is None:
            self._input_detail = detail = Segments(_storage85(self),"按键明细")
        detail.write(line + "\n")

    def _input_detail_only(self, line):
        if "[操作 " not in line:
            return False
        import re
        if any(word in line for word in ("失败", "超时", "异常", "断开")):
            return False
        reply = re.search(r"代理已回覆 (\d+)ms$", line)
        if reply:
            hold = re.search(r"点按 \S+ (\d+)ms", line)
            return int(reply[1]) - (int(hold[1]) if hold else 0) < 200
        return line.endswith(("· 发送", "· 系统已接收", "· 模拟"))

    def _maybe_shot(self, line):
        """挂机中出现警告 / 卡住 / 测谎…：存一张当下的游戏画面（同一种讯息 60 秒一张，全部至少隔 8 秒）。"""
        if self.mode != "bot" or not any(w in line for w in self._SHOT_WORDS):
            return
        now = time.time()
        import re as _re
        body = line[9:] if len(line) > 9 and line[2] == ":" else line
        key = _re.sub(r"[-+]?\d+(\.\d+)?", "#", body)[:24]
        last = getattr(self, "_shot_t", {})
        # 常态事件（挂机时一直会有）：同一种 30 分钟一张；其他同一种 2 分钟一张；全部加起来每小时最多 30 张（#63＋B 日志瘦身）
        test = bool(getattr(bot, "TEST_LOG", False))         # 测试阶段：截图放宽，方便分析
        fall = "掉到 P" in body
        every = (300 if test else 1800) if any(w in body for w in self._SHOT_ROUTINE) else (30 if test else 120)
        if fall and test:
            every = 0                                          # 被撞下去：每次都存（含之前 2 秒的过程）
        if now - max(last.values() or [0]) < (1 if fall else 3) or now - last.get(key, 0) < every:
            return
        hist = [t for t in getattr(self, "_shot_hist", []) if now - t < 3600]
        if len(hist) >= (150 if test else 30):
            self._shot_hist = hist
            return
        hist.append(now)
        self._shot_hist = hist
        with self.latest_lock:
            fr = self.latest[0] if self.latest else None
        if fr is None:
            return
        last[key] = now
        self._shot_t = last
        fr = fr.copy()
        seq = []
        if "识别性能 " in line:return
        if fall or test or any(w in line for w in ("异常","断线","卡住","失败","中断")):
            with self.latest_lock:
                ring = list(getattr(self, "_ring", []) or [])
            for back in (2.0, 1.5, 1.0, 0.5):                 # 掉下去之前 2 / 1.5 / 1 / 0.5 秒
                cand = [r for r in ring if now - r[0] >= back]
                if cand:
                    seq.append((back, cand[-1][1]))
        try:
            drops = self._drop_items()[0] or []                # 当下认到的掉落物框（画在截图上，含没去捡的原因）
        except Exception:
            drops = []
        store = _storage85(self)

        def work():
            try:
                import io
                folder = store.retry(lambda:store.folder("截图"))
                d = str(folder)
                main = folder / (time.strftime("%H%M%S",time.localtime(now))+"_现场.jpg")
                fn = str(main)
                names = [main.name]
                from PIL import ImageDraw
                import 数据与分析.经验图表 as exp_chart
                im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                dr = ImageDraw.Draw(im, "RGBA")
                f = exp_chart._font(15)
                col = {"ok": (80, 220, 80), "低于门槛": (255, 165, 0)}
                fs = exp_chart._font(13)
                for x, y, w, h, name, sc, thr, why in drops:
                    c = col.get(why, (170, 170, 170))
                    dr.rectangle([x, y, x + w, y + h], outline=c, width=2)
                    tag = f"{name} {sc:.2f}" + ("" if why == "ok" else f"（{why} {thr:.2f}）")
                    dr.rectangle([x, max(0, y - 18), x + dr.textlength(tag, font=fs) + 6, max(0, y - 18) + 17],
                                 fill=(0, 0, 0, 150))
                    dr.text((x + 3, max(0, y - 18)), tag, fill=c, font=fs)
                dr.rectangle([0, 0, im.width, 24], fill=(0, 0, 0, 170))
                dr.text((6, 3), "".join(ch for ch in line if ord(ch) < 0x2600), fill=(255, 220, 120), font=f)
                with perf62.span('截图编码写入'):
                    encoded = io.BytesIO()
                    im.save(encoded, format="JPEG", quality=85)
                    store.save(main,encoded.getvalue())
                from 配置与维护.本地维护 import index_shot,shot_category
                try:
                    index_shot(d,fn,shot_category(body))
                    names.append(INDEX)
                except (OSError,ValueError) as exc:
                    store.error(exc)
                self.log_q.put(f"{time.strftime('%H:%M:%S')}     📷 已存问题截图：{_layout.relative(fn, APP_DIR)}")
                if seq:
                    time.sleep(1.1)
                    with self.latest_lock:
                        future = next((img for ts,img in getattr(self,"_ring",[]) if ts>=now+.75 and img.shape==fr.shape),None)
                    seq[:] = [(t,img) for t,img in seq if img.shape==fr.shape]
                    seq.append((0.,fr))
                    if future is not None:
                        seq.append((-0.75,future))
                if seq:                                        # 掉下去之前的过程：缩一半拼成一张（左上最早）
                    tiles = []
                    for back, f0 in seq:
                        t_ = cv2.resize(f0, (f0.shape[1] // 2, f0.shape[0] // 2))
                        cv2.putText(t_, f"{-back:+.2f}s", (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2)
                        tiles.append(t_)
                    while len(tiles) % 2:
                        tiles.append(np.zeros_like(tiles[0]))
                    rows = [np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)]
                    fn2 = fn[:-4] + "_过程.jpg"
                    ok, encoded = cv2.imencode(".jpg",np.vstack(rows),[cv2.IMWRITE_JPEG_QUALITY,80])
                    if not ok:
                        raise OSError("过程图编码失败")
                    path = main.with_name(main.stem+"_过程.jpg")
                    store.save(path,encoded.tobytes())
                    names.append(path.name)
                    self.log_q.put(f"{time.strftime('%H:%M:%S')}     📷 异常前后画面：{_layout.relative(fn2, APP_DIR)}")
                store.seal(folder,names)
            except Exception as exc:
                store.error(exc)
                log_exception("问题截图")
        th = threading.Thread(target=work,name='异常截图',daemon=True)
        self._shots85 = [t for t in vars(self).get('_shots85',()) if t.is_alive()] + [th]
        th.start()

    def _log_status85(self):
        q = self.log_q
        w = vars(self).get('_writer85')
        store = vars(self).get('_storage85')
        return (f"日志入口 {q.qsize()} 峰值 {getattr(q,'peak',0)} 拒收 {getattr(q,'rejected',0)} "
                f"其中关键 {getattr(q,'critical',0)} 本轮 {getattr(self,'_batch85',0)} "
                f"{getattr(self,'_reason85','')}" +
                (f" 后台 {w.jobs.qsize()} 批 峰值 {w.peak} 已处理 {w.done}/{w.sent} "
                 f"IO异常 {w.errors} {w.last_error}" if w else "") +
                (store.status() if store else ""))

    def _dispatch85(self):
        q = self.log_q
        w = vars(self).get('_writer85')
        if w is None and not q.empty():
            w = self._writer85 = LogWriter85(self)
        self._batch85 = 0
        self._reason85 = '空闲'
        if w is None or q.empty():
            return ()
        if not w.thread.is_alive():
            self._reason85 = '后台已停止'
            return ()
        if w.jobs.full():
            self._reason85 = '后台满'
            return ()
        # Single producer: once a slot is available the worker can only free more.
        developer = self.level.get() == '开发者'
        batch = []
        end = perf62.clock()+.005
        while len(batch)<200 and perf62.clock()<end:
            try:
                line = q.get_nowait()
            except queue.Empty:
                break
            ticket = perf62.ticket(q)
            line = str(line)
            batch.append((line,ticket,not developer and self._input_detail_only(line)))
        if batch:
            w.submit(batch)
            for _ in batch:
                q.task_done()
        self._batch85 = len(batch)
        self._reason85 = '已取完' if q.empty() else ('条数上限' if len(batch)==200 else '取队预算')
        return batch

    def _finish_logs85(self):
        if vars(self).get('_log_finished85'):
            return True
        self.log_q.seal()
        self._dispatch85()
        w = vars(self).get('_writer85')
        if w:
            if self.log_q.empty():
                w.stop()
            if w.thread.is_alive():
                self.root.title('正在排空 · '+self._log_status85())
                return False
            w.thread.join(0)
        store = vars(self).get('_storage85')
        self._logs_complete85 = not (self.log_q.rejected or not self.log_q.empty()
            or (store and store.failed) or (w and (w.errors or w.done!=w.sent or not w.jobs.empty())))
        self._log_finished85 = True
        if not self._logs_complete85:
            from tkinter import messagebox
            messagebox.showwarning('日志可能不完整',self._log_status85(),parent=self.root)
        return True

    def _drain_log(self):
        if getattr(self, "log_all", None) is None:
            import collections
            self.log_all = collections.deque(maxlen=20000)
        shown = 0
        pending = vars(self).get('_display85')
        if pending is None:
            from collections import deque
            pending = self._display85 = deque()
        if not pending:
            pending.extend(self._dispatch85())
        w = vars(self).get('_writer85')
        store = vars(self).get('_storage85')
        issues = (getattr(self.log_q,'rejected',0)+(w.errors if w else 0)
                  + (store.failed+store.errors if store else 0))
        if issues and issues!=getattr(self,'_warned85',0) and time.monotonic()-getattr(self,'_last_io_warning',-100)>60:
            self._last_io_warning = time.monotonic()
            self._warned85 = issues
            shown+=self._show_event85('⚠ '+self._log_status85())
        deadline = perf62.clock()+.015
        while pending:
            if perf62.clock()>=deadline:
                self._reason85 = '显示预算'
                break
            line,ticket,hidden = pending.popleft()
            if " 相似度" in line:
                self.home_observer.data.cv_message(line)
            if hidden:
                continue
            self.last_log = line
            self.log_all.append(line)
            try:
                with perf62.span('截图检查',ticket):
                    self._maybe_shot(line)
            except Exception:
                pass
            with perf62.span('日志插入',ticket):
                shown+=self._show_event85(line)
        if shown:
            if not self.log_follow85.get():self._log_scroll85=False
            elif getattr(self,"_view_target","home")=="home" and self.txt_log.winfo_viewable():
                self.txt_log.see(tk.END)
            else:
                self._log_scroll85=True
            lines = int(self.txt_log.index("end-1c").split(".")[0])
            if lines > 3001:
                self.txt_log.delete("1.0", f"{lines - 3000}.0")
