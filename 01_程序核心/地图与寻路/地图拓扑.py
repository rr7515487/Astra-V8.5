"""主页动态拓扑。所有元素共用一个世界坐标变换。"""
import math
from threading import local
_preview85=local()
import time
import cv2 as cv
import numpy as np

AA = cv.LINE_AA
GOLD = (78, 216, 255)
MINT = (152, 242, 74)
BLUE = (255, 195, 55)
RED = (103, 98, 255)
INK = (22, 16, 10)
FLOORS = [(255,112,96), BLUE, (220,225,70), MINT, GOLD, (65,139,255), RED]


def project(md, size, view):
    w, h = size
    xs = [x for p in md.platforms for x in (p.x_min, p.x_max)] + [l.x for l in md.ladders]
    ys = [y for p in md.platforms for s in p.segments for y in (s['y1'],s['y2'])]
    ys += [y for l in md.ladders for y in (l.y1,l.y2)]
    zoom, dx, dy = view
    k = zoom * min(max(8,w-36)/max(1,max(xs)-min(xs)), max(8,h-58)/max(1,max(ys)-min(ys)))
    return ((min(xs)+max(xs))/2-(w/2+dx)/k, (min(ys)+max(ys))/2-(h/2+dy)/k, k)


def pick(md, origin, x, y):
    x0,y0,k = origin
    wx,wy = x0+x/k,y0+y/k
    def dist(p):
        px = max(p.x_min,min(wx,p.x_max))
        return math.hypot(px-wx,p.surface_y_at(px)-wy)*k
    p = min(md.platforms,key=dist)
    return p.id if dist(p) <= 10 else None


def overlay85(im,md,pt,route,rows=None):
    """Cache one immutable preview per drawing thread, never use live navigation state."""
    import 战斗与巡逻.核心运行 as bot,地图与寻路.路线预览 as rp
    from 地图与寻路.寻路层 import NavGraph
    if len(route)<2 or not all(hasattr(md,k) for k in ('platforms','ladders','find_platform')):return
    ph=bot.physics(md)
    tele=bot.teleport_skill()
    key=(id(md),tuple(route),rows,tuple(ph.items()),bot.EXIT_ABOVE,bot.LAYER_COST,str(tele),
         str(getattr(md,'atlas85',None)),frozenset(getattr(md,'avoid50',())))
    if getattr(_preview85,'key',None)!=key or _preview85.md is not md:
        graph=NavGraph(md,ph,bot.EXIT_ABOVE,layer_cost=bot.LAYER_COST,tele=tele)
        if rows is None:
            legs=rp.plan(graph,list(route))
        else:
            legs=rp.trip(graph,[dict(p=p,x=x) for p,x in rows])[0]
        _preview85.md=md
        _preview85.legs=legs
        _preview85.key=key
    for i,(lines,_) in enumerate(_preview85.legs):
        for kind,a,b in lines:
            pts=rp.pixels(kind,a,b,pt)
            color=tuple(bytes.fromhex(rp.COLORS[kind][1:])[::-1])
            back=rows is None and i==len(route)-1
            if back:color=(221,213,208)
            for u,v in zip(pts,pts[1:]):
                x,y=map(round,u)
                j,k=map(round,v)
                if back or kind=='传送':
                    n=max(1,math.ceil(math.hypot(j-x,k-y)/5))
                    for step in range(0,n,2):
                        def at(t):return round(x+(j-x)*t/n),round(y+(k-y)*t/n)
                        cv.line(im,at(step),at(step+1),color,1,AA)
                elif math.hypot(j-x,k-y)>12:
                    cv.arrowedLine(im,(x,y),(j,k),color,1,AA,tipLength=.12)
                else:cv.line(im,(x,y),(j,k),color,1,AA)

def draw(md, size, view, base, st, mobs, route, runner, fixed, overlay=None, hs_zone=None, rows85=None):
    w,h = size
    origin = project(md,size,view)
    x0,y0,k = origin
    im = np.full((h,w,3), INK, np.uint8)
    if base and md.canvas is not None:
        md.paint_minimap(im,-x0*k,-y0*k,k)

    def pt(x,y):
        return round((x-x0)*k), round((y-y0)*k)
    def label(text,xy,color):
        for c,t in [(INK,3),(color,1)]:
            cv.putText(im,text,xy,cv.FONT_HERSHEY_SIMPLEX,.34,c,t,AA)
    if hs_zone:
        z=hs_zone
        a,b=pt(z.x-z.rx,z.y-z.ry),pt(z.x+z.rx,z.y+z.ry)
        tint=im.copy()
        cv.rectangle(tint,a,b,(219,115,182),-1)
        cv.addWeighted(tint,.19,im,.81,0,im)
        cv.rectangle(im,a,b,(242,158,220),1,AA)
        cv.rectangle(im,pt(z.x-z.rx+32,z.y-z.ry+32),pt(z.x+z.rx-32,z.y+z.ry-32),(100,227,191),1,AA)
        cv.drawMarker(im,pt(z.x,z.y),(242,158,220),cv.MARKER_CROSS,9,2)
        label("HS",(a[0]+3,a[1]+13),(242,158,220))
    ok = st is not None and st.ok
    current = st.pid if ok and not st.on_ladder else None
    ladder = getattr(st,'ladder',None) if ok and st.on_ladder else None
    motion = getattr(runner,'motion',None)
    active = tuple(getattr(runner,'_full_patrol_route',None) or ())
    index = getattr(runner,'_full_patrol_index',0)
    if active and route is None:
        route = active
    route = route or ()
    dest = active[(index+int(active[index%len(active)]==current))%len(active)] if active else None
    estimates=getattr(runner,'smart_labels',{})
    if estimates:
        dest=getattr(runner,'smart_destination',None)
        route=()
    byid = {p.id:p for p in md.platforms}
    stops = {}
    for i,pid in enumerate(route,1):
        if pid in byid:
            stops.setdefault(pid,[]).append(str(i))
    for l in md.ladders:
        bright = getattr(ladder,'id',None)==l.id
        color = MINT if bright else (97,147,54)
        cv.line(im,pt(l.x,l.y1),pt(l.x,l.y2),color,3 if bright else 1,AA)
        if bright or view[0]>1.5:
            x,y = pt(l.x,l.y1)
            label('L'+str(l.id),(x+3,y+12),color)
    top = min(p.y for p in md.platforms)
    span = max(1,max(p.y for p in md.platforms)-top)
    labels = []
    for p in md.platforms:
        color = FLOORS[round(6*(p.y-top)/span)]
        if p.id == dest:
            color = GOLD
        for s in p.segments:
            a,b = pt(s['x1'],s['y1']),pt(s['x2'],s['y2'])
            cv.line(im,a,b,color,3 if p.id==current else 2 if p.id==dest else 1,AA)
        x,y = pt(p.x_min,p.surface_y_at(p.x_min))
        ly = y-8 if p.id==current else y-6
        if overlay is not None:
            x = min(x,w-26)
            for offset in (0,-12,20,32):
                ty = ly+offset
                if 10 <= ty < h-15 and all(abs(x-a)>23 or abs(ty-b)>10 for a,b in labels):
                    ly = ty
                    break
            labels.append((x,ly))
        label(f'P{p.id}'+(' x'+estimates[p.id] if p.id in estimates else ''),(x,ly),color)
        if p.id in stops:
            x,y = pt(p.center_x,p.surface_y_at(p.center_x))
            label('#'+'/'.join(stops[p.id]),(x-8,y+13),GOLD)
    view=getattr(motion,'loot_view85',None)
    if view and time.monotonic()-view[2]<8:
        import 地图与寻路.路线预览 as rp
        legs,trail,_=view
        for lines,_detail in legs:
            for kind,a,b in lines:
                pts=np.rint(rp.pixels(kind,a,b,pt)).astype(np.int32)
                cv.polylines(im,[pts],False,(230,210,30),1,AA)
        for (t,x,y),(u,j,k) in zip(trail,trail[1:]):
            if u-t<.8 and math.hypot(j-x,k-y)<250:
                cv.line(im,tuple(map(round,pt(x,y))),tuple(map(round,pt(j,k))),(30,140,255),2,AA)
        label('PLAN',(8,17),(230,210,30))
        label('ACTUAL',(58,17),(30,140,255))
    elif route and not getattr(motion,'nav_preview',()) and not getattr(motion,'topo_plan',((),()))[0]:
        overlay85(im,md,pt,route,rows85)
    for x,y,*_ in mobs or ():
        a,b = pt(x,y)
        cv.circle(im,(a,b-3),2,RED,-1,AA)
    plan, arcs = getattr(motion,'topo_plan',((),()))
    if not plan:
        plan = getattr(motion,'nav_preview',())
    for i,(a,b) in enumerate(zip(plan,plan[1:])):
        u,v = pt(*a),pt(*b)
        if i in arcs:
            def arc(t):
                return (round(u[0]+(v[0]-u[0])*t),
                        round(u[1]+(v[1]-u[1])*t-4*t*(1-t)*max(12,min(50,100*k))))
            for j in range(0,24,2):
                cv.line(im,arc(j/24),arc((j+1)/24),RED,1,AA)
        elif u!=v:
            cv.arrowedLine(im,u,v,(236,207,100),1,AA,tipLength=.13)
    if plan:
        cv.circle(im,pt(*plan[-1]),5,GOLD,2,AA)
    trace = getattr(motion,'topo_trace',None)
    if trace and time.monotonic()-trace[0]<3:
        _,takeoff,actual,success = trace
        if takeoff:
            cv.circle(im,pt(*takeoff),4,GOLD,1,AA)
        if actual:
            cv.drawMarker(im,pt(*actual),MINT if success else RED,cv.MARKER_TILTED_CROSS,10,2,AA)
    if fixed and getattr(runner,'home_plat',None) is not None:
        p = runner.home_plat
        anchor = getattr(runner,'_last_target',None)
        if anchor is None:
            anchor = runner.home_x
        for x in runner.fixed_position_limits(p,anchor):
            a,b = pt(x,p.surface_y_at(x))
            cv.line(im,(a,b-8),(a,b+8),MINT,2)
        cv.drawMarker(im,pt(anchor,p.surface_y_at(anchor)),MINT,cv.MARKER_CROSS,12,2)
    if overlay is not None:
        overlay(im, pt)
    if ok:
        x,y = pt(st.x,st.y)
        c = MINT if st.on_ladder else BLUE
        cv.circle(im,(x,y-15),4,INK,-1,AA)
        cv.circle(im,(x,y-15),3,c,-1,AA)
        cv.rectangle(im,(x-3,y-11),(x+3,y-5),c,-1)
        step = int(2*math.sin((st.y if st.on_ladder else st.x)*.13))
        for d in (-1,1):
            cv.line(im,(x+d,y-5),(x+2*d+step,y),c,1,AA)
            cv.line(im,(x+2*d,y-10),(x+5*d,y-10+d*step),c,1,AA)
        status = 'CLIMB' if st.on_ladder else f'P{current}' if current is not None else 'AIR'
        label(f'{status}  {st.x:.0f}, {st.y:.0f}'+(f'   > P{dest}' if dest else ''),(7,h-7),c)
    return cv.cvtColor(im,cv.COLOR_BGR2RGB),w,0,1,origin
