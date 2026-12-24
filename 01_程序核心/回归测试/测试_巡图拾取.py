"""第3军营纯离线回归，模拟时钟，不创建键盘。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import 战斗与巡逻.核心运行 as bot
from 地图与寻路.寻路层 import NavGraph
import 战斗与巡逻.巡图拾取 as f
import 地图与寻路.路线预览 as rp

class Sim:
    def __init__(self):
        self.md=bot.MapData('地图数据/101030112.json')
        self.per=NS(md=self.md)
        self.motion=self
        self.g=NavGraph(self.md,bot.physics(self.md),bot.EXIT_ABOVE,layer_cost=bot.LAYER_COST,tele=None)
        self.t=100
        self.pid=1
        self.x=13
        self.fails={}
        self.logs=[]
        self.log=self.logs.append
        self.api=NS(LOOT_POLICY85=f.FOLLOW,LOOT_AUTO_TIME85=True,LOOT_MAX_SEC=60,
            LOOT_ROUTE=[7,6,4,2,3,5],LOOT_ROUTE_OPT=True,LOOT_DWELL=(3.25,3.25),
            LOOT_SKIP_SEEN=True,LOOT_VIEW_FRESH=90,PET_REACH=150,HOME_X=13,
            WALK_SAFE_MARGIN=32,LOOT_MODE='pet',LOOT_FIGHT='none',fixed_like=lambda:True,
            physics=bot.physics,normalize_route=bot.normalize_route)
    def graph(self,md):return self.g
    def use_graph(self,md):return True
    def base_pid(self):return 1
    def read(self):
        p=self.g.plat[self.pid]
        return NS(ok=True,on_ladder=False,x=self.x,y=p.surface_y_at(self.x),platform=p)
    def go_to_platform(self,md,pid):
        if self.fails.get(pid,0):
            self.fails[pid]-=1
            self.t+=2
            return False
        self.origin=dict(p=self.pid,x=self.x)
        self.pid=pid
        return True
    def walk_to_x(self,x,**kw):
        self.t+=rp.leg(self.g,self.origin,dict(p=self.pid,x=x),False)[1]
        self.x=x
        f.sample(self,self.read(),self.t)
        return True
    def _go_home(self):
        self.go_to_platform(self.md,1)
        return self.walk_to_x(13)
    def _loot_shot(self,pid):pass
    def dwell_and_fight(self,sec,pl):self.t+=sec
    def run(self):
        with patch.object(f,'time',NS(monotonic=lambda:self.t)):
            f.run(self,self.api)
        return self.last_loot85

class Tests(unittest.TestCase):
    def test_draw(self):
        import 地图与寻路.地图拓扑 as astra_topo
        s=self.s
        s.run()
        with patch.object(astra_topo,'time',NS(monotonic=lambda:s.t)):
            astra_topo.draw(s.md,(500,400),(1,0,0),False,None,[],[],s,False)
    def test_knock(self):
        s=self.s
        def knock(sec,pl):
            s.t+=sec/2
            s.pid=1
            s.dwell_and_fight=Sim.dwell_and_fight.__get__(s)
        s.dwell_and_fight=knock
        r=s.run()
        self.assertEqual(len(r['retries']),1)
        self.assertEqual(r['done'],list(range(1,7)))
    def test_invalid(self):
        self.s.api.LOOT_ROUTE=[7,99,5]
        self.s.api.LOOT_POLICY85=f.STRICT
        self.assertFalse(self.s.run()['done'])

    def setUp(self):self.s=Sim()
    def test_station(self):
        r=self.s.run()
        self.assertEqual(r['done'],list(range(1,7)))
        self.assertAlmostEqual(r['planned'],r['elapsed'])
        self.assertTrue(self.s.loot_view85[1])
    def test_retry(self):
        self.s.fails={6:2}
        r=self.s.run()
        self.assertEqual(len(r['retries']),2)
        self.assertEqual(r['done'],list(range(1,7)))
    def test_strict(self):
        self.s.api.LOOT_POLICY85=f.STRICT
        self.s.fails={6:5}
        r=self.s.run()
        self.assertEqual(r['done'],[1])
        self.assertEqual(len(r['missed']),5)
    def test_seen(self):
        self.s.api.LOOT_ROUTE=[dict(p=1,x=13),dict(p=1,x=300)]
        self.assertEqual(self.s.run()['done'],[2])
        self.s.api.LOOT_POLICY85=f.STRICT
        self.assertEqual(self.s.run()['done'],[1,2])
    def test_time(self):
        self.assertEqual(f.budget(0,True,95),0)
        self.assertEqual(f.budget(60,True,80),108)
        self.s.api.LOOT_MAX_SEC=1
        self.s.api.LOOT_AUTO_TIME85=False
        self.assertEqual(self.s.run()['reason'],'超时')
    def test_dynamic(self):
        self.s.api.LOOT_POLICY85=f.AUTO
        self.assertEqual(sorted(self.s.run()['done']),list(range(1,7)))
    def test_walk(self):
        self.s.api.LOOT_MODE='walk'
        self.assertEqual(len(self.s.run()['done']),6)
    def test_empty(self):
        self.s.api.LOOT_ROUTE=[]
        self.assertEqual(self.s.run()['reason'],'空路线')
    def test_interrupt(self):
        self.s.dwell_and_fight=unittest.mock.Mock(side_effect=bot.StopBot)
        with self.assertRaises(bot.StopBot):self.s.run()
        self.assertIsNone(self.s.loot_trace85)

if __name__=='__main__':
    bot.SPEED_PCT,bot.JUMP_PCT,bot.SPEED_BONUS=133,120,10
    bot.NAV_MODE='graph'
    s=Sim()
    original=bot.Bot._loot_order(s,bot.normalize_route(s.api.LOOT_ROUTE),set(s.g.plat))
    for mode in ('旧版',*f.MODES):
        s=Sim()
        s.api.LOOT_POLICY85=mode
        if mode=='旧版':
            s.api.LOOT_ROUTE=original
            s.api.LOOT_AUTO_TIME85=False
        r=s.run()
        print(mode,[bot.normalize_route(s.api.LOOT_ROUTE)[i-1]['p'] for i in r['done']],r['elapsed'],r['limit'])
    unittest.main()

