"""按本次会话、地图、平台和方向记录未完成的补扫，冷却不等于已清场。"""
class Scout:
    def __init__(self):
        self.rows={}

    def clear(self,pid):
        for k in list(self.rows):
            if k[0]==pid:self.rows.pop(k)

    def ready(self,pid,end,now):
        return now>=self.rows.get((pid,end),(0,0))[1]

    def note(self,pid,end,now,arrived,progress):
        key=pid,end
        if not arrived and progress:
            self.rows.pop(key,None)
            return None
        n,until=self.rows.get(key,(0,0))
        if until>now:return None
        count=1 if until or n==0 else n+1
        self.rows[key]=count,now+8 if count>=3 else 0
        if count>=3:return "到达但视野不足" if arrived else "行走无进展"

def scout(owner):
    if not hasattr(owner,"_scout80"):owner._scout80=Scout()
    return owner._scout80

def review_ends(self,st,p,pid,sweep_ends,scouted,scans,require_view,trusted,
                timed,try_blink,time,log_throttled):
    """True 交回调度。调用者已验证无目标，不将超时或冷却当作清场证据。"""
    import 战斗与巡逻.巡逻定位 as patrol_position
    from 视觉识别.可见范围 import Sweep
    sweep=getattr(getattr(self,"_smart_active",None),"sweep",None)
    shared=require_view and isinstance(sweep,Sweep) and sweep.pid==pid
    if shared:
        # Only current, timestamped observations may suppress a revisit.
        scouted.clear()
    if not require_view:scouted.update(end for end in sweep_ends if abs(st.x - end) <= 24)
    ends = patrol_position.unseen(sweep_ends, scouted,
        lambda span: self.motion.route_station_empty(p, span))
    if not require_view or trusted:
        scouted.update(end for end in sweep_ends if end not in ends)
    if not ends:
        if require_view and trusted:
            self.log(f"P{pid} 两侧分段复核无怪，换站")
            return True
        if timed:
            self._release_patrol_attack()
            log_throttled("patrol_hold_empty",
                          f"    P{pid} 暂无有效目标，等待完整清场证据或本站计时结束", every=3.0)
            time.sleep(0.05)
            return False
        return True
    if shared and trusted:
        ends=[e for e in ends if not sweep.covered(0 if e==sweep_ends[0] else 1,time.monotonic())]
    available=[e for e in ends if scans.ready(pid,e,time.monotonic())]
    if not available:
        self._release_patrol_attack()
        time.sleep(.12)
        return True
    target = min(available, key=lambda end: abs(st.x - end))
    span = (min(sweep_ends), sum(sweep_ends)/2) if target == sweep_ends[0] else (sum(sweep_ends)/2, max(sweep_ends))
    log_throttled("patrol_scout", f"    P{pid} 仅补扫未确认范围 x={span[0]:.0f}~{span[1]:.0f}", every=2)
    def check_scout(walking):
        if not walking.ok or walking.on_ladder or walking.pid != pid:
            return True
        nearby = self._same_platform_tracks(walking, self.motion.scan_tracks(walking) or [])
        return bool(nearby) or self.motion.route_station_empty(p, span)
    if try_blink(target):
        return False
    old_x=st.x
    arrived=self.motion.walk_to_x(target,tol=20,stay_on=pid,timeout=.6,
                                  patrol_should_yield=check_scout)
    if arrived and (not require_view or self.motion.route_station_empty(p,span)):
        scouted.add(target)
        scans.rows.pop((pid,target),None)
    else:
        pos=self.motion.read()
        if pos.ok and pos.pid==pid and not pos.on_ladder and pos.x is not None:
            progress=abs(old_x-target)-abs(pos.x-target)>8
            reason=scans.note(pid,target,time.monotonic(),arrived,progress)
            if reason:
                self.log(f"P{pid} 补扫 {target:.0f} · {reason}，此端暂缓8秒")
        time.sleep(.04)
    return False

from dataclasses import dataclass, field

@dataclass
class Visit:
    """Mutable state for one stay, never shared between platforms or sessions."""
    locked_tid: object = None
    locked_world: object = None
    repressed: bool = False
    key_held_since: float = 0.0
    next_hold_count: float = 0.0
    aoe_last_target_at: float = 0.0
    last_hold_sample: object = None
    hits: dict = field(default_factory=dict)
    hit_t: dict = field(default_factory=dict)
    held_seconds: dict = field(default_factory=dict)
    casts: int = 0
    patrol_cast_ready_at: float = 0.0
    retreat_side: object = None
    retreat_settled: object = None
    chase: object = None
    redirect80: object = None
    replace80: object = None
    progress80: object = field(default_factory=lambda: SweepProgress())
    last_seen: float = 0.0
    gave_up: dict = field(default_factory=dict)
    no_chase: dict = field(default_factory=dict)
    previous_goal: object = None
    braked_for: object = None

def leave(st,pid,locked_tid,safe,elapsed,limit,travel,full,last_pack,timed,adaptive,deadline,clock):
    if timed:
        return "timer" if not adaptive and clock>=deadline else None
    if elapsed<limit:
        return None
    if travel:
        return "travel"
    if full:
        from 战斗与巡逻.巡逻控制 import station_limit
        return "limit" if elapsed>=station_limit(limit,last_pack) else None
    finishing=(locked_tid is not None and st.ok and st.pid==pid and not st.on_ladder
               and safe is not None and safe[0]<=st.x<=safe[1])
    return "done" if not finishing or elapsed>=limit+2.5 else None


def frame_status(motion,st,on_platform,now):
    import 战斗与巡逻.战斗逻辑 as combat64
    stamp=getattr(motion,"mob_result_captured_at",None)
    valid=stamp is not None and 0<=now-stamp<=.35
    confirmed=valid and (getattr(motion,"_sthread",None) is None or stamp==combat64.confirmed_frame(motion))
    return stamp,valid,confirmed,confirmed and on_platform and getattr(st,"scroll_trusted",True)


def nearest_group(tracks,hold,vertical,blocked,now,enabled,direction,reach,style):
    if not enabled:
        return None
    same=[t for t in tracks if (hold or abs(t[2])<=vertical) and blocked.get(t[0],0)<=now]
    if not same:
        return None
    left=[t for t in same if t[1]<0]
    right=[t for t in same if t[1]>=0]
    group=max((g for g in (left,right) if g),
              key=lambda g:(len(g)+(.5 if direction and (g is right)==(direction=="right") else 0),
                            -min(abs(t[1]) for t in g)))
    near=min(group,key=lambda t:abs(t[1]))
    if len(group)==1 and abs(near[1])>reach*3 and style not in ("sweep","full"):
        return None
    return near

class SweepProgress:
    """连续同向走位，按新鲜坐标判断进展。短动作之间保留记录。"""
    def __init__(self):
        self.reset()

    def reset(self):
        self.key=self.last=None
        self.level=0

    def observe(self, key, raw, now, gap=.4):
        if self.key!=key or self.last is None or not 0<=now-self.last<=gap or abs(raw-self.origin)>=12:
            self.key,self.origin,self.since,self.level=key,raw,now,0
        self.last=now
        level=2 if now-self.since>=1.5 else int(now-self.since>=.7)
        if level<=self.level:
            return 0
        self.level=level
        return level

class Replacement85:
    """Switch only after seeing the same alternative in two fresh scans."""
    def __init__(self):
        self.pending = None

    def confirm(self, pid, old, target, stamp):
        previous = self.pending
        if old is None or target is None or old == target or stamp is None:
            self.pending = None
            return False
        key = pid, old, target
        self.pending = key, stamp
        if previous and previous[0] == key and 0 < stamp-previous[1] <= .2:
            self.pending = None
            return True
        return False


def combat_phase(visit, *, trusted, missing, stamp, ready):
    """丢锁时两个不同的新帧确认有替代目标。"""
    if not (missing and trusted and ready and stamp is not None):
        visit.replace80=None
        return "review" if missing else "normal"
    prior=visit.replace80
    if prior is None or not 0<=stamp-prior<=.3:
        visit.replace80=stamp
    elif stamp>prior:
        visit.replace80=None
        return "handoff"
    return "review"
