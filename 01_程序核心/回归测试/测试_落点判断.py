
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import 战斗与巡逻.巡逻决策 as d
import 回归测试.测试_全图路线驻留 as base

class Landing(unittest.TestCase):
    def test_two_capture_gaps_then_land(self):
        base.TimerTests.setUp(self)
        import 战斗与巡逻.核心运行 as bot
        self.ns.update(STOP_EVENT=bot.STOP_EVENT,FULL_PATROL_DWELLS={},FULL_PATROL_ROUTES={})
        r=self.run
        r._full_patrol_route=[1,2]
        r._full_patrol_times=[None,None]
        r._full_patrol_index=0
        r.fight_station=Mock(return_value=1)
        r.motion._capture_epoch85=0
        def gap(*args):
            r.motion._capture_epoch85+=1
            return False
        r.motion.go_to_platform.side_effect=gap
        air=NS(ok=True,pid=None,x=1135,platform=None,on_ladder=False)
        landed=NS(ok=True,pid=1,x=1127,platform=self.md.platforms[0],on_ladder=False)
        r.motion.read=Mock(side_effect=[self.st,self.st,self.st,air,landed])
        for i in range(2):
            self.ns['full_patrol_cycle'](r)
            self.assertEqual(r._full_patrol_index,0)
            self.assertIsNone(r._retry_station85)
        self.ns['full_patrol_cycle'](r)
        self.assertEqual(r.fight_station.call_args.args[0],1)
        self.assertEqual(r.motion.go_to_platform.call_count,2)
    def test_landing_before_skip(self):
        st=NS(ok=True,platform=None,pid=None,x=1127,on_ladder=False)
        self.assertEqual(d.reconcile([1,13,24,12],0,st,(0,1),5)[0],'wait')
        st.pid=1
        st.platform=NS(id=1)
        self.assertEqual(d.reconcile([1,13,24,12],0,st,(0,1),6,True)[0],'arrived')
        st.pid=12
        self.assertEqual(d.reconcile([1,13,24,12],0,st,(0,1),6)[0],'skip')
    def test_snapshot_first(self):
        st=NS(pid=1,x=491,y=2159)
        m=NS(mob_result_captured_at=None,_sthread=True,per=NS(md=NS(find_platform=lambda *a:NS(id=1))))
        trip=d.Travel()
        def scan(st):
            m.mob_result_captured_at=stamp
            m._decision70=(stamp,None,None,stamp)
            return [(8,45,0),(9,70,5)]
        m.scan_tracks=scan
        for stamp,expected in [(10,False),(10.15,True)]:
            self.assertEqual(d.probe(m,st,trip,140,stamp+.12),expected)
    def test_reverse_or_stale(self):
        st=NS(pid=1,x=491,y=2159)
        m=NS(mob_result_captured_at=5,per=NS(md=NS(find_platform=lambda *a:NS(id=1))))
        trip=d.Travel()
        for t,s in [(5,1),(5.12,-1),(5.24,1),(5.7,1)]:
            if t<5.7:m.mob_result_captured_at=t
            m.scan_tracks=lambda st:[(1,s*15,0),(2,s*20,0)]
            self.assertFalse(d.probe(m,st,trip,s*120,t))
    def test_clear_reset(self):
        check=d.Departure()
        for t,b in [(10,True),(10,True),(10.2,False),(10.3,True),(11,True)]:
            self.assertFalse(check.allow(t,b))
        self.assertTrue(check.allow(11.1,True))
    def test_precision(self):
        m=NS(_approach_until85=8)
        self.assertEqual(d.scan_interval(m,7.9),.12)
        self.assertEqual(d.scan_interval(m,8.1),.24)
    def test_up_handoff(self):
        import 战斗与巡逻.核心运行 as bot
        ladder=NS(id=3,x=185)
        st=NS(pid=3,x=168)
        m=Mock(per=NS(md=NS(id=101030404)),resumed_t=0)
        def grab(*a):
            self.assertIs(m._hold_to_verify85,True)
            return True
        m._grab_or_jump0.side_effect=grab
        m._verify_rope_climb.return_value=True
        self.assertTrue(bot.Motion._grab_or_jump(m,ladder,'up',st))
        m.kb.release.assert_not_called()
        self.assertFalse(m._hold_to_verify85)
        m._grab_or_jump0.side_effect=RuntimeError
        with self.assertRaises(RuntimeError):bot.Motion._grab_or_jump(m,ladder,'up',st)
        m.kb.release.assert_called_once_with('up')

