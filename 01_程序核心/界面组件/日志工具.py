"""User-invoked log tools. Raw output remains owned by LogWriter85."""
import os
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from 数据与分析.日志分级 import LEVELS, sessions

def clipboard(app, value):
    if value:
        app.root.clipboard_clear()
        app.root.clipboard_append(value)

def history(app,base):
    from concurrent.futures import ThreadPoolExecutor
    win=tk.Toplevel(app.root)
    win.title('运行记录 · 双击打开所在目录')
    win.geometry('790x440')
    ttk.Label(win,text='按会话编号关联摘要、健康记录和增量证据。时间重叠的日志可能包含相邻会话。').pack(anchor='w',padx=12,pady=8)
    tree=ttk.Treeview(win,columns=('path',),show='tree headings')
    tree.heading('#0',text='会话 / 记录类型')
    tree.heading('path',text='文件或目录')
    tree.column('#0',width=235,stretch=False)
    bar=ttk.Scrollbar(win,command=tree.yview)
    bar.pack(side='right',fill='y')
    tree.configure(yscrollcommand=bar.set)
    tree.pack(fill='both',expand=True)
    targets={}
    def activate(event):
        path=targets.get(tree.identify_row(event.y))
        if not path:return
        try:
            folder=path if path.is_dir() else path.parent
            folder.resolve().relative_to(Path(base).resolve())
            os.startfile(str(folder))
        except (OSError,ValueError):
            messagebox.showwarning('运行记录','目录已轮转或无法打开',parent=win)
    tree.bind('<Double-1>',activate)
    pool=ThreadPoolExecutor(1,thread_name_prefix='日志索引')
    job=pool.submit(lambda:list(sessions(base)))
    pool.shutdown(wait=False)
    def poll():
        if not job.done():
            win.after(100,poll)
            return
        if job.exception() or not job.result():
            tree.insert('','end',text='读取失败' if job.exception() else '暂无会话记录')
            return
        for sid,items in job.result():
            group=tree.insert('','end',text=sid,open=not targets)
            for label,path in items:
                targets[tree.insert(group,'end',text=label,values=(path.name,))]=path
    poll()

def details(app):
    rows=list(app.log_book85.rows)
    if not rows:return
    n=int(app.txt_log.index('insert').split('.')[0])-1
    ids=list(app.log_ids85)
    if not 0<=n<len(ids):return
    start,end=ids[n]
    selected=[e for e in rows if start<=e.no<=end]
    if not selected:return
    win=tk.Toplevel(app.root)
    win.title('原始记录 · 包含折叠期间的上下文')
    from tkinter.scrolledtext import ScrolledText
    box=ScrolledText(win,width=90,height=18,wrap='word',bg=app.txt_log['bg'],fg=app.txt_log['fg'])
    box.pack(fill='both',expand=True)
    box.insert('end','\n'.join(e.raw for e in selected))
    box.configure(state='disabled')

def popup(app,base,event=None):
    if hasattr(app,'log_popup85'):app.log_popup85.destroy()
    menu=app.log_popup85=tk.Menu(app.root,tearoff=False)
    for level in LEVELS:
        menu.add_radiobutton(label=level,value=level,variable=app.level,command=app.save_ui)
    menu.add_separator()
    menu.add_checkbutton(label='仅看异常与恢复',variable=app.log_alert85,command=app._log_refilter)
    menu.add_checkbutton(label='自动滚动',variable=app.log_follow85,
        command=lambda:app.txt_log.see('end') if app.log_follow85.get() else None)
    def recent():
        clipboard(app,'\n'.join([e.text() for e in app.log_book85.rows if e.topic][-20:]))
    menu.add_command(label='复制最近 20 条异常与恢复',command=recent)
    menu.add_command(label='复制当前显示',command=lambda:clipboard(app,app.txt_log.get('1.0','end-1c')))
    menu.add_command(label='会话索引与截图…',command=lambda:history(app,base))
    menu.add_command(label='导出原始缓存',command=app.export_log)
    menu.add_command(label='清空显示缓存（保留磁盘记录）',command=app.clear_log)
    try:
        menu.tk_popup(*(app.root.winfo_pointerxy() if event is None else (event.x_root,event.y_root)))
    finally:
        menu.grab_release()
