"""分段立面只补实证下行，绝不据此推断能反跳。"""
import unittest
from pathlib import Path
from unittest.mock import patch
import 战斗与巡逻.核心运行 as bot
from 地图与寻路.地图数据 import MapData
from 地图与寻路.寻路层 import NavGraph

ROOT = Path(__file__).resolve().parents[1]


def graph(md, speed=140, jump=123):
    return NavGraph(md, bot.physics(md, preview=(speed, jump), preview_bonus=0), bot.EXIT_ABOVE)


def steps(g):
    return {(e.frm[1], e.to[1]) for edges in g.edges.values() for e in edges
            if e.kind == 'walk_step' and not e.extra['up']}


class SplitSteps(unittest.TestCase):
    def test_both_sources(self):
        for folder in ('地图库', '地图数据'):
            for mid, expected in [('200010300', {(6,2),(6,3),(7,4),(7,5),(12,10),(12,11)}),
                                  ('211042200', {(14,8),(7,4),(12,1),(8,1),(9,2),(7,2),(11,4)})]:
                with self.subTest(folder=folder, mid=mid):
                    md = MapData(str(ROOT / folder / (mid + '.json')))
                    g = graph(md)
                    self.assertTrue(expected <= steps(g))
                    for a in g.plat:
                        for b in g.plat:
                            if a != b:
                                self.assertIsNotNone(g.path(('P',a),b), (mid,a,b))
                    with patch.object(md, 'id', 99887766):
                        self.assertEqual(steps(g) - steps(graph(md)), expected)

    def test_disconnected_wall(self):
        md = MapData(str(ROOT / '地图数据/211042200.json'))
        for key,value in [('prev',0),('y1',-299),('x2',2461),('next',722)]:
            with self.subTest(key=key), patch.dict(md.raw['footholds']['722'], {key:value}):
                self.assertNotIn((14,8), steps(graph(md)))

    def test_no_artificial_reverse(self):
        md = MapData(str(ROOT / '地图数据/211042200.json'))
        g = graph(md,100,100)
        self.assertIn((14,8),steps(g))
        self.assertFalse(any(e.to == ('P',14) for e in g.edges[('P',8)]))
        self.assertTrue(any(g.path(('P',a),b) is None for a in g.plat for b in g.plat if a!=b))
        fast = graph(md,133,123)
        self.assertTrue(all(fast.path(('P',a),b) is not None for a in fast.plat for b in fast.plat if a!=b))

if __name__ == '__main__':
    unittest.main()
