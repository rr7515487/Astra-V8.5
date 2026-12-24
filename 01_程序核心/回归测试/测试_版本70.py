
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
import 战斗与巡逻.战斗逻辑 as combat64, 战斗与巡逻.战术决策 as tactics70, 地图与寻路.寻路层 as nav


class Changes(unittest.TestCase):
    def test_swap(self):
        m=N(_decision70=(1,(),None,1,((4,200),(2,float('nan')))),_confirmed_stamp=2)
        self.assertEqual(combat64.confirmed_frame(m),1)
        self.assertEqual(combat64.snapshot_shift(m,1,.12),{4:18})
        self.assertFalse(combat64.snapshot_shift(m,2,.12))
        self.assertFalse(combat64.snapshot_shift(m,1,.4))

    def test_move(self):
        g=(120,0,True,1,[60,125,135])
        self.assertEqual(tactics70.step(0,(-100,100),g,160),(24,3))
        self.assertIsNone(tactics70.step(0,(-100,28),g,160))
        self.assertIsNone(tactics70.step(0,(-100,100),g,80))
        self.assertIsNone(tactics70.step(0,(-100,100),(120,0,True,1,[10,130,135,136]),180))
        self.assertIsNone(tactics70.step(0,(-100,100),(120,0,True,1,[30,60,125]),180))

    def test_wait(self):
        r=tactics70.Respawn()
        def spot(t):return r.spot(t,0,(-210,210),[166],120,True)
        r.observe(1,[])
        r.observe(2,[170,164])
        self.assertIsNone(spot(3))
        r.observe(6,[])
        r.observe(7,[170,164])
        self.assertIsNotNone(spot(8))
        self.assertIsNone(spot(10))
        self.assertIsNone(spot(110))

    def test_landings(self):
        a,b,c=("P",1),("P",2),("P",3)
        g=nav.NavGraph.__new__(nav.NavGraph)
        g.md=N()
        g.risk,g.penalty,g.layer_cost={}, {}, 0
        g.ph={"walk":100}
        first=nav.Edge("jump_across",a,b,1,x=0,dir="left")
        second=nav.Edge("jump_across",a,b,1.1,x=0,dir="right")
        last=nav.Edge("jump_across",b,c,1,x=80,dir="right")
        g.edges={a:[first,second],b:[last]}
        self.assertEqual(g.path(a,3,0),[second,last])
        self.assertEqual(g.path(a,3,0,blocked_edges={str(second)}),[first,last])

    def test_cost_includes_second_walk(self):
        import 战斗与巡逻.智能巡逻 as smart_patrol
        from collections import OrderedDict
        g=nav.NavGraph.__new__(nav.NavGraph)
        a,b,c=("P",1),("P",2),("P",3)
        g.risk,g.ph={}, {"walk":100}
        g.extra_seconds=lambda e:0
        g.path=lambda *args,**kw:[nav.Edge("jump_across",a,b,1,x=10,dir="right"),
                                   nav.Edge("jump_across",b,c,1,x=100,dir="right")]
        p=smart_patrol.Planner.__new__(smart_patrol.Planner)
        p.costs=OrderedDict()
        self.assertAlmostEqual(p.route_cost(g,a,3,0,5,frozenset()),3.3)


class AttackEvidence(unittest.TestCase):
    def test_repeated_capture(self):
        v = N(aoe_last_target_at=0.)
        for t in (10.01, 10.2, 10.34):
            combat64.note_aoe_target(v, "platform", 10., True, t)
        for stamp, ok in ((9.99, True), (10.3, False), (11., True), (None, True)):
            combat64.note_aoe_target(v, "platform", stamp, ok, 10.34)
        self.assertEqual(v.aoe_last_target_at, 10.)
        combat64.note_aoe_target(v, "platform", 10.4, True, 10.45)
        self.assertEqual(v.aoe_last_target_at, 10.4)
        combat64.note_aoe_target(v, "full", None, False, 11.)
        self.assertEqual(v.aoe_last_target_at, 11.)
