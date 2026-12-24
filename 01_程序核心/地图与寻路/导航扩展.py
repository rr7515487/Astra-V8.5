"""全图巡逻的纯状态更新。时间使用 monotonic 秒。"""
class Transfer:
    def __init__(self, start, origin):
        self.start=self.last=start
        self.origin=origin
        self.pid=None
        self.count=0

    def tick(self, now, stamp, st):
        if now-self.start>=.35:
            return "timeout"
        if stamp<=self.last or not 0<=now-stamp<=.20:
            return "wait"
        self.last=stamp
        if not st.ok or not getattr(st,"scroll_trusted",True) or st.on_ladder or st.pid is None:
            self.count=0
            return "wait"
        self.count=self.count+1 if st.pid==self.pid else 1
        self.pid=st.pid
        if self.count>=2:
            if self.pid!=self.origin:return "land"
            if stamp-self.start>=.25:return "same"
        return "wait"

def velocity(v,d,dt,limit):
    if not dt:return v
    if d and v*d<0:
        v=d*min(limit,1500*dt)
    return v

def tolerance(a,b,normal):
    widths=[p.x_max-p.x_min for p in (a,b) if p is not None]
    if widths and min(widths)<144:
        return min(normal,max(5,int(min(widths)/14)))
    return normal

def runup(p,goal):
    if p is None:return goal
    pad=min(14,max(0,(p.x_max-p.x_min)//4))
    return min(p.x_max-pad,max(p.x_min+pad,goal))

def anchor(previous,stamp,raw,ladder,offset,step):
    target=ladder.x+offset
    if abs(raw-target)>max(18,min(32,step*1.6)):
        return None,None
    ok=previous and previous[0]==ladder.id and 0<stamp-previous[1]<=.25
    if previous and previous[:2]==(ladder.id,stamp):
        return previous,previous[2]
    return (ladder.id,stamp,target if ok else None),target if ok else None

class Density:
    def __init__(self):
        self.start=self.last=None
        self.frames=0

    def leave(self,stamp,count,valid,better):
        if not valid or count!=1:
            self.__init__()
            return False
        if self.last is not None and stamp<=self.last:return False
        if self.last is None or stamp-self.last>.55:
            self.start=stamp
            self.frames=0
        self.last=stamp
        self.frames+=1
        return self.frames>=3 and stamp-self.start>=(.9 if better else 2.8)

def crowded(md,frames,pid,now):
    if len(frames)<2:return False
    for stamp,*_,feet in frames[-2:]:
        if not 0<=now-stamp<=.6:return False
        if sum(getattr(md.find_platform(x,y,32,24),"id",None)==pid for x,y in feet)<3:
            return False
    return frames[-1][0]>frames[-2][0]
