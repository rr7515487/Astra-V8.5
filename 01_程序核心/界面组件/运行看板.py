"""Read-only runtime presentation. The dashboard never dispatches actions."""
import time
import tkinter as tk
from tkinter import ttk
from 界面组件.界面公共组件 import C,bot

def decision(runner,st,fresh,now):
    if not fresh or st is None:
        return ('等待画面','暂无有效帧','恢复采集','未沿用旧目标')
    if runner is None:
        return ('预览中','只读画面','尚未启动','设置页显示编辑值')
    motion=getattr(runner,'motion',None)
    if getattr(motion,'paused',False) or getattr(motion,'manual_takeover',False):
        return ('暂停','已交由手动操作','等待恢复','—')
    if not getattr(st,'ok',False):
        return ('定位中','当前坐标不可靠','等待定位恢复','—')
    phase=getattr(getattr(runner,'_phase85',None),'current',None)
    action,reason=phase[1:] if phase else ('运行中','')
    note=getattr(runner,'patrol_note',None)
    note=note if note and 0<=now-note[0]<3 else None
    pid=getattr(st,'pid',None)
    seen=getattr(runner,'mini_seen60',None)
    count=f'本层可见 {seen[2]} 只' if seen and seen[1]==pid and 0<=now-seen[0]<1 else ''
    dest=getattr(runner,'smart_destination',None) if note else None
    target=f'前往 P{dest}' if dest and dest!=pid else '等待下次判断'
    cooldown=max(getattr(runner,'_patrol_cast_ready_at',0) or 0,getattr(runner,'_combo_lock_until',0) or 0)-now
    if 0<cooldown<120:
        target=f'等待结束后复查 · {cooldown:.1f} 秒'
    why=reason or (note[1] if note else count or '等待判断依据')
    details=[count, note[2] if note else '']
    ident=getattr(motion,'identity71',None)
    if ident and len(ident)>=3 and 0<=now-ident[0]<.7:
        details.append(f'定位 {ident[2]} · {ident[1]} 框')
    else:details.append('定位置信度未知')
    observation=getattr(runner,'ui_target85',None)
    if observation and observation[1]==pid and 0<=now-observation[0]<.5:
        details.append(f'最近候选水平距离 {observation[2]:.0f} px')
    else:details.append('目标距离未知')
    return (str(action),str(why),target,'   ·   '.join(filter(None,details)))

def topology(a):
    import 地图与寻路.地图拓扑 as astra_topo
    from PIL import Image,ImageTk
    w=getattr(a,'topo_win85',None)
    if w and w.winfo_exists():
        w.lift()
        return
    w=a.topo_win85=tk.Toplevel(a.root)
    w.title('地图拓扑 · 滚轮缩放 · 拖动平移 · 双击复位')
    from 界面组件.通用控件 import tool_window
    tool_window(w,(800, 480),(520, 360),escape=True)
    c=tk.Canvas(w,bg=C['plot'],highlightthickness=0)
    c.pack(fill='both',expand=True)
    view=[1.,0,0]
    origin=[0,0]
    def zoom(e):
        view[0]=max(1,min(8,view[0]*(1.15 if e.delta>0 else 1/1.15)))
    def drag(e):
        view[1]+=e.x-origin[0]
        view[2]+=e.y-origin[1]
        origin[:]=[e.x,e.y]
    c.bind('<MouseWheel>',zoom)
    c.bind('<ButtonPress-1>',lambda e:origin.__setitem__(slice(None),[e.x,e.y]))
    c.bind('<B1-Motion>',drag)
    c.bind('<Double-1>',lambda e:view.__setitem__(slice(None),[1.,0,0]))
    def draw():
        if not w.winfo_viewable() or not c.winfo_viewable():
            w.after(300,draw)
            return
        md=a.md
        key=(id(md),tuple(view),c.winfo_width(),c.winfo_height())
        if md is None and getattr(c,'_static85',None)==key:
            w.after(300,draw)
            return
        c._static85=key if md is None else None
        c.delete('all')
        if md and md.platforms and c.winfo_width()>50:
            recent=0<=time.monotonic()-getattr(a,'last_arrival',0)<2 and a.mode!='idle'
            with a.latest_lock:
                st=a.latest[1] if a.latest and recent else None
            size=(c.winfo_width(),c.winfo_height())
            im=astra_topo.draw(md,size,view,False,st,[],[],a.bot_obj if recent else None,False)[0]
            c.photo=ImageTk.PhotoImage(Image.fromarray(im),master=c)
            c.create_image(0,0,image=c.photo,anchor='nw')
        else:c.create_text(110,50,text='等待地图加载',fill=C['muted'])
        w.after(300,draw)
    draw()

def rail_layout(a,card,title,ef):
    rail=a.home_rail
    boxes={'本次运行':[a.session85],'角色状态':[card],'经验收益':[title,ef],'地图拓扑':[a.map_box]}
    bar=tk.Frame(rail,bg=C['side'])
    bar.pack(side='top',fill='x',before=card)
    live=tk.Label(bar,bg=C['side'],fg=C['cyan'],anchor='w')
    live.configure(width=1,font='AstraStrong')
    live.pack(side='left',padx=6,fill='x',expand=True)
    a.live_mode85=live
    def layout():
        prefs=getattr(a,'prefs',{})
        order=prefs.get('cards85',list(boxes))
        if isinstance(order,list) and '本次运行' not in order:
            order=['本次运行',*order]
        if not isinstance(order,list) or len(order)!=len(boxes) or any(x not in order for x in boxes):order=list(boxes)
        closed=prefs.get('fold85',[])
        if not isinstance(closed,list):closed=[]
        docked=prefs.get('overview_dock85') is True
        # Changing just the top strip must not unmap and redraw every rail card.
        visible=tuple(k for k in order if k not in closed and (docked or k!='本次运行'))
        signature=(docked,visible)
        rebuild=getattr(rail,'_layout85',None)!=signature
        rail._layout85=signature
        if rebuild:
            for group in boxes.values():
                for widget in group:widget.pack_forget()
        elif not docked and '本次运行' in closed:
            a.session85.pack_forget()
        a.overview_toggle85.configure(text='显示概览' if '本次运行' in closed else '收起概览')
        for key in order:
            if key=='本次运行':
                if key not in closed and not a.session85.winfo_manager():a.place_overview85(docked)
                continue
            if rebuild and key not in closed:
                for widget in boxes[key]:
                    expand=widget is a.map_box
                    widget.pack(side='top',fill='both' if expand else 'x',expand=expand,padx=3,pady=(0 if widget is ef else 6,0))
        a.root.after_idle(a._fit_cards85)
        menu.delete(0,'end')
        def update(k,first):
            if first:
                a.save_ui('cards85',[k]+[x for x in order if x!=k])
            else:
                a.save_ui('fold85',[x for x in closed if x!=k] if k in closed else closed+[k])
            layout()
        def dock():
            a.save_ui('overview_dock85',not docked)
            layout()
        menu.add_command(label='概览移至顶部' if docked else '概览移至数据栏',command=dock)
        for k in order:
            menu.add_command(label=('展开  ' if k in closed else '折叠  ')+k,command=lambda k=k:update(k,False))
            if k=='本次运行' and not docked:continue
            menu.add_command(label='置顶  '+k,command=lambda k=k:update(k,True))
        menu.add_command(label='独立拓扑窗口',command=lambda:topology(a))
    def toggle():
        closed=getattr(a,'prefs',{}).get('fold85',[])
        if not isinstance(closed,list):closed=[]
        a.save_ui('fold85',[k for k in closed if k!='本次运行'] if '本次运行' in closed else closed+['本次运行'])
        layout()
    a.overview_toggle85=ttk.Button(a.expand55.master,width=0,command=toggle)
    a.overview_toggle85.pack(side='right',before=a.expand55,padx=(4,0))
    button=ttk.Menubutton(bar,text='布局',width=0)
    button.pack(side='right')
    menu=tk.Menu(button,tearoff=False)
    button.configure(menu=menu)
    ttk.Button(bar,text='拓扑',width=0,command=lambda:topology(a)).pack(side='right')
    a.layout85=layout
    layout()

def mount(a,action):
    extra=tk.Label(action,bg=C['plot'],fg=C['muted'],anchor='w',justify='left',padx=8,pady=5,width=1)
    opened=tk.BooleanVar(value=False)
    def flip():
        opened.set(not opened.get())
        if opened.get():extra.pack(side='bottom',fill='x')
        else:extra.pack_forget()
        more.configure(text='收起' if opened.get() else '详情')
    more=ttk.Button(action,text='详情',width=5,command=flip)
    more.pack(side='right')
    cells=tk.Frame(action,bg=C['side'])
    cells.pack(fill='both',expand=True)
    items=[]
    for i,k in enumerate(('当前动作','判断依据','预计下一步')):
        cells.columnconfigure(i,weight=1,uniform='live')
        tk.Label(cells,text=k,fg=C['muted'],bg=C['side'],anchor='w',padx=7).grid(row=0,column=i,sticky='ew',padx=1)
        cell=tk.Label(cells,fg=C['cyan'] if i!=1 else C['fg'],bg=C['card'],anchor='w',padx=7,pady=4,width=1)
        cell.grid(row=1,column=i,sticky='ew',padx=1)
        items.append(cell)
    def refresh(b,st,fresh):
        now=time.monotonic()
        vals=decision(b,st,fresh,now)
        for label,line in zip(items,vals):
            if label.cget('text')!=line:label.configure(text=line)
        pid=getattr(st,'pid',None) if fresh and getattr(st,'ok',False) else None
        mode={'platform':'全图巡逻' if bot.PATROL_STYLE=='full' else '单平台巡逻','grab':'抢怪','fixed':'定点'}.get(bot.MODE,'运行') if b else '预览' if fresh else '待机'
        a.live_mode85.configure(text=mode+(f' · P{pid}' if pid is not None else ''))
        if opened.get():
            raw=getattr(bot,{'platform':'PLAT_SKILLS','grab':'GR_SKILLS'}.get(bot.MODE,'SKILLS'),[]) if b and fresh else []
            boxes='  '.join(f"{s.get('name','')} 前{s.get('rx','—')} 上{s.get('up','—')} 下{s.get('down','—')}" for s in (raw or []) if isinstance(s,dict) and s.get('enabled',True))
            extra.configure(text=' → '.join(vals[:3])+'\n'+vals[3]+('\n运行配置  '+boxes if boxes else ''),wraplength=max(200,cells.winfo_width()-12))
    return refresh
