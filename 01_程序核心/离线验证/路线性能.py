"""Pure offline replay of movement assumptions, no game input or training."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from 配置与维护 import 目录布局 as _layout

import json
from pathlib import Path
from statistics import mean
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,地图与寻路.平台分析 as platform63,地图与寻路.地图导航规则 as atlas85
from 地图与寻路.路线收益 import Model,OPTIONS

def main():
    md=bot.MapData('地图库/101030404.json')
    md.roles63=platform63.load(md)
    md.atlas85=atlas85.read(md)
    graph=nav.NavGraph(md,bot.physics(md),bot.EXIT_ABOVE,layer_cost=float(bot.LAYER_COST),tele=bot.teleport_skill())
    rows=json.loads(_layout.locate(Path('config.json')).read_text(encoding='utf-8-sig'))['PLAT_SKILLS']
    m=Model(graph,rows)
    selected=m.plan('收益优先')
    route=selected['route']
    print('原路线',m.base,'候选',route,'速度',m.walk,'范围',m.rx,'群攻',m.aoe)
    print('一小时模拟，刷新秒、每击杀秒、原版、新版、变化率、原移动占比、新移动占比')
    deltas=[]
    for refresh in (7,10,15,30):
        for hit in (.5,.75,1.2):
            old=m.run(m.base,False,refresh,hit,3600)
            new=m.run(route,True,refresh,hit,3600)
            delta=new['rate']/old['rate']-1
            deltas.append(delta)
            print(refresh,hit,int(old['rate']),int(new['rate']),f"{delta:+.2%}",f"{old['move']:.2%}",f"{new['move']:.2%}")
    print('均值',f'{mean(deltas):+.2%}')
    for option in OPTIONS:
        plan=m.plan(option)
        print(option,plan['route'],m.run(plan['route'],True,seconds=3600)['rate'],plan['keep'])
    for route in (m.base,selected['route']):
        for guide in (False,True):print(route,guide,m.run(route,guide,seconds=3600))
if __name__=='__main__':main()
