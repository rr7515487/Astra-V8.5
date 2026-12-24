# Re-export existing entry points to keep callers and offline tools compatible.
from 战斗与巡逻.任务优先级 import activity, essentials, flower_task, home_tasks, phase, resumed
from functools import wraps
def serialized(fn):
    @wraps(fn)
    def call(self,*args,**kwargs):
        with self._input_lock85:
            return fn(self,*args,**kwargs)
    return call

import time
from dataclasses import dataclass

@dataclass(frozen=True)
class Observation:
    sequence:int
    sampled:float
    platform:object
    tracks:tuple
    status:tuple
    position:tuple=()
    epoch:object=None
    resumed:float=0.

    def current(self,motion,now):
        stamp=self.status[0]
        cutoff=getattr(motion,'resume_capture_cutoff',0.)
        return (self.status[-1] and stamp is not None and 0<=now-stamp<=.35
                and self.resumed==getattr(motion,'resumed_t',0.)
                and (not isinstance(cutoff,(int,float)) or stamp>=cutoff)
                and not interrupted85(motion))

def observe(motion,state,on_platform,tracks,now=None):
    import 战斗与巡逻.站位补扫 as station80
    t=time.monotonic() if now is None else now
    stamp=getattr(motion,'mob_result_captured_at',None)
    sequence=getattr(motion,'observation_id85',0)
    position=(getattr(state,"x",None),getattr(state,"y",None))
    epoch=getattr(state,"source_epoch85",None)
    resumed=getattr(motion,"resumed_t",0.)
    rows=tuple(tuple(t) for t in tracks)
    status=station80.frame_status(motion,state,on_platform,t)
    changed=(sequence!=getattr(motion,"observation_id85",0)
             or stamp!=status[0] or getattr(motion,"mob_result_captured_at",None)!=stamp
             or resumed!=getattr(motion,"resumed_t",0.))
    cutoff=getattr(motion,"resume_capture_cutoff",0.)
    if changed or (stamp is not None and isinstance(cutoff,(int,float)) and stamp<cutoff):
        status=(stamp,False,False,False)
        rows=()
    return Observation(sequence,t,getattr(state,'pid',None),rows,status,position,epoch,resumed)

def route(mode,style,smart,density):
    if mode!='platform':return 'fixed'
    if style!='full':return 'single'
    return 'adaptive' if smart and not density else 'route'

def mode_label85(mode,style):
    kind=route(mode,style,False,False)
    if kind=="route":return "全图"
    if kind=="single":return "单平台"
    return "抢怪" if mode=="grab" else "定点"

def dispatch(owner,api,mode):
    kind=route(mode,api.PATROL_STYLE,api.SMART_PATROL,api.DENSITY_ORDER)
    if vars(owner).get("_mode85")!=kind:
        owner._mode85=kind
        phase(owner,"模式进入")
    if kind=='fixed':return owner.tick()
    if kind=='single':return owner._single85()
    if kind=='route':
        owner.smart_labels={}
        return owner.full_patrol_cycle()
    import 战斗与巡逻.智能巡逻 as smart_patrol
    return smart_patrol.cycle(owner,api)

from collections import Counter,deque
from threading import Lock

class Results:
    def __init__(self):
        self.lock=Lock()
        self.counts=Counter()
        self.recent=deque(maxlen=128)
    def record(self,name,start,state):
        with self.lock:
            self.counts[name,state]+=1
            self.recent.append((name,state,round((time.monotonic()-start)*1000,2)))
    def summary(self):
        with self.lock:
            return dict(self.counts),list(self.recent)[-4:]

def measured(fn):
    @wraps(fn)
    def call(self,*args,**kwargs):
        recorder=vars(self).get('_results85')
        if recorder is None:return fn(self,*args,**kwargs)
        task={"go_flower":"接花","loot_tour":"拾取"}.get(fn.__name__)
        start=time.monotonic()
        state='interrupted'
        try:
            if task:
                with activity(self,task):
                    result=fn(self,*args,**kwargs)
            else:
                result=fn(self,*args,**kwargs)
            state='false' if result is False else 'true' if result is True else 'returned'
            return result
        except TimeoutError:
            state='timeout'
            raise
        except Exception as exc:
            state=type(exc).__name__
            raise
        finally:
            recorder.record(fn.__name__,start,state)

    return call

class Phase:
    def __init__(self,journal,clock=time.monotonic):
        self.journal=journal
        self.clock=clock
        self.current=None
        self.totals=Counter()
    def enter(self,mode,name,reason="",frame=None):
        now=self.clock()
        key=(mode,name,reason)
        if self.current is not None:
            dt=max(0,now-self.start)
            same=key==self.current
            if same and (self.notified or dt<2):return
            if not same:self.totals[self.current[1]]+=dt
            if dt>=.25:
                m,n,r=self.current
                self.journal.event("状态持续" if same else "状态结束",mode85=m,state85=n,
                    reason=r,duration85=round(dt,3),frame85=getattr(frame,"sequence",None))
            if same:
                self.notified=True
                return
        self.current=key
        self.start=now
        self.notified=False

def cast_poll85(remaining, cap):
    """Only shorten the final poll. Caller rechecks readiness and safety."""
    return min(cap, max(.001, remaining))


def resolve_state(interrupted,dry,valid,task,attacking,moving):
    """Same precedence for all modes. Diagnostics must never issue input."""
    if interrupted:return "暂停或中断"
    if dry:return "只看不按"
    if not valid:return "定位异常"
    if task:return task
    if attacking:return "攻击"
    return "移动" if moving else "观察"

class PauseMonitor:
    def __init__(self):
        self.key=None
        self.reported=False
    def sample(self,now,state,pid,x,stamp,event):
        if state not in ("观察","定位异常"):
            self.key=None
            return
        key=(state,pid)
        if key!=self.key or now<self.last or now-self.last>2 or (
                x is not None and self.x is not None and abs(x-self.x)>8):
            self.key=key
            self.start=now
            self.x=x
            self.reported=False
        self.last=now
        if not self.reported and now-self.start>=2:
            reason=("画面未到或过期" if stamp is None or not 0<=now-stamp<.35 else
                    "位置不可信" if state=="定位异常" else "持续观察，未记录持续按键")
            event("停顿复核",state=state,reason=reason,duration85=round(now-self.start,2))
            self.reported=True

def interrupted85(motion):
    return any(getattr(motion,k,False) is True for k in ('paused','manual_takeover','lie_active','_lie_hit'))

@dataclass(frozen=True)
class Command:
    key:str
    hold:bool
    generation:float

@dataclass(frozen=True)
class Outcome:
    state:str
    elapsed_ms:float=0.

def dispatch_input(owner,command,stop):
    """One commit point for fixed, patrol and in-transit skill input."""
    motion=getattr(owner,'motion',owner)
    def cancelled():
        return (stop.is_set() or interrupted85(motion)
                or getattr(motion,'resumed_t',0.)!=command.generation)
    key=command.key
    if not key or cancelled():return Outcome("cancelled")
    kb=owner.kb
    started=time.perf_counter()
    try:
        ok=kb.press(key) if command.hold else kb.tap(key,0.06)
    except Exception:
        if command.hold and key in kb.down:
            end_hold(kb,key,stop,RuntimeError)
        raise
    ms=round(1000*(time.perf_counter()-started),2)
    motion._input_ms85=ms
    if cancelled():
        if command.hold and key in kb.down:
            end_hold(kb,key,stop,RuntimeError)
        return Outcome("interrupted",ms)
    journal=getattr(owner,"journal",None)
    if ok is False or (command.hold and key not in kb.down):
        if journal:journal.event("出招未确认",skill=key,held85=command.hold)
        return Outcome("rejected",ms)
    if journal:
        if command.hold:journal.cast(key,True)
        else:journal.cast(key)
    return Outcome("accepted",ms)

def execute(owner,key,stop,*,hold=False,generation=None):
    motion=getattr(owner,'motion',owner)
    if generation is None:generation=getattr(motion,'resumed_t',0.)
    result=dispatch_input(owner,Command(key,hold,generation),stop)
    motion._last_input85=result
    return result.state=="accepted"

def commit_skill(owner,key,now):
    pending=vars(owner).pop("_pending_skill85",None)
    if pending is not None and pending[1]==key:
        owner.skill_last[pending[0]]=now

def preview(owner,mobs):
    motion=getattr(owner,'motion',owner)
    if interrupted85(motion):return None
    started=time.perf_counter()
    try:return _preview85(owner,mobs)
    finally:motion._select_ms85=round(1000*(time.perf_counter()-started),2)

def _preview85(owner,mobs):
    # Instance-level strategy overrides already supply their own selection contract.
    if "pick_attack" in vars(owner) or not hasattr(type(owner),"_select85"):
        return owner.pick_attack(mobs)
    return owner.pick_attack(mobs,reserve=False)

def end_hold(kb,key,stop,error):
    """Both fixed and patrol must release before a subsequent action."""
    try:
        if kb.release(key) is False and key in kb.down:
            kb.release_all()
            if key in kb.down:raise error("攻击键未确认释放，停止运行")
    except Exception:
        stop.set()
        raise

def clear_intent(visit):
    visit.chase=visit.replace80=visit.redirect80=None
    visit.previous_goal=visit.braked_for=visit.locked_tid=visit.locked_world=None
    progress=getattr(visit,'progress80',None)
    if progress is not None:progress.reset()

class ReviewTimeout:
    # Expiry only drops intent. Never infer empty, confirm a target or move.
    def __init__(self):
        self.since=None
    def expired(self,waiting,now):
        if not waiting:
            self.since=None
        elif self.since is None or now<self.since:
            self.since=now
        elif now-self.since>=2:
            self.since=now
            return True
        return False

@dataclass(frozen=True)
class Decision:
    kind:str
    action:object
    reason:str

def decide_hold(action,held,skill,front,opposite,age,missing,bridge,fresh):
    """Pure arbitration. A changed target cannot also request a new walk this tick."""
    if action and action[:2]==held:
        return Decision("continue",action,"当前技能")
    minimum=max(1,int(skill.get("min") or 1))
    if action and action[0]!=held[0] and front<minimum:
        return Decision("cast",action,"切换技能")
    wait=delay85(skill.get("wait"))
    cycle=0. if wait==0 else min(1.2,max(.6,wait))
    if age<cycle:
        return Decision("hold",None,"动作保护")
    reverse=bool(fresh and not front and action and action[0]==held[0]
                 and action[1] in ("left","right") and action[1]!=held[1] and opposite>=minimum)
    if not reverse and ((not front and missing<.45) or bridge):
        return Decision("hold",None,"短暂遮挡")
    return Decision("cast" if action else "release",action,"转向" if reverse else "重新选招")


def delay85(raw):
    """An omitted legacy setting still uses the default. Explicit zero is meaningful."""
    import math
    try:value=float(raw)
    except (TypeError,ValueError):return .7
    return value if math.isfinite(value) and value>=0 else .7

def cast_delay85(raw,combo=False):
    value=delay85(raw)
    return max(5.,value) if combo else max(.1,value)

