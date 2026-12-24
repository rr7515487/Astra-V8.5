"""Offline route planning. No game, keyboard, files or learned parameter writes."""
from itertools import permutations
from statistics import mean
from 战斗与巡逻.巡逻控制 import station_limit
import 地图与寻路.平台分析 as platform63

OPTIONS=('全平台覆盖','收益优先','最少移动','最少爬梯','自定义')
def skill(rows):
    for s in rows:
        if s.get('enabled',True) and s.get('key') and s.get('type') in ('aoe','single'):
            return (max(1,int(s.get('rx') or 100)),int(s.get('up') or 0),int(s.get('down') or 0),s['type']=='aoe' and int(s.get('min',1))<=1)
    return 100,0,0,False

class Model:
    def __init__(self,g,rows):
        self.g=g
        import 战斗与巡逻.核心运行 as bot
        self.stay=bot.PATROL_STAY_MAX
        self.walk=max(1,g.ph['walk'])
        self.rx,self.up,self.down,self.aoe=skill(rows)
        self.base=tuple(dict.fromkeys(s['p'] for s in g.auto_patrol() if platform63.station(g.md,s['p'])))
        if len(self.base)<2:raise ValueError('可用平台不足两个，请使用原版生成')
        self.xs={p:[] for p in self.base}
        segments={s['id']:p.id for p in g.md.platforms for s in p.segments}
        for mob in g.md.mobs:
            pid=segments.get(mob.get('footholdId'))
            if pid is None:
                platform=g.md.find_platform(mob['x'],mob['y']-2,40,40)
                pid=platform.id if platform else None
            if pid in self.xs:self.xs[pid].append(mob['x'])
        self.main={p for p in self.base if platform63.role(g.md,p)=='主平台' or
                   (platform63.role(g.md,p)!='辅助' and len(self.xs[p])>=max(2,mean(map(len,self.xs.values()))*.65))}
        if not self.main:self.main={max(self.base,key=lambda p:len(self.xs[p]))}
        self.links={}
        self.cache={}
        self.positions={}

    def limits(self,p):
        a=self.g.plat[p]
        pad=min((a.x_max-a.x_min)/2,max(40,getattr(self.g.md,'roles63',{}).get(p,('',0))[1]))
        return a.x_min+pad,a.x_max-pad

    def zones(self,p):
        lo,hi=self.limits(p)
        if p not in self.positions:self.positions[p]=tuple(sorted(set(max(lo,min(hi,x)) for x in self.xs[p])))
        return self.positions[p]

    def covers(self,p,q):
        # Only count hits from a real firing point, never credit a kill for a merged stop.
        if not self.aoe:return False
        a,b=self.g.plat[p],self.g.plat[q]
        return all(any(abs(x-y)<=self.rx and -self.up<=b.surface_y_at(x)-a.surface_y_at(y)<=self.down
                       for y in self.zones(p)) for x in self.xs[q])

    def link(self,p,q):
        if (p,q) in self.links:return self.links[p,q]
        a,b=self.g.plat[p],self.g.plat[q]
        path=self.g.path(('P',p),q,a.center_x)
        if path is None:raise ValueError(f'P{p} 到 P{q} 不连通')
        x=a.center_x
        takeoff=path[0].x if path and path[0].x is not None else x
        t=0
        for i,e in enumerate(path):
            if i and e.frm[0]=='P' and e.x is not None:t+=abs(x-e.x)/self.walk
            t+=e.cost+.3
            landing=self.g._land_x(e)
            if landing is not None:x=landing
        result=(takeoff,max(b.x_min,min(b.x_max,x)),t,sum(e.kind=='climb_exit' for e in path))
        self.links[p,q]=result
        return result

    def leg(self,prev,p,q,guide):
        key=prev,p,q,guide
        if key in self.cache:return self.cache[key]
        entry=self.link(prev,p)[1]
        out,_,travel,ladders=self.link(p,q)
        ends=self.zones(p)
        if not ends:raise ValueError('缺少站点坐标')
        left,right=ends[0],ends[-1]
        sign=1 if entry-left<=right-entry else -1
        if guide and len(ends)>1:
            sign=1 if abs(entry-left)+abs(right-out)<=abs(entry-right)+abs(left-out) else -1
        xs=ends if sign==1 else ends[::-1]
        x=entry
        events=[]
        for target in xs:
            gap=max(0,abs(x-target)-self.rx)
            x+=gap if target>x else -gap
            events.append((x,gap/self.walk))
        exit_time=abs(out-x)/self.walk+travel
        result=events,exit_time,ladders,sign,entry,out
        self.cache[key]=result
        return result

    def legs(self,route,guide):
        return [self.leg(route[i-1],p,route[(i+1)%len(route)],guide) for i,p in enumerate(route)]

    def run(self,route,guide=True,refresh=10,hit=.75,seconds=3600):
        legs=self.legs(route,guide)
        ready={p:[0]*len(self.xs[p]) for p in route}
        t=kills=travel=cycles=climbs=0
        budgets={}
        for p in route:
            a=self.g.plat[p]
            budgets[p]=min(self.stay,max(6.,5.+(a.x_max-a.x_min)/self.walk))
        while t<seconds:
            for p,(events,exit_time,ladders,_,entry,out) in zip(route,legs):
                start=t
                last=None
                at=entry
                t+=.3
                for x,walk in events:
                    if t-start>=station_limit(budgets[p],last):break
                    at=x
                    travel+=max(0,min(seconds-t,walk))
                    t+=walk
                    targets=[i for i,y in enumerate(self.xs[p]) if abs(x-y)<=self.rx and ready[p][i]<=t]
                    cap=6 if self.aoe else 1
                    for j in range(0,len(targets),cap):
                        if t-start>=station_limit(budgets[p],last):break
                        last=t-start
                        t+=hit
                        if t>seconds:break
                        for i in targets[j:j+cap]:
                            ready[p][i]=t+refresh
                            kills+=1
                    if t>=seconds:break
                if t>=seconds:break
                exit_time+=(abs(at-out)-abs(events[-1][0]-out))/self.walk
                travel+=min(seconds-t,exit_time)
                t+=exit_time
                climbs+=ladders
                if t>=seconds:break
            cycles+=1
        return dict(rate=kills*3600/seconds,move=min(1,travel/seconds),cycle=t/cycles,climbs=climbs/cycles)

    def optimize(self,ids,ladder=False):
        def score(r):
            legs=self.legs(r,True)
            return sum(sum(w for _,w in ev)+t+(k*10000 if ladder else 0) for ev,t,k,*_ in legs)
        if len(ids)<=7:
            return min(((ids[0],)+x for x in permutations(ids[1:])),key=score)
        # Bounded reversal search for bigger maps.
        best=ids
        for _ in range(2):
            best=min([best]+[best[:i]+best[i:j][::-1]+best[j:] for i in range(1,len(ids)) for j in range(i+2,len(ids)+1)],key=score)
        return best

    def plan(self,option,refresh=10,hit=.75,minimum=2,merge=True,predict=True,skip=True):
        if option not in OPTIONS or not (1<=refresh<=180 and .1<=hit<=10 and 1<=minimum<=99):
            raise ValueError('刷新 1–180 秒，击杀耗时 0.1–10 秒，出生点门槛 1–99')
        if len(self.base)>12:raise ValueError('超过 12 个平台，请使用原版生成')
        base=self.base
        old=self.run(base,False,refresh,hit)
        candidates={base}
        if option in ('收益优先','自定义'):
            if merge:
                merged=tuple(p for p in base if p in self.main or not any(self.covers(q,p) for q in self.main))
                if len(merged)>=2:candidates.add(merged)
            if skip:
                reduced=tuple(p for p in base if p in self.main or len(self.xs[p])>=minimum)
                if len(reduced)>=min(2,len(base)):candidates.add(reduced)
            if option=='收益优先' and skip and len(self.main)>=2:
                candidates.add(tuple(p for p in base if p in self.main))
        if option=='自定义':
            custom=tuple(p for p in base if p in self.main or
                     ((not skip or len(self.xs[p])>=minimum) and (not merge or not any(self.covers(q,p) for q in self.main))))
            if len(custom)<min(2,len(base)):raise ValueError('筛选后不足两站，请降低门槛')
            candidates={custom}
        options=set()
        for ids in sorted(candidates):
            options.add(self.optimize(ids,option=='最少爬梯'))
            if option in ('收益优先','全平台覆盖'):options.add(ids)
        def score(r):
            if predict:
                return mean(self.run(r,True,refresh*k,hit)['rate'] for k in (.8,1,1.2))
            return sum(len(self.xs[p]) for p in r)/sum(.3+t+sum(w for _,w in ev) for ev,t,*_ in self.legs(r,True))
        route=max(sorted(options),key=score)
        result=self.run(route,True,refresh,hit)
        keep=result['rate']>=old['rate'] and (not predict or all(
            self.run(route,True,refresh*k,hit)['rate']>=self.run(base,False,refresh*k,hit)['rate'] for k in (.8,1.2)))
        hints={}
        for p,(ev,_,_,sign,entry,out) in zip(route,self.legs(route,True)):
            hints[str(p)]=dict(direction=sign,entry=round(entry),exit=round(out),zones=list(dict.fromkeys(round(x) for x,_ in ev)))
        return dict(base=base,route=route,before=old,after=result,keep=keep,hints=hints)

def valid_plan(entry,route):
    if not isinstance(entry,dict) or entry.get('route')!=list(route):return {}
    data=entry.get('guide85')
    if not isinstance(data,dict) or set(data)!=set(map(str,route)):return {}
    for h in data.values():
        if not isinstance(h,dict) or h.get('direction') not in (-1,1):return {}
        if not isinstance(h.get('zones'),list) or not all(type(x)==int for x in h['zones']) or '_cursor' in h:return {}
    return data

def segment(hint,x,lo,hi):
    # Cursor belongs to this visit only. Approach the first zone from either side.
    index=hint.get('_cursor',0)
    zones=hint['zones']
    while index<len(zones):
        target=max(lo,min(hi,zones[index]))
        if abs(target-x)>48 and (not index or (target-x)*hint['direction']>0):
            return target
        index+=1
        hint['_cursor']=index
    return None

