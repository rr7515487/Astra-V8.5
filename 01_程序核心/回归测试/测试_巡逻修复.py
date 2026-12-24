
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import numpy as np
import time
import threading
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,视觉识别.人物定位 as player_locator
from 地图与寻路.地图数据 import MapData
from 战斗与巡逻.巡逻分层 import patrol_groups

class PatrolRegression(unittest.TestCase):
    def test_drop(self):
        md=MapData("地图数据/102040001.json")
        g=nav.NavGraph(md,bot.physics())
        e=NS(frm=("P",5),to=("P",4))
        lo,hi=bot.drop_window(g,e,-1059,-1059,-1059,[])
        self.assertTrue(lo<=-1049<=hi)
        self.assertTrue(all(g.can_drop_at(e,i) for i in range(lo,hi+1)))
        e.frm,e.to=("P",10),("P",5)
        self.assertLess(bot.drop_window(g,e,-1053,-1053,-1053,[])[1],-1033)

    def test_groups(self):
        md=MapData("地图数据/102040001.json")
        blocks,groups=patrol_groups(md,[9,10,4],[15,15,30])
        self.assertIn([0,1],blocks)
        self.assertIn(11,groups[10])
        self.assertNotIn(4,groups[10])
        self.assertNotIn(10,patrol_groups(md,[9,10,4],[13,17,30])[1])

    def test_no_jump(self):
        def align(*a):
            m._missed_window=True
            return False
        m=NS(_jump_to_ladder_run=align,_count_rope_jump=Mock())
        with patch.object(bot,"LADDER_JUMP_STYLE","run"):
            self.assertFalse(bot.Motion.jump_to_ladder(m,"left"))
        m._count_rope_jump.assert_not_called()

    def test_delay(self):
        self.assertEqual(bot.link_delay(NS(rtt_ms=300,key_latency_ms=250)),.08)
        self.assertAlmostEqual(bot.link_delay(NS(rtt_ms=40,key_latency_ms=20)),.03)
        self.assertEqual(bot.link_delay(NS(rtt_ms=40)),.04)

    def test_local_search(self):
        tpl=Mock(w=20,h=16)
        tpl.match.return_value=(.2,(1,2))
        player_locator.PlayerLocator._find(None,tpl,np.zeros((768,1366)),(500,300),.8,local_only=True)
        self.assertEqual(tpl.match.call_count,1)
        self.assertLess(tpl.match.call_args.args[0].shape[1],1366)

    def test_expiry_after_player(self):
        clock=[2.]
        def player(*args):
            clock[0]+=.36
            m._sstop=True
            return {"found":True}
        m=NS(_mob_detector=Mock(),_sstop=False,_lie_hit=False,per=NS(
             snapshot=lambda:(1,np.zeros((80,80,3)),NS(),None,2.)),_mob_result="old")
        with patch.multiple(bot,STOP_EVENT=threading.Event(),make_locator=Mock(),
             measure_mobs=Mock(return_value=[]),choose_player=player,log_throttled=Mock()),patch.object(time,"monotonic",lambda:clock[0]):
            bot.Motion._scan_loop(m)
        self.assertIsNone(m._mob_result)
        self.assertEqual(clock[0],2.36)

    def test_mid_layer_join_and_handoff(self):
        b=bot.Bot.__new__(bot.Bot)
        b.md=MapData('地图数据/102040001.json')
        p={q.id:q for q in b.md.platforms}
        st=NS(ok=True,pid=10,platform=p[10],on_ladder=False)
        b.motion=NS(read=lambda:st)
        b.log=b.potions=Mock()
        b.flower_due=lambda:False
        calls=[]
        clock=[100.]
        def fight(pid,*args,station_seconds,**kwargs):
            calls.append((pid,station_seconds))
            if pid==10:
                clock[0]+=4
                b._layer_handoff=p[11]
            return 1
        b.fight_station=fight
        route=[9,10,4]
        key=str(b.md.id)
        with patch.multiple(bot,DENSITY_ORDER=False,AMMO_ENABLED=False,FULL_PATROL_ROUTES={key:route},
             FULL_PATROL_DWELLS={key:dict(route=route,seconds=[15,15,30])},log_throttled=Mock()),patch.object(time,'monotonic',lambda:clock[0]):
            b.full_patrol_cycle()
        self.assertEqual(b._full_patrol_route,[10,9,4])
        self.assertEqual(calls[0],(10,15))
        self.assertEqual(calls[1][0],11)
        self.assertAlmostEqual(calls[1][1],10.97)
        self.assertEqual(b._full_patrol_index,1)
