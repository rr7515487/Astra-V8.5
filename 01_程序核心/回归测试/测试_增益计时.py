
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,time
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,视觉识别.图像读写 as cvio,战斗与巡逻.增益计时 as bc

class Timer(unittest.TestCase):
    def test_real(self):
        icon=bot.BuffIcon('神圣祈祷图示.png')
        for name,value in [('sec',52),('sec_scaled',30),('min_scaled',None)]:
            f=cvio.imread('selftest/flower_'+name+'.png')
            self.assertTrue(icon.seen(f))
            self.assertEqual(bc.read(f,icon.box),value)
            self.assertEqual(bc.yellow(f,icon.box),value is not None)

    def test_sync(self):
        b=object.__new__(bot.Bot)
        b.flower=bot.BuffIcon('神圣祈祷图示.png')
        b.flower_seen=b.flower_got=None
        b.log=Mock()
        b.per=NS(frame=cvio.imread('selftest/flower_sec.png'),frame_captured_at=50.)
        with patch.multiple(bot,FLOWER_DURATION=96,FLOWER_DIGITS60=True),patch('战斗与巡逻.核心运行.time.monotonic',return_value=50.) as mono,patch('战斗与巡逻.核心运行.time.time',return_value=100.) as wall:
            b._flower_observe()
            b._flower_observe()
            self.assertIsNone(b.flower_got)
            mono.return_value=b.per.frame_captured_at=50.5
            wall.return_value=100.5
            b._flower_observe()
            self.assertIsNone(b.flower_left())
            mono.return_value=b.per.frame_captured_at=50.9
            wall.return_value=100.9
            with patch.object(bc,'read',return_value=51):
                b._flower_observe()
            self.assertEqual(b.flower_left(),51)
            self.assertIn('0:51',bc.status(b,100.9)[0])
            b.per.frame=cvio.imread('selftest/flower_none.png')
            mono.return_value=b.per.frame_captured_at=51
            b._flower_observe()
            self.assertTrue(b.flower_seen)
            b.per.frame=cvio.imread('selftest/flower_min_scaled.png')
            for t in (51.5,52):
                mono.return_value=b.per.frame_captured_at=t
                wall.return_value=t+50
                b._flower_observe()
            self.assertEqual(b.flower_left(),96)
            self.assertIn('≥1分钟',bc.status(b,102)[0])

    def test_frozen(self):
        c=bc.Clock()
        for t in range(10):self.assertIsNone(c.confirm(17,t))
        self.assertEqual(c.confirm(16,10),16)
        self.assertIsNone(c.confirm(16,11))

    def test_noise(self):
        c=bc.Clock()
        self.assertIsNone(c.confirm(17,10))
        self.assertIsNone(c.confirm(53,10.5))
        self.assertIsNone(c.confirm(16,11))
        self.assertEqual(c.confirm(15,11.5),15)

    def test_ui(self):
        b=NS(flower=True,flower_left=lambda:17,_eta60=(100,8,13))
        label,route=bc.status(b,100)
        self.assertIn('0:17',label)
        self.assertIn('4秒后出发',route)
        self.assertEqual(bc.status(None,100),('',''))
