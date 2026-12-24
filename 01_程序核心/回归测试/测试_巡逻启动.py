
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from 战斗与巡逻.核心运行 import patrol_jump_window,patrol_rope_distance
from 地图与寻路.地图数据 import MapData

class Launch(unittest.TestCase):
    def test_east_rock(self):
        m=MapData('地图库/101030404.json')
        p=next(p for p in m.platforms if p.id==3)
        ph=dict(height=111,reach=117,walk=175)
        window=patrol_jump_window(337,-1,p,1917,ph,.194)
        self.assertTrue(40<window<46)
        self.assertEqual(20,patrol_jump_window(337,-1,p,1917,ph,0))
    def test_right(self):
        p=SimpleNamespace(x_min=44,surface_y_at=lambda x:1982)
        ph=dict(height=111,reach=117,walk=175)
        self.assertAlmostEqual(43.16,patrol_jump_window(0,1,p,1917,ph,.194))
        p.x_min=90
        self.assertEqual(20,patrol_jump_window(0,1,p,1917,ph,.194))
    def test_rope(self):
        self.assertGreater(patrol_rope_distance(56,23,175,.194),28)
        self.assertLess(patrol_rope_distance(16,23,175,.194),28)
