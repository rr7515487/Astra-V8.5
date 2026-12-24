
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest, threading
from types import SimpleNamespace
from 配置与维护.运行会话 import Session
from 数据与分析.运行报告 import efficiency
from 战斗与巡逻.巡逻时间线 import Transfer

class Efficiency(unittest.TestCase):
    def test_summary(self):
        s=Session.__new__(Session)
        s.lock=threading.RLock()
        s.transfers={}
        runner=SimpleNamespace(journal=s,log=lambda msg:self.fail(msg))
        s.event=lambda *a,**kw:None
        for ok,start,end in [(True,11,14),(True,None,13),(False,None,None),(None,None,None),(True,None,None)]:
            t=Transfer(runner,SimpleNamespace(x=1,on_ladder=False,pid=1),2,10)
            t.departed,t.landed=start,end
            t.finish(ok)
        row=s.transfers['P1 → P2']
        self.assertEqual(dict(row),dict(到达=2,完整=1,合计=7,最长=4,等待=1,在途=3,未到达=1,中断=1,到达未复核=1))
        lines=efficiency(dict(times={},transfers=s.transfers))
        self.assertIn('均时 3.50秒',lines[-1])
        self.assertIn('在途 3.00秒',lines[-1])

    def test_old(self):
        self.assertIn('攻击 10.0秒/50%',efficiency(dict(times={'攻击':10,'观察':10,'暂停或中断':30}))[1])
        self.assertEqual(len(efficiency(dict(times={}))),1)
