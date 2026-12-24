
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import numpy as np
from 视觉识别.本地怪物 import LocalMobs,_load_frames
import 战斗与巡逻.首领提醒 as boss60,战斗与巡逻.核心运行 as bot

class Boss(unittest.TestCase):
    def test_scope(self):
        m=NS(mobs=[dict(id=7130000)],id=200010300)
        self.assertEqual(bot.map_monsters(m,'{}'),{'7130000','8220000'})
        m.id=200010301
        self.assertEqual(bot.map_monsters(m,'{}'),{'7130000'})

    def test_template(self):
        d=LocalMobs(['8220000'])
        f=np.full((400,600,3),130,np.uint8)
        self.assertFalse(d.detect(f))
        poses=_load_frames('mobs/8220000.gif')
        self.assertEqual(len(poses),6)
        for pose in poses:
            for img in (pose,pose[:,::-1]):
                h,w=img.shape[:2]
                f.fill(130)
                f[70:70+h,90:90+w]=np.where(img[:,:,3:]>127,img[:,:,:3],130)
                self.assertTrue(any(hit.mob_id=='8220000' for hit in d.detect(f)))

    def test_notice(self):
        m=NS(log=Mock())
        beep=Mock()
        hit=NS(mob_id='8220000',x=10,y=10,w=150,h=120,score=.9)
        f=object()
        with patch('战斗与巡逻.首领提醒.time.monotonic',side_effect=[1,1.1,1.2,1.3]):
            for src in (f,f):boss60.observe(m,200010300,[hit],src,beep)
            beep.assert_not_called()
            for _ in range(2):boss60.observe(m,200010300,[hit],object(),beep)
            beep.assert_called_once_with(2)
