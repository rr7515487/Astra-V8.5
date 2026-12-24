"""Shared configuration checks and local revision viewer."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime
import math
import tkinter as tk
from tkinter import ttk,messagebox
import 配置与维护.配置存储 as astra_store

from 配置与维护.配置存储 import LIMITS, PAIRS, number, sanitize

def controls(root):
    for w in root.winfo_children():
        if isinstance(w,tk.Toplevel):continue
        if isinstance(w,(ttk.Spinbox,tk.Spinbox)):
            yield w
        yield from controls(w)

def validate(a):
    fields={str(v):(key,kind) for key,(v,kind) in a.vars.items()}
    for attr,label in [('v_loot_min','巡图最短间隔'),('v_loot_max','巡图最长间隔'),
                       ('v_dwell_min','最短停留'),('v_dwell_max','最长停留')]:
        if hasattr(a,attr):fields[str(getattr(a,attr))]=(label,'float')
    for w in controls(a.root):
        key,kind=fields.get(str(w.cget('textvariable')),('',''))
        if not key or kind not in ('int','float','optint') or w.cget('values'):continue
        lo,hi=float(w.cget('from')),float(w.cget('to'))
        if hi<=lo:continue
        value=w.get().strip()
        ok=(not value and kind=='optint') or (number(value,lo,hi) and
            (kind=='float' or float(value).is_integer()))
        if isinstance(w,ttk.Spinbox):
            w.state(['!invalid' if ok else 'invalid'])
            if not ok:
                if not hasattr(w,'prior85'):w.prior85=w.cget('style')
                ttk.Style(w).configure('Error85.TSpinbox',foreground='#ff6666')
                w.configure(style='Error85.TSpinbox')
            elif hasattr(w,'prior85'):w.configure(style=w.prior85)
        if not ok:
            name=LIMITS[key][-1] if key in LIMITS else key
            raise ValueError(f'{name} 请填写 {lo:g} 至 {hi:g} 的'+('数字' if kind=='float' else '整数'))

def differences(current,prior):
    lines=[]
    for key in sorted(set(current)|set(prior)):
        if key in current and key in prior and current[key]==prior[key]:continue
        if key in ('PLANS','PROFILES'):
            x,y=current.get(key,{}),prior.get(key,{})
            lines.append(('方案' if key=='PLANS' else '角色')+' · '+ '、'.join(
                n for n in sorted(set(x)|set(y)) if x.get(n)!=y.get(n)))
        elif key=='LOOT_ROUTE':
            lines.append('巡图拾取路线  '+str(len(current.get(key) or []))+' 站 → '+str(len(prior.get(key) or []))+' 站')
        elif key in LIMITS or key in PAIRS or key in ('LOOT_POLICY85','LOOT_AUTO_TIME85','MODE','PLAT_STYLE','SPEED_PCT','JUMP_PCT','SMART_PATROL','DENSITY_ORDER'):
            lines.append(f'{key}   {current.get(key,"默认")} → {prior.get(key,"默认")}')
        else:lines.append(key+'   '+('新增' if key not in current else '移除' if key not in prior else '已更改'))
    return lines

def snapshot85(a):
    if getattr(a,'mode','')=='bot' or getattr(a,'bot_obj',None) is not None:
        messagebox.showinfo('正在运行','请先停止，再更换地图、角色或方案。',parent=a.root)
        return None
    try:
        return deepcopy(a.collect_config()),getattr(a,'dirty',False)
    except (ValueError,OverflowError,tk.TclError,TypeError) as exc:
        messagebox.showerror('请先修正设置',str(exc),parent=a.root)
        return None

def load85(a,cfg):
    cfg=deepcopy(cfg)
    a._apply_loaded(cfg)
    a.plans=cfg.get('PLANS',{})
    a.plan=cfg.get('PLAN','') if cfg.get('PLAN') in a.plans else ''
    a._reload_map()
    a._reload_templates()
    a._plan_refresh_combo()
    if hasattr(a,'_quick_mode_view'):a._quick_mode_view()

def rollback85(a,snapshot):
    cfg,dirty=snapshot
    load85(a,cfg)
    a.dirty=dirty

def commit85(a,snapshot):
    if a.save_config(quiet=True) is not None:return True
    rollback85(a,snapshot)
    return False

def invalid_loot85(md,route):
    if not md:return []
    valid={p.id for p in md.platforms}
    return [str(i) for i,row in enumerate(route,1)
            if (row.get('p') if isinstance(row,dict) else row) not in valid]

def restore(a,data):
    if getattr(a,'mode','')=='bot' or getattr(a,'bot_obj',None):raise ValueError('请停止运行后再恢复')
    if getattr(a,'dirty',False):raise ValueError('请先处理当前未保存的修改')
    if not data or not any(k in data for k in ('MAP_JSON','PLANS','PROFILES')):
        raise ValueError('备份不完整')
    if any(not isinstance(x,dict) for k in ('PLANS','PROFILES') for x in data.get(k,{}).values()):
        raise ValueError('角色或方案格式错误')
    before=deepcopy(a.collect_config())
    data=deepcopy(data)
    for key in ('RUN_MODE','REMOTE_HOST','REMOTE_PORT','REMOTE_TOKEN','WINDOW_KEYWORD','CAPTURE_METHOD'):
        if key in before:data[key]=before[key]
    try:
        load85(a,sanitize(data,True))
        if data.get('MAP_JSON') and a.md is None:raise ValueError('备份引用的地图不可用')
        validate(a)
    except Exception:
        load85(a,before)
        a.dirty=False
        raise
    a.dirty=True

def history(a,path):
    path=Path(path)
    win=tk.Toplevel(a.root)
    win.title('配置修改记录')
    win.geometry('790x460')
    ttk.Label(win,text='当前磁盘设置 → 所选版本。恢复保留当前连接和采集参数，核对草稿后再保存。').pack(anchor='w',padx=12,pady=10)
    tools=ttk.Frame(win)
    tools.pack(side='bottom',fill='x',padx=10,pady=8)
    view=tk.Listbox(win,width=26,exportselection=False)
    view.pack(side='left',fill='y',padx=8)
    panel=tk.Text(win,wrap='word')
    scroll=ttk.Scrollbar(win,command=panel.yview)
    scroll.pack(side='right',fill='y')
    panel.configure(yscrollcommand=scroll.set)
    panel.pack(fill='both',expand=True)
    records=astra_store.history(path)
    for item in records:
        try:stamp=datetime.fromtimestamp(int(item.stem.split('-')[-1])/1e9).strftime('%Y-%m-%d %H:%M:%S')
        except (ValueError,OverflowError,OSError):stamp=item.name
        view.insert('end',stamp)
    def load():
        item=records[view.curselection()[0]]
        if item.is_symlink() or item.stat().st_size>32000000:raise ValueError('不支持该备份')
        return astra_store.read(item)
    def show(*_):
        button.state(['disabled'])
        try:
            lines=differences(astra_store.read(path),load()) if records else ['暂无历史记录']
            if lines and records:button.state(['!disabled'])
        except Exception as ex:lines=['备份不可用 '+str(ex)]
        panel.configure(state='normal')
        panel.delete('1.0','end')
        panel.insert('end','\n'.join(lines) or '与当前设置一致')
        panel.configure(state='disabled')
    def choose():
        try:
            if not messagebox.askyesno('恢复到草稿','载入所选版本的角色、方案与设置？保存前不会写入磁盘。',parent=win):return
            restore(a,load())
        except Exception as ex:return messagebox.showerror('无法恢复',str(ex),parent=win)
        win.destroy()
        messagebox.showinfo('已载入历史草稿','请核对设置后点击保存设置。',parent=a.root)
    button=ttk.Button(tools,text='恢复到草稿',command=choose)
    button.pack(side='right')
    view.bind('<<ListboxSelect>>',show)
    if records:view.selection_set(0)
    show()
    return win
