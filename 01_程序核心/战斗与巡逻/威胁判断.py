"""Local combat hints, never treat inferred aggro as a confirmed kill."""
from dataclasses import dataclass
from 视觉识别.战斗状态条 import Memory
from 数据与分析.诊断时间线 import emit



@dataclass(frozen=True)
class Traits:
    attack: str = '未知'
    seeks: bool = False


# 7130000: user-observed ranged retaliation after an attack.
RANGED = Traits('远程',True)
UNKNOWN = Traits()
KNOWN = {'7130000':RANGED}


def traits(mob):
    key=str(mob.get('id',''))
    if key in KNOWN:
        return KNOWN[key]
    attack=mob.get('attackType')
    label={'melee':'近战','ranged':'远程','近战':'近战','远程':'远程'}.get(str(attack),'未知')
    return Traits(label,mob.get('firstAttack') in (True,1))


def map_risk(mobs,ladders):
    n=sum(mobs.values())
    ranged=sum(v for k,v in mobs.items() if KNOWN.get(str(k),UNKNOWN).attack=='远程')
    return min(.25,ranged/max(n,1)*(.08+.04*min(ladders,4))) if ladders else 0.


class Threats:
    def __init__(self,md):
        self.types={str(m['id']):traits(m) for m in md.mobs if 'id' in m}
        self.solo=next(iter(self.types.values())) if len(self.types)==1 else UNKNOWN
        self.memory=Memory()
        self.marks={}
        self.cool={}
        self.focus=None
        self.recover=None
        self.resume=None

    def reset_if_needed(self,motion):
        resumed=getattr(motion,'resumed_t',0)
        if resumed!=self.resume:
            self.memory=Memory()
            self.marks.clear()
            self.cool.clear()
            self.recover=None
            self.resume=resumed

    def remember(self,pid,tracks,now):
        for tid,dx,dy in tracks:
            if tid is not None:
                self.marks[(pid,tid)]=now
        if len(self.marks)>96:
            self.marks=dict(sorted(self.marks.items(),key=lambda item:item[1])[-64:])

    def ranked(self,pid,tracks,kinds,now,rope=None,hit=False):
        candidates=[]
        for t in tracks:
            tid,dx,dy=t
            kind=self.types.get(str(kinds.get(tid)),self.solo)
            danger=kind.attack=='远程' and kind.seeks
            age=now-self.marks.get((pid,tid),-100)
            hp=self.memory.hp((pid,tid),now)
            if hp is not None and abs(dx)<=320 and (rope is None or danger):
                candidates.append(((False,not danger,hp,abs(dx)),t))
                continue
            marked=0<=age<(10 if danger else 6)
            if not danger and not (kind.seeks and marked and abs(dx)<=160):
                continue
            if abs(dx)>500:
                continue
            nearby=rope is not None and abs(dx-rope)<=220 and abs(dx)<=320
            if not (marked or (danger and (nearby or hit))):
                continue
            candidates.append(((not marked,not danger,1.1,abs(dx)),t))
        return [t for _,t in sorted(candidates,key=lambda item:item[0])]

    def observed(self,motion,st,tracks,now,rope=None,hit=False):
        stamp=getattr(motion,'mob_result_captured_at',None)
        journal = getattr(motion,'journal',None)
        reason = ('人物无效' if not st.ok else '梯上' if st.on_ladder else '无平台' if st.pid is None
                  else '滚屏不可信' if not getattr(st,'scroll_trusted',True) else '无帧' if stamp is None
                  else '帧龄异常' if not 0<=now-stamp<=.35 else None)
        if reason:
            emit(journal,'hp','入口/'+reason,stamp,pid=st.pid)
            return None
        if getattr(motion,'_sthread',None) is not None:
            import 战斗与巡逻.战斗逻辑 as combat64
            if stamp!=combat64.confirmed_frame(motion):
                emit(journal,'hp','入口/未确认帧',stamp,pid=st.pid)
                return None
            sample=getattr(motion,'_decision70',None) or getattr(motion,'_mob_result',None)
            view=sample[2] if sample and sample[0]==stamp and len(sample)>2 else None
        else:
            view=getattr(motion,'_combo_view',None)
        if view and getattr(motion,'bars60',False):
            self.memory.observe(view,st.pid,stamp,self.marks,motion)
        else:
            emit(journal,'hp','入口/未开启' if view else '入口/缺视图',stamp,pid=st.pid)
        kinds={t[0]:t[5] for t in view[3]} if view else {}
        return self.ranked(st.pid,tracks,kinds,now,rope,hit)

    def fallen(self,after,edge,now,hurt,failed):
        if (failed and edge.kind in ('grab','climb_exit','jump_to_ladder','rope_transfer')
                and after.ok and not after.on_ladder and after.platform is not None
                and getattr(after,'scroll_trusted',True)):
            if hurt or any(pid==after.pid and 0<=now-t<6 for (pid,_),t in self.marks.items()):
                self.recover=(after.pid,now+2.5,hurt)

    def gate(self,bot,st,edge):
        """Return True to read a new position before another route decision."""
        import time
        motion=bot.motion
        self.reset_if_needed(motion)
        if not st.ok or st.on_ladder or st.platform is None or st.x is None:
            return False
        now=time.monotonic()
        hit=bool(self.recover and self.recover[0]==st.pid and now<self.recover[1])
        recent=max((t for (p,_),t in self.marks.items() if p==st.pid),default=-100)
        if not hit and edge.kind not in ('grab','jump_to_ladder') and not (
                edge.kind in ('down_jump','jump_across','walk_off') and now-recent<6):
            return False
        if not hit and edge.kind=='grab' and edge.dir!='up':
            return False
        tracks=bot._same_platform_tracks(st,motion.scan_tracks(st) or [])
        rope=(edge.x-st.x) if edge.x is not None else 0
        choices=self.observed(motion,st,tracks,time.monotonic(),rope,hit and self.recover[2])
        if not choices:
            if choices is None and (hit or any(p==st.pid and 0<=now-t<6 for (p,_),t in self.marks.items())):
                return 'avoid'
            # A vanishing bar alone is not a kill. Allow a bounded fresh-frame review.
            if now-recent<.75 and not getattr(motion,'route_station_empty',lambda p:False)(st.platform):
                motion.kb.release_all()
                time.sleep(.09)
                return True
            return False
        target=choices[0][0]
        self.recover=None
        if now<self.cool.get(st.pid,0):
            bot.log(f'P{st.pid} 威胁 #{target} 仍在，暂缓此绳，重新选路')
            return 'avoid'
        self.cool[st.pid]=now+7
        motion.kb.release_all()
        motion._chained=None
        reason='落地复核' if hit else '爬绳前'
        bot.log(f'{reason} P{st.pid} 优先处理威胁 #{target}')
        self.focus=(st.pid,target)
        try:
            bot.fight_station(st.pid,st.x,dwell=0,stay_max=3.5,travel_clear=True)
        finally:
            self.focus=None
        return True
