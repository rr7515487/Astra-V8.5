"""地图体检、绳梯结果统计和短时地标跟踪。"""
from 配置与维护 import 目录布局 as _layout
from pathlib import Path
from collections import Counter
import json
import math
import time
import cv2
import numpy as np


def coverage(md,route):
    ids={seg["id"]:p.id for p in md.platforms for seg in p.segments if "id" in seg}
    counts=Counter()
    missing=0
    for m in md.mobs:
        pid=ids.get(m.get("footholdId"))
        if pid is None:
            p=md.find_platform(m["x"],m["y"],max_above=30,max_below=70)
            pid=p.id if p else None
        if pid is None:missing+=1
        else:counts[pid]+=1
    unseen=sorted(set(counts)-set(route))
    n=sum(counts.values())
    covered=sum(counts[p] for p in set(route))
    lines=[f"站点覆盖刷怪平台 {len(counts)-len(unseen)}/{len(counts)} · 刷怪点 {covered}/{n} · 未归属 {missing}"]
    if unseen:lines.append("未设站（不含技能跨层覆盖）  "+"、".join(f"P{i}({counts[i]})" for i in unseen))
    return counts,lines


def arc(g,e):
    # 用不同水平速度复核换绳窗口，不改动玩家指定的路线。
    if e.kind not in ("rope_transfer","jump_to_ladder","grab") or e.to[0]!="L":return None
    l=g.lad[e.to[1]]
    v=abs(g.ph["v0"])
    grav=v*v/(2*max(1,g.ph["height"]))
    if e.frm[0]=="L":
        x,y=g.lad[e.frm[1]].x,e.y
    else:
        p=g.plat[e.frm[1]]
        x=e.x if e.x is not None else p.center_x
        y=p.surface_y_at(x)
    if y is None:return None
    dx=l.x-x
    if abs(dx)<4:
        if l.y1-25<=y<=l.y2+6:return ([(x,y),(x,l.y1)],3)
        times=[i*v/grav/20 for i in range(21)]
        pts=[(x,y-v*t+grav*t*t/2) for t in times]
        return pts,3 if min(py for _,py in pts)-25<=l.y2 else 0
    valid=0
    nominal=[]
    for scale in (.85,1.,1.15):
        t=abs(dx)/max(1,g.ph["walk"]*scale)
        pts=[(x+dx*i/24,y-v*t*i/24+grav*(t*i/24)**2/2) for i in range(25)]
        if scale==1.:nominal=pts
        if l.y1+4<=pts[-1][1]<=l.y2+24 and not any(
            g._wall_between(min(a[0],b[0])-4,max(a[0],b[0])+4,min(a[1],b[1])-30,max(a[1],b[1]))
            for a,b in zip(pts,pts[1:])):
            valid+=1
    return nominal,valid


def record(mid,edge,actual,elapsed):
    if "L" not in (edge.frm[0],edge.to[0]):return
    path=_layout.locate(Path("日志"))/"绳梯统计"/f"{int(mid)}.jsonl"
    result=[]
    if edge.to[0]=="L":
        result.append([edge.to[1],"抓绳" if edge.frm[0]=="P" else "换入",actual==edge.to])
    if edge.frm[0]=="L":
        result.append([edge.frm[1],"上台" if edge.to[0]=="P" and edge.extra and edge.extra.get("end")=="top" else "换出" if edge.to[0]=="L" else "离绳",actual==edge.to])
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf8") as f:
        f.write(json.dumps([int(time.time()),str(edge),actual,round(elapsed,2),result],ensure_ascii=False)+"\n")


def stats(mid):
    path=_layout.locate(Path("日志"))/"绳梯统计"/f"{int(mid)}.jsonl"
    if not path.exists():return ["尚无实机绳梯记录"]
    data={}
    with path.open(encoding="utf8") as f:
        for line in f:
            try:
                ts,edge,actual,elapsed,items=json.loads(line)
                for lid,kind,ok in items:
                    d=data.setdefault((lid,kind),[0,0,0])
                    d[0]+=int(ok);d[1]+=1;d[2]+=elapsed
            except (ValueError,TypeError):continue
    return [f"L{lid}  {kind}  {ok}/{n}  {ok/n:.1%}  均耗时 {sec/n:.2f}s"
            for (lid,kind),(ok,n,sec) in sorted(data.items())]


class Landmarks:
    """只从已确认角色帧学习平台下方纹理，短时多点一致才采信。"""
    def __init__(self):
        self.points=[]
        self.at=-100
        self.checked=-100

    def learn(self,md,frame,ox,oy,now):
        if now-self.at<.45:return
        h,w=frame.shape[:2]
        pts=[]
        for p in md.platforms:
            for x in (p.x_min+28,p.center_x,p.x_max-28):
                u,v=round(x-ox),round(p.surface_y_at(x)-oy)+19
                if not (32<u<w-32 and 50<v<h-100) or (u<240 and v<220):continue
                if any(abs(u-a)<90 and abs(v-b)<50 for a,b,_ in pts):continue
                patch=cv2.cvtColor(frame[v-10:v+10,u-18:u+18],cv2.COLOR_BGR2GRAY)
                if patch.std()>19:pts.append((u,v,patch))
                if len(pts)>=8:break
            if len(pts)>=8:break
        self.points=pts
        self.at,self.origin,self.shape=now,(ox,oy),frame.shape

    def locate(self,frame,st,now):
        if not self.points or not 0<=now-self.at<=1.25 or now-self.checked<.09 or frame.shape!=self.shape:return
        self.checked=now
        shifts=[]
        for u,v,patch in self.points:
            x,y=max(0,u-90),max(0,v-96)
            roi=cv2.cvtColor(frame[y:v+96,x:u+90],cv2.COLOR_BGR2GRAY)
            m=cv2.matchTemplate(roi,patch,cv2.TM_CCOEFF_NORMED)
            _,score,_,(i,j)=cv2.minMaxLoc(m)
            if score<.91:continue
            m[max(0,j-5):j+6,max(0,i-5):i+6]=-1
            if m.max()>score-.045:continue
            shifts.append((x+i+18-u,y+j+10-v))
        if len(shifts)<2:return
        offsets=np.array(shifts)
        delta=np.median(offsets,axis=0)
        if (np.abs(offsets-delta).max(axis=1)<=3).sum()<=len(shifts)//2:return
        fx,fy=np.array([st.x,st.y])-self.origin+delta
        if 0<fx<frame.shape[1] and 0<fy<frame.shape[0]-60:return round(fx),round(fy)


def fuse(motion,frame,st,player,now):
    if not st.ok or st.x is None or st.y is None:return player,None
    lm=getattr(motion,"_landmarks",None)
    if lm is None:lm=motion._landmarks=Landmarks()
    if player.get("found"):
        fx,fy=player["feet"]
        if player.get("source")=="YOLO" and player.get("score",0)>=.8 and not st.on_ladder and st.pid is not None and not player.get("predicted"):
            lm.learn(motion.per.md,frame,st.x-fx,st.y-fy,now)
            return player,None
    pt=lm.locate(frame,st,now)
    if pt is None:return player,None
    if not player.get("found"):return player,pt
    if math.dist(pt,(fx,fy))<=24 and not st.on_ladder:
        return dict(player,feet=(round((2*fx+pt[0])/3),round((2*fy+pt[1])/3)),landmark=True),None
    return player,None


def show(app):
    import tkinter as tk
    from tkinter import ttk
    import 战斗与巡逻.核心运行 as bot
    from 地图与寻路.寻路层 import NavGraph
    md=app.md
    if not md or not md.platforms:return
    graph=NavGraph(md,bot.physics(md),bot.EXIT_ABOVE,layer_cost=float(bot.LAYER_COST),tele=bot.teleport_skill())
    graph.risk=bot.Motion._load_risk(bot.Motion.__new__(bot.Motion),md)
    ids=list(app.full_patrol_routes.get(str(md.id),())) or [s['p'] for s in graph.auto_patrol()]
    counts,notes=coverage(md,ids)
    paths=[]
    via=set()
    for a,b in zip(ids,ids[1:]+ids[:1]):
        if a not in graph.plat or b not in graph.plat or a==b:continue
        edges=graph.path(("P",a),b,graph.plat[a].center_x,prefer_safe_transfers=True)
        if not edges:
            notes.append(f"P{a} → P{b} 不可达")
            continue
        for e in edges:
            if e.to[0]=="P":via.add(e.to[1])
            result=arc(graph,e)
            if result:
                pts,n=result
                paths.append((pts,n))
                notes.append(f"{e}  轨迹命中 {n}/3")
    notes.append("仅路过  "+("、".join(f"P{i}" for i in sorted(via-set(ids))) or "无"))
    incoming={e.to for edges in graph.edges.values() for e in edges}
    for l in md.ladders:
        k=("L",l.id)
        if k not in incoming or not graph.edges.get(k):notes.append(f"L{l.id} 缺少入口或出口")
    notes+=["","实机绳梯统计 · 点击重新打开以刷新",*stats(md.id)]
    win=tk.Toplevel(app.root)
    win.title(f"移动状态图 · {md.id}")
    win.geometry("1040x680")
    ttk.Label(win,text="绿 · 设站    蓝 · 中转    橙 · 未设站刷怪层    灰 · 其他    虚线 · 抓绳轨迹    数字 · 刷怪点数").pack(anchor="w",padx=12,pady=8)
    ttk.Label(win,text="轨迹按 85%、100%、115% 水平速度估算，红色表示存在未命中样本。结果不代表实测成功率。").pack(anchor="w",padx=12)
    right=ttk.Frame(win)
    right.pack(side="right",fill="y")
    bar=ttk.Scrollbar(right)
    bar.pack(side="right",fill="y")
    report=tk.Text(right,width=40,bg="#142127",fg="#d6eded",font=("Microsoft YaHei UI",10),wrap="word",spacing3=5,yscrollcommand=bar.set)
    report.pack(fill="both",expand=True)
    bar.config(command=report.yview)
    report.insert("end","\n".join(notes))
    report.config(state="disabled")
    cv=tk.Canvas(win,bg="#0b1319",highlightthickness=0)
    cv.pack(fill="both",expand=True,padx=8,pady=8)
    def draw(event):
        from 地图与寻路.地图拓扑 import project
        cv.delete("all")
        x0,y0,k=project(md,(event.width,event.height),(0.92,0,0))
        def pt(x,y):return ((x-x0)*k,(y-y0)*k)
        for l in md.ladders:
            cv.create_line(*pt(l.x,l.y1),*pt(l.x,l.y2),fill="#7b9a99",width=2)
            cv.create_text(*pt(l.x,l.y2),anchor="nw",text=f"L{l.id}",fill="#b9d7db")
        for p in md.platforms:
            c="#51edbf" if p.id in ids else "#67bcff" if p.id in via else "#ffb259" if counts[p.id] else "#718495"
            for s in p.segments:
                cv.create_line(*pt(s['x1'],s['y1']),*pt(s['x2'],s['y2']),fill=c,width=3)
            cv.create_text(*pt(p.center_x,p.surface_y_at(p.center_x)),anchor="s",text=f"P{p.id} · {counts[p.id]}",fill=c)
        for pts,n in paths:
            cv.create_line(*(v for xy in pts for v in pt(*xy)),fill="#ff6975" if n<3 else "#c2a3ff",width=2,dash=(4,3),arrow="last")
    cv.bind("<Configure>",draw)
    return win
