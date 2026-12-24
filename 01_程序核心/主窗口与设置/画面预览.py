# -*- coding: utf-8 -*-
"""右边游戏画面：预览、框选模板、怪物 / 人物 / 技能范围（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
import 界面组件.预览性能 as perf62
from functools import lru_cache
from queue import Queue
import 界面组件.叠加显示 as overlay60
from 界面组件.界面公共组件 import *  # noqa: F401,F403
import 视觉识别.图像读写 as cvio
from 界面组件.控件库 import CropWindow
from 界面组件.控件库 import PolygonEditor

_PLAYER_AGE = 0.16
_TAG_AGE = 0.24
_VIEW_KEYS62 = ("visible","target","size","crop","mini_topo","mobs","ladder","range","plat","drops","epoch62")

def _display_player(p):
    """仅对齐显示，保留检测线程的原始模板框和标定脚点。"""
    if p.get("found") and p.get("source") == "名牌" and p.get("feet"):
        _, y, w, h = p["bbox"]
        x = int(p["feet"][0])
        return dict(p, bbox=(x-w//2, y, w, h), center=(x, y+h//2))
    return p

def _mark_feet(vis, p):
    if p.get("found") and p.get("feet"):
        pt = tuple(map(int, p["feet"]))
        for color, width in (((0,0,0), 3), ((255,255,0), 1)):
            cv2.drawMarker(vis, pt, color, cv2.MARKER_CROSS, 13, width)

@lru_cache(maxsize=128)
def _caption_mask(font, text, size):
    from PIL import ImageDraw
    mask = Image.new("L", (int(font.getlength(text))+6, size+6))
    ImageDraw.Draw(mask).text((3,1),text,font=font,fill=255)
    return mask


_DIM62 = (np.arange(256,dtype=np.float32)*.45).astype(np.uint8)


class ViewMixin:

    def _draw_platforms(self, vis, st, p):
        """
        绿线＝平台（照地图的落脚点线段画，斜坡也画得出来）；黄色短竖线＝安全线（走路目标不会超过）；
        目前站的平台画粗一点。座标换算：画面 = 地图 - 角色地图位置 + 角色画面脚底。
        小地图一格约 16px，所以线会有几 px 的误差，用来看大概位置、调安全距离。
        """
        fx, fy = p["feet"]
        ox, oy = fx - st.x, fy - st.y
        H, W = vis.shape[:2]
        margin = int(bot.WALK_SAFE_MARGIN)
        for pl in self.md.platforms:
            if pl.x_max + ox < 0 or pl.x_min + ox > W:
                continue
            cur = st.platform is not None and pl.id == st.pid
            col = (80, 255, 80) if cur else (60, 170, 60)
            for sg in pl.segments:
                a = (int(sg["x1"] + ox), int(sg["y1"] + oy))
                b = (int(sg["x2"] + ox), int(sg["y2"] + oy))
                if max(a[1], b[1]) < 0 or min(a[1], b[1]) > H:
                    continue
                cv2.line(vis, a, b, col, 3 if cur else 1, cv2.LINE_AA)
            yy = int(pl.surface_y_at(pl.center_x) + oy)
            if 0 <= yy <= H:
                cv2.putText(vis, f"P{pl.id}", (int(pl.x_min + ox) + 2, yy - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                            col, 1, cv2.LINE_AA)
            if cur and margin > 0 and pl.x_max - pl.x_min > margin * 3:
                for sx in (pl.x_min + margin, pl.x_max - margin):
                    y0 = int(pl.surface_y_at(sx) + oy)
                    cv2.line(vis, (int(sx + ox), y0 - 22), (int(sx + ox), y0 + 4), (0, 230, 255), 2)
        # 角色在地图上的位置（小地图换算）＝蓝点；放开方向键后大约会停在哪＝红点（左右各一）
        cv2.circle(vis, (fx, fy), 4, (255, 120, 0), -1)
        se = int(bot.walk_stop_early())
        for d in (-1, 1):
            cv2.circle(vis, (fx + d * se, fy), 3, (0, 0, 255), -1)

    def _template_value85(self, key):
        saved = getattr(self, "_template_cfg85", {})
        return saved[key] if key in saved else self.vars[key][0].get()

    def _make_locator(self):
        value = self._template_value85
        g = lambda k: (value(k) or "").strip() or None
        offset = getattr(self, "_template_cfg85", {}).get("BODY_TAG_OFFSET", self.body_offset)
        return PlayerLocator(g("NAMETAG_PATH"), g("BODY_PATH"), offset,
                             g("FEATURE_LEFT_PATH"), g("FEATURE_RIGHT_PATH"), g("BODY_FACING"),
                             value("TAG_DX"), value("TAG_DY"))

    def _reload_templates(self):
        self.player_det = self.ladder_finder = None
        for kind, th in self.thumbs.items():
            self._show_thumb(th, self._template_value85(self.tpl_keys[kind]))
        lad = bot.pick_file(self._template_value85("LADDER_TEMPLATE"), "通用梯子.png", "ladder.png")
        self._show_thumb(self.lbl_ladder, lad)
        try:
            self.player_det = self._make_locator()
            self._mob_locator = self._make_locator()      # 给怪物侦测执行绪用（避免和画面执行绪共用状态）
            if not self.player_det.ready:
                self.player_det = None
            elif os.path.exists(_layout.locate(lad)):
                self.ladder_finder = bot.LadderFinder(lad, self._make_locator())
        except Exception:
            log_exception("载入模板")
            return False

    def clear_template(self, key):
        if key == "NAMETAG_PATH":
            messagebox.showinfo("清除", "名牌是主定位，不能清除；请改用框选或选图替换")
            return
        self.vars[key][0].set("")
        if key == "BODY_PATH":
            self.body_offset = None
        self._reload_templates()

    def _show_thumb(self, label, path):
        img = cvio.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            label.config(image="", text="（无）")
            return
        if img.ndim == 3 and img.shape[2] == 4:          # 透明部分画成洋红色，看得出挖掉哪里
            a_ = img[:, :, 3:4] > 127
            img = np.where(a_, img[:, :, :3], np.array([255, 0, 255], np.uint8))
        h, w = img.shape[:2]
        k = min(3.0, 160 / max(w, 1), 90 / max(h, 1))
        img = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_NEAREST)
        ph = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
        label.config(image=ph, text="")
        label.image = ph

    def pick_image(self, key):
        p = filedialog.askopenfilename(title="选择图片", filetypes=[("图片", "*.png;*.bmp;*.jpg"), ("全部", "*.*")])
        if p:
            self.vars[key][0].set(self._rel(p))
            self._reload_templates()

    # ---- 在画面上框选模板 ----
    def begin_crop(self, kind):
        with self.latest_lock:
            if self.latest is None:
                messagebox.showinfo("框选", "还没有画面，请确认游戏视窗已开启")
                return
            frame, st = self.latest[0].copy(), self.latest[1]
        # 开启时要放大到哪里：人物模板→角色；梯子→小地图预估的梯子位置
        focus = None
        p = self.player_det.detect(frame) if self.player_det else {"found": False}
        if p["found"]:
            cx, cy = p["center"]
            focus = (cx, cy)
            if kind == "ladder" and self.md and self.md.ladders and st is not None and st.ok:
                lad = min(self.md.ladders, key=lambda l: abs(l.x - st.x))
                focus = (cx + lad.x - st.x, cy - 80)
        CropWindow(self, kind, frame, focus, on_done=lambda fr, box: self._after_crop(kind, fr, box))

    def _after_crop(self, kind, frame, box):
        x, y, w, h = box
        crop = frame[y:y + h, x:x + w].copy()
        if kind == "ladder":                       # 梯子不用挖背景（比对时自动只看亮的杆子）
            self._save_template(kind, crop, None, frame, box)
            return
        PolygonEditor(self.root, crop, kind, lambda img, mask: self._save_template(kind, img, mask, frame, box))

    def _crop_press(self, e):
        if self.crop_mode:
            self.crop_start = (e.x, e.y)

    def _crop_drag(self, e):
        if self.crop_mode and self.crop_start:
            self.canvas.delete("crop")
            self.canvas.create_rectangle(*self.crop_start, e.x, e.y, outline="#0f0", width=2, tags="crop")

    def _crop_release(self, e):
        if not (self.crop_mode and self.crop_start):
            return
        x0, y0 = self.crop_start
        x1, y1 = e.x, e.y
        s = self.view_scale
        fx0, fx1 = sorted((int(x0 / s), int(x1 / s)))
        fy0, fy1 = sorted((int(y0 / s), int(y1 / s)))
        kind, self.crop_mode, self.crop_start = self.crop_mode, None, None
        self.canvas.delete("crop")
        if fx1 - fx0 < 8 or fy1 - fy0 < 6:
            self.log("框选范围太小，已取消")
            self.crop_frame = None
            return
        frame = self.crop_frame
        crop = frame[fy0:fy1, fx0:fx1].copy()
        self.crop_frame = None
        if kind == "ladder":                       # 梯子不用挖背景（比对时自动只看亮的杆子）
            self._save_template(kind, crop, None, frame, (fx0, fy0, fx1 - fx0, fy1 - fy0))
            return
        PolygonEditor(self.root, crop, kind,
                      lambda img, mask: self._save_template(kind, img, mask, frame,
                                                            (fx0, fy0, fx1 - fx0, fy1 - fy0)))

    def _profile_dir(self):
        """第一个角色（原本的设定）存在程式资料夹；其他角色存在 profiles/角色名/。"""
        names = list(self.profiles.keys())
        if not names or self.profile == names[0]:
            return ""
        d = _layout.locate(os.path.join("profiles", self.profile))
        os.makedirs(_layout.locate(d), exist_ok=True)
        return d

    def _save_template(self, kind, img, mask, frame, box):
        if kind == "ladder" and self.md is not None and self.md.ladders:
            with self.latest_lock:
                st = self.latest[1] if self.latest else None
            if st is not None and st.ok:
                lad = min(self.md.ladders, key=lambda l: abs(l.x - st.x))
                os.makedirs(_layout.locate("ladders"), exist_ok=True)
                from 视觉识别.梯子模板 import ladder_filename
                fn = _layout.locate(os.path.join("ladders", ladder_filename(self.md.id, lad.id, lad.is_ladder)))
                for old in os.listdir(_layout.locate("ladders")):              # 这条梯子的旧模板（不管旧档名）先改名备份
                    if old.endswith(".png") and (old == f"{self.md.id}_L{lad.id}.png" or
                                                 old.startswith(f"{self.md.id}_L{lad.id}_")):
                        op = _layout.locate(os.path.join("ladders", old))
                        os.replace(op, op[:-4] + f"_备份{time.strftime('%H%M%S')}.png.bak")
                cv2.imencode(".png", img)[1].tofile(fn)
                kind_zh = "梯子" if lad.is_ladder else "绳子"
                self.log(f"🪜 已更新本图 L{lad.id}（{kind_zh}，x={lad.x}）的模板：{fn}")
                self._ladder_status()
                if os.path.exists(bot.pick_file(self.vars["LADDER_TEMPLATE"][0].get(), "通用梯子.png", "ladder.png")):
                    return                               # 通用模板已经有了，就不动它
        # 中文档名：『角色名_名牌.png』『角色名_整体人物.png』…；通用梯子是『通用梯子.png』
        from 视觉识别.梯子模板 import safe_name
        zh = {"nametag": "名牌", "body": "整体人物", "feat_left": "特征朝左", "feat_right": "特征朝右"}
        if kind == "ladder":
            fn = "通用梯子.png"
        else:
            fn = f"{safe_name(self.profile)}_{zh.get(kind, kind)}.png"
            fn = os.path.join(self._profile_dir(), fn) if self._profile_dir() else fn
        if os.path.exists(_layout.locate(fn)):
            shutil.copy(_layout.locate(fn), _layout.locate(fn).replace(".png", f"_备份{time.strftime('%H%M%S')}.png"))
        save_with_mask(fn, img, mask)
        self.vars[self.tpl_keys[kind]][0].set(_layout.logical(fn))
        msg = f"✂ 已储存 {fn}（{img.shape[1]}×{img.shape[0]}" + ("，已去背" if mask is not None else "") + "）"
        if kind == "body":
            left = messagebox.askyesno("身体朝向", "刚框的身体图里，角色的脸朝向『左边』吗？\n\n是＝朝左　　否＝朝右\n\n"
                                                   "（用来判断朝向，之后也能在分页里改）")
            self.vars["BODY_FACING"][0].set("left" if left else "right")
            self.body_offset = body_tag_offset_from(frame, self.vars["NAMETAG_PATH"][0].get(), box)
            msg += "，名牌相对位置 " + (str(self.body_offset) if self.body_offset else "没找到（框选时名牌要在画面上）")
        self.log(msg)
        self._reload_templates()
        self.save_config(quiet=True)

    # =============================================================
    # 预览：背景执行绪画好（叠框、缩放），主执行绪只负责贴上去
    # =============================================================
    PREVIEW_FPS_CHOICES = {"省电": 8, "普通": 24, "流畅": 30, "高刷": 45}

    def _view_snapshot(self):
        """主执行绪：把 Tk 变数／视窗大小抄一份给绘图执行绪（Tk 不能跨执行绪读）。"""
        try:
            fps = self.PREVIEW_FPS_CHOICES.get(self.vars["PREVIEW_FPS"][0].get(), 15)
        except (KeyError, tk.TclError):
            fps = 15
        target = getattr(self, "_view_target", "home")
        if target=="pip":fps=min(fps,10)
        cv = self.canvas if target == "home" else self.pip
        mini = getattr(self, "mini", None)
        mini_topo = False
        try:
            self._view_mode = self.vars["MODE"][0].get() if "MODE" in self.vars else "fixed"
            _p = self._view_prefix() if hasattr(self, "_view_prefix") else ""
            _ry = float(self.vars[_p + "ATTACK_RANGE_Y"][0].get())
            rng = (float(self.vars[_p + "ATTACK_RANGE_X"][0].get()), _ry,
                   bool(self.vars[_p + "ATTACK_DIRECTIONAL"][0].get()),
                   float(self.vars[_p + "ATTACK_RANGE_UP"][0].get() or _ry),
                   float(self.vars[_p + "ATTACK_RANGE_DOWN"][0].get() or _ry))
        except (tk.TclError, KeyError, ValueError):
            rng = None
        try:
            visible = self.root.state() not in ("iconic", "withdrawn")
        except tk.TclError:
            visible = False
        if not visible and mini is not None and getattr(mini, "cv_view", None) is not None \
                and getattr(mini, "show_view", False):
            try:
                if mini.alive() and mini.win.state() != "withdrawn":
                    target, cv, visible = "mini", mini.cv_view, True      # 主视窗缩起来：画在迷你面板的小画面
                    fps = min(fps, 15)
                    mini_topo = getattr(mini, "view_mode", "平台图") == "平台图"
            except tk.TclError:
                pass
        if hasattr(self,"eco") and self.eco.get():
            fps = min(8, fps)
        selected = None
        if self.mode == "bot":
            selected = bot.patrol_target_pid()
        elif (self._view_mode == "platform" and self.vars["PLAT_STYLE"][0].get()!="full"
              and self.vars["PLAT_ONLY_MOBS"][0].get()):
            try:
                selected = int(self.vars["PLAT_PLATFORM"][0].get())
            except (ValueError,tk.TclError):
                pass
        zone=None
        if self.md and self.vars["FLOWER_ENABLED"][0].get() and self.vars["FLOWER_RANGE"][0].get():
            zone=bot.holy_symbol.zone(self.md,getattr(self,"flower_point",None),self.vars["FLOWER_LEVEL"][0].get())
        previous = getattr(self,"_view_opt",None) or {}
        self._view_opt = {
            "epoch62": getattr(self,"_source_epoch",0),
            "eco62": getattr(self,"prefs",{}).get("eco62",True),
            "hs_zone":zone,
            "patrol_pid": selected,
            "topo_mobs": self.v_topo_mobs.get(),
            "topo_pid": self._topo_target(),
            "fps": fps, "visible": visible, "target": target,
            "size": (max(50, cv.winfo_width()), max(50, cv.winfo_height())),
            "topo_size": (max(50, self.topo.winfo_width()), max(50, self.topo.winfo_height())),
            "topo": visible and target == "home" and self.show_topology.get() and bool(self.topo.winfo_viewable()),
            "mobs": self.v_show_mobs.get(), "ladder": self.v_show_ladder.get(),
            "plat": self.v_show_plat.get(), "range": self.v_show_range.get(),
            "drops": self.v_show_drops.get() if hasattr(self, "v_show_drops") else False,
            "range_fallback": rng, "crop": bool(self.crop_mode and self.crop_frame is not None),
            "mini_topo": mini_topo,
        }

        if any(previous.get(k)!=self._view_opt[k] for k in _VIEW_KEYS62):
            self._render_out = None
            if hasattr(self,"_preview_event"):
                self._preview_event.set()

    def _start_render(self):
        if getattr(self, "_render_th", None) is not None:
            return
        self._render_out = None
        self._painted = None
        self._preview_event=threading.Event()
        self._mob_jobs62 = Queue(maxsize=1)
        self._mob_worker62 = threading.Thread(
            target=perf62.run_preview_worker,
            args=(self._mob_jobs62, lambda: getattr(self, "_closing", False)),
            daemon=True, name="预览怪物识别")
        self._mob_worker62.start()
        self._exp_thread85 = threading.Thread(target=self._exp25,daemon=True,name="经验读取")
        self._exp_thread85.start()
        self._render_th = threading.Thread(target=self._render_loop, daemon=True, name="预览绘制")
        self._render_th.start()
        self._aux_thread85 = threading.Thread(target=self._aux_loop, daemon=True, name="预览人物侦测")
        self._aux_thread85.start()
        self.root.after(30, self._paint)

    def _exp25(self):
        while not getattr(self,"_closing",False):
            try:self._read_exp_bg(time.time())
            except Exception:log_exception("经验读取线程")
            time.sleep(1)

    def _render_loop(self):
        last_frame_id, last_t, previous_view = None, 0.0, None
        while not getattr(self,"_closing",False):
            self._preview_event.clear()
            opt = getattr(self, "_view_opt", None)
            if opt is None:
                time.sleep(0.1)
                continue
            t0 = time.monotonic()
            cycle85 = perf62.clock()
            try:
                if opt["visible"]:
                    with self.latest_lock:
                        cur = self.latest
                    fid = cur[0] if cur else None
                    # Use one snapshot for both identity checks and rendering.
                    opt = dict(opt, snapshot62=cur, rgb85=True)
                    # 画面没换、而且也没在挂机（框不会动）就不重画
                    view = tuple(opt.get(k) for k in _VIEW_KEYS62)
                    if fid is not last_frame_id or t0-last_t>.24 or opt.get("mini_topo") or view != previous_view:
                        fresh25=fid is not None and fid is not last_frame_id and not opt.get("crop") and not opt.get("mini_topo")
                        tc = time.monotonic()
                        with perf62.span('预览合成',perf62.token(fid)):
                            out = self._compose(opt)
                        run64=getattr(self,'comparison64',None)
                        if run64 and fid is not None and fid is not last_frame_id and t0-run64.bar_at>=.25:
                            import 数据与分析.效率对比 as efficiency64
                            run64.pulse(t0,efficiency64.bars(fid))
                        ms = (time.monotonic() - tc) * 1000
                        perf62.metrics.add("预览绘制",ms)
                        self._t_compose = ms if not getattr(self, "_t_compose", 0) else self._t_compose * 0.9 + ms * 0.1
                        if (out is not None and not getattr(self,"_closing",False)
                                and opt.get("epoch62",0)==getattr(self,"_source_epoch",0)
                                and view == tuple(self._view_opt.get(k) for k in _VIEW_KEYS62)):
                            out["epoch62"]=opt.get("epoch62",0)
                            out["fresh25"]=fresh25
                            out["trace_o1"]=0 if opt.get("crop") or opt.get("mini_topo") else perf62.token(fid)
                            out["ready62"]=time.monotonic()
                            out["ready85"]=perf62.clock()
                            self._render_out = out
                        last_frame_id, last_t, previous_view = fid, t0, view
            except Exception:
                log_exception("画面绘制")
            if not opt["visible"]:
                previous_view = last_frame_id = cur = fid = out = None
                self._preview_event.wait(.5)
                continue
            worker=getattr(getattr(self,"bot_obj",None),"motion",None)
            pressure=getattr(worker,"pressure64",0.) if getattr(self,"mode",None)=="bot" else 0.
            fps=perf62.render64(opt,pressure,getattr(self,"_t_compose",0))
            time.sleep(max(.002,1.0/fps-(perf62.clock()-cycle85)))
            if opt["visible"] and not opt.get("mini_topo"):self._preview_event.wait(.08)

    def _read_exp_bg(self, now):
        """每秒在背景读一次经验（读到的结果由主执行绪的 _update_exp 拿去统计）。"""
        if now < getattr(self, "_exp_bg_next", 0.0):
            return
        self._exp_bg_next = now + 1.0
        with self.latest_lock:
            epoch=getattr(self,'_source_epoch',0)
            captured=getattr(self,'last_arrival',0)
            frame = self.latest[0] if self.latest else None
        if frame is None:
            return
        try:
            te = time.time()
            self._exp_result = self.exp_reader.read(frame, now)
            self._shared_exp85=(epoch,captured,self._exp_result)
            import 界面组件.状态显示 as astra_hud
            value=astra_hud.level(frame)
            if value and getattr(self,"_last_level",None)==value:
                self._hud_level=(value,time.monotonic())
            self._last_level=value
            self._t_exp = (time.time() - te) * 1000
        except Exception:
            log_exception("读经验")

    def _paint(self):
        """主执行绪：有新画好的图就贴上，顺便更新文字。"""
        _t0 = time.monotonic()
        out = None
        paint_start85 = perf62.clock()
        painted = False
        try:
            beat("贴预览图")
            out = getattr(self, "_render_out", None)
            current = getattr(self, "_view_opt", None) or {}
            if (out is not None and out is not self._painted and current.get("visible",True)
                    and out.get("epoch62",0)==getattr(self,"_source_epoch",0)
                    and current.get("target",out["target"]) == out["target"]):
                self._painted = out
                cv = {"home": self.canvas, "mini": getattr(getattr(self, "mini", None), "cv_view", None)}.get(
                    out["target"], self.pip)
                if cv is not None and cv.winfo_exists():
                    img = out["img"]
                    if img is not None:
                        painted = True
                        perf62.metrics.add("待贴图",(_t0-out.get("ready62",_t0))*1000)
                        if "ready85" in out:
                            perf62.record('预览发布到贴图',(perf62.clock()-out["ready85"])*1000,out.get("trace_o1",0))
                        with perf62.span('Tk图像转换',out.get("trace_o1",0)):
                            image = img if isinstance(img, Image.Image) else Image.fromarray(img)
                            attr = {"home":"_photo","mini":"_mini_photo"}.get(out["target"],"_pip_photo")
                            photo = getattr(self,attr,None)
                            # Cache belongs to this canvas and Tk thread, never to the renderer.
                            key = (image.size,image.mode,out.get("epoch62",0))
                            reuse = (photo is not None and image.mode in ("RGB","RGBA")
                                     and getattr(cv,"_preview_key85",None)==key
                                     and getattr(cv,"_preview_name85",None)==str(photo))
                            if reuse:
                                try:
                                    photo.paste(image)
                                except Exception:
                                    reuse = False
                            if not reuse:
                                photo = ImageTk.PhotoImage(image)
                                cv._preview_key85 = key
                                cv._preview_name85 = str(photo)
                        if out["target"] == "home":
                            self._photo = photo
                            self.view_scale = out["scale"]
                        elif out["target"] == "mini":
                            self._mini_photo = photo
                        else:
                            self._pip_photo = photo
                        if cv.find_withtag("img"):
                            if not reuse or cv.itemcget("img","image") != str(photo):
                                cv.itemconfigure("img",image=photo)
                        else:
                            cv.create_image(0, 0, anchor="nw", image=photo, tags="img")
                        perf62.record('Tk贴图完成',(perf62.clock()-paint_start85)*1000,out.get('trace_o1',0))
                        self._paint_n = getattr(self, "_paint_n", 0) + 1
                        if out.get("fresh25"):
                            from collections import deque
                            if not hasattr(self,"paint25"):self.paint25=deque(maxlen=90)
                            self.paint25.append(time.monotonic())
                        cv.tag_raise("crop")
                    else:
                        cv.delete("img")
                    for name, val in out["texts"].items():
                        w = getattr(self, name, None)
                        if w is None:
                            continue
                        if getattr(w,"_last_view_value",object())==val and w.cget("text")==str(val[0] if isinstance(val,tuple) else val):
                            continue
                        w._last_view_value=val
                        if isinstance(val, tuple):
                            w.config(text=val[0], fg=val[1])
                        else:
                            w.config(text=val)
                    if out.get("topo") is not None:
                        self._present_topo(out["topo"])
        except Exception:
            log_exception("画面贴图")
        beat("待命")
        _ms = (time.monotonic() - _t0) * 1000
        if painted:
            perf62.metrics.add("界面贴图",_ms)
        self._t_paint = max(_ms, getattr(self, "_t_paint", 0.0) * 0.9)   # 最近的最大值（慢慢衰减）
        opt = getattr(self, "_view_opt", None) or {}
        rate = perf62.cadence(opt, opt.get("eco62", True))
        if not getattr(self,"_closing",False):
            period = min(120,max(15,int(500/rate)))
            # During active high-rate preview avoid rounding a 16 ms poll up
            # to two Windows timer ticks. Idle/hidden cadence stays unchanged.
            if (rate >= 25 and opt.get("visible",True) and out is not None
                    and perf62.clock()-out.get("ready85",0) < .15):
                period = 12
            elapsed85 = int((perf62.clock()-paint_start85)*1000)
            self.root.after(max(4,period-elapsed85), self._paint)

    def _draw(self):
        """旧介面相容：主执行绪每次 _tick 只抄设定，真正的绘图在背景执行绪。"""
        self._view_snapshot()
        if getattr(self, "_render_th", None) is None:
            self._start_render()

    def _topo_target(self):
        running = self.mode == "bot"
        mode = bot.MODE if running else self._view_mode
        try:
            if mode == "platform":
                style = bot.PATROL_STYLE if running else self.vars["PLAT_STYLE"][0].get()
                if style == "full":
                    return None
                return int(bot.PLAT_PLATFORM if running else self.vars["PLAT_PLATFORM"][0].get())
            key = "GR_HOME_PLATFORM" if mode == "grab" else "HOME_PLATFORM"
            return int(bot.HOME_PLATFORM if running else self.vars[key][0].get())
        except (KeyError, TypeError, ValueError, tk.TclError):
            return -1

    def _topo_points(self, md, st, motion, opt):
        if not opt.get("topo_mobs") or not getattr(st,"ok",False):
            return []
        tracker = getattr(motion,"tracker",None)
        if tracker is not None:
            points = [t.feet for t in tracker.fresh() if not t.misses]
        elif motion is None and time.monotonic()-getattr(self,"_world_at",0)<0.5:
            points = list(self.mob_world or [])
        else:
            return []
        pid = opt.get("topo_pid")
        return [m for m in points if bot.patrol_feet_match(md,pid,*m[:2])]

    def _compose_mini_topo(self, opt):
        """迷你面板：平台图（平台 / 梯子线条＋角色黄点和朝向＋怪红点＋掉落物方块＋定点 / 巡逻范围）。"""
        md = self.md
        with self.latest_lock:
            st = self.latest[1] if self.latest else None
        if md is None:
            return {"target": "mini", "img": None, "scale": 1.0, "topo": None, "texts": {}}
        b = self.bot_obj
        mo = getattr(b, "motion", None) if b is not None else None
        ok = st is not None and getattr(st, "ok", False)
        import 地图与寻路.地图拓扑 as astra_topo
        if not md.platforms:
            return {"target":"mini","img":None,"scale":1.0,"topo":None,"texts":{}}
        if b is not None and b.md.id != md.id:
            b = mo = None
        live = self._topo_points(md, st, mo, opt) if b is self.bot_obj else []
        route = ()
        rows85=None
        if bot.MODE == "fixed":
            rows85=tuple((it['p'],it.get('x')) for it in getattr(self,'route',()) if isinstance(it,dict) and 'p' in it)
            route=tuple(p for p,x in rows85)
        elif bot.MODE == "platform" and bot.PATROL_STYLE == "full":
            route = None if getattr(b,"_full_patrol_route",None) else tuple(
                getattr(self,"full_patrol_routes",{}).get(str(md.id),()))
        def overlay(img, P):
            self._mini_overlay(md, mo, st, ok, live, img, P)
        rgb = astra_topo.draw(md,opt["size"],(1,0,0),getattr(self,"_atlas_base",False),
                              st,live,route,b,bot.MODE=="fixed",overlay=overlay,hs_zone=opt.get("hs_zone"),rows85=rows85)[0]
        return {"target":"mini","img":rgb,"scale":1.0,"topo":None,"texts":{}}

    def _mini_overlay(self, md, mo, st, ok, live, img, P):
        mode = bot.MODE
        # 定点 / 平台巡逻的范围
        try:
            if mode in ("fixed", "grab") and bot.HOME_X is not None:
                hp = next((p for p in md.platforms if p.id == bot.HOME_PLATFORM), None)
                if hp is not None and (mode == "grab" or mo is None):
                    hx, hy = P(int(bot.HOME_X), hp.y)
                    cv2.drawMarker(img, (hx, hy + 6), (152, 242, 74), cv2.MARKER_CROSS, 8, 1)
            elif mode == "platform" and bot.PATROL_STYLE != "full" and bot.PLAT_PLATFORM is not None:
                pp = next((p for p in md.platforms if p.id == int(bot.PLAT_PLATFORM)), None)
                if pp is not None:
                    a = pp.x_min if bot.PLAT_X_MIN in (None, "") else int(bot.PLAT_X_MIN)
                    c = pp.x_max if bot.PLAT_X_MAX in (None, "") else int(bot.PLAT_X_MAX)
                    (ax, ay), (cx_, _) = P(a, pp.y), P(c, pp.y)
                    cv2.line(img, (ax, ay + 3), (cx_, ay + 3), (255, 200, 0), 3)
        except Exception:
            pass
        # 只标出已确认可拾取的掉落物
        seen = getattr(mo, "drops_seen", None) if mo is not None else None
        if seen is not None and seen[1] and time.time() - seen[0] < 3:
            sk = getattr(mo, "drop_skip", None)
            skip = sk[1] if sk is not None and time.time() - sk[0] < 3 else {}
            for it in seen[1]:
                if len(it) < 10:
                    continue
                why = it[7]
                if why == "ok":
                    why = skip.get((round(it[8] / 40), round(it[9] / 40)), "ok")
                if why != "ok":
                    continue
                col = (80, 230, 80)
                dx, dy = P(it[8], it[9])
                cv2.rectangle(img, (dx - 4, dy - 9), (dx + 4, dy - 1), col, -1)
        # 角色朝向
        pv = getattr(mo, "player_view", None) if mo is not None else None
        face = pv[1].get("facing") if pv is not None and time.time() - pv[0] < 1.0 else None
        if ok and face in ("left", "right"):
            px, py = P(st.x, st.y)
            d = -1 if face == "left" else 1
            cv2.arrowedLine(img, (px, py - 12), (px + d * 14, py - 12), (0, 255, 255), 2, tipLength=0.5)

    def _compose(self, opt):
        """背景执行绪：叠框＋缩放。回传要贴的图和要更新的文字。"""
        if opt.get("mini_topo"):
            return self._compose_mini_topo(opt)
        texts = {}
        if opt["crop"]:
            frame, st = self.crop_frame, None
        else:
            with self.latest_lock:
                current = opt.get("snapshot62",self.latest)
                if current is None:
                    return {"target": opt["target"], "img": None, "scale": 1.0, "topo": None,
                            "texts": {"lbl_status": "状态：找不到游戏画面（确认视窗标题）"}}
                frame, st = current
        if frame is None:                      # 断线／还没抓到画面
            return {"target": opt["target"], "img": None, "scale": 1.0, "topo": None,
                    "texts": {"lbl_status": getattr(st, "grab", "") or "状态：暂时没有游戏画面"}}
        # Keep borrowed pixels read-only unless a drawing branch needs a canvas.
        p = _display_player(self._player_for_preview(frame)) if st is not None else None
        overlays = st is not None and (st.box or p["found"] or opt["mobs"] or opt.get("drops"))
        with perf62.span('预览复制',perf62.token(frame)):
            vis = frame.copy() if overlays else frame
        topo = None

        if st is not None:
            # 小地图框 + 黄点
            if st.box:
                x, y, w, h = st.box
                cv2.rectangle(vis, (x, y), (x + w - 1, y + h - 1), (0, 255, 0), 1)
                if st.dot:
                    cv2.circle(vis, (int(x + st.dot[0]), int(y + st.dot[1])), 6, (0, 0, 255), 2)
            # 角色（挂机中直接用挂机执行绪的结果，预览跟实际用的是同一个框）
            if p["found"]:
                bx, by, bw, bh = p["bbox"]
                col = (0, 255, 255)                                     # 角色一律黄色；用什么认到的写在字上
                cv2.rectangle(vis, (bx, by), (bx + bw, by + bh), col, 2)
                face_txt = {"left": "左", "right": "右"}.get(p.get("facing"), "?")
                self._cn(vis, f"角色（{face_txt}）{p.get('source', '')}", (bx - 4, by - 40), col)
                if p.get("tag_box"):
                    tx, ty, tw, th = p["tag_box"]
                    cv2.rectangle(vis, (tx, ty), (tx + tw, ty + th), (255, 200, 0), 1)
                if p.get("facing"):
                    cx, cy = p["center"]
                    d = -1 if p["facing"] == "left" else 1
                    cv2.arrowedLine(vis, (cx, by - 8), (cx + d * 28, by - 8), (0, 255, 0), 2, tipLength=0.4)
                fs = p.get("facing_scores")
                face = {"left": "朝左", "right": "朝右"}.get(p.get("facing"), "朝向未知" if fs else "未设定朝向判断")
                fs_txt = f"（用{p.get('facing_by', '')}：左 {fs[0]:.2f} / 右 {fs[1]:.2f}）" if fs else ""
                extra71=f" · {p['candidates71']}个候选" if p.get("candidates71") else ""
                texts["lbl_locate"] = f"定位：{p['source']} {p['score']:.2f}　{face}{fs_txt}{extra71}"
                texts["s_loc"] = (f"定位：{p['source']} {p['score']:.2f}　{face}", C["fg"])
            else:
                texts["lbl_locate"] = f"定位：找不到角色（名牌 {p.get('score', 0):.2f}）"
                texts["s_loc"] = ("定位：找不到角色" + ("" if (self.player_det or bot.PLAYER_BY_YOLO)
                                                     else "（请先到『人物定位』框选名牌）"), C["orange_t"])
            # 平台：把地图资料的平台线投影到游戏画面上（用角色位置换算，镜头移动也会跟着对齐）
            if opt["plat"] and self.md and st.ok and p["found"]:
                self._draw_platforms(vis, st, p)
            # 梯子（模板比对很花时间，跟名牌一起在另一条执行绪算；这里只拿结果）
            lc = getattr(self, "_lad_cache", None)
            if opt["ladder"]:
                self._aux_want = True
            if opt["ladder"] and p["found"] and lc is not None and time.time() - lc[0] < 2.0:
                dx = lc[1]
                if dx is not None:
                    lx = p["center"][0] + dx
                    cv2.line(vis, (lx, 0), (lx, vis.shape[0]), (0, 165, 255), 1)
                    cv2.putText(vis, f"ladder dx={dx:+d}", (lx + 4, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                                (0, 165, 255), 1)
            # 怪物（挂机中用挂机执行绪的追踪结果；没在挂机才自己在背景算）
            selected = opt.get("patrol_pid")
            def visible_mob(box):
                if selected is None:
                    return True
                if st is None or not st.ok or not p.get("found"):
                    return False
                x0,y0,w0,h0 = box
                fx,fy = p["feet"]
                return bot.patrol_feet_match(self.md,selected,st.x+x0+w0/2-fx,st.y+y0+h0-fy)
            runner = self.bot_obj
            mob_boxes = []
            if runner is None and (opt["mobs"] or opt.get("drops")):
                self._update_mobs(frame, st)
            if opt["mobs"]:
                if runner is not None:
                    sample = getattr(runner.motion, "_overlay60", None)
                else:
                    source, detector, sample = getattr(self, "_preview60", (None,None,None))
                    if source is not self.md or detector is not self.mob_det:
                        sample = None
                for box, tid in overlay60.mobs(sample, frame):
                    if visible_mob(box):
                        mob_boxes.append(box)
                        x,y,w,h = box
                        cv2.rectangle(vis,(x,y),(x+w,y+h),(60,60,255),2)
                        cv2.putText(vis,f"#{tid}",(x,y-4),cv2.FONT_HERSHEY_SIMPLEX,.4,(60,60,255),1)
            if opt.get("drops"):
                self._draw_drops(vis, st, p)
            if opt["range"] and p["found"] and (selected is None or (st.ok and st.pid == selected and not st.on_ladder)):
                self._draw_skill_ranges(vis, p, mob_boxes, opt["range_fallback"], st, selected)
            _mark_feet(vis, p)
            # 状态列
            dev = self._detector_info()
            if st.ok:
                where = f"P{st.pid}" if st.platform else ("梯子" if st.on_ladder else "空中")
                texts["lbl_status"] = f"{where}　({st.x}, {st.y})　[{st.grab}]{dev}"
                texts["s_pos"] = f"位置：{where}　x={st.x}  y={st.y}"
            else:
                reason = "已找到黄点，地图偏移待确认" if getattr(st,"dot",None) is not None else "小地图找不到黄点"
                texts["lbl_status"] = f"{reason}　[{st.grab}]{dev}"
                texts["s_pos"] = "位置：" + reason
            if opt["topo"] and time.monotonic()>=getattr(self,"_topo25",0):
                self._topo25=time.monotonic()+.10
                topo = self._compose_topo(st, opt["topo_size"], opt.get("topo_mobs",False))
            if self.bot_obj:
                left = max(0, int(self.bot_obj.next_loot - time.time()))
                texts["lbl_next_loot"] = (f"下次补漏巡图：{left // 60} 分 {left % 60} 秒后"
                                          if bot.LOOT_ENABLED else "下次补漏巡图：已关闭")

        # 缩放到画布
        cw, ch = opt["size"]
        h, w = vis.shape[:2]
        s = min(cw / w, ch / h)
        size = (max(1,int(w*s)),max(1,int(h*s)))
        with perf62.span('预览缩放转换',perf62.token(frame)):
            # RGB reduces Tk upload time for scaled previews. Large frames
            # benefit more from the shared RGBA buffer used by preview_image.
            if opt.get("rgb85") and size[0]*size[1] <= 960*540:
                if size != (w,h):
                    interp = cv2.INTER_AREA if size[0]<w or size[1]<h else cv2.INTER_LINEAR
                    vis = cv2.resize(vis,size,interpolation=interp)
                img = Image.fromarray(cv2.cvtColor(vis,cv2.COLOR_BGR2RGB))
            else:
                img = perf62.preview_image(vis,size)
        return {"target": opt["target"], "img": img, "scale": s, "aspect": w / h,
                "texts": texts, "topo": topo}

    def timing_report(self):
        """⏱ 各阶段耗时，印在日志里（看是哪一段慢）。"""
        b = self.bot_obj
        per = b.per if b is not None else getattr(self, "_preview_per", None)
        tm = getattr(per, "timing", None) or {}
        det = (getattr(b.motion, "_mobdet", None) if b is not None else None) or getattr(self, "mob_det", None)
        parts = []
        if tm:
            parts.append(f"截图 {tm['grab']:.0f}ms")
            parts.append(f"小地图 {tm['minimap']:.0f}ms")
            parts.append(f"采集实际 {tm['fps']:.0f} FPS（目标 {tm.get('target_fps',30):.0f}）")
        if det is not None and hasattr(det, "infer_ms"):
            parts.append(f"YOLO {det.infer_ms:.0f}ms（{getattr(det, 'backend', '')}）")
        elif det is not None:
            parts.append("怪物：图片比对")
        parts.append(f"预览绘制 {getattr(self, '_t_compose', 0):.0f}ms")
        parts.append(f"名牌/梯子比对 {getattr(self, '_t_aux', 0):.0f}ms（背景）")
        parts.append(f"介面更新 {getattr(self, '_t_tick', 0):.0f}ms")
        parts.append(f"贴图 {getattr(self, '_t_paint', 0):.0f}ms")
        n = getattr(self, "_paint_n", 0)
        t0 = getattr(self, "_paint_t0", time.time())
        if time.time() - t0 > 0.5:
            parts.append(f"预览实际 {n / (time.time() - t0):.1f} 张/秒")
        self._paint_n, self._paint_t0 = 0, time.time()
        parts.append(f"读经验 {getattr(self, '_t_exp', 0):.0f}ms")
        if b is not None and getattr(b.kb, "blocked", 0):
            parts.append(f"传送门旁挡掉『上』{b.kb.blocked} 次")
        self.log("⏱ 耗时：" + "　".join(parts))
        hist = list(getattr(b.kb, "history", []) if b is not None else getattr(self, "_last_keys", []))
        if hist:
            keys = "　".join(f"{time.strftime('%H:%M:%S', time.localtime(t))} {how}{k}" for t, how, k in hist[-20:])
            self.log(f"⌨ 最近 20 个按键：{keys}")

    def _detector_info(self):
        """状态列后面加一小段：YOLO 跑在显卡还是 CPU、每张几毫秒。"""
        b = self.bot_obj
        det = getattr(b.motion, "_mobdet", None) if b is not None else None
        det = det or getattr(self, "mob_det", None)
        if det is None or not hasattr(det, "infer_ms"):
            return ""
        backend=str(getattr(det,"backend",""))
        where="CUDA" if "CUDA" in backend else "DirectML" if "DirectML" in backend else "CPU"
        return f"　YOLO·{where} {det.infer_ms:.0f}ms 异常 {getattr(det,'inference_errors',0)}"

    def _player_for_preview(self, frame):
        """预览用的人物框：挂机中 → 挂机执行绪最新的结果；YOLO 模式 → 预览自己的 YOLO；
        否则异步比对名牌，过期结果不叠加。"""
        now = time.time()
        b = self.bot_obj
        if b is not None:
            direct = getattr(b.motion, "_direct_player_frame", None)
            if direct and frame is not None and direct[0] is not None:
                if 0 <= time.monotonic()-direct[0] <= overlay60.AGE:
                    return overlay60.player(direct[1],frame,direct[2])
                return {"found":False,"score":0}
            pv = getattr(b.motion, "player_view", None)
            if pv is not None and now - pv[0] < _PLAYER_AGE:
                return pv[1]
            if frame is not None:
                return {"found":False,"score":0}
        if bot.MOB_BACKEND == "yolo" and bot.PLAYER_BY_YOLO:
            sample = getattr(self, "_preview_player60", None)
            if sample and frame is not None:
                stamp, source, detector, src, yv = sample
                if (yv is not None and source is self.md and detector is self.mob_det
                        and 0 <= time.monotonic()-stamp <= overlay60.AGE):
                    return overlay60.player(src,frame,yv)
        if self.player_det is None:
            return {"found": False, "score": 0}
        # 名牌比对很花时间（一次 0.2～0.9 秒）：交给另一条执行绪慢慢算，预览直接用它最新的结果，画面才不会卡
        self._aux_want = True
        last = getattr(self, "_aux_player", None)
        if (last is not None and (len(last)==2 or (last[2] is self.player_det
                and last[3] is self.md)) and 0 <= now-last[0] < _TAG_AGE):
            return overlay60.player(last[4],frame,last[1]) if len(last)>4 and frame is not None else last[1]
        return {"found": False, "score": 0}

    def _aux_loop(self):
        """预览用的慢速侦测（名牌、梯子）：做完一次就把结果放着，预览绘制不用等它。"""
        while not getattr(self, "_closing", False):
            try:
                opt = getattr(self, "_view_opt", None) or {}
                det = self.player_det
                if not opt.get("visible", True) or not getattr(self, "_aux_want", False):
                    time.sleep(0.02 if opt.get("visible", True) else 0.2)
                    continue
                self._aux_want = False
                with self.latest_lock:
                    cur = self.latest
                if not cur or cur[0] is None:
                    time.sleep(0.1)
                    continue
                frame, st = cur
                t0 = time.time()
                p = None
                b = self.bot_obj
                pv = getattr(b.motion, "player_view", None) if b is not None else None
                if pv is not None and t0 - pv[0] < _PLAYER_AGE:
                    p = pv[1]                                  # 挂机中：用挂机执行绪的结果
                elif bot.MOB_BACKEND == "yolo" and bot.PLAYER_BY_YOLO:
                    p = bot.yolo_player_view(getattr(self, "mob_det", None), _PLAYER_AGE)
                if p is None:
                    if det is None:
                        time.sleep(0.2)
                        continue
                    source_map = self.md
                    if getattr(self, "_aux_input", None) is frame and getattr(self, "_aux_detector", None) is det and getattr(self, "_aux_map", None) is source_map:
                        time.sleep(.015)
                        continue
                    p = det.detect(frame)
                    self._aux_input, self._aux_detector, self._aux_map = frame, det, source_map
                    self._aux_player = (t0, p, det, source_map, frame)
                lf = self.ladder_finder
                if (opt.get("ladder") and lf is not None and p.get("found")
                        and t0 - getattr(self, "_lad_preview_at", 0) >= 0.15):
                    self._lad_preview_at = t0
                    exp, lid = None, None
                    if self.md and self.md.ladders and st is not None and st.ok:
                        lad = min(self.md.ladders, key=lambda l: abs(l.x - st.x))
                        exp, lid = lad.x - st.x, lad.id
                    # 跟挂机抓梯子用同一套：这条梯子自己的模板、只看头顶上方（以前用通用模板上下乱找，会认到石柱、晃来晃去）
                    dx = lf.offset(frame, expected_dx=exp, ladder_id=lid, region="above")
                    old = getattr(self, "_lad_cache", None)
                    if dx is not None and old is not None and old[1] is not None and abs(dx - old[1]) <= 12 \
                            and time.time() - old[0] < 0.6:
                        dx = int(round(old[1] * 0.6 + dx * 0.4))           # 小抖动平滑一下
                    self._lad_cache = (time.time(), dx)
                ms = (time.time() - t0) * 1000
                self._t_aux = ms if not getattr(self, "_t_aux", 0) else self._t_aux * 0.8 + ms * 0.2
            except Exception:
                log_exception("预览人物侦测")
                time.sleep(1)
            time.sleep(0.06 if getattr(self, "_aux_want", False) else 0.035)

    _DROP_COL = {"ok": (80, 220, 80), "低于门槛": (0, 165, 255), "确认中": (120, 200, 200)}

    def _drop_items(self):
        """掉落物框清单：(x, y, w, h, 名称, 信心, 门槛, 原因)。挂机中用挂机执行绪的结果（含『为什么没去捡』）。
        回传 (清单, 提示)；清单 None ＝ 这一帧没看。"""
        b = self.bot_obj
        mo = getattr(b, "motion", None) if b is not None else None
        if mo is not None:
            seen = getattr(mo, "drops_seen", None)
            if seen is None or time.time() - seen[0] > 1.5:
                return [], ""
            if seen[1] is None:
                return None, "掉落物：这一帧没看（角色被挡住 / 不在画面，换算不出位置）"
            sk = getattr(mo, "drop_skip", None)
            skip = sk[1] if sk is not None and time.time() - sk[0] < 3.0 else {}
            out = []
            for it in seen[1]:
                x, y, w, h, name, sc, thr, why = it[:8]
                if why == "ok" and len(it) >= 10:
                    why = skip.get((round(it[8] / 40), round(it[9] / 40)), "ok")
                out.append((x, y, w, h, name, sc, thr, why))
            return out, ""
        det = getattr(self, "mob_det", None)
        out = []
        for (x, y, w, h, sc, name) in (getattr(det, "last_drops", None) or []):
            thr = bot.LOOT_SCROLL_CONF if bot.is_scroll(name) else bot.LOOT_DROP_CONF
            out.append((x, y, w, h, name, sc, thr, "过门槛" if sc >= thr else "低于门槛"))
        return out, "预览（没在挂机）：只看分数过不过门槛"

    def _draw_drops(self, vis, st, p):
        """掉落物框：绿＝会去捡；橘＝低于门槛；青＝确认中；灰＝其他原因不捡（框上写原因）。"""
        items, hint = self._drop_items()
        H = vis.shape[0]
        if items is not None and not items and not hint:
            hint = f"掉落物：画面上没认到（模型信心 ≥ 0.15 才会框出来）"
        if hint:
            self._cn(vis, hint, (8, max(0, H - 70)), (180, 180, 180), 13)
        for x, y, w, h, name, sc, thr, why in items or []:
            col = self._DROP_COL.get(why, (80, 220, 80) if why == "过门槛" else (160, 160, 160))
            x, y, w, h = int(x), int(y), int(w), int(h)
            cv2.rectangle(vis, (x, y), (x + w, y + h), col, 2)
            tag = f"{name} {sc:.2f}" + ("" if why == "ok" else f"（{why}" + (f" {thr:.2f}" if why == "低于门槛" else "") + "）")
            self._cn(vis, tag, (x, max(0, y - 20)), col, 13)

    def _bot_mob_boxes(self, st, p):
        """挂机中：把挂机执行绪追踪到的怪（地图座标）换回画面座标。没在挂机回传 None。"""
        b = self.bot_obj
        if b is None or st is None or not getattr(st, "ok", False) or not p.get("found"):
            return None
        trk = getattr(b.motion, "tracker", None)
        if trk is None or (getattr(b.motion, "_sthread", None) is None and not trk.tracks):
            return None
        fx, fy = p["feet"]
        ox, oy = st.x - fx, st.y - fy
        now = time.time()
        lock = getattr(b.motion, "_slock", None)
        out = []
        try:
            if lock:
                lock.acquire()
            for t in list(trk.tracks):
                x, y, w, h = t.bbox
                out.append(((int(x - ox), int(y - oy), int(w), int(h)), t.fresh(now), t.tid))
        finally:
            if lock:
                lock.release()
        return out

    def _draw_recording_combat(self, img, st, sx, sy):
        """显示巡逻单打的判定框和追踪脚点，不触发额外的模型推理。"""
        b = self.bot_obj
        if b is None or bot.MODE != "platform" or st is None or not st.ok:
            return
        skill = bot.patrol_single_skill()
        player = b.motion._fresh_player()
        if skill is None or player is None:
            return
        boxes = self._bot_mob_boxes(st, player) or []
        fx, fy = player["feet"]
        rx, back, up, down, directional = bot.skill_box(skill)
        held = getattr(b, "_patrol_hold", None)
        facing = (held[1] if held else None) or getattr(b.motion, "last_dir", None)
        side = facing if facing in ("left", "right") else None

        def point(x, y):
            return round(x * sx), round(y * sy)

        # 没有可信朝向时画两侧可选的攻击范围。
        if directional and side == "left":
            left, right = rx, back
        elif directional and side == "right":
            left, right = back, rx
        else:
            left = right = rx
        cv2.rectangle(img, point(fx - left, fy - up - bot.SKILL_Y_TOL),
                      point(fx + right, fy + down + bot.SKILL_Y_TOL), (255, 210, 60), 1)
        cv2.drawMarker(img, point(fx, fy), (255, 210, 60), cv2.MARKER_CROSS, 10, 1)
        now = time.time()
        ignored = getattr(b.motion, "ignore_tids", {})
        sample = getattr(b, "patrol_attack_sample", None)
        decision = {tid: (dx,dy) for tid,dx,dy in sample[1]} if sample and time.monotonic()-sample[0] < 0.35 else {}
        for (x, y, w, h), fresh, tid in boxes:
            mx, my = x + w / 2, y + h
            dx, dy = mx - fx, my - fy
            if ignored.get(tid, 0) > now:
                reason = "SKIP"
            elif not fresh:
                reason = "STALE"
            elif not bot.in_skill_y(dy, up, down):
                reason = "Y"
            elif abs(dx) > (max(rx, back) if directional else rx):
                reason = "X"
            elif directional and side and not -left <= dx <= right:
                reason = "TURN"
            else:
                reason = "IN"
            color = (80, 235, 80) if reason == "IN" else (60, 180, 255)
            at = point(mx, my)
            cv2.circle(img, at, 3, color, -1)
            delta = decision.get(tid)
            coord = f"{dx:+.0f},{dy:+.0f}"
            if delta is not None:
                coord += f" W:{delta[0]:+.0f},{delta[1]:+.0f}"
            cv2.putText(img, f"#{tid} {reason} {coord}",
                        (at[0] + 4, at[1] - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.38, color, 1, cv2.LINE_AA)

    # ---- 中文字（OpenCV 写不了中文：用 PIL 只画字的那一小块）----
    _CN_FONT = None

    def _cn(self, vis, text, org, color, size=14):
        x, y = int(org[0]), int(org[1])
        H, W = vis.shape[:2]
        if ViewMixin._CN_FONT is None:
            from PIL import ImageFont
            font = False
            for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc",
                       "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                       "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
                try:
                    font = ImageFont.truetype(fp, size)
                    break
                except Exception:
                    continue
            ViewMixin._CN_FONT = font
        font = ViewMixin._CN_FONT
        if not font:
            cv2.putText(vis, text.encode("ascii", "ignore").decode() or "?", (x, y + size - 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
            return
        mask = _caption_mask(font,text,size)
        tw,th = mask.size
        x0, y0 = max(0, min(W - tw, x)), max(0, min(H - th, y))
        patch = vis[y0:y0 + th, x0:x0 + tw]
        if not patch.size:
            return
        # Treat channels as BGR throughout. Cache only glyph coverage, never the pixels underneath.
        im = Image.fromarray(cv2.LUT(patch,_DIM62))
        im.paste(tuple(map(int,color)),(0,0,tw,th),mask)
        patch[:] = np.asarray(im)

    @staticmethod
    def _fill(vis, x1, y1, x2, y2, color, alpha):
        H, W = vis.shape[:2]
        x1, y1, x2, y2 = max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2))
        if x2 <= x1 or y2 <= y1:
            return
        roi = vis[y1:y2, x1:x2]
        over = np.empty_like(roi)
        over[:] = color
        cv2.addWeighted(over, alpha, roi, 1 - alpha, 0, dst=roi)

    def _draw_skill_ranges(self, vis, p, mob_boxes, fallback=None, st=None, selected=None):
        """
        和挂机判断用的是同一组数字：
          黄框（填色）＝攻击范围：技能清单第 1 招（没有清单就用主技能），朝面向那边；其他招只画细框
          蓝框＝追击范围：平台巡逻时，同一层、在安全线内的怪会走过去打（定点模式不追，不画）
          紫框＝怪物判断范围：以上范围合起来，框外的怪不会影响要不要放技能
        """
        bx, by, bw, bh = p["bbox"]
        fx, fy = bx + bw // 2, by + bh                       # 脚底
        d = -1 if p.get("facing") == "left" else 1
        side_txt = "左" if d < 0 else "右"
        skills = [sk for sk in ((self._view_skills() if hasattr(self, "_view_skills") else self.skills) or [])
                  if sk.get("key", True)]
        if not skills:
            if fallback is None:
                return
            skills = [{"name": "主技能", "rx": fallback[0], "ry": fallback[1], "face": fallback[2],
                       "up": fallback[3] if len(fallback) > 3 else None,
                       "down": fallback[4] if len(fallback) > 4 else None}]
        H, W = vis.shape[:2]
        boxes = []
        for i, sk in enumerate(skills[:5]):
            rx, back, up, down, face = bot.skill_box(sk)
            if face:
                xa, xb = sorted((fx + d * rx, fx - d * back))
            else:
                xa, xb = fx - rx, fx + rx
            ya, yb = fy - up, fy + down
            hit = sum(1 for (mx, my, mw, mh) in mob_boxes
                      if mx <= xb and mx + mw >= xa and bot.in_skill_y((my + mh) - fy, up, down))
            need = max(1, int(sk.get("min") or 1))
            boxes.append((i, sk, xa, ya, xb, yb, hit, need))
        # 追击范围（巡逻＋会走过去打时才有）
        chase = None
        if (bot.MODE == "platform" and bot.PATROL_APPROACH and st is not None
                and getattr(st, "ok", False) and st.platform is not None):
            pl = st.platform
            ox = fx - st.x
            m = max(0, int(bot.WALK_SAFE_MARGIN))
            cy = max(bot.FIGHT_Y_RANGE, 90)
            a, b = pl.x_min + m, pl.x_max - m
            if bot.PATROL_STYLE != "full" and str(pl.id) == str(bot.PLAT_PLATFORM):   # 平台巡逻：只画设定的范围
                if bot.PLAT_X_MIN not in (None, ""):
                    a = max(a, int(bot.PLAT_X_MIN))
                if bot.PLAT_X_MAX not in (None, ""):
                    b = min(b, int(bot.PLAT_X_MAX))
            chase = (a + ox, fy - cy, b + ox, fy + cy)
        # 紫：判断范围
        xs = [b[2] for b in boxes] + [b[4] for b in boxes] + ([chase[0], chase[2]] if chase else [])
        ys = [b[3] for b in boxes] + [b[5] for b in boxes] + ([chase[1], chase[3]] if chase else [])
        purple = (230, 60, 200)
        px1, py1 = max(0, min(xs) - 8), max(0, min(ys) - 8)
        px2, py2 = min(W - 1, max(xs) + 8), min(H - 1, max(ys) + 8)
        cv2.rectangle(vis, (int(px1), int(py1)), (int(px2), int(py2)), purple, 2)
        self._cn(vis, f"P{selected} · 仅本平台" if selected is not None else "怪物判断范围", (px1 + 2, py1 + 2), purple)
        if chase:
            blue = (255, 160, 40)
            cv2.rectangle(vis, (int(max(0, chase[0])), int(max(0, chase[1]))),
                          (int(min(W - 1, chase[2])), int(min(H - 1, chase[3]))), blue, 2)
            self._cn(vis, "追击范围", (max(0, chase[0]) + 2, chase[3] - 20), blue)
        # 黄：攻击范围（第 1 招填色）
        for i, sk, xa, ya, xb, yb, hit, need in reversed(boxes):
            ok = hit >= need
            col = (0, 190, 255)                               # 黄＝攻击范围；够怪可以放时边框加粗、字写『可放』
            if selected is not None and ok:
                col = (65,65,255)
            x1, y1 = int(max(0, xa)), int(max(0, ya))
            x2, y2 = int(min(W - 1, xb)), int(min(H - 1, yb))
            if i == 0:
                self._fill(vis, x1, y1, x2, y2, col, 0.15)
                cv2.rectangle(vis, (x1, y1), (x2, y2), col, 3 if ok else 1)
                name = sk.get("name") or "主技能"
                self._cn(vis, f"攻击范围（{side_txt}）{name} {hit}/{need}" + (" 可放" if ok else ""),
                         (x1 + 2, y1 + 2), col)
            else:
                cv2.rectangle(vis, (x1, y1), (x2, y2), col, 2 if ok else 1)
                self._cn(vis, f"#{i + 1} {sk.get('name') or ''} {hit}/{need}", (x1 + 2, y1 + 4 + 18 * i), col, 12)

    def _preview_inference_paused(self):
        runner = self.bot_obj
        if runner is None:
            return False
        motion = runner.motion
        return getattr(motion, "_lie_hit", False) or getattr(motion, "lie_active", False)

    def _update_mobs(self, frame, st=None):
        """异步识别；地图、模型、输入源切换后旧计算不可提交。"""
        def running():
            return self.bot_obj is not None or getattr(self,"mode",None)=="bot"
        if running() or frame is None or self.mob_busy or self._preview_inference_paused():
            return
        def key():
            return (bot.MOB_SOURCE,bot.MOB_ADDITIONS,bot.MOB_BACKEND,bot.YOLO_MODEL,
                    bot.YOLO_DEVICE,bot.YOLO_THREADS,id(self.md),id(getattr(self,"player_det",None)),
                    getattr(self,"_source_epoch",0))
        source=self.md
        signature=key()
        if (getattr(self,"_mob_input",None) is frame and getattr(self,"_mob_map",None) is source
                and getattr(self,"_mob_input_signature",signature)==signature):
            return
        stamp=time.monotonic()
        self.mob_busy=True
        self._mob_input,self._mob_map,self._mob_input_signature=frame,source,signature

        def current():
            return (not getattr(self,"_closing",False) and not running() and self.md is source and key()==signature and 0<=time.monotonic()-stamp<=.5
                    and not self._preview_inference_paused())

        def work():
            detector=None
            try:
                if not current():return
                detector=getattr(self,"mob_det",None)
                new=detector is None or getattr(self,"_mob_signature",None)!=signature
                if new:
                    detector=bot.make_mob_detector(source,log=self.log,device="cpu")
                    if detector is None:
                        raise SystemExit("没有怪物辨识器")
                if not current():return
                H,W=frame.shape[:2]
                excludes=[(0,H-int(bot.UI_BOTTOM_PX),W,H)]
                if st is not None and st.box:
                    bx,by,bw,bh=st.box
                    excludes.append((0,0,bx+bw+10,by+bh+10))
                started = time.monotonic()
                hits=detector.detect(frame,exclude_boxes=excludes)
                perf62.metrics.add("预览怪物识别",(time.monotonic()-started)*1000)
                if not current():return
                loc=getattr(self,"_mob_locator",None)
                world=(bot.project_mobs(source,st,bot.choose_player(detector,loc,frame),hits)
                       if source is not None and (loc is not None or bot.MOB_BACKEND=="yolo") else [])
                if not current():return
                from 视觉识别.怪物跟踪 import MobTracker
                with self.mob_lock:
                    if not current():return
                    tracker=None if new else getattr(self,"mob_tracker",None)
                    if tracker is None:tracker=MobTracker()
                    tracker.update([(h.x,h.y,h.w,h.h,h.score,h.mob_id) for h in hits])
                    yv = bot.yolo_player_view(detector, _PLAYER_AGE) if bot.PLAYER_BY_YOLO else None
                    self._preview_player60 = (stamp,source,detector,frame,yv)
                    self._preview60 = (source,detector,overlay60.snapshot(stamp,frame,tracker))
                    self.mob_tracker=tracker
                    self.mob_det,self._mob_signature=detector,signature
                    self.mob_hits,self.mob_world,self._world_at=hits,world,stamp
            except SystemExit:
                if current():self.mob_hits,self.mob_world=[],[]
            except Exception:
                log_exception("怪物侦测")
            finally:
                time.sleep(.01 if getattr(detector,"on_gpu",False) else .08)
                self.mob_busy=False
        worker = getattr(self, "_mob_worker62", None)
        if worker is not None and worker.is_alive():
            self._mob_jobs62.put_nowait(work)
        else:
            from 配置与维护.运行状态 import launch85
            launch85(threading.Thread(target=work,name='Astra预览识别',daemon=True))
