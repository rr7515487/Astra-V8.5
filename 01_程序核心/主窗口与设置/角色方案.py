# -*- coding: utf-8 -*-
"""角色档案、模式（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 配置与维护 import 目录布局 as _layout
from 界面组件.界面公共组件 import *  # noqa: F401,F403


import 配置与维护.设置审查 as review85

def _plan_question(a,title,text,action,**opts):
    from 配置与维护.方案管理 import owner,prompt
    parent=owner(a)
    if not isinstance(parent,tk.Misc) or not parent.winfo_viewable():
        return messagebox.askyesno(title,text,**opts)
    return bool(prompt(parent,title,text,action,danger=True)) and a.mode!='bot' and getattr(a,'bot_obj',None) is None


def _plan_name(a,title,text,initialvalue,parent):
    from 配置与维护.方案管理 import owner,prompt
    target=owner(a)
    if not isinstance(target,tk.Misc) or not target.winfo_viewable():
        return simpledialog.askstring(title,text,initialvalue=initialvalue,parent=parent)
    name=prompt(target,title,text,'保存名称' if title=='改名' else '创建方案',initial=initialvalue,
                existing=a.plans,rename=initialvalue if title=="改名" else None,overwrite=title=="新方案")
    if a.mode!='bot' and getattr(a,'bot_obj',None) is None:return name


class ProfilesMixin:

    # ---------------- 模式 ----------------
    def _mode_from_combo(self):
        disp = self.v_mode_disp.get()
        for k, v in MODE_NAMES.items():
            if v == disp:
                self.vars["MODE"][0].set(k)
        self.log(f"模式：{disp}")
        self.save_config(quiet=True)

    def _mode_to_combo(self):
        self.v_mode_disp.set(MODE_NAMES.get(self.vars["MODE"][0].get(), MODE_NAMES["fixed"]))

    # ---------------- 角色档案 ----------------
    def _profile_snapshot(self):
        d = {}
        for k in PROFILE_KEYS:
            if k in self.vars:
                try:
                    d[k] = self.vars[k][0].get()
                except tk.TclError:
                    pass
        d["BODY_TAG_OFFSET"] = self.body_offset
        d["BUFFS"] = [dict(b) for b in self.buffs]
        self._skills_dump(d)
        return d

    def _profile_apply(self, d):
        d={"TAG_DX":0,"TAG_DY":0,**d}
        for k in PROFILE_KEYS:
            if k in d and k in self.vars:
                try:
                    self.vars[k][0].set("" if d[k] is None else d[k])
                except tk.TclError:
                    pass
        self.body_offset = d.get("BODY_TAG_OFFSET")
        self.buffs = [dict(b) for b in d.get("BUFFS", [])]
        self._buff_refresh()
        self._skills_load(d)

    def _profile_refresh_combo(self):
        self.cmb_profile["values"] = list(self.profiles.keys())
        self.v_profile.set(self.profile)

    def switch_profile(self, name):
        if name == self.profile or name not in self.profiles:
            return
        if self.mode=="bot" or getattr(self,"bot_obj",None) is not None:
            self._profile_refresh_combo()
            self.log("挂机中未切换角色，请先停止。")
            return
        before=review85.snapshot85(self)
        if not before:
            self._profile_refresh_combo()
            return
        self.profile = name
        self._profile_apply(self.profiles[name])
        self._profile_refresh_combo()
        self._reload_templates()
        if not review85.commit85(self,before):return
        self.log(f"👤 切换角色：{name}" + ("" if self.player_det is not None else
                                         "（这个角色还没框名牌，请到『人物定位』框选）"))

    def new_profile(self):
        name = simpledialog.askstring("新增角色", "角色名称（例如：冰雷、祭司、勇士）：", parent=self.root)
        if not name:
            return
        name = name.strip().replace("/", "_").replace("\\", "_")
        if not name or any(name.casefold() == n.casefold() for n in self.profiles):
            messagebox.showerror("新增角色", "名称空白或已经有了")
            return
        before=review85.snapshot85(self)
        if not before:return
        d = dict(self.profiles[self.profile])
        d.update(TAG_DX=0,TAG_DY=0)
        for k in ("NAMETAG_PATH", "BODY_PATH", "FEATURE_LEFT_PATH", "FEATURE_RIGHT_PATH"):
            d[k] = ""                                   # 名牌/人物要重新框（每个角色长得不一样）
        d["BODY_TAG_OFFSET"] = None
        d["BUFFS"] = []
        d["SKILLS"] = d["PLAT_SKILLS"] = d["GR_SKILLS"] = []
        self.profiles[name] = d
        self.profile = name
        self._profile_apply(d)
        self._profile_refresh_combo()
        self._reload_templates()
        if not review85.commit85(self,before):return
        self.log(f"👤 已新增角色「{name}」（按键、移速先复制自原角色）。接下来：\n"
                 f"   1) 『人物定位』框选这只角色的名牌和整体人物\n"
                 f"   2) 『按键/技能』改成这个职业的技能、增益技能\n"
                 f"   3) 『基本设定』改移动速度、跳跃力")

    def rename_profile(self):
        name = simpledialog.askstring("改名", f"「{self.profile}」改成：", parent=self.root)
        if name is None:
            return
        name = name.strip().replace("/", "_").replace("\\", "_")
        if not name or any(name.casefold() == n.casefold() for n in self.profiles):
            messagebox.showerror("改名", "角色名称不能为空或与现有名称重复")
            return
        before=review85.snapshot85(self)
        if not before:return
        items = list(self.profiles.items())
        self.profiles = {(name if k == self.profile else k): v for k, v in items}
        for plan in self.plans.values():
            if plan.get("PROFILE") == self.profile:
                plan["PROFILE"] = name
        self.profile = name
        self._profile_refresh_combo()
        return review85.commit85(self,before)

    def delete_profile(self):
        if len(self.profiles) <= 1:
            messagebox.showinfo("删除角色", "至少要留一个角色")
            return
        before=review85.snapshot85(self)
        if not before:return
        old=self.profile
        names=[k for k in self.profiles if k!=old]
        affected=[k for k,v in self.plans.items() if v.get("PROFILE")==old]
        target=names[0]
        if affected and len(names)>1:
            target=simpledialog.askstring("迁移关联方案","选择接收角色（输入角色名）\n"+"、".join(names),
                                         initialvalue=target,parent=self.root)
            if target is None:return
            if target not in names:
                messagebox.showerror("删除角色","接收角色不存在")
                return
        prompt=f"删除角色「{old}」并切换到「{target}」？模板文件保留。"
        if affected:prompt+="\n以下方案将采用接收角色的定位和技能，保留各自地图和路线。\n"+"、".join(affected)
        if not messagebox.askyesno("删除角色",prompt,default="no",parent=self.root):return
        import copy
        for key in affected:
            plan=self.plans[key]
            for field in [*PROFILE_KEYS,"BODY_TAG_OFFSET","BUFFS","SKILLS","PLAT_SKILLS","GR_SKILLS"]:
                plan.pop(field,None)
                if field in self.profiles[target]:
                    plan[field]=copy.deepcopy(self.profiles[target][field])
            plan["PROFILE"]=target
        del self.profiles[old]
        self.profile=target
        self._profile_apply(self.profiles[target])
        self._profile_refresh_combo()
        self._reload_templates()
        return review85.commit85(self,before)

    # ---------------- 方案（角色参数＋地图＋模式＋定点＋接花＋技能，一键切换） ----------------
    # 这些是『这台电脑』的设定，不跟着方案走
    PLAN_EXCLUDE = {"REMOTE_HOST", "REMOTE_PORT", "REMOTE_TOKEN", "WINDOW_KEYWORD", "CAPTURE_METHOD",
                    "TOTAL_RUN_SEC", "PROFILES", "PLANS", "PLAN", "PROFILE_NAME", "CFG_VER",
                    "HOTKEY_HOME", "HOTKEY_PAUSE", "HOTKEY_STOP", "HOTKEY_REC", "HOTKEY_GRAB", "PREVIEW_FPS", "MINI_ON_START", "MINI_SHOW_LOG", "MINI_DOCK", "MINI_SHOW_VIEW", "MINI_VIEW_MODE",
                    "CLIENT_DIR", "MXD_JSON", "MXD_CLIENT", "MAP_PACK", "FOCUS_GAME_ON_START", "RUN_MODE", "ALERT_REMOTE_WINDOW"}

    def _plan_from(self, cfg):
        d = {k: v for k, v in cfg.items() if k not in self.PLAN_EXCLUDE}
        d.setdefault("MOB_SOURCE","auto")
        d.setdefault("AMMO_ENABLED",False)
        d.setdefault("AMMO_START",False)
        migrate_defaults85(d,cfg.get("CFG_VER",1))
        d["PROFILE"] = cfg.get("PROFILE") or self.profile
        return json.loads(json.dumps(d, ensure_ascii=False))       # 深拷贝

    def _plan_refresh_combo(self):
        if not hasattr(self, "cmb_plan"):
            return
        names=list(self.plans) or ["（还没有方案）"]
        self.cmb_plan["values"]=names
        if hasattr(self,"q_plan"):
            self.q_plan.configure(values=names,state="readonly" if self.plans else "disabled")
        self.v_plan.set(self.plan or ("（未选）" if self.plans else "（还没有方案）"))

    def _import_plan_files(self):
        # 启动时只提示，不信任项目目录中的外来压缩包或自动覆盖配置。
        if any(n.startswith("方案_") and n.lower().endswith((".zip", ".json"))
               for n in os.listdir(os.path.dirname(_layout.locate(os.path.join(APP_DIR,"profiles"))))):
            self.log("已发现方案文件。需导入时请在管理中选择文件并确认；不会自动解压。")

    def switch_plan(self, name):
        if name not in self.plans:
            self._plan_refresh_combo()
            return
        if self.mode == "bot" or getattr(self,"bot_obj",None) is not None:
            messagebox.showinfo("切换方案", "挂机中不能切换方案，请先停止。")
            self._plan_refresh_combo()
            return
        before=review85.snapshot85(self)
        if not before:
            self._plan_refresh_combo()
            return False
        cur=before[0]
        try:
            merged=ProfilesMixin._merge_plan85(self,name,cur)
            self.plan=name
            self._apply_loaded(merged)
            self._reload_map()
            if merged.get("MAP_JSON") and self.md is None:raise ValueError("方案引用的地图不可用")
            self._reload_templates()
            self._plan_refresh_combo()
            if hasattr(self,"_quick_mode_view"):self._quick_mode_view()
            if not review85.commit85(self,before):return False
        except (ValueError,TypeError,KeyError,OverflowError,tk.TclError,OSError) as exc:
            review85.rollback85(self,before)
            messagebox.showerror("未切换方案",str(exc),parent=self.root)
            return False
        import 配置与维护.方案管理 as plans60
        plans60.touch(self,name)
        self.log(f"📋 切换方案 · {name}（角色 {merged['PROFILE']}，地图 {merged.get('MAP_JSON')}）")
        return True

    def _merge_plan85(self,name,cur):
        from copy import deepcopy
        plan = deepcopy(self.plans[name])
        # 旧方案没有各模式自己的一套技能：照这个方案自己的共用设定补上（不要沿用切换前那个方案的）
        migrate_defaults85(plan,plan.get("CFG_VER",cur.get("CFG_VER",4)))
        for k in ("PLAT_SKILLS", "GR_SKILLS"):
            if k not in plan and "SKILLS" in plan:
                plan[k] = [dict(x) for x in plan["SKILLS"]]
        import 界面组件.操作辅助 as ease45
        role=plan.get('PROFILE') or self.profile
        if role in ease45.read(ease45.prefs()).get('shared',[]):
            plan=ease45.share(plan,cur['PROFILES'].get(role,{}))
        merged = dict(cur)
        merged.update(plan)
        for k in ("TAG_DX","TAG_DY","RECOVERY_PATH"):
            merged[k]=plan.get(k,"" if k=="RECOVERY_PATH" else 0)
        merged["MOB_SOURCE"] = plan.get("MOB_SOURCE") or "auto"
        if not plan.get("PLAT_STYLE"):
            legacy = plan.get("PATROL_STYLE")
            merged["PLAT_STYLE"] = legacy if legacy in ("anchor", "sweep", "full") else "anchor"
        merged["FLOWER_CROSS62"] = plan.get("FLOWER_CROSS62",False) is True
        import 界面组件.语音提醒 as voice_alert62
        for event,(_,_,default) in voice_alert62.OPTIONS.items():
            key=voice_alert62.key(event)
            merged[key]=plan.get(key,default)
        merged["FPS_POLICY"]=plan.get("FPS_POLICY") or ("自适应" if plan.get("PERCEPT_FPS") not in (45,60) else str(int(plan["PERCEPT_FPS"])))
        for k in ("COMBAT_BARS60","BOSS_ALERT60","FLOWER_DIGITS60"):
            merged[k]=plan.get(k,True)
        merged["MOB_ADDITIONS"] = plan.get("MOB_ADDITIONS") or "{}"
        merged["PATROL_SKIP_EMPTY_TIMED"] = bool(plan.get("PATROL_SKIP_EMPTY_TIMED",False))
        merged["DYNAMIC_SKILLS40"]=plan.get("DYNAMIC_SKILLS40") is True
        from 战斗与巡逻.巡图拾取 import policy
        merged["LOOT_POLICY85"]=policy(plan.get("LOOT_POLICY85"))
        merged["LOOT_AUTO_TIME85"]=plan.get("LOOT_AUTO_TIME85",True)
        merged["SMART_HOLD60"] = plan.get("SMART_HOLD60",{})
        merged["SMART_PATROL"] = bool(plan.get("SMART_PATROL",False))
        merged["HYBRID_LOOP85"] = bool(plan.get("HYBRID_LOOP85",False))
        merged["DENSITY_ORDER"] = bool(plan.get("DENSITY_ORDER",False))
        merged["AVOID50"]=plan.get("AVOID50",{})
        merged["FULL_PATROL_DWELLS"] = plan.get("FULL_PATROL_DWELLS", {})  # 旧方案不继承定时
        pname = plan.get("PROFILE") or self.profile
        prof = dict(cur["PROFILES"].get(pname, {}))
        prof.update(TAG_DX=merged["TAG_DX"], TAG_DY=merged["TAG_DY"])
        for k in list(PROFILE_KEYS) + ["BODY_TAG_OFFSET", "BUFFS", "SKILLS", "PLAT_SKILLS", "GR_SKILLS"]:
            if k in plan:
                prof[k] = plan[k]
        merged["PROFILES"] = dict(cur["PROFILES"])
        merged["PROFILES"][pname] = prof
        merged["PROFILE"] = pname
        return merged

    def duplicate_plan(self, selected=None, *, custom=None, activate=True):
        base=(selected or self.plan or self.profile or "当前方案")+"-副本"
        existing={name.casefold() for name in self.plans}
        if custom:
            base=custom.strip().replace("/","_").replace(chr(92),"_")
            if not base or base.casefold() in existing:return
        name=base
        i=1
        while name.casefold() in existing:
            i+=1
            name=f"{base}{i}"
        if self.mode=="bot" or getattr(self,"bot_obj",None) is not None:
            messagebox.showinfo("复制方案","请先停止挂机再复制方案。")
            return
        if selected is not None and (not activate or selected!=self.plan):
            import copy
            if selected==self.plan and not review85.snapshot85(self):return
            self.plans[name]=copy.deepcopy(self.plans[selected])
            saved=False
            try:
                saved=self.save_config(quiet=True) is not None
            finally:
                if not saved:self.plans.pop(name,None)
                self._plan_refresh_combo()
            return name if saved else selected
        previous=self.plan
        self.plan=name
        self.plans[name]={}
        saved=False
        try:
            saved=self.save_config(quiet=True) is not None
        finally:
            if not saved:
                self.plans.pop(name,None)
                self.plan=previous
            self._plan_refresh_combo()
        if saved:
            import 配置与维护.方案管理 as plans60
            plans60.touch(self,name)
        if saved:self.log(f"已复制并切换到「{name}」，原方案保留。")

    def new_plan(self, fresh_role=False):
        if self.mode=="bot" or getattr(self,"bot_obj",None) is not None:
            messagebox.showinfo("新方案","请先停止挂机再新建方案。",parent=self.root)
            return
        zh = map_name(self.md.id) if self.md else ""
        default = (f"新角色-{zh}" if fresh_role else f"{self.profile}-{zh}") if zh else ("新角色" if fresh_role else self.profile)
        name = _plan_name(self,"新方案", "方案名称（例如：龙骑-第3军营、祭司-冰雪峡谷）：", initialvalue=default,
                                      parent=self.root)
        if not name:
            return
        name = name.strip().replace("/", "_").replace("\\", "_")
        if not name:
            return
        if any(n.casefold()==name.casefold() and n!=name for n in self.plans):
            return messagebox.showerror("新方案", "已有同名方案（忽略大小写）")
        if name in self.plans and not _plan_question(self,"新方案", f"已经有「{name}」，要覆盖吗？","确认覆盖"):
            return
        if self.save_config(quiet=True) is None:          # 先把目前方案存好
            return
        before=review85.snapshot85(self)
        if not before:return
        if fresh_role:
            # 另一个角色：按键先照抄，名牌／人物／技能／增益清空要重设
            role = name.split("-")[0].strip() or name
            base = role
            i = 2
            while any(role.casefold()==n.casefold() for n in self.profiles):
                role = f"{base}{i}"
                i += 1
            d = dict(self._profile_snapshot())
            d.update(TAG_DX=0,TAG_DY=0)
            self.vars["RECOVERY_PATH"][0].set("")
            for k in ("NAMETAG_PATH", "BODY_PATH", "FEATURE_LEFT_PATH", "FEATURE_RIGHT_PATH"):
                d[k] = ""
            d["BODY_TAG_OFFSET"] = None
            d["BUFFS"], d["SKILLS"], d["PLAT_SKILLS"], d["GR_SKILLS"] = [], [], [], []
            d["PLAYER_BY_YOLO"] = False                    # 模型是用冷良训练的，新角色先用名牌
            self.profiles[role] = d
            self.profile = role
            self._profile_apply(d)
            self._reload_templates()
        self.plan = name
        self.plans[name] = {}
        cfg = self.save_config(quiet=True)                 # collect_config 会把目前设定写进这个方案
        self._plan_refresh_combo()
        if cfg is None:
            review85.rollback85(self,before)
            return
        self.log(f"📋 已建立方案「{name}」" + ("：换角色了，请到『人物定位』框名牌、『按键/技能』设技能" if fresh_role else ""))
        return cfg

    def overwrite_plan(self):
        if not self.plan or self.plan not in self.plans:
            self.new_plan()
            return
        cfg = self.save_config(quiet=True)
        if cfg is None:
            return
        self.log(f"📋 方案「{self.plan}」已更新成目前设定")

    def rename_plan(self, selected=None):
        old=self.plan if selected is None else selected
        if old not in self.plans:
            return
        name=(_plan_name(self,"改名","方案名称",initialvalue=old,parent=self.root)
              if self.root is not None else simpledialog.askstring("改名","方案名称",initialvalue=old,parent=self.root))
        if name is None or name.strip()==old:
            return old
        name=name.strip().replace("/", "_").replace("\\", "_")
        if not name or any(name.casefold()==n.casefold() for n in self.plans if n!=old):
            messagebox.showerror("改名","方案名称不能为空或与现有名称重复")
            return old
        return self._change_plan_name60(old,name)

    def delete_plan(self, selected=None):
        old=self.plan if selected is None else selected
        if old not in self.plans:return old
        text=f"确定删除方案「{old}」？（目前的设定不会变）"
        if (_plan_question(self,"删除方案",text,"删除方案",default="no") if getattr(self,"root",None) is not None
                else messagebox.askyesno("删除方案",text,default="no")):
            return self._change_plan_name60(old,None)
        return old

    def _change_plan_name60(self,old,name):
        active,previous=self.plan,self.plans
        self.plans={(name if k==old else k):v for k,v in previous.items() if name or k!=old}
        if active==old:
            self.plan=name or ""
        saved=False
        try:
            saved=self.save_config(quiet=True) is not None
        finally:
            if not saved:
                self.plan,self.plans=active,previous
            self._plan_refresh_combo()
        if not saved:
            return old
        if old in self.stars:
            self.stars.remove(old)
            if name:self.stars.add(name)
        if hasattr(self,'prefs'):
            self.prefs['recent_plans60']=[name if n==old else n for n in self.prefs.get('recent_plans60',[]) if name or n!=old]
        self.save_ui()
        return name

    # 方案包：参数＋用到的档案（名牌、人物、朝向、梯子模板图、地图、YOLO 模型）一起打成一个 zip
    PLAN_FILE_KEYS = ("NAMETAG_PATH", "BODY_PATH", "FEATURE_LEFT_PATH", "FEATURE_RIGHT_PATH",
                      "LADDER_TEMPLATE", "MAP_JSON", "YOLO_MODEL", "BUFF_FLOWER_ICON", "ALERT_SOUND")

    def _plan_files(self, data):
        """方案里用到、而且找得到的档案：{设定键: 实际路径}。"""
        out = {}
        for k, v in data.items():
            if not isinstance(v, str) or not v.strip():
                continue
            if k == "RECOVERY_PATH":
                continue
            if k not in self.PLAN_FILE_KEYS and not (k.endswith("_PATH") or k.endswith("_ICON") or k.endswith("_TEMPLATE")):
                continue
            from 配置与维护.方案保护 import BUILTIN_SOUNDS
            if k=="ALERT_SOUND" and v in BUILTIN_SOUNDS:
                continue
            p = v.strip()
            if k=="MAP_JSON":
                from 地图与寻路.地图库 import resolve_map
                p=resolve_map(APP_DIR,p)
            full = p if os.path.isabs(p) else _layout.locate(os.path.join(APP_DIR, p))
            if os.path.isfile(_layout.locate(full)):
                out[k] = full
        return out

    def export_plan(self, selected=None):
        chosen=self.plan if selected is None else selected
        """把『目前的设定』存回目前方案，连同用到的档案打包成『方案_名字.zip』。"""
        import zipfile
        if not chosen or chosen not in self.plans:
            messagebox.showinfo("导出方案", "先选一个方案（或用『管理 → 另存新方案』建一个）")
            return
        if chosen==self.plan and self.save_config(quiet=True) is None:
            return
        data = json.loads(json.dumps(self.plans[chosen], ensure_ascii=False))
        data["CFG_VER"] = 4  # 防止导入时重复迁移当前版本的手动设置
        from 配置与维护.资源安全 import export_plan_zip
        try:
            files = self._plan_files(data)
            package = export_plan_zip(APP_DIR, chosen, data, files, lambda fn:
                _plan_question(self,"导出方案", f"{fn} 已存在。校验新包后替换？","替换文件", default="no", parent=self.root))
        except Exception as exc:
            log_exception("导出方案")
            return messagebox.showerror("导出方案", f"导出失败：{exc}")
        if package:
            path,count=package
            self.log(f"已校验导出方案：{path.name}（{count} 项资源）")
            messagebox.showinfo("导出方案", f"已导出：{path}\n含 {count} 项资源，可能含个人模板，仅与可信对象共享。")

    def _install_plan_pack(self, zpath, ask=True):
        from 配置与维护.方案保护 import install
        if not ask:
            return None
        def confirm(name, count):
            if any(n.casefold()==name.casefold() and n!=name for n in self.plans):
                messagebox.showerror("导入方案","与现有方案名称仅大小写不同，请先改名。")
                return False
            action = "覆盖同名方案" if name in self.plans else "添加新方案"
            return _plan_question(self,"导入方案", f"确认{action}「{name}」并切换？共 {count} 个资源，将单独保存，不覆盖原文件。","导入并切换", parent=self.root)
        result = install(zpath, APP_DIR, self._plan_from, confirm)
        if not result:
            return None
        name, data = result
        self.plans[name] = data
        return name

    def import_plan_dialog(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(title="选择方案档", initialdir=os.path.dirname(_layout.locate(os.path.join(APP_DIR,"profiles"))),
                                          filetypes=[("方案包", "*.zip"), ("方案 json", "*.json"), ("全部", "*.*")])
        if not path:
            return
        if self.mode == "bot":
            messagebox.showinfo("导入方案", "挂机中不能导入，请先停止。")
            return
        try:
            name = self._install_plan_pack(path)
        except Exception as e:
            log_exception("导入方案")
            messagebox.showerror("导入方案", f"导入失败：{e}")
            return
        if not name:
            return
        self.log(f"📥 已导入方案：{name}")
        if name == self.plan:
            self.plan = None                              # 覆盖的是目前方案：别让切换时把旧设定存回去
        self.switch_plan(name)
