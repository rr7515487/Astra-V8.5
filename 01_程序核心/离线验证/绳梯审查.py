"""Offline graph / renderer audit. No bot initialization or keyboard access.

Run from a test copy: python -B 离线验证/绳梯审查.py [--baseline DIR] [--out FILE].
DIR may contain the pre-change 地图与寻路/寻路层.py for directed reachability comparisons.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import argparse
import ast
import importlib.util
import json
import math
from pathlib import Path
import sys

import 地图与寻路.地图数据 as map_data
import 地图与寻路.寻路层 as nav
import 地图与寻路.绳梯物理 as rp
import 地图与寻路.路线预览 as route_preview

def reference(directory):
    source=directory/'地图与寻路/寻路层.py'
    if not source.is_file():source=directory/'nav.py'
    spec=importlib.util.spec_from_file_location('reference_nav85',source)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=mod
    spec.loader.exec_module(mod)
    return mod

def reachable(graph):
    pairs=set()
    for a in graph.plat:
        seen=set()
        todo=[('P',a)]
        while todo:
            node=todo.pop()
            if node in seen:continue
            seen.add(node)
            todo.extend(e.to for e in graph.edges.get(node,()) if not e.extra.get('vertical_only'))
        pairs.update((a,b) for k,b in seen if k=='P' and b!=a)
    return pairs

def ascents(graph):
    return {(e.frm[1],e.to[1]):e for edges in graph.edges.values() for e in edges
            if e.kind=='jump_to_ladder' or e.kind=='grab' and e.dir=='up'}

def check(md,ph,base=None):
    g=nav.NavGraph(md,ph)
    now=reachable(g)
    src=base.NavGraph(md,ph) if base else g
    prev=reachable(src)
    old=ascents(src)
    new=ascents(g)
    count=0
    relays=[]
    for edges in g.edges.values():
        for e in edges:
            if not (math.isfinite(e.cost) and e.cost>=0):
                raise ValueError((md.id,e,'cost'))
            if e.extra.get('relay85'):
                a,b=g.lad[e.frm[1]],g.lad[e.to[1]]
                for dy in (-16,0,16):
                    if not (rp.intersects(a,e.y+dy) and rp.intersects(b,rp.crossing(ph,e.y+dy,abs(b.x-a.x)))):
                        raise ValueError((md.id,e,'relay'))
                relays.append([a.id,b.id])
    for (i,j),e in new.items():
        p,l=g.plat[i],g.lad[j]
        options=e.extra.get('launches85',())
        if e.kind=='jump_to_ladder' and not options:raise ValueError((md.id,e,'no window'))
        for launch in options:
            w=launch.window
            if not (p.x_min<=launch.x<=p.x_max and w.lo<=launch.distance<=w.hi):
                raise ValueError((md.id,e,'bounds'))
            for d in (w.lo,launch.distance,w.hi):
                x=l.x-d*w.side
                if not rp.intersects(l,rp.crossing(ph,p.surface_y_at(x),d)):
                    raise ValueError((md.id,e,'arc'))
            start=p.x_min if w.side==1 else p.x_max
            pos=start,p.surface_y_at(start)
            points=g.preview([e],*pos)
            kind,a,b=route_preview.geometry(g,[e],pos)[-1]
            if tuple(route_preview.pixels(kind,a,b,lambda x,y:(x,y)))!=points[-17:]:
                raise ValueError((md.id,e,'render mismatch'))
            count+=1
    if now:
        a,b=min(now)
        if not g.path(('P',a),b):raise ValueError((md.id,a,b,'path'))
    return dict(id=md.id,platforms=len(g.plat),ropes=len(g.lad),old=len(old),new=len(new),
                old_pairs=len(prev),new_pairs=len(now),lost=sorted(prev-now),added=sorted(now-prev),
                removed=sorted(old.keys()-new.keys()),checked=count,relays=relays)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--speed',type=int,default=133,choices=range(100,141),metavar='100..140')
    parser.add_argument('--jump',type=int,default=123,choices=range(100,124),metavar='100..123')
    parser.add_argument('--uniform',action='store_true',help='ignore special jump-quest caps for geometry comparison')
    args=parser.parse_args()
    base=reference(args.baseline) if args.baseline else None
    import 数据与分析.国服数据 as cn_data
    speed,v0,g,cap=cn_data.motion() or (125.,555.,2000.,670.)
    def physics(s,j):
        v=v0*j/100
        walk=speed*s/100
        return dict(walk=walk,v0=v,gravity=g,fall_cap=cap,height=v*v/(2*g),reach=walk*2*v/g,
                    air=2*v/g,edge_margin=max(30,walk*.23),rope_preferred=70)
    ph=physics(args.speed,args.jump)
    # Read only constants. No bot entry point, no live input or config writes.
    tree=ast.parse(Path('战斗与巡逻/核心运行.py').read_text(encoding='utf-8-sig'))
    defaults=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
                  and getattr(n.targets[0],'id',None)=='JQ_MAPS')
    cfg=_layout.locate(Path('config.json'))
    if cfg.is_file():
        defaults=json.loads(cfg.read_text(encoding='utf-8-sig')).get('JQ_MAPS',defaults)
    locked=set() if args.uniform else set(str(defaults or '').replace(' ','').split(','))
    rows=[]
    errors=[]
    for f in sorted(_layout.locate(Path('地图库')).glob('*.json')):
        try:
            md=map_data.MapData(f)
            jq=str(md.id) in locked
            data=check(md,physics(100,100) if jq else ph,base)
            rows.append(dict(data,locked=jq))
        except Exception as exc:errors.append([f.name,str(exc)[:250]])
    totals={k:sum(r[k] if isinstance(r[k],int) else len(r[k]) for r in rows)
            for k in ('platforms','ropes','old','new','checked','old_pairs','new_pairs','lost','added','removed','relays')}
    print(len(rows),totals,'errors',errors[:4])
    print('lost pairs',[(r['id'],len(r['lost'])) for r in rows if r['lost']][:20])
    if args.out:
        with args.out.open('x',encoding='utf8') as out:
            json.dump(dict(physics=ph,totals=totals,errors=errors,rows=rows),out,ensure_ascii=False,indent=1)
    if errors or not rows or len({r['id'] for r in rows})!=len(rows):return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
