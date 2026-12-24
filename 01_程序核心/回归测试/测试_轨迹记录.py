
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock,patch
import numpy as np
import 战斗与巡逻.核心运行 as bot
from 视觉识别.人物定位 import PlayerLocator

class TraceTests(unittest.TestCase):
    def test_color_tie(self):
        img=np.zeros((100,160,3),np.uint8)
        img[50:60,75:85]=(220,60,60)
        img[50:60,15:25]=(60,60,220)
        tpl=Obj(w=10,h=10,bgr=img[50:60,15:25],match=lambda *_:(.96,(75,50)),
                peaks=lambda n:[(.96,(75,50)),(.95,(15,50))])
        loc=PlayerLocator.__new__(PlayerLocator)
        self.assertEqual(loc._find(tpl,img[:,:,0],None,.9,img)[1],(15,50))
        tpl.bgr=np.full((10,10,3),45,np.uint8)
        self.assertEqual(loc._find(tpl,img[:,:,0],None,.9,img)[1],(75,50))

    def test_climb_closed_loop(self):
        ladder=Obj(id=2)
        for ys,expected in [([80,80,64,80],False),([80,64,64],True),([80,96,112],False)]:
            clock=[1.]
            m=Obj(per=Obj(),kb=Mock(),log=Mock())
            def read():
                i=int(round((clock[0]-1)*10))
                m.per.frame_captured_at=clock[0]
                return Obj(ok=True,on_ladder=True,ladder=ladder,y=ys[min(i,len(ys)-1)])
            m.read=read
            with patch.object(bot,'LAG_COMP',False),patch.object(bot,'time',Obj(monotonic=lambda:clock[0],sleep=lambda _:clock.__setitem__(0,clock[0]+.1))):
                self.assertEqual(bot.Motion._verify_rope_climb(m,ladder,'up',0),expected)
            if not expected:m.kb.release.assert_called_once_with('up')

    def test_hold_side(self):
        m=Mock()
        m._patrol_hold_targets.side_effect=lambda skill,side,tracks:[1] if side=="left" else [1,2,3]
        pending=None
        for t in [0,.2,.4]:
            act,pending=bot.Bot._stabilize_patrol_hold_side(m,(1,"right",0),(1,"left"),{},[],pending,t)
            self.assertEqual(act[1],"left" if t<.35 else "right")
