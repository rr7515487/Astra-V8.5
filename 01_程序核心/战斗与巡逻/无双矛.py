"""天空楼梯Ⅱ P1 无双枪与无双矛：只对已确认的同层目标评分。"""
from collections import Counter

def enabled(map_id,pid,skills):
    if str(map_id)!='200010300' or pid!=1 or len(skills or ())!=1:return False
    s=skills[0]
    return (s.get('type')=='aoe' and s.get('face') and s.get('key')
            and str(s.get('cn_lv'))=='30' and str(s.get('cn_id')) in ('1311003','1311004') and s.get('min',1)==1
            and not s.get('cd') and s.get('rx')==120 and not s.get('back'))

class Stats:
    def __init__(self,skill_id=1311003):
        self.skill_name='无双矛' if str(skill_id)=='1311004' else '无双枪'
        from collections import deque
        self.reasons=Counter()
        self.history=deque(maxlen=128)
        self.c=Counter()
        self.last=None
        self.side=None
        self.since=None
        self.targets=set()
    def reset(self):
        self.since=None
        self.targets.clear()

    def allow(self,now,x,bounds,anchor,targets,held):
        if not targets or not bounds:
            return False
        if self.since is None:self.since=now
        return fight_first(x,bounds,anchor,now-self.since,held,bool(self.targets.intersection(targets)))

    def decide(self,stamp,now,x,bounds,anchor,targets,held,enabled,due):
        # Preserve fixed priorities. Scores represent order, not expected XP.
        choices=[("return",10)]
        if due:
            choices.append(("return_for_buff",30))
        elif enabled and self.allow(now,x,bounds,anchor,targets,held):
            choices.append(("continue_attack",20))
        winner=max(choices,key=lambda item:item[1])[0]
        reason=("buff" if due else "disabled" if not enabled else
                "no_targets" if not targets else "out_of_bounds" if not bounds or
                not bounds[0]<=x<=bounds[1] or abs(anchor-x)>240 else
                "within_budget" if winner=="continue_attack" else "budget_expired")
        self.reasons[reason]+=1
        self.history.append((stamp,tuple(choices),winner,reason))
        return winner=="continue_attack"

    def add(self,stamp,side,n):
        if stamp is None or stamp==self.last:return
        self.last=stamp
        self.c['frames']+=1
        self.c['covered']+=min(n,6)
        self.c['multi']+=int(n>=2)
        self.c['turns']+=int(self.side is not None and self.side!=side)
        self.side=side
    def summary(self):
        c=self.c
        n=c['frames']
        return (f"{self.skill_name} P1 · {n}个攻击决策帧 · 预计平均覆盖 {c['covered']/max(n,1):.2f}只"
                f" · 多目标 {c['multi']/max(n,1):.1%} · 换向 {c['turns']}次（非实际命中）"
                f" · 回位决策 {dict(self.reasons)} · 最近记录 {list(self.history)[-3:]}")

def fight_first(x,bounds,anchor,age,engaged,repeat):
    # 最长只多留一轮补打，离开安全区、偏离太远时不生效。
    return (0<=age and bounds[0]<=x<=bounds[1] and abs(anchor-x)<=240
            and (age<.75 or (engaged and repeat and age<1.65)))

def near_side(xs,side):
    left=min([-x for x in xs if x<0] or [9999])
    right=min([x for x in xs if x>0] or [9999])
    if max(left,right)<9999 and abs(left-right)>140:return 1 if right<left else -1
    return side
