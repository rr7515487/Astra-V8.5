
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
import 战斗与巡逻.核心运行 as bot

class ZeroHold(unittest.TestCase):
    def test_custom(self):
        for name in ('双弹射击','自定义'):
            for cd,wait,expected in [(0,0,True),('0','0',True),(1,0,False),(0,.65,False),(0,None,False)]:
                self.assertEqual(bot.patrol_can_hold(dict(name=name,key='a',cd=cd,wait=wait)),expected)
        self.assertFalse(bot.patrol_can_hold(dict(key='',cd=0,wait=0)))
