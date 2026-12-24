"""S7 固定日志、模块身份与站点时钟契约。"""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch, call

import 战斗与巡逻.核心运行 as core


class StationRecords(unittest.TestCase):
    def test_action_and_repeat(self):
        bot = NS(log=Mock())
        for action in ('等待', '等待', ''):
            core.Bot._set_patrol_action(bot, action, '原样')
        self.assertEqual(bot.log.call_args_list, [
            call('    巡逻状态：待机 → 等待（原样）'),
            call('    巡逻状态：等待 → 待机（原样）')])
        self.assertEqual(bot.patrol_single_status, '')

    def test_pause_and_resume(self):
        events = Mock()
        owner = NS(_gaps=events.gaps, journal=events.journal,
                   motion=NS(_fresh_player=lambda: {'predicted': True}))
        st = NS(ok=True, x=1, y=2)
        reason = '原目标暂失'
        with patch.object(core.control85, 'phase', events.phase), patch.object(core, 'log_throttled', events.log):
            for value in [reason, reason, None, None]:
                core.Bot._patrol_pause_log(owner, value, st, 3)
        self.assertEqual(events.mock_calls, [
            call.gaps.note(reason), call.phase(owner, '停手', reason),
            call.journal.event('无目标停手', reason=reason),
            call.log('patrol_pause_原目标暂失', '    巡逻停手：原目标暂失｜目标 P3｜位置 (1,2)｜主画面人物=推算', every=1.2),
            call.gaps.note(reason), call.phase(owner, '停手', reason),
            call.gaps.note(None), call.log('patrol_attack_resumed', '    巡逻恢复出手：P3 (1,2)，此前=原目标暂失', every=0.8),
            call.gaps.note(None)])
        self.assertIsNone(owner._patrol_pause_reason)

    def test_log_exception(self):
        problem = RuntimeError('fixture')
        owner = NS(log=Mock(side_effect=problem))
        with self.assertRaises(RuntimeError) as ctx:
            core.Bot._set_patrol_action(owner, '等待', 'fixture')
        self.assertIs(ctx.exception, problem)
        self.assertEqual(owner.patrol_single_status, '等待')

    def test_format(self):
        from 数据与分析 import 站点记录 as records
        self.assertEqual(records.pause('R', 2, NS(ok=False), None),
                         '    巡逻停手：R｜目标 P2｜位置 小地图未定位｜主画面人物=无新结果')
        self.assertEqual(records.tour(2, NS(x=3,y=4), [], ''),
                         '  📸 巡图 P2：位置 (3,4)，画面上的掉落物 没有')
        self.assertTrue(records.tour(1, NS(x=0,y=0), list('123456789'), 'p').endswith('8…　截图：p'))

    def test_api(self):
        owner, route, ids, result = object(), [], [], object()
        for mod, name, method, args, extra in [
                (core.loot_follow85, 'legacy_loot_skip', '_loot_skip', (route,), (route,)),
                (core.loot_follow85, 'legacy_loot_order', '_loot_order', (route,ids), (route,ids)),
                (core.loot_follow85, 'run', '_loot_route', (), ()),
                (core.control85, 'dispatch', 'platform_cycle', (), ('platform',))]:
            with patch.object(mod, name, return_value=result) as cb:
                self.assertIs(getattr(core.Bot, method)(owner, *args), result)
                cb.assert_called_once_with(owner, core, *extra)
                self.assertIs(cb.call_args.args[1], core)
                self.assertIs(cb.call_args.args[1].STOP_EVENT, core.STOP_EVENT)

    def test_subtask_error(self):
        problem = core.StopBot()
        with patch.object(core.loot_follow85, 'run', side_effect=problem):
            with self.assertRaises(core.StopBot) as ctx:
                core.Bot._loot_route(object())
        self.assertIs(ctx.exception, problem)

    def test_wait(self):
        from 战斗与巡逻.站点等待 import wait_timed
        events = []
        now = [0.]
        def sleep(dt):
            events.append(('sleep', dt))
            now[0] += dt
        def read():
            events.append('read')
            return NS(ok=True, on_ladder=False, pid=1)
        clock = NS(monotonic=lambda: now[0], sleep=sleep)
        self.assertIsNone(wait_timed(1, .1, clock, read, lambda: events.append('due')))
        self.assertEqual(events, ['read', 'due', ('sleep', .05)] * 2)

    def test_wait_error_cleanup(self):
        problem = core.StopBot()
        owner = NS(_release_patrol_attack=Mock(), patrol_attack_sample=3,
                   _fight_station=Mock(side_effect=problem))
        with self.assertRaises(core.StopBot) as ctx:
            core.Bot.fight_station(owner, 1, 2)
        self.assertIs(ctx.exception, problem)
        owner._release_patrol_attack.assert_called_once_with()
        self.assertIsNone(owner.patrol_attack_sample)
