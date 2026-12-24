
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
import time, threading
from collections import Counter
import 战斗与巡逻.核心运行 as bot, 视觉识别.神圣祈祷识别 as holy_symbol, 战斗与巡逻.增益计时 as buff_clock60, 配置与维护.运行会话 as astra_session, 主窗口与设置.模式设置 as app_modes


class SinglePlatform62(unittest.TestCase):
    def setUp(self):
        self.md=bot.MapData("地图库/200010300.json")
        self.pt=dict(rope=1,p=None,x=307,y=-108,map="200010300")
        cfg=patch.multiple(bot,MODE="platform",PATROL_STYLE="sweep",PLAT_PLATFORM=1,
            FLOWER_CROSS62=False,FLOWER_RANGE=True,FLOWER_POINT=self.pt,
            FLOWER_LEVEL=22,FLOWER_DURATION=96,FLOWER_ATTACK_WAIT=False,
            STOP_EVENT=threading.Event(),INTERNAL_HOTKEYS=False)
        cfg.start()
        self.addCleanup(cfg.stop)
        b=self.b=object.__new__(bot.Bot)
        b.md=self.md
        b.kb=Mock()
        b.per=Mock()
        b.motion=Mock(no_fight=False)
        p=next(p for p in self.md.platforms if p.id==1)
        self.st=NS(ok=True,on_ladder=False,pid=1,platform=p,x=307,y=p.surface_y_at(307))
        b.motion.read.return_value=self.st
        b.flower_seen=False
        b.flower_got=None
        b.flower_retry=0
        b.log=Mock()
        b.stats=dict(flower=0)
        b.potions=Mock()
        j=b.journal=astra_session.Session.__new__(astra_session.Session)
        j.pid=1
        j.valid=False
        j.flowers=Counter()
        j.lock=threading.RLock()

    def test_real_rope_not_reachable(self):
        b=self.b
        self.assertFalse(b.go_flower())
        b.motion.go_to_platform.assert_not_called()
        b.motion.walk_to_x.assert_not_called()
        self.assertGreater(b.flower_retry,time.time()+6)
        self.assertLessEqual(b.flower_retry,time.time()+24)
        self.assertEqual(b.journal.flowers['出发'],0)

    def test_warning_and_explicit_override(self):
        cfg=dict(MODE='platform',PLAT_STYLE='sweep',PLAT_PLATFORM='1',FLOWER_ENABLED=True,
                 FLOWER_RANGE=True,FLOWER_LEVEL='22',FLOWER_DURATION=96)
        self.assertIn('P1 无安全',bot.flower_warning62(self.md,cfg.get,self.pt))
        self.assertIn('仅本层',bot.patrol_plan62(cfg.get,self.pt))
        self.assertFalse(bot.flower_warning62(self.md,cfg.get,dict(self.pt,y=-60)))
        cfg.update(FLOWER_CROSS62=True)
        self.assertFalse(bot.flower_warning62(self.md,cfg.get,self.pt))
        self.assertIn('可跨层',bot.patrol_plan62(cfg.get,self.pt))

    def test_observe_while_moving(self):
        import 视觉识别.图像读写 as cvio
        b=self.b
        b.flower=bot.BuffIcon('神圣祈祷图示.png')
        b.flower_seen=None
        b.flower_next_check=0
        b.per.frame=cvio.imread('selftest/flower_sec.png')
        with patch.object(bot,'FLOWER_DIGITS60',True),patch('战斗与巡逻.核心运行.time.monotonic') as mono,patch('战斗与巡逻.核心运行.time.time') as wall:
            for stamp,value in [(1.,52),(1.3,52),(2.,51)]:
                b.per.frame_captured_at=mono.return_value=stamp
                wall.return_value=stamp+100
                with patch.object(buff_clock60,'read',return_value=value):
                    b._sample_flower62()
            self.assertIn('0:51',buff_clock60.status(b,102)[0])
            b._flower_lead=Mock(return_value=3)
            self.assertFalse(b.flower_due())
            self.assertFalse(b._defer60)

    def test_in_range_stays(self):
        self.pt['y']=-60
        b=self.b
        self.assertTrue(b._reach_flower(self.pt,holy_symbol.Zone(307,-60,300,200)))
        b.motion.go_to_platform.assert_not_called()
        b.motion.walk_to_x.assert_not_called()

    def test_stop_return_preserves_success(self):
        b=self.b
        b._reach_flower=Mock(return_value=True)
        b._flower_zone=Mock()
        def see():
            b.flower_seen=True
            b.flower_got=1234.
        b._flower_observe=see
        b.motion.read.return_value=NS(ok=True,on_ladder=False,pid=3,platform=True)
        b.motion.go_to_platform.side_effect=bot.StopBot('停止')
        with patch.object(bot,'FLOWER_CROSS62',True),patch('战斗与巡逻.核心运行.time.time',return_value=1234.),patch('战斗与巡逻.核心运行.time.sleep'):
            with self.assertRaises(bot.StopBot):b.go_flower()
        self.assertEqual(b.journal.flowers['确认'],1)
        self.assertEqual(b.journal.flowers['出发'],1)
        self.assertEqual(b.journal.flowers['返回成功'],0)
        b.motion.go_to_platform.assert_called_once_with(self.md,1)
        self.assertFalse(b.motion.no_fight)
        self.assertIsNone(b.motion.flower_deadline62)

    def test_timeout_returns(self):
        b=self.b
        b._reach_flower=Mock(side_effect=bot.FlowerTimeout62())
        b.motion.read.side_effect=[NS(ok=True,on_ladder=False,pid=12,platform=True),self.st]
        b.motion.go_to_platform.return_value=True
        self.assertFalse(b.go_flower())
        b.motion.go_to_platform.assert_called_once_with(self.md,1)
        self.assertEqual(b.journal.flowers['返回成功'],1)
        self.assertEqual(b.journal.flowers['确认'],0)
        self.assertGreater(b.flower_retry,time.time()+6)
        self.assertLessEqual(b.flower_retry,time.time()+24)

    def test_stop_outbound_never_restarts(self):
        b=self.b
        b._reach_flower=Mock(side_effect=bot.StopBot("stop"))
        with self.assertRaises(bot.StopBot):b.go_flower()
        b.motion.go_to_platform.assert_not_called()

    def test_deadline(self):
        m=object.__new__(bot.Motion)
        m.flower_deadline62=time.monotonic()-1
        with self.assertRaises(bot.FlowerTimeout62):m.read()

    def test_reselect_same(self):
        class Value:
            def __init__(self,v):self.v=v
            def get(self):return self.v
            def set(self,v):self.v=v
        a=app_modes.ModesMixin()
        a.md=NS(platforms=[NS(id=1)])
        a.vars={k:(Value(v),) for k,v in dict(MODE='platform',PLAT_STYLE='full',PLAT_PLATFORM='1').items()}
        a._quick_mode_changed=Mock()
        a._plat_picked(NS(current=lambda:0))
        self.assertEqual(a.vars['PLAT_STYLE'][0].get(),'sweep')
        a._set_mode('full')
        self.assertEqual(a.vars['PLAT_STYLE'][0].get(),'full')

    def test_clock_phase(self):
        b=self.b
        b.flower=True
        b.flower_seen=True
        b._clock60=c=buff_clock60.Clock()
        c.show_min=True
        self.assertIn('≥1分钟',buff_clock60.status(b,time.time())[0])
        c.cast62=b.flower_got=time.time()
        self.assertIn('约1:36',buff_clock60.status(b,time.time())[0])
        c.show_min=False
        b.flower_got-=100
        self.assertIn('待复核',buff_clock60.status(b,time.time())[0])
