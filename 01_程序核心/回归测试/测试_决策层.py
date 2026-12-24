
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import 战斗与巡逻.巡逻决策 as d

class Decisions(unittest.TestCase):
    def setUp(self):
        self.st=NS(ok=True,pid=1,on_ladder=False,x=20,y=0,platform=NS(id=1))
    def test_priority(self):
        for key in ('paused','manual_takeover','lie_active','_lie_hit'):
            self.assertFalse(d.available(NS(**{key:True}),self.st,1,0))
        self.assertFalse(d.available(NS(resumed_t=2),self.st,1,1))
        self.st.on_ladder=True
        self.assertFalse(d.available(NS(),self.st,1,0))
    def test_fight(self):
        c=d.Contact()
        c.observe(10,2,True,False)
        self.assertTrue(c.extend(10,55,55,None,1,0))
        self.assertFalse(c.extend(10,58,55,None,1,0))
        self.assertTrue(c.extend(10,58,55,(1,9),1,0))
        self.assertFalse(c.extend(10,58,55,(2,9),1,0))
        self.assertFalse(c.extend(10,67,55,(1,9),1,0))
        self.assertFalse(c.extend(11,58,55,(1,9),1,0))
    def test_travel(self):
        m=NS(mob_result_captured_at=10,per=NS(md=NS(find_platform=lambda *a:self.st.platform)),
             scan_tracks=lambda st:[(1,20,0),(2,30,0)])
        trip=d.Travel()
        self.assertFalse(d.probe(m,self.st,trip,100,10))
        self.assertFalse(d.probe(m,self.st,trip,100,10.1))
        m.mob_result_captured_at=10.2
        self.assertTrue(d.probe(m,self.st,trip,100,10.2))
        self.assertFalse(trip.ready(11,11,True))
        self.assertFalse(trip.ready(14,14,True))
        self.assertTrue(trip.ready(14.2,14.2,True))
        self.assertFalse(trip.ready(18,18,True))
    def test_budget(self):
        self.assertGreater(d.budget(885,126,2.8),885/126)
        self.assertEqual(d.budget(25,126,2.8),2.8)
        self.assertEqual(d.budget(885,0,2.8),2.8)
    def test_sync(self):
        route=[1,13,24,12]
        self.assertEqual(d.reconcile(route,0,self.st,None,1)[0],'arrived')
        state,i,pending=d.reconcile(route,1,self.st,None,2)
        self.assertEqual(state,'wait')
        self.assertEqual(d.reconcile(route,1,self.st,pending,3)[0],'skip')
        self.assertEqual(d.reconcile(route,3,self.st,None,4)[:2],('sync',0))
        self.st.on_ladder=True
        self.assertEqual(d.reconcile(route,0,self.st,None,1)[0],'wait')
    def test_regions(self):
        m=NS()
        r=d.Regions()
        def sample(stamp,half,rows=()):
            m._route_frames=((stamp,0,0,(),0,0,()),)
            m.route_station_empty=lambda p,b:b[0]==half
            r.update(m,self.st.platform,(0,600),rows,stamp,None,None)
        sample(10,0)
        sample(10.4,300)
        self.assertTrue(r.complete(10.4))
        sample(10.5,300,[70])
        self.assertFalse(r.complete(10.5))
        sample(11.5,0)
        self.assertFalse(r.complete(11.5))
    def test_density(self):
        m=NS(_route_frames=((10,0,0,(),0,0,[(0,0)]*3),(10.2,0,0,(),0,0,[(0,0)]*3)),
             route_station_empty=lambda *a:False)
        r=d.Regions()
        r.update(m,self.st.platform,(0,500),[],10.2,2,NS(find_platform=lambda *a:NS(id=2)))
        self.assertTrue(r.better(11))
        self.assertFalse(r.better(13))
    def test_feedback(self):
        from 配置与维护.运行会话 import Feedback85
        f=Feedback85()
        f.accepted('x',1,0)
        self.assertIsNone(f.evidence('经验相关',2,.2))
        self.assertEqual(f.evidence('血量相关',1,.25),'x')
        self.assertIsNone(f.evidence('经验相关',1,.25))
        for s in (.5,.7):f.accepted('x',1,s)
        self.assertIsNone(f.evidence('经验相关',1,.9))



    def test_progress(self):
        a=d.Approach(2.8,125)
        self.assertAlmostEqual(a.tick(885,0),9.55)
        for t in (2,4,6,8):self.assertAlmostEqual(a.tick(885,t),9.55)
        self.assertGreater(a.tick(25,9.4),9.55)
        self.assertLessEqual(a.tick(2,10.1),11.55)
    def test_held(self):
        from 配置与维护.运行会话 import Session,Feedback85
        from threading import RLock
        j=NS(lock=RLock(),valid=True,pid=3,held85=(3,'x',1,1),feedback85=Feedback85(),event=Mock())
        Session.evidence85(j,'经验相关',3,3)
        self.assertEqual(j.progress85,(3,3,'经验相关'))
        Session.evidence85(j,'血量相关',3,3.1)
        Session.evidence85(j,'血量相关',1,4)
        self.assertEqual(j.event.call_count,1)

