
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import 战斗与巡逻.站位补扫 as s

class PatrolProgress(unittest.TestCase):
    def test_ladder_reset(self):
        p=s.SweepProgress()
        for i in range(9): p.observe((1,1),42,i/10)
        self.assertEqual(p.observe((7,1),42,.9),0)
        self.assertEqual(p.observe((7,-1),42,1.),0)
    def test_pause(self):
        p=s.SweepProgress()
        self.assertEqual([p.observe((1,1),0,t) for t in (0,.3,.6,1.4,1.7)], [0]*5)
    def test_move(self):
        p=s.SweepProgress()
        self.assertFalse(any(p.observe(1,i*3,i/10) for i in range(60)))
    def test_stuck(self):
        p=s.SweepProgress()
        self.assertEqual([i for i in range(30) if p.observe((1,1),0,i/10)],[7,15])
    def test_handoff(self):
        v=s.Visit()
        def sample(t,trusted=True):
            return s.combat_phase(v,trusted=trusted,missing=True,stamp=t,ready=True)
        self.assertEqual([sample(1),sample(1),sample(1.1,False),sample(1.2),sample(1.6),sample(1.7)],['review']*5+['handoff'])

    def test_anchor(self):
        p=s.SweepProgress()
        self.assertEqual([p.observe((1,1),100,t,gap=.95) for t in (0,.72,1.5,2.5)],[0,1,2,0])
    def test_isolated(self):
        a,b=s.Visit(),s.Visit()
        self.assertIsNot(a.progress80,b.progress80)
    def test_real_filter(self):
        import 战斗与巡逻.核心运行 as bot
        from types import SimpleNamespace as N
        from unittest.mock import patch
        m=N(per=N(md=N(world_px_per_minimap_px=[16])),kb=N(down={'right'}),_walk60=lambda:166)
        with patch.multiple(bot,MODE='platform',PATROL_STYLE='full',LAG_COMP=True),patch.object(bot,'lag_now',return_value=.12):
            for i in range(6):
                m.per.frame_captured_at=1+i/10
                st=N(x=100,pid=1,on_ladder=False,scroll_trusted=True)
                bot.Motion._filter_x(m,st)
            self.assertEqual(st.x_eff,100)
            m.per.frame_captured_at=1.6
            st=N(x=116,pid=1,on_ladder=False,scroll_trusted=True)
            bot.Motion._filter_x(m,st)
            self.assertGreater(st.x_eff,116)
