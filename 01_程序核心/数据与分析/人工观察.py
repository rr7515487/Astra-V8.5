"""Independent manual observations. No learned value is applied by the runtime."""
from 配置与维护 import 目录布局 as _layout
import json
import math
import statistics
import time
import tkinter as tk
from tkinter import ttk
from pathlib import Path
import 配置与维护.配置存储 as astra_store

def scope(row,role,weapon,buff,client):
    return [str(client),str(role),str(row['job_file']),int(row['id']),int(row['lv']),str(weapon),str(buff).strip()]

def observation(values):
    raw={}
    for key,high in [('前',4000),('后',4000),('上',4000),('下',4000),('基础攻速档',99),
                     ('末次命中',60000),('可移动',60000),('可再施放',60000)]:
        v=str(values.get(key,'')).strip()
        if not v:continue
        if not v.isdecimal() or len(v)>6 or not 0<=int(v)<=high:
            raise ValueError(f'{key} 请填写 0 至 {high} 的整数')
        raw[key]=int(v)
    if not raw:raise ValueError('请至少记录一项，没测到的值留空')
    if '末次命中' in raw:
        for k,label in [('可移动','移动后摇'),('可再施放','连招后摇')]:
            if k in raw:
                if raw[k]<raw['末次命中']:raise ValueError('时刻顺序有误，不能从重叠动作推算后摇')
                raw[label]=raw[k]-raw['末次命中']
    return raw

def summarize(records,group):
    found=[r['values'] for r in records if r.get('group')==group]
    if not found:return '暂无同条件样本'
    keys=sorted(set().union(*(r.keys() for r in found)))
    lines=[]
    for key in keys:
        xs=[r[key] for r in found if key in r]
        lines.append(f'{key}   中位 {statistics.median(xs):g}   范围 {min(xs)}–{max(xs)}   n={len(xs)}')
    return '\n'.join(lines)

def read_records(path):
    if not path.exists():return []
    data=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(data,list) or not all(isinstance(r,dict) and isinstance(r.get('values'),dict)
        and all(type(v)==int and 0<=v<=60000 for v in r['values'].values()) for r in data):
        raise ValueError('记录格式异常，已停止写入')
    return data

def save(path,group,values,source):
    values=observation(values)
    if not group[-1] or not source.strip():raise ValueError('请注明增益条件和样本依据')
    if not group[-2]:raise ValueError('请先选择具体武器编号')
    data=read_records(path)
    data.append(dict(group=group,values=values,source=source.strip()[:180],time=time.strftime('%Y-%m-%d %H:%M:%S')))
    path.parent.mkdir(exist_ok=True,parents=True)
    astra_store.atomic(path,json.dumps(data,ensure_ascii=False).encode('utf8'))

def open_samples(parent,row,role,folder):
    import 数据与分析.技能目录 as catalog85
    path=_layout.locate((_layout.CORE if folder==_layout.locate(_layout.CORE/'国服资料库') else folder.parent)/'学习数据')/'技能观测85.json'
    w=tk.Toplevel(parent)
    w.title(f"实测记录 · {row['name']} Lv.{row['lv']}  /  {role}")
    w.transient(parent)
    panel=ttk.Frame(w,padding=13)
    panel.pack(fill='both',expand=True)
    try:
        index=json.loads((folder/'武器目录85.json').read_text(encoding='utf8'))
        codes=index['ids']
        client=index['catalog_sha256']
    except (OSError,ValueError,KeyError,TypeError):
        ttk.Label(panel,text='武器目录不可用，未写入任何数据。').pack()
        return w
    need=catalog85.facts(row)['weapon']
    allowed=[k for k in codes if not need or k.startswith(f'01{need}')]
    ttk.Label(panel,text=f'武器目录 {len(allowed)} 项    索引 {client[:12]}    仅记录，不更改技能或键位').grid(row=0,column=0,columnspan=4,sticky='w')
    items={}
    for i,k in enumerate(('武器编号','增益条件','前','后','上','下','基础攻速档','末次命中','可移动','可再施放')):
        r,c=1+i//2,(i%2)*2
        ttk.Label(panel,text=k).grid(row=r,column=c,padx=6,pady=5,sticky='w')
        v=items[k]=tk.StringVar(w)
        field=ttk.Combobox(panel,textvariable=v,values=allowed,width=16) if i==0 else ttk.Entry(panel,textvariable=v,width=18)
        field.grid(row=r,column=c+1,padx=4)
    ttk.Label(panel,text='方向范围按像素记录。后三个时刻为同次起手后的毫秒数。\n无增益请填“无”。没测到的留空，按键间隔不能代替后摇。').grid(row=6,column=0,columnspan=4,sticky='w',pady=6)
    ttk.Label(panel,text='样本依据').grid(row=7,column=0)
    source=ttk.Entry(panel)
    source.grid(row=7,column=1,columnspan=3,sticky='ew')
    note=ttk.Label(panel,text='选择武器并输入增益条件，查看同条件样本。')
    note.grid(row=9,column=0,columnspan=4,sticky='w',pady=8)
    def refresh(commit=False):
        try:
            values={k:v.get() for k,v in items.items()}
            code=values['武器编号'].strip().zfill(8)
            if code not in allowed:raise ValueError('请选择目录中与技能相符的武器编号')
            group=scope(row,role,code,values['增益条件'],client)
            if commit:save(path,group,values,source.get())
            note.config(text=('已记录，未应用到方案\n' if commit else '')+summarize(read_records(path),group))
        except (ValueError,OSError) as exc:note.config(text=str(exc))
    ttk.Button(panel,text='查看同条件样本',command=refresh).grid(row=8,column=1,pady=6)
    ttk.Button(panel,text='记录这次实测',command=lambda:refresh(True)).grid(row=8,column=3)
    return w
