# -*- coding: utf-8 -*-
"""攻击技能清单、增益技能（从 主窗口与设置/主窗口.py 拆出来的 App 方法）。"""
from 界面组件.界面公共组件 import *  # noqa: F401,F403


def _wait_label85(value):
    """仅格式化旧记录，不将显示值写回技能。"""
    if value is None or isinstance(value, str) and not value.strip():
        return "未设置"
    try:
        return f"{float(value):g}s"
    except (TypeError, ValueError, OverflowError):
        return "格式异常"


class SkillsMixin:

    # ---------------- 增益技能 ----------------
    def _buff_refresh(self, sel=None):
        self.lst_buffs.delete(0, tk.END)
        for b in self.buffs:
            self.lst_buffs.insert(tk.END, f"{b.get('name') or '(未命名)'}　按 {b['key']}　每 {b['every']:g} 秒　每轮 {b.get('count', 1)} 次")
        if sel is not None and 0 <= sel < len(self.buffs):
            self.lst_buffs.selection_set(sel)

    def _buff_form(self):
        key = self.v_bf_key.get().strip()
        if not key:
            raise ValueError("请选按键")
        every = float(self.v_bf_every.get())
        if every < 5:
            raise ValueError("秒数至少 5 秒")
        try:
            count = int(self.v_bf_count.get())
        except ValueError:
            count = 0
        if not 1 <= count <= 10:
            raise ValueError("次数请填 1 到 10 的整数")
        return {"name": self.v_bf_name.get().strip(), "key": key, "every": every, "count": count}

    def _buff_add(self):
        try:
            self.buffs.append(self._buff_form())
        except ValueError as e:
            self.log(f"⚠ 增益技能：{e}")
            return
        self._buff_refresh(len(self.buffs) - 1)

    def _buff_update(self):
        s_ = self.lst_buffs.curselection()
        if not s_:
            return
        try:
            self.buffs[s_[0]].update(self._buff_form())
        except ValueError as e:
            self.log(f"⚠ 增益技能：{e}")
            return
        self._buff_refresh(s_[0])

    def _buff_delete(self):
        s_ = self.lst_buffs.curselection()
        if s_:
            del self.buffs[s_[0]]
            self._buff_refresh()

    def _buff_selected(self, _e=None):
        s_ = self.lst_buffs.curselection()
        if s_:
            b = self.buffs[s_[0]]
            self.v_bf_name.set(b.get("name", ""))
            self.v_bf_key.set(b["key"])
            self.v_bf_count.set(str(b.get("count", 1)))
            self.v_bf_every.set(f"{b['every']:g}")

    # ---------------- 攻击技能清单 ----------------
    def _skill_refresh(self, sel=None):
        self.lst_skills.delete(0, tk.END)
        for i, k in enumerate(self.skills, 1):
            t = SKILL_TYPES_ZH.get(k.get("type"), k.get("type"))
            rx, back, up, down, face = bot.skill_box(dict(k, back=k.get("back", bot.SKILL_BACK)))
            if not k.get("enabled",True):t="停用 · "+t
            if k.get("cn_lv"):t+=f" Lv.{k['cn_lv']}"
            rx -= bot.SKILL_MOB_MARGIN
            rng = (f"前 {rx:g}　上 {up:g} 下 {down:g}" if face else f"左右 {rx:g}　上 {up:g} 下 {down:g}")
            if k.get("type")=="teleport":
                self.lst_skills.insert(tk.END, f"{i}. 瞬移 [{k.get('key')}]　位移 {k.get('rx')}px · 移动专用")
                continue
            if k.get("recoil"):
                r=k["recoil"]
                rng+=f"　激退射击 [{r['key']}] {r['rx']}px"
            self.lst_skills.insert(tk.END, f"{i}. {k.get('name') or '(未命名)'}　[{k.get('key') or '未设按键'}]　{t}　"
                                           f"{rng}　≥{k.get('min')}只"
                                           + (f"　冷却 {k.get('cd'):g}s" if k.get("cd") else "")
                                           + f"　等 {_wait_label85(k.get('wait'))}")
        if sel is not None and 0 <= sel < len(self.skills):
            self.lst_skills.selection_set(sel)
            self._skill_selected()
        else:
            self._load_skill_levels(None)
        self._simple_state()

    def _simple_state(self):
        """技能清单有内容时，简易模式的栏位变灰（不会用到）。"""
        if not hasattr(self, "simple_frame"):
            return
        on = not self.skills
        self.lbl_simple.config(text="" if on else f"目前用的是上面的技能清单（{len(self.skills)} 招），这一区不会用到。"
                                                  "清空技能清单就会改回用这里。")

        def walk(w):
            for c in w.winfo_children():
                try:
                    if c.winfo_class() in ("TButton",) and "转成技能清单" in str(c.cget("text")):
                        continue
                    c.configure(state="normal" if on else "disabled")
                except Exception:
                    pass
                walk(c)
        walk(self.simple_frame)

    def _skills_from_simple(self):
        pre = self._sk_pre() if hasattr(self, "_sk_pre") else ""
        g = lambda k: self.vars[pre + k][0].get()
        new = []
        try:
            if g("KEY_ATTACK"):
                new.append({"name": "主技能", "key": g("KEY_ATTACK"), "type": "aoe", "rx": float(g("ATTACK_RANGE_X")),
                            "ry": float(g("ATTACK_RANGE_Y")), "up": float(g("ATTACK_RANGE_UP") or g("ATTACK_RANGE_Y")),
                            "down": float(g("ATTACK_RANGE_DOWN") or g("ATTACK_RANGE_Y")),
                            "min": int(g("ATTACK_MIN_MOBS")), "cd": 0,
                            "wait": float(g("ATTACK_INTERVAL")) + float(g("ATTACK_STUN")),
                            "face": bool(g("ATTACK_DIRECTIONAL"))})
            if g("KEY_SKILL2"):
                new.append({"name": "副技能", "key": g("KEY_SKILL2"), "type": "single",
                            "rx": float(g("FIGHT_RANGE")) if pre + "FIGHT_RANGE" in self.vars else 150.0,
                            "ry": float(g("FIGHT_Y_RANGE")) if pre + "FIGHT_Y_RANGE" in self.vars else 60.0,
                            "min": 1, "cd": 0, "wait": float(g("SKILL2_INTERVAL")), "face": True})
        except (tk.TclError, ValueError) as e:
            self.log(f"⚠ 转换失败：{e}")
            return
        if not new:
            self.log("⚠ 主技能、副技能都没设按键，没有东西可以转")
            return
        if self.skills and not messagebox.askyesno("技能清单", "技能清单已经有内容，要加在最后面吗？"):
            return
        self.skills.extend(new)
        self._skill_refresh()
        self.log(f"⇩ 已把 {len(new)} 个技能转进技能清单，记得保存")

    def _load_skill_levels(self, ref):
        from contextlib import closing
        import sqlite3
        import 数据与分析.国服数据 as cn_data
        ed = self._sk_ed[self._sk_mode]
        ed["cn"] = ref
        box = ed.get("level")
        if box is None:
            return
        rows = {}
        if ref:
            try:
                with closing(cn_data.connect()) as db:
                    rows = {f"Lv.{r['lv']}":dict(r) for r in db.execute(
                        "SELECT * FROM skill_data WHERE id=? ORDER BY lv", (ref[0],))}
            except sqlite3.Error as exc:
                self.log(f"技能等级读取失败 {exc}")
        ed["levels"] = rows
        box.configure(values=list(rows), state="readonly" if rows else "disabled")
        box.set(f"Lv.{ref[1]}" if ref else "")

    def _change_skill_level(self):
        from 数据与分析.国服数据 import fields
        ed = self._sk_ed[self._sk_mode]
        row = ed["levels"].get(ed["level"].get())
        ref = ed.get("cn")
        if not ref or not row or row["id"] != int(ref[0]):
            return
        if self.sk_vars["name"].get().strip() != ref[2]:
            ed["level"].set(f"Lv.{ref[1]}")
            self.log("名称已改动，请从国服技能库重新选择技能。")
            return
        for key,value in fields(row).items():
            if key == "face":
                self.sk_face.set(value)
            elif key != "name":
                self.sk_vars[key].set(str(value))
        ed["cn"] = (row["id"],row["lv"],ref[2])
        self.log(f"{ref[2]} Lv.{row['lv']} 已填入对应参数，请点「修改选取」后保存设置。")

    def _skill_form(self):
        v = {k: x.get().strip() for k, x in self.sk_vars.items()}
        try:
            up, down = float(v["up"]), float(v["down"])
            ref=self._sk_ed[self._sk_mode].get("cn")
            info={"cn_id":ref[0],"cn_lv":ref[1]} if ref and ref[2]==v["name"] else {}
            return {**info,"name": v["name"], "key": v["key"],
                    "type": {"群攻": "aoe", "单体": "single", "控场": "control", "瞬移": "teleport"}.get(v["type"], "aoe"),
                    "rx": float(v["rx"]), "ry": max(up, down), "up": up, "down": down,
                    "back": float(v["back"] or 0),
                    "min": int(float(v["min"])),
                    "cd": float(v["cd"] or 0), "wait": float(v["wait"] or 0.7), "face": bool(self.sk_face.get())}
        except ValueError:
            raise ValueError("范围、怪数、秒数要填数字")

    def _skill_add(self):
        try:
            self.skills.append(self._skill_form())
        except ValueError as e:
            self.log(f"⚠ 技能清单：{e}")
            return
        self._skill_refresh(len(self.skills) - 1)

    def _skill_update(self):
        s_ = self.lst_skills.curselection()
        if not s_:
            return
        try:
            old = self.skills[s_[0]]
            new = self._skill_form()
            if old.get("name") == new["name"] and old.get("type")==new["type"]:
                new = {**old, **new}
            if old.get("enabled") is False:new["enabled"]=False
            self.skills[s_[0]] = new
        except ValueError as e:
            self.log(f"⚠ 技能清单：{e}")
            return
        self._skill_refresh(s_[0])

    def _skill_delete(self):
        s_ = self.lst_skills.curselection()
        if s_:
            del self.skills[s_[0]]
            self._skill_refresh()

    def _skill_move(self, d):
        s_ = self.lst_skills.curselection()
        if not s_:
            return
        i, j = s_[0], s_[0] + d
        if 0 <= j < len(self.skills):
            self.skills[i], self.skills[j] = self.skills[j], self.skills[i]
            self._skill_refresh(j)

    def _skill_selected(self, _e=None):
        s_ = self.lst_skills.curselection()
        if not s_:
            return
        k = self.skills[s_[0]]
        self._load_skill_levels((k["cn_id"],k["cn_lv"],k.get("name")) if k.get("cn_id") and k.get("cn_lv") else None)
        full = dict(k)
        full.setdefault("up", k.get("ry", 60))
        full.setdefault("down", k.get("ry", 60))
        full.setdefault("back", bot.SKILL_BACK)
        for key in ("name", "key", "rx", "up", "down", "back", "min", "cd", "wait"):
            val = full.get(key, "")
            if val is None:
                val = ""
            self.sk_vars[key].set(f"{val:g}" if isinstance(val, (float, int)) and not isinstance(val, bool) else str(val))
        self.sk_vars["type"].set(SKILL_TYPES_ZH.get(k.get("type"), "群攻"))
        self.sk_face.set(bool(k.get("face", True)))

    def _skill_preset(self, job):
        from 战斗与巡逻.升级技能 import ROLES
        if job in ROLES:
            bindings = "，".join(sk["key"].upper()+" "+sk["name"] for sk in SKILL_PRESETS[job])
            if not messagebox.askyesno("练级预设", f"{job}\n{bindings}\n范围和间隔为估值，请确认技能已学、游戏键位一致。\n替换当前模式的攻击清单并更新职业显示？"):
                return
        elif self.skills and not messagebox.askyesno("职业预设", f"用『{job}』的预设取代目前的技能清单？"):
            return
        self.skills = [dict(x) for x in SKILL_PRESETS[job]]
        self.save_ui("job:"+str(self.profile),ROLES.get(job, str(job)[:10]))
        self._skill_refresh()
        if job in ROLES:
            hint = "；可在职业预设 → 远程走位设置位移键" if getattr(self,"_sk_mode","")=="platform" and self.skills[-1].get("advanced") else ""
            self.log(f"已载入『{job}』 {bindings}。请核对补给、增益和跳跃键{hint}，再保存设置。")
            return
        self.log(f"📥 已载入『{job}』技能预设：请替每个技能选好按键（选取 → 改按键 → 修改选取），再保存")

    def _ranged_move(self):
        primary = next((s for s in self.skills if s.get("advanced") and s.get("type")=="single"), None)
        if not primary or primary.get("ranged") not in ("mage","gun"):
            messagebox.showinfo("远程走位","请先选择火毒练级或火枪练级的二转、三转预设。")
            return
        mage = primary["ranged"]=="mage"
        name = "瞬移" if mage else "激退射击"
        prev = next((s for s in self.skills if s.get("type")=="teleport"),{}) if mage else primary.get("recoil",{})
        key = simpledialog.askstring(name, "只填写已学技能。输入游戏按键，留空关闭，取消保留原设置。"+(
            "瞬移同时供跨平台寻路使用。" if mage else "请先测量后退距离，靠近平台边缘禁用。"),
            initialvalue=prev.get("key",""),parent=self.root)
        if key is None:
            return
        key=key.strip().lower()
        if key:
            reserved={self.vars[k][0].get().strip().lower() if k in self.vars else getattr(bot,k,"") for k in ("KEY_JUMP","KEY_PICKUP")}
            if key in reserved or key not in KEY_CHOICES or any(s.get("key")==key and s.get("type")!="teleport" for s in self.skills):
                messagebox.showwarning(name,"请选择有效按键，并避开跳跃、拾取和已有攻击键。")
                return
            dist=simpledialog.askinteger(name,"实际水平位移距离（游戏像素），请按技能等级调整",parent=self.root,
                initialvalue=int(prev.get("rx") or 130), minvalue=40,maxvalue=400)
            if dist is None:
                return
        if mage:
            self.skills[:]=[s for s in self.skills if s.get("type")!="teleport"]
            if key:
                self.skills.append(dict(name=name,key=key,type="teleport",rx=dist,ry=0,up=0,down=0,
                                        back=0,min=1,cd=0,wait=0.35,face=True))
        else:
            primary.pop("recoil",None)
            if key:
                primary["recoil"]=dict(key=key,rx=dist)
        self._skill_refresh()
        self.log(name+(" "+key.upper()+" "+str(dist)+"px" if key else "已关闭")+"，请保存设置")
