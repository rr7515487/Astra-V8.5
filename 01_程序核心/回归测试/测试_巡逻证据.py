
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
from unittest.mock import patch
import 战斗与巡逻.巡逻证据 as ev


class EvidenceTests(unittest.TestCase):
    def test_role(self):
        st = N(ok=True, pid=5, x=200, y=-390, on_ladder=False)
        state, anchor = ev.role(None, st, 1, True)
        self.assertEqual(state, 'confirmed')
        for age, expected in [(.15,'held'),(.35,'stationary'),(.56,'lost')]:
            self.assertEqual(ev.role(anchor, st, 1+age, False)[0],expected)
        self.assertEqual(ev.role(anchor, st, 1.4, False, True)[0],'lost')
        st.pid = 3
        self.assertEqual(ev.role(anchor, st, 1.1, False)[0],'lost')

    def test_empty(self):
        w = ev.EmptyWindow()
        for _ in range(10):
            self.assertFalse(w.update(1, True, False))
        self.assertFalse(w.update(None, False, False))
        self.assertFalse(w.update(1.2, True, False))
        self.assertTrue(w.update(1.32, True, False))
        self.assertFalse(w.update(1.4, True, True))

    def test_dead_and_stale(self):
        import 战斗与巡逻.核心运行 as bot, time
        self.assertEqual([h.mob_id for h in ev.live([N(mob_id='mob_dead'),N(mob_id='wolf')])],['wolf'])
        m = object.__new__(bot.Motion)
        st = N(ok=True, x=4, y=5)
        feet = [(1,5,5,time.time(),1),(2,6,5,time.time(),0)]
        with patch.multiple(bot, MODE='platform', PATROL_STYLE='full'):
            self.assertEqual(m._async_mobs(st,snapshot=(time.monotonic(),feet))[1],[(2,2,0)])
            self.assertFalse(m._async_mobs(st,snapshot=(time.monotonic()-1,feet))[1])

    def test_skill_switch(self):
        import 战斗与巡逻.核心运行 as bot
        b = object.__new__(bot.Bot)
        b.skill_last = {}
        skills = [dict(key='d', type='aoe', min=2, wait=0, face=False),
                  dict(key='a', type='single', min=1, wait=0, face=False)]
        with patch.multiple(bot, MODE='platform', SKILLS=skills):
            self.assertEqual(b._pick_skill([(50,0),(70,0)]), ('d',None,.1))
            self.assertEqual(b._pick_skill([(50,0)]), ('a',None,.1))

    def test_travel_recheck_even_without_cast(self):
        import 战斗与巡逻.核心运行 as bot
        from unittest.mock import Mock
        b = object.__new__(bot.Bot)
        b.motion = Mock()
        b.log = Mock()
        b._same_platform_tracks = Mock(return_value=[(1,10,0)])
        b.fight_station = Mock(return_value=0)
        st = N(ok=True, platform=True, pid=1, on_ladder=False, x=40)
        self.assertTrue(b._full_patrol_clear_travel(st,50))
        b.fight_station.assert_called_once()
        st.on_ladder = True
        self.assertFalse(b._full_patrol_clear_travel(st,50))

    def test_hold(self):
        logs = []
        g = ev.Gaps()
        with patch.object(ev.time,'monotonic',side_effect=[1,9,9.2,11]):
            g.submit('c',True,logs.append)
            g.release()
            g.submit('a',False,logs.append)
            self.assertFalse(logs)
            g.note('掉台')
            g.submit('c',False,logs.append)
            self.assertIn('掉台',logs[0])
