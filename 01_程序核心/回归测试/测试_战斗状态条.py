
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
import numpy as np
from 战斗与巡逻.威胁判断 import Threats
from 视觉识别.战斗状态条 import bar

def image(width=16):
    f=np.full((240,360,3),150,np.uint8)
    f[50:58,77:124]=0
    f[52:56,78:78+width]=(0,255,0)
    return f

class Bars(unittest.TestCase):
    def setUp(self):
        self.t=Threats(NS(mobs=[dict(id=7130000)]))
        self.m=NS(bars60=True,combat_exp60=100,drops_world=[])
        self.st=NS(ok=True,on_ladder=False,pid=1)
        self.tr=[(1,140,0),(2,30,0)]
        self.t.remember(1,self.tr,10)
        self.box=(1,100,105,60,70,7130000,.94)

    def scan(self,stamp,width=0,show=True):
        self.m.mob_result_captured_at=stamp
        self.m._combo_view=(image(width),0,0,[self.box] if show else [])
        return self.t.observed(self.m,self.st,self.tr if show else [],stamp)

    def test_switch(self):
        self.assertEqual(self.scan(10.1,12)[0][0],1)
        self.assertEqual(self.scan(10.3)[0][0],1)
        self.assertIsNotNone(self.t.memory.hp((1,1),10.3))
        self.assertEqual(self.t.memory.kills,0)
        self.assertTrue(self.scan(17))
        self.assertFalse(self.scan(23))

    def test_absence(self):
        self.scan(10.1,12)
        for stamp in (10.2,10.3,10.5):self.scan(stamp,show=False)
        self.assertEqual(self.t.memory.kills,0)
        self.m.combat_exp60+=20
        self.scan(10.6,show=False)
        self.assertEqual(self.t.memory.kills,1)

    def test_drop(self):
        self.scan(10.1,12)
        self.m.drops_world=[(110,140,'a',1,10.2)]
        for stamp in (10.2,10.3,10.5):self.scan(stamp,show=False)
        self.assertEqual(self.t.memory.kills,1)

    def test_no_attack(self):
        self.t.marks.clear()
        self.scan(10.1,12)
        self.assertFalse(self.t.memory.live)

    def test_edges(self):
        compressed=image(26)
        compressed[56,78:104]=(6,112,29)
        self.assertAlmostEqual(bar(compressed,100,70)[0],26/44)
        self.assertIsNone(bar(image(),-1,10))
        self.assertAlmostEqual(bar(image(22),100,70)[0],.5)
        self.assertIsNone(bar(image(0),100,70))
