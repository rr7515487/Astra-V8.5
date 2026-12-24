"""Read-only comparison observer. Only aggregate counters go to disk."""
from 配置与维护 import 目录布局 as _layout
from 配置与维护.版本信息 import VERSION as ASTRA_VERSION
from pathlib import Path
from collections import Counter
import json,time
from 视觉识别.经验识别 import ExpStats
from 配置与维护.运行会话 import atomic

FILE=_layout.locate(Path(__file__).resolve().parents[1].joinpath('效率对比64.json'))
def identity(a):
    return [str(getattr(a,'profile','')),str(getattr(getattr(a,'md',None),'id','')),str(getattr(a,'plan','') or '默认')]

def bars(frame):
    import cv2
    from 视觉识别.战斗状态条 import bar
    roi=frame[65:-84,:, :3]
    if not roi.size:return []
    mask=cv2.inRange(roi,(0,128,0),(125,255,125))
    out=[]
    for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(c)
        if 2<=h<=7 and 2<=w<=46 and not (x<210 and y<155):
            hit=bar(roi,x+22,y+10)
            if hit and hit not in out:out.append(hit)
            if len(out)>=10:break
    return out

class Run:
    def __init__(self,key,mode,now):
        self.key,self.mode,self.start=key,mode,now
        self.date=time.strftime('%m-%d %H:%M')
        self.wall=time.time()
        self.epoch=None
        self.stats=ExpStats()
        self.last_r=None
        self.samples=self.changes=self.pulses=0
        self.prev=None
        self.pos=Counter()
        self.last_bars=[]
        self.bar_at=-1
        self.last_pulse=-1
        self.duration=Counter()
        self.extra={}
    def feed(self,r):
        if not r or r is self.last_r or not r.ok or r.exp is None or r.t<self.wall:return
        if self.last_r and r.t<=self.last_r.t:return
        before=self.stats.total()
        self.stats.feed(r)
        self.samples+=1
        if self.stats.total()>before:self.changes+=1
        self.last_r=r
    def observe(self,stamp,st):
        if stamp<self.start or self.prev and stamp<=self.prev[0]:return
        good=st and st.ok and getattr(st,'scroll_trusted',True) and st.x is not None
        pid=st.pid if good else None
        if self.prev:
            last,x,old=self.prev
            dt=stamp-last
            if dt<=.8 and good and x is not None:
                if st.on_ladder:phase='绳梯'
                elif pid is None:phase='空中'
                elif old!=pid or abs(st.x-x)>=6:phase='移动'
                else:phase='站立'
                if pid and old==pid:self.pos[str(pid)]+=dt
                self.duration[phase]+=dt
        self.prev=stamp,st.x if good else None,pid
    def pulse(self,stamp,rows):
        if stamp<=self.bar_at:return
        if stamp-self.bar_at<.6 and stamp-self.last_pulse>=.3:
            for hp,x,y in rows:
                hits=[v for v,u,w in self.last_bars if abs(u-x)<35 and abs(w-y)<15]
                if len(hits)==1 and hp<hits[0]-.04:
                    self.pulses+=1
                    self.last_pulse=stamp
                    break
        self.bar_at,self.last_bars=stamp,rows
    def snapshot(self,now):
        sec=max(0,now-self.start)
        return dict(key=self.key,mode=self.mode,date=self.date,seconds=round(sec,2),
            xp=self.stats.total(),samples=self.samples,changes=self.changes,pulses=self.pulses,
            gaps=self.stats.gaps,positions=dict(self.pos),times=dict(self.duration),extra=self.extra)

def history():
    try:data=json.loads(FILE.read_text(encoding='utf8'))
    except FileNotFoundError:return []
    if not isinstance(data,list):raise ValueError('历史格式异常，保留原文件')
    return data

def finish(a):
    run=getattr(a,'comparison64',None)
    if not run:return
    a.comparison64=None
    try:
        row=run.snapshot(time.monotonic())
        if row['seconds']>=1:
            atomic(FILE,(history()+[row])[-80:])
    except Exception as exc:
        a.compare_error64=f'对比保存失败 {exc}'

def start(a,mode):
    if getattr(a,'comparison64',None) or getattr(a,'_cd_job',None) is not None:return False
    if mode=='手动' and (a.mode!='preview' or time.monotonic()-getattr(a,'last_arrival',0)>1):return False
    if not getattr(a,'md',None):return False
    a.comparison64=Run(identity(a),mode,time.monotonic())
    a.comparison64.epoch=getattr(a,'_source_epoch',None)
    return True

def tick(a):
    run=getattr(a,'comparison64',None)
    if not run:return
    if run.mode=='手动' and time.monotonic()-run.start>=600:
        finish(a)
        return
    if run.key!=identity(a) or run.epoch!=getattr(a,'_source_epoch',None) or a.mode!=('preview' if run.mode=='手动' else 'bot'):
        finish(a)
        return
    with a.latest_lock:
        pair=a.latest
        stamp=getattr(a,'last_arrival',0)
    if not pair or pair[0] is None or not 0<=time.monotonic()-stamp<.6:return
    run.observe(stamp,pair[1])
    run.feed(getattr(a,'_exp_result',None))
    if run.mode!='手动':
        j=getattr(getattr(a,'bot_obj',None),'journal',None)
        if j:
            if not j.lock.acquire(False):return
            try:
                run.extra=dict(action=dict(j.time),flower=dict(j.flowers),
                    bars=j.count.get('有效射程样本',0),stalled=j.count.get('血量未下降',0),coverage=j.count.get('技能覆盖采样',0),platforms={str(i):dict(v) for i,v in j.platforms.items()})
            finally:j.lock.release()

def rate(row):
    if not row or row['samples']<2 or not row['seconds'] or row['samples']*5<row['seconds']:return None
    return row['xp']*3600/row['seconds']

def describe(row):
    if not row:return '暂无同角色、地图和方案的记录'
    sec=row['seconds']
    value=rate(row)
    text='等待经验读数' if value is None else f'{value/10000:.2f} 万/h'
    if sec<300:text+='  · 短样本'
    t=row['times']
    lines=[f"{row['date']}   {row['mode']}   {sec:.0f} 秒    +{row['xp']:,}   {text}",
        f"经验读数 {row['samples']}  漏段 {row['gaps']}  增长采样 {row['changes']}  血条下降波次 {row['pulses']}",
        '   '.join(f'{k} {t.get(k,0):.1f}s' for k in ('移动','站立','绳梯','空中'))+f"   未知 {max(0,sec-sum(t.values())):.1f}s",
        '驻留  '+'  '.join(f'P{k} {v:.0f}s' for k,v in sorted(row['positions'].items(),key=lambda kv:-kv[1])[:6])]
    extra=row['extra']
    if extra:
        action=extra['action']
        lines.append('按键与状态  '+'  '.join(f'{k} {v/max(1,sum(action.values())):.0%}' for k,v in action.items()))
        lines.append(f"群攻采样 {extra.get('coverage',0)}  射程样本 {extra['bars']}  血量未下降 {extra.get('stalled',0)}")
        f=extra['flower']
        known=f.get('有花秒',0)+f.get('无花秒',0)
        if known:lines.append(f"祈祷覆盖 {f.get('有花秒',0)/known:.1%}  可判读 {known:.0f}s")
        lines.append('平台经验  '+'  '.join(f"P{k} +{v.get('经验',0)}" for k,v in extra['platforms'].items()))
    return chr(10).join(lines)

def report(key,rows):
    rows=[r for r in rows if r['key']==key]
    manual=next((r for r in reversed(rows) if r['mode']=='手动'),None)
    auto=next((r for r in reversed(rows) if r['mode']!='手动'),None)
    m,b=rate(manual),rate(auto)
    diff='等待两组有效经验读数'
    if m and b is not None:
        diff=f'自动达到手动的 {b/m:.1%}    每小时差额 {(b-m)/10000:+.2f} 万'
    if b is not None:diff+=f'    距 70 万目标 {max(0,70-b/10000):.2f} 万/h'
    if manual and auto:
        for label in ('移动','绳梯','站立'):
            def share(row):
                return row['times'].get(label,0)/max(1,row['seconds'])
            diff+=f'  {label}占比差 {100*(share(auto)-share(manual)):+.1f}个百分点'
    lines=[' / '.join(key),diff,'手动记录',describe(manual),'自动记录',describe(auto),'最近记录']
    lines.extend(describe(r).splitlines()[0] for r in reversed(rows[-8:]))
    return chr(10).join(lines)

def open_panel(a,parent):
    import tkinter as tk
    from tkinter import ttk
    w=tk.Toplevel(parent)
    w.title(f'效率对比 · Astra {ASTRA_VERSION}')
    w.geometry('790x650')
    bg='#101c22'
    w.configure(bg=bg)
    barrow=tk.Frame(w,bg=bg)
    barrow.pack(fill='x',padx=14,pady=10)
    msg=tk.StringVar(w)
    def begin():
        msg.set('采样已开始' if start(a,'手动') else '请保持预览有新画面，并先结束挂机或倒计时')
    def end():
        if getattr(getattr(a,'comparison64',None),'mode',None)=='手动':
            finish(a)
            msg.set('手动采样已结束')
    import 数据与分析.录像分析 as movie65
    for name,cmd in [('录像学习',lambda:movie65.panel(w)),('开始手动采样 · 10 分钟',begin),('提前结束',end)]:
        ttk.Button(barrow,text=name,command=cmd).pack(side='left',padx=4)
    tk.Label(barrow,textvariable=msg,bg=bg,fg='#f0c17a').pack(side='left')
    tk.Label(w,text='手动采样只观察画面，关闭此窗口后继续。切换方案或地图配置会结束采样。'+chr(10)+
        '血条下降仅为战斗迹象，可能含队友伤害。站立含攻击，短样本仅供参考。',justify='left',bg=bg,fg='#a5bcc6').pack(anchor='w',padx=18)
    box=tk.Text(w,bg=bg,fg='#ddedf1',font=('微软雅黑',10),relief='flat',spacing3=4,wrap='char')
    box.pack(fill='both',expand=True,padx=16,pady=10)
    box.tag_configure('head',foreground='#5de1bd',font=('微软雅黑',11,'bold'))
    def refresh():
        r=getattr(a,'comparison64',None)
        try:
            rows=history()
            if r:rows.append(r.snapshot(time.monotonic()))
            content=report(identity(a),rows)
        except Exception as exc:content=f'历史记录读取失败 {exc}'
        if getattr(a,'compare_error64',None):msg.set(a.compare_error64)
        elif r:msg.set(f'{r.mode}采样中  {int(time.monotonic()-r.start)} 秒')
        elif '采样中' in msg.get():msg.set('已结束')
        pos=box.yview()[0]
        box.configure(state='normal')
        box.delete('1.0','end')
        for line in content.splitlines():
            box.insert('end',line+chr(10),'head' if line.endswith('记录') or line.startswith('自动达到') else ())
        box.configure(state='disabled')
        box.yview_moveto(pos)
        w.after(1000,refresh)
    refresh()
    return w
