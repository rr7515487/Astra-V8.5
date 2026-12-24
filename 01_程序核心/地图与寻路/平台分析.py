"""Full patrol only. A role never adds an unselected destination."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import json

FILE=_layout.locate(Path(__file__).resolve().parents[1].joinpath('平台用途63.json'))
ROLES=('普通','主平台','辅助','通行','禁入')

def load(md):
    sky=str(getattr(md,'id',''))=='200010300'
    try:
        data=json.loads(FILE.read_text(encoding='utf8')).get(str(getattr(md,"id","")),{})
    except FileNotFoundError:
        data={}
    result={}
    for p in md.platforms:
        default=('主平台' if p.id==1 else '辅助' if p.id in (6,7) else '通行' if p.id in (2,3,4,5) else '禁入') if sky else '普通'
        role,pad=data.get(str(p.id),(default,84 if default=='辅助' else 0))
        if role not in ROLES or type(pad)!=int or not 0<=pad<=500:
            raise ValueError(f'P{p.id} 平台用途或安全距离无效')
        result[p.id]=(role,pad)
    return result

def role(md,pid):
    return getattr(md,'roles63',{}).get(pid,('普通',0))[0]

def transit(md,pid):
    return role(md,pid) in ('通行','禁入')

def station(md,pid):
    return not transit(md,pid) and pid not in getattr(md,"avoid50",())

def stops(md,route,times):
    if len(route)!=len(times):raise ValueError("站点与计时数量不符")
    pairs=[(pid,t) for pid,t in zip(route,times) if station(md,pid)]
    return [i for i,_ in pairs],[t for _,t in pairs]

def inner(md,p,safe):
    pad=getattr(md,'roles63',{}).get(p.id,(None,0))[1]
    if not pad:return safe
    pad=min(pad,max(0,(p.x_max-p.x_min)/2-4))
    a,b=safe or (p.x_min,p.x_max)
    lo,hi=max(a,p.x_min+pad),min(b,p.x_max-pad)
    return (lo,hi) if lo<=hi else safe

def drop65(md,st,dest,lo,hi,valid):
    if role(md,st.pid)!='辅助' or role(md,dest)!='主平台':return
    x=getattr(st,'x_raw',None)
    if x is None or not st.ok or st.on_ladder or not getattr(st,'scroll_trusted',False):return
    if lo+16<=x<=hi-16 and valid(x):return x

def step_jump(md,st,dest,direction,edge):
    # Only the two adjacent, inward jumps on Sky Stairway II.
    if str(getattr(md,'id',''))!='200010300' or edge is None:return False
    if not st.ok or st.on_ladder or not getattr(st,'scroll_trusted',True):return False
    if (st.pid,dest,direction) not in ((5,7,'left'),(3,6,'left')):return False
    if role(md,st.pid)!='通行' or role(md,dest)!='辅助':return False
    if dest in getattr(md,'avoid50',()):return False
    x=getattr(st,'x_raw',st.x)
    return (x is not None and st.platform is not None and
            st.platform.x_min<=x<=st.platform.x_max and
            0<=(edge-x)*(1 if direction=='right' else -1)<=92)

def preview(md):
    from copy import copy
    temp=copy(md)
    import 地图与寻路.地图导航规则 as atlas85
    rules = atlas85.read(md)
    if any(rules.values()):
        temp.atlas85 = rules
    temp.roles63=load(md)
    temp.avoid50=set(getattr(md,'avoid50',()))|{i for i,(r,_) in temp.roles63.items() if r=='禁入'}
    return temp

def edit(app):
    import tkinter as tk
    from tkinter import ttk,messagebox
    from 配置与维护.运行会话 import atomic
    md=getattr(app,'md',None)
    if not md:return messagebox.showinfo('平台用途','请先加载地图')
    roles=load(md)
    win=tk.Toplevel(app.root)
    win.title('全图巡逻 · 平台用途')
    ttk.Label(win,text='仅作用于全图巡逻，保存后下次启动挂机生效。\n通行台阶不设战斗站，禁入平台不参与寻路。\n智能巡逻须把主平台和辅助平台加入路线。').pack(padx=14,pady=10)
    table=tk.Listbox(win,width=46,height=13,exportselection=False)
    table.pack(fill='both',expand=True)
    ids=sorted(roles)
    def refresh(i):
        table.delete(0,'end')
        for pid in ids:
            r,n=roles[pid]
            table.insert('end',f'P{pid}    {r}    两侧留边 {n}px')
        table.selection_set(i)
        table.see(i)
    row=ttk.Frame(win)
    row.pack(pady=8)
    choice=ttk.Combobox(row,values=ROLES,state='readonly',width=8)
    choice.pack(side='left')
    ttk.Label(row,text=' 留边 px ').pack(side='left')
    entry=ttk.Entry(row,width=6)
    entry.pack(side='left')
    def select(event=None):
        if not table.curselection():return
        r,n=roles[ids[table.curselection()[0]]]
        choice.set(r)
        entry.delete(0,'end')
        entry.insert(0,str(n))
    def save():
        if not table.curselection():return
        i=table.curselection()[0]
        try:
            pad=int(entry.get())
            if not 0<=pad<=500:raise ValueError
        except ValueError:
            return messagebox.showerror('留边','请输入 0 到 500 的整数',parent=win)
        data=json.loads(FILE.read_text(encoding='utf8')) if FILE.exists() else {}
        updated=dict(roles)
        updated[ids[i]]=(choice.get(),pad)
        data[str(md.id)]=updated
        atomic(FILE,data)
        roles.update(updated)
        app._preview_signature=None
        app._full_route_draw()
        refresh(i)
    ttk.Button(row,text='保存本平台',command=save).pack(side='left',padx=6)
    table.bind('<<ListboxSelect>>',select)
    if ids:
        refresh(0)
        select()

