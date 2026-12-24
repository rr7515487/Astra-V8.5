
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from unittest import TestCase
from unittest.mock import Mock
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot, 主窗口与设置.模式设置 as app_modes, 地图与寻路.寻路层 as nav

class Worksite(TestCase):
    def test_loop(self):
        md=bot.MapData('地图库/102040001.json')
        from 战斗与巡逻.巡逻分层 import layers_for,compile_loop
        graph=nav.NavGraph(md,bot.physics(),bot.EXIT_ABOVE)
        route,times=compile_loop([(ids,t) for _,ids,_,on,t in layers_for(md) if on],graph)
        ui=NS(full_patrol_routes={str(md.id):route}, full_patrol_dwells={str(md.id):times})
        key=str(md.id)
        self.assertEqual(route,[9,10,4])
        self.assertEqual(bot.full_stop_times(app_modes.ModesMixin._full_route_dump_times(ui),key,route),[15,15,30])
        graph=nav.NavGraph(md,bot.physics(),bot.EXIT_ABOVE)
        for a,b in [(9,10),(10,4),(4,9),(9,13),(10,13),(4,13)]:
            self.assertTrue(graph.path(('P',a),b))

    def _visit(self, floors):
        b=object.__new__(bot.Bot)
        b.md=NS(atlas85=True,flower85=False)
        b.motion,b.kb,b.log=Mock(),Mock(),Mock()
        b.motion.read.side_effect=[NS(ok=True,on_ladder=False,platform=True,pid=p,x=-1291) for p in floors]
        result=b._reach_flower(dict(p=13,x=-1291))
        self.assertFalse(b.md.flower85)
        return b,result

    def test_same_x_wrong_floor(self):
        b,ok=self._visit((4,13))
        self.assertIs(ok,True)
        b.motion.go_to_platform.assert_called_once_with(b.md,13)

    def test_same_x_still_wrong(self):
        b,ok=self._visit((4,4,4,4))
        self.assertIs(ok,False)
        self.assertEqual(b.motion.go_to_platform.call_count,2)
