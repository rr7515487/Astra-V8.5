
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from collections import Counter
import threading
import 配置与维护.运行会话 as astra_session,数据与分析.运行报告 as astra_report,战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,地图与寻路.平台分析 as platform63,视觉识别.神圣祈祷识别 as holy_symbol,地图与寻路.移动分析 as motion60,战斗与巡逻.智能巡逻 as smart_patrol

class Sky(unittest.TestCase):
    def setUp(self):
        md=self.md=bot.MapData('地图库/200010300.json')
        with patch.object(platform63,'FILE') as f:
            f.read_text.side_effect=FileNotFoundError()
            md.roles63=platform63.load(md)
        md.avoid50={i for i,(r,_) in md.roles63.items() if r=='禁入'}
        self.g=nav.NavGraph(md,bot.physics(md,preview=(133,123)))
        self.plan=smart_patrol.Planner(md,list(range(1,16)),0)

    def test_direct(self):
        self.assertEqual(set(self.plan.mem),{1,6,7})
        for dest,ladder in [(6,2),(7,3)]:
            route=self.g.path(('P',1),dest,300,prefer_safe_transfers=True)
            self.assertEqual(route[0].to,('L',ladder))
            self.assertEqual(self.g.path(('P',dest),1,300,prefer_safe_transfers=True)[0].kind,'down_jump')

    def test_no_rooftop_after_missed_ladder(self):
        blocked={str(e) for e in self.g.edges['P',1] if e.to==('L',3)}
        path=self.g.path(('P',1),7,984,blocked_edges=blocked,prefer_safe_transfers=True)
        self.assertFalse(any(e.to in [('P',12),('L',1)] for e in path or []))
        self.assertIsNone(self.g.path(('P',1),12,300))
        self.assertTrue(self.g.path(('P',12),1,300))

    def test_clear(self):
        p=self.plan
        p.mem[1].update(10,[200,240,280],120)
        p.mem[6].update(10,[-120],120)
        self.assertEqual(p.choose(6,10.2,lambda i:1),6)
        p.mem[6].update(10.3,[],120)
        p.confirmed_empty={6}
        self.assertEqual(p.choose(6,10.4,lambda i:1),1)
        p.visible={6}
        p.confirmed_empty.clear()
        self.assertEqual(p.choose(6,10.5,lambda i:1),6)

    def test_transit(self):
        b=NS(md=self.md)
        for i in [2,3,4,5]:
            self.assertEqual(bot.Bot._full_patrol_clear_travel(b,NS(pid=i),0),0)
        self.assertEqual(platform63.inner(self.md,self.g.plat[6],None),(-226,-44))

    def test_chain(self):
        for dest,step,x,side in [(7,5,888,'left'),(6,3,86,'left')]:
            path=self.g.path(('P',1),dest,300,prefer_safe_transfers=True)
            landing=NS(pid=step,ok=True,x=x,platform=self.g.plat[step],on_ladder=False)
            motion=NS(_next_edge=path[-1],per=NS(md=self.md),_patrolling60=True,
                      _route_interrupted=False,climb=Mock(return_value=landing),jump_across=Mock(),log=Mock())
            with patch.object(bot.STOP_EVENT,'is_set',return_value=False):
                bot.Motion.run_edge(motion,self.g,path[-2],None)
                motion.jump_across.assert_called_once_with(path[-1].x,side,dest,raw_edge=path[-1].x)
                motion.jump_across.reset_mock()
                landing.x_raw=960
                bot.Motion.run_edge(motion,self.g,path[-2],None)
                motion.jump_across.assert_not_called()

    def test_roi(self):
        z=holy_symbol.Zone(307,-48,300,200)
        x=z.safe_x(self.g.plat[1],950,32)
        self.assertLessEqual(x,510)
        self.assertTrue(z.inside(NS(ok=True,platform=self.g.plat[1],on_ladder=False,x=x+45,y=96)))
        for n in range(1,12):
            self.assertLessEqual(holy_symbol.retry_delay(0,2,96,n),24)

    def test_flower_recheck(self):
        self.assertFalse(holy_symbol.stable_refresh(10,10.5,3))
        self.assertFalse(holy_symbol.stable_refresh(10,11.1,2))
        self.assertTrue(holy_symbol.stable_refresh(10,11.1,4))
        self.assertEqual(holy_symbol.retry_delay(100,None,96,1),8)
        self.assertEqual(holy_symbol.retry_delay(100,None,96,2),16)
        self.assertEqual(holy_symbol.retry_delay(100,None,96,20),24)
        self.assertEqual(holy_symbol.wait_budget(100,None,120,5),8)

    def test_name(self):
        g=motion60.MapCheck()
        for i in range(1,6):
            self.assertIsNone(g.update(('a',200010300),'天空楼梯Ⅱ','天空楼梯',i,i))
        for i in range(6,9):
            warning=g.update(('a',200010300),'天空楼梯Ⅱ','天空楼梯Ⅰ',i,i)
        self.assertTrue(warning)

    def test_coverage(self):
        j=astra_session.Session.__new__(astra_session.Session)
        j.lock=threading.RLock()
        j.flowers=Counter()
        for t,v in [(1,True),(2,False),(2,True),(3,False),(10,False)]:
            j.flower_sample63(t,v,False)
        self.assertEqual(j.flowers,{'有花秒':1,'无花秒':1,'未知秒':7})
        self.assertIn('50.0%',str(astra_report.efficiency({'times':{},'flowers':j.flowers})))

