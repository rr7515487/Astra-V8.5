
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from 配置与维护.运行状态 import publish
class Check(unittest.TestCase):
    def test_old(self):
        m=SimpleNamespace()
        self.assertTrue(publish(m,2,None,None))
        self.assertFalse(publish(m,1,None,None))

    def test_frame(self):
        m=SimpleNamespace()
        for t in [1,1,2,float("nan")]:publish(m,t,None,None)
        self.assertEqual((m.observation_id85,m._direct_player_frame[0]),(2,2))

    def test_stop(self):
        import 战斗与巡逻.核心运行 as bot,threading
        event=threading.Event()
        k=bot.Keyboard(True,stop_event=event)
        self.assertTrue(k.press("left"))
        event.set()
        k.release_all()
        self.assertFalse(k.down)
        self.assertFalse(k.press("right"))

    def test_priority(self):
        from 战斗与巡逻.无双矛 import Stats
        s=Stats()
        for t,due,want in [(1,False,True),(1.1,True,False),(3,False,False)]:
            self.assertEqual(s.decide(t,t,150,(0,500),270,{1},False,True,due),want)
        self.assertEqual(s.history[-1][-1],"budget_expired")

    def test_retry(self):
        import 战斗与巡逻.核心运行 as bot
        from unittest.mock import Mock
        k=bot.Keyboard(True)
        k.local_owner_only=True
        k.down.add("x")
        k._send=Mock(side_effect=[0,1])
        k.release_all()
        self.assertFalse(k.down)
        self.assertEqual(k._send.call_count,2)

    def test_matrix(self):
        from 战斗与巡逻.无双矛 import Stats,fight_first
        import itertools
        for x,age,held,repeat,due,enabled in itertools.product([0,50,200,501],[0,.75,1.65,2],[0,1],[0,1],[0,1],[0,1]):
            s=Stats()
            s.since=0
            if repeat:s.targets={1}
            expected=enabled and not due and fight_first(x,(0,500),270,age,held,repeat)
            self.assertEqual(s.decide(age,age,x,(0,500),270,{1},held,enabled,due),expected)

    def test_bounded(self):
        from 战斗与巡逻.无双矛 import Stats
        s=Stats()
        for t in range(100000):s.decide(t,t,200,(0,500),270,{1},True,True,False)
        self.assertEqual(len(s.history),128)
        self.assertEqual(sum(s.reasons.values()),100000)

class RemoteRelease85(unittest.TestCase):
    def test_force_up(self):
        from 连接与构建.远程连接 import RemoteKeyboard
        from unittest.mock import Mock
        link=Mock()
        kb=RemoteKeyboard(link)
        kb.press('left')
        self.assertTrue(kb.force_up('left'))
        self.assertNotIn('left',kb.down)
        kb.press('left')
        self.assertEqual(link.call.call_count,3)
        link.call.side_effect=OSError()
        self.assertFalse(kb.force_up('left'))
        self.assertIn('left',kb.down)
