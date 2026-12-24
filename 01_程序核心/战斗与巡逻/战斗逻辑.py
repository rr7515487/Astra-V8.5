"""Short-lived combat evidence. Never write to skill presets."""
import math
from 数据与分析.诊断时间线 import evidence46e

def followup65(count,stamp,now,remaining):
    if stamp is None or not 0<=now-stamp<=.25:return .12
    # Re-evaluate a thinning group before the next attack cycle.
    return max(.025,min(.055 if count<=1 else .08,remaining))

def project(tracks,age):
    if not isinstance(tracks,(list,tuple)):return {}
    horizon=min(.16,max(.04,age+.045))
    return {t.tid:max(-18,min(18,t.vx*horizon)) for t in list(tracks)
            if not t.misses and t.fresh() and math.isfinite(t.vx)}

def confirmed_frame(motion):
    result = getattr(motion, "_decision70", None)
    if isinstance(result, tuple) and len(result) >= 4:
        return result[3]
    return getattr(motion, "_confirmed_stamp", None)


def snapshot_shift(motion, stamp, age):
    sample = getattr(motion, "_decision70", None)
    if not isinstance(sample, tuple) or len(sample) < 5:
        return project(getattr(getattr(motion, "tracker", None), "tracks", ()), age)
    if sample[0] != stamp or not 0 <= age <= .35:
        return {}
    horizon = min(.16, max(.04, age + .045))
    return {tid: max(-18, min(18, vx*horizon)) for tid, vx in sample[4]
            if isinstance(vx, (int, float)) and math.isfinite(vx)}


def prioritize(tracks,focus,single):
    if single:return [focus]
    return [focus]+[t for t in tracks if t[0]!=focus[0]]

class Feedback:
    def __init__(self):
        self.last=None
        self.rows={}
    def observe85(self,owner,skill,side,seen,locked,pid,stamp,danger,now,reach,cast):
        # Decouple fresh observations from cast cadence. Never refresh threat on a frame alone.
        if not isinstance(stamp,(int,float)) or not 0<=now-stamp<=.35:return
        if not cast and self.last is not None and stamp<=self.last:return
        targets=owner._patrol_hold_targets(skill,side,seen)
        if skill.get("type")!="aoe":
            targets=sorted(targets,key=lambda t:(t[0]!=locked,abs(t[1])))[:1]
        journal=getattr(owner,'journal',None)
        if cast:
            danger.remember(pid,targets,now)
            if getattr(journal,'timeline46',None) is not None:
                for tid,dx,dy in targets:
                    if tid is not None:
                        from 数据与分析.诊断时间线 import image_tag_x71
                        evidence46e(journal,'target',stamp,raw_tag=image_tag_x71(stamp,motion=owner),pid=pid,tid=tid,mark=now,skill=skill.get('key'),
                                    dx=dx,dy=dy,side=side,reach=reach)
            if journal and targets and (self.last is None or stamp>self.last):
                journal.event('技能覆盖采样',skill=skill['key'],targets=len(targets))
        self.sample(pid,skill['key'],stamp,targets,danger.memory,journal,reach)

    def sample(self,pid,key,stamp,targets,memory,journal,reach):
        if stamp is None or (self.last is not None and self.last>=stamp) or not targets:return
        self.last=stamp
        if len(self.rows)>96:self.rows.clear()
        read_hp=memory.observed_hp85 if hasattr(type(memory),"observed_hp85") else memory.hp
        for tid,dx,_ in targets:
            hp=read_hp((pid,tid),stamp)
            if hp is None:continue
            k=pid,key,tid
            before,first,last,n=self.rows.get(k,(hp,stamp,stamp,0))
            if stamp-last>.600001 or hp>before+.04:first,n=stamp,0
            if hp<before-.025 and n:
                if journal:journal.event("有效射程样本",skill=key,distance=round(abs(dx)),reach=reach)
                first,n=stamp,0
            elif stamp-first>=2.4 and n>=5:
                if journal:journal.event("血量未下降",skill=key,target=tid,distance=round(abs(dx)))
                first,n=stamp,0
            self.rows[k]=(hp,first,stamp,n+1)


def note_aoe_target(visit, mode, stamp, trusted, now):
    # Reprocessing a frame must not extend the platform attack grace period.
    if mode != "platform":
        visit.aoe_last_target_at = now
    elif trusted and isinstance(stamp, (int, float)) and 0 <= now - stamp <= .35:
        visit.aoe_last_target_at = max(visit.aoe_last_target_at, stamp)
