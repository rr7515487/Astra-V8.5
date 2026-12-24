
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
from unittest.mock import Mock, patch
import numpy as np
import cv2
import 地图与寻路.移动边界 as flow


class Continuity(unittest.TestCase):
    def test_hold(self):
        s=N(ok=True,pid=8,on_ladder=False,x=30)
        owner=N(_contact85=(8,'e','right',1.,30,9,0),motion=N(),
                _patrol_hold=('e','right'),kb=N(down={'e'}))
        for pid,tid,valid,clock,expected in [(8,9,True,1.24,True),(8,9,True,1.32,False),
                 (8,9,False,1.1,False),(8,2,True,1.2,False),(3,9,True,1.1,False)]:
            self.assertEqual(flow.bridge(owner,s,pid,tid,valid,clock),expected)
        owner.motion.resumed_t=2
        self.assertFalse(flow.bridge(owner,s,8,9,True,1.2))

    def test_turn_and_edge(self):
        self.assertEqual(flow.pulse(.04,50,23,140,5),.04)
        self.assertGreater(flow.pulse(.04,50,90,140,5),.04)
        args=([(10,5,11,'left')],10.10,5,'left','left',9.8,10.10)
        self.assertTrue(flow.same_heading(*args,8,.2))
        self.assertFalse(flow.same_heading(*args,9.7,.2))

    def test_rope(self):
        s=N(platform=N(surface_y_at=lambda x:100),pid=3,x=0,y=112,ok=True,on_ladder=False)
        per=N(md=N(world_h=1600,canvas_h=100))
        self.assertFalse(flow.needs_exit(s,3,per,False))
        self.assertTrue(flow.needs_exit(s,3,per,True))
        self.assertTrue(flow.needs_exit(s,7,per,False))
        s.y=130
        self.assertTrue(flow.needs_exit(s,3,per,False))

    def test_budget(self):
        p=flow.Progress()
        self.assertFalse(p.expired(('P',1),0,0))
        self.assertFalse(p.expired(('P',1),13,1))
        self.assertTrue(p.expired(('P',1),13,2))
        self.assertFalse(p.expired(('L',2),20,3))
        self.assertTrue(flow.displaced(50,0,'right',16))
        self.assertFalse(flow.displaced(50,63,'right',16))

    def test_binary_template(self):
        from 视觉识别.人物定位 import Template
        rng=np.random.default_rng(531)
        a=rng.integers(0,256,(330,540),dtype=np.uint8)
        obj=Template.__new__(Template)
        obj.gray=a[132:161,80:137].copy()
        obj.h,obj.w=obj.gray.shape
        obj.mask=rng.integers(0,2,obj.gray.shape,dtype=np.uint8)*255
        score,pt=obj.match(a)
        self.assertEqual(pt,(80,132))
        self.assertGreater(score,.99)
        self.assertEqual(obj.match(np.full_like(a,128))[0],0)

    def test_feedback(self):
        import 视觉识别.战斗状态条 as m
        frame=np.zeros((310,420,3),np.uint8)
        journal=Mock()
        view=(frame,0,0,[(8,105,130,42,52,'enemy',1.)])
        memory=m.Memory()
        with patch.object(m,'digits85',side_effect=[(104,91),(104,91),(104,83),(104,73)]):
            for i in range(4):
                memory.observe(view,4,i*.15,{(4,8):0.},N(journal=journal))
        journal.event.assert_called_once_with('疑似伤害飘字',target=8,platform=4)
        journal.evidence85.assert_not_called()

