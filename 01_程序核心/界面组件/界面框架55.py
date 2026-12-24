"""V6.0 native navigation and live dashboard. All reads use the UI thread."""
import time
import tkinter as tk
from tkinter import ttk
from 界面组件.界面公共组件 import C,APP_DIR,bot
import 界面组件.主题设计 as astra_design,界面组件.操作辅助 as ease45

def header(a,head):
    a.v_plan=tk.StringVar()
    a.cmb_plan=ttk.Combobox(head,textvariable=a.v_plan,state='readonly',width=18)
    a.cmb_plan.pack(side='left',padx=(12,6))
    a.cmb_plan.bind('<<ComboboxSelected>>',lambda e:a.switch_plan(a.v_plan.get()))
    import 配置与维护.方案管理 as plans60
    plans60.bind_picker(a,a.cmb_plan)
    ttk.Button(head,text='管理',width=0,command=lambda:plans60.show(a,True)).pack(side='left')
    ttk.Button(head,text='＋新建',width=0,command=lambda:plans60.create(a)).pack(side='left',padx=4)
    a.map55=ttk.Button(head,text='选择地图 ▾',width=13,command=a.open_map_library)
    a.map55.pack(side='left')
    a.link55=tk.Label(head,text='待连接',fg=C['cyan'],bg=C['side'],anchor='w')
    a.link55.pack(side='left',padx=6)

def goto(a,name,section=None):
    a.show_page(name)
    a.section55=section
    if hasattr(a,"hub85"):a.hub85.sync(name,section)
    target=dict(a.jump_targets.get(name,())).get(section)
    def locate():
        if a._cur_page==name and a.section55==section:
            a._goto_control(name,target)
            a.section55=section
            if hasattr(a,'hub85'):a.hub85.sync(name,section)
    if target:a.root.after_idle(locate)

def nav(a,side,ctl,sb,menu):
    from 界面组件.侧栏导航 import Sidebar
    a.tree55=Sidebar(a,side,ctl,sb,menu)

def _open_log85(a):
    split=a.home_split
    # 展开时不要把新增空间再次分给预览，否则日志会被压至零高。
    split.pane(split.panes()[0],weight=0)
    split.add(a.log55,weight=1)
    def restore():
        if not split.winfo_exists() or len(split.panes())!=2:return
        h=split.winfo_height()
        if h<180:return
        pos=getattr(a,'pos55',h-160)
        split.sashpos(0,max(100,min(pos,h-95)))
    restore()
    def verify():
        if split.winfo_exists() and len(split.panes())==2 and not a.log55.winfo_ismapped():
            restore()
    split.after_idle(lambda:split.after_idle(verify))


def monitor(a,on):
    a.show_home()
    previous = getattr(a,'monitor55',False)
    if previous == on:return
    a.monitor55=on
    a.mode55.current(int(on))
    split=a.home_split
    if on:
        visible=len(split.panes())==2
        a._log_before_focus85=(visible,split.sashpos(0) if visible else None)
        a.sidebar55.pack_forget()
        if visible:
            a.pos55=split.sashpos(0)
            split.forget(a.log55)
    else:
        a.sidebar55.pack(side='left',fill='y',before=a.main)
        visible,pos=getattr(a,'_log_before_focus85',(True,None))
        if visible:
            if pos is not None:a.pos55=pos
            if len(split.panes())==1:_open_log85(a)
            def restore():
                if not split.winfo_exists() or a.monitor55 or len(split.panes())!=2:return
                h=split.winfo_height()
                if pos is not None and h>=180:
                    split.sashpos(0,max(100,min(pos,h-95)))
            split.after_idle(lambda:split.after_idle(restore))
        elif len(split.panes())==2:
            split.forget(a.log55)
    a.expand55.config(text='默认模式' if on else '专注模式')
    a.logtoggle60.config(text='展开日志' if len(split.panes())==1 else '收起日志')
    if hasattr(a,'level') and a.prefs.get('monitor55',False)!=on:a.save_ui('monitor55',on)

def tabs(a,hdr,menu):
    bar=tk.Frame(hdr,bg=C['side']);bar.pack(side='left')
    a.tabs55={}
    def choose(key):
        if key=='性能监控':a.open_panel();return
        a.v_log_kind.set({'运行日志':'全部','诊断事件':'重要','路线记录':'走位'}[key])
        a._log_refilter()
        a.details55(key=='诊断事件')
        for name,b in a.tabs55.items():b.config(fg=C['cyan'] if name==key else C['muted'],bg=C['selected'] if name==key else C['side'])
    for k in ('运行日志','诊断事件','路线记录','性能监控'):
        b=tk.Button(bar,text=k,relief='flat',bd=0,padx=6,pady=5,highlightthickness=1,highlightbackground=C['side'],highlightcolor=C['cyan'],bg=C['selected'] if not a.tabs55 else C['side'],fg=C['cyan'] if not a.tabs55 else C['muted'],activebackground=C['selected'],activeforeground=C['cyan'],cursor='hand2',command=lambda k=k:choose(k))
        b.pack(side='left');a.tabs55[k]=b
    import 界面组件.收益界面 as yield_ui60
    menu.add_command(label='地图挂机收益评估',command=lambda:yield_ui60.open_panel(a))
    menu.add_command(label='日志耗时',command=a.timing_report)
    menu.add_command(label='清除日志',command=a.clear_log)
    return bar

def dashboard(a,view,header,status,ef,menu):
    from 地图与寻路.地图名称 import display_map_name
    rail=a.home_rail
    obs=a.home_observer
    def details(on):
        if on:
            obs.bar.pack(side='top',fill='x',before=a._rail_host85 if a._rail_host85.winfo_manager() else a.home_split,padx=6)
            obs.panel.pack(side='top',fill='x',before=rail.pack_slaves()[0],padx=6)
        else:obs.bar.pack_forget();obs.panel.pack_forget()
    a.details55=details;details(False)
    menu.add_command(label='展开 / 收起诊断详情',command=lambda:details(not obs.bar.winfo_manager()))
    action=tk.Frame(view,bg=C['side'])
    action.pack(side='bottom',fill='x',padx=6,pady=3,before=a.canvas.master)
    import 数据与分析.复盘工具 as review40
    a.canvas.bind('<Double-Button-1>',lambda e:review40.floating(a) if not getattr(a,'crop_mode',None) else None,add='+')
    def flip_log():
        split=a.home_split
        if len(split.panes())==2:
            a.pos55=split.sashpos(0)
            split.forget(a.log55)
        else:
            _open_log85(a)
        logtoggle.config(text='展开日志' if len(split.panes())==1 else '收起日志')
    logtoggle=ttk.Button(action,text='收起日志',width=0,command=flip_log)
    logtoggle.pack(side='right')
    a.logtoggle60=logtoggle
    import 界面组件.界面框架60 as ui60
    metrics60=ui60.metrics(a,rail,a.map_box)
    header.pack_forget()
    card=tk.Frame(rail,bg=C['card'],padx=10,pady=6)
    card.pack(side='top',fill='x',before=a.map_box,padx=10,pady=(7,2))
    tk.Label(card,text='角色状态',bg=C['card'],fg=C['fg'],font='AstraStrong').pack(anchor='w')
    identity=tk.Frame(card,bg=C['card']);identity.pack(fill='x',pady=(4,1))
    import 界面组件.浮窗显示 as hud55
    monitor55=hud55.Monitor()
    portrait=tk.Label(identity,bg=C['card'],fg=C['fg'])
    portrait.pack(side='left',padx=(0,6))
    role=tk.Label(identity,anchor='w',bg=C['card'],fg=C['fg'],font=('Microsoft YaHei UI',10,'bold'))
    role.pack(fill='x',expand=True)
    menu.add_command(label='设置方案职业',command=a._edit_identity)
    location=tk.Label(identity,anchor='w',bg=C['card'],justify='left')
    location.pack(fill='x')
    bars=tk.Canvas(card,bg=C['card'],height=round(66*a._ui_scale85),highlightthickness=0,width=1)
    bars.pack(fill='x')
    tk.Frame(card,bg=C['border'],height=1).pack(fill='x',pady=3)
    trend85=tk.Label(rail,text='经验收益  ·  近 1 分钟折算',font='AstraStrong',padx=10,pady=5,fg=C['fg'],bg=C['card'],anchor='w')
    import 界面组件.运行看板 as dashboard85
    dashboard85.rail_layout(a,card,trend85,ef)
    update85=dashboard85.mount(a,action)
    ratios=tk.Label(ef,bg=C['card'],fg=C['cyan'],font=('Microsoft YaHei UI',9,'bold'))
    ratios.grid(row=8,column=0,columnspan=2,sticky='ew')
    a.s_exp_avg.config(fg=C['cyan'])
    a.s_exp_1m.config(fg=C['fg'])
    health=tk.Label(status,textvariable=a.health,bg=C['side'],fg=C['cyan'],padx=6)
    health.pack(side='right')
    def fit_status(event):
        count = 7 if event.width >= 990*a._ui_scale85 else 4 if event.width>=660*a._ui_scale85 else 2
        for i,cell in enumerate(a._metric_cells85):
            if i>=count:
                cell.pack_forget()
            elif not cell.winfo_manager():
                cell.pack(side='left',expand=True,pady=4,before=health)
    status.bind('<Configure>',fit_status)
    ef.config(padx=9,pady=3)
    def resize(e):
        small=e.height<910*a._ui_scale85
        for child in ef.grid_slaves():
            if int(child.grid_info()['row']) in (3,4,5,6,7) and small:child.grid_remove()
        if not small:
            for child in ef.winfo_children():
                if not child.winfo_manager():child.grid()
        a.root.after_idle(a._fit_cards85)
        a.exp_canvas.configure(height=46 if e.height<580*a._ui_scale85 else min(112,max(62,e.height//9)))
    a._rail_host85.bind('<Configure>',resize,add='+')
    waiting=tk.Frame(a.canvas,bg=C['plot'])
    logo=astra_design.symbol(a.root,'实时画面')
    tk.Label(waiting,image=logo,bg=C['plot']).pack()
    tk.Label(waiting,text='等待游戏画面',bg=C['plot'],fg=C['fg'],font=('Microsoft YaHei UI',14,'bold')).pack(pady=6)
    tk.Label(waiting,text='选择本机窗口或检查双机连接',bg=C['plot'],fg=C['muted']).pack(pady=4)
    ttk.Button(waiting,text='打开快速配置',command=lambda:a.show_page('快速开始')).pack(pady=8)
    def fit_wait(event):
        if event.height < waiting.winfo_reqheight()+8:
            waiting.place_forget()
        elif not getattr(a,'_fresh_view85',False) and a.mode!='bot' and not getattr(a,'crop_start',None):
            waiting.place(relx=.5,rely=.5,anchor='center')
    a.canvas.bind('<Configure>',fit_wait,add='+')
    def character(data,configured):
        bars._sample85=(data,configured)
        if not bars.winfo_viewable() or a._view_target!='home':return
        fields=('name','job','level','badge','map','checked60','HP','MP','EXP')
        key=(configured,bars.winfo_width(),a._ui_scale85,tuple(data.get(k) for k in fields),
             tuple(data.get('_cached85',())))
        if getattr(bars,'_shown85',None)==key:return
        hud55.draw(data,configured,role,portrait,location,bars,scale=a._ui_scale85)
        bars._shown85=key
    def resize_bars(event):
        if bars.winfo_viewable() and hasattr(bars,'_sample85'):
            character(*bars._sample85)
    bars.bind('<Configure>',resize_bars,add='+')
    a.character85=character
    a.bars85=bars
    def refresh():
        if not a.root.winfo_exists():return
        a.root.after(500,refresh)
        md=getattr(a,'md',None)
        mid=str(md.id) if md else ''

        label=(display_map_name(mid) or mid) if mid else '选择地图'
        a.map55.config(text=label[:10]+' ▾',state='disabled' if a.mode=='bot' else 'normal')
        remote=a.vars['RUN_MODE'][0].get()=='双机'
        with a.latest_lock:
            frame,st=a.latest[:2] if a.latest else (None,None)
            stamp=getattr(a,'last_arrival',0)
        source=(a.mode,remote,getattr(a,'_source_epoch',0),mid)
        data=monitor55.poll(frame if a.mode!='idle' else None,source,stamp)
        import 界面组件.状态显示 as astra_hud, 地图与寻路.移动分析 as motion60
        data=dict(data)
        configured=astra_hud.job(a.profile,getattr(a,'prefs',{}).get('job:'+str(a.profile),''))
        data['badge']=configured if configured!='职业待设置' else '初心者'
        guard=getattr(a,'_mapcheck60',None)
        if guard is None:
            guard=a._mapcheck60=motion60.MapCheck()
        warning=guard.update(source,label,data.get('map'),data.get('_stamp60'),time.monotonic())
        if warning and warning!=getattr(a,'_warned60',None):
            a.log(f"地图不匹配 · 当前 {warning} / 配置 {label}，请核对地图、路线和怪物模板")
        a._warned60=warning
        data['checked60']=bool(warning)
        shared=getattr(a,'_shared_exp85',None)
        if shared and source[2]==shared[0] and a.mode!='idle' and 0<=time.monotonic()-stamp<2 and 0<=time.monotonic()-shared[1]<1.35:
            r=shared[2]
            if r.ok and r.exp is not None and data.get('_stamp60',0)<=shared[1]:
                data['EXP']=(r.pct/100,f'{r.exp}  {r.pct:.2f}%')
                data['_cached85']=[k for k in data.get('_cached85',()) if k!='EXP']
        a.mini_data60=data
        if vars(a).get('_mobile85') is not None:
            a._mobile_hud32=(source,vars(a).get('_status85'),label,data)
        character(data,label if mid else '')
        fresh=st is not None and 0<=time.monotonic()-getattr(a,'last_arrival',0)<2 and a.mode!='idle'
        rtt=a.home_metrics['双机 RTT ms'].cget('text')
        link='双机' if remote else '本机'
        pid=getattr(st,'pid',None) if fresh and getattr(st,'ok',False) else None
        label='● '+link+('已连接' if fresh else '待连接')+(f' · {rtt} ms' if fresh and remote and rtt!='—' else '')
        if a.mode=='bot':
            mode='全图' if bot.MODE=='platform' and bot.PATROL_STYLE=='full' else {'platform':'单台','fixed':'定点','grab':'抢怪'}.get(bot.MODE,'')
            label+='  '+mode+(f' P{pid}' if pid is not None else '')
        if a.link55.cget('text')!=label:
            a.link55.config(text=label,fg=C['cyan'] if fresh else C['muted'])
            a.root.after_idle(a._fit_toolbar)
        a.tree55.paint()
        ui60.update(a)
        if a._cur_page or not a.home_frame.winfo_viewable():return
        a._fresh_view85=fresh
        if fresh or a.canvas.winfo_height()<waiting.winfo_reqheight()+8 or a.mode=='bot' or getattr(a,'crop_start',None):
            waiting.place_forget()
        elif not waiting.winfo_manager():
            waiting.place(relx=.5,rely=.5,anchor='center')
        b=a.bot_obj;j=getattr(b,'journal',None)
        rate='—'
        rates='攻击占比  —     到达率  —'
        trend_visible=ratios.winfo_viewable()
        if j and (trend_visible or a.session85.winfo_viewable()):
            if not j.lock.acquire(False):
                a.root.after(500,refresh)
                return
            try:
                if trend_visible:times60, counts60 = dict(j.time), dict(j.count)
                yes=j.count.get('到达',0);n=yes+j.count.get('未到达',0)
            finally:j.lock.release()
            rate=f'{yes/n:.0%}' if n else '—'
            import 战斗与巡逻.巡逻控制 as patrol60
            if trend_visible:rates = patrol60.efficiency(times60,counts60,a.exp_stats.rate_window(300))
            rates += f'   到达率 {rate}'
        metrics60(rate)
        if trend_visible and ratios.cget('text')!=rates:ratios.config(text=rates)
        logtoggle.config(text='展开日志' if len(a.home_split.panes())==1 else '收起日志')
        update85(b,st,fresh)
    a.root.after(500,refresh)

def restore_layout(a):
    a.tree55.restore(a.prefs)
    size=a.prefs.get('size55')
    if isinstance(size,list) and len(size)==2 and all(type(n)==int and n>0 for n in size):
        w=min(a.root.winfo_screenwidth()-32,size[0])
        h=min(a.root.winfo_screenheight()-80,size[1])
        a.root.geometry(f'{w}x{h}')
    if a.prefs.get('monitor55') is True:
        a.root.after_idle(lambda:monitor(a,True) if not a._cur_page else None)
