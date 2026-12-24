
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
from unittest.mock import patch
import numpy as np
import 战斗与巡逻.巡逻精度 as pr
import 战斗与巡逻.核心运行 as bot

class TestPrecision(unittest.TestCase):
    def setUp(self):
        self.im=np.zeros((200,400,3),np.uint8)
        self.im[70:90,40:80]=np.random.default_rng(5).integers(0,255,(20,40,3))
        self.p=dict(found=True,feet=(60,65),center=(60,40),tag_box=(40,70,40,20),facing="right")
        self.a=pr.Anchor()
        self.a.update(self.im,self.p,1.)
    def test_scroll(self):
        for n in range(1,4):
            q=self.a.update(np.roll(self.im,n*10,axis=1),None,1+.06*n)
            self.assertEqual((60+10*n,65),q['feet'])
            self.assertIsNone(q['facing'])
        self.assertIsNone(self.a.update(self.im,None,1.35))
    def test_other(self):
        q=self.a.update(self.im,dict(self.p,center=(320,50)),1.05)
        self.assertEqual(q['center'],(60,40))
    def test_ambiguous(self):
        self.im[70:90,85:125]=self.im[70:90,40:80]
        self.assertIsNone(self.a.update(self.im,None,1.08))
    def test_max_misses(self):
        for i in range(4):self.assertIsNotNone(self.a.update(self.im,None,1+i*.035))
        self.assertIsNone(self.a.update(self.im,None,1.16))
    def test_lag(self):
        self.assertEqual(.1,pr.recent_lag([.1]*6+[.49],0))
        self.assertAlmostEqual(.155,pr.recent_lag([.1]*20+[.2]*7,0))
        self.assertEqual(.25,pr.recent_lag([.5]*15,0))
    def test_late(self):
        e=N(kind='jump_across',x=337,dir='left',frm=('P',5))
        land=N(ok=True,pid=1,x=233)
        def result(hit=False,age=.03):
            return pr.classify(e,land,False,(345,1917),hit,age,N(x_min=157,x_max=293))[1]
        self.assertEqual(4,result())
        self.assertEqual(0,result(True))
        self.assertEqual(0,result(age=.4))
        land.ok=False
        self.assertEqual(0,result())
    def test_pose_noise(self):
        with patch.object(bot,'LAST_DIR_KEY',(None,0)):
            fuse=bot.FacingFuser()
            self.assertEqual('right',fuse.update(None,'right'))
            self.assertEqual('right',fuse.update(None,'left'))
            self.assertEqual('right',fuse.update(None,None))
