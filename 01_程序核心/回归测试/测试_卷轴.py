
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from 界面组件.卷轴 import Scanner, NAME


class ScrollTests(unittest.TestCase):
    def test_partial_and_confirm(self):
        s = Scanner()
        p = SimpleNamespace(id=7,x_min=0,x_max=180,y=90,surface_y_at=lambda x:90)
        md = SimpleNamespace(platforms=[p])
        for tpl,mask,colors,name in s.templates:
            if name != NAME:
                continue
            h,w = tpl.shape
            for side in range(4):
                f = np.full((180,180,3),45,np.uint8)
                icon = f[90-h:90,60:60+w]
                icon[mask]=colors
                yy,xx=np.indices(mask.shape)
                icon[[xx<w*.4,xx>=w*.6,yy<h*.4,yy>=h*.6][side]]=45
                s.history=[]
                s.last=-100
                args=(md,0,0,[],.88,2,.3,False,lambda text:None)
                with patch('界面组件.卷轴.time.monotonic',side_effect=[1.,1.35,1.7]):
                    self.assertEqual(s.scan(f,*args),[])
                    self.assertEqual(s.scan(f,*args),[])
                    matches=s.scan(f.copy(),*args)
                    self.assertEqual(len(matches),1)
                    self.assertEqual(matches[0][:2],(60,90-h))
