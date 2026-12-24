

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,threading
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.控制入口 as c

class Core(unittest.TestCase):
    def test_snapshot(self):
        m=NS(mob_result_captured_at=10.,observation_id85=1)
        st=NS(pid=1,x=30,y=2)
        rows=[[5,9,3]]
        a=c.observe(m,st,True,rows,10.1)
        rows[0][1]=42
        self.assertEqual(a.tracks,((5,9,3),))
        self.assertTrue(a.current(m,10.1))
        self.assertFalse(a.current(m,10.36))
        def race():
            m.observation_id85+=1
            yield (1,2,3)
        self.assertFalse(c.observe(m,st,True,race(),10.1).tracks)
        m.resume_capture_cutoff=10.1
        self.assertFalse(c.observe(m,st,True,rows,10.2).tracks)

    def test_decision(self):
        pick=lambda act,front=0,age=.8:c.decide_hold(act,('a','right'),{},front,2,age,.1,True,True).kind
        self.assertEqual(pick(('a','right',0)),'continue')
        self.assertEqual(pick(('a','left',0)),'cast')
        self.assertEqual(pick(None),'hold')
        self.assertEqual(pick(('b','left',0),0,.1),'cast')
        self.assertEqual(pick(('a','left',0),1,.1),'hold')

    def test_generation(self):
        o=NS(kb=Mock(down=set()),motion=NS(resumed_t=3),journal=Mock())
        stop=threading.Event()
        self.assertFalse(c.execute(o,'a',stop,generation=2))
        o.kb.tap.assert_not_called()
        def press(k):
            o.kb.down.add(k)
            o.motion.resumed_t=4
        o.kb.press.side_effect=press
        o.kb.release.side_effect=o.kb.down.discard
        self.assertFalse(c.execute(o,'a',stop,hold=True))
        self.assertFalse(o.kb.down)
        o.journal.cast.assert_not_called()

    def test_zero(self):
        self.assertEqual([c.cast_delay85(w) for w in (None,'',0,'0',.8)], [.7,.7,.1,.1,.8])
        self.assertEqual(c.cast_delay85(0,True),5)
        def turn(wait,fresh=True):
            return c.decide_hold(('a','left',0),('a','right'),dict(wait=wait),0,1,.17,.1,True,fresh).kind
        self.assertEqual(turn(0),'cast')
        self.assertEqual(turn(0,False),'hold')
        self.assertEqual(turn(.7),'hold')
        self.assertEqual(turn(None),'hold')

    def test_route(self):
        import 数据与分析.录像分析 as movie65,地图与寻路.寻路层 as nav,地图与寻路.地图数据 as map_data,json
        from pathlib import Path
        g=nav.NavGraph(map_data.MapData(Path('地图库/101030404.json')),dict(walk=166,v0=683,height=116,reach=113,air=.68,edge_margin=38,gravity=2000,fall_cap=670,rope_preferred=70))
        with patch('数据与分析.录像分析.cv.VideoCapture'),patch('数据与分析.录像分析.trajectory85',return_value=[]):
            with self.assertRaises(ValueError):movie65.recorded_plan85('',g)

    def test_arrival(self):
        import 地图与寻路.移动边界 as flow85
        st=NS(ok=True,on_ladder=True,ladder=NS(id=7),pid=2,platform=object())
        self.assertIsNone(flow85.arrival85(st,('L',7),False))
        self.assertEqual(flow85.arrival85(st,('L',7),True),('L',7))
        st.on_ladder=False
        self.assertEqual(flow85.arrival85(st,('P',2),None),('P',2))
        self.assertFalse(flow85.recordable85(st,('P',2),1,False,True))

    def test_benchmark(self):
        import 离线验证.运行评分 as score85,数据与分析.录像分析 as movie65
        d=dict(key=list(range(13)),conditions85={},done=True,seconds=600,xp85=dict(samples=100,confirmed=5000))
        self.assertIn('+25.0%',score85.benchmark85(d,dict(d,xp85=dict(samples=50,confirmed=4000))))
        self.assertIn('待验证',score85.benchmark85(dict(d,seconds=500),d))
        self.assertIn('待验证',score85.benchmark85(dict(d,xp85=dict(reset=True,confirmed=3,samples=100)),d))
        pts=[(t,'P1' if t<4 else 'P2',5) for t in range(9)]
        self.assertEqual(movie65.transfer_times85(pts,9),{('P1','P2'):[1]})
        self.assertFalse(movie65.transfer_times85(pts[:3]+pts[6:],9))
