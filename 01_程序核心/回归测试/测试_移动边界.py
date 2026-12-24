
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,MagicMock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,战斗与巡逻.控制入口 as c

class Flow(unittest.TestCase):
    def test_timeout(self):
        w=c.ReviewTimeout()
        self.assertEqual([w.expired(True,x) for x in (0,1.99,2,2.2,4)], [False,False,True,False,True])
        self.assertFalse(w.expired(False,6))
        self.assertFalse(w.expired(True,9))

    def test_failed_task(self):
        log=MagicMock()
        b=NS(journal=log,_phase85=c.Phase(log),_results85=c.Results())
        @c.measured
        def go_flower(self):
            raise TimeoutError
        with self.assertRaises(TimeoutError):go_flower(b)
        self.assertEqual(b._phase85.current[1],"重新感知")
        log.doing.assert_called_once_with("接花")

    def test_edge(self):
        v=NS(retreat_side=None,retreat_settled=None,chase=1,locked_tid=8,locked_world=(5,6))
        b=Mock()
        st=NS(x=2)
        p=NS(x_min=0,x_max=500,center_x=250)
        def run():return bot._station_edge(b,v,st,p,1,['left'],35,90,False)
        with patch.object(bot,'log_throttled'):
            self.assertTrue(run())
            self.assertIsNone(v.locked_world)
            self.assertIsNone(v.chase)
            st.x=150
            v.retreat_settled=1
            self.assertTrue(run())
            self.assertFalse(run())

    def test_buff(self):
        b=NS(kb=Mock(),motion=NS(paused=False,read=lambda:NS(platform=1,on_ladder=False,ok=True)),buff_last={},_release_patrol_attack=Mock(),log=MagicMock())
        with patch.object(bot,'BUFFS',[dict(key='a',every=30,delay=.001)]):
            self.assertTrue(bot.Bot.buffs(b))
            self.assertFalse(bot.Bot.buffs(b))
            b._release_patrol_attack.assert_called_once()

    def test_clock(self):
        now=[0.]
        tracker=c.Phase(NS(event=lambda *args,**kw:None),lambda:now[0])
        w=c.ReviewTimeout()
        for i in range(288001):
            now[0]=i/10
            tracker.enter('single',('复核','攻击尝试','回位')[i//31%3])
            w.expired(i%100<40,now[0])
        tracker.enter('single','结束')
        self.assertAlmostEqual(sum(tracker.totals.values()),28800,5)

