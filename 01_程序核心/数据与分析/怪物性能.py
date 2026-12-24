"""In-process monster diagnostics. No frames or user input are stored."""
import time,threading
from collections import deque,Counter,OrderedDict

class Metrics:
    def __init__(self):
        self.lock=threading.Lock()
        self.maps=OrderedDict()
    def record(self,mid,mode,ms,n,scan=0,extra=0,partial=0,cv_ms=0,errors=0):
        key=(str(mid),mode)
        with self.lock:
            counter,window=self.maps.setdefault(key,(Counter(),deque(maxlen=120)))
            self.maps.move_to_end(key)
            if len(self.maps)>32:self.maps.popitem(last=False)
            counter.update(frames=1,hits=n,empty=int(n==0),scans=scan,extra=extra,partial=partial,errors=errors,cv_ms=cv_ms)
            window.append(ms)
    def report(self):
        rows=["怪物识别 · 最近活跃地图（进程累计，耗时取最近120帧）"]
        with self.lock:
            for (mid,mode),(c,w) in reversed(self.maps.items()):
                rows.append(f"{mid} {mode}  {c['frames']}帧  空帧 {c['empty']}  框 {c['hits']}  均值 {sum(w)/len(w):.1f}ms  P95 {sorted(w)[int((len(w)-1)*.95)]:.1f}ms")
                rows.append(f"  CV {c['scans']}次  均值 {c['cv_ms']/max(1,c['scans']):.1f}ms  补框 {c['extra']}  局部确认 {c['partial']}  异常 {c['errors']}")
        return "\n".join(rows+["补框是合并后的新增框，不能当作真实漏检率。"])
metrics=Metrics()

from 数据与分析.全局诊断 import note

def measure(det,frame,exclude_boxes,mid,mode,journal=None):
    start=time.perf_counter()
    try:
        hits=det.detect(frame,exclude_boxes=exclude_boxes)
    except Exception:
        ms=(time.perf_counter()-start)*1000
        note(journal,frame,mid,mode,det,ms,0,(0,0,0,0,1),True)
        metrics.record(mid,mode,ms,0,errors=1)
        raise
    ms=(time.perf_counter()-start)*1000
    meta=getattr(det,"__dict__",{}).get("_cv_stats")
    if meta is None:meta=(1,0,getattr(det,'partial_count',0),ms,0) if getattr(det,'backend','')=='OpenCV' else (0,0,0,0,0)
    metrics.record(mid,mode,ms,len(hits),*meta)
    note(journal,frame,mid,mode,det,ms,len(hits),meta,False,exclude_boxes,hits)
    return hits

def overlap(a,b):
    x,y=a.center
    u,v=b.center
    return abs(x-u)<.48*min(a.w,b.w) and abs(y-v)<.48*min(a.h,b.h)


def _center_distance(a,b):
    return abs(a.center[0]-b.center[0])+abs(a.center[1]-b.center[1])

def _same_detection(a,b):
    if min(a.w,a.h,b.w,b.h)<=0:return False
    if a.mob_id==b.mob_id:return overlap(a,b)
    return _iou(a,b)>=.83


def _iou(a,b):
    # Different classes with essentially the same footprint may be conflicting
    # labels for one target. A partial overlap alone is not evidence of that.
    ix=max(0,min(a.x+a.w,b.x+b.w)-max(a.x,b.x))
    iy=max(0,min(a.y+a.h,b.y+b.h)-max(a.y,b.y))
    i=ix*iy
    return i/max(1,a.w*a.h+b.w*b.h-i)

def merge_hits(yolo,templates):
    """One CV observation can explain at most one YOLO observation."""
    base=list(yolo)
    used=set()
    appended=[]
    for h in sorted(templates,key=lambda m:m.score,reverse=True):
        choices=[(_center_distance(h,b),j) for j,b in enumerate(base)
                 if j not in used and _same_detection(h,b)]
        if choices:
            used.add(min(choices)[1])
        elif (not any(_iou(h,b)>=.83 for b in base)
              and not any(_same_detection(h,b) for b in appended)):
            appended.append(h)
    return base+appended

