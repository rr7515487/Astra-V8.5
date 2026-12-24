
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from 主窗口与设置.技能设置 import SkillsMixin
from 战斗与巡逻.升级技能 import PRESETS, shot
import 战斗与巡逻.远程巡逻 as r
import 战斗与巡逻.核心运行 as bot


class Ranged(unittest.TestCase):
    def setUp(self):
        self.b=NS(kb=Mock(),motion=Mock(),log=Mock(),_release_patrol_attack=Mock())
        self.b.motion.paused=False
        self.b.motion.graph.return_value._wall_between.return_value=False
        p=NS(x_min=0,x_max=1000,surface_y_at=lambda x:0)
        self.st=NS(x=500,y=0,ok=True,pid=1,platform=p,on_ladder=False)
        self.b.motion.wait_stable.return_value=NS(x=630,pid=1,ok=True)
        self.stop=Mock()
        self.stop.wait.return_value=self.stop.is_set.return_value=False

    def blink(self,target=900,tracks=()):
        return r.blink(self.b,self.st,target,(100,900),tracks,dict(key='d',dist=130),250,self.stop)

    def test_blink(self):
        self.assertTrue(self.blink())
        self.b.kb.tap.assert_called_once_with("d",.06)
        self.b.kb.release.assert_called_with("right")
        self.assertFalse(self.blink())

    def test_unsafe(self):
        self.assertFalse(self.blink(600))
        self.assertFalse(self.blink(tracks=[(1,220,0)]))
        self.assertFalse(self.blink(tracks=[(1,270,0)]))
        self.st.x=220
        self.assertFalse(self.blink(-100))
        self.st.on_ladder=True
        self.assertFalse(self.blink())
        self.st.on_ladder=False
        self.b.motion.graph.return_value._wall_between.return_value=True
        self.assertFalse(self.blink())
        self.b.kb.tap.assert_not_called()

    def test_failed_landing(self):
        self.b.motion.wait_stable.return_value=self.st
        self.assertTrue(self.blink())
        self.assertGreater(self.b._blink_after,r.time.monotonic()+3)

    def test_release(self):
        self.b.kb.tap.side_effect=RuntimeError
        with self.assertRaises(RuntimeError):self.blink()
        self.b.kb.release.assert_called_with('right')

    def close(self,tracks,recoil=True):
        s=dict(shot(),ranged="gun")
        if recoil:s["recoil"]=dict(key="d",rx=130)
        return r.close_move(self.b,self.st,(100,900),tracks,s,self.stop)

    def test_spacing(self):
        t=[(1,-25,0)]
        self.assertFalse(self.close(t))
        self.assertTrue(self.close(t))
        self.b.motion.attack.assert_called_once_with('d','left')
        self.assertFalse(self.close(t))

    def test_sandwich(self):
        t=[(1,-25,0),(2,35,0)]
        for _ in range(3):self.assertFalse(self.close(t))
        self.st.x=850
        for _ in range(2):self.assertFalse(self.close(t[:1]))
        self.b.motion.attack.assert_not_called()

    def test_walk(self):
        t=[(1,27,0)]
        self.assertFalse(self.close(t,False))
        self.assertTrue(self.close(t,False))
        self.b.motion.walk_to_x.assert_called_once()

    def test_roles(self):
        for key in ['龙骑士','冰雷','火枪手（二转）']:
            from 界面组件.界面公共组件 import SKILL_PRESETS
            self.assertIsNone(r.primary(SKILL_PRESETS[key]))
        for name in ['火毒法师','火枪手']:
            u=Mock()
            u.vars={}
            u.skills=[dict(x) for x in next(v for k,v in PRESETS.items() if k.startswith(name))]
            with patch('主窗口与设置.技能设置.simpledialog.askstring',return_value="d"),patch('主窗口与设置.技能设置.simpledialog.askinteger',return_value=150):
                SkillsMixin._ranged_move(u)
            with patch.object(bot,'SKILLS',u.skills):
                if name=='火毒法师':
                    self.assertEqual(bot.teleport_skill(),dict(key="d",dist=150))
                else:
                    self.assertIsNone(bot.teleport_skill())
                    self.assertEqual(u.skills[0]["recoil"]["key"],"d")
            with patch('主窗口与设置.技能设置.simpledialog.askstring',return_value=""):
                SkillsMixin._ranged_move(u)
            self.assertEqual(len(u.skills),1)
            self.assertNotIn('recoil',u.skills[0])
