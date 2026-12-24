
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from unittest import TestCase
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,视觉识别.神圣祈祷识别 as hs,地图与寻路.地图拓扑 as astra_topo

class FlowerRange(TestCase):
    def setUp(self):
        self.md=bot.MapData('地图库/102040001.json')
        self.pt=dict(p=13,x=-1291)
        self.g=nav.NavGraph(self.md,bot.physics(self.md),bot.EXIT_ABOVE)
        self.z=hs.zone(self.md,self.pt,22)
    def st(self,p,x):
        platform=self.g.plat[p]
        return NS(ok=True,on_ladder=False,platform=platform,pid=p,x=x,y=platform.surface_y_at(x))
    def test_bounds(self):
        self.assertEqual(hs.level(0,96),22)
        self.assertEqual([hs.radii(i) for i in (1,11,21)],[(200,100),(250,150),(300,200)])
        for pid,x in [(9,-1410),(10,-1180)]:self.assertTrue(self.z.inside(self.st(pid,x)))
        self.assertFalse(self.z.inside(self.st(4,-1291)))
        self.assertFalse(self.z.inside(self.st(9,-1580)))
        self.assertIsNone(hs.zone(self.md,dict(self.pt,map='x'),22))
        goal=self.z.nearest(self.md,self.st(4,-1291),self.g,32)
        self.assertIn(goal['p'],[9,10])
        self.assertTrue(self.z.inside(self.st(goal['p'],goal['x'])))
    def test_rope(self):
        pt=dict(p=None,rope=2,x=-1713,y=320)
        z=hs.zone(self.md,pt,22)
        self.assertTrue(z.inside(self.st(9,-1600)))
        self.assertFalse(z.inside(self.st(4,-1700)))
        for size in [(300,260),(480,430)]:
            image=astra_topo.draw(self.md,size,(1,0,0),False,None,[],(),None,False,hs_zone=z)[0]
            self.assertEqual(image.shape[:2],size[::-1])
    def test_wait_resume(self):
        b=object.__new__(bot.Bot)
        b.md=self.md
        b.motion=Mock()
        b.motion.read.return_value=self.st(9,-1410)
        b.kb=Mock()
        b.per=Mock()
        b.log=Mock()
        b.stats={'flower':0}
        b.flower=Mock()
        b.flower.seen.return_value=True
        b.flower.seconds_phase.side_effect=[True,True,False,False,False]
        b.flower_seen=True
        b.flower_sec=True
        b.flower_got=12
        b.flower_next_check=b.flower_retry=0
        b.motion.graph.return_value=self.g
        with patch.multiple(bot,FLOWER_POINT=self.pt,FLOWER_RANGE=True,FLOWER_LEVEL=22,
                FLOWER_DURATION=96,FLOWER_AUTO=True,FLOWER_ATTACK_WAIT=False,MODE="platform",PATROL_STYLE="full"),patch.object(bot.Bot,"potions"),patch('战斗与巡逻.核心运行.time.sleep'),patch('战斗与巡逻.核心运行.time.time',return_value=100) as clock:
            self.assertFalse(b.flower_due())
            clock.return_value=105
            self.assertTrue(b.flower_due())
            self.assertTrue(b.go_flower())
            b.flower_next_check=0
            self.assertFalse(b.flower_due())
            self.assertEqual(b.stats['flower'],1)
            b.motion.walk_to_x.assert_not_called()
            b.motion.go_to_platform.assert_not_called()

    def test_first_cast_after_knockback(self):
        b=object.__new__(bot.Bot)
        b.md=self.md
        b.motion=Mock()
        inside=self.st(9,-1400)
        outside=self.st(9,-1800)
        b.motion.read.side_effect=[inside,outside,outside,inside,inside,inside]
        b.motion.graph.return_value=self.g
        b.kb=Mock()
        b.per=Mock()
        b.log=Mock()
        b.stats={'flower':0}
        b.flower=Mock()
        b.flower.seen.side_effect=[False,True,True]
        b.flower.seconds_phase.return_value=False
        b.flower_seen=b.flower_got=None
        b.flower_next_check=b.flower_retry=0
        with patch.multiple(bot,FLOWER_POINT=self.pt,FLOWER_RANGE=True,FLOWER_LEVEL=22,
                FLOWER_DURATION=96,FLOWER_ATTACK_WAIT=False,MODE="platform",PATROL_STYLE="full"),patch.object(bot.Bot,"potions"),patch('战斗与巡逻.核心运行.time.sleep'):
            self.assertTrue(b.flower_due())
            self.assertTrue(b.go_flower())
            self.assertEqual(b.stats['flower'],1)
            b.motion.walk_to_x.assert_called_once()
            self.assertEqual(b.motion.walk_to_x.call_args.kwargs['stay_on'],9)

    def test_budget(self):
        self.assertEqual(hs.wait_budget(100,103,130,5),8)
        self.assertEqual(hs.wait_budget(100,None,130,5),8)
        self.assertEqual(hs.wait_budget(100,90,130,5),5)
        self.assertEqual(hs.wait_budget(100,120,10,5),10)
        self.assertEqual(hs.retry_delay(100,None,96,2),16)
        self.assertEqual(hs.departure(20,3),27)
        self.assertEqual(hs.departure(0,3),3)
        duration,x=hs.trip_seconds(self.g,self.st(4,-900),9,-1500)
        self.assertGreater(duration,abs(-900+1500)/self.g.ph["walk"])
