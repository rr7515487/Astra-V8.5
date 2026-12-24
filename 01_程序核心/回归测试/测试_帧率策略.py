
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,time
from unittest.mock import patch
from types import SimpleNamespace as Obj
import 战斗与巡逻.核心运行 as bot

class Rates(unittest.TestCase):
    def test_adaptive(self):
        rate=bot.perception_rate
        self.assertEqual(rate('自适应','fixed'),30)
        self.assertEqual(rate('自适应','grab',urgent=True),60)
        self.assertEqual(rate('自适应','platform'),45)
        st=Obj(ok=True,x=20,platform=Obj(x_min=0,x_max=500))
        self.assertEqual(rate('自适应','platform',st),60)
        st.x=250
        self.assertEqual(rate('自适应','platform',st),45)
        st.on_ladder=True
        self.assertEqual(rate('自适应','platform',st),60)
        for v in (30,45,60):
            self.assertEqual(rate(str(v),'platform',st,True),v)
            self.assertEqual(rate(str(v),'platform',st,True,True),4)
    def test_read_latest(self):
        per=bot.Perception.__new__(bot.Perception)
        per.grabber=Obj(grab=lambda:1)
        per._compute=lambda f:(Obj(ok=True,pid=1,x=80,platform=Obj(x_min=0,x_max=200)),None)
        per._publish=lambda *args:None
        with patch.multiple(bot,FPS_POLICY="自适应",MODE="platform"):
            per.start_async()
            th=per._athread
            try:
                self.assertTrue(per.read().ok)
                per.in_transfer=True
                for i in range(3):self.assertTrue(per.read().ok)
                self.assertEqual(per.timing["target_fps"],60)
                seq=per._seen
                time.sleep(.09)
                self.assertTrue(per.read().ok)
                self.assertGreater(per._seen,seq+1)
            finally:
                per.stop_async()
                th.join(1)
