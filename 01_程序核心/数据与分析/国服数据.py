"""Read only CN catalog. Existing skill values are never changed at load time."""
from 配置与维护 import 目录布局 as _layout
import sys,sqlite3,math
from pathlib import Path
from contextlib import closing
from functools import lru_cache
ROOT=Path(sys.executable if getattr(sys,'frozen',False) else Path(__file__).parent).resolve().parent
DB=_layout.locate(ROOT/'国服资料库')/'国服技能.sqlite'
def connect():
    c=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True,timeout=1)
    c.row_factory=sqlite3.Row
    c.execute('pragma trusted_schema=off')
    return c

@lru_cache(maxsize=1)
def motion():
    try:
        with closing(connect()) as db:
            data=dict(db.execute("select key,value from physics where source='Map/Physics.wzjson'"))
        keys=['walkSpeed','jumpSpeed','gravityAcc','fallSpeed']
        if all(type(data.get(k)) in (int,float) and lo<=data[k]<=hi for k,(lo,hi) in zip(keys,[(50,300),(200,1200),(500,5000),(250,2000)])):
            return tuple(data[k] for k in keys)
    except sqlite3.Error: pass
    return None

@lru_cache(maxsize=30)
def flower(lv):
    if not 1<=lv<=30:return None
    try:
        with closing(connect()) as db:
            a,b,x,y,t=db.execute('select lt_x,lt_y,rb_x,rb_y,duration from levels where id=2311003 and lv=?',(lv,)).fetchone()
        if -a==x and -b==y and 32<x<1000 and 32<y<1000 and 0<t<3600:return x,y,t
    except (sqlite3.Error,TypeError,ValueError):pass
    return None

def fields(r):
    out={'name':r['name'] or str(r['id'])}
    x,y,u,v=[r[k] for k in ('lt_x','lt_y','rb_x','rb_y')]
    if None not in (x,y,u,v) and x<=u and y<=v:
        out.update(rx=max(-x,u),back=max(0,min(-x,u)),up=max(-y,0),down=max(v,0),face=x!=-u)
    if r['range_px'] and r['range_px']>0:out['rx']=r['range_px']
    if r['cooltime'] is not None and r['cooltime']>=0:out['cd']=r['cooltime']
    if r['mobs']:out['type']='群攻' if r['mobs']>1 else '单体'
    return out

jobs={'000':'初心者','100':'战士','110':'剑客','111':'勇士','112':'英雄','120':'准骑士','121':'骑士','122':'圣骑士','130':'枪战士','131':'龙骑士','132':'黑骑士','200':'魔法师','210':'火毒法师','211':'火毒巫师','212':'火毒魔导师','220':'冰雷法师','221':'冰雷巫师','222':'冰雷魔导师','230':'牧师','231':'祭司','232':'主教','300':'弓箭手','310':'猎人','311':'射手','312':'神射手','320':'弩弓手','321':'游侠','322':'箭神','400':'飞侠','410':'刺客 标飞','411':'无影人 标飞','412':'隐士 标飞','420':'侠客 刀飞','421':'独行客 刀飞','422':'侠盗 刀飞','500':'海盗','510':'拳手','511':'斗士','512':'冲锋队长','520':'火枪手','521':'大副','522':'船长'}
def job(k):
    n=int(k)
    return k+' '+jobs.get(k,'龙神' if n==2001 or 2200<=n<=2218 else '战神' if n==2000 or 2100<=n<=2112 else '骑士团' if 1000<=n<=1512 else '其他')

def picker(app):
    mode=app._sk_mode
    import tkinter as tk
    from tkinter import ttk,messagebox
    try:
        with closing(connect()) as db:
            rows=[dict(r) for r in db.execute("select s.id,s.job_file,n.name,s.source from skills s left join strings n using(id) order by s.id")]
    except sqlite3.Error as exc:
        messagebox.showerror('国服技能库',str(exc),parent=app.root);return
    w=tk.Toplevel(app.root);w.title('国服技能库   /   选择技能和实际等级');w.transient(app.root)
    w.geometry('820x'+str(min(620,max(440,w.winfo_screenheight()-100))));w.minsize(660,420)
    top=ttk.Frame(w);top.pack(fill='x',padx=14,pady=12)
    group=ttk.Combobox(top,state='readonly',values=['全部职业']+sorted({job(r['job_file']) for r in rows},key=lambda s:int(s.split()[0])),width=20)
    group.current(0);group.pack(side='left')
    ttk.Label(top,text='   搜索名称、职业或 ID  ').pack(side='left')
    entry=ttk.Entry(top);entry.pack(side='left',fill='x',expand=True)
    body=ttk.Frame(w);body.pack(fill='both',expand=True,padx=14)
    lst=tk.Listbox(body,width=34,exportselection=False,bg='#142329',fg='#e4eeee',selectbackground='#14675e',borderwidth=0)
    lst.pack(fill='y',side='left')
    sb=ttk.Scrollbar(body,command=lst.yview);sb.pack(side='left',fill='y');lst.config(yscrollcommand=sb.set)
    right=ttk.Frame(body);right.pack(fill='both',expand=True,padx=14)
    lv=ttk.Combobox(right,state='readonly',width=12);lv.pack(anchor='w')
    detail=ttk.Label(right,wraplength=410,justify='left');detail.pack(anchor='w',pady=10)
    found=[];levels={}
    labels=dict(rx='水平',up='向上',down='向下',back='身后',cd='冷却',face='有方向',type='类型')
    def render(*_):
        r=levels.get(lv.get())
        apply.config(state='normal' if r else 'disabled')
        if not r:detail.config(text='没有可用等级数据');return
        vals=fields(r)
        text=[f"{vals['name']}    ID {r['id']}",'  '.join(f'{labels[k]} {v}' for k,v in vals.items() if k in labels),
              '  '.join(f'{desc} {r[k]}' for k,desc in [('mobs','最多目标'),('duration','持续'),('speed_bonus','移速加成'),('jump_bonus','跳跃加成'),('mp','MP')] if r[k] is not None),
              r['source'],r['raw'][:220]]
        from 数据与分析.技能目录 import describe
        text.insert(2,describe(r))
        detail.config(text='\n'.join(text))
    def choose(*_):
        levels.clear()
        if lst.curselection():
            sid=found[lst.curselection()[0]]['id']
            with closing(connect()) as db:
                for r in db.execute('select d.*,s.metadata from skill_data d join skills s using(id) where id=? order by lv',(sid,)):
                    levels['Lv.'+str(r['lv'])]=dict(r)
        lv.config(values=list(levels));lv.set(next(iter(levels),''))
        render()
    def search(*_):
        q=entry.get().strip()
        found[:]=[r for r in rows if (not group.current() or job(r['job_file'])==group.get()) and q in f"{r['id']} {r['name']} {job(r['job_file'])}"]
        lst.delete(0,'end')
        for r in found:lst.insert('end',f" {r['id']}  {r['name'] or '未命名'}")
        if found:lst.selection_set(0)
        choose()
    def fill():
        app._sk_do(mode,fill_here)
    def fill_here():
        r=levels[lv.get()]
        for k,v in fields(r).items():
            if k=='face':app.sk_face.set(v)
            else:app.sk_vars[k].set(str(v))
        app._load_skill_levels((r['id'],r['lv'],fields(r)['name']))
        w.destroy()
    bottom=ttk.Frame(w);bottom.pack(fill='x',padx=14,pady=12)
    apply=ttk.Button(bottom,text='填入编辑区',command=fill);apply.pack(side='right')
    ttk.Label(bottom,text='仅填有值的参数。核对按键、类型、范围、等待和最少怪数后，再点加入或修改选取。',wraplength=510).pack(side='left')
    entry.bind('<KeyRelease>',search);group.bind('<<ComboboxSelected>>',search)
    lst.bind('<<ListboxSelect>>',choose);lv.bind('<<ComboboxSelected>>',render)
    search();entry.focus_set();w.grab_set();w.wait_window()

def update_ui(app):
    import subprocess
    from tkinter import messagebox,filedialog
    if getattr(app,'_cn_process',None) is not None:return
    if app.bot_obj is not None:
        messagebox.showinfo('更新','请先停止挂机。',parent=app.root);return
    folder=filedialog.askdirectory(parent=app.root,title='选择国服目录（包含 mxdclassic）',initialdir='D:/MXD')
    if not folder:return
    cmd=[str(ROOT/'AstraCN.exe')] if getattr(sys,'frozen',False) else [sys.executable,'-B','-X','utf8',str(ROOT/'连接与构建/国服资料构建.py')]
    try:
        DB.parent.mkdir(exist_ok=True)
        with (DB.parent/'更新.log').open('wb') as log:
            proc=app._cn_process=subprocess.Popen([*cmd,folder],cwd=ROOT,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as e:
        messagebox.showerror('更新失败',str(e),parent=app.root);return
    app.log('国服资料库正在离线更新，请等待完成后再启动挂机')
    def check():
        if proc.poll() is None:
            app.root.after(500,check);return
        app._cn_process=None
        if proc.returncode:messagebox.showerror('更新失败','未替换数据库。详见国服资料库/更新.log',parent=app.root)
        else:messagebox.showinfo('更新完成','请重启 Astra 加载物理数据。已有技能方案需要重新选择等级才会更新。',parent=app.root)
    check()
