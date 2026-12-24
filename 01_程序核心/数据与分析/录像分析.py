"""Offline observation only. No game, configuration or control dependencies."""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
import cv2 as cv
import numpy as np
from collections import Counter
from 视觉识别.经验识别 import ExpReader

def unit(a):
    a=a.astype(np.float32)
    a-=a.mean(axis=-1,keepdims=True)
    return a/np.maximum(1,np.linalg.norm(a,axis=-1,keepdims=True))

class Reader:
    def __init__(self):
        with np.load(_layout.locate(Path(__file__).resolve().parents[1].joinpath('hud65.npz'))) as db:
            self.anchor=db['anchor']
            self.mini=db['mini']
            self.bank=unit(db['bank'].reshape(-1,48))
            self.digits=db['digits']
        self.native=ExpReader()
        self.stream=False
        self.box=None
    def locate(self,f):
        h,w=f.shape[:2]
        g=f[:,:,1]
        if self.box:
            x,y=self.box
            if y+14<=h and x+28<=w and cv.matchTemplate(g[y:y+14,x:x+28],self.anchor,cv.TM_CCOEFF_NORMED)[0,0]>.85:
                return self.box
        self.box=None
        if w<800 or h<480:return
        top=h//2
        _,v,_,(x,y)=cv.minMaxLoc(cv.matchTemplate(g[top:],self.anchor,cv.TM_CCOEFF_NORMED))
        if v>.87:
            self.box=x,y+top
            return self.box
    def xp(self,cell):
        if cell.shape!=(8,46):return
        glyphs=np.stack([cell[:,round(j*5.64):round(j*5.64)+6] for j in range(8)])
        scores=unit(glyphs.reshape(8,-1))@self.bank.T
        best=scores.argmax(1)
        ids=self.digits[best]
        runner=np.where(self.digits[None,:]!=ids[:,None],scores,-1).max(1)
        if scores.max(1).min()<.73 or (scores.max(1)-runner).min()<.012:return
        return int(''.join(map(str,ids)))
    def read(self,f,t):
        box=self.locate(f)
        if not box:
            if self.stream:return None,None
            r=self.native.read(f,t+1)
            return (r.exp if r and r.ok else None),None
        self.stream=True
        x,y=box
        xp=self.xp(f[y+2:y+10,x+29:x+75,1])
        # Require the map title and game HUD at the same relative offset.
        if x<749 or y<677:return xp,None
        title=f[y-677:y-622,x-749:x-649,1]
        if cv.matchTemplate(title,self.mini,cv.TM_CCOEFF_NORMED)[0,0]<.84:return xp,None
        cut=f[y-619:y-505,x-748:x-650,:3]
        mask=cv.inRange(cut,(0,224,233),(135,255,255))
        dots=[(a+w/2,b+h/2) for a,b,w,h,n in cv.connectedComponentsWithStats(mask)[2][1:] if 3<=n<=40 and w<=9 and h<=9]
        return xp,dots[0] if len(dots)==1 else None

def summarize(rows,duration):
    # Repeated numbers only; don't bridge a level-up or a different character.
    stable=[]
    counts=Counter()
    for t,xp,_ in rows:
        if xp is None:continue
        counts[xp]+=1
        if counts[xp]==2:stable.append((t,xp))
    samples=[(t,x) for t,x,_ in rows if x is not None and counts[x]>=2]
    data=dict(seconds=round(duration,2),samples=len(samples),points=0,platforms={},route=[],xp=None)
    # A temporary regression with recovery in the next six seconds is
    # unreadable OCR, never subtract it from gain or infer a kill there.
    accepted=[]
    for i,(t,x) in enumerate(stable):
        if accepted and x<accepted[-1][1] and any(
                v>=accepted[-1][1] and u-t<=6 for u,v in stable[i+1:i+12]):
            data['discarded']=data.get('discarded',0)+1
            continue
        accepted.append((t,x))
    stable=accepted
    if len(stable)>=2 and samples[-1][1]==stable[-1][1]:
        t0,start=samples[0]
        t1,end=samples[-1]
        if t1-t0>=10 and all(0<=b-a<=max(1,s-r)*10000 for (r,a),(s,b) in zip(stable,stable[1:])) and end>=start:
            data.update(start=start,end=end,xp=end-start,span=round(t1-t0,2),hour=round((end-start)*3600/(t1-t0)))
    labels=[]
    for t,_,dot in rows:
        label=None
        if dot:
            data['points']+=1
            x,y=dot
            if y>=101:label='P1'
            elif 85<=y<=95 and (x<42 or x>60):label='P6' if x<42 else 'P7'
        labels.append(label)
    times=Counter()
    route=[]
    for j,(t,_,_) in enumerate(rows):
        k=labels[j]
        if not k or labels[max(0,j-2):j+3].count(k)<2:continue
        times[k]+=max(0,min(.5,duration-t))
        if not route or k!=route[-1][1] or t-route[-1][2]>3:
            route.append([round(t,1),k,t])
        else:route[-1][2]=t
    data.update(route=route,platforms=dict(times))
    return data

def trajectory85(path,fps,frames):
    """Use only the matching recorder sidecar. Never interpolate across gaps."""
    import json,re
    try:
        f=Path(str(path)+'.patrol.json')
        if not f.is_file() or f.stat().st_size>64*1024*1024:return []
        meta=json.loads(f.read_text('utf-8-sig'))
        if meta.get('frames')!=frames or not 1<=fps<=500:return []
        points=[]
        for index,text in meta['observations']:
            if not isinstance(index,int) or not 0<=index<frames or not isinstance(text,str):return []
            if points and index/fps<=points[-1][0]:return []
            match=re.match(r'^(P\d+) \((-?\d+), *-?\d+\)',text)
            points.append((index/fps,match[1] if match else None,int(match[2]) if match else None))
        return points
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return []

def movement85(points,seconds):
    from statistics import median
    dt=median([t[0]-s[0] for s,t in zip(points,points[1:])][:200] or [.5])
    dt=min(1.,dt)
    route=[]
    times=Counter()
    dist=Counter()
    flips=Counter()
    prev=None
    direction=0
    for t,p,x in points:
        if t>=seconds:break
        if p is None:
            prev=None
            continue
        times[p]+=min(dt,seconds-t)
        if prev and p==prev[1] and t-prev[0]<=dt*1.5:
            dx=x-prev[2]
            if abs(dx)<=max(96,540*(t-prev[0])):
                dist[p]+=abs(dx)
                if abs(dx)>=24:
                    sign=1 if dx>0 else -1
                    if direction and sign!=direction:flips[p]+=1
                    direction=sign
            else:direction=0
            route[-1][2]=t
        else:
            route.append([t,p,t])
            direction=0
        prev=t,p,x
    return dict(platforms=dict(times),route=route,points=sum(t<seconds and p is not None for t,p,x in points),
                distance=dict(dist),turns=dict(flips),interval=dt,source85=True)

def compare85(paths):
    groups=[]
    for path in paths:
        cap=cv.VideoCapture(str(path))
        try:
            fps=cap.get(cv.CAP_PROP_FPS)
            frames=cap.get(cv.CAP_PROP_FRAME_COUNT)
            points=trajectory85(path,fps,frames)
            if not points:raise ValueError('请选择两份带对应 .patrol.json 的内置录像')
            groups.append((points,frames/fps))
        finally:cap.release()
    span=min(g[1] for g in groups)
    lines=[f'等长对照 · 前 {span:.1f} 秒 · 请核对是否同地图、同角色']
    for path,(points,_) in zip(paths,groups):
        info=movement85(points,span)
        lines.append(Path(path).name)
        lines.extend(motion_lines85(info))
        for (a,b),durations in transfer_times85(points,span).items():
            from statistics import median
            lines.append(f"{a} → {b}  {len(durations)} 次  换层中位 {median(durations):.1f} 秒（按稳定站点采样）")
    return chr(10).join(lines)

def motion_lines85(info):
    lines=['同台水平位移为坐标累计值，折返按连续采样反向且位移至少 24 统计。']
    for p,sec in sorted(info['platforms'].items(),key=lambda item:-item[1]):
        dx=info['distance'].get(p,0)
        lines.append(f"{p}  {sec:.1f}秒  水平位移 {dx}  折返 {info['turns'].get(p,0)} 次")
    major=[p for a,p,b in info['route'] if b-a+info['interval']>=4]
    lines.append('主要停留顺序（至少4秒）  '+' → '.join(major[:50]))
    return lines

def analyze(path,progress=lambda n:None,cancel=lambda:False):
    cap=cv.VideoCapture(str(path))
    try:
        fps=cap.get(cv.CAP_PROP_FPS)
        total=cap.get(cv.CAP_PROP_FRAME_COUNT)
        if not cap.isOpened() or not 1<=fps<=500:raise ValueError('无法打开录像或读取帧率')
        reader=Reader()
        rows=[]
        i=0
        while cap.grab():
            if cancel():return
            if i>=round(len(rows)*fps/2):
                ok,f=cap.retrieve()
                xp,dot=reader.read(f,i/fps) if ok else (None,None)
                rows.append((i/fps,xp,dot))
                if len(rows)%10==1:progress(min(99,int(i*100/max(total,1))))
            i+=1
        if not rows:raise ValueError('录像没有可读取的帧')
        data=summarize(rows,i/fps)
        points=trajectory85(path,fps,total)
        if points and abs(i-total)<=1:data.update(movement85(points,i/fps))
        return data
    finally:cap.release()

def describe(d):
    from statistics import median
    s=d['seconds']
    lines=[f'录像 {s:.1f} 秒    经验有效采样 {d["samples"]}    小地图定位 {d["points"]} 次']
    if d['xp'] is not None:
        lines.append(f'经验 {d["start"]:,} → {d["end"]:,}    +{d["xp"]:,}    {d["span"]:.1f} 秒折算 {d["hour"]/10000:.2f} 万/h')
    else:lines.append('经验读数不连续或不足，未折算时薪')
    if d.get('discarded'):lines.append(f'排除短时经验回退 {d["discarded"]} 组，建议核对首尾读数。')
    if s<600:lines.append('短样本，建议再录制至少 10 分钟核对收益。')
    times=d['platforms']
    if d.get('source85'):
        lines.extend(motion_lines85(d))
        lines.append('内置录像轨迹 · 未知位置不算驻留，无法从坐标确认命中')
        if d.get('xp') and sum(d['distance'].values()) and d['span']>=.95*s:
            lines.append(f"每千单位水平位移经验约 {1000*d['xp']/sum(d['distance'].values()):.0f}")
        lines.extend(f'{int(a)//60:02d}:{int(a)%60:02d}  {p}  约 {b-a+d["interval"]:.1f} 秒' for a,p,b in d['route'] if b-a>=1)
    elif not times:
        lines.append('没有可靠的天空楼梯Ⅱ轨迹，未生成平台建议。')
    else:
        lines.extend(['天空楼梯Ⅱ · 小地图区域估算（含跳跃，不能确认击杀）',
            '    '.join(f'{k} {v:.1f}s' for k,v in times.items())+f'    过渡或未知 {max(0,s-sum(times.values())):.1f}s'])
        main=max(times,key=times.get)
        if sum(times.values())>=max(15,s*.5):
            lines.append(f'建议优先测试 {main} 为主平台，其他区域按怪群收益选择。')
            for k in times:
                visits=[b-a+.5 for a,p,b in d['route'] if p==k and b-a>=1]
                if visits:lines.append(f'{k} 较连续停留 {len(visits)} 段，中位时长 {median(visits):.1f}s')
        lines.append('路线片段（录像时间）')
        lines.extend(f'{int(a)//60:02d}:{int(a)%60:02d}   {p}   约 {b-a+.5:.1f} 秒' for a,p,b in d['route'])
    return chr(10).join(lines)

def panel(parent):
    import tkinter as tk
    from tkinter import filedialog,ttk
    import queue,threading
    from 配置与维护.运行会话 import atomic
    file=_layout.locate(Path(__file__).resolve().parents[1].joinpath('录像分析65.json'))
    w=tk.Toplevel(parent)
    w.title('手动录像学习 · 仅记录')
    w.geometry('710x535')
    w.configure(bg='#101c22')
    head=tk.Frame(w,bg='#101c22')
    head.pack(fill='x',padx=15,pady=12)
    msg=tk.StringVar(w,value='内置录像请保留同名 .patrol.json')
    output=tk.Text(w,bg='#101c22',fg='#ccebe5',relief='flat',font=('微软雅黑',11),spacing3=5)
    output.pack(fill='both',expand=True,padx=15,pady=10)
    def display(text):
        output.configure(state='normal')
        output.delete('1.0','end')
        output.insert('end',text)
        output.configure(state='disabled')
    display('选择手动录像后在本机分析。仅保存最近一次有效摘要，不修改巡逻方案。')
    if file.exists():
        import json
        try:display(describe(json.loads(file.read_text(encoding='utf8'))))
        except Exception:msg.set('上次摘要无法读取，可重新导入')
    cancelled=threading.Event()
    messages=queue.Queue()
    def start():
        path=filedialog.askopenfilename(parent=w,filetypes=[('录像','*.mp4 *.mkv *.avi *.mov')])
        if not path:return
        button.configure(state='disabled')
        pair.configure(state='disabled')
        msg.set('分析中…')
        def work():
            try:
                d=analyze(path,messages.put,cancelled.is_set)
                if d:messages.put(d)
            except Exception as exc:messages.put(str(exc))
        threading.Thread(target=work,daemon=True).start()
        w.after(100,poll)
    def poll():
        while not messages.empty():
            value=messages.get()
            if isinstance(value,int):
                msg.set(f'本机分析 {value}% · 关闭此窗口可取消')
                continue
            button.configure(state='normal')
            pair.configure(state='normal')
            if isinstance(value,tuple):
                display(value[0])
                msg.set('只读对照 · 未修改方案')
                return
            if isinstance(value,str):msg.set('读取失败');display(value)
            else:
                display(describe(value))
                msg.set('已完成 · 仅记录，未应用参数')
                if value['xp'] is not None or value['platforms']:
                    try:atomic(file,value)
                    except OSError:msg.set('分析完成，摘要保存失败')
            return
        w.after(100,poll)
    button=ttk.Button(head,text='导入手动录像',command=start)
    button.pack(side='left')
    def compare():
        paths=filedialog.askopenfilenames(parent=w,title='选择两份内置录像',filetypes=[('录像','*.mp4 *.avi *.mkv')])
        if not paths:return
        if len(paths)!=2:
            msg.set('一次选择两份内置录像')
            return
        def work():
            try:messages.put((compare85(paths),))
            except Exception as exc:messages.put(str(exc))
        button.configure(state='disabled')
        pair.configure(state='disabled')
        msg.set('读取两份轨迹…')
        threading.Thread(target=work,daemon=True).start()
        w.after(100,poll)
    pair=ttk.Button(head,text='等长轨迹对比',command=compare)
    pair.pack(side='left',padx=6)
    tk.Label(head,textvariable=msg,bg='#101c22',fg='#57dfc4').pack(side='left',padx=12)
    w.bind('<Destroy>',lambda ev:cancelled.set() if ev.widget==w else None)
    return w

def recorded_plan85(path,graph):
    """Draft only. Validate stable samples against the active map and close the loop."""
    import json,re
    from statistics import median
    import 地图与寻路.平台分析 as platform63
    cap=cv.VideoCapture(str(path))
    try:
        fps=cap.get(cv.CAP_PROP_FPS)
        points=trajectory85(path,fps,cap.get(cv.CAP_PROP_FRAME_COUNT))
    finally:
        cap.release()
    if not points:raise ValueError('请使用带同名 .patrol.json 的内置录像')
    data=json.loads(Path(str(path)+'.patrol.json').read_text('utf-8-sig'))
    visits=[]
    hits=total=0
    prev=None
    for (t,p,x),(_,label) in zip(points,data['observations']):
        if p is None:
            prev=None
            continue
        pid=int(p[1:])
        y=int(re.match(r'^P\d+ \(-?\d+, *(-?\d+)\)',label)[1])
        total+=1
        pl=graph.plat.get(pid)
        if pl is None or not pl.x_min-20<=x<=pl.x_max+20 or abs(pl.surface_y_at(max(pl.x_min,min(x,pl.x_max)))-y)>36:
            prev=None
            continue
        hits+=1
        if pid in getattr(graph.md,'avoid50',()) or not platform63.station(graph.md,pid):
            prev=None
            continue
        if prev is None or prev[0]!=pid or t-prev[1]>1.1:
            visits.append((pid,t,[]))
        visits[-1][2].append((t,x))
        prev=pid,t
    if not total or hits/total<.90:raise ValueError('轨迹与当前地图不符，请核对地图和录像')
    # Keep one representative traversal for each sustained station. Short ledges stay transit-only.
    groups={}
    candidates={s["p"] for s in graph.auto_patrol()} if getattr(graph.md,"mobs",None) else set(graph.plat)
    for pid,t,rows in visits:
        if pid in candidates and len(rows)>=3 and rows[-1][0]-t>=2:
            groups.setdefault(pid,[]).append(rows)
    if len(groups)<2:raise ValueError('至少需要两个连续驻留满 2 秒的有效平台')
    order=list(groups)
    hints={}
    for p,q in zip(order,order[1:]+order[:1]):
        pl=graph.plat[p]
        rows=max(groups[p],key=len)
        a,b=[round(median([x for _,x in block])) for block in (rows[:3],rows[-3:])]
        a,b=[max(pl.x_min,min(v,pl.x_max)) for v in (a,b)]
        if not graph.path(('P',p),q,b,prefer_safe_transfers=True):
            raise ValueError(f'P{p} → P{q} 无可用路线，请先检查地图')
        hints[str(p)]=dict(direction=1 if b>=a else -1,entry=a,exit=b,
                           zones=list(dict.fromkeys([int(a),int(b)])))
    return dict(route=order,hints=hints,keep=True,agreement=hits/total)


def transfer_times85(points,span):
    """Visits of >=2 seconds delimit trips. Break continuity on recording gaps."""
    result={}
    anchor=pid=last=None
    for t,p,x in points:
        if t>=span:break
        if last is not None and (t<=last or t-last>1.1):
            anchor=pid=None
        last=t
        if not p:
            pid=None
            continue
        if p!=pid:
            pid,start=p,t
        if t-start<2:continue
        if anchor and anchor[0]!=p and 0<start-anchor[1]<=30:
            result.setdefault((anchor[0],p),[]).append(start-anchor[1])
        anchor=(p,t)
    return result

