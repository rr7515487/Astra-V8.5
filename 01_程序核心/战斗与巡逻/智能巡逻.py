"""智能巡逻。只在站稳时决定去向，移动和战斗仍由原有控制器执行。"""
import math,time
import 地图与寻路.平台分析 as platform63
from collections import OrderedDict
from dataclasses import dataclass

@dataclass
class Memory:
    seen: float
    count: int = -1
    pack: int = 0
    cleared: float = -1
    refresh: float = 12
    penalty: float = 0
    retry: float = 0

    def update(self,stamp,xs,reach):
        if not math.isfinite(stamp) or (self.count>=0 and stamp<=self.seen):
            return
        if not math.isfinite(reach) or reach<=0 or any(not math.isfinite(x) for x in xs):
            return
        if xs and self.count==0 and self.cleared>=0:
            interval=stamp-self.cleared
            if 2<=interval<=45:
                self.refresh=.75*self.refresh+.25*interval
        if not xs and self.count!=0:
            self.cleared=stamp
        self.seen=stamp
        self.count=len(xs)
        xs=sorted(xs)
        self.pack=max((sum(x<=v<=x+reach for v in xs) for x in xs),default=0)

    def value(self,now,refresh=None):
        refresh=self.refresh if refresh is None else refresh
        age=now-self.seen
        if not math.isfinite(age) or age<0:return 0.
        if self.count==0 and age<2:
            return 0.
        if age>2:
            # 过期数据只决定探查顺序，不再外推存活数量。
            return min(3.5,age/max(4,refresh)*1.5)
        confidence=max(0,1-age/14)
        live=max(0,self.count)+.35*max(0,self.pack-1)
        return live*confidence+min(7,age/refresh*1.6)+min(4,max(0,age-20)/6)


def review66(fresh,pending,visible,empty,last_hit,now):
    if not fresh:return "画面不足，暂缓换层"
    if pending:return "本层发现目标，等待复核"
    if last_hit is None or empty or not 0<=now-last_hit<1.1:return
    if visible:return "已复核目标，继续本层攻击"
    if now-last_hit<.55:return "攻击后目标暂失，等待新帧"

def detour65(here,other,now):
    # Require a recently observed cluster if the main platform still pays.
    if not 0<=now-other.seen<=1.5 or other.count<2:return False
    if here and 0<=now-here.seen<=1.2 and here.count>0:
        return other.pack>=max(3,here.pack+2)
    return other.pack>=2 or other.count>=4

def worthwhile64(here,other,now,outbound,back,left):
    if back is None or not math.isfinite(back):return False
    trip=outbound+back
    if left is not None and left<trip+9:return False
    if trip>max(7,4*other.count):return False
    if here.count==0 and here.cleared>=0:
        until=max(0,here.refresh-(now-here.cleared))
        if trip>until+3 and other.count<4:return False
    return True

def retry_trip85(plan,origin,target,now,elapsed):
    # A failure from one side must not prohibit arrival from another side.
    key=(origin,target)
    history=plan.fail85
    n,until=history.get(key,(0,0))
    n=min(4,n+1) if now-until<120 else 1
    history[key]=(n,now+min(90.,max(8.,elapsed)*n))
    if len(history)>128:history.pop(next(iter(history)))

def loop_next(plan,current,now,cost,original):
    order=plan.order85
    if current not in order or len(order)<2:return original
    here=plan.mem[current]
    empty=current in plan.confirmed_empty
    if not empty and (current not in plan.visible or here.count!=1 or now-plan.enter85<12):
        return original
    # A fresh, dense destination keeps the normal benefit/cost comparison.
    if original in plan.visible and original!=current and plan.mem[original].count>=3:
        return original
    k=order.index(current)
    for pid in order[k+1:]+order[:k]:
        if pid not in plan.mem:continue
        m=plan.mem[pid]
        if m.retry>now or pid in plan.confirmed_empty or pid in plan.aux63:continue
        if m.count==0 and 0<=now-m.seen<2:continue
        travel=cost(pid)
        if travel is None or not 0<=travel<=18:continue
        if plan.left64 is not None and plan.left64<travel+10:continue
        if not empty and travel>9:continue
        # Do not override the cost-ranked choice for distant speculative targets.
        if m.count>=0 and now-m.seen>12 and travel>5:
            if pid!=original:plan.reject66[pid]="旧观测且路远，保留收益排序"
            continue
        plan.reason="循环推进 · 下一站"
        plan.cost_trace[pid]=round(travel,2)
        plan.reject66.pop(pid,None)
        return pid
    return original

class Planner:
    def __init__(self,md,ids,now):
        self.md=md
        ids=tuple(ids)
        allowed={i for i in ids if platform63.station(md,i)}
        self.main63={i for i in allowed if platform63.role(md,i)=='主平台'}
        self.aux63={i for i in allowed if platform63.role(md,i)=='辅助'}
        self.order85=list(dict.fromkeys(i for i in ids if i in allowed))
        self.at85=None
        self.enter85=now
        self.fail85={}
        self.travel63={}
        self.platforms={p.id:p for p in md.platforms if p.id in allowed}
        self.mem={i:Memory(now) for i in self.platforms}
        self.last=-1
        self.visible=set()
        self.confirmed_empty=set()
        self.hold_for_frame=False
        self.next_check=0
        self.arrived=-100
        self.goal=None
        from 战斗与巡逻.稳定性 import Watch
        self.watch=Watch()
        from 视觉识别.可见范围 import Sweep
        self.sweep=Sweep()
        self.split_empty=set()
        self.resume_cutoff=0.
        self.visited=set()
        self.costs=OrderedDict()

    def observe(self,motion,now,reach):
        frames=getattr(motion,'_route_frames',())
        from 视觉识别.可见范围 import EMPTY_TTL
        cutoff=getattr(motion,"resume_capture_cutoff",0.)
        if not isinstance(cutoff,(float,int)):
            cutoff=0.
        if cutoff>self.resume_cutoff:
            self.resume_cutoff=cutoff
            self.sweep.times.clear()
            self.confirmed_empty.clear()
            self.split_empty.clear()
            self.watch.tick(None,now,False,None)
        if (not frames or not 0<=now-frames[-1][0]<=EMPTY_TTL or frames[-1][0]<self.last
                or (cutoff>0 and frames[-1][0]<cutoff)):
            self.sweep.reset()
            self.split_empty.clear()
            self.visible.clear()
            self.confirmed_empty.clear()
            return False
        stamp=frames[-1][0]
        if stamp==self.last:
            if not self.sweep.complete(now,stamp):
                self.confirmed_empty.difference_update(self.split_empty)
                self.split_empty.clear()
            return True
        self.split_empty.clear()
        self.last=stamp
        rows=[]
        for t,_,_,_,_,_,feet in frames[-3:]:
            if not 0<=stamp-t<=.5 or (cutoff>0 and t<cutoff): continue
            row={}
            for x,y in feet:
                if not (math.isfinite(x) and math.isfinite(y)):continue
                p=self.md.find_platform(x,y,32,24)
                if p and p.id in self.mem:
                    row.setdefault(p.id,[]).append(x)
            rows.append((t,row))
        from 战斗与巡逻.战术决策 import Respawn
        if not hasattr(self,"hot70"):
            self.hot70={i:Respawn() for i in self.mem}
        self.visible=set(rows[-1][1])
        self.confirmed_empty=set()
        for i,p in self.platforms.items():
            prior=next((row[i] for t,row in reversed(rows[:-1]) if t<stamp and i in row),None)
            if i==self.sweep.pid and any(i in row for _,row in rows):
                self.sweep.times.clear()
            if prior and i in self.visible:
                xs=rows[-1][1][i]
                if len(xs)>len(prior):xs=prior
                mem=self.mem[i]
                learn=getattr(self,'learn',None)
                if learn and mem.count==0 and mem.cleared>=0 and 2<=stamp-mem.cleared<=45:
                    learn.add('刷新/'+str(i),stamp-mem.cleared,12)
                if learn and xs and stamp-getattr(mem,'sample_at',-1e6)>=5:
                    learn.add('怪量/'+str(i),len(xs))
                    mem.sample_at=stamp
                mem.update(stamp,xs,reach)
                self.hot70[i].observe(stamp,xs)
            elif (i not in self.visible and (not cutoff or frames[-3:][0][0]>=cutoff)
                  and motion.route_station_empty(p) and getattr(motion,"_route_frames",None) is frames):
                self.mem[i].update(stamp,[],reach)
                self.confirmed_empty.add(i)
                self.hot70[i].observe(stamp,[])
            elif (i==self.sweep.pid and i in self.main63 and not any(i in row for _,row in rows)
                  and (not cutoff or frames[-3:][0][0]>=cutoff)
                  and self.sweep.observe(motion,p,frames,now)):
                self.confirmed_empty.add(i)
                self.split_empty.add(i)
        return True

    def choose(self,current,now,cost):
        def estimate(i,m):
            learn=getattr(self,'learn',None)
            refresh=learn.value("刷新/"+str(i),m.refresh) if learn else m.refresh
            value=m.value(now,refresh)
            # Only rank exploration candidates. History never manufactures live monsters.
            if now-m.seen>2 and getattr(learn,'mode',None)=='自动学习' and learn.enabled('怪量'):
                samples=learn.rows.get('怪量/'+str(i),{}).get('x',[])
                if len(samples)>=6:
                    value+=min(.3,max(0,sum(samples[-6:])/120))
            return value
        rates={}
        learner=getattr(self,'learn',None)
        if getattr(learner,'mode',None)=='自动学习' and learner.enabled('平台收益'):
            from statistics import median
            for pid in self.mem:
                samples=learner.rows.get('平台收益/'+str(pid),{}).get('x',[])
                if len(samples)>=4:
                    rates[pid]=median(samples[-8:])
        average=sum(rates.values())/max(1,len(rates))
        self.reason="留守，其他平台收益不足"
        self.cost_trace={}
        here=self.mem.get(current)
        empty=here is not None and here.count==0 and 0<=now-here.seen<1.2
        threshold=getattr(self,'hold60',{}).get(str(current),2)
        if current in self.aux63 and here:
            if current not in self.confirmed_empty and (current in self.visible or now-here.seen<4 or now-self.arrived<5):
                self.reason='辅助台仍有目标或未确认清场'
                return current
            for i in sorted(self.main63):
                if self.mem[i].retry<=now and cost(i) is not None:
                    self.reason='辅助台连续空场，返回主平台' if current in self.confirmed_empty else '辅助台视野不全，连续无目标超时回主平台（未判清场）'
                    return i
        self.reject66={}
        spread=(current in self.main63 and here and here.count==2 and here.pack==1 and threshold==2
                and any(self.mem[k].pack>=4 and 0<=now-self.mem[k].seen<=1.2 for k in self.aux63))
        if here and not spread and here.count>=threshold and 0<=now-here.seen<=1.5:
            self.reason="本层仍有多只怪"
            return current
        if here and not empty and now-self.arrived<2:
            self.reason="刚到站，继续观察"
            return current
        live_pick=False
        pick=current if here else None
        best=(estimate(current,here) if now-here.seen<2 else 0.) if here else -float("inf")
        for i,m in self.mem.items():
            if i==current:continue
            if m.retry>now:
                self.reject66[i]='失败冷却'
                continue
            if here and here.count>=threshold and 0<=now-here.seen<=3 and (now-m.seen>2 or m.count<1):
                continue
            if current in self.main63 and i in self.aux63:
                if not detour65(here,m,now):
                    self.reject66[i]='缺少新鲜观测' if m.count<0 or now-m.seen>1.5 else '怪群分散或数量不足'
                    continue
            val=estimate(i,m)
            if here and (val==0 or (m.count<0 and now-m.seen<4)): continue
            if here and val<best and not empty and (live_pick or now-here.seen<=2): continue
            travel=cost(i)
            if travel is not None:
                travel=max(travel,self.travel63.get((current,i),0))
            self.cost_trace[i]=None if travel is None else round(travel,2)
            if travel is None:
                self.reject66[i]='不可达'
                continue
            if not math.isfinite(travel) or travel<0:continue
            # Keep a distance gradient for long trips and discount stale exploration.
            expense=.18*min(10,travel)+.08*max(0,travel-10)
            if m.count>=0 and now-m.seen>12 and travel>5:
                # Keep a reachable fallback when every primary station is distant.
                expense+=min(.65,.09*(travel-5)) if empty else min(2.,.2*(travel-5))
            if m.count>0 and 0<=now-m.seen<=2:
                val+=.4*max(0,m.pack-1)/max(1,m.count)
            if current in self.main63 and i in self.aux63:
                back=self.travel63.get((i,current))
                if back is None:
                    estimate_back=getattr(self,'back64',None)
                    back=estimate_back(i,current) if estimate_back else 1.5
                if not worthwhile64(here,m,now,travel,back,getattr(self,'left64',None)):
                    self.reject66[i]=('无返程' if back is None else '接花余量不足' if getattr(self,'left64',None) is not None and self.left64<travel+back+9 else '往返耗时或底层刷新')
                    self.reason="往返耗时或接花余量不足，暂留主平台"
                    continue
                travel+=back
                expense+=.16*back
            score=val-expense-m.penalty*max(0,min(1,(m.retry+40-now)/40))
            if here and not empty:
                score-=.5 if here.count==1 and now-m.seen>2 else 1.3
            elif empty and m.count>0 and now-m.seen<1:
                score=max(.1/(1+travel),score)
            if average>0 and i in rates and m.count>0 and now-m.seen<=2:
                score+=max(-.4,min(.4,(rates[i]/average-1)*.4))
            live=m.count>0 and 0<=now-m.seen<=2
            if live_pick and not live:continue
            if score>best or (live and not live_pick and (empty or not here or now-here.seen>2)):
                best,pick,live_pick=score,i,live
            elif i in self.aux63:self.reject66[i]='净收益较低'
        if pick is None:
            self.reason="暂时没有可达站点"
        elif pick!=current:
            self.reason=("本层已空，" if empty else "")+("转往已见怪群" if live_pick else "探查久未观察的平台")
            self.reason+=f" · 预计路程 {self.cost_trace[pick]:.1f}秒"
        elif empty:
            self.reason="已确认空场，等待可达目标"
        return pick

    def decide(self,b,st,now,reach):
        journal=getattr(b,'journal',None)
        self.learn=journal.learn if journal and journal.valid else None
        self.reject66={}
        trusted=(not st.on_ladder and getattr(st,"ok",True) and getattr(st,"scroll_trusted",True)
                 and not getattr(b.motion,"paused",False) and not getattr(b.motion,"manual_takeover",False)
                 and not getattr(b,"_patrol_hold",None))
        self.sweep.bind(st.pid if trusted else None)
        fresh=self.observe(b.motion,now,reach)
        b.smart_labels={i:('?' if m.count<0 or now-m.seen>2 else ('~' if now-m.seen>1 else '')+str(m.count)) for i,m in self.mem.items()}
        self.hold_for_frame=False
        here=self.mem.get(st.pid) if not st.on_ladder else None
        # A single new sighting invalidates an old empty verdict but does not train the count.
        pending=bool(here and fresh and st.pid in self.visible and here.seen!=self.last)
        danger=getattr(b,'_active_threat60',None)
        hit=max((t for (pid,_),t in danger.marks.items() if pid==st.pid and t<=now),default=None) if here and danger else None
        why=review66(fresh,pending,st.pid in self.visible,st.pid in self.confirmed_empty,hit,now)
        valid=bool(here and fresh and not pending and getattr(st,"ok",True)
                   and getattr(st,"scroll_trusted",True) and not getattr(b.motion,"paused",False)
                   and not getattr(b.motion,"manual_takeover",False) and not getattr(b,"_patrol_hold",None))
        suspended=(getattr(b.motion,"paused",False) or getattr(b.motion,"manual_takeover",False)
                   or getattr(b,"_patrol_hold",None) or st.on_ladder)
        idle=self.watch.tick(None if suspended else st.pid,now,valid,
                             getattr(b.motion,"_cast_clock",None),self.last)
        if idle and not why and self.watch.due(now):
            self.costs.clear()
            b.motion._idle_review66=now
            if hasattr(b,"log"):b.log(f"P{st.pid} 连续10秒未出招，重新核对人物和路线")
        if here and why:
            self.hold_for_frame=not (fresh and not pending and st.pid in self.visible)
            self.next_check=min(self.next_check,now+.22) if self.hold_for_frame else self.next_check
            self.cost_trace={}
            self.reason=why
            return self.record(b,st.pid,st.pid,now)
        start=('L',st.ladder.id) if st.on_ladder else ('P',st.pid)
        graph=b.motion.graph(b.md)
        blocked=frozenset(k for k,t in getattr(b.motion,'_full_nav_blocked',{}).items() if t>now)
        def cost(i):
            n,until=self.fail85.get((st.pid,i),(0,0))
            if n>=2 and now<until and len(self.mem)>2 and st.pid in self.mem:
                self.reject66[i]='同向行程重复失败'
                return None
            value=self.route_cost(graph,start,i,st.x,now,blocked)
            if value is not None:
                value=max(value,self.travel63.get((st.pid,i),0))
            if value is not None and now<until:
                value+=min(6.,(until-now)*.3)
            return value
        if st.pid in self.mem and not st.on_ladder:
            self.mem[st.pid].retry=0
        current=None if st.on_ladder else st.pid
        self.left64=b.flower_left() if getattr(b,"flower",None) else None
        self.back64=lambda i,j:self.route_cost(graph,('P',i),j,self.platforms[i].center_x,now,blocked)
        target=self.choose(current,now,cost)
        if getattr(self,'hybrid85',False) and current is not None:
            if self.at85!=current:
                self.at85,self.enter85=current,now
            if valid and not getattr(danger,"focus",None) and not (hit is not None and 0<=now-hit<3) and current not in self.aux63:
                target=loop_next(self,current,now,cost,target)
        threat=hit is not None and 0<=now-hit<3
        if (idle and not threat and current==target and current not in self.visible
                and current not in self.aux63 and current in self.mem):
            probe=self.watch.probe(self,current,now,cost)
            if probe is not None:
                target=probe
                self.reject66.pop(target,None)
                self.cost_trace[target]=round(cost(target),2)
                self.reason="持续空场，限次复查辅助台" if target in self.aux63 else "持续无目标，巡查可往返平台"
        return self.record(b,current,target,now)

    def record(self,b,current,target,now):
        src=f"P{current}" if current is not None else "绳梯"
        dst=f"P{target}" if target is not None else "待定"
        labels={i:("?" if m.count<0 else f"过期/{now-m.seen:.1f}s" if now-m.seen>2 else f"{m.count}只/{max(0,now-m.seen):.1f}s")
                for i,m in self.mem.items()}
        key=(current,target,self.reason)
        title=f"{src} → {dst}  {self.reason}"
        detail="  ".join(f"P{i} {v}" for i,v in labels.items())
        rejected=getattr(self,'reject66',{})
        if rejected:
            detail+='  '+' '.join(f'P{i}:{reason}' for i,reason in sorted(rejected.items())[:6])
        b.patrol_note=(now,title,detail)
        journal=getattr(b,"journal",None)
        if journal and (key!=getattr(self,"last_reason",None) or now-self.last_note>=5):
            self.last_reason,self.last_note=key,now
            journal.event("巡逻判断",说明=title,观测=detail,候选代价=self.cost_trace.copy())
        return target

    def route_cost(self,graph,start,target,x,now,blocked):
        # Changing the temporary safety ban must invalidate a previously viable route.
        key=(graph,start,target,round(x/32),blocked,getattr(graph,'cost_generation',0))
        old=self.costs.get(key)
        if old is not None and 0<=now-old[0]<2:
            self.costs.move_to_end(key)
            return old[1]
        from 战斗与巡逻.决策层 import route_bias
        from 地图与寻路.寻路层 import NavGraph
        if isinstance(graph,NavGraph):graph.route_learner=getattr(self,'learn',None)
        path=graph.path(start,target,x,blocked_edges=blocked,prefer_safe_transfers=True)
        def weight(e):
            ratio=self.learn.value("寻路/"+str(e),1) if getattr(self,"learn",None) else 1
            risk=graph.transfer_risk85(e) if isinstance(graph,NavGraph) else 0
            return (e.cost*max(.75,min(2,ratio))+.3+graph.risk.get(str(e),0)
                    +graph.extra_seconds(e)+risk+route_bias(getattr(self,"learn",None),e))
        value=None if path is None else sum(map(weight,path))
        walk=getattr(graph,'ph',{}).get('walk',0)
        if path and walk>0:
            # 每次落台后，从预计落点走到下一起跳点的时间也计入换层收益。
            entry=x
            for edge in path:
                if (getattr(edge,'frm',start)[0]=='P' and entry is not None
                        and getattr(edge,'x',None) is not None):
                    value+=abs(edge.x-entry)/walk
                entry=graph._land_x(edge) if isinstance(graph,NavGraph) and edge.to[0]=='P' else None
        self.costs[key]=(now,value)
        self.costs.move_to_end(key)
        if len(self.costs)>128:self.costs.popitem(last=False)
        return value

    def switch(self,b,st,now,reach):
        if now<self.next_check or not st.ok or st.on_ladder or not st.platform or st.pid!=self.goal:
            return False
        self.next_check=now+.6
        target=self.decide(b,st,now,reach)
        if self.hold_for_frame:
            return False
        return (target is not None and target!=st.pid) or st.pid in self.confirmed_empty

    def describe(self,i,now):
        m=self.mem[i]
        if m.count<0: return f'P{i} 未探查'
        return f'P{i} 上次看到{m.count}只，距今{max(0,now-m.seen):.1f}秒'


def retry_delay(main, penalty, departed):
    # Keep a backoff on missing evidence without escalating the edge penalty.
    return (3 if main else 8)+(min(6,2*penalty) if departed else 0)


def cycle(b,api):
    st=b.motion.read()
    if not st.ok or st.x is None or not getattr(st,'scroll_trusted',True) or (
            st.on_ladder and not st.ladder) or (not st.on_ladder and not st.platform):
        b._release_patrol_attack()
        time.sleep(.08)
        return
    from 战斗与巡逻.任务优先级 import essentials,flower_task
    if essentials(b,st,api.AMMO_ENABLED) or flower_task(b):return
    plan=getattr(b,'_smart_plan',None)
    now=time.monotonic()
    if plan is None or plan.md is not b.md or getattr(plan,'key',())!=tuple(api.FULL_PATROL_ROUTES.get(str(b.md.id),[])):
        ids=api.FULL_PATROL_ROUTES.get(str(b.md.id),[])
        if not ids:
            ids=[s['p'] for s in b.motion.graph(b.md).auto_patrol(start_pid=st.pid)]
        plan=b._smart_plan=Planner(b.md,ids,now)
        from 战斗与巡逻.巡逻控制 import thresholds
        plan.hold60=thresholds(getattr(api,'SMART_HOLD60',{})).get(str(b.md.id),{})
        plan.key=tuple(api.FULL_PATROL_ROUTES.get(str(b.md.id),[]))
        b.log('智能巡逻 · 允许平台 '+'、'.join(f'P{i}' for i in plan.mem))
    reach=max(40,max((int(s.get('rx') or 0) for s in api.SKILLS or []),default=0) or api.FIGHT_RANGE)
    plan.hybrid85=getattr(api,'HYBRID_LOOP85',False) is True
    pid=plan.decide(b,st,now,reach)
    decided_at=time.monotonic()
    if pid is None:
        b._release_patrol_attack()
        api.log_throttled('smart_none','智能巡逻 · 无可达目标，请检查平台选择',every=6)
        time.sleep(.25)
        return
    b.smart_destination=pid
    m=plan.mem[pid]
    if st.on_ladder or pid!=st.pid:
        if getattr(b,'flower',None) is not None:
            b._flower_keep_fighting=False
            if b._flower_before_transfer(st,plan.platforms[pid]):
                if not b._flower_keep_fighting: b.go_flower()
                return
        plan.watch.visits[pid]=now
        origin=plan.describe(st.pid,now) if st.pid in plan.mem else '接入路线'
        if getattr(b,'journal',None):
            b.journal.event("换台",target=pid,counts=dict(b.smart_labels),
                            行程=getattr(b,"transfer_number",0)+1)
        b.log(f'智能巡逻 · {origin} → {plan.describe(pid,now)}')
        b.motion.no_fight=True
        b.motion.full_patrol_clear_travel=lambda s,x: (b._full_patrol_clear_travel(s,x) if s.pid in plan.mem else False)
        from 战斗与巡逻.巡逻时间线 import Transfer
        ok=None
        trip=None
        try:
            trip=Transfer(b,st,pid,decided_at)
            b.motion._transfer_trace=trip
            def reconsider(state):
                # Only stop at a configured intermediate platform, never mid-jump.
                if (state.pid in plan.main63 and pid in plan.aux63 and not state.on_ladder
                        and getattr(state,'scroll_trusted',True) and time.monotonic()-decided_at>1.2
                        and plan.observe(b.motion,time.monotonic(),reach)):
                    local=plan.mem[state.pid]
                    if local.seen==plan.last and local.count>=3 and (m.seen!=plan.last or local.count>=m.count):
                        b.log('底层已刷新，终止上楼并重新评估')
                        plan.mem[pid].retry=time.monotonic()+3
                        return True
                if state.pid not in plan.mem or state.pid in (st.pid,pid) or state.on_ladder:
                    return False
                if not getattr(state,'scroll_trusted',True):
                    return False
                tick=time.monotonic()
                if not plan.observe(b.motion,tick,reach):
                    return False
                local=plan.mem[state.pid]
                if local.seen!=plan.last or local.count<3:
                    return False
                if pid not in plan.confirmed_empty and not (
                    m.seen==plan.last and local.count>=m.count+3):
                    return False
                b.log(f'途中改道 P{state.pid} 有 {local.count} 只，重新选站')
                return True
            b.motion._reconsider_trip=reconsider
            b.motion._patrolling60=True
            ok=b.motion.go_to_platform(b.md,pid)
            if ok is None:
                m.retry=max(m.retry,time.monotonic()+.6)
                plan.goal=None
                return
        finally:
            b.motion._patrolling60=False
            b.motion._reconsider_trip=None
            b.motion._trip_changed=False
            b.motion._transfer_trace=None
            b.motion.no_fight=False
            b.motion.full_patrol_clear_travel=None
            if trip is not None:
                trip.finish(ok)
        if not ok:
            delay=retry_delay(pid in plan.main63,m.penalty,trip.departed is not None)
            failed_at=time.monotonic()
            if trip.departed is not None and m.penalty>=1 and failed_at-m.seen>2:
                # A long failed trip should not immediately win on old observations.
                delay=max(delay,min(20.,round((failed_at-trip.departed)*.6,1)))
            if trip.departed is not None and st.pid is not None and failed_at-trip.departed>=4:
                retry_trip85(plan,st.pid,pid,failed_at,failed_at-trip.departed)
            m.retry=failed_at+delay
            if trip.departed is not None:
                m.penalty=min(3,m.penalty+1)
            b.log(f'智能巡逻 · P{pid} 未到达，{delay:g} 秒后再评估')
            return
        if trip.landed is None:
            plan.goal=None
            b._release_patrol_attack()
            return
        if st.pid is not None and trip.departed is not None and trip.departed<trip.landed:
            key=(st.pid,pid)
            elapsed=min(40.,time.monotonic()-decided_at)
            plan.fail85.pop(key,None)
            plan.travel63[key]=.5*(elapsed+plan.travel63.get(key,elapsed))
        m.penalty*=.5
        plan.arrived=time.monotonic()
    elif not plan.hold_for_frame and pid in plan.confirmed_empty:
        b._release_patrol_attack()
        heat=getattr(plan,"hot70",{}).get(pid)
        if (heat and pid in plan.main63 and len(api.SKILLS or [])==1
                and api.SKILLS[0].get("type")=="aoe" and now-plan.last<=.35):
            platform=plan.platforms[pid]
            seeds=[]
            for mob in getattr(b.md,"mobs",[]) or []:
                if "x" in mob and "y" in mob and getattr(b.md.find_platform(mob["x"],mob["y"]),"id",None)==pid:
                    seeds.append(mob["x"])
            point=heat.spot(now,st.x,(platform.x_min,platform.x_max),seeds,reach,api.SKILLS[0].get("face",True))
            if point is not None:
                def stop_wait(pos):
                    return (not pos.ok or pos.pid!=pid or pos.on_ladder or not getattr(pos,"scroll_trusted",True)
                            or b.flower_due() or not b.motion.route_station_empty(platform)
                            or bool(b.motion.scan_tracks(pos)))
                b.log(f"刷新选位 P{pid} → {point:.0f}，仅本局")
                b.motion.walk_to_x(point,tol=12,stay_on=pid,timeout=.5,patrol_should_yield=stop_wait)
                return
        time.sleep(.15)
        return
    plan.visited.add(pid)
    if len(plan.visited)==len(plan.mem):
        b.stats['rounds']+=1
        plan.visited.clear()
    plan.goal=pid
    b._platform_sweep=None
    b._smart_active=plan
    b._smart_reach=reach
    b._flower_interrupt=False
    b._ammo_interrupted=False
    try:
        p=plan.platforms[pid]
        if pid in plan.aux63:
            pos=b.motion.read()
            zone=platform63.inner(b.md,p,(p.x_min,p.x_max))
            if pos.ok and pos.pid==pid and not pos.on_ladder and pos.x is not None and not zone[0]<=pos.x<=zone[1]:
                b._release_patrol_attack()
                b.motion.walk_to_x(p.center_x,stay_on=pid,timeout=1.6,fixed_return=True,stop_in=zone,stop_raw=True)
                pos=b.motion.read()
                if not pos.ok or pos.pid!=pid or pos.on_ladder or pos.x is None:return
                if not zone[0]<=pos.x<=zone[1]:
                    b._release_patrol_attack()
                    time.sleep(.1)
                    return
        b.fight_station(pid,plan.platforms[pid].center_x,dwell=0,stay_max=12,station_seconds=12)
    finally:
        b._smart_active=None
    if b._flower_interrupt:
        b.go_flower()
