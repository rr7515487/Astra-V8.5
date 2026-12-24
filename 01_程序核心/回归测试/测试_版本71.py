
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import numpy as np
from types import SimpleNamespace as N
from 视觉识别.人物定位 import PlayerLocator
from 视觉识别.目标身份 import Identity, plausible
from unittest.mock import patch


class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.md=N(center_x=150,center_y=130,world_w=320,world_h=220)
        self.st=N(x=0,y=0,ok=True,pid=1,on_ladder=False,scroll_trusted=True)
        self.tag=np.random.default_rng(6).integers(0,255,(60,75),dtype=np.uint8)
        self.loc=N(tag=N(gray=self.tag),_from_tag=PlayerLocator._from_tag.__get__(N()))
        self.img=np.zeros((220,320,3),np.uint8)
        self.img[130:148,129:171]=self.tag[:18,16:58,None]
        self.box=(125,54,50,70,.55,"right")
        self.other=(210,30,40,70,.99,"climb")
        self.det=N(candidates71=(self.img,(self.other,self.box)))
        self.identity=Identity()

    def run_frame(self,t,base=None):
        return self.identity.update(self.img,self.det,self.loc,self.st,self.md,t,base or {"found":False})

    def test_two_frames(self):
        self.assertFalse(self.run_frame(1)["found"])
        self.assertFalse(self.run_frame(1)["found"])
        verified=self.run_frame(1.1)
        self.assertEqual(verified["feet"],(150,124))
        self.assertEqual(verified["facing"],"right")

    def test_single_priest(self):
        self.det.candidates71=(self.img,(self.other,))
        base=dict(found=True,feet=(230,100),climbing=True)
        self.assertFalse(self.run_frame(1,base)["found"])
        self.st.pid=None
        self.st.on_ladder=True
        self.assertIs(self.run_frame(1.1,base),base)

    def test_same_name(self):
        self.img[106:124,209:251]=self.tag[:18,16:58,None]
        self.assertFalse(self.run_frame(1)["found"])
        self.assertFalse(self.run_frame(1.1)["found"])

    def test_missing_box(self):
        self.run_frame(1)
        self.run_frame(1.1)
        self.det.candidates71=(self.img,())
        self.assertTrue(self.run_frame(1.2)["found"])
        self.img[:]=0
        with patch("视觉识别.目标身份.flow",return_value=(149,123)):
            self.assertFalse(self.run_frame(1.3)["found"])
            self.assertIsNotNone(self.identity.hint)
            self.assertFalse(self.run_frame(1.5)["found"])
            self.assertIsNone(self.identity.hint)

    def test_no_stale_evidence(self):
        self.run_frame(1)
        self.det.candidates71=(self.img.copy(),(self.box,))
        self.assertFalse(self.run_frame(1.1)["found"])
        self.det.candidates71=(self.img,(self.box,))
        self.assertFalse(self.run_frame(1.2)["found"])
        self.st.scroll_trusted=False
        self.assertFalse(self.run_frame(1.3)["found"])
        self.st.scroll_trusted=True
        self.assertFalse(self.run_frame(1.4)["found"])
        self.st.pid=2
        self.assertFalse(self.run_frame(1.5)["found"])

    def test_outside_camera(self):
        self.st.x=500
        self.assertFalse(plausible(self.st,self.md,self.img.shape,(150,124)))
        self.assertFalse(self.run_frame(1,dict(found=True,feet=(150,124)))["found"])

    def test_edge_only_live(self):
        self.img[:]=0
        self.st.x=-90
        self.identity.key=(id(self.md),id(self.loc),self.img.shape,1,False)
        self.identity.edge_ref=(1,(-150,-124))
        edge=(35,54,50,70,.91,"left")
        self.det.candidates71=(self.img,(edge,self.other))
        self.assertFalse(self.run_frame(1.1)["found"])
        self.assertEqual(self.run_frame(1.2)["source"],"边缘双帧复核")
        self.det.candidates71=(self.img,(edge,edge))
        self.assertFalse(self.run_frame(1.3)["found"])
        self.det.candidates71=(self.img,(edge,))
        self.assertFalse(self.run_frame(4.1)["found"])
