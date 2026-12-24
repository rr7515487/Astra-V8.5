"""神圣祈祷 2311003，世界像素，中心为记录的祭司脚下位置。"""
from dataclasses import dataclass

def level(value, period):
    if type(value) is int and 1 <= value <= 30:
        return value
    if isinstance(period,(float,int)) and 33<=period<=120 and period%3==0:
        return int((period-30)/3)
    return 0

def duration(lv):
    import 数据与分析.国服数据 as cn_data
    data=cn_data.flower(lv)
    return data[2] if data else 30+3*lv

def radii(lv):
    import 数据与分析.国服数据 as cn_data
    data=cn_data.flower(lv)
    if data:return data[:2]
    tier=(lv-1)//10
    return 200+50*tier,100+50*tier

def valid(md,pt):
    if not pt or str(pt.get("map",md.id))!=str(md.id):return False
    if pt.get("rope"):
        return any(l.id==pt["rope"] and abs(l.x-pt["x"])<=24 and l.y1-16<=pt["y"]<=l.y2+16 for l in md.ladders)
    return any(p.id==pt.get("p") and p.x_min-16<=pt["x"]<=p.x_max+16 for p in md.platforms)

@dataclass(frozen=True)
class Zone:
    x: float
    y: float
    rx: int
    ry: int

    def inside(self,st):
        return bool(st and st.ok and not st.on_ladder and st.platform is not None
                    and abs(st.x-self.x)<=self.rx-32 and abs(st.y-self.y)<=self.ry-32)

    def settled(self,st,margin):
        if not self.inside(st) or not getattr(st,"scroll_trusted",True):return False
        x=self.safe_x(st.platform,self.x,margin)
        return x is not None and abs(st.x-x)<=32 and st.platform.x_min+32<=st.x<=st.platform.x_max-32

    def safe_x(self,p,current,margin):
        pad=max(32,margin)
        a=max(p.x_min+pad,self.x-self.rx+52)
        b=min(p.x_max-pad,self.x+self.rx-52)
        if a>b:return None
        inset=min(48,(b-a)/3)
        inner=self._best_x(p,current,a+inset,b-inset)
        return inner if inner is not None else self._best_x(p,current,a,b)

    def _best_x(self,p,current,a,b):
        xs=[a,b,min(b,max(a,current)),*range(int(a)+1,int(b),12)]
        safe=[x for x in xs if all(abs(p.surface_y_at(x+d)-self.y)<=self.ry-32 for d in (-16,0,16))]
        return round(min(safe,key=lambda x:abs(x-current))) if safe else None

    def nearest(self,md,st,graph,margin,only_pid=None):
        if not st.ok or (st.on_ladder and not st.ladder) or (not st.on_ladder and st.platform is None):return None
        options=[]
        for p in md.platforms:
            if only_pid is not None and p.id!=only_pid:continue
            if p.id in getattr(md,"avoid50",()):continue
            x=self.safe_x(p,self.x,margin)
            if x is None:continue
            if st.on_ladder:
                trip=trip_seconds(graph,st,p.id,x)
                if trip:options.append((trip[0],p.id,x))
                continue
            if p.id==st.pid:return dict(p=p.id,x=x)
            cost=graph.path_cost(st.pid,p.id,st.x)
            if cost is not None and graph.path_cost(p.id,st.pid,x) is not None:
                options.append((cost+abs(p.center_x-x)/max(1,graph.ph["walk"]),p.id,x))
        if options:
            _,pid,x=min(options)
            return dict(p=pid,x=x)

def zone(md,pt,lv):
    if not lv or not valid(md,pt):return None
    if pt.get("rope"):return Zone(pt["x"],pt["y"],*radii(lv))
    p=next(p for p in md.platforms if p.id==pt["p"])
    return Zone(pt["x"],p.surface_y_at(pt["x"]),*radii(lv))

def trip_seconds(graph,st,pid,end_x=None):
    """返回沿途动作及步行耗时和预计落地横坐标。"""
    src=("L",st.ladder.id) if st.on_ladder else ("P",st.pid)
    edges=graph.path(src,pid,st.x,prefer_safe_transfers=True)
    if edges is None:return None
    speed=max(1,graph.ph["walk"])
    climb=max(60,speed*.7)
    x,y=st.x,st.y
    total=0.
    for e in edges:
        if e.frm[0]=="P" and e.x is not None:
            total+=abs(x-e.x)/speed
        if e.frm[0]=="L" and e.y is not None:
            total+=abs(y-e.y)/climb
            y=e.y
        nx,ny=graph.preview([e],x,y)[-1]
        if e.kind=="portal":nx=e.extra.get("to_x",nx)
        cost=e.cost
        if e.kind=="climb_exit":
            cost=max(cost,.5+abs(ny-y)/climb)
        total+=cost+graph.extra_seconds(e)+.3
        x,y=nx,ny
    if end_x is not None:total+=abs(end_x-x)/speed
    return total,x


def return_seconds(graph,st,md,zone,anchor,margin):
    if zone and zone.settled(st,margin):return 0.
    goal=anchor
    if zone and (st.on_ladder or st.platform is not None):
        goal=zone.nearest(md,st,graph,margin) or anchor
    if goal.get("p") is None:return None
    trip=trip_seconds(graph,st,goal["p"],goal["x"])
    return trip[0] if trip else None


def departure(travel,minimum):
    return max(float(minimum),travel*1.2+3 if travel is not None else 30.)

def wait_budget(now, expected, cap, grace):
    # 未校时只短等，已校时按实际剩余时间等待。
    left=max(0.,expected-now) if expected is not None else 0.
    return min(float(cap),left+float(grace) if expected is not None else 8.)

def retry_delay(now,expected,period,failures):
    if failures>=2:return min(24.,8.+4*failures)
    if expected is None:return 8.
    return max(7.,min(12.,expected-now+7.))

def stable_refresh(first,stamp,count):
    # Legacy sources without frame timestamps retain their two-read confirmation.
    if not isinstance(stamp,(int,float)):return count>=2
    return count>=3 and first is not None and stamp-first>=1.0

def pick_anchor(md,origin,x,y,mode="自动"):
    from math import hypot
    ox,oy,k=origin
    wx,wy=ox+x/k,oy+y/k
    choices=[]
    if mode!="绳梯":
        for p in md.platforms:
            px=max(p.x_min,min(wx,p.x_max))
            py=p.surface_y_at(px)
            choices.append((hypot(px-wx,py-wy)*k,dict(p=p.id,x=round(px),map=str(md.id))))
    if mode!="平台":
        for l in md.ladders:
            py=max(l.y1,min(wy,l.y2))
            choices.append((hypot(l.x-wx,py-wy)*k,dict(p=None,x=l.x,y=round(py),rope=l.id,map=str(md.id))))
    if choices:
        distance,point=min(choices,key=lambda pair:pair[0])
        if distance<=12:return point
