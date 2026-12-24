
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch
from types import SimpleNamespace as N
import tempfile
import numpy as np
from pathlib import Path
import 界面组件.状态显示 as hud
import 地图与寻路.地形分析 as terrain
from 地图与寻路.地图数据 import MapData


class Terrain(unittest.TestCase):
    def test_coverage(self):
        md=MapData("105090311.json")
        counts,notes=terrain.coverage(md,[1,4,7])
        self.assertEqual(sum(counts.values()),len(md.mobs))
        self.assertIn("3/17",notes[0])

    def test_identity(self):
        self.assertIsNone(hud.level(np.zeros((768,1366,3),np.uint8)))
        self.assertEqual(hud.job("龙骑-第3军营",""),"龙骑士")
        self.assertEqual(hud.job("龙骑","祭司"),"祭司")

    def test_ropes(self):
        edge=N(frm=("L",8),to=("L",14),extra={})
        with tempfile.TemporaryDirectory() as folder,patch.object(terrain,"Path",lambda x:Path(folder)/x):
            terrain.record(1,edge,("L",14),.55)
            terrain.record(1,edge,("P",1),.7)
            lines=terrain.stats(1)
            self.assertEqual(len(lines),2)
            self.assertIn("50.0%",lines[0])
            self.assertNotIn("50.0%",terrain.stats(2)[0])

    def test_landmarks(self):
        md=MapData("101030112.json")
        f=np.random.default_rng(4).integers(0,256,(768,1366,3),dtype=np.uint8)
        lm=terrain.Landmarks()
        st=N(x=210,y=-400)
        lm.learn(md,f,-638,-862,10)
        self.assertEqual(lm.locate(np.roll(f,(7,-9),(0,1)),st,10.2),(839,469))
        self.assertIsNone(lm.locate(np.zeros_like(f),st,10.5))
        self.assertIsNone(lm.locate(f,st,12))
