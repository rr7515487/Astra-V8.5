"""Small reusable Tk controls for read-only tables and window geometry."""
import re
from tkinter import ttk
import tkinter as tk

def sort_value(v):
    text=str(v).strip()
    found=re.fullmatch(r'([+-]?[0-9,.]+)\s*(万|%|秒|s|ms|px|/h)?',text)
    if found:
        try:
            n=float(found[1].replace(',',''))
            return (0,n*{'万':10000,'ms':.001}.get(found[2],1))
        except ValueError:pass
    return (2 if text in ('','—','未知') else 1,text.casefold())

def sortable(table):
    captions={k:table.heading(k,'text') for k in table['columns']}
    state={}
    def sort(k):
        reverse=state.get(k,False)
        state[k]=not reverse
        rows=list(table.get_children())
        rows.sort(key=lambda i:sort_value(table.set(i,k)),reverse=reverse)
        for i,item in enumerate(rows):table.move(item,'',i)
        for name,text in captions.items():table.heading(name,text=text+(' ↓' if reverse else ' ↑') if name==k else text)
    for k in captions:table.heading(k,command=lambda k=k:sort(k))
    return sort

def fit(saved,rect,sz):
    l,t,r,b=rect
    width,height=sz
    if not isinstance(saved,list) or len(saved)!=2 or not all(type(i)==int for i in saved):return None
    x,y=saved
    return max(l,min(x,r-width)),max(t,min(y,b-height))

def work_geometry(parent,size,minimum):
    from 界面组件.界面公共组件 import mini_work_area
    l,t,r,b=mini_work_area(parent)
    available=(max(1,r-l-32),max(1,b-t-64))
    actual=tuple(min(x,y) for x,y in zip(size,available))
    low=tuple(min(x,y) for x,y in zip(minimum,actual))
    px,py=parent.winfo_rootx(),parent.winfo_rooty()
    center=[px+(parent.winfo_width()-actual[0])//2,py+(parent.winfo_height()-actual[1])//2]
    pos=fit(center,(l+8,t+36,r-8,b-8),actual)
    return actual,low,pos


def tool_window(win,size,minimum=(620,420),escape=True):
    from 界面组件.主题设计 import PALETTE
    (width,height),low,(x,y)=work_geometry(win.master,size,minimum)
    win.configure(bg=PALETTE['page'])
    win.minsize(*low)
    win.geometry(f'{width}x{height}+{x}+{y}')
    if escape:
        def close(event):
            if event.widget.winfo_toplevel() is win:
                protocol=win.protocol("WM_DELETE_WINDOW")
                if protocol:win.tk.call(protocol)
                else:win.destroy()
                return 'break'
        win.bind('<Escape>',close,add='+')


def restore(a):
    from 界面组件.界面公共组件 import mini_work_area
    root=a.root
    def apply():
        if root.state()!='normal':return
        size=root.winfo_width(),root.winfo_height()
        if min(size)<100:return
        target=fit(a.prefs.get('position85'),mini_work_area(root),size)
        if target:root.geometry(f'+{target[0]}+{target[1]}')
    root.after_idle(apply)
