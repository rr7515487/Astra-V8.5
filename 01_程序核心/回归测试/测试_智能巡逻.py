
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from 战斗与巡逻.智能巡逻 import Planner
from 地图与寻路.地图数据 import MapData
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav

class SmartTests(unittest.TestCase):
    def setUp(self):
        self.md=MapData("地图数据/102040001.json")
        self.p=Planner(self.md,[9,10,4],0)
    def pick(self,n,m):
        t=max(1,self.p.mem[10].seen+.01)
        self.p.mem[10].update(t,list(range(n)),200)
        self.p.mem[4].update(t,list(range(m)),200)
        return self.p.choose(10,t,lambda i:4)
    def test_decisions(self):
        for a,b,result in [(6,2,10),(2,8,10),(0,3,4),(5,5,10),(0,0,10)]:
            self.assertEqual(self.pick(a,b),result)
    def test_check_unseen(self):
        self.p.mem[9].update(31,[],200)
        self.p.mem[10].update(31,[1],200)
        self.assertEqual(self.p.choose(10,31,lambda i:4),4)
    def test_real_bottom(self):
        p=self.p
        p.mem[4].update(41.6,[1,2,3,4,5],260)
        p.mem[9].update(1.4,[4,5],260)
        self.assertEqual(p.choose(4,42,lambda i:1),4)
        self.assertEqual(p.choose(4,44,lambda i:1),4)
        p.mem[4].update(44,[],260)
        p.mem[9].update(44,[5,6],260)
        self.assertEqual(p.choose(4,44,lambda i:1),9)
    def test_repeated_jump_and_grab(self):
        g=nav.NavGraph(self.md,bot.physics())
        for kind in ("jump_up","grab","jump_to_ladder"):
            e=NS(kind=kind,cost=1,x=None)
            g.record(e,1,False,None)
            g.record(e,1,False,None)
            self.assertGreaterEqual(g.extra_seconds(e),12)
            g.record(e,1,True,None)
            self.assertLess(g.extra_seconds(e),12)
    def test_lock(self):
        self.p.arrived=.5
        self.assertEqual(self.pick(2,8),10)
        self.assertEqual(self.pick(0,3),4)
    def test_failed(self):
        self.p.mem[4].retry=9
        self.assertEqual(self.pick(2,8),10)
    def test_unreachable(self):
        self.pick(2,8)
        self.assertEqual(self.p.choose(10,1,lambda i:None),10)
    def test_frames(self):
        motion=NS()
        motion.route_station_empty=lambda p:bot.Motion.route_station_empty(motion,p)
        import time
        now=time.monotonic()
        self.p=Planner(self.md,[9,10,4],now-1)
        feet=tuple((x,497) for x in range(-1500,-1100,50))+((-1100,231),)
        motion._route_frames=tuple((now-i*.2,1366,768,(),-1965,0,feet) for i in (2,1,0))
        graph=nav.NavGraph(self.md,bot.physics())
        motion.graph=lambda md:graph
        b=NS(md=self.md,motion=motion)
        st=NS(pid=10,x=-1100,on_ladder=False)
        self.assertEqual(self.p.decide(b,st,now,260),4)
        self.assertEqual(self.p.mem[4].count,8)
        self.assertEqual(self.p.mem[9].count,-1)
        self.assertEqual(self.p.decide(b,st,now+1,260),10)

    def test_cycle(self):
        import 战斗与巡逻.智能巡逻 as smart_patrol,time
        from unittest.mock import Mock
        md=self.md
        g=nav.NavGraph(md,bot.physics())
        plat=g.plat[10]
        st=NS(pid=10,platform=plat,ok=True,x=-1100,on_ladder=False)
        now=time.monotonic()
        feet=tuple((x,497) for x in range(-1500,-1100,50))+((-1100,231),)
        frames=tuple((now-i*.2,1366,768,(),-1965,0,feet) for i in (2,1,0))
        motion=NS(read=lambda:st,graph=lambda md:g,_route_frames=frames,go_to_platform=Mock(return_value=True))
        b=NS(md=md,motion=motion,log=Mock(),potions=Mock(),flower_due=lambda:False,stats={'rounds':0},fight_station=Mock())
        api=NS(AMMO_ENABLED=False,FULL_PATROL_ROUTES={str(md.id):[10,4]},SKILLS=[dict(rx=260)],FIGHT_RANGE=120)
        b._release_patrol_attack=Mock()
        smart_patrol.cycle(b,api)
        b.fight_station.assert_not_called()
        b._release_patrol_attack.assert_called_once()
        motion.go_to_platform.reset_mock()
        def arrive(md,target):
            pos=NS(pid=target,platform=g.plat[target],ok=True,x=-1300,on_ladder=False)
            from unittest.mock import patch
            stamp=motion._transfer_trace.start+.1
            with patch("战斗与巡逻.巡逻时间线.time.monotonic",return_value=stamp):
                motion._transfer_trace.observe(pos,stamp)
            return True
        motion.go_to_platform.side_effect=arrive
        smart_patrol.cycle(b,api)
        motion.go_to_platform.assert_called_once_with(md,4)
        self.assertEqual(b.fight_station.call_args.args[0],4)
        self.assertFalse(motion.no_fight)
        self.assertIsNone(b._smart_active)
