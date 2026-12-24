
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from pathlib import Path
from 战斗与巡逻.威胁判断 import Threats,traits,map_risk
from 地图与寻路.地图数据 import MapData
import 数据与分析.收益统计 as yield60


class ThreatTests(unittest.TestCase):
    def setUp(self):
        self.st=NS(pid=1,x=300,ok=True,platform=object(),on_ladder=False)
        self.edge=NS(kind='grab',x=450,dir='up')
        self.brain=Threats(NS(mobs=[dict(id=7130000)]))
        self.tracks=[(2,100,0),(3,-130,0)]
        self.m=NS(kb=Mock(),scan_tracks=lambda st:self.tracks,mob_result_captured_at=10)
        self.b=NS(motion=self.m,log=Mock(),fight_station=Mock(),
                  _same_platform_tracks=lambda st,tracks:tracks)
        self.brain.reset_if_needed(self.m)

    def test_priority_expiry_resume(self):
        self.brain.remember(1,self.tracks[1:],9)
        self.assertEqual(self.brain.ranked(1,self.tracks,{},10),self.tracks[1:])
        self.assertFalse(self.brain.ranked(2,self.tracks,{},10))
        self.assertEqual(self.brain.ranked(1,self.tracks,{},16),self.tracks[1:])
        self.assertFalse(self.brain.ranked(1,self.tracks,{},19))
        self.m.resumed_t=1
        self.brain.reset_if_needed(self.m)
        self.assertFalse(self.brain.marks)

    def test_mixed(self):
        mob=dict(id=1,attackType='melee')
        brain=Threats(NS(mobs=[dict(id=7130000),mob]))
        self.assertEqual(traits(mob).attack,'近战')
        self.assertEqual(traits(dict(id=11)).attack,'未知')
        brain.remember(1,self.tracks,10)
        self.assertFalse(brain.ranked(1,self.tracks,{},11))
        self.assertEqual(brain.ranked(1,self.tracks,{2:'1',3:'7130000'},11),self.tracks[1:])

    @patch('time.monotonic',return_value=10)
    def test_gate_cooldown(self,clock):
        self.assertIs(self.brain.gate(self.b,self.st,self.edge),True)
        self.b.fight_station.assert_called_once_with(1,300,dwell=0,stay_max=3.5,travel_clear=True)
        self.assertIsNone(self.brain.focus)
        self.assertEqual(self.brain.gate(self.b,self.st,self.edge),'avoid')
        self.tracks.clear()
        self.assertFalse(self.brain.gate(self.b,self.st,self.edge))

    @patch('time.monotonic',return_value=10)
    def test_fall(self,clock):
        edge=NS(kind='walk_step',x=300)
        self.assertFalse(self.brain.gate(self.b,self.st,edge))
        self.brain.fallen(self.st,self.edge,9,True,True)
        self.assertTrue(self.brain.gate(self.b,self.st,edge))
        self.assertIsNone(self.brain.recover)

    @patch('time.monotonic',return_value=10)
    def test_stale(self,clock):
        self.m.mob_result_captured_at=9
        self.brain.remember(1,self.tracks,9)
        self.assertEqual(self.brain.gate(self.b,self.st,self.edge),'avoid')
        self.b.fight_station.assert_not_called()

    def test_route(self):
        md=MapData('地图数据/200010300.json')
        self.assertGreater(map_risk({'7130000':9},3),0)
        self.assertEqual(map_risk({'7130000':9},0),0)
        row=dict(path=Path('地图数据/200010300.json'),stats=None)
        self.assertEqual(yield60.routes(row,120,set(),(133,123))[0],[1])
        self.assertNotIn(1,yield60.routes(row,120,{1},(133,123))[0])
