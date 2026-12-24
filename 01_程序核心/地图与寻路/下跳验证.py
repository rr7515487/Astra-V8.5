"""X5-G: geometry, short-lived feedback and read-only editor annotations."""
from math import ceil, floor, isfinite
import json
import re
import time


def corridors(g, edge):
    """Split at intervening footholds and rope columns. Cache per immutable graph."""
    cache = vars(g).setdefault('_drop_geometry_g', {})
    key = (edge.frm, edge.to, edge.x)
    if key in cache:
        return cache[key]
    result = []
    for lo, hi in edge.extra.get('bands85', ((edge.extra.get('lo',edge.x),edge.extra.get('hi',edge.x)),)):
        # A planner point can stand for a small continuous opening. Never bridge a hole.
        if hi-lo < 32:
            for _ in range(32):
                if not g.can_drop_at(edge,lo-1): break
                lo -= 1
            for _ in range(32):
                if not g.can_drop_at(edge,hi+1): break
                hi += 1
        x = ceil(lo)
        last = None
        while x <= floor(hi):
            if g.can_drop_at(edge,x):
                if last is None: last = x
            elif last is not None:
                result.append((last,x-1))
                last = None
            x += 1
        if last is not None: result.append((last,x-1))
    cache[key] = tuple(result)
    return cache[key]


def windows(g,edge,bad=()):
    spans = corridors(g,edge)
    for x in bad:
        spans = [(a,b) for l,r in spans for a,b in
                 ((l,min(r,ceil(x-24)-1)),(max(l,floor(x+24)+1),r)) if a<=b]
    return spans


def inset(l,r):
    # Preserve a little tolerance for quantized minimap coordinates.
    pad = min(16,max(0,(r-l-12)//2))
    return l+pad,r-pad


def choose(g,e,px,bad=()):
    choices=[]
    history=vars(g).get('_drop_feedback_g',{}).get((e.frm,e.to),())
    for l,r in windows(g,e,bad):
        left,right=inset(l,r)
        x=max(left,min(px,right))
        if not g.can_drop_at(e,x):continue
        cost=abs(px-x)+max(0,48-(r-l))*2
        for n,(point,success,shift) in enumerate(reversed(history)):
            if l<=point<=r:
                cost+=(-8 if success else (45 if abs(shift)>40 else 24))/(1+n)
        choices.append((cost,l-r,x,l,r))
    if choices:return min(choices)[2:]


def risk(g,e,l,r):
    # Only price the dynamic first hop. Keep narrow sole routes reachable.
    samples=vars(g).get('_drop_feedback_g',{}).get((e.frm,e.to),())
    penalty=max(0,64-(r-l))*.045
    for n,(point,ok,delta) in enumerate(reversed(samples)):
        if l-24<=point<=r+24:
            penalty+=(-.35 if ok else (3 if abs(delta)>40 else 1.5))/(1+n)
    return min(6,max(0,penalty))


def remember(g,e,x,raw,ok):
    if not isinstance(raw,(int,float)) or not isfinite(raw):return None
    samples=vars(g).setdefault('_drop_feedback_g',{}).setdefault((e.frm,e.to),[])
    samples.append((x,ok,raw-x))
    del samples[:-8]
    return raw-x


def confirmed(g,e,st,stamp,now,lo,hi,bad):
    x=getattr(st,'x_raw',None)
    if x is None:x=getattr(st,'x',None)
    return (isinstance(stamp,(int,float)) and 0<=now-stamp<.350
            and st.ok and not st.on_ladder and st.pid==e.frm[1]
            and getattr(st,'scroll_trusted',True) and x is not None
            and lo<=x<=hi and all(abs(x-b)>24 for b in bad) and g.can_drop_at(e,x))


def history(path):
    """Only read a bounded tail; incomplete lines from a running session are ignored."""
    rows=[]
    try:
        with path.open('rb') as file:
            file.seek(max(0,path.stat().st_size-524288))
            for line in file:
                if '下跳实测'.encode() not in line:continue
                try:
                    row=json.loads(line)
                    match=re.match(r'P(\d+)→P(\d+) ',row['edge'])
                    if not match or row.get('event')!='下跳实测':continue
                    x=float(row['x'])
                    if isfinite(x) and isinstance(row['success'],bool):
                        rows.append((int(match[1]),int(match[2]),x,row['success'],row.get('land_x'),row.get('land_pid')))
                except (ValueError,KeyError,TypeError,AttributeError):continue
    except OSError:pass
    return rows[-80:]


def paint(editor,xy,rows):
    from 地图与寻路.地图导航规则 import allowed
    g=editor.loot_graph if editor.mode_key=='loot' else editor.graph
    canvas=editor.canvas
    for edges in g.edges.values():
        for e in edges:
            if e.kind!='down_jump' or e.to[1] in getattr(g.md,'avoid50',()):continue
            if editor.rules and not allowed(e,editor.rules,False):continue
            src=g.plat[e.frm[1]]
            for l,r in corridors(g,e):
                a,b=inset(l,r)
                mid=(a+b)/2
                x,y=xy(mid,g.s(src,mid))
                color='#53dfbf' if r-l>=48 else '#ffac52'
                coords=[]
                for pos in [a,*range(ceil(a)+12,floor(b),12),b]:
                    u,v=xy(pos,g.s(src,pos))
                    coords.extend((u,v+8))
                canvas.create_line(*coords,fill=color,width=4,tags='dropG')
                canvas.create_oval(x-3,y+5,x+3,y+11,fill=color,outline='',tags='dropG')
                if r-l>=48 or getattr(editor,'selected',None)==f'P{src.id}':
                    canvas.create_text(x,y+19,text=f'↓P{e.to[1]}',fill=color,tags='dropG')
    for src,target,x,ok,land,pid in rows:
        if src not in g.plat or target not in g.plat:continue
        u,v=xy(x,g.s(g.plat[src],x))
        color='#73ed90' if ok else '#ff6575'
        canvas.create_text(u,v-9,text='✓' if ok else '×',fill=color,font=('Segoe UI',13,'bold'),tags='dropG')
        if isinstance(land,(int,float)) and isfinite(land) and isinstance(pid,int) and pid in g.plat:
            canvas.create_line(u,v,*xy(land,g.s(g.plat[pid],land)),fill=color,dash=(3,4),arrow='last',tags='dropG')


def approach_window(l,r,px,rand=None):
    """Sample once on approach, never move a character already in the safe band."""
    a,b=inset(l,r)
    if r-l<128 or a<=px<=b:return a,b
    if rand is None:
        from random import randint
        rand=randint
    depth=rand(0,32)
    return (a+depth,b) if px<a else (a,b-depth)
