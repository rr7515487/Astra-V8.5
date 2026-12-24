
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import MagicMock,patch
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav

class FirstEdge(unittest.TestCase):
    def replay(self,kind,seconds):
        m=object.__new__(bot.Motion)
        m.per=NS()
        m._learn_edge=MagicMock()
        m.kb=NS(dry=False)
        m.log=MagicMock()
        m.journal=MagicMock(valid=True)
        g=MagicMock()
        g.plat={5:True}
        m.graph=lambda md:g
        m._route_hook=lambda st:False
        rope=kind=="grab"
        e=nav.Edge(kind,('P',1),('L',4) if rope else ('P',5),1,414,'up' if rope else 'right')
        m._patrol_route_plan=lambda *args:([e],None)
        def state(pid):
            return NS(ok=True,pid=pid,platform=NS(id=pid) if pid else None,ladder=None if pid else NS(id=4),x=410,y=2078,hp=1,on_ladder=not pid)
        m.read=MagicMock(side_effect=[state(1),state(None if rope else 5)])
        clock=[100.]
        def run(*args):
            m._nav_takeoff=(380,2159)
            clock[0]+=seconds
        m.run_edge=run
        with patch.multiple(bot,MODE='platform',PATROL_STYLE='full'),patch.object(bot.time,'monotonic',side_effect=lambda:clock[0]),patch.object(bot.astra_terrain,'record'):
            m._navigate(NS(id=101030404,platforms=[]),5,1)
        if seconds<20:
            g.record.assert_called_once_with(e,seconds,True,410)
        else:g.record.assert_not_called()
        self.assertEqual(m.journal.learn.add.call_count,int(not rope and seconds<20))

    def test_first_grab(self):self.replay('grab',2)
    def test_first_cross(self):self.replay('jump_across',3)
    def test_slow_cross(self):self.replay('jump_across',21)

