from 配置与维护 import 目录布局 as _layout
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
import math, statistics
from 数据与分析.学习记录 import MODES,LIMITS,settings,read,Learner,checked,backups,replace_archive,roll_back,safe_file
from 配置与维护.运行会话 import atomic
from 数据与分析.运行报告 import report

def open_center(app,root):
    old=getattr(app,'learning_window',None)
    if old and old.winfo_exists():old.lift();return
    root=Path(root)
    w=app.learning_window=tk.Toplevel(app.root)
    w.title('Astra   /   学习与运行诊断')
    from 界面组件.通用控件 import tool_window
    tool_window(w,(910, 560),(730, 440),escape=True)
    from 界面组件.主题设计 import PALETTE as C
    from 配置与维护.方案管理 import prompt
    bar=ttk.Frame(w);bar.pack(fill='x',padx=12,pady=8)
    status=ttk.Label(bar,foreground=C['muted'],wraplength=300)
    status.pack(side='right',padx=8)
    sel=ttk.Combobox(bar,state='readonly',width=16)
    sel.pack(side='left',fill='x',expand=True)
    bar=ttk.Frame(w)
    bar.pack(fill='x',padx=8)
    for i in range(4):bar.columnconfigure(i,weight=1,uniform='tools')
    book=ttk.Notebook(w);book.pack(expand=True,fill='both',padx=12,pady=6)
    def tab(name):
        f=ttk.Frame(book);book.add(f,text='  '+name+'  ');return f
    diag,learn,history,maint=map(tab,['运行诊断','智能学习','近期对比','体检与归档'])
    mode,off=settings(root)
    opt=ttk.Frame(learn);opt.pack(fill='x',pady=6)
    choice=ttk.Combobox(opt,values=MODES,state='readonly',width=12);choice.set(mode);choice.pack(side='left')
    checks=ttk.Frame(learn);checks.pack(anchor='w')
    options={}
    columns=4 if w.winfo_fpixels('1i')>130 else 6
    for i,k in enumerate(LIMITS):
        options[k]=tk.BooleanVar(w,k not in off)
        ttk.Checkbutton(checks,text=k,variable=options[k]).grid(row=i//columns,column=i%columns,padx=5,sticky='w')
    def save():
        atomic(_layout.locate(root/'学习数据')/'设置.json',dict(mode=choice.get(),off=[k for k,v in options.items() if not v.get()]))
        status.config(text='已保存，下次启动挂机生效')
    def btn(parent,text,cmd):
        if parent is bar:
            col=len(parent.winfo_children())
            ttk.Button(parent,text=text,width=6,command=cmd).grid(row=0,column=col,sticky='ew',padx=4)
        else:
            ttk.Button(parent,text=text,command=cmd,width=max(5,2*len(text))).pack(side='left',padx=4)
    btn(opt,'保存学习设置',save)
    ttk.Label(opt,wraplength=280,text='取消勾选可锁定该类参数。试验未通过自动回退。').pack(side='left')
    actions=ttk.Frame(learn);actions.pack(fill='x',pady=5)
    def pane(parent):
        return ScrolledText(parent,background=C['card'],foreground=C['fg'],insertbackground=C['cyan'],relief='flat',font='AstraBody',padx=12,pady=10,wrap='word',height=6)
    maintenance_controls=ttk.Frame(maint);maintenance_controls.pack(fill='x',pady=6)
    a,b,c,health_text=map(pane,[diag,learn,history,maint])
    for t in (a,b,c,health_text):t.pack(expand=True,fill='both')
    def show(t,s):
        t.config(state='normal');t.delete('1.0','end');t.insert('end',s);t.config(state='disabled')
    from 配置与维护.本地维护 import health,archive_text
    btn(maintenance_controls,'只读环境体检',lambda:show(health_text,health(root,list(getattr(getattr(app,'resources',None),'history',())))))
    btn(maintenance_controls,'预览可归档文件',lambda:show(health_text,archive_text(root)))
    show(health_text,'点击体检或预览。不连接代理，不操作游戏，不删除任何文件。')
    current={}
    def manage(action):
        try:
            if not current:raise ValueError('请先选择有效记录')
            key=current['key'];path=Learner(root,key,None).path
            if action=='导出':
                obj=checked(read(path),key)
                dest=filedialog.asksaveasfilename(parent=w,defaultextension='.json',initialfile='学习备份.json')
                if dest:atomic(Path(dest),obj)
                return
            if app.bot_obj is not None:raise ValueError('请停止挂机后再修改学习档案')
            if action=='回滚':
                from tkinter import simpledialog
                versions=backups(path)
                if safe_file(path.with_suffix('.bak')):versions.append(path.with_suffix('.bak'))
                if not versions:raise ValueError('当前角色和地图没有可回滚的备份')
                shown=versions[:12]
                labels=[p.name.removeprefix(path.stem+'.').removesuffix('.bak.json') for p in shown]
                selection=simpledialog.askinteger('回滚学习档案',
                    '\n'.join(f'{i+1}. {v}' for i,v in enumerate(labels)),
                    parent=w,minvalue=1,maxvalue=len(shown))
                if selection is not None and prompt(w,action,'恢复所选学习版本？当前版本会另存一份备份。','确认恢复',danger=True):
                    roll_back(path,key,shown[selection-1]);refresh()
                return
            if action=='导入':
                source=filedialog.askopenfilename(parent=w,filetypes=[('学习档案','*.json')])
                if not source:return
                if Path(source).stat().st_size>4000000:raise ValueError('文件过大')
                obj=checked(read(Path(source)),key)
            else:obj=dict(schema=1,key=key,rows={})
            if prompt(w,action,'替换当前地图与角色的学习档案？原数据会另存为独立备份。','确认替换',danger=True):
                replace_archive(path,key,obj);refresh()
        except Exception as e:messagebox.showerror('学习档案',str(e),parent=w)
    for label in ('导出','导入','重置','回滚'):btn(actions,label,lambda x=label:manage(x))
    ttk.Label(actions,wraplength=250,text='按所选记录匹配档案，显示最近落盘值。').pack(side='left')
    comparison=[]
    def refresh(*_):
        folder=_layout.locate(root/'运行分析')
        files=sorted(folder.glob('????????_??????_??????.json'),reverse=True)[:60]
        latest='当前 / 最近一次'
        choices=[latest]+[p.stem for p in files]
        sel.config(values=choices)
        if sel.get() not in choices:sel.current(0)
        j=getattr(app.bot_obj,'journal',None)
        ds=[read(p) for p in files]
        ds=[d for d in ds if isinstance(d.get('key'),list) and d['key'] and 'times' in d]
        d=j.data() if j and sel.current()==0 else next((r for r in ds if sel.current()==0 or r.get('id')==sel.get()),{})
        comparison[:]=ds
        current.clear();current.update(d)
        status.config(text='地图 '+str(d['key'][0]) if d else '暂无记录')
        show(a,report(d) if d else '启动挂机后点刷新。停止时自动保存运行报告。')
        rows=Learner(root,d['key'],None).rows if d else {}
        from 数据与分析.运行分析 import confidence, compare
        lines=['项目     样本数    近期中位数    已采纳值    采纳 / 回退    样本稳定性']
        for k,r in rows.items():
            lines.append(f"{k}    {r['n']}    {statistics.median(r['x'] or [0]):.3f}    {r.get('best','—')}    {r['accepted']} / {r['reverted']}    {confidence(r)}")
        show(b,'\n'.join(lines) if rows else '默认仅记录，约每 15 秒保存。关闭后不应用本模块的学习值。')
        lines=['运行时间    学习模式    有效秒    可归属经验/小时    移动寻路观察占比    寻路成功率']
        for r in ds:
            if d and r['key']!=d['key']:continue
            lines.append(compare(r))
        show(c,'\n'.join(lines))
    import 数据与分析.效率对比 as efficiency64
    btn(bar,'刷新',refresh)
    btn(bar,'效率对比',lambda:efficiency64.open_panel(app,w))
    import 数据与分析.复盘工具 as review40
    btn(bar,'平台收益',lambda:review40.heat(w,current,comparison))
    def replay():
        from 战斗与巡逻.巡逻回放 import open_video
        open_video(w,_layout.locate(root/'日志'))
    btn(bar,'录像回放',replay)
    ttk.Label(history,text='只比较同地图、同角色、同方案及同物理参数的记录。').pack(anchor='w')
    sel.bind('<<ComboboxSelected>>',refresh)
    refresh()
    return w
