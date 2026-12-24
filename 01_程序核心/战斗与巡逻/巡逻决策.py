"""Short-lived patrol decisions. Times use monotonic seconds unless explicitly elapsed."""
from dataclasses import dataclass
from math import isfinite

def grounded(st,pid):
    return bool(st.ok and not st.on_ladder and st.pid==pid and st.platform is not None
                and getattr(st,'scroll_trusted',True) and st.x is not None)

def budget(distance,speed,minimum):
    if not isinstance(speed,(float,int)) or not isfinite(speed) or speed<=0:return minimum
    return max(minimum,min(20.,1.25*abs(distance)/speed+.7))

class YieldTravel(Exception):
    """Raised only during a grounded walking approach. Unwinds all direction holds."""

@dataclass
class Contact:
    fresh:float=-1e10
    pack:bool=False
    pressured:bool=False
    def observe(self,stamp,count,ready,pressure):
        if stamp is not None and ready and count:
            self.fresh,self.pack,self.pressured=stamp,count>=2,pressure
        else:
            self.fresh=-1e10

    def extend(self,now,elapsed,limit,feedback,pid,since):
        if not 0<=now-self.fresh<=.35:return False
        # A bounded finish even when XP sampling lags. Longer stays require real evidence.
        productive=(isinstance(feedback,tuple) and feedback[0]==pid and feedback[1]>=since
                    and 0<=now-feedback[1]<=3.)
        extra=12. if productive else (2. if self.pack or self.pressured else 0.)
        return elapsed<limit+extra

class Regions:
    """Short-lived per-visit visibility. A positive detection invalidates its own half."""
    def __init__(self):
        self.times={}
        self.last=None
        self.next_seen=None
        self.delay=3.
    def update(self,motion,p,span,tracks,clock,next_pid,md):
        frames=getattr(motion,'_route_frames',())
        if not isinstance(frames,(tuple,list)) or not frames:
            self.times.clear()
            self.next_seen=None
            return
        stamp=frames[-1][0]
        if self.last is not None and (stamp<self.last or stamp-self.last>.6):
            self.times.clear()
            self.next_seen=None
        if not 0<=clock-stamp<=.5:
            self.next_seen=None
            self.times.clear()
            return
        lo,hi=span
        mid=(lo+hi)/2
        if self.last!=stamp:
            self.last=stamp
            if next_pid is not None:
                from 地图与寻路.导航扩展 import crowded
                if crowded(md,frames,next_pid,clock):
                    self.next_seen=stamp
                elif self.next_seen is not None:
                    platform=next((p for p in md.platforms if p.id==next_pid),None)
                    if platform and motion.route_station_empty(platform):self.next_seen=None
            for i,bounds in enumerate(((lo,mid),(mid,hi))):
                if motion.route_station_empty(p,bounds) and getattr(motion,'_route_frames',None) is frames:
                    self.times[i]=stamp
        for x in tracks:
            for i in (0,1):
                if (x<=mid+24 if i==0 else x>=mid-24):
                    old=self.times.pop(i,None)
                    if old is not None and .5<stamp-old<=6:
                        # A fast observed return shortens the reuse window. No persistent learning.
                        self.delay=min(self.delay,max(.5,(stamp-old)*.7))
    def complete(self,now):
        return (len(self.times)==2 and max(self.times.values())==self.last
                and 0<=now-self.last<=.5 and 0<=now-min(self.times.values())<=self.delay)
    def better(self,now):
        return self.next_seen is not None and 0<=now-self.next_seen<=2.5

def reconcile(route,index,st,previous,now,interrupted=False):
    """One bounded retry, then move on. Never trust a ladder or an airborne sample."""
    goal=route[index]
    if grounded(st,goal):return 'arrived',index,None
    # A lost capture or a mid-air observation is not a completed attempt.
    if interrupted or not st.ok or not getattr(st,"scroll_trusted",True):
        return 'wait',index,None
    if not st.on_ladder and (st.platform is None or st.x is None):
        return 'wait',index,previous
    if previous and previous[0]==index:
        if not grounded(st,st.pid) and 0<=now-previous[1]<.8:return 'wait',index,previous
        return 'skip',index,None
    if len(route)>2 and st.pid==route[(index+1)%len(route)] and grounded(st,st.pid) and route.count(st.pid)==1:
        return 'sync',route.index(st.pid),None
    return 'wait',index,(index,now)

class Travel:
    def __init__(self):
        self.last=-1e10
        self.checked=-1e10
        self.count=0
        self.first=None
        self.context=None
    def ready(self,now,stamp,near):
        if not near or stamp is None or not 0<=now-stamp<=.35 or self.count>=2 or now-self.last<3:
            self.first=None
            return False
        if self.first is None or not 0<=stamp-self.first<=.45:
            self.first=stamp
            return False
        if stamp-self.first<.09:return False
        self.first=None
        self.count+=1
        self.last=now
        return True



def available(motion,st,pid,generation):
    from 战斗与巡逻.控制入口 import interrupted85
    return (not interrupted85(motion) and grounded(st,pid)
            and getattr(motion,'resumed_t',0)==generation)

def probe(motion,st,trip,dx,now):
    from 战斗与巡逻.站位补扫 import frame_status
    if now-trip.checked<.09 or trip.count>=2:return False
    trip.checked=now
    context=(st.pid,dx>0)
    if trip.context is not None and context!=trip.context:trip.first=None
    trip.context=context
    # scan_tracks publishes the stamp and matching identity of this snapshot.
    rows=motion.scan_tracks(st) or ()
    stamp,_,_,fresh=frame_status(motion,st,True,now)
    if not fresh:return trip.ready(now,stamp,False)
    if getattr(motion,'mob_result_captured_at',None)!=stamp:return False
    front=sum(1 for _,mx,my in rows if abs(my)<=45 and -16<=mx*(1 if dx>0 else -1)<=min(90,abs(dx))
              and getattr(motion.per.md.find_platform(st.x+mx,st.y+my,32,24),'id',None)==st.pid)
    return trip.ready(now,stamp,front>=2)



def scan_interval(motion,now):
    # Only while walking toward an approach, never during takeoff or in air.
    return .12 if now<getattr(motion,"_approach_until85",0) else .24

def fresh_halves85(regions,ends,clock):
    return {end for i,end in enumerate(ends) if i in regions.times
            and 0<=clock-regions.times[i]<min(.35,regions.delay)}


def review_delay44(normal, age, halves, blocked):
    """Only accelerate the next inspection, never certify an empty station."""
    if not blocked and 0 <= age < .20 and len(halves) == 1:
        return min(normal, .16)
    return normal


def scout_delay85(normal,age,halves,blocked):
    return review_delay44(normal,age,halves,blocked)


class Departure:
    """Require another independent clear observation before an ordinary early exit."""
    def __init__(self):
        self.first=None
    def allow(self,stamp,eligible):
        if not eligible or stamp is None:
            self.first=None
            return False
        if self.first is None or not 0<=stamp-self.first<=.5:
            self.first=stamp
            return False
        return stamp-self.first>=.075

class Approach:
    """One time allowance per ground walk, plus bounded credit for actual progress."""
    def __init__(self,minimum,speed):
        self.minimum=minimum
        self.speed=speed
        self.best=None
        self.limit=minimum
    def tick(self,distance,elapsed):
        remaining=abs(distance)
        if self.best is None:
            self.best=remaining
            self.limit=self.base=budget(remaining,self.speed,self.minimum)
        elif self.best-remaining>=12:
            self.best=remaining
            self.limit=max(self.limit,min(self.base+2.,elapsed+.8))
        return self.limit

