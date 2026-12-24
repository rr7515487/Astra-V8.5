
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock, patch
import numpy as np
from 视觉识别.人物定位 import PlayerLocator

class Changes(unittest.TestCase):
    def test_direction_gap(self):
        p=PlayerLocator()
        for direction in ('left','right',None,'right'):
            self.assertEqual(p._stable_facing(direction,.65,.06),'left')
        self.assertEqual(p._stable_facing('right',.65,.06),'right')

    def test_lost(self):
        p=PlayerLocator()
        p._facing='right'
        p.detect(np.zeros((120,160,3),np.uint8))
        self.assertIsNone(p._facing)

    def test_cross(self):
        from 视觉识别.怪物跟踪 import MobTracker
        t=MobTracker()
        a=(10,20,40,40,.9,'a')
        b=(15,20,40,40,.9,'b')
        t.update([a,b],0)
        t.update([(15,*a[1:]),(10,*b[1:])],.05)
        self.assertGreater(t.tracks[0].measured_center[0],t.tracks[1].measured_center[0])
        t.update([], .02)
        self.assertEqual(t.tracks[0].misses,0)
        t.update([(0,0,0,1,.9,'a'),(float('nan'),*b[1:])],1)
        self.assertFalse(t.tracks)

    def test_duplicate_preview(self):
        from 主窗口与设置.画面预览 import ViewMixin
        v=ViewMixin()
        v.bot_obj=None
        v.mob_busy=False
        v.md=v._mob_map=object()
        v._mob_input=object()
        with patch('主窗口与设置.画面预览.threading.Thread') as worker:
            v._update_mobs(v._mob_input)
            worker.assert_not_called()
            v._update_mobs(object())
            worker.assert_called_once()

    def test_bad_video(self):
        import 连接与构建.远程连接 as remote,cv2
        link=Mock(rtt_ms=1)
        g=remote.RemoteGrabber(link,'test')
        for data in (b'',b'bad'):
            link.frame.return_value=({},data)
            self.assertIsNone(g.grab())
        link.frame.return_value=({},cv2.imencode('.png',np.zeros((32,32,3),np.uint8))[1].tobytes())
        g.pipeline=True
        with patch('连接与构建.远程连接.time.monotonic',side_effect=[1,1.3,1.31]):
            self.assertIsNone(g.grab())
        self.assertIsNotNone(g.grab())

    def test_pause_during_alert(self):
        import 战斗与巡逻.核心运行 as bot
        from types import SimpleNamespace as NS
        import threading
        m=NS(manual_takeover=True,lie_active=True,paused=True)
        g=NS(_local_motion=m,_input_lock=threading.Lock(),_suspended={'pause'},_idle_since=1)
        bot.PortalGuardKb.poll_takeover(g)
        self.assertIsNone(g._idle_since)
        self.assertTrue(m.paused)
