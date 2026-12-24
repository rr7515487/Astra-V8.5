
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import numpy as np
import 配置与维护.启动体检 as checks
import 战斗与巡逻.核心运行 as bot
from 地图与寻路.地图数据 import MapData


class Checks(unittest.TestCase):
    def test_route(self):
        md=MapData('105090311.json')
        rows=checks.audit(md,[1,4,7,8,11])
        self.assertIn("L8",rows[0])
        self.assertIn("P11 → P1",rows[-1])
        self.assertIn("重复",checks.audit(md,[1,1,4])[0])
        self.assertIn("不存在",checks.audit(md,[1,999])[0])
        self.assertTrue(checks.audit(md,[]))

    def test_qa(self):
        self.assertIn("共用图标","".join(checks.template_report(101030112)))

    def test_dark_hp(self):
        f = np.full((60,100,3),68,np.uint8)
        y = 60-bot.BAR_Y_FROM_BOTTOM
        for width in (0,10,35,38,80,100):
            f[:] = 68
            f[y-4:y+3,:width] = (0,0,85)
            f[y-4:y+3,95:] = (0,0,85)
            self.assertAlmostEqual(bot.Perception._bar_ratio(f,(0,100),'red'),width/100)
            self.assertEqual(bot.Perception._bar_ratio(f,(0,100),'blue'),0)

    def test_bars(self):
        f=np.zeros((60,100,3),np.uint8)
        y=60-bot.BAR_Y_FROM_BOTTOM
        f[y-1:y+2,:70,2]=255
        f[y,90:,2]=255
        self.assertAlmostEqual(bot.Perception._bar_ratio(f,(0,100),"red"),.7)
        self.assertIsNone(bot.Perception._bar_ratio(f,(0,110),"blue"))
        hist=[.8,.8]
        self.assertEqual(bot.Perception._smooth(hist,0),.8)
        self.assertEqual(bot.Perception._smooth(hist,0),0)

    def test_side(self):
        b=bot.Bot.__new__(bot.Bot)
        with patch.multiple(bot,SIDE_STICKY=True,SIDE_FACE_CLOSE=40,SIDE_LOG=False,SIDE_SWITCH_MORE=.5):
            self.assertEqual(b._choose_side([(-20,0)],[]),"left")
            for _ in range(5):
                self.assertEqual(b._choose_side([(-20,0)],[(15,0)]),"left")
            self.assertEqual(b._choose_side([(-90,0)],[(15,0)]),"right")
            self.assertEqual(b._choose_side([(-90,0)],[]),"left")
            b.skill_last={}
            with patch.object(bot,'SKILLS',[]):
                b._pick_skill([])
                self.assertGreaterEqual(b.decision_sample[1],0)

    def test_alert(self):
        m=NS(log=Mock())
        for t in range(182):checks.progress(m,100,t)
        checks.warn(m,"duplicate")
        m.log.assert_called_once()
        checks.progress(m,120,183)
        self.assertEqual(m._progress[0],120)

    def test_preview(self):
        self.assertEqual(len(checks.preflight(None,3,"",NS(platforms=[1]),False,[])),1)
        f=np.zeros((768,1366,3),np.uint8)
        self.assertTrue(checks.preflight(f,0,"",NS(platforms=[1]),False,[]))
        f[0,0]=255
        self.assertFalse(checks.preflight(f,0,"",NS(platforms=[1]),False,[]))
