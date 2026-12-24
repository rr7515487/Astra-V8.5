"""Shared searchable plan picker and manager. All actions use existing plan APIs."""
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import PureWindowsPath
from 地图与寻路.地图名称 import display_map_name
from 界面组件.界面公共组件 import C
import 界面组件.状态显示 as astra_hud


def touch(a,name,old=None):
    if not isinstance(getattr(a,'prefs',None),dict):
        return
    recent=a.prefs.get('recent_plans60',[])
    if not isinstance(recent,list):recent=[]
    history=[n for n in recent if n in a.plans and n not in (name,old)]
    if name in a.plans:
        history.insert(0,name)
    a.save_ui('recent_plans60',history[:20])


def describe(a,name):
    d=a.plans[name]
    role=str(d.get('PROFILE') or '未分组')
    job=astra_hud.job(role,getattr(a,'prefs',{}).get('job:'+role,''))
    mid=PureWindowsPath(str(d.get('MAP_JSON') or '')).stem
    mapname=(display_map_name(mid) or mid) if mid else '未选择'
    mode=d.get('MODE','fixed')
    mode_label={'fixed':'定点','platform':'全图巡逻' if d.get('PATROL_STYLE')=='full' else '平台巡逻',
                'grab':'抢怪'}.get(mode,mode)
    key={'platform':'PLAT_SKILLS','grab':'GR_SKILLS'}.get(mode,'SKILLS')
    skills=[]
    for s in d.get(key,d.get('SKILLS',[])) or []:
        if not isinstance(s,dict) or not s.get('enabled',True):
            continue
        level=f" Lv.{s['cn_lv']}" if s.get('cn_lv') else ''
        skills.append(f"{s.get('name') or '技能'}{level} [{s.get('key') or '未设按键'}]")
    return role,job,mapname,mid,mode_label,'    '.join(skills) or '未配置技能'


def listing(a,query,group,role):
    recent=getattr(a,'prefs',{}).get('recent_plans60',[])
    if not isinstance(recent,list):recent=[]
    stars=getattr(a,'stars',set())
    rows=[]
    words=query.casefold().split()
    for n in a.plans:
        if group=='收藏' and n not in stars or group=='最近' and n not in recent:
            continue
        r=describe(a,n)
        if role!='全部角色' and r[0]!=role:
            continue
        text=' '.join(map(str,(n,*r))).casefold() if words else ''
        if all(word in text for word in words):
            rows.append((n,r))
    if group=='最近':
        return sorted(rows,key=lambda row:recent.index(row[0]))
    return sorted(rows,key=lambda row:(row[1][0],row[0] not in stars,row[0].casefold()))


def owner(a):
    parent=getattr(a,'_plans60',None)
    if isinstance(parent,tk.Toplevel) and parent.winfo_exists() and parent.winfo_viewable():
        return parent
    return getattr(a,'root',None)


def prompt(parent,title,body,action,*,initial=None,danger=False,discard=False,existing=(),rename=None,overwrite=False):
    """Local modal. Escape and the title-bar close never commit changes."""
    from 界面组件.界面公共组件 import mini_work_area
    l,t,r,b=mini_work_area(parent)
    scale=parent.winfo_fpixels('1i')/96
    width=min(r-l-96,round(420*scale))
    win=tk.Toplevel(parent)
    win.withdraw()
    win.title(title)
    win.transient(parent)
    win.resizable(False,False)
    win.configure(bg=C['card'])
    previous=parent.focus_get()
    grab=parent.grab_current()
    result=None
    panel=ttk.Frame(win,style='Card.TFrame',padding=(24,20))
    panel.pack(fill='both',expand=True)
    ttk.Label(panel,text=title,font='AstraTitle',style='Card.TLabel',
              foreground=C['red_t'] if danger else C['cyan']).pack(anchor='w')
    message=ttk.Label(panel,text=body,style='Card.TLabel',wraplength=width,justify='left')
    message.pack(anchor='w',pady=(12,16))
    if message.winfo_reqheight()>max(90,b-t-360):
        message.pack_forget()
        text=tk.Text(panel,width=24,height=3,wrap='char',font='AstraBody',bg=C['card'],fg=C['fg'],relief='flat')
        text.insert('end',body)
        text.configure(state='disabled')
        text.pack(fill='x',pady=(8,12))
    field=None
    if initial is not None:
        field=ttk.Entry(panel,width=24)
        hint=ttk.Label(panel,style='CardMuted.TLabel',font='AstraSmall',wraplength=width)
        field.insert(0,initial)
        field.selection_range(0,'end')
        field.pack(fill='x')
        hint.pack(anchor='w',pady=(5,14))
    def finish(value=None):
        nonlocal result
        if value is True and field is not None:
            if ok.instate(['disabled']):return 'break'
            value=field.get().strip()
            if not value:
                field.focus_set()
                return
        result=value
        win.destroy()
        return 'break'
    row=ttk.Frame(panel,style='Card.TFrame')
    row.pack(fill='x')
    ok=ttk.Button(row,text=action,style='Red.TButton' if danger else 'Blue.TButton',command=lambda:finish(True))
    cancel=ttk.Button(row,text='取消',command=finish)
    cancel.pack(side='left')
    ok.pack(side='right',padx=(14,0))
    if discard:
        ttk.Button(row,text='放弃更改',style='Red.TButton',command=lambda:finish(False)).pack(side='right',padx=(12,0))
    if field is not None:
        namevar=tk.StringVar(win,value=initial)
        field.configure(textvariable=namevar)
        def validate(*_):
            name=namevar.get().strip().replace('/','_').replace(chr(92),'_')
            conflict=any(key!=rename and key.casefold()==name.casefold() for key in existing)
            replace=conflict and overwrite and name in existing
            invalid=not name or conflict and not replace
            msg=('请输入方案名称' if not name else '同名方案已存在，下一步需确认覆盖' if replace
                 else '名称已被使用，请换一个名称' if conflict else '按 Enter 确认，Esc 取消')
            hint.configure(text=msg,foreground=C['red_t'] if invalid else C['orange_t'] if replace else C['muted'])
            field.state(['invalid' if invalid else '!invalid'])
            ok.configure(state='disabled' if invalid else 'normal')
        namevar.trace_add('write',validate)
        validate()
        field.selection_range(0,'end')
    def enter(event):
        if isinstance(event.widget,ttk.Button):event.widget.invoke()
        elif field is not None:finish(True)
        return 'break'
    win.bind('<Return>',enter)
    win.bind('<KP_Enter>',enter)
    win.bind('<Escape>',lambda e:finish())
    win.protocol('WM_DELETE_WINDOW',finish)
    win.update_idletasks()
    x=parent.winfo_rootx()+(parent.winfo_width()-win.winfo_reqwidth())//2
    y=parent.winfo_rooty()+(parent.winfo_height()-win.winfo_reqheight())//2
    from 界面组件.通用控件 import fit
    x,y=fit([x,y],(l+8,t+36,r-8,b-8),(win.winfo_reqwidth(),win.winfo_reqheight()))
    win.geometry(f'+{x}+{y}')
    win.deiconify()
    try:
        win.wait_visibility()
        win.grab_set()
        (field or cancel).focus_force()
        parent.wait_window(win)
    finally:
        if win.winfo_exists():win.destroy()
        if grab and grab.winfo_exists():grab.grab_set()
        if previous and previous.winfo_exists() and previous.winfo_viewable():previous.focus_set()
    return result


def show(a,manage=False):
    old=getattr(a,'_plans60',None)
    if old and old.winfo_exists():
        old.lift()
        old.reload60()
        return old
    previous_focus=a.root.focus_get()
    w=a._plans60=tk.Toplevel(a.root)
    w.withdraw()
    w.title('方案选择与管理')
    w.transient(a.root)
    w.configure(bg=C['bg'])
    from 界面组件.通用控件 import tool_window
    tool_window(w,(1020, 610),(750, 480),escape=False)
    initial_width=1020
    scale=w.winfo_fpixels('1i')/96
    head=ttk.Frame(w)
    head.pack(fill='x',padx=16,pady=(10,0))
    ttk.Label(head,text='本地方案',font='AstraTitle').pack(side='left')
    shortcuts=ttk.Label(head,font='AstraSmall',foreground=C['muted'])
    shortcuts.pack(side='right')
    def resize_header(event=None):
        short=(event.width if event else initial_width-32)<580*scale
        if getattr(head,'short',None)==short:return
        head.short=short
        shortcuts.configure(text='Ctrl+F 搜索   F2 改名' if short else 'Ctrl+F 搜索     F2 改名     Ctrl+D 复制     Esc 关闭')
    head.bind('<Configure>',resize_header)
    top=ttk.Frame(w)
    top.pack(fill='x',padx=14,pady=8)
    query=tk.StringVar(w)
    group=tk.StringVar(w,'全部')
    role=tk.StringVar(w,'全部角色')
    ttk.Label(top,text='搜索',font='AstraSmall').pack(side='left')
    search=ttk.Entry(top,textvariable=query,width=4)
    search.pack(side='left',fill='x',expand=True,padx=6)
    roles=ttk.Combobox(top,textvariable=role,state='readonly',width=8)
    roles.pack(side='left',padx=4)
    for value in ('全部','收藏','最近'):
        ttk.Radiobutton(top,text=value,value=value,variable=group).pack(side='left',padx=4)
    frame=ttk.Frame(w)
    # 固定操作区优先分配高度，列表使用剩余空间。
    frame.columnconfigure(0,weight=3,uniform='plans')

    frame.rowconfigure(0,weight=1)
    left=frame
    frame.columnconfigure(1,weight=0,uniform='')
    frame.columnconfigure(2,weight=2,uniform='plans')
    cols=('方案名称','角色','地图','模式')
    table=ttk.Treeview(left,show='headings',columns=cols,selectmode='browse',height=4)
    y=ttk.Scrollbar(left,command=table.yview)
    table.configure(yscrollcommand=y.set)
    y.grid(row=0,column=1,sticky='ns',padx=(0,12))
    table.grid(row=0,column=0,sticky='nsew')
    horizontal=ttk.Scrollbar(left,orient='horizontal',command=table.xview)
    def scroll_columns(lo,hi):
        horizontal.set(lo,hi)
        if float(hi)-float(lo)<0.999:
            if not horizontal.winfo_manager():horizontal.grid(row=1,column=0,sticky='ew')
        elif horizontal.winfo_manager():horizontal.grid_remove()
    table.configure(xscrollcommand=scroll_columns)
    for col,width in zip(cols,(200,85,140,88)):
        table.heading(col,text=col,anchor='w')
        table.column(col,width=round(width*scale),minwidth=round(width*scale*.85),anchor='w')
    table.tag_configure('current',foreground=C['cyan'])
    right=ttk.Frame(frame,style='Card.TFrame',padding=12)
    right.grid(row=0,column=2,sticky='nsew')

    detail=tk.Text(right,bg=C['card'],fg=C['fg'],font='AstraBody',height=5,width=10,
                   wrap='char',relief='flat',highlightthickness=0,pady=8,spacing3=6)
    detail.tag_configure('name',foreground=C['cyan'],font='AstraTitle',spacing3=14)
    detail.tag_configure('key',foreground=C['muted'])
    scroll=ttk.Scrollbar(right,command=detail.yview)
    scroll.pack(side='right',fill='y')
    detail.configure(yscrollcommand=scroll.set)
    detail.pack(fill='both',expand=True)
    actions=ttk.Frame(w)

    bottom=ttk.Frame(w)
    bottom.pack(side='bottom',fill='x',padx=14,pady=8)
    actions.pack(side='bottom',fill='x',padx=14,pady=(6,0))
    frame.pack(fill='both',expand=True,padx=14)
    status=ttk.Label(bottom,font='AstraSmall',width=1)
    names={}
    buttons={}
    def selected():
        return names.get((table.selection() or ('',))[0])
    def busy():
        return a.mode=='bot' or getattr(a,'bot_obj',None) is not None
    last_detail=None
    def notice():
        if getattr(a,'_config_status85',None)=='save_failed':return '保存失败，请检查磁盘和权限',C['red_t']
        if getattr(a,'_apply_error85',None):return '配置载入异常，请重新载入',C['red_t']
        if busy():return '运行中仅可查看和收藏',C['orange_t']
        if getattr(a,'dirty',False):return '有未保存的修改',C['orange_t']
        if getattr(a,'_deferred80',False):return '已保存，停止后载入',C['orange_t']
        return '双击使用选中方案',C['muted']
    def inspect(*_):
        nonlocal last_detail
        n=selected()
        state=(n,a.plan,busy(),n in getattr(a,'stars',set()),len(names),notice())
        if state==last_detail:return
        last_detail=state
        current=n and n==a.plan
        detail.config(state='normal')
        detail.delete('1.0','end')
        detail.insert('end','当前使用   ●\n' if current else '方案详情\n','key')
        if n in a.plans:
            r=describe(a,n)
            detail.insert('end',n+'\n','name')
            for label,value in [('角色',r[0]),('职业',r[1]),('地图',r[2]),('模式',r[4]),('预览流畅度',a.plans[n].get('PREVIEW_FPS','沿用全局设置')),('技能',r[5])]:
                if label in ('地图','预览流畅度'):detail.insert('end','─'*8+'\n','key')
                detail.insert('end',label+'    ','key')
                detail.insert('end',str(value or '未设置')+'\n')
            if r[3]:detail.insert('end','地图 ID    '+r[3],'key')
        else:
            detail.insert('end','没有匹配方案。可调整搜索条件，或直接新建、导入。')
        detail.config(state='disabled')
        for label,b in buttons.items():
            allowed=bool(n) if label=='收藏' else (not busy() and (
                label in ('导入','新建角色方案','当前另存为') or
                (n and (label in ('改名','复制','导出','删除') or current))))
            b.configure(state='normal' if allowed else 'disabled')
        buttons['收藏'].config(text='取消收藏' if n in getattr(a,'stars',set()) else '收藏')
        use.config(state='normal' if n and not busy() else 'disabled',
                   text='完成' if current else '使用选中方案')
        tip,color=notice()
        status.config(text=f'{len(names)} 个方案  ·  {tip}',foreground=color)
    resetting=False
    last_rows=None
    def fill(*_,prefer=None):
        nonlocal last_detail,last_rows
        if resetting:return
        previous=prefer or selected() or a.plan
        rows=listing(a,query.get(),group.get(),role.get())
        snapshot=(a.plan,[(n,r,n in getattr(a,'stars',set()),str(a.plans[n].get('PREVIEW_FPS'))) for n,r in rows])
        if snapshot==last_rows and previous==selected():
            inspect()
            return
        last_rows=snapshot
        last_detail=None
        names.clear()
        table.delete(*table.get_children())
        target=''
        for i,(name,r) in enumerate(rows):
            iid=str(i)
            names[iid]=name
            mark=('★ ' if name in getattr(a,'stars',set()) else '')+('● ' if name==a.plan else '')
            table.insert('','end',iid=iid,values=(mark+name,r[0],r[2],r[4]),
                         tags=('current',) if name==a.plan else ())
            if name==previous:
                target=iid
        if names:
            target=target or '0'
            table.selection_set(target)
            table.focus(target)
            table.see(target)
        inspect()

    def reload(prefer=None):
        options=['全部角色']+sorted({str(plan.get('PROFILE') or '未分组') for plan in a.plans.values()})
        if tuple(roles.cget('values'))!=tuple(options):roles['values']=options
        nonlocal resetting
        resetting=True
        try:
            if query.get():query.set('')
            if group.get()!='全部':group.set('全部')
            if role.get()!='全部角色':role.set('全部角色')
        finally:resetting=False
        fill(prefer=prefer or a.plan)
    w.reload60=reload

    def switch(*_):
        name=selected()
        if not name or busy() or name not in a.plans:
            return
        if name!=a.plan:
            note='当前有未保存的编辑，请先核对或取消后保存。' if getattr(a,'dirty',False) else '切换后将载入该方案的角色、地图与参数。'
            if not prompt(w,'切换方案',f'切换到「{name}」？\n{note}','确认切换'):return
            if busy() or name not in a.plans:return
            a.switch_plan(name)
            if w.winfo_exists():inspect()
        if name==a.plan:
            close()

    def act(label):
        name=selected()
        if label=='收藏' and name:
            a.stars.symmetric_difference_update([name])
            a.save_ui()
            fill()
            return
        if busy():
            inspect()
            return
        if label in ('改名','复制','导出','删除') and name in a.plans:
            if label=='复制':
                taken={n.casefold() for n in a.plans}
                base=name+'-副本'
                candidate=base
                i=1
                while candidate.casefold() in taken:
                    i+=1
                    candidate=base+str(i)
                hint='复制后切换到新方案。' if name==a.plan else '复制已保存的设置，当前方案保持不变。'
                while True:
                    candidate=prompt(w,'复制方案',hint,'创建副本',initial=candidate,existing=a.plans)
                    if not candidate or busy() or name not in a.plans:return
                    candidate=candidate.replace('/','_').replace(chr(92),'_')
                    if not any(n.casefold()==candidate.casefold() for n in a.plans):break
                    hint='名称已存在，请输入其他名称。'
                result=a.duplicate_plan(name,custom=candidate)
            else:
                result={'改名':a.rename_plan,'导出':a.export_plan,'删除':a.delete_plan}[label](name)
            if label=='导出':return
            if result:
                reload(prefer=result)
                return
        elif label=='覆盖保存' and name and name==a.plan:
            if prompt(w,'覆盖保存',f'用当前设置覆盖「{name}」？原方案参数将被替换。','确认覆盖',danger=True) and not busy() and name==a.plan:
                a.overwrite_plan()
        elif label=='当前另存为':
            a.new_plan()
        elif label=='新建角色方案':
            a.new_plan(fresh_role=True)
        elif label=='导入':
            a.import_plan_dialog()
        if w.winfo_exists():
            reload()
            w.lift()
    for label in ('改名','复制','覆盖保存','当前另存为','新建角色方案','导入','导出','删除','收藏'):
        b=ttk.Button(actions,text=label,width=0,padding=(6,5),style='Red.TButton' if label=='删除' else 'TButton',command=lambda k=label:act(k))
        b.grid(row=0,column=len(buttons),sticky='ew',padx=2,pady=2)
        buttons[label]=b
    def arrange(event=None):
        widths=[b.winfo_reqwidth()+4 for b in buttons.values()]
        count=next((k for k in (9,5,4,3) if sum(max(widths[i::k]) for i in range(k))<=(event.width if event else initial_width-28)),3)
        if getattr(actions,'_columns',None)==count:return
        actions._columns=count
        for i,b in enumerate(buttons.values()):
            actions.columnconfigure(i,weight=1 if i<count else 0)
            b.grid_configure(row=i//count,column=i%count,pady=2)
    for j in range(9):actions.columnconfigure(j,weight=1)
    actions._columns=9
    actions.bind('<Configure>',arrange)
    def close(*_):
        w.destroy()
        if previous_focus and previous_focus.winfo_exists() and previous_focus.winfo_viewable():
            previous_focus.focus_set()
        return 'break'
    w.protocol('WM_DELETE_WINDOW',close)
    use=ttk.Button(bottom,text='使用选中方案',style='Blue.TButton',command=switch)
    use.pack(side='right')
    ttk.Button(bottom,text='关闭',width=0,command=close).pack(side='right',padx=6)
    status.pack(side='left',expand=True,fill='x')
    def wrap_status(event):
        width=max(80,event.width-4)
        if int(status.cget('wraplength') or 0)!=width:status.configure(wraplength=width)
    status.bind('<Configure>',wrap_status)
    for v in (query,group,role):
        v.trace_add('write',fill)
    table.bind('<<TreeviewSelect>>',inspect)
    table.bind('<Double-1>',lambda ev:switch() if table.identify_row(ev.y) else None)
    table.bind('<Return>',switch)
    search.bind('<Return>',switch)
    w.bind('<Escape>',close)
    w.bind('<FocusIn>',lambda e:inspect() if e.widget is w else None)
    def find(event):
        search.focus_set()
        search.selection_range(0,'end')
        return 'break'
    w.bind('<Control-f>',find)
    search.bind('<Down>',lambda e:table.focus_set())
    for key,label in [('<F2>','改名'),('<Control-d>','复制'),('<Delete>','删除')]:
        table.bind(key,lambda event,k=label:(buttons[k].invoke(),'break')[1])
    reload()
    # 先用工作区裁剪后的宽度安排按钮，避免高 DPI 首次显示时从单行跳到多行。
    initial_width=max(1,min(1020,int(w.geometry().split('x')[0])))
    if initial_width<=1:initial_width=1020
    resize_header()
    arrange()
    if scale>1:
        horizontal.grid(row=1,column=0,sticky='ew')
        status.configure(wraplength=max(80,initial_width-50-use.winfo_reqwidth()-bottom.winfo_children()[-1].winfo_reqwidth()))
    w.update_idletasks()
    w.deiconify()
    (table if manage else search).focus_set()
    return w

def bind_picker(a,box):
    def open_picker(event):
        show(a)
        return 'break'
    for event in ('<Button-1>','<Return>','<Down>','<Up>','<space>','<Alt-Down>'):
        box.bind(event,open_picker)
    box.bind('<MouseWheel>',lambda e:'break')


def create(a):
    if a.mode=='bot' or getattr(a,'bot_obj',None) is not None:
        messagebox.showinfo('新建方案','请先停止挂机再新建方案。',parent=a.root)
        return
    a.new_plan()
