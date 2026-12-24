
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import numpy as np
from types import SimpleNamespace
from unittest.mock import patch
import 主窗口与设置.画面预览 as v

class OverlayTests(unittest.TestCase):
    def test_align(self):
        p=dict(found=True,source="名牌",feet=(126,198),bbox=(98,131,45,68),center=(120,165))
        d=v._display_player(p)
        self.assertEqual(d["bbox"], (104,131,45,68))
        self.assertEqual(d["center"], (126,165))
        self.assertEqual(p["center"], (120,165))
        for src in ("身体","YOLO"):
            p.update(source=src)
            self.assertIs(v._display_player(p),p)

    def test_cross(self):
        a=np.zeros((32,32,3),np.uint8)
        v._mark_feet(a,dict(found=True,feet=(12,15)))
        self.assertEqual(a[15,12].tolist(),[255,255,0])
        self.assertTrue(a[15,17].any() and a[10,12].any())

    def test_expiry(self):
        p=dict(found=True)
        m=SimpleNamespace(player_view=(99.95,p))
        ui=SimpleNamespace(bot_obj=SimpleNamespace(motion=m),player_det=object(),_aux_player=(99,p))
        with patch.object(v.time,"time",return_value=100), patch.object(v.bot,"PLAYER_BY_YOLO",False):
            get=v.ViewMixin._player_for_preview
            self.assertIs(get(ui,None),p)
            m.player_view=(99.6,p)
            self.assertFalse(get(ui,None)["found"])
            ui._aux_player=(99.9,p)
            self.assertIs(get(ui,None),p)
