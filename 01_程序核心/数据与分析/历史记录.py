"""实测分段记录。只累加连续有效样本，保留旧版 CSV 供对照。"""
from 配置与维护 import 目录布局 as _layout
import csv
import time
from pathlib import Path
from tkinter import ttk
from collections import defaultdict

FILE = "经验分段.csv"


def sample(app, es, bot, base):
    r = es.last
    if r is None or r.exp is None:
        return
    b = app.bot_obj
    key = (str(getattr(bot,"PROFILE_NAME","")),str(getattr(app.md,"id","")),
           str(app.plan or "默认"),"全图巡逻" if bot.MODE=="platform" and bot.PATROL_STYLE=="full"
           else {"fixed":"定点挂机","platform":"平台巡逻","grab":"抢怪"}.get(bot.MODE,bot.MODE))
    if getattr(b,"journal",None):
        b.journal.gain(es.total(),es.gaps)
        if hasattr(b.journal,'experience85') and hasattr(es,'gained'):
            b.journal.experience85(es.gained,es.unconfirmed)
    rec = getattr(b,"stats",{}).get("recover",0)
    state = (es.start,key,r.t,int(es.total()),rec,es.gaps)
    prev = getattr(app,"_exp_previous",None)
    app._exp_previous = state
    if prev and prev[:2]!=state[:2]:
        flush(app,base)
    if not prev or prev[:2]!=state[:2] or r.t<=prev[2]:
        return
    dt = r.t-prev[2]
    if dt>5 or prev[5]!=es.gaps:
        return
    if getattr(app,"_exp_batch",None) and app._exp_batch[0]!=key:
        flush(app,base)
        if app._exp_batch:
            return  # Do not merge two different contexts while storage is unavailable.
    if not getattr(app,"_exp_batch",None):
        app._exp_batch = [key,0,0,0]
    row = app._exp_batch
    row[1] += dt
    row[2] += max(0,state[3]-prev[3])
    row[3] += max(0,rec-prev[4])
    if row[1]>=60:
        flush(app,base)


def flush(app,base):
    row = getattr(app,"_exp_batch",None)
    if not row:
        return
    from 配置与维护.数据补写 import submit
    if submit(_layout.locate(Path(base)/FILE),[time.strftime("%Y-%m-%d %H:%M:%S"),*row[0],round(row[1],3),*row[2:]],app.log):
        app._exp_batch=None


def rows(base,legacy=False):
    path = _layout.locate(Path(base)/("经验记录.csv" if legacy else FILE))
    if not path.exists():
        return []
    groups = defaultdict(lambda:[0,0,0])
    with path.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            try:
                key = tuple(row[k] for k in ("角色","地图","模式"))+(row.get("方案","—"),)
                values = (1,float(row["均速/h"]),0) if legacy else (float(row["采样秒"]),int(row["经验增量"]),int(row["回平台"]))
                for i,v in enumerate(values):
                    groups[key][i]+=v
            except (KeyError,ValueError,TypeError):
                continue
    out = []
    for key,(n,g,r) in groups.items():
        if n>0:
            rate = g/n if legacy else g*3600/n
            out.append((*key,str(n) if legacy else f"{n/60:.1f}",round(rate),"—" if legacy else r))
    return sorted(out,key=lambda row:-row[5])


def build(parent,app,base):
    from 地图与寻路.地图名称 import map_name
    top=ttk.Frame(parent)
    top.pack(fill="x")
    mode=ttk.Combobox(top,state="readonly",values=["有效采样对比","历史记录概览"],width=16)
    mode.current(0 if (_layout.locate(base/FILE)).exists() or getattr(app,"_exp_batch",None) else 1)
    mode.pack(side="left")
    query=ttk.Entry(top,width=19)
    query.pack(side="left",padx=6)
    hint=ttk.Label(parent,wraplength=650)
    hint.pack(anchor="w",pady=8)
    cols=("角色","地图","模式","方案","分钟","经验/h","回平台")
    tree=ttk.Treeview(parent,columns=cols,show="headings")
    for k,width in zip(cols,(70,140,78,142,58,86,58)):
        tree.heading(k,text=k)
        tree.column(k,width=width,minwidth=30,anchor="w")
    sb=ttk.Scrollbar(parent,command=tree.yview)
    sb.pack(side="right",fill="y")
    tree.configure(yscrollcommand=sb.set)
    tree.pack(fill="both",expand=True)
    def refresh(*_):
        legacy=mode.current()==1
        tree.heading("分钟",text="记录数" if legacy else "分钟")
        hint.config(text="旧表未记录方案。经验列为各次累计均速的算术平均，仅作参考。" if legacy else
                    "按采样时长加权，排除暂停及超过 5 秒的断档。回平台沿用运行计数，不能直接当作掉台次数。")
        tree.delete(*tree.get_children())
        try:
            for item in rows(base,legacy):
                role,mid,*rest=item
                label=map_name(mid) if mid.isdigit() else mid
                if query.get().strip().casefold() in (" ".join(map(str,item))+" "+str(label)).casefold():
                    tree.insert("","end",values=(role,label or mid,*rest))
        except (OSError,UnicodeError,csv.Error) as exc:
            hint.config(text=str(exc))
    def reload_data():
        flush(app,base)
        refresh()
    ttk.Button(top,text="刷新",command=reload_data).pack(side="right")
    ttk.Label(top,text="输入角色、地图或方案后回车").pack(side="left")
    mode.bind("<<ComboboxSelected>>",refresh)
    query.bind("<Return>",refresh)
    refresh()
