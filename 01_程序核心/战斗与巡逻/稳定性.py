import math

class Watch:
    def __init__(self):
        self.pid=None
        self.last=self.start=self.review=0
        self.visits={}
        self.valid_since=None

    def tick(self,pid,now,valid,cast,stamp=None):
        if pid is None or pid!=self.pid or not 0<=now-self.last<=4:
            self.valid_since=None
            self.start=now
            self.review=now
        self.pid=pid
        self.last=now
        if cast and self.start<cast<=now:
            self.start=cast
        if not valid or pid is None:
            self.valid_since=None
            return False
        stamp=now if stamp is None else stamp
        if self.valid_since is None or stamp<self.valid_since:
            self.valid_since=stamp
        return stamp-self.valid_since>=.12 and now-self.start>=10

    def due(self,now):
        if now-self.review<10:return False
        self.review=now
        return True

    def probe(self,plan,current,now,cost):
        options=[]
        for i,m in plan.mem.items():
            if i==current or m.retry>now:continue
            auxiliary=i in plan.aux63
            if auxiliary:
                # Only inspect an allowed side after confirmed main-floor clearance.
                if current not in getattr(plan,'main63',()) or current not in plan.confirmed_empty:continue
                if i in plan.visible or now-self.visits.get(i,-100)<35:continue
                if any(now-self.visits.get(k,-100)<18 for k in plan.aux63):continue
            if i in plan.confirmed_empty or (m.count==0 and now-m.seen<6):continue
            if now-self.visits.get(i,-100)<18:continue
            go=cost(i)
            if go is None or not 0<=go<=40:continue
            back=plan.back64(i,current)
            if back is None or not math.isfinite(back) or back<0:continue
            if auxiliary and go+back>12:continue
            if plan.left64 is not None and plan.left64<=go+back+10:continue
            options.append((i not in plan.visible,self.visits.get(i,-100),-max(0,m.count) if now-getattr(m,"seen",0)<12 else 0,go,i))
        if options:return min(options)[-1]

def sample_role(session,m,now,state,dt):
    q=session.quality
    sample=getattr(m,"_direct_player_frame",None)
    t,_,p=sample or (None,None,None)
    fresh=t is not None and 0<=now-t<.35 and isinstance(p,dict)
    direct=fresh and p.get("found") and not (p.get("predicted") or p.get("cv_bridge") or p.get("source")=="cv_bridge" or "预测" in str(p.get("source")))
    trace = getattr(session,'trace_r2',None)
    if trace is not None:
        trace.poll(fresh,direct,p,dt)
    # Poll coverage and distinct observations have different denominators.
    q["人物采样次数"]=q.get("人物采样次数",0)+1
    q["人物新鲜次数"]=q.get("人物新鲜次数",0)+int(fresh)
    if direct:
        session.role_gap80=None
    else:
        q["无直接确认秒"]=round(q.get("无直接确认秒",0)+dt,3)
        session.role_gap80=(getattr(session,"role_gap80",None) or 0)+dt
        q["最长无直接确认秒"]=max(q.get("最长无直接确认秒",0),round(session.role_gap80,3))
    if fresh and t!=getattr(session,"role_stamp72",None):
        session.role_stamp72=t
        q["人物帧"]=q.get("人物帧",0)+1
        q["人物确认"]=q.get("人物确认",0)+int(bool(direct))
    if state=="观察":
        key=("观察·接花" if getattr(session.b,"_flower_wait60",False) else
             "观察·缺少新人物帧" if not fresh else "观察·人物未确认" if not direct else "观察·已定位待决策")
        q[key]=round(q.get(key,0)+dt,3)
        if key=='观察·已定位待决策':
            runner=session.b
            phase=getattr(getattr(runner,'_phase85',None),'current',None)
            reason=phase[1] if isinstance(phase,tuple) and len(phase)>1 else ''
            frame=getattr(runner,'_last_frame85',None)
            if getattr(runner,'_patrol_cast_ready_at',0)>now:detail='技能等待'
            elif reason in ('复核','等待刷新','回位','追击','巡查'):detail=reason
            elif reason=='攻击尝试':detail='攻击衔接'
            elif frame is not None and not getattr(frame,'tracks',None):detail='未见目标'
            else:detail='其他'
            field='决策细分·'+detail
            q[field]=round(q.get(field,0)+dt,3)
