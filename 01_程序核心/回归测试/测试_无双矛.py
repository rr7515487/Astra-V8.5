
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from 战斗与巡逻.无双矛 import Stats,enabled,near_side,fight_first

class SpearP1(unittest.TestCase):
    def setUp(self):
        self.skill=dict(type="aoe",key="x",face=True,cn_id=1311003,cn_lv=30,rx=120,back=0,cd=0,min=1)
    def test_scope(self):
        self.assertTrue(enabled(200010300,1,[self.skill]))
        self.assertFalse(enabled(200010300,6,[self.skill]))
        self.assertFalse(enabled(200010301,1,[self.skill]))
        self.assertFalse(enabled(200010300,1,[self.skill]*2))
        for k,v in dict(key="",cn_id=1,cn_lv=29,face=False,min=2,rx=100,cd=1).items():
            self.assertFalse(enabled(200010300,1,[dict(self.skill,**{k:v})]))
    def test_polearm(self):
        skill=dict(self.skill,cn_id=1311004,name='无双矛')
        self.assertTrue(enabled(200010300,1,[skill]))
        self.assertFalse(enabled(200010300,7,[skill]))
        self.assertFalse(enabled(200010300,1,[dict(skill,rx=100)]))
        self.assertIn('无双矛',Stats(1311004).summary())
        self.assertIn('无双枪',Stats().summary())
    def test_budget(self):
        a=Stats()
        self.assertTrue(a.allow(10,144,(0,510),270,{7},False))
        a.targets={7}
        self.assertTrue(a.allow(11,144,(0,510),270,{7},True))
        self.assertFalse(a.allow(11,144,(0,510),270,{8},True))
        self.assertFalse(a.allow(11,144,(0,510),270,{7},False))
        self.assertFalse(a.allow(11.7,144,(0,510),270,{7},True))
    def test_bounds(self):
        for x in [-5,25,520]:
            self.assertFalse(fight_first(x,(0,510),270,0,True,True))
    def test_empty(self):
        self.assertFalse(Stats().allow(1,100,(0,510),270,set(),True))
    def test_stats(self):
        a=Stats()
        a.add(1,'left',2)
        a.add(1,'right',4)
        a.add(2,'right',1)
        self.assertEqual(a.c,dict(frames=2,turns=1,covered=3,multi=1))
    def test_chase(self):
        self.assertEqual(near_side([-200,350,380],1),-1)
        self.assertEqual(near_side([-200,340,380],1),1)
        self.assertEqual(near_side([-400],-1),-1)
