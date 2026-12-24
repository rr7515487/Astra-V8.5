
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch,Mock
from types import SimpleNamespace as N
import time
import 战斗与巡逻.核心运行 as bot
from 战斗与巡逻.巡逻定位 import choose,unseen

class Positions(unittest.TestCase):
    def test_group(self):
        plan=choose(0,(-400,400),[(150,0,True,1,[-170,190,215,255])])
        x,n=plan
        self.assertEqual(n,3)
        self.assertTrue(120<=x<=190)
    def test_fence(self):
        self.assertIsNone(choose(0,(-50,50),[(100,0,True,1,[165])]))
        self.assertIsNone(choose(0,(-50,50),[(100,0,True,2,[120])]))
    def test_bidirectional(self):
        x,n=choose(200,(-80,200),[(100,0,False,2,[-65,65])])
        self.assertLessEqual(abs(x),25)
        self.assertEqual(n,2)
    def test_extra_walk(self):
        self.assertLess(choose(0,(-600,600),[(100,0,True,1,[-110,410,420])])[0],0)
    def test_scout(self):
        self.assertEqual(unseen((0,300),set(),lambda s:s[0]==0),[300])
        self.assertEqual(unseen((0,300),{300},lambda s:s[0]==0),[])
    def test_run(self):
        p=N(id=5,x_min=-500,x_max=500,center_x=0,surface_y_at=lambda x:0)
        st=N(ok=True,x=0,y=0,pid=5,platform=p,on_ladder=False,x_eff=0)
        a=bot.Bot.__new__(bot.Bot)
        a.md=N(id=1,platforms=[p],mobs=[],find_platform=lambda *args,**kw:p)
        a.skill_last={}
        a.motion=Mock(resumed_t=0,_sthread=None,mob_result_captured_at=time.monotonic())
        a.motion.read.return_value=st
        a.motion.edge_is_wall.return_value=False
        a.motion.scan_tracks.return_value=[(1,200,0),(2,215,0)]
        a.flower_due=lambda:False
        a.buffs=Mock()
        a.potions=Mock()
        a.log=Mock()
        a.kb=Mock(down=set())
        skill=dict(name="矛无双",key="c",rx=150,face=True,min=1,cd=1)
        class Done(Exception): pass
        def walk(target,**kw):
            self.assertTrue(0<target<=110)
            stop=kw["patrol_should_yield"]
            self.assertFalse(stop(st))
            a.motion.scan_tracks.return_value=[(1,156,0)]
            st.x_eff=14
            self.assertTrue(stop(st))
            self.assertFalse(stop(st))
            a.motion.scan_tracks.return_value=[(1,80,0)]
            self.assertTrue(stop(st))
            a.skill_last[0]=time.time()
            self.assertFalse(stop(st))
            st.on_ladder=True
            self.assertTrue(stop(st))
            raise Done
        a.motion.walk_to_x.side_effect=walk
        with patch.multiple(bot,MODE="platform",PATROL_STYLE="sweep",PATROL_APPROACH=True,SKILLS=[skill],SKILL_MOB_MARGIN=0),patch.object(bot,"is_short",return_value=False):
            with self.assertRaises(Done):
                a._fight_station(5,0,bounds=(-110,110),stay_max=.5)
