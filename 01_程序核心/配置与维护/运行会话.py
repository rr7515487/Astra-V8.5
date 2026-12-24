"""V1.7 runtime journal, monotonic timing. No screen or input contents."""
from 配置与维护 import 目录布局 as _layout
from 配置与维护 import 配置存储 as storage
import json, time, uuid, os, threading, collections, statistics, math
from pathlib import Path
from 数据与分析.诊断时间线 import Evidence46E, evidence46e
from contextlib import contextmanager

def identity(api,mid):
    return [str(x) for x in (mid,getattr(api,'PROFILE_NAME',''),getattr(api,'PLAN',''),
        getattr(api,'JOB','') or ','.join(str(s.get('name','')) for s in (api.SKILLS or [])),getattr(api,'PLAYER_NAMETAG',''),
        '双机' if api.REMOTE_HOST else '本机',api.SPEED_PCT,api.JUMP_PCT,api.SPEED_BONUS,api.MODE,api.PATROL_STYLE,
        tuple(getattr(api,k,None) for k in ('BASE_WALK','JUMP_V0','GRAVITY','FALL_MAX')),
        tuple((s.get('cn_id'),s.get('cn_lv'),s.get('rx'),s.get('cd'),s.get('wait')) for s in (api.SKILLS or [])))]

def _json_bytes(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf8')


def atomic(path,data):
    payload=_json_bytes(data)
    storage.verified(path,payload)
    return payload


class Feedback85:
    """Evidence windows, not claimed hits. One held input is one window."""
    def __init__(self):
        self.pending=collections.deque()
        self.counts=collections.Counter()
        self.unconfirmed85=collections.Counter()

    def expire(self,now,reset=False):
        while self.pending and (reset or now-self.pending[0][0]>1.6 or len(self.pending)>32):
            started,_,_=self.pending.popleft()
            cause = '中断或收尾' if reset else '观察到期' if now-started>1.6 else '队列上限'
            self.unconfirmed85[cause]+=1
            self.counts['未确认']+=1

    def accepted(self,key,pid,stamp):
        self.pending.append((stamp,key,pid))
        self.counts['已受理']+=1
        self.expire(stamp)

    def evidence(self,kind,pid,stamp):
        # Never attribute one signal twice or choose between overlapping casts.
        self.expire(stamp)
        pool=[p for p in self.pending if pid is not None and p[2]==pid and 0<=stamp-p[0]<=1.6]
        if len(pool)!=1:
            if pool:self.counts['重叠信号']+=1
            return None
        self.pending.remove(pool[0])
        self.counts[kind]+=1
        return pool[0][1]

    def result(self):
        return dict(self.counts,待观察=len(self.pending))

def observation85(bot, mode, now, wall):
    if mode == 'platform':
        if getattr(bot, '_patrol_cast_ready_at', 0) > now:
            return '技能等待'
        phase = getattr(getattr(bot, '_phase85', None), 'current', ())
        reason = phase[1] if isinstance(phase, tuple) and len(phase)>1 else ''
        if reason in ('复核','等待刷新','回位','追击','巡查','攻击衔接'):
            return reason
        if reason == '攻击尝试':
            return '攻击衔接'
    elif getattr(bot, '_next_cast', 0) > wall:
        return '技能等待'
    if getattr(bot, '_flower_wait60', False):
        return '接花'
    return '待决策或未知'


def efficiency85(key, times, waits, xp, feedback):
    mode = key[9] if len(key)>9 else 'unknown'
    if mode == 'platform' and key[10:11] == ['full']:
        mode = 'full'
    active = sum(v for k,v in times.items() if k not in ('暂停或中断','只看不按'))
    attack = times.get('攻击',0)
    confirmed = xp.get('confirmed')
    linked = feedback.get('经验相关',0) + feedback.get('血量相关',0)
    closed = feedback.get('已受理',0) - feedback.get('待观察',0)
    def rate(n,d):
        return round(n/d,5) if d>0 and n is not None else None
    return dict(mode=mode, active_s=round(active,3), attack_share=rate(attack,active),
                observation_s={k:round(v,3) for k,v in waits.items()},
                confirmed_per_attack_s=rate(confirmed,attack),
                confirmed_per_active_h=rate(None if confirmed is None else confirmed*3600,active),
                linked=linked, closed=closed, linked_share=rate(linked,closed),
                balanced=closed == linked + feedback.get('未确认',0))


def health_x71(root, sid, stage, **fields):
    try:
        folder = Path(root).parent/'运行健康'
        folder.mkdir(parents=True,exist_ok=True)
        atomic(folder/(sid+'.json'),dict(version='V8.5',revision='X7.1',pid=os.getpid(),
            session=sid,stage=stage,updated=time.time(),root=str(root),**fields))
    except Exception as exc:
        return type(exc).__name__


def startup_x71(root):
    import hashlib,sys
    base=Path(__file__).resolve().parents[1]
    sources={}
    for name in ('__main__','战斗与巡逻.核心运行','配置与维护.运行会话','数据与分析.诊断时间线'):
        path=getattr(sys.modules.get(name),'__file__',None)
        if path:
            p=Path(path).resolve()
            sources[name]=dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
    return health_x71(root,'启动_'+str(os.getpid()),'startup',python=sys.executable,core=str(base),modules=sources)


def sample_x71(metric,motion,state,log):
    try:
        metric.sample(motion,state)
    except Exception as exc:
        if not isinstance(metric,Session):
            return
        now=time.monotonic()
        metric.errors_x71=getattr(metric,'errors_x71',0)+1
        metric.last_error_x71=type(exc).__name__
        if now-getattr(metric,'warn_x71',-60)>=15:
            metric.warn_x71=now
            try:log('运行采样异常，下一帧重试 '+type(exc).__name__)
            except Exception:pass
        try:metric.checkpoint_x71(now)
        except Exception:pass


class Session:
    def __init__(self,b,api):
        self.b=b; self.api=api
        self.root=_layout.locate(Path(api._app_dir())/'运行分析')
        self.sid=time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
        self.health_error_x71=health_x71(self.root,self.sid,'initializing')
        if self.health_error_x71:
            try:b.log('运行健康凭证未写入 '+self.health_error_x71)
            except Exception:pass
        self.key=identity(api,b.md.id)
        try:
            from 数据与分析.全局诊断 import Trace
            self.trace85=Trace(api,b.md.id)
        except Exception:self.trace85=None
        self.start=self.last=self.saved=time.monotonic()
        self.wall_start85=time.time()
        from 数据与分析.诊断时间线 import Timeline
        self.timeline46=Timeline()
        self.timeline46.stream46e=Evidence46E(self.sid,b.md.id)
        self.xp85={}
        self.waits85=collections.Counter()
        self.conditions85=dict(flower=bool(getattr(api,'FLOWER_ENABLED',False)),
            level=getattr(api,'FLOWER_LEVEL',None),platform=getattr(api,'PLAT_PLATFORM',None),
            buffs=[{k:x[k] for k in ('name','every','count','cn_id','level') if k in x}
                   for x in (getattr(api,'BUFFS',None) or []) if isinstance(x,dict)])
        self.time=collections.Counter()
        self.count=collections.Counter()
        self.platforms={}
        self.edges={}
        self.transfers={}
        self.events=collections.deque(maxlen=150)
        self.points85=collections.deque(maxlen=3600)
        self.pending=[]
        self._flush_lock=threading.Lock()
        self._written=0
        from 数据与分析.证据复盘 import Review
        self.review85=Review(self.sid)
        self._seq=0
        self.lock=threading.RLock()
        self.phase=None
        self.prev=None
        self.valid=False
        self.last_stamp=None
        self.lost_at=None;self.quality={'采样帧':0,'定位成功':0,'最长丢失秒':0}
        self.pid=None
        self.error=False
        self.exp=None
        from 界面组件.帧追踪 import Trace
        self.trace_r2=Trace()
        self.performance=collections.deque(maxlen=100)
        from 数据与分析.学习记录 import Learner
        self.learn=Learner(api._app_dir(),self.key,self.event)
        self.yields={}
        self.launches={}
        self.xp_observed_at=None
        self.feedback85=Feedback85()
        self.progress85=None
        self.held85=None
        self.attempts=collections.deque(maxlen=12)
        self.flowers=collections.Counter()
        self.air=self.previous=self.slide=self.last_latency=None
        self.walk=collections.deque(maxlen=20)
        self.event('开始',mode=self.learn.mode)
    def event(self,name,**details):
        with self.lock:
            self.count[name]+=1
            item=dict(t=round(time.monotonic()-self.start,2),event=name,p=self.pid,**details)
            self.events.append(item)
            self._seq+=1
            item["seq"]=self._seq
            if hasattr(self,'review85'):
                self.review85.event(item)
            # Reserve space for trip outcomes even when the disk is unavailable.
            limit=4352 if name in ("换层时间","结束","换台","接花到位","到达","未到达") else 4096
            if len(self.pending)<limit:
                self.pending.append(item)
            else:
                self.quality["事件未入队"]=self.quality.get("事件未入队",0)+1
                self.quality.setdefault("首次缺失序号",self._seq)
                self.quality["末次缺失序号"]=self._seq
    def experience85(self,confirmed,extra):
        with self.lock:
            prev=self.xp85
            self.xp85=dict(confirmed=int(confirmed),extra=int(extra),samples=prev.get('samples',0)+1,
                           reset=prev.get('reset',False) or confirmed<prev.get('confirmed',0))

    def gain(self,total,gaps):
        with self.lock:
            now=time.monotonic()
            if self.exp:
                old,g,p,t=self.exp
                if total>=old and p==self.pid and p in self.platforms and g==gaps and self.valid and now-t<5:
                    self.xp_observed_at=now
                    if total>old:
                        self.attempts.clear()
                        self.evidence85('经验相关',p,now)
                    self.platforms[p]['经验']+=int(total-old)
                    rec=self.platforms[p]
                    sec,xp=self.yields.get(p,(0,0))
                    if rec['驻留']-sec>=30 and self.learn.enabled('平台收益'):
                        self.pending_yield=(str(p),(rec['经验']-xp)*60/(rec['驻留']-sec))
                        self.yields[p]=(rec['驻留'],rec['经验'])
            self.exp=(total,gaps,self.pid,now)
    @contextmanager
    def doing(self,name):
        old=self.phase
        self.phase=name
        try:yield
        finally:self.phase=old
    def flower_sample63(self,stamp,seen,uncertain):
        if stamp is None:return
        with self.lock:
            prev=getattr(self,'_flower_frame63',None)
            if prev and stamp<=prev[0]:return
            self._flower_frame63=(stamp,None if uncertain else seen)
            if not prev:return
            dt=stamp-prev[0]
            key='未知秒' if dt>1.5 or prev[1] is None else ('有花秒' if prev[1] else '无花秒')
            self.flowers[key]+=dt

    def flower_trip(self,ok,duration,returned):
        with self.lock:
            self.flowers['出发']+=1
            self.flowers['确认']+=int(ok)
            self.flowers['总秒']+=duration
            if returned is not None:
                self.flowers['返程']+=1
                self.flowers['返回成功']+=int(bool(returned))
                if returned:self.flowers['往返秒']+=duration

    def transfer(self, route, result, wait, travel, total):
        with self.lock:
            row=self.transfers.setdefault(route,collections.Counter())
            row[result]+=1
            if total is not None:
                row['合计']+=total
                row['最长']=max(row['最长'],total)
                if travel is not None:
                    row['完整']+=1
                    row['等待']+=wait
                    row['在途']+=travel

    def sample(self,m,st):
        now=time.monotonic()
        dt=now-self.last
        self.last=now
        stamp=getattr(m.per,'frame_captured_at',None)
        good=(0<=dt<=2 and st.ok and getattr(st,'scroll_trusted',True) and not m.paused and not m._lie_hit
              and not getattr(m,'lie_active',False) and not getattr(m,'manual_takeover',False)
              and not m.kb.dry and stamp is not None and 0<=now-stamp<.35)
        keys=set(m.kb.down)
        attack_keys={s.get('key') for s in (self.api.SKILLS or []) if s.get('key')}
        if not attack_keys and getattr(self.api,'KEY_ATTACK',None):
            attack_keys.add(self.api.KEY_ATTACK)
        atk=keys.intersection(attack_keys)
        from 战斗与巡逻.控制入口 import resolve_state,PauseMonitor
        from 战斗与巡逻.控制入口 import interrupted85
        interrupted=dt>2 or interrupted85(m)
        state=resolve_state(interrupted,m.kb.dry,good,self.phase,atk,keys.intersection({'left','right','up','down'}))
        if not hasattr(self,'_monitor85'):self._monitor85=PauseMonitor()
        self._monitor85.sample(now,state,getattr(st,'pid',None),getattr(st,'x',None),stamp,self.event)
        with self.lock:
            if not hasattr(self,'pulse85'):
                from 数据与分析.运行观测 import Pulse
                self.pulse85=Pulse()
            self.pulse85.sample(now,state,keys,stamp,getattr(st,'pid',None),getattr(st,'x',None))
            self.pulse85.live.update({'最近选招ms':getattr(m,'_select_ms85','—'),
                                      '最近发键调用ms含按住':getattr(m,'_input_ms85','—')})
            if getattr(self,'performance',None) and len(self.performance[-1])==6:
                interval,n,grab,mob,person,late=self.performance[-1]
                self.pulse85.live.update({'区间识别FPS':round(n/max(.01,interval),1),
                    '采集/怪物/人物ms':f'{grab}/{mob}/{person}','区间超时帧':late})
            if getattr(self,'pending_yield',None):
                platform,rate=self.pending_yield
                self.pending_yield=None
                self.learn.add('平台收益/'+platform,rate)
            if good and (not self.points85 or now-self.start-self.points85[-1][0]>=.5):
                x,y=getattr(st,'x',None),getattr(st,'y',None)
                if all(isinstance(v,(int,float)) and math.isfinite(v) for v in (x,y)):
                    self.points85.append((round(now-self.start,2),round(x),round(y),False))
            self.time[state]+=dt
            if state == '观察' and dt>0:
                reason85 = observation85(self.b, getattr(self.api,'MODE','platform'), now, time.time())
                self.waits85[reason85] += dt
            if hasattr(self,'review85'):
                self.review85.windows.sample(dt,state,stamp,good)
            if getattr(self.api,"MODE","platform")=="platform" and 0<dt<=2 and state not in ("暂停或中断","只看不按"):
                from 战斗与巡逻.稳定性 import sample_role
                sample_role(self,m,now,state,dt)
            else:
                self.role_gap80=None
            if state=='定位异常':
                reason=('画面过期' if stamp is None or not 0<=now-stamp<.35 else
                        '未定位' if not st.ok else '滚屏未复核')
                self.quality[reason+'秒']=round(self.quality.get(reason+'秒',0)+dt,3)
            self.feedback85.expire(now,not good or self.pid!=st.pid or st.on_ladder)
            if not good or self.pid!=st.pid or st.on_ladder or dt>2:self.progress85=None
            if not good or dt>2 or self.pid!=st.pid:
                self.attempts.clear()
                self.xp_observed_at=None
            self.valid=good
            if not m.paused and not getattr(m,'manual_takeover',False) and not m._lie_hit and not getattr(m,'lie_active',False) and stamp is not None and 0<=now-stamp<.35:
                if stamp!=getattr(self,'quality_stamp',None):
                    self.quality_stamp=stamp
                    self.quality['采样帧']+=1
                    if st.ok and getattr(st,'scroll_trusted',True):
                        self.quality['定位成功']+=1;self.lost_at=None
                    else:
                        if self.lost_at is None:self.lost_at=now
                        self.quality['最长丢失秒']=max(self.quality['最长丢失秒'],round(now-self.lost_at,2))
            else:self.lost_at=None
            self.pid=st.pid if good and not st.on_ladder else None
            held=getattr(self,'held85',None)
            if held and (self.pid!=held[0] or held[1] not in atk or dt>2):
                self.held85=None
            if self.pid is not None and dt<=2:
                rec=self.platforms.setdefault(self.pid,{'驻留':0,'经验':0,'攻击':0})
                rec['驻留']+=dt
                if state=='攻击':rec['攻击']+=dt
            if state!=self.prev:
                self.event('状态',state=state,**({'cause85':reason} if state=='定位异常' else {}))
                self.prev=state
            if good and stamp!=self.last_stamp:
                self.last_stamp=stamp
                self.count['有效帧']+=1
                self.measure(st,keys,stamp)
            elif not good:self.previous=self.slide=self.air=None;self.walk.clear()
        self.checkpoint_x71(now)

    def checkpoint_x71(self,now):
        elapsed=now-self.saved
        if elapsed>15 or (elapsed>=1 and (len(self.pending)>=2048 or self.timeline46.stream46e.due_x71(now))):
            self.flush()
    def measure(self,st,keys,stamp):
        if st.pid is None:
            if not st.on_ladder and self.air is None:self.air=stamp
            self.previous=None
            self.slide=None
            return
        if self.air is not None:
            if .15<stamp-self.air<1.8:self.learn.add('滞空',stamp-self.air)
            self.air=None
        direction=int('right' in keys)-int('left' in keys)
        if self.previous:
            t,p,x,d=self.previous
            if p==st.pid and 0<stamp-t<.25:
                if direction and d==direction:
                    self.slide=None
                    self.walk.append((stamp,st.x))
                    if len(self.walk)>=5:
                        a,y=self.walk[0]
                        if stamp-a>.12:
                            speed=(st.x-y)*d/(stamp-a)
                            if 50<speed<300:
                                self.learn.add('移速',speed)
                                if hasattr(self,'pulse85'):self.pulse85.speed(speed)
                            self.walk.clear()
                else:
                    self.walk.clear()
                    if d and not direction:self.slide=(t,x,d)
                    if direction:self.slide=None
                    if self.slide and stamp-self.slide[0]>.18:
                        a,y,sign=self.slide
                        dist=(st.x-y)*sign
                        if 0<=dist<=40 and stamp-a<.55:
                            self.learn.add('滑行',dist,self.api.physics()['stop_early'])
                        self.slide=None
            else:
                self.slide=None
                self.walk.clear()
        self.previous=(stamp,st.pid,st.x,direction)
        if self.api.REMOTE_HOST:
            link=getattr(self.b.kb,'link',None)
            latency=getattr(link,'key_latency_ms',None)
            if latency is not None and latency!=self.last_latency:
                self.last_latency=latency
                self.learn.add('延迟',min(80,latency),40)
    def avoid_key(self):
        with self.lock:
            if not self.valid or self.pid is None or len(self.attempts)<4:return None
            if self.xp_observed_at is None or time.monotonic()-self.xp_observed_at>2:return None
            first,key,pid=self.attempts[-4]
            if (self.pid==pid and 3<=time.monotonic()-first<=9
                    and all(k==key and p==pid for _,k,p in list(self.attempts)[-4:])):
                if first!=getattr(self,'_last_issue40',None):
                    self._last_issue40=first
                    self.event("连续施放未见经验增加",skill=key)
                return key
        return None

    def evidence85(self,kind,pid,stamp):
        with self.lock:
            if not self.valid or self.pid!=pid:return
            key=self.feedback85.evidence(kind,pid,stamp)
            if hasattr(self,'timeline46'):
                from 数据与分析.诊断时间线 import emit
                emit(self,'hp','归因/唯一' if key is not None else '归因/无唯一窗口',stamp,pid=pid,kind=kind)
            if key is not None:
                self.progress85=(pid,stamp,kind)
                self.count['单次输入关联反馈']+=1
                self.event("攻击后反馈",skill=key,evidence85=kind)
            else:
                held=getattr(self,'held85',None)
                # Long holds can keep dealing damage after the single-input window expires.
                # Keep these correlations separate from input counts and never credit a hit.
                if (held and held[0]==pid and stamp-held[2]>1.6 and not self.feedback85.pending
                        and stamp-held[3]>=.5 and kind in ("血量相关","经验相关")):
                    self.held85=(*held[:3],stamp)
                    self.progress85=(pid,stamp,kind)
                    self.event("持续长按反馈",skill=held[1],evidence85=kind)

    def cast(self,key,hold=False):
        now=time.monotonic()
        with self.lock:
            self.held85=(self.pid,key,now,now) if hold and self.valid and self.pid is not None else None
            self.feedback85.accepted(key,self.pid,now)
            evidence46e(self,'input',pid=self.pid,at=now,skill=key,hold=hold,valid=self.valid and self.pid is not None)
            if not self.valid or self.pid is None:
                self.feedback85.expire(now,True)
                return
            self.attempts.append((now,key,self.pid))
        last=getattr(self,'last_cast',None)
        if last and last[0]==key and last[1]==self.pid and 0<now-last[2]<8:
            self.learn.add("技能/"+key,now-last[2])
        self.last_cast=key,self.pid,now
        self.event("长按" if hold else "点按",skill=key)
    def brake(self,base):
        nominal=self.api.physics()['stop_early']
        stop=self.learn.value('滑行',nominal)
        rtt=self.learn.value('延迟',40) if self.api.REMOTE_HOST else 40
        return max(0,base+max(-5,min(5,stop-nominal+(rtt-40)*.001*self.api.physics()['walk'])))
    def edge(self,e,ok,elapsed,takeoff,after,*,reason=None):
        if not ok and reason:
            from 数据与分析.运行分析 import category
            self.event('诊断/'+category(reason),detail=reason)
        if not self.valid or not math.isfinite(elapsed) or not 0<elapsed<=30:return
        if reason in ('操作中断','定位未确认','画面过期'):return
        measured_jump=ok and reason in (None,'到达') and e.kind in ('jump_across','jump_up') and takeoff
        key=str(e)
        if (takeoff and getattr(after,'ok',False) and getattr(after,'scroll_trusted',True)
                and reason!='受伤，可能被击退' and getattr(after,'pid',None) is not None):
            self.learn.add('路线失败/'+key,int(not ok))
        reason=None if ok else reason or '落点偏离'
        self.event('到达' if ok else '未到达',edge=key,seconds=round(elapsed,2),reason=reason)
        with self.lock:
            if not ok and takeoff and len(takeoff)>=2 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in takeoff[:2]):
                self.points85.append((round(time.monotonic()-self.start,2),round(takeoff[0]),round(takeoff[1]),True))
            if takeoff and e.kind in ('jump_across','jump_up','grab','jump_to_ladder'):
                label=f"{key} 起跳≈{round(takeoff[0]/10)*10}px"
                if len(self.launches)<512 or label in self.launches:
                    sample=self.launches.setdefault(label,[0,0])
                    sample[0]+=int(ok)
                    sample[1]+=1
            if len(self.edges)<512 or key in self.edges:
                row=self.edges.setdefault(key,dict(try_count=0,success=0,success_seconds=0.,failure_seconds=0.,reasons={}))
                row['try_count']+=1
                if ok:
                    row['success']+=1
                    row['success_seconds']+=elapsed
                else:
                    row['failure_seconds']=row.get('failure_seconds',0.)+elapsed
                    row['reasons'][reason]=row['reasons'].get(reason,0)+1
        if ok:
            self.learn.add('寻路/'+key,min(6,elapsed/max(.1,e.cost)),1)
            if takeoff and e.x is not None:
                self.learn.add('起跳/'+key,takeoff[0]-e.x)
            x=getattr(after,'x',None)
            if measured_jump and x is not None and 0<=abs(x-takeoff[0])<=1000:
                if e.kind=='jump_across':
                    self.learn.add('跳距/起跳/跨台/'+key,abs(x-takeoff[0]))
                self.learn.add('跳距/'+e.kind,abs(x-takeoff[0]))
        if e.kind=='jump_up' and not ok and after.pid!=e.frm[1]:
            self.event('落台偏差',actual=after.pid)
    def data(self,done=False):
        with self.lock:
            self.feedback85.expire(time.monotonic(),done)
            feedback=self.feedback85.result()
            data=dict(timeline46=self.timeline46.snapshot() if hasattr(self,'timeline46') else {},
                unconfirmed85=dict(self.feedback85.unconfirmed85),efficiency85=efficiency85(self.key,self.time,self.waits85,self.xp85,feedback),
                diagnostics85=self.trace85.snapshot() if getattr(self,'trace85',None) else {},review85=self.review85.freeze85(done) if hasattr(self,'review85') else {},
                wall_start85=self.wall_start85,xp85=dict(self.xp85),conditions85=self.conditions85,
                pulse85=self.pulse85.result() if hasattr(self,"pulse85") else {},points85=list(self.points85),feedback85=feedback,id=self.sid,key=self.key,done=done,seconds=round(time.monotonic()-self.start,2),
                times={k:round(v,2) for k,v in self.time.items()},counts=dict(self.count),
                flowers=dict(self.flowers),learning=self.learn.mode,launches={k:list(v) for k,v in self.launches.items()},
                transfers={k:dict(v) for k,v in self.transfers.items()},
                platforms={k:dict(v) for k,v in self.platforms.items()},events=list(self.events),
                performance=list(self.performance),quality=dict(self.quality),trace_r2=self.trace_r2.snapshot(),
                edges={k:dict(v,reasons=dict(v['reasons'])) for k,v in self.edges.items()})
        if data['review85']:
            data['review85']['timeline']=[row.copy() for row in data['review85']['timeline']]
        return data

    def _append_batch(self):
        with self.lock:
            rows = self.pending[:]
        if not rows:
            if self._written:
                path = self.root/(self.sid+".jsonl")
                if path.is_symlink() or path.stat().st_size != self._written:
                    raise IOError("已写入批次长度变化")
            return 'unchanged'
        seq = [row['seq'] for row in rows]
        if any(type(n) is not int or n <= 0 for n in seq) or any(a>=b for a,b in zip(seq,seq[1:])):
            raise ValueError("事件序号无效")
        lines = [(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n").encode() for row in rows]
        path = self.root/(self.sid+".jsonl")
        checkpoint = getattr(self, '_last_batch85', (self.sid,0,0))
        if checkpoint[0] != self.sid or path.is_symlink():
            raise IOError("会话已变化")
        start = self._written
        skip = 0
        with path.open("r+b" if start or path.exists() else "x+b") as stream:
            size = stream.seek(0,os.SEEK_END)
            if size < start:
                raise IOError("事件文件截短")
            # 只有旧批次重入时扫描已确认区间。相同序号但内容不同须保留现场。
            if seq[0] <= checkpoint[2]:
                stream.seek(0)
                wanted = {n:line for n,line in zip(seq,lines) if n <= checkpoint[2]}
                skip = len(wanted)
                while stream.tell() < start:
                    line = stream.readline()
                    n = json.loads(line)['seq']
                    if n in wanted and wanted.pop(n) != line:
                        raise IOError("事件内容冲突")
                if wanted or stream.tell() != start:
                    raise IOError("批次边界冲突")
            payload = b"".join(lines[skip:])
            if size > start + len(payload):
                raise IOError("事件文件长度变化")
            stream.seek(start)
            if stream.read() != payload[:size-start]:
                raise IOError("事件文件内容变化")
            tail = payload[size-start:]
            if tail and stream.write(tail) != len(tail):
                raise IOError("事件批次未完整写入")
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(start)
            if stream.read() != payload:
                raise IOError("事件批次校验失败")
        with self.lock:
            if self.pending[:len(rows)] != rows:
                raise IOError("等待队列已变化")
            if payload:
                self._written = start + len(payload)
                self._last_batch85 = (self.sid, seq[skip], seq[-1])
            del self.pending[:len(rows)]
        return 'saved' if payload else 'unchanged'

    def flush(self,done=False):
        with self._flush_lock:
            if done:
                self._final_save85 = None
            self._flush(done)

    def _flush(self,done):
        self.saved = time.monotonic()
        steps = self._storage85 = dict.fromkeys(('batch','learning','summary','text','cleanup'),'skipped')
        failures = []
        reasons = {}

        def attempt(name, callback):
            try:
                result = callback()
                if result is False:
                    raise OSError('保存未确认')
                steps[name] = 'unchanged' if result == 'unchanged' else 'saved'
            except Exception as exc:
                steps[name] = type(exc).__name__
                failures.append(name)
                reasons[name]=str(exc)[:160] if name=='x7' else type(exc).__name__

        def batch():
            self.root.mkdir(parents=True,exist_ok=True)
            return self._append_batch()

        attempt('batch', batch)
        stream=getattr(getattr(self,'timeline46',None),'stream46e',None)
        if stream is not None:
            attempt('x7',lambda:stream.persist_x7(self.root,done))
        attempt('learning', lambda: self.learn.save())
        try:
            data = self.data(done)
        except Exception as exc:
            steps['summary'] = type(exc).__name__
            failures.append('summary')
        else:
            def summary():
                path = self.root/(self.sid+'.json')
                evidence=data.get('timeline46',{}).get('evidence46e')
                if evidence and steps.get('x7') in ('saved','unchanged') and evidence['archive']['pending']<=64:
                    evidence['rows']=evidence['rows'][-64:]
                payload=atomic(path,data)
                if not isinstance(payload,bytes) or path.read_bytes() != payload:
                    raise OSError('摘要未通过校验')

            def text_report():
                from 数据与分析.运行报告 import report
                content = report(data).replace('\n',os.linesep).encode()
                if not content.strip():
                    raise ValueError('空报告')
                storage.verified(self.root/(self.sid+'.txt'),content)

            attempt('summary', summary)
            if done:
                attempt('text', text_report)
                if not failures:
                    def cleanup():
                        from 数据与分析.运行报告 import trim
                        trim(self.root)
                    attempt('cleanup', cleanup)
        if done:
            self._final_save85 = not failures
        # Persist first checkpoint, fault transitions, periodic heartbeat and final state.
        signal=(tuple(failures),bool(getattr(self,'errors_x71',0)))
        if isinstance(stream,Evidence46E) and (done or signal!=getattr(self,'health_signal_x71',None)
                or self.saved-getattr(self,'health_at_x71',0)>=15):
            self.health_at_x71=self.saved
            self.health_signal_x71=signal
            with stream.lock:
                status=dict(saved=stream.saved_x7,last=stream.last_x7,pending=len(stream.pending_x7),
                            counts=dict(stream.count),produced=stream.seq)
            self.health_error_x71=health_x71(self.root,self.sid,'exit' if done else 'checkpoint',
                storage=steps,errors=reasons,sample_errors=getattr(self,'errors_x71',0),
                last_error=getattr(self,'last_error_x71',None),**status)
            if self.health_error_x71:
                try:self.b.log('运行健康凭证未写入 '+self.health_error_x71)
                except Exception:pass
        if failures:
            notify = not self.error
            self.error = True
            if notify:
                reason = '、'.join(f'{k}({steps[k]})' for k in failures)
                try:
                    self.b.log(f'运行记录保存失败 {reason}')
                except Exception:
                    pass
