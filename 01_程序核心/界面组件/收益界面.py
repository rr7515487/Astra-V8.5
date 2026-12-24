"""Tk UI for on-demand, isolated map comparisons."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
from types import SimpleNamespace
import queue
import threading
import tkinter as tk
from tkinter import ttk

import 配置与维护.运行会话 as astra_session
import 地图与寻路.地图库 as map_lib
import 数据与分析.收益统计 as yield60
from 界面组件.界面公共组件 import APP_DIR, C, bot


def context(a):
    root = Path(APP_DIR)
    mid = str(getattr(a.md,'id',''))
    journal = getattr(a.bot_obj,'journal',None)
    live = journal.data() if journal else None
    def val(name):
        if name in a.vars:
            return a.vars[name][0].get()
        return getattr(bot,name,'')
    skills = (a.skills if getattr(a,'_sk_mode','')=='platform'
              else getattr(a,'skills_by',{}).get('platform',[])) or []
    skills = [s for s in skills if s.get("enabled",True)]
    if live and live["key"][9:11] == ["platform","full"]:
        key = list(live['key'])
        skills = bot.SKILLS
        mid = key[0]
    else:
        live = None
        api = SimpleNamespace(**{k:val(k) for k in (
            'SPEED_PCT','JUMP_PCT','SPEED_BONUS','BASE_WALK','JUMP_V0','GRAVITY','FALL_MAX',
            'REMOTE_HOST','PLAYER_NAMETAG','JOB','PLAN')})
        api.REMOTE_HOST = val('RUN_MODE')=='双机'
        api.PROFILE_NAME,api.SKILLS,api.MODE,api.PATROL_STYLE = a.profile,skills,'platform','full'
        key = astra_session.identity(api,mid)
    raw = map_lib.resolve_map(root,val('MAP_JSON'))
    path = _layout.locate(root/raw) if raw and str(getattr(a.md,'id',''))==mid else None
    reach = max([float(s.get('rx') or 0) for s in skills] or [0])
    return root,key,path,live,max(1,reach or 120),{k:set(v) for k,v in a.avoid50.items()}


def open_panel(a,parent=None):
    parent = parent or a.root
    w = tk.Toplevel(parent)
    w.title('地图挂机收益评估')
    w.configure(bg=C['bg'])
    from 界面组件.通用控件 import tool_window
    tool_window(w,(970, 640),(815, 520),escape=True)
    header = ttk.Frame(w)
    header.pack(fill='x',padx=14,pady=12)
    title = ttk.Label(header,text='地图收益评估',font='AstraTitle')
    title.pack(side='left')
    q = tk.StringVar(w)
    ttk.Button(header,text='刷新评估',command=lambda:refresh()).pack(side='right')
    ttk.Button(header,text='当前地图',command=lambda:locate()).pack(side='right',padx=6)
    search=ttk.Entry(header,textvariable=q,width=21)
    search.pack(side='right')
    w.bind('<Control-f>',lambda e:(search.focus_set(),search.selection_range(0,'end'),'break')[-1])
    ttk.Label(header,text='名称 / ID  ').pack(side='right')
    def label(color):
        widget = tk.Label(w,bg=C['bg'],fg=C[color],anchor='w',justify='left',wraplength=925)
        widget.pack(fill='x',padx=16,pady=5)
        return widget
    tip = label('cyan')
    foot = label('muted')
    foot.pack_forget()
    foot.config(text='只读建议，不更改路线。归属经验按有效运行时间折算，跨层经验可能漏记。★ 含未结束样本。'
                '结构推荐参考同类怪、出生点、图幅、绳梯和已知远程风险，未核实等级、刷新速度及实战收益。')
    foot.pack(side='bottom',fill='x',padx=16,pady=10)
    detail = tk.Label(w,bg=C['card'],fg=C['fg'],anchor='w',justify='left',height=7,padx=12)
    detail.pack(side='bottom',fill='x',padx=14)
    box = ttk.Frame(w)
    box.pack(fill='both',expand=True,padx=14,pady=8)
    cols = ('地图 / ID','依据','归属经验/h','样本','攻击','赶路','出生点','绳梯')
    tree = ttk.Treeview(box,columns=cols,show='headings',selectmode='browse')
    bar = ttk.Scrollbar(box,command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y')
    tree.pack(fill='both',expand=True)
    for col,width in zip(cols,(245,104,105,82,65,65,64,56)):
        tree.heading(col,text=col)
        tree.column(col,width=width,minwidth=40,anchor='w' if col==cols[0] else 'center')
    state = dict(maps={},ids=[],epoch=0,seq=0,mid='',cache={})
    results = queue.Queue()

    def work(kind,token,fn):
        def run():
            try:
                results.put((kind,token,fn(),None))
            except Exception as ex:
                results.put((kind,token,None,str(ex)))
        threading.Thread(target=run,daemon=True,name='地图评估').start()

    def refresh():
        try:
            root,key,path,live,reach,avoid = context(a)
            speed = (float(key[6]),float(key[7]))
        except (ValueError,TypeError,tk.TclError) as ex:
            tip.config(text=f'请检查角色参数 · {ex}')
            return
        state.update(epoch=state['epoch']+1,mid=key[0],speed=speed,reach=reach,avoid=avoid,cache={},maps={},ids=[])
        title.config(text=f'{key[1]} · {key[3]} · {key[5]} · 范围 {reach:g}px')
        tip.config(text='正在读取本地地图库与同方案巡逻记录…')
        fill()
        def load():
            stats = yield60.summarize((_layout.locate(root/'运行分析')).glob('*.json'),key,live)
            return yield60.catalogue(root,key[0],path,stats,reach)
        work('maps',state['epoch'],load)

    def fill(*args):
        state['seq']+=1
        if tree.get_children():
            tree.delete(*tree.get_children())
        selected = None
        for mid in state['ids']:
            r=state['maps'][mid]
            name=r['name']+'  '+mid
            if q.get().strip().lower() not in name.lower():
                continue
            s=r['stats']
            tag=('实测' if r['reliable'] else '短样本' if r['rate'] else '经验不足' if s
                 else '同类怪待测' if r['overlap'] else '未测试')
            rate=f"{r['rate']/10000:.1f}万" if r['rate'] else '—'
            data=(f"{s['sec']/60:.1f}分"+('★' if s['incomplete'] else ''),
                  f"{s['attack']/s['sec']:.0%}",f"{s['travel']/s['sec']:.0%}") if s else ('—',)*3
            tree.insert('', 'end', iid=mid,values=(('● ' if mid==state['mid'] else '')+name,
                        tag,rate,*data,r['n'],r['ladders']))
            selected=selected or mid
        detail.config(text='未找到匹配地图' if not selected else '正在核对巡逻平台…')
        if selected:
            tree.selection_set(selected)
            tree.see(selected)

    def locate():
        q.set('')
        mid=state['mid']
        if mid and tree.exists(mid):
            tree.selection_set(mid)
            tree.see(mid)

    def select(event):
        if not tree.selection():
            return
        state['seq']+=1
        seq=state['seq']
        mid=tree.selection()[0]
        row=state['maps'][mid]
        reach,speed,avoid=state['reach'],state['speed'],state['avoid'].get(mid,set())
        if mid in state['cache']:
            detail.config(text=state['cache'][mid])
            return
        detail.config(text='计算平台覆盖与往返路径…')
        def compute():
            route,rows=yield60.routes(row,reach,avoid,speed)
            lines=[f"{row['name']}   ·   {row['w']} × {row['h']}   ·   同类怪出生点 {row['overlap']:.0%}"]
            if row["rope_risk"]:
                lines[0]+='   ·   远程索敌风险，优先单层试刷'
            s=row['stats']
            if s and s['attempts']:
                prefix='估算' if s['estimated'] else ''
                lines.append(f"寻路失败 {s['misses']}/{s['attempts']}  ·  失败耗时{prefix} {s['loss']:.1f} 秒  ·  表内经验未扣减")
            if not route:
                return '\n'.join(lines)+'\n没有符合条件的出生平台'
            lines.append(('建议循环   ' if len(route)>1 else '建议单层试刷   ')+
                         ' → '.join('P'+str(p) for p in route+(route[:1] if len(route)>1 else [])))
            for pid in route:
                _,n,c,t,xp,atk=rows[pid]
                sample = f'驻留 {t:.0f}秒   归属经验 +{xp:,.0f}   攻击 {atk/t:.0%}' if t else '暂无实测'
                lines.append(f'P{pid}    出生点 {n}    范围内最多 {c} 点    {sample}')
            lines.append('按出生点和驻留表现筛选，使用基础移动能力检查路线。实际落点仍需验证。')
            return '\n'.join(lines)
        def start():
            if seq==state['seq']:
                work('route',(seq,mid),compute)
        w.after(140,start)

    def poll():
        while not results.empty():
            kind,token,value,error=results.get_nowait()
            if kind=='maps' and token==state['epoch']:
                if error:
                    tip.config(text='评估失败 · '+error)
                    continue
                ids=yield60.order(value)
                state.update(maps=value,ids=ids)
                best=next((value[m]['name'] for m in ids if value[m]['reliable']), '暂无满10分钟样本')
                trial=next((value[m]['name'] for m in ids if m!=state['mid'] and
                            value[m]['overlap'] and not value[m]['stats']), '暂无同类怪候选')
                tip.config(text=f'综合推荐（含失败成本）   {best}      建议试跑   {trial}      共 {len(ids)} 张 · 选地图查看平台')
                fill()
                if state['mid'] and tree.exists(state['mid']):
                    locate()
            elif kind=='route' and token[0]==state['seq']:
                if not error:
                    state['cache'][token[1]]=value
                detail.config(text=value if not error else '平台分析失败 · '+error)
        w.after(100,poll)

    tree.bind('<<TreeviewSelect>>',select)
    q.trace_add('write',fill)
    refresh()
    poll()
    return w


def smoke(a,root):
    import time
    from 离线验证.界面交互检查 import _widgets40
    menu=next(m for m in a.more_tools.winfo_children() if isinstance(m,tk.Menu))
    idx=next(i for i in range(menu.index('end')+1) if menu.type(i)=='command' and
             menu.entrycget(i,'label')=='地图挂机收益评估')
    menu.invoke(idx)
    w=next(t for t in root.winfo_children() if isinstance(t,tk.Toplevel) and t.title()=='地图挂机收益评估')
    w.withdraw()
    widgets=list(_widgets40(w))
    tree=next(t for t in widgets if isinstance(t,ttk.Treeview))
    def wait(fn):
        start=time.monotonic()
        while not fn():
            root.update()
            time.sleep(.015)
            if time.monotonic()-start>15:
                raise AssertionError([t.cget('text') for t in widgets if isinstance(t,tk.Label)])
    wait(lambda:len(tree.get_children())>1)
    entry=next(t for t in widgets if isinstance(t,ttk.Entry))
    target='200010200' if tree.exists('200010200') else str(a.md.id)
    entry.insert(0,target)
    assert tree.get_children()==(target,)
    wait(lambda:any('建议' in t.cget('text') and '出生点' in t.cget('text') and '同类怪出生点' in t.cget('text') for t in widgets if isinstance(t,tk.Label)))
    for text in ('刷新评估','当前地图'):
        next(t for t in widgets if isinstance(t,ttk.Button) and t.cget('text')==text).invoke()
        wait(lambda:bool(tree.get_children()))
    assert tree.selection()==(str(a.md.id),)
    w.destroy()
    root.update()
