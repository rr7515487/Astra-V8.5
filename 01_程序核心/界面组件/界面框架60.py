"""V6.0 native route editor and compact live metrics."""
import tkinter as tk
from tkinter import ttk
from 界面组件.界面公共组件 import C
from types import SimpleNamespace

MINT=C['cyan']


def metrics(a,view,before):
    # A single panel can be packed at home level or inside the legacy rail.
    import time
    panel=a.session85=tk.Frame(a.home_frame,bg=C['card'])
    labels, cells, titles = [], [], []
    for i,title in enumerate(('运行时长','本次经验','平均经验 / 小时','到达率')):
        frame=tk.Frame(panel,bg=C['card'])
        cells.append(frame)
        heading=tk.Label(frame,text=title,anchor='w',fg=C['muted'],bg=C['card'],font='AstraSmall')
        heading.pack(fill='x')
        titles.append(heading)
        value=tk.Label(frame,text='00:00:00' if not i else '—',anchor='w',width=1,
                       fg=(C['link'],C['fg'],C['fg'],C['teal_t'])[i],bg=C['card'],font='AstraTimer')
        value.pack(fill='x')
        labels.append(value)
    panel._docked85=False
    a.overview_values85=labels
    def place(docked):
        if not docked:
            first=a.home_frame.pack_slaves()[0]
            panel.pack(side='top',before=first,fill='x',padx=8,pady=(6,0))
        else:
            panel.pack(in_=view,side='top',fill='x',padx=3,pady=(6,0))
        panel.lift()
        cols=2 if docked else 4
        for i in range(4):
            panel.columnconfigure(i,weight=int(i<cols),uniform="metric" if i<cols else "")
        for i,cell in enumerate(cells):
            cell.grid(row=i//cols,column=i%cols,sticky='ew',padx=5 if docked else 12,pady=3)
        panel._docked85=docked
        fit()
    def fit(event=None):
        compact=panel._docked85 or a._ui_scale85>=1.45 or a.root.winfo_height()<760
        inline=not panel._docked85 and a.root.winfo_height()<max(700,480*a._ui_scale85)
        state=(compact,panel._docked85,inline)
        if getattr(panel,'_format85',None)==state:return
        panel._format85=state
        for i,value in enumerate(labels):
            titles[i].pack_configure(side='left' if inline else 'top',padx=(0,4) if inline else 0)
            value.pack_configure(side='left' if inline else 'top',expand=inline)
            value.configure(font="AstraSmall" if inline else "AstraStrong" if compact else "AstraTimer")
            titles[i].configure(text=('时长','经验','均值/时','到达')[i] if inline else ('运行时长','本次经验','平均经验 / 小时','到达率')[i])
        if compact and not inline:titles[2].configure(text="平均 / 时")
    a.place_overview85=place
    panel.bind('<Configure>',fit,add='+')
    a.home_frame.bind('<Configure>',lambda event:fit() if panel.winfo_manager() else None,add='+')
    def update(rate):
        if not panel.winfo_viewable() or a._view_target!='home':return
        total=avg=None
        if a.mode=='bot':
            channel,row=getattr(a,'_dashboard_status85',(None,None))
            valid=(row is not None and channel is getattr(a,'_status85',None)
                   and channel.current(a) and row.fresh(time.monotonic()))
            if not valid:
                rate='—'
            else:
                snapshot=getattr(a,'_dashboard_exp85',None)
                if snapshot and snapshot[0] is channel and snapshot[1] is a.exp_stats:
                    total,avg=snapshot[2:]
        else:
            rate='—'
        values=(a.s_session.cget('text'),f'+{total:,.0f}' if total is not None else '—',
                f'{avg:,.0f}' if avg is not None else '—',rate)
        if panel._format85[2] or panel._docked85:
            def shorten(v):
                if v is None:return '—'
                if abs(v)>=100000000:return f'{v/100000000:.1f}亿'
                if abs(v)>=10000:return f'{v/10000:.1f}万'
                return f'{v:,.0f}'
            values=(values[0],shorten(total),shorten(avg),rate)
        if getattr(panel,'_last85',None)==values:return
        for widget,text in zip(labels,values):
            if widget.cget('text')!=text:widget.configure(text=text)
        panel._last85=values
    a.update_overview85=update
    return update


def editor(a,page,box,listing,layers,smart):
    box.grid_configure(row=2)
    box.columnconfigure(0,weight=6)
    box.columnconfigure(1,weight=0)
    box.config(text='')
    for label in a._mode_heads['full'][0].master.winfo_children():
        if isinstance(label,ttk.Label) and label.grid_info().get('row')==1:
            label.grid_remove()
    tabs=ttk.Frame(page)
    tabs.grid(row=1,column=0,columnspan=3,sticky='ew',pady=(0,6))
    panels={'巡逻路线':box}
    a.tabs60={}
    a.current60='巡逻路线'
    def select(name):
        for title,panel in panels.items():
            if name==title:panel.grid()
            else:panel.grid_remove()
            a.tabs60[title].config(style='Blue.TButton' if title==name else 'TButton')
        a.current60=name
        if a._cur_page=='全图巡逻':
            a.page_canvas.yview_moveto(0)
            a.root.after_idle(a._fit_settings_page)
    for name in ('巡逻路线','换层策略','寻路设置','异常恢复'):
        if name!='巡逻路线':
            p=ttk.LabelFrame(page,text=name,padding=15)
            p.grid(row=2,column=0,columnspan=3,sticky='ew')
            panels[name]=p
        btn=ttk.Button(tabs,text=name,command=lambda n=name:select(n))
        btn.pack(side='left',padx=(0,4))
        a.tabs60[name]=btn
    a.select60=select
    changed=ttk.Label(tabs,foreground='#ffc66b')
    changed.pack(side='right',padx=5)
    a.changed60=changed
    zoom=a.zoom_label60=tk.StringVar(master=page,value='100%')
    def magnify(delta):
        c=a.full_route_canvas
        if delta:a._zoom45(SimpleNamespace(delta=delta,x=c.winfo_width()/2,y=c.winfo_height()/2))
        else:
            a.zoom45=1
            a.pan45=(0,0)
            a._full_route_draw()
    toolbar=ttk.Frame(box)
    toolbar.grid(row=0,column=0,sticky='ew',padx=4)
    layers.grid_configure(row=6)
    import 地图与寻路.地图编辑器 as atlas_editor85
    ttk.Button(toolbar,text='地图编辑中心',style='Teal.TButton',
               command=lambda:atlas_editor85.launch(a)).pack(side='left')
    # Single click opens the center. Keep the original range and avoidance shortcuts.
    a.full_route_canvas.bind('<Double-Button-1>',lambda _:'break')
    for text,delta in [('适应画布',0),('＋',1),('－',-1)]:
        ttk.Button(toolbar,text=text,width=8 if delta==0 else 3,command=lambda d=delta:magnify(d)).pack(side='right')
        if delta==1:ttk.Label(toolbar,textvariable=zoom,width=5,anchor='center').pack(side='right')
    ttk.Label(box,text='巡逻站点   ·   拖动排序',foreground=MINT).grid(row=0,column=1,columnspan=2,sticky='w',padx=6)
    settings=ttk.Frame(listing)
    settings.pack(side='bottom',fill='x',before=a.route_detail)
    name=ttk.Label(settings,text='请选择站点',foreground=MINT)
    name.pack(anchor='w')
    row=ttk.Frame(settings)
    row.pack(fill='x',pady=3)
    ttk.Label(row,text='留守怪量').pack(side='left')
    compare=ttk.Label(settings,foreground=C['muted'])
    compare.pack(anchor='w')
    def station():
        md=getattr(a,'md',None)
        mid=str(md.id) if md else ''
        route=getattr(a,'full_patrol_routes',{}).get(mid,[])
        pos=a.full_route_list.curselection()
        return mid,str(route[pos[0]]) if pos and pos[0]<len(route) else ''
    def change(value):
        mid,pid=station()
        if not pid or not 1<=value<=8:return
        a.hold60.setdefault(mid,{})[pid]=value
        a.dirty=True
        a.tree55.modified.add('全图巡逻')
        sync()
    def sync():
        mid,pid=station()
        old=getattr(a,'saved60',{}).get(mid,{}).get(pid,2)
        now=getattr(a,'hold60',{}).get(mid,{}).get(pid,2)
        name.config(text=f'本站设置 · P{pid}' if pid else '请选择站点')
        count.set(str(now) if pid else '')
        compare.config(text=f'原值 {old} → 当前 {now}  · 怪多优先生效' if pid else '选择站点后可编辑')
        state='readonly' if pid else 'disabled'
        choice.config(state=state)
        reset.config(state='normal' if pid else 'disabled')
    count=tk.StringVar(master=page)
    choice=ttk.Combobox(row,state='readonly',width=3,textvariable=count,values=list(range(1,9)))
    choice.pack(side='left',padx=5)
    choice.bind('<<ComboboxSelected>>',lambda e:change(int(count.get())))
    reset=ttk.Button(row,text='恢复默认',width=8,command=lambda:change(2))
    reset.pack(side='left')
    a.sync60=sync
    a.change60=change
    a.full_route_list.bind('<<ListboxSelect>>',lambda e:sync(),add='+')
    sync()
    p=panels['换层策略']
    hybrid=a.vars['HYBRID_LOOP85'][0]
    def policy(value):
        hybrid.set(value=='hybrid')
        smart.set(value in ('smart','hybrid'))
        a.density25.set(value=='density')
        a._full_route_refresh()
        describe()
    strategy=ttk.Label(p,foreground=MINT)
    strategy.pack(anchor='w',pady=6)
    def describe(*_):
        mode=('混合巡逻' if hybrid.get() else '怪多优先') if smart.get() else '按怪量顺序刷' if a.density25.get() else '按路线顺序'
        strategy.config(text='当前策略  ·  '+mode)
    for title,value,hint in [('混合巡逻','hybrid','按站点首次出现顺序循环，清场或剩单只时优先下一站。保留密集怪群、危险与失败冷却检查。'),
                             ('怪多优先','smart','在选定平台中考虑怪量、路程和失败记录，可跳站。达到本站留守怪量时继续清怪，低于时再比较收益。'),
                             ('按怪量顺序刷','density','按站点顺序前进，忽略停留秒数，清场或剩余单只时复核。'),
                             ('按路线顺序','timed','按列表顺序访问，设置过停留时间的站点使用对应秒数。')]:
        ttk.Button(p,text=title,command=lambda v=value:policy(v)).pack(anchor='w',pady=(10,3))
        ttk.Label(p,text=hint,wraplength=490,foreground=C['muted']).pack(anchor='w')
    hybrid.trace_add('write',describe)
    smart.trace_add('write',describe)
    a.density25.trace_add('write',describe)
    describe()
    a.policy60=policy
    a.route_fields60=[]
    def field(tab,key,text,low,high,step,default):
        parent=panels[tab]
        line=ttk.Frame(parent)
        line.pack(fill='x',pady=8)
        v=a.vars[key][0]
        ttk.Label(line,text=text,width=24).pack(side='left')
        values=sorted(set([default]+[low+i*step for i in range(round((high-low)/step)+1)]))
        ttk.Combobox(line,textvariable=v,values=values,state='readonly',width=7).pack(side='left',padx=6)
        ttk.Button(line,text='恢复默认',command=lambda:v.set(default)).pack(side='left')
        note=ttk.Label(line,foreground=C['muted'])
        note.pack(side='left',padx=8)
        a.route_fields60.append((v,note))
    field('寻路设置','WALK_SAFE_MARGIN','离平台边缘距离 (px)',0,80,5,32)
    field('寻路设置','JUMP_LADDER_REACH','跳跃距离 (px)',40,200,5,95)
    field('异常恢复','CLIMB_BLOCK_FAILS','抓梯失败后清怪 (次)',0,6,1,2)
    field('异常恢复','CLIMB_BLOCK_ATTACK','清怪时间 (秒)',0,5,.5,1.5)
    ttk.Button(panels['寻路设置'],text='路线体检',command=a._audit_full_route).pack(anchor='w',pady=7)
    ttk.Button(panels['异常恢复'],text='查看事件回放',command=lambda:a.tools24.show(4)).pack(anchor='w',pady=7)
    bottom=ttk.Frame(page)
    bottom.grid(row=3,column=0,columnspan=3,sticky='ew',pady=4)
    a.health60=ttk.Label(bottom,text='等待路线',foreground=MINT)
    a.health60.pack(side='left')
    ttk.Button(bottom,text='保存设置',style='Blue.TButton',command=a.save_config).pack(side='right')
    ttk.Button(bottom,text='路线体检',command=a._audit_full_route).pack(side='right',padx=6)
    select('巡逻路线')


def baseline(a):
    a.before60={str(v):a.root.getvar(str(v)) for v,_ in getattr(a,'route_fields60',())}
    if hasattr(a,'sync60'):a.sync60()


def update(a):
    if a._cur_page!='全图巡逻':return
    status = '已保存 · 停止后载入' if getattr(a,'_deferred80',False) else '已保存'
    if getattr(a,'_apply_error85',None):
        status = '已保存 · 生效失败，请重试'
    a.changed60.config(text='● 未保存' if getattr(a,'dirty',False) else status)
    for v,note in a.route_fields60:
        now=a.root.getvar(str(v))
        old=getattr(a,'before60',{}).get(str(v),now)
        note.config(text=f'原值 {old} → 当前 {now}' if str(old)!=str(now) else f'当前 {now}')
