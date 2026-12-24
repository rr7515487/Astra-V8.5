"""巡图执行。规划与画布共享站位、步行成本和转移边。"""
import math
import random
import time
from collections import deque
import 地图与寻路.路线预览 as rp

FOLLOW='智能跟随'
STRICT='严格按表'
AUTO='动态规划'
MODES=(FOLLOW,STRICT,AUTO)

def policy(name):
    return name if name in MODES else FOLLOW

def budget(base,auto,seconds):
    if base==0 or not auto or not math.isfinite(seconds):return base
    return max(base,math.ceil(seconds*1.25+8))

def grounded(st):
    return bool(st and st.ok and getattr(st,'scroll_trusted',True) and not st.on_ladder
                and st.platform is not None and st.x is not None and st.y is not None)

def sample(motion,st,now):
    md=motion.per.md
    if getattr(motion,'loot_map85',None) is not md:
        motion.loot_map85=md
        motion.loot_cells85={}
        motion.loot_prune85=now
        motion.loot_trace85=None
        motion.loot_view85=None
    if not st.ok or not getattr(st,'scroll_trusted',True) or st.x is None or st.y is None:return
    if grounded(st):
        cells=motion.loot_cells85
        if now-motion.loot_prune85>15:
            cells=motion.loot_cells85={k:v for k,v in cells.items() if now-v[0]<=600}
            motion.loot_prune85=now
        cells[st.platform.id,int(st.x)//16]=(now,st.x)
    trail=motion.loot_trace85
    if trail is not None and (not trail or now-trail[-1][0]>=.12):
        trail.append((now,st.x,st.y))
        motion.loot_view85=(motion.loot_plan85,tuple(trail),now)

def seen(motion,md,pid,x,now,fresh,radius):
    if getattr(motion,'loot_map85',None) is not md:return False
    cells=motion.loot_cells85
    return any(0<=now-t<=fresh and abs(xx-x)<=radius
               for j in range(math.floor((x-radius)/16),math.floor((x+radius)/16)+1)
               for t,xx in (cells.get((pid,j),(-1e9,0)),))

def target(p,row,margin):
    x=p.center_x if row.get('x') is None else row['x']
    pad=max(10,margin if p.x_max-p.x_min>margin*3 else 0)
    pad=min(pad,(p.x_max-p.x_min)/2)
    return min(max(x,p.x_min+pad),p.x_max-pad)

def estimate(g,rows,start,home,dwell,pet):
    pts=([start] if start else [])+rows+([home] if home else [])
    legs,costs=rp.trip(g,pts)
    wait=sum((r['dwell'] if r.get('dwell') is not None else sum(dwell)/2) for r in rows) if pet else 0
    return legs,sum(costs)+wait

def label(row):
    return f"#{row['idx']} P{row['p']} X{row['x']:g}"

def visit(b,api,row,p,deadline):
    m=b.motion
    pid=p.id
    if hasattr(m,'route_station_empty') and m.route_station_empty(p):
        b.log(f'巡图观察 P{pid} 连续空场，本轮照常到站')
    if not m.go_to_platform(b.md,pid):return '换层失败'
    st=m.read()
    if not grounded(st) or st.platform.id!=pid:return '落点未确认'
    pet=api.LOOT_MODE=='pet'
    x=row['x'] if pet else max((p.x_min+20,p.x_max-20),key=lambda v:abs(v-st.x))
    x=target(p,dict(x=x),api.WALK_SAFE_MARGIN)
    timeout=min(max(6 if pet else 10,abs(st.x-x)/max(1,api.physics(b.md)['walk'])+3),deadline-time.monotonic())
    if timeout<=0:return '超时'
    if pet:
        ok=m.walk_to_x(x,tol=24,stay_on=pid,timeout=timeout)
    else:
        ok=m.walk_to_x(x,pickup=True,stay_on=pid,timeout=timeout,
                       attack_key=api.KEY_SKILL2 if api.LOOT_FIGHT=='all' else None)
    st=m.read()
    if not grounded(st) or st.platform.id!=pid:return '离台或定位中断'
    if abs(st.x-x)>24:return '站位偏离' if ok else '步行失败'
    if pet:
        seconds=row['dwell'] if row['dwell'] is not None else random.uniform(*api.LOOT_DWELL)
        left=deadline-time.monotonic()
        if left<=0:return '超时'
        if seconds>0:
            t=time.monotonic()
            n=m.dwell_and_fight(min(left,seconds),pl=p)
            b.log(f'巡图 P{pid} 停留 {time.monotonic()-t:.1f} 秒 · 技能 {n or 0} 次')
            row['dwell']=max(0,seconds-(time.monotonic()-t))
            st=m.read()
            if not grounded(st) or st.platform.id!=pid or abs(st.x-x)>40:return '停留被打断'
            if left<seconds and time.monotonic()>=deadline:return '超时'
    b._loot_shot(pid)
    return None

def run(b,api):
    m=b.motion
    md=b.md
    strategy=policy(api.LOOT_POLICY85)
    start_time=time.monotonic()
    raw=api.normalize_route(api.LOOT_ROUTE)
    if not raw:
        b.last_loot85=dict(strategy=strategy,reason='空路线',done=[],missed=[],skipped=[],order=[],retries=[],elapsed=0,planned=0,limit=0)
        b.log('巡图站点为空')
        return
    st=m.read()
    sample(m,st,start_time)
    current=dict(p=st.platform.id,x=st.x) if grounded(st) else None
    home_id=b.base_pid()
    plats={p.id:p for p in md.platforms}
    home=dict(p=home_id,x=getattr(b,'home_x',api.HOME_X)) if home_id in plats and api.fixed_like() else None
    todo=[]
    missed=[]
    skipped=[]
    done=[]
    retries=[]
    pet=api.LOOT_MODE=='pet'
    for idx,r in enumerate(raw,1):
        p=plats.get(r['p'])
        if p is None:
            missed.append(f"#{idx} P{r['p']} 平台不存在")
            continue
        r.update(idx=idx,x=target(p,r,api.WALK_SAFE_MARGIN))
        if strategy!=STRICT and api.LOOT_SKIP_SEEN and pet and seen(m,md,p.id,r['x'],time.monotonic(),
                api.LOOT_VIEW_FRESH,min(48,max(0,api.PET_REACH))):
            skipped.append(label(r))
        else:todo.append(r)
    graph=None
    if todo and (m.use_graph(md) or getattr(api,'NAV_MODE','auto')=='auto'):
        try:graph=m.graph(md)
        except (KeyError,ValueError,TypeError,AttributeError) as exc:b.log('巡图按表回退 '+str(exc))
    if strategy==AUTO and graph and api.LOOT_ROUTE_OPT and 2<=len(todo)<=32:
        try:todo=rp.optimize(graph,todo,home,start=current)[0]
        except ValueError as exc:b.log('巡图沿用表序 · '+str(exc))
    plan=[]
    expected=0 if not todo else math.inf
    if graph and todo:
        try:plan,expected=estimate(graph,todo,current,home,api.LOOT_DWELL,pet)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:b.log('巡图预估不可用 '+str(exc))
    limit=budget(api.LOOT_MAX_SEC,api.LOOT_AUTO_TIME85,expected)
    deadline=start_time+limit if limit else math.inf
    estimate_text=f'{expected:.1f}秒' if math.isfinite(expected) else '未知'
    b.log(f"巡图 {strategy} · 预计 {estimate_text} · 限时 {str(limit)+'秒' if limit else '不限'} · "+' → '.join(map(label,todo)))
    m.loot_plan85=plan
    m.loot_trace85=deque(maxlen=1800)
    m.loot_view85=(plan,(),start_time)
    if current:sample(m,st,start_time)
    pos=0
    reason='完成'
    if strategy==STRICT and missed:reason='严格按表有无效平台'
    try:
        m.dynamic_loot85=strategy!=STRICT
        while reason=='完成' and pos<len(todo):
            row=todo[pos]
            for attempt in range(3):
                if time.monotonic()>=deadline:
                    reason='超时'
                    break
                if getattr(m.per,'md',md) is not md:
                    reason='地图变化'
                    break
                error=visit(b,api,row,plats[row['p']],deadline)
                if error is None:
                    done.append(row['idx'])
                    break
                if error=='超时':
                    reason=error
                    break
                if attempt<2:
                    retries.append(label(row)+' '+error)
                    b.log('巡图原站重试 '+retries[-1])
                else:
                    missed.append(label(row)+' '+error)
                    if strategy==STRICT:
                        pos+=1
                        reason='严格按表中止'
            if reason!='完成':break
            pos+=1
        if todo and home and reason not in ('地图变化','严格按表有无效平台') and m.per.md is md:
            st=m.read()
            if not grounded(st) or st.platform.id!=home_id:
                if not b._go_home():retries.append('回程交回主循环复核')
            st=m.read()
            if grounded(st) and st.platform.id==home_id:
                x=target(plats[home_id],home,api.WALK_SAFE_MARGIN)
                if abs(st.x-x)>24 and not m.walk_to_x(x,tol=24,stay_on=home_id,timeout=10,fixed_return=True):
                    retries.append('回程站位待复核')
    finally:
        elapsed=time.monotonic()-start_time
        if pos<len(todo) and reason=='完成':reason='中断'
        missed.extend(label(r)+' '+reason for r in todo[pos:])
        if missed and reason=='完成':reason='部分完成'
        m.dynamic_loot85=False
        m.loot_trace85=None
        b.last_loot85=dict(strategy=strategy,planned=expected if math.isfinite(expected) else None,
                           elapsed=elapsed,limit=limit,done=done,skipped=skipped,missed=missed,retries=retries,
                           order=[r['idx'] for r in todo],reason=reason)
        b.log(f'巡图总结 · {reason} · 计划 {estimate_text} · 实际 {elapsed:.1f}秒 · 到站 {len(done)}/{len(raw)} · '
              f'近期覆盖 {len(skipped)} · 漏站 {len(missed)} · 重试及回程异常 {len(retries)}')
        for key,items in [('近期覆盖',skipped),('漏站',missed),('重试及回程异常',retries)]:
            if items:b.log('巡图'+key+' · '+'，'.join(items))


def legacy_loot_skip(self, api, route):
    """不用特地跑的平台：最近 api.LOOT_VIEW_FRESH 秒内自己站过（宠物已经顺便捡过），
    或站过同一层、隔不到 api.PET_REACH px 的隔壁平台（宠物会跳过去捡，例如从 P5 捡 P4）。
    12/02：原本用『画面里看得到、地上没认到掉落物』判断，但金币、骨头、远处的装备模型常认不到，
    P6、P7 地上一堆东西也被当成没东西跳过 → 改成只看『最近有没有人（宠物）到过』。"""
    if not api.LOOT_SKIP_SEEN:
        return route, []
    ps = getattr(self.motion, "plat_stay", {}) or {}
    plats = {p.id: p for p in self.md.platforms}
    now = time.time()
    keep, skip = [], []
    for it in route:
        pid = it["p"]
        p = plats.get(pid)
        why = None
        t = ps.get(pid)
        if t is not None and now - t <= api.LOOT_VIEW_FRESH:
            why = f"{int(now - t)} 秒前站过"
        elif p is not None:
            for qid, tq in ps.items():
                q = plats.get(qid)
                if q is None or qid == pid or now - tq > api.LOOT_VIEW_FRESH or abs(q.y - p.y) > 10:
                    continue
                gap = max(p.x_min - q.x_max, q.x_min - p.x_max)
                if gap <= api.PET_REACH:
                    why = f"{int(now - tq)} 秒前站在隔壁 P{qid}，宠物捡得到"
                    break
        if why:
            skip.append((pid, why))
        else:
            keep.append(it)
    return keep, skip


def legacy_loot_order(self, api, route, ids):
    """12/01：照路线表的顺序跑，常常同一层来回经过好几次（P7→P4→P6→P4…）。
    改成每次出发都用寻路成本排出『从现在的位置出发、每台各去一次、最后回定点』最短的顺序。"""
    try:
        if not api.LOOT_ROUTE_OPT or len(route) < 3 or not self.motion.use_graph(self.md):
            return route
        import itertools
        g = self.motion.graph(self.md)
        st = self.motion.read()
        cur = st.platform.id if (st.ok and st.platform is not None) else None
        home = self.base_pid()
        items = [it for it in route if it["p"] in ids]
        memo = {}
        if len(items) > 8:
            return route

        def c(a, b):
            if a is None or a == b:
                return 0.0
            if (a, b) not in memo:
                v = g.path_cost(a, b)
                memo[(a, b)] = 1e6 if v is None else v
            return memo[(a, b)]
        best, best_o = None, None
        for o in itertools.permutations(items):
            L = c(cur, o[0]["p"]) + sum(c(o[i]["p"], o[i + 1]["p"]) for i in range(len(o) - 1)) \
                + (c(o[-1]["p"], home) if home is not None else 0.0)
            if best is None or L < best - 1e-6:
                best, best_o = L, list(o)
        if best_o and [i["p"] for i in best_o] != [i["p"] for i in items]:
            self.log("  🧭 巡图顺序：" + " → ".join(f"P{i['p']}" for i in best_o) + "（照寻路成本排最短）")
        return best_o or route
    except Exception as e:
        self.log(f"  （巡图排顺序失败，照原本顺序：{e}）")
        return route

