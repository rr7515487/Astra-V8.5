"""Shared map-space geometry for display only. No game input."""
from math import hypot
import 地图与寻路.绳梯物理 as rope85

class RopeArc(str):
    """Keep legacy type labels and attach sampled world coordinates for renderers."""
    def __new__(cls,arc,seconds):
        label=str.__new__(cls,"跳跃")
        label.arc=tuple(arc)
        label.seconds=seconds
        return label

    def __getnewargs__(self):
        return (self.arc,self.seconds)

from functools import lru_cache
COLORS={"平走":"#57dbef","跳跃":"#ffbd55","绳梯":"#72ef95","下跳":"#f995bc","传送":"#bfabff"}

def point(p,x=None):
    x=p.center_x if x is None else max(p.x_min,min(x,p.x_max))
    return x,p.surface_y_at(x)

def geometry(graph,path,pos,destination=None):
    lines=[]
    def add(kind,end):
        nonlocal pos
        if pos!=end:lines.append((kind,pos,end))
        pos=end
    def walk(p,x):
        start=pos[0]
        lo,hi=sorted((start,x))
        xs={s[k] for s in p.segments for k in ('x1','x2') if lo<s[k]<hi}
        for v in sorted(xs,reverse=x<start):add('平走',point(p,v))
        add('平走',point(p,x))
    for e in path:
        launch=rope85.select((e.extra or {}).get('launches85',()),pos[0])
        if launch:
            walk(graph.plat[e.frm[1]],launch.x)
            arc=rope85.points(graph.ph,launch,graph.lad[e.to[1]].x)
            add(RopeArc(arc,launch.distance/graph.ph['walk']),arc[-1])
            continue
        if e.frm[0]=='P' and e.x is not None:walk(graph.plat[e.frm[1]],e.x)
        if e.frm[0]=='L' and e.y is not None:
            l=graph.lad[e.frm[1]]
            add('绳梯',(l.x,max(l.y1,min(l.y2,e.y))))
        if e.kind=='rope_transfer':
            target=graph.lad[e.to[1]].x
            arc=rope85.arc_points(graph.ph,*pos,target)
            add(RopeArc(arc,abs(target-pos[0])/graph.ph['walk']),arc[-1])
            continue
        end=graph.preview([e],*pos)[-1]
        if e.kind=='portal':
            end=point(graph.plat[e.to[1]],(e.extra or {}).get('to_x',end[0]))
        kind={'walk_step':'平走','walk_off':'下跳','down_jump':'下跳','grab':'绳梯',
              'climb_exit':'绳梯','portal':'传送','teleport':'传送'}.get(e.kind,'跳跃')
        if e.kind=='climb_exit' and e.dir in ('left','right'):kind='跳跃'
        add(kind,end)
    if destination is not None:walk(*destination)
    return lines

def leg(g,a,b,safe=True):
    p,q=g.plat.get(a['p']),g.plat.get(b['p'])
    label=f"P{a['p']} → P{b['p']}"
    if p and q:
        start=point(p,a.get('x'))
        end=point(q,b.get('x'))
        edges=g.path(('P',p.id),q.id,start[0],prefer_safe_transfers=safe)
        if edges is not None:
            lines=geometry(g,edges,start,(q,end[0]))
            kinds=list(dict.fromkeys(k for k,_,_ in lines))
            detail=label+' · '+(' / '.join(kinds) or '原地停留')
            walk=sum(abs(u[0]-v[0]) for k,u,v in lines if k=='平走')/max(1,g.ph['walk'])
            climb=sum(abs(u[1]-v[1]) for k,u,v in lines if k=='绳梯')/max(60,g.ph['walk']*.7)
            # Climb edges already contain a half-ladder estimate. Count vertical travel once.
            actions=sum((.5 if e.kind=='climb_exit' else e.cost)+.3 for e in edges)
            return (lines,detail),walk+actions+climb
    return ([],label+' 未找到路径'),float('inf')

def plan(graph,route):
    rows=[dict(p=i) for i in route]
    return [leg(graph,a,b)[0] for a,b in zip(rows,rows[1:]+rows[:1])]

def trip(g,rows,home=None,safe=False):
    pts=([home]+rows+[home]) if home and rows else rows
    pairs=[leg(g,a,b,safe) for a,b in zip(pts,pts[1:])]
    return [p[0] for p in pairs],[p[1] for p in pairs]

def optimize(g,rows,home,*,start=None):
    if start is None:start=home
    # Keep every station including repeated platforms and different dwell times.
    n=len(rows)
    if n>32:raise ValueError('超过 32 站，请分段调整')
    if n<2:raise ValueError('请至少添加两站')
    @lru_cache(None)
    def cost(i,j):
        if (start is None and i<0) or (home is None and j<0):return 0.
        return leg(g,rows[i] if i>=0 else start,rows[j] if j>=0 else home,False)[1]
    def score(seq):
        return sum(cost(i,j) for i,j in zip((-1,)+seq,seq+(-1,)))
    orig=tuple(range(n))
    best=orig
    if n<=11:
        states={(1<<i,i):(cost(-1,i),(i,)) for i in orig}
        for size in range(1,n):
            nxt={}
            for (mask,i),(value,order) in states.items():
                for j in orig:
                    if mask&(1<<j):continue
                    key=(mask|(1<<j),j)
                    item=value+cost(i,j),order+(j,)
                    if key not in nxt or item<nxt[key]:nxt[key]=item
            states=nxt
        best=min((s for _,s in states.values()),key=score)
    else:
        for _ in range(4):
            trial=min((best[:i]+best[i:j][::-1]+best[j:] for i in orig for j in range(i+2,n+1)),key=score)
            if score(trial)>=score(best):break
            best=trial
    old,new=score(orig),score(best)
    if new==float('inf'):raise ValueError('存在不可达站点，未调整')
    if new>=old-.01:return rows,old,old
    return [rows[i] for i in best],old,new

def pixels(kind,a,b,project):
    x,y=project(*a)
    u,v=project(*b)
    if isinstance(kind,RopeArc):return [(x,y)]+[project(*p) for p in kind.arc]
    if kind!='跳跃':return [(x,y),(u,v)]
    lift=min(42,max(12,hypot(u-x,v-y)*.43))
    return [(x+(u-x)*i/16,y+(v-y)*i/16-lift*i*(16-i)/64) for i in range(17)]

def draw(canvas,legs,project,selected,loop=True,cover=0,tint=None):
    for i in sorted(range(len(legs)),key=lambda n:n==selected):
        lines,_=legs[i]
        back=loop and i==len(legs)-1
        for kind,start,end in lines:
            coords=pixels(kind,start,end,project)
            length=hypot(coords[-1][0]-coords[0][0],coords[-1][1]-coords[0][1])
            if length<1:continue
            if cover and kind=='平走':
                canvas.create_line(*project(*start),*project(*end),
                                   fill='#205953',width=10,tags='coverage')
            opts=dict(arrow='last' if length>=9 else 'none',arrowshape=(6,7,3),tags='route85')
            canvas.create_line(coords,fill='#101923',width=5 if i==selected else 4,**opts)
            canvas.create_line(coords,fill=tint or ('#dae3ec' if back else COLORS[kind]),width=3 if i==selected else 2,
                               dash=(5,3) if back or kind=='传送' else (),**opts)

