"""Offline comparison of compatible runs and time-aligned journal / recording evidence."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
from bisect import bisect_left
import json
import math
import tkinter as tk
from tkinter import ttk
from 数据与分析.运行报告 import feedback_lines

def conditions(a):
    k=a.get('key') or []
    if len(k)<13 or 'conditions85' not in a:return None
    return (tuple(k),a['conditions85'])

def previous(root,d):
    target=conditions(d)
    if not target:return
    for p in sorted(root.glob('*.json'),reverse=True)[:120]:
        if p.stem>=d['id']:continue
        try:
            if p.stat().st_size>4000000:continue
            row=json.loads(p.read_text(encoding='utf8'))
            if (isinstance(row,dict) and row.get('done') and row.get('seconds',0)>=30
                    and conditions(row)==target and row.get('xp85',{}).get('samples',0)>=2):
                return row
        except (OSError,TypeError,ValueError,AttributeError):continue

def metrics(d):
    t=d.get('times',{})
    elapsed=d.get('seconds',0)
    xp=d.get('xp85',{})
    c=d.get('counts',{})
    f=d.get('flowers',{})
    present=f.get('有花秒',0)
    valid=present+f.get('无花秒',0)
    n=c.get('到达',0)+c.get('未到达',0)
    def pct(x,total):
        return f'{x/total:.1%}' if total>0 else '—'
    def duration(*names):
        return f"{sum(t.get(k,0) for k in names):.1f} 秒"
    rate='样本不足'
    if elapsed>=30 and xp.get('samples',0)>=2 and not xp.get('reset'):
        rate=f"{xp['confirmed']*3600/elapsed:,.0f}"
    active=sum(v for k,v in t.items() if k not in ('暂停或中断','只看不按'))
    trips=list((d.get('transfers') or {}).values())
    arrivals=sum(r.get('到达',0) for r in trips)
    total=sum(r.get(k,0) for r in trips for k in ('到达','未到达','中断','到达未复核'))
    return {'样本时长':f'{elapsed:.1f} 秒','确认经验 / 小时':rate,
            '补算经验（另列）':str(xp.get('extra','—')),
            '攻击按键':duration('攻击'),'赶路':duration('移动','寻路'),
            '观察 / 等待':duration('观察'),'定位异常':duration('定位异常'),
            '接花覆盖（可判定时段）':pct(present,valid),
            '可判定花状态':f'{valid:.1f} 秒','寻路到达率':pct(c.get('到达',0),n),
            '攻击占有效采样':pct(t.get('攻击',0),active),
            '观察占有效采样':pct(t.get('观察',0),active),
            '整程到达（含中断）':pct(arrivals,total),
            '暂停或中断':duration('暂停或中断')}

def recording(folder,stamp):
    if not stamp:return
    for f in sorted(folder.glob('*.mp4.patrol.json'),reverse=True)[:80]:
        try:
            if f.stat().st_size>12_000_000:continue
            data=json.loads(f.read_text(encoding='utf8'))
            times=data.get('wall_ms85',[])
            if not times or not times[0]<=stamp<=times[-1]:continue
            pos=bisect_left(times,stamp)
            if pos and stamp-times[pos-1]<times[pos]-stamp:pos-=1
            movie=f.with_suffix('').with_suffix('')
            if movie.exists() and abs(times[pos]-stamp)<600:return movie,pos
        except (OSError,ValueError,TypeError,IndexError,AttributeError):continue

def issues(d):
    t=d.get('times',{})
    costs={k:t.get(k,0) for k in ('定位异常','寻路','移动','观察','补给','接花准备','暂停或中断')}
    return '    '.join(f'{k} {v:.1f}s' for k,v in sorted(costs.items(),key=lambda it:-it[1]) if v>0) or '未采集到可分析时段'

def show(a,d,folder):
    from 界面组件.界面公共组件 import C
    import 界面组件.桌面工作流 as desktop50,界面组件.管理中心 as astra_center,战斗与巡逻.巡逻回放 as patrol_replay
    folder=Path(folder)
    w=tk.Toplevel(a.root)
    w.title('本次运行总结 · 成绩单')
    w.geometry(f"{min(930,w.winfo_screenwidth()-60)}x{min(780,w.winfo_screenheight()-90)}")
    root=ttk.Frame(w,padding=12)
    root.pack(fill='both',expand=True)
    prev=previous(_layout.locate(folder/'运行分析'),d)
    k=d.get('key',[])
    role=k[1] or '角色未知' if len(k)>1 else '角色未知'
    mode={'platform':'全图巡逻' if len(k)>10 and k[10]=='full' else '平台巡逻','fixed':'定点','grab':'抢怪'}.get(k[9] if len(k)>9 else '','未知模式')
    opts=d.get('conditions85',{})
    flower={True:'接花开启',False:'接花关闭'}.get(opts.get('flower'),'接花设置未知')
    ttk.Label(root,text=f"{role}    {k[0] if k else '地图未知'}   ·   {mode}   ·   {flower}      {d.get('id','')}",foreground=C['cyan'],font=('Microsoft YaHei UI',12,'bold')).pack(anchor='w')
    footer=ttk.Frame(root)
    footer.pack(side='bottom',fill='x',pady=4)
    grid=ttk.Treeview(root,columns=('指标','本次','上次'),show='headings',height=10)
    for key in grid['columns']:
        title='上次 · '+prev['id'] if prev else '暂无同条件样本'
        grid.heading(key,text=title if key=='上次' else key)
        grid.column(key,width=230,minwidth=110)
    scroll=ttk.Scrollbar(root,orient='vertical',command=grid.yview)
    grid.configure(yscrollcommand=scroll.set)
    prior=metrics(prev) if prev else {}
    for label,value in metrics(d).items():
        grid.insert('','end',values=(label,value,prior.get(label,'—')))
    from 界面组件.通用控件 import sortable
    sortable(grid)
    grid.pack(fill='x',pady=6)
    scroll.place(in_=grid,relx=1,rely=0,anchor='ne',relheight=1)
    ttk.Label(root,text='按耗时排列   '+issues(d),wraplength=805,foreground=C['cyan']).pack(anchor='w')
    lines=[benchmark85(d,prev),*feedback_lines(d)]
    lines.append('经验按完整时长折算，补算值单列。信号仅供复核，不能据此确定命中。')
    ttk.Label(root,text='\n'.join(lines),wraplength=805).pack(anchor='w',pady=5)
    hint=tk.StringVar(w,value='选择下方事件查看日志，双击定位同期录像')
    ttk.Label(root,textvariable=hint,wraplength=810).pack(anchor='w')
    events=d.get('events',[])
    stream=_layout.locate(folder/'运行分析')/(d['id']+'.jsonl')
    try:
        if stream.is_file() and stream.stat().st_size<12_000_000:
            events=[json.loads(line) for line in stream.read_text(encoding='utf8').splitlines() if line.strip()] or events
    except (ValueError,OSError):pass
    def detail(i):
        e=events[i]
        return f"{e.get('t',0):.1f} 秒   {e.get('event','')}  "+'  '.join(str(v) for k,v in e.items() if k not in ('seq','t','event'))[:400]
    rows=ttk.Treeview(root,columns=('记录',),show='headings',height=5,selectmode='browse')
    rows.heading('记录',text='位置与事件 · 最近 800 条')
    for i in range(len(events)-1,max(-1,len(events)-801),-1):
        rows.insert('','end',iid=str(i),values=(detail(i),))
    scroll=ttk.Scrollbar(root,command=rows.yview)
    rows.config(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    rows.pack(fill='both',expand=True)
    def focus(play=False):
        if not rows.selection():return
        i=int(rows.selection()[0])
        hint.set(detail(i))
        if play:
            stamp=d.get('wall_start85')
            item=recording(_layout.locate(folder/'日志'),round((stamp+events[i]['t'])*1000)) if stamp else None
            if item:
                path,pos=item
                patrol_replay.open_video(w,_layout.locate(folder/'日志'),str(path),pos)
            else:hint.set('没有相符的录像帧  ·  '+detail(i))
    rows.bind('<<TreeviewSelect>>',lambda e:focus())
    rows.bind('<Double-1>',lambda e:focus(True))
    for title,fn in [('本次诊断',lambda:desktop50.diagnostics(a,d)),('数据中心',lambda:astra_center.open_center(a,str(folder))),
                     ('定位录像',lambda:focus(True)),('选择录像回放',lambda:patrol_replay.open_video(w,_layout.locate(folder/'日志')))]:
        ttk.Button(footer,text=title,command=fn).pack(side='left',padx=2)
    return w

def benchmark85(d,previous_run=None):
    """Wall-clock XP only. Never subtract pauses or turn replay motion into XP."""
    def rate(row):
        xp=row.get("xp85") or {}
        t=row.get("seconds",0)
        value=xp.get("confirmed")
        if (not row.get("done") or t<600 or xp.get("samples",0)<2 or xp.get("reset")
                or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0):
            return None
        return value*3600/t
    current=rate(d)
    if current is None:return "收益对照待验证 · 需已结束、至少 10 分钟且有连续有效经验记录"
    if not previous_run or not conditions(d) or conditions(d)!=conditions(previous_run):
        return "收益对照待验证 · 缺少同条件记录"
    prior=rate(previous_run)
    if not prior:return "收益对照待验证 · 上次记录不足或基准为零"
    return f"同条件确认经验/小时 {current:,.0f}，较上次 {(current/prior-1):+.1%}（含暂停，不含补算）"

