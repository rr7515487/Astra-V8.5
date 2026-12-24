"""Shared safe landing intervals and first-hop costs. No keys, timers or saved state."""
from dataclasses import replace

def bands(edge,bad=()):
    data=edge.extra
    spans=list(data.get('bands85',((data.get('lo',edge.x),data.get('hi',edge.x)),)))
    for x in bad:
        spans=[(a,b) for l,r in spans for a,b in ((l,min(r,x-25)),(max(l,x+25),r)) if a<=b]
    return spans

def nearest(g,e,px,bad=()):
    from 地图与寻路.下跳验证 import choose
    return choose(g,e,px,bad)

def vertical(g,e,x):
    src,dst=g.plat[e.frm[1]],g.plat[e.to[1]]
    if not all(p.x_min+24<=x<=p.x_max-24 for p in (src,dst)):return False
    y=g.s(src,x)
    return (0<y-g.s(dst,x)<=g.ph['height']*.75 and
            g._first_above(x,y,exclude=src) is dst and
            not any(abs(l.x-x)<35 and l.y1<y and l.y2>g.s(dst,x) for l in g.md.ladders))

def first(g,e,px,jump,options):
    """Price the actual approach, retain the original edge identity for retry history."""
    bad,run,takeoff=options
    x=jump.x if jump else e.x
    landing=g._land_x(e) if e.to[0]=='P' else None
    if e.kind=='down_jump':
        hit=nearest(g,e,px,bad.get((e.frm,e.to),()))
        if not hit:
            return None
        x,l,r=hit
        e=replace(e,extra=dict(e.extra,drop85=(x,l,r)))
        from 地图与寻路.下跳验证 import risk
        return e,abs(px-x)+risk(g,e,l,r)*g.ph["walk"],x
    elif e.kind=='jump_up' and vertical(g,e,px):
        x=landing=px
        e=replace(e,extra=dict(e.extra,up85=px))
    elif e.kind=='jump_across':
        from 地图与寻路.导航扩展 import runup
        sign=1 if e.dir=='right' else -1
        goal=runup(g.plat[e.frm[1]],x-sign*(run+takeoff))
        return e,abs(px-goal)+abs(goal-(x-sign*takeoff)),landing
    elif e.kind=='jump_to_ladder' and jump and run:
        from 地图与寻路.绳梯物理 import MIN_RUN
        # Account for retreat when starting too close to build running speed.
        distance=(x-px)*jump.window.side
        return e,max(distance,2*MIN_RUN-distance),landing
    return e,abs(px-x),landing

def sparse(since,stamp,now,can_leave):
    if not can_leave or stamp is None or not 0<=now-stamp<=.20:return None,False
    if since is None or stamp<since[1] or stamp-since[1]>.30:return (stamp,stamp),False
    return (since[0],stamp),stamp-since[0]>=.45

def overlay(img,g,xy,rules):
    import 地图与寻路.地图导航规则 as atlas85,cv2
    tint=img.copy()
    for edges in g.edges.values():
        for e in edges:
            if e.kind!='down_jump' or e.to[1] in getattr(g.md,'avoid50',()):continue
            if rules and not atlas85.allowed(e,rules,False):continue
            p=g.plat[e.frm[1]]
            for a,b in bands(e):
                last=None
                for i in range(int(a),int(b)+1):
                    if not g.can_drop_at(e,i):
                        last=None
                        continue
                    x,y=map(round,xy(i,g.s(p,i)))
                    pt=x,y+6
                    cv2.line(tint,last or pt,pt,(65,190,255),6)
                    last=pt
    cv2.addWeighted(tint,.58,img,.42,0,img)

