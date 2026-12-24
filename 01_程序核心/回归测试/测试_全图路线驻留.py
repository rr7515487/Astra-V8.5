"""无界面离线测试：仅编译选中的定义，不导入桌面入口或读取运行配置。"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import ast
import sys
import json
from pathlib import Path
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import Mock, MagicMock
from 战斗与巡逻.巡逻证据 import WallReacquire

ROOT = Path(__file__).resolve().parent.parent


def definitions(file, names, scope):
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8-sig"))
    funcs = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(funcs) == len(names)
    exec(compile(ast.Module(body=funcs, type_ignores=[]), file, "exec"), scope)


def station_definitions(file, names, scope):
    """第二条路径按模块与 Bot 方法的实际归属装载，不执行模块顶层代码。"""
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8-sig"))
    bot, = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Bot"]
    methods = {"fight_station", "_fight_station", "_full_patrol_join_index", "full_patrol_cycle"}
    assert len(names) == 11 and methods <= names
    for body, wanted in ((tree.body, names - methods), (bot.body, methods)):
        funcs = [n for n in body if isinstance(n, ast.FunctionDef) and n.name in wanted]
        assert len(funcs) == len(wanted) and {f.name for f in funcs} == wanted
        exec(compile(ast.Module(body=funcs, type_ignores=[]), file, "exec"), scope)


class TimerTests(unittest.TestCase):
    load_station = staticmethod(definitions)

    def setUp(self):
        self.clock = 10.0

        def tick(delay):
            self.clock += delay
            if self.clock > 13:
                raise AssertionError("timer did not stop")

        self.now = lambda: self.clock
        self.ns = dict(time=Obj(time=self.now, monotonic=self.now, sleep=tick),
                       evidence=Obj(EmptyWindow=lambda: Obj(update=lambda *_: True), Gaps=Mock,
                                    WallReacquire=WallReacquire),
                       MODE="platform", PATROL_STYLE="full", SKILLS=[], AMMO_ENABLED=False,
                       SWEEP_REST_CONFIRMED_EMPTY=True, REMOTE_HOST="",
                       PATROL_STAY_MAX=25, WALK_SAFE_MARGIN=10, CAST_EDGE_SAFE=10,
                       KEY_SKILL2=None, ATTACK_RANGE_X=100, patrol_single_skill=lambda: None,
                       patrol_target_pid=lambda: None, physics=lambda: {"walk": 100},
                       is_short=lambda p: True, messagebox=Mock(), simpledialog=Mock(),
                       tk=Obj(END="end"))
        # 落点判断直接借用 setUp，非子类调用仍走原装载路径。
        load = getattr(type(self), "load_station", definitions)
        load("战斗与巡逻/核心运行.py", {"full_stop_times", "full_patrol_cycle", "fight_station",
                                "_fight_station", "_station_edge", "_station_cast", "_station_sweep",
                                "_station_chase", "_station_without_detector", "_full_patrol_join_index", "sweep_can_rest"}, self.ns)
        names = {"_full_route_times", "_full_route_dump_times", "_full_route_set_time",
                 "_full_route_edit", "_full_route_add", "_full_route_drag_end", "_full_route_refresh"}
        definitions("主窗口与设置/模式设置.py", names, self.ns)
        self.key = "102040001"
        platforms = [Obj(id=i, center_x=100, x_min=70, x_max=130) for i in (1, 2)]
        self.md = Obj(id=int(self.key), platforms=platforms, mobs=[])
        self.st = Obj(pid=2, platform=platforms[1], ok=True, on_ladder=False, x=100)
        motion = Obj(read=lambda: self.st, mobs_rel=lambda: [], scan_tracks=lambda st: [],
                     route_station_empty=lambda *_: True, go_to_platform=Mock(return_value=True))
        self.run = Obj(md=self.md, motion=motion, log=Mock(), potions=Mock(), buffs=Mock(),
                       flower_due=lambda: False, _release_patrol_attack=Mock(), _patrol_pause_log=Mock(),
                       _full_patrol_clear_travel=Mock(), _same_platform_tracks=lambda _, xs: xs, stats={"rounds": 0})
        self.run._fight_station = self.ns["_fight_station"].__get__(self.run)
        self.run._full_patrol_join_index = self.ns["_full_patrol_join_index"].__get__(self.run)
        self.ui = Obj(md=self.md, full_patrol_routes={self.key: [1, 2, 1]}, full_patrol_dwells={},
                      full_route_list=Mock(), full_route_platform=MagicMock(), full_route_hint=Mock(),
                      _full_route_draw=Mock(), root=None)
        for name in names:
            setattr(self.ui, name, self.ns[name].__get__(self.ui))
        # 仅恢复替换的两个模块，保留用例运行期间首次加载的 NumPy 等依赖。
        for name, stub in (("战斗与巡逻.巡逻定位", Obj(unseen=lambda *_: [])),
                           ("战斗与巡逻.远程巡逻", Obj(primary=lambda _: None))):
            if name in sys.modules:
                self.addCleanup(sys.modules.__setitem__, name, sys.modules[name])
            else:
                self.addCleanup(sys.modules.pop, name, None)
            sys.modules[name] = stub

    def edit(self, i, value):
        self.ui.full_route_list.curselection.return_value = (i,)
        self.ns["simpledialog"].askstring.return_value = value
        self.ui._full_route_set_time()

    def test_dialog_persistence_cancel_clear(self):
        self.edit(0, "1.5")
        self.edit(1, "2")
        self.edit(2, "3")
        for bad in ("0", "nan", "-3", "9999", "inf", "xyz", None):
            self.edit(0, bad)
        self.assertEqual(self.ns["messagebox"].showerror.call_count, 6)
        saved = json.loads(json.dumps(self.ui._full_route_dump_times()))
        get = self.ns["full_stop_times"]
        self.assertEqual(get(saved, self.key, [1, 2, 1]), [1.5, 2, 3])
        self.assertEqual(get(saved, self.key, [1, 1, 2]), [None] * 3)
        self.assertEqual(get(saved, "other", [1, 2, 1]), [None] * 3)
        self.assertEqual(get(None, self.key, [1, 2]), [None, None])
        for i in range(3):
            self.edit(i, " ")
        self.assertEqual(self.ui._full_route_dump_times(), {})

    def test_reorder_delete_add(self):
        self.edit(0, "1")
        self.edit(1, "2")
        self.edit(2, "3")
        self.ui._full_route_edit(-1)
        self.assertEqual(self.ui.full_patrol_dwells[self.key], [1, 3, 2])
        self.ui._full_route_drag = 1
        self.ui.full_route_list.nearest.return_value = 0
        self.ui._full_route_drag_end(Obj(y=1))
        self.ui.full_route_list.curselection.return_value = (2,)
        self.ui._full_route_edit(0)
        self.ui._full_route_add(pid=2)
        self.assertEqual(self.ui.full_patrol_dwells[self.key], [3, 1, None])
        self.assertEqual(self.ui.full_patrol_routes[self.key], [1, 1, 2])

    def test_join_rotate_and_wrap(self):
        for i, seconds in enumerate(("5", "6", "7")):
            self.edit(i, seconds)
        self.ns.update(FULL_PATROL_ROUTES=self.ui.full_patrol_routes,
                       FULL_PATROL_DWELLS=self.ui._full_route_dump_times())
        self.run.fight_station = Mock(return_value=0)
        for _ in range(3):
            self.ns["full_patrol_cycle"](self.run)
        self.assertEqual([(c.args[0], c.kwargs["station_seconds"])
                          for c in self.run.fight_station.call_args_list], [(2, 6), (1, 7), (1, 5)])
        self.assertEqual(self.run.stats["rounds"], 1)

    def test_old_cycle_keeps_default_closure(self):
        self.ns.update(FULL_PATROL_ROUTES=self.ui.full_patrol_routes, FULL_PATROL_DWELLS={})
        self.run.fight_station = Mock(return_value=0)
        self.ns["full_patrol_cycle"](self.run)
        self.assertEqual(self.run._full_patrol_route, [2, 1])
        self.run.fight_station.assert_called_once_with(2, 100, dwell=0, stay_max=6.0)

    def station(self, seconds, travel=False):
        self.ns["fight_station"](self.run, 2, 100, dwell=0, stay_max=.5,
                                 station_seconds=seconds, travel_clear=travel)

    def test_empty_timed_and_legacy(self):
        self.station(None)
        self.assertEqual(self.clock, 10)
        self.station(.5)
        self.assertAlmostEqual(self.clock, 10.5, delta=.051)
        self.run._release_patrol_attack.assert_called()

    def test_no_station_extensions_even_when_busy(self):
        def read():
            self.ns["time"].sleep(.1)
            return self.st
        self.run.motion.read = read
        self.run.motion.scan_tracks = lambda st: [(1, 10, 10)]
        self.run.pick_attack = lambda _: None
        self.run._platform_sweep_target = lambda *_: None
        self.ns.update(PATROL_APPROACH=False)
        self.station(.5)
        self.assertAlmostEqual(self.clock, 10.5, delta=.22)

    def test_no_template_wait_no_actions(self):
        self.run.motion.mobs_rel = lambda: None
        self.station(.5)
        self.assertAlmostEqual(self.clock, 10.5, delta=.051)

    def test_interrupt_and_travel_use_old_exit(self):
        self.station(.5, travel=True)
        self.assertEqual(self.clock, 10)
        self.run.flower_due = lambda: self.clock >= 10.2
        self.station(1)
        self.assertLess(self.clock, 10.3)
        self.run.flower_due = lambda: False
        self.st.on_ladder = True
        self.station(1)
        self.assertLess(self.clock, 10.3)


class ScopedTimerTests(TimerTests):
    """用相同的时钟和断言再跑一遍分层装载路径。"""
    load_station = staticmethod(station_definitions)


if __name__ == "__main__":
    unittest.main()
