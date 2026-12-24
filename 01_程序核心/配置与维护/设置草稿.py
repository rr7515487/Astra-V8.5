"""Draft-only settings assistant. Track typed scalar fields separately from credentials and profiles."""
import math
import tkinter as tk
from tkinter import ttk
from 界面组件.界面公共组件 import C,bot

BOUND=('PLAT_X_MIN','PLAT_X_MAX','PLAT_X')
def bounds(p,left,right,anchor,margin):
    lo,hi=p.x_min,p.x_max
    m=int(margin) if hi-lo>margin*3 else 0
    a,b,x=[int(v) if str(v).strip() else None for v in (left,right,anchor)]
    a=lo+m if a is None else a
    b=hi-m if b is None else b
    if not lo<=a<b<=hi:raise ValueError(f'左右界须递增且在 {lo} 至 {hi} 内')
    if x is not None and not a<=x<=b:raise ValueError('站位须在左右界内')
    return a,b,x if x is not None else (a+b)/2

def area(a):
    get=lambda k:str(a.vars[k][0].get()).strip()
    p=next((p for p in getattr(a.md,'platforms',[]) if str(p.id)==get('PLAT_PLATFORM')),None)
    if not p:raise ValueError('请选择巡逻平台')
    return p,bounds(p,*(get(k) for k in BOUND),bot.WALK_SAFE_MARGIN)

def widgets(parent):
    for child in parent.winfo_children():
        if not isinstance(child,tk.Toplevel):
            yield child
            yield from widgets(child)

class Draft:
    def __init__(self,a):
        self.a=a
        self.fields={}
        self.active=None
        self.last=None
        self.names={}
        self.recent=[]
        self.keymap={str(v):k for k,(v,t) in a.vars.items() if t in ('int','float','optint') and k not in ('REMOTE_PORT','PLAT_PLATFORM','GR_HOME_PLATFORM','HOME_PLATFORM')}
        for page,box in a.pages.items():
            for w in widgets(box):
                if not isinstance(w,(ttk.Entry,tk.Entry,ttk.Spinbox,tk.Spinbox)):continue
                k=self.keymap.get(str(w.cget('textvariable')))
                if k is None:continue
                self.fields.setdefault(k,[]).append((page,w))
                if getattr(w,"_caption85",None):
                    self.names[k]=w._caption85
                    continue
                parent=w
                for step in range(3):
                    if parent.winfo_manager()=='grid':
                        row=parent.grid_info()['row']
                        name=next((x.cget('text') for x in sorted(parent.master.grid_slaves(row=row),key=lambda x:int(x.grid_info()['column']),reverse=True) if int(x.grid_info()['column'])<int(parent.grid_info()['column']) and isinstance(x,(ttk.Label,tk.Label)) and x.cget('text')),None)
                        if name:
                            self.names[k]=name
                            break
                    parent=parent.master
        self.limits={}
        self.marked=set()
        for key,items in self.fields.items():
            for _,widget in items:
                if isinstance(widget,(ttk.Spinbox,tk.Spinbox)) and not widget.cget("values"):
                    lo,hi=float(widget.cget("from")),float(widget.cget("to"))
                    if lo<hi:self.limits[key]=(lo,hi)
        self.base=self.values()
        self.defaults={k:('' if k in BOUND else getattr(a,'_defaults85',{}).get(k)) for k in self.fields}
        self.previous=dict(self.base)
        self.suspend=False
        self.job=None
        style=ttk.Style(a.root)
        for typ in ('TEntry','TSpinbox','TCombobox'):
            style.configure('Invalid85.'+typ,foreground='#ff8585')
            style.configure('Draft85.'+typ,foreground='#ffd782')
        row=ttk.Frame(a.page_canvas.master.master)
        row.pack(side='bottom',fill='x',before=a.page_canvas.master,padx=10,pady=5)
        self.status=ttk.Button(row,text='参数差异',width=0,command=self.diff)
        self.status.pack(side='left')
        ttk.Button(row,text='撤销本次',width=0,command=self.undo).pack(side='left',padx=3)
        ttk.Button(row,text='保存设置',width=0,style='Blue.TButton',command=a.save_config).pack(side='right')
        self.effect=ttk.Label(row,foreground=C['muted'])
        self.effect.pack(side='right',padx=6)
        row.bind('<Configure>',lambda e:self.effect.configure(wraplength=max(100,e.width-round(257*a._ui_scale85))))
        self.expert=tk.BooleanVar(a.root,value=bool(getattr(a,'prefs',{}).get('expert85',False)))
        ttk.Checkbutton(row,text='专家',variable=self.expert,command=self.toggle).pack(side='left')
        self.panel=tk.Frame(a.sidebar,bg=C['card'])
        self.panel.pack(fill='x',after=a.pip,pady=4)
        self.note=tk.Label(self.panel,justify='left',anchor='w',fg=C['cyan'],bg=C['card'],wraplength=225)
        self.note.pack(fill='x',padx=7,pady=5)
        self.panel.bind('<Configure>',lambda e:self.note.configure(wraplength=max(170,e.width-14)))
        self.plot=tk.Canvas(self.panel,width=1,height=59,bg=C['plot'],highlightthickness=0)
        self.plot.bind('<Configure>',lambda e:self.draw())
        controls=ttk.Frame(self.panel)
        controls.pack(fill='x')
        for name,cmd in [('恢复原值',lambda:self.restore(False)),('默认值',lambda:self.restore(True)),('教程',lambda:__import__('界面组件.工作台',fromlist=['help_page']).help_page(a))]:
            button=ttk.Button(controls,text=name,width=1,command=cmd,padding=(2,4))
            col=controls.grid_size()[0]
            controls.columnconfigure(col,weight=len(name),uniform='actions')
            button.grid(row=0,column=col,sticky='ew')
        for k in self.fields:a.vars[k][0].trace_add('write',lambda *_,key=k:self.edited(key))
        a.root.bind('<FocusIn>',self.focus,add='+')
        a.root.bind('<Control-z>',self.ctrl_z,add='+')
        # 构建页面后才载入旧配置，按实际运行方式恢复连接分组。
        for section,(_,title,_) in a._folds.items():
            if section.master is a.pages["共用·基本设定"] and title.startswith("②"):
                section.initial_open85=a.vars["RUN_MODE"][0].get()=="双机"
                a._fold_section(section,self.expert.get() or section.initial_open85)
            elif self.expert.get():
                a._fold_section(section,True)
        self.refresh()

    def values(self):
        return {k:str(self.a.root.getvar(str(self.a.vars[k][0]))) for k in self.fields}

    def checkpoint(self):
        self.base=self.values()
        self.previous=dict(self.base)
        self.recent.clear()
        self.a.root.after_idle(self.refresh)
        self.refresh()

    def edited(self,k):
        now=str(self.a.root.getvar(str(self.a.vars[k][0])))
        old=self.previous[k]
        if not self.suspend and now!=old and self.active==k:
            if not self.recent or self.recent[-1][0]!=k:
                self.recent.append((k,old))
                self.recent=self.recent[-50:]
        self.previous[k]=now
        if self.job is None:self.job=self.a.root.after_idle(self.refresh)

    def focus(self,event):
        w=event.widget
        if isinstance(w,(ttk.Entry,tk.Entry,ttk.Spinbox,tk.Spinbox)):
            k=self.keymap.get(str(w.cget('textvariable')))
            if k in self.fields:
                self.active=k
                self.refresh()

    def toggle(self):
        if hasattr(self.a,'prefs'):self.a.save_ui('expert85',self.expert.get())
        for section,(button,title,rows) in self.a._folds.items():
            self.a._fold_section(section,self.expert.get() or section.initial_open85)
        self.refresh()

    def switch(self):
        self.active=None
        self.refresh()

    def draw(self):
        c=self.plot
        c.delete('all')
        try:p,(l,r,x)=area(self.a)
        except (ValueError,tk.TclError):
            c.create_text(8,26,text='请核对平台和边界',anchor='w',fill='#ff9b81')
            return
        w=max(120,c.winfo_width())
        px=lambda i:12+(w-24)*(i-p.x_min)/max(1,p.x_max-p.x_min)
        c.create_line(12,30,w-12,30,width=4,fill='#344957')
        c.create_line(px(l),30,px(r),30,width=5,fill=C['cyan'])
        c.create_line(px(x),18,px(x),40,width=2,fill='#ffce60')
        c.create_text(w/2,10,text=f'P{p.id}   {l:g}  至  {r:g}',fill=C['fg'])
        c.create_text(w/2,48,text=f'站位 {x:g}   ·   编辑预览',fill=C['muted'])

    def applied(self,k):
        cfg=getattr(self.a,"_applied80",None) or {}
        if k not in cfg:return "未确认"
        return "自动" if cfg[k] is None else str(cfg[k])

    def warning(self,k,raw):
        kind=self.a.vars[k][1]
        if not raw.strip() and kind=="optint":return ""
        try:value=float(raw)
        except (ValueError,OverflowError):return "请输入数字"
        if not math.isfinite(value):return "请输入有限数字"
        if kind!="float" and not value.is_integer():return "请输入整数"
        if k in self.limits:
            lo,hi=self.limits[k]
            if not lo<=value<=hi:return f"范围 {lo:g} 至 {hi:g}"
        return ""

    def sync_runtime(self):
        state=(self.a.mode,id(getattr(self.a,"_applied80",None)),
               getattr(self.a,"_deferred80",False),getattr(self.a,"_config_status85",None))
        if state!=getattr(self,"runtime_state",None):
            self.runtime_state=state
            self.refresh()

    def refresh(self):
        if self.job is not None:self.a.root.after_cancel(self.job)
        self.job=None
        vals=self.values()
        page=self.a._cur_page
        changed={k for k in vals if vals[k]!=self.base[k]}
        errors={key:msg for key in changed if (msg:=self.warning(key,vals[key]))}
        self.status.config(text=f'数值改动 {len(changed)} 项  ›' if not errors else f'待修正 {len(errors)} 项  ›')
        pending=getattr(self.a,"_deferred80",False)
        failed=getattr(self.a,"_config_status85",None)=="save_failed" or getattr(self.a,"_apply_error85",None)
        self.effect.config(foreground=C["red_t"] if failed else C["orange_t"] if pending or changed else C["muted"],text="保存失败 · 请重试" if getattr(self.a,"_config_status85",None)=="save_failed" else "待重新载入" if getattr(self.a,"_apply_error85",None) else
                           "已保存 · 停止后载入" if pending else
                           "保存后停止时载入" if self.a.mode=="bot" else "保存后载入 · Ctrl+S")
        for k in changed | self.marked:
            for pg,w in self.fields[k]:
                if not isinstance(w,(ttk.Entry,ttk.Spinbox)):continue
                old=w.cget('style')
                typ=w.winfo_class()
                if old not in ('',typ,'Draft85.'+typ,'Invalid85.'+typ,'Error85.'+typ):continue
                style='Invalid85.'+typ if k in errors else 'Draft85.'+typ if k in changed else ''
                if old!=style:w.configure(style=style)
                if k not in errors:w.state(['!invalid'])
        self.marked=changed
        k=self.active
        text="参数对照  ·  选择数值查看范围和生效值"
        if k in vals:
            text=(f'{self.names.get(k,k)}\n最近生效    {self.applied(k)}'
                  f'\n载入 / 保存    {self.base[k] or "自动"}\n当前编辑    {vals[k] or ("自动" if self.a.vars[k][1]=="optint" else "空")}')
            if k in errors:text+='\n请修正  ·  '+errors[k]
            elif k in self.limits:
                lo,hi=self.limits[k]
                text+=f"\n允许 {lo:g} 至 {hi:g}"
            if k in BOUND:text+='\n留空沿用安全边界或范围中点'
            if self.expert.get():text+='\n'+k
        self.note.configure(text=text,fg=C["red_t"] if k in errors else C["cyan"])
        if page=='平台巡逻':
            self.plot.pack(after=self.note,fill='x')
            self.draw()
        else:self.plot.pack_forget()

    def set(self,k,value):
        if value is not None:
            self.a.vars[k][0].set(value)
            self.a.dirty=True

    def restore(self,default=False):
        k=self.active
        if k in self.base:
            val=(self.defaults if default else self.base).get(k)
            if val is None:self.note.config(text='该参数未提供默认值，保留当前值')
            else:self.set(k,val)

    def undo(self):
        self.suspend=True
        try:
            while self.recent:
                k,v=self.recent.pop()
                if self.previous[k]!=v:
                    self.active=k
                    self.set(k,v)
                    break
            else:self.note.config(text='当前没有可撤销的数值操作')
        finally:self.suspend=False

    def ctrl_z(self,e):
        if self.a._cur_page and any(e.widget is w for group in self.fields.values() for _,w in group):
            self.undo()
            return 'break'

    def diff(self):
        w=tk.Toplevel(self.a.root)
        w.title('数值差异 · 仅含数值编辑框')
        grid=ttk.Treeview(w,columns=('页签','参数','最近生效','载入 / 保存','当前编辑','校验'),show='headings',selectmode='browse')
        for col in grid['columns']:
            grid.heading(col,text=col)
            grid.column(col,width=150 if col in ("参数","校验") else 105)
        from 界面组件.通用控件 import sortable
        sortable(grid)
        grid.pack(fill='both',expand=True)
        def reload():
            grid.delete(*grid.get_children())
            for k,v in self.values().items():
                if self.base[k]!=v:
                    grid.insert('','end',iid=k,values=(self.fields[k][0][0],self.names.get(k,k),self.applied(k),self.base[k] or '自动',v or ('自动' if self.a.vars[k][1]=='optint' else '空'),self.warning(k,v) or '通过初检'))
        def pick(locate):
            if not grid.selection():return
            k=grid.selection()[0]
            if locate:
                page,control=self.fields[k][0]
                w.destroy()
                self.a._goto_control(page,control)
                self.active=k
                self.refresh()
            else:
                self.set(k,self.base[k])
                reload()
        reload()
        grid.bind('<Double-1>',lambda e:pick(True))
        ttk.Button(w,text='定位参数',command=lambda:pick(True)).pack(side='left')
        ttk.Button(w,text='恢复选中原值',command=lambda:pick(False)).pack(side='left')
        ttk.Button(w,text='关闭',command=w.destroy).pack(side='right')
        return w
