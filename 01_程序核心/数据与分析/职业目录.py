"""国服怀旧职业目录：只有展示名称与职业分支，不定义技能或运行参数。"""
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox

# These stable identifiers belong to this UI, not the game's internal identifiers.
BRANCHES=(
    ("warrior","战士",(
        ("blade","剑客","勇士"),("guard","准骑士","骑士"),("spear","枪战士","龙骑士"))),
    ("mage","魔法师",(
        ("fire","火毒法师","火毒巫师"),("ice","冰雷法师","冰雷巫师"),("holy","牧师","祭司"))),
    ("archer","弓箭手",(
        ("bow","猎人","射手"),("crossbow","弩弓手","游侠"))),
    ("rogue","飞侠",(
        ("star","刺客","无影人"),("dagger","侠客","独行客"))),
    ("pirate","海盗",(
        ("fist","拳手","斗士"),("gun","火枪手","大副"))),
)
STAGES=("未转职","一转","二转","三转")
CUSTOM="自定义 / 留空"
STARTER="初心者（未转职）"


@dataclass(frozen=True)
class Job:
    key:str
    family:str
    rank:int
    name:str
    path:tuple

    @property
    def display(self):
        return STARTER if self.rank==0 else self.name

    @property
    def label(self):
        if self.rank==0:return STARTER
        if self.rank==3:return "三转 · "+self.name+"（"+self.path[1]+"）"
        return STAGES[self.rank]+" · "+self.name


def catalog():
    yield Job("cn.novice","未转职",0,"初心者",("初心者",))
    for base,first,branches in BRANCHES:
        yield Job("cn."+base+".1",first,1,first,(first,))
        for kind,second,third in branches:
            prefix="cn."+base+"."+kind
            path=(first,second,third)
            yield Job(prefix+".2",first,2,second,path)
            yield Job(prefix+".3",first,3,third,path)


JOBS=tuple(catalog())
BY_ID={j.key:j for j in JOBS}
GROUPS=("未转职",)+tuple(first for _,first,_ in BRANCHES)


def family_label(name):
    return "魔法师（法师）" if name=="魔法师" else name


def named_job(value):
    # Never guess a rank from a shorthand shared by multiple stages.
    value=(value or "").strip()
    if value=="法师":value="魔法师"
    return next((j for j in JOBS if value in (j.name,j.display)),None)


def infer_name(profile):
    candidate=str(profile).split("-")[0].strip()
    matches=[j for j in JOBS if candidate.startswith(j.name)]
    return max(matches,key=lambda job:len(job.name)).display if matches else ""


def add_menu(menu,choose,colors):
    style=dict(tearoff=0,bg=colors["card"],fg=colors["fg"],activebackground=colors["blue"])
    root=tk.Menu(menu,**style)
    for group in GROUPS:
        branch=tk.Menu(root,**style) if group!="未转职" else root
        for job in JOBS:
            if job.family==group:
                branch.add_command(label=job.label,command=lambda key=job.key:choose(key))
        if branch is not root:root.add_cascade(label=family_label(group),menu=branch)
    root.add_separator()
    root.add_command(label="自定义职业显示…",command=lambda:choose("custom"))
    menu.add_cascade(label="国服怀旧 · 仅职业显示",menu=root)
    menu.add_separator()
    return root


class Editor(ttk.Frame):
    def __init__(self,master,current="",initial=None):
        super().__init__(master,padding=10)
        self.columnconfigure(1,weight=1)
        selected=BY_ID.get(initial) if initial else named_job(current)
        self.family=ttk.Combobox(self,state="readonly",width=28,values=tuple(map(family_label,GROUPS))+(CUSTOM,))
        self.stage=ttk.Combobox(self,state="readonly",width=28)
        self.path=tk.StringVar(master=self)
        self.name=tk.StringVar(master=self)
        self.entry=ttk.Entry(self,width=30,textvariable=self.name)
        ttk.Label(self,text="国服怀旧   /   5 系 · 12 分支",font=("Microsoft YaHei UI",11,"bold")).grid(
            row=0,column=0,columnspan=2,sticky="w",pady=(0,4))
        ttk.Label(self,text="原职业标签："+(current or "未设置（按角色名推断）"),wraplength=340).grid(
            row=1,column=0,columnspan=2,sticky="w",pady=(0,9))
        for row,(title,widget) in enumerate((("职业系",self.family),("阶段",self.stage),
                ("分支",ttk.Label(self,textvariable=self.path,wraplength=300)),("显示名",self.entry)),start=2):
            ttk.Label(self,text=title).grid(row=row,column=0,sticky="w",padx=(0,12),pady=4)
            widget.grid(row=row,column=1,sticky="ew",pady=4)
        ttk.Label(self,text="仅更新当前角色的职业显示。可手填 10 字以内的标签，留空恢复自动显示。不会替换技能、键位或方案。",wraplength=340,justify="left").grid(
            row=6,column=0,columnspan=2,sticky="w",pady=(8,2))
        self.family.bind("<<ComboboxSelected>>",self._choose_family)
        self.stage.bind("<<ComboboxSelected>>",self._choose_stage)
        self.family.current(GROUPS.index(selected.family) if selected else len(GROUPS))
        self._choose_family(job=selected)
        if initial is None:self.name.set(current)

    def _choose_family(self,event=None,job=None):
        i=self.family.current()
        self.items=tuple(j for j in JOBS if i<len(GROUPS) and i>=0 and j.family==GROUPS[i])
        self.stage.configure(values=tuple(j.label for j in self.items),state="readonly" if self.items else "disabled")
        if self.items:
            self.stage.current(self.items.index(job) if job in self.items else 0)
        else:
            self.stage.set("")
        self._choose_stage()

    def _choose_stage(self,event=None):
        i=self.stage.current()
        self.job=self.items[i] if 0<=i<len(self.items) else None
        self.name.set(self.job.display if self.job else "")
        self.path.set(" → ".join(self.job.path) if self.job else "自定义显示，不指定转职阶段")


class JobDialog(simpledialog.Dialog):
    def __init__(self,parent,current,initial):
        self.old=current
        self.initial=initial
        super().__init__(parent,"国服怀旧 · 职业显示")

    def body(self,master):
        self.editor=Editor(master,self.old,self.initial)
        self.editor.pack(fill="both",expand=True)
        return self.editor.entry

    def buttonbox(self):
        box=ttk.Frame(self,padding=(12,0,12,12))
        ttk.Button(box,text="取消",command=self.cancel).pack(side="right")
        ttk.Button(box,text="仅更新职业显示",command=self.ok).pack(side="right",padx=6)
        box.pack(fill="x")
        self.bind("<Escape>",self.cancel)

    def validate(self):
        value=self.editor.name.get().strip()
        if len(value)>10 or any(ord(c)<32 for c in value):
            messagebox.showerror("职业显示","请输入 10 字以内的单行标签。",parent=self)
            return False
        return True

    def apply(self):
        self.result=self.editor.name.get().strip()


def choose(parent,current,initial=None):
    return JobDialog(parent,current,initial).result
