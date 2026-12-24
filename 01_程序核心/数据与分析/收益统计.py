"""Read-only comparison of local full-patrol samples and spawn geometry."""
from 配置与维护 import 目录布局 as _layout
from collections import Counter, defaultdict
import json
import math
from 战斗与巡逻.威胁判断 import map_risk
from pathlib import Path

from 地图与寻路.地图数据 import MapData
from 地图与寻路.地图名称 import display_map_name
from 地图与寻路.寻路层 import NavGraph


def number(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x < 0:
        raise ValueError('bad sample')
    return x


def summarize(files, key, live=None):
    # Do not pool other loadouts, control modes or physics with this character.
    result = {}
    seen = set()
    for file in ([None] if live else []) + list(files):
        try:
            d = live if file is None else json.loads(file.read_text('utf8'))
            k = d['key']
            if (not isinstance(k,list) or len(k)<13 or k[1] != key[1] or k[3:] != key[3:] or not k[1] or not k[0].isdigit()
                    or k[9:11] != ['platform','full'] or d['id'] in seen):
                continue
            times = d['times']
            seconds = sum(number(v) for name,v in times.items() if name not in ('暂停或中断','只看不按'))
            if seconds < 60 or times.get('只看不按') or not times.get('攻击'):
                continue
            stages = {int(pid):tuple(number(v[n]) for n in ('驻留','经验','攻击'))
                      for pid,v in d['platforms'].items() if str(pid).isdigit()}
            gain = sum(v[1] for v in stages.values())
            if not stages or sum(v[0] for v in stages.values()) > seconds+5:
                continue
            attempts=misses=0
            loss=0.
            estimated=False
            costs=Counter()
            for edge,info in d.get("edges",{}).items():
                n=number(info["try_count"])
                failures=n-number(info["success"])
                if failures<0:raise ValueError("bad edge")
                attempts+=n
                misses+=failures
                if not failures: continue
                if "failure_seconds" not in info:
                    estimated=True
                # Legacy runs only recorded counts. Mark this approximation explicitly.
                spent=number(info.get("failure_seconds",failures*2.5))
                loss+=spent
                costs[edge]+=spent
            row = result.setdefault(k[0],dict(sec=0,xp=0,travel=0,attack=0,parts={},incomplete=0,attempts=0,misses=0,loss=0.,estimated=False,costs=Counter()))
            seen.add(d['id'])
            row["attempts"]+=attempts
            row["misses"]+=misses
            row["loss"]+=min(seconds,loss)
            row["estimated"] |= estimated
            row["costs"].update(costs)
            row['sec'] += seconds
            row['xp'] += gain
            row['attack'] += times['攻击']
            row['travel'] += times.get('移动',0)+times.get('寻路',0)
            row['incomplete'] += int(not d.get('done'))
            for pid,v in stages.items():
                old = row['parts'].get(pid,(0,0,0))
                row['parts'][pid] = tuple(a+b for a,b in zip(old,v))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
    return result


def catalogue(root, current, path, stats, reach):
    files = {}
    for folder in ('地图库','地图数据'):
        for f in (_layout.locate(root/folder)).glob('*.json'):
            if f.stem.isdigit():
                files[f.stem] = f
    if path and path.is_file() and current.isdigit():
        files[current] = path
    maps = {}
    for mid,f in files.items():
        try:
            d = json.loads(f.read_text('utf8'))
            mobs = Counter(str(m['id']) for m in d.get('mobs',[]))
            if not mobs or d.get('isTown') or str(d.get('id',mid))!=mid:
                continue
            mm = d['miniMap']
            w,h = number(mm['width']),number(mm['height'])
            ladders = len(d.get('ladderRopes',[]))
            if not w*h or not d.get('footholds'):
                continue
            name = display_map_name(mid,d.get('name','')) or mid
            maps[mid] = dict(path=f,name=name,mobs=mobs,n=sum(mobs.values()),w=w,h=h,
                             ladders=ladders,stats=stats.get(mid))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            continue
    familiar = set(maps.get(current,{}).get('mobs',{}))
    for mid in stats:
        if mid in maps and stats[mid]['xp']:
            familiar.update(maps[mid]['mobs'])
    for mid,r in maps.items():
        r['overlap'] = sum(r['mobs'][m] for m in familiar)/r['n']
        s = r['stats']
        r['rate'] = s['xp']*3600/s['sec'] if s and s['xp'] else None
        risk=min(.2,s['loss']/s['sec']*.5+s['misses']/max(10,s['attempts'])*.15) if s else 0
        r['rope_risk']=map_risk(r['mobs'],r['ladders'])
        r['rank_rate']=(r['rate'] or 0)*(1-risk)*(1-r['rope_risk']*.25)
        r['reliable'] = bool(r['rate'] and s['sec']>=600)
        # Geometric proxy only, never displayed as XP.
        r['fit'] = ((1-r['rope_risk'])*r['overlap'] * min(40,r['n']) /
                    ((1+r['w']/(reach*5))*(1+r['h']/1200)*(1+r['ladders']/10)))
    return maps


def order(maps):
    return sorted(maps,key=lambda mid:(maps[mid]['reliable'],
        maps[mid]['rank_rate'] if maps[mid]['reliable'] else maps[mid]['fit'],
        maps[mid]['overlap']),reverse=True)


def recommend(md, graph, stats, reach, avoid):
    import 地图与寻路.平台分析 as platform63
    seg = {s['id']:p for p in md.platforms for s in p.segments}
    spots = defaultdict(list)
    for m in md.mobs:
        p = seg.get(m.get('footholdId')) or md.find_platform(m['x'],m['y']-2,40,40)
        if p and platform63.station(md,p.id) and p.id not in avoid and p.x_max-p.x_min>=50:
            spots[p.id].append(m['x'])
    rope_risk=map_risk(Counter(str(m.get("id")) for m in md.mobs),len(getattr(md,"ladders",())))
    parts = stats['parts'] if stats else {}
    avg = stats['xp']/stats['sec'] if stats else 0
    rows = {}
    for pid,xs in spots.items():
        sec,xp,attack = parts.get(pid,(0,0,0))
        xs.sort()
        left = cluster = 0
        for right,x in enumerate(xs):
            while left < right and x-xs[left]>reach:
                left += 1
            cluster = max(cluster,right-left+1)
        score = (cluster+.35*len(xs))/(1+(max(xs)-min(xs))/(6*reach))
        if avg and sec>=20:
            score *= (.35+min(3,(xp+avg*30)/(sec+30)/avg))*(.8+attack/sec)
        rows[pid] = (score,len(xs),cluster,sec,xp,attack)
    # Require an actual path in both directions. Exclude avoided transit platforms too.
    if not rows:
        return [],rows
    candidates = sorted(rows,key=lambda p:rows[p][0],reverse=True)[:12]
    route = [candidates[0]]
    if rope_risk:
        # For concentrated ranged spawns try a single floor before climbing.
        dense=max(candidates,key=lambda pid:rows[pid][1])
        if rows[dense][1]*2>=len(md.mobs) and not (stats and stats.get('sec',0)>=600):
            return [dense],rows
    while len(route)<3:
        choices = {}
        for pid in candidates:
            if pid in route:
                continue
            cost = 0
            for a,b in ((route[-1],pid),(pid,route[0])):
                path = graph.path(('P',a),b,graph.plat[a].center_x)
                if not path or any(e.to[0]=='P' and e.to[1] in avoid for e in path):
                    break
                costs=stats.get('costs',{}) if stats else {}
                cost += sum(rope_risk*25 for e in path if getattr(e,'kind','') in ('grab','jump_to_ladder','rope_transfer'))
                cost += sum(e.cost+.3+min(12,costs.get(str(e),0)*600/max(600,stats['sec']) if stats else 0) for e in path)
            else:
                choices[pid] = rows[pid][0]/(1+cost/6)
        if not choices:
            break
        route.append(max(choices,key=choices.get))
    return route,rows


def routes(row, reach, avoid, speed):
    import 战斗与巡逻.核心运行 as bot
    md = MapData(str(row['path']))
    import 地图与寻路.平台分析 as platform63
    md.avoid50 = set(avoid)
    md=platform63.preview(md)
    graph = NavGraph(md,bot.physics(md,preview=speed),bot.EXIT_ABOVE,layer_cost=float(bot.LAYER_COST))
    return recommend(md,graph,row['stats'],reach,md.avoid50)
