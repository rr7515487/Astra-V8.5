
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import time
import numpy as np
from types import SimpleNamespace as NS
from unittest.mock import patch
import 界面组件.叠加显示 as ov
import 主窗口与设置.画面预览 as app_view


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((150,200,3),np.uint8)
        self.frame[50:70,70:90] = np.random.default_rng(7).integers(0,255,(20,20,3),dtype=np.uint8)
        self.shift = np.roll(self.frame,(8,-15),axis=(0,1))
        self.p = dict(found=True,bbox=(65,20,30,30),tag_box=(70,50,20,20),feet=(80,50),center=(80,35))

    def test_pan_player(self):
        p = ov.player(self.frame,self.shift,self.p)
        self.assertEqual((65,58),p["feet"])
        self.assertEqual((50,28,30,30),p["bbox"])
        self.assertEqual((80,50),self.p["feet"])

    def test_pan_mobs(self):
        t = NS(measured_center=(180,260),w=20,h=20,tid=7,misses=0)
        snap = ov.snapshot(time.monotonic(),self.frame,NS(tracks=[t]),100,200)
        t.measured_center=(0,0)
        self.assertEqual(list(ov.mobs(snap,self.shift)),[((55,58,20,20),7)])
        self.assertFalse(list(ov.mobs((snap[0]-1,*snap[1:]),self.frame)))

    def test_occluded_or_duplicate(self):
        self.assertFalse(ov.player(self.frame,np.zeros_like(self.frame),self.p)["found"])
        self.shift[50:70,100:120] = self.frame[50:70,70:90]
        self.assertFalse(ov.player(self.frame,self.shift,self.p)["found"])

    def test_preview_player_bound_to_frame_and_map(self):
        v = app_view.ViewMixin()
        v.bot_obj = v.player_det = None
        v.md, v.mob_det = object(), object()
        v._preview_player60 = (time.monotonic(),v.md,v.mob_det,self.frame,self.p)
        with patch.object(app_view.bot,"MOB_BACKEND","yolo"), patch.object(app_view.bot,"PLAYER_BY_YOLO",True):
            self.assertEqual((65,58),v._player_for_preview(self.shift)["feet"])
            v.md = object()
            self.assertFalse(v._player_for_preview(self.shift)["found"])

    def test_no_second_detector(self):
        view = app_view.ViewMixin()
        with patch.object(app_view.bot,"make_mob_detector") as make:
            for view.mode, view.bot_obj in [("bot",None),("bot",NS(motion=NS()))]:
                for _ in range(100):
                    view._update_mobs(self.frame)
            make.assert_not_called()
