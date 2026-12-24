
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from 地图与寻路.地图数据 import MapData
from 战斗与巡逻.智能巡逻 import Planner
from 战斗与巡逻.巡逻控制 import thresholds
import 战斗与巡逻.核心运行 as bot


class Patrol60(unittest.TestCase):
    def setUp(self):
        self.md=MapData('地图数据/105090311.json')
        self.plan=Planner(self.md,[1,3,4],0)

    def test_observe_ice(self):
        m=bot.Motion.__new__(bot.Motion)
        p=self.plan.platforms[1]
        x=p.center_x
        hits=[NS(x=x-5+i,y=p.surface_y_at(x+i)-12,w=10,h=12) for i in (-20,20)]
        with patch.object(bot.time,'monotonic',return_value=10):
            for t in (9.55,9.78,10.):
                m._observe_route_frame(t,(768,1366),[],0,0,hits,True)
            self.assertTrue(self.plan.observe(m,10,125))
            self.assertEqual(self.plan.mem[1].count,2)
            self.assertEqual(self.plan.choose(1,10,lambda i:1),1)
            for t in [float('nan'),8,11]:
                m._observe_route_frame(t,(768,1366),[],0,0,hits,True)
                self.assertFalse(m._route_frames)

    def test_threshold(self):
        p=self.plan
        p.mem[1].update(30,[3,4],150)
        p.mem[3].update(30,list(range(12)),150)
        self.assertEqual(p.choose(1,30,lambda i:1),1)
        p.hold60={'1':3}
        self.assertEqual(p.choose(1,30,lambda i:1),3)
        self.assertEqual(p.choose(1,30,lambda i:None),1)

    def test_limits(self):
        self.assertEqual(thresholds({'22':{'1':0,'2':True,'3':9,'4':8,'5':1}}),{'22':{'4':8,'5':1}})
        self.assertEqual(thresholds(None),{})

    def test_rope_penalty(self):
        from 地图与寻路.寻路层 import NavGraph
        e=NS(kind='rope_transfer')
        g=NS(samples={str(e):[(False,1,1)]*2})
        self.assertEqual(NavGraph.extra_seconds(g,e),12)
        g.samples[str(e)].append((True,1,1))
        self.assertEqual(NavGraph.extra_seconds(g,e),0)

import 战斗与巡逻.巡逻控制 as p


class PatrolTests(unittest.TestCase):
    def test_gap(self):
        m=p.TargetMemory()
        for t in (1,1):
            m.bridge('x',t,[(3,10,0)],1,t,False)
        self.assertFalse(m.bridge('x',1.1,[],1,1.1,True))
        m.bridge('x',1.12,[(3,12,0)],1,1.12,False)
        self.assertTrue(m.bridge('x',1.6,[],1,1.64,True))
        self.assertFalse(m.bridge('x',1.8,[],1,1.8,True))
        self.assertFalse(m.bridge('y',1.6,[],1,1.64,True))

    def test_turn(self):
        rows=[(1,5,5,None),(1.1,5,10,None)]
        self.assertEqual(p.facing(rows,.9,5,'right',.2)[0],'right')
        for args in [(1,5,'right',.2),(.9,5,'left',.2),(.9,5,'right',1),(.9,6,'right',.1)]:
            self.assertIsNone(p.facing(rows,*args)[0])
        rows.append((1.2,5,11,'left'))
        self.assertIsNone(p.facing(rows,.9,5,'right',.1)[0])
        rows.append((1.3,5,15,'left'))
        self.assertEqual(p.facing(rows,.9,5,'right',.1)[0],'left')

    def test_end_review_and_pack(self):
        self.assertEqual(p.station_limit(8,None),11)
        self.assertEqual(p.station_limit(8,10),16)
        self.assertEqual(p.station_limit(8,55),41)
        m=p.TargetMemory()
        for t in (1,1.1):
            m.bridge((2,('x','left'),.5),t,[(4,10,0)],1,t,False)
        self.assertTrue(p.holds_gap(m,2,('x','left'),.5,1.4))
        self.assertFalse(p.holds_gap(m,2,('x','left'),.7,1.4))

    def test_drop_band(self):
        safe=lambda x:True
        a,b=p.drop_band(0,150,[75],[],safe)
        self.assertTrue(b<=50 or a>=100)
        history=[(20,True,1.1),(125,True,.7),(60,False,.1)]
        self.assertEqual(p.drop_band(0,150,[],history,safe),(115,135))
        self.assertEqual(p.drop_band(0,150,[125],history,safe),(10,30))
        self.assertEqual(p.drop_band(0,150,[],history,lambda x:x!=125),(10,30))
        self.assertEqual(p.drop_band(1,1,[1],[],safe),(1,1))

    def test_dashboard(self):
        t={'攻击':33,'移动':16,'寻路':31,'观察':20}
        t["暂停或中断"]=50
        s=p.efficiency(t,{'无目标停手':14},265000)
        for part in ('攻击 33%','赶路 47%','观察 20%','14 次','频繁丢目标','26.5万/h'):
            self.assertIn(part,s)
        self.assertIn('赶路偏多',p.efficiency(t,{},None))
        self.assertIn('收集',p.efficiency({}, {}, None))
