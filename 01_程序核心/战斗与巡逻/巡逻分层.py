"""根据当前地图的地形和刷怪点编排循环站点。"""
def layers_for(md, route=(), times=()):
    segments={s["id"]:p for p in md.platforms for s in p.segments}
    spawn=set()
    for mob in md.mobs or []:
        if mob.get("hidden"): continue
        p=segments.get(mob.get("footholdId"))
        if p is None and "x" in mob and "y" in mob:
            p=md.find_platform(mob["x"],mob["y"]-2,40,40)
        if p: spawn.add(p.id)
    platforms=[p for p in md.platforms if p.x_max-p.x_min>=50 or p.id in route]
    active=[p for p in platforms if p.id in spawn]
    groups=[]
    # 先按刷怪平台分层，避免附近的小踏板改变层高。
    for p in sorted(active,key=lambda p:p.y):
        if not groups or p.y-groups[-1][0].y>40:groups.append([])
        groups[-1].append(p)
    for p in sorted(platforms,key=lambda p:p.y):
        if p.id in spawn:continue
        nearest=min(groups,key=lambda g:abs(g[0].y-p.y),default=None)
        if nearest and abs(nearest[0].y-p.y)<=40:nearest.append(p)
        else:groups.append([p])
    rows=[]
    for i,g in enumerate(sorted(groups,key=lambda g:g[0].y),1):
        ids=[p.id for p in sorted(g,key=lambda p:p.x_min)]
        selected=[pid for pid in ids if pid in spawn]
        if selected and len(selected)<len(ids):
            rows.append((i,[pid for pid in ids if pid not in spawn],False))
        rows.append((i,selected or ids,bool(selected)))
    if route and len(route)==len(times) and all(times):
        ranked=[]
        for i,ids,on in rows:
            chosen=[pid for pid in route if pid in ids]
            if chosen:
                ranked.append((route.index(chosen[0]),i,chosen,sum(t for pid,t in zip(route,times) if pid in ids),on))
        ranked.sort()
        if [p for _,_,ids,_,_ in ranked for p in ids]==list(route) and len(set(route))==len(route):
            return [(i,ids,on,True,t) for _,i,ids,t,on in ranked]+[
                (i,rest,on,False,30) for i,ids,on in rows if (rest:=[pid for pid in ids if pid not in route])]
    return [(i,ids,on,on,30) for i,ids,on in sorted(rows,key=lambda r:not r[2])]


def compile_loop(groups,graph):
    route,times=[],[]
    for ids,value in groups:
        try:seconds=float(value)
        except (TypeError,ValueError):seconds=0
        if not max(1,len(ids)*.1)<=seconds<=3600:
            raise ValueError(f"请检查 P{ids[0]} 所在层的秒数（1 至 3600，每站至少 0.1 秒）")
        route.extend(ids)
        times.extend([seconds/len(ids)]*len(ids))
    if not route:raise ValueError("请至少勾选一层。")
    for a,b in zip(route,route[1:]+route[:1]):
        if a!=b and graph.path(("P",a),b,prefer_safe_transfers=True) is None:
            raise ValueError(f"P{a} → P{b} 找不到路径，请调整顺序或取消该层。")
    return route,times

def patrol_groups(md,route,times):
    """识别完整、连续且等分时间的刷怪层，保留每站的战斗份额。"""
    blocks=[]
    members={}
    for _,ids,on,_,_ in layers_for(md):
        if not on or not ids or any(p not in route for p in ids):
            continue
        indices=sorted(route.index(p) for p in ids)
        if indices[-1]-indices[0]+1!=len(ids) or len({times[i] for i in indices})!=1:
            continue
        selected=[p for p in md.platforms if p.id in ids]
        near={p.id for p in md.platforms if p.x_max-p.x_min<50 and p.id not in route
              and any(abs(p.y-q.y)<=32 and q.x_min<=p.center_x<=q.x_max for q in selected)}
        blocks.append(indices)
        for pid in ids:
            members[pid]=frozenset(ids)|near
    return blocks,members
