
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS

import 战斗与巡逻.核心运行 as bot
import 地图与寻路.寻路层 as nav


class PatrolRouteRecovery(unittest.TestCase):
    def setUp(self):
        self.md = bot.MapData('地图库/102040001.json')
        self.g = nav.NavGraph(self.md, bot.physics(self.md,preview=(133,123)))
        self.start = ('P', 4)

    def plan(self, blocked, now):
        return bot.Motion._patrol_route_plan(self.g, self.start, 9, -1400, blocked, now)

    def test_p4_p9_uses_other_rope_when_l2_unavailable(self):
        blocked = {str(e): 45.0 for es in self.g.edges.values() for e in es if e.to == ('L', 2)}
        path, reopen_at = self.plan(blocked, 10)
        self.assertIsNone(reopen_at)
        self.assertTrue(any(e.to == ('L', 3) for e in path))
        self.assertFalse(any(str(e) in blocked for e in path))

    def test_relevant_expiry_reopens_route_not_unrelated_timer(self):
        blocked = {str(e): 45.0 for e in self.g.edges[self.start]}
        blocked['other edge'] = 12.0
        self.assertEqual(self.plan(blocked, 11), (None, 45.0))
        self.assertEqual(self.plan(blocked, 13), (None, 45.0))
        self.assertNotIn('other edge', blocked)
        path, reopen_at = self.plan(blocked, 45)
        self.assertIsNone(reopen_at)
        self.assertEqual(path[-1].to, ('P', 9))

    def test_p4_p10_reopens_only_expired_segments_during_same_navigation(self):
        deadlines = [(4, ('P', 7), 50), (7, ('L', 3), 52), (4, ('P', 8), 89),
                     (6, ('P', 8), 90), (4, ('P', 6), 100)]
        blocked = {str(next(e for e in self.g.edges[('P', src)] if e.to == dst)): t
                   for src, dst, t in deadlines}
        x = -1640
        self.assertFalse(self.g.path(self.start, 10, x, blocked_edges=blocked,
                                     prefer_safe_transfers=True))
        path, reopen_at = bot.Motion._patrol_route_plan(self.g, self.start, 10, x, blocked, 55)
        self.assertIsNone(reopen_at)
        self.assertEqual([e.to for e in path], [('P', 7), ('L', 3), ('P', 10)])
        self.assertEqual(sorted(blocked.values()), [89, 90, 100])

    def test_real_missing_connection_does_not_look_temporary(self):
        self.g.edges[self.start] = []
        self.assertEqual(self.plan({'other edge': 12.0}, 10), (None, None))

    def run_blocked_motion(self, deadline, check_wait=False):
        motion = Mock()
        motion.graph.return_value = self.g
        motion._full_nav_map = str(self.md.id)
        motion._full_nav_blocked = {str(e): deadline for e in self.g.edges[self.start]}
        motion._patrol_route_plan = bot.Motion._patrol_route_plan
        motion._route_hook.return_value = False
        s = NS(ok=True, pid=4, x=-1400, platform=NS(id=4), ladder=None)
        dest = NS(ok=True, pid=9, platform=NS(id=9), ladder=None)
        motion.read.side_effect = [s, dest]
        with patch.multiple(bot, MODE='platform', PATROL_STYLE='full'), \
                patch.object(bot.time, 'monotonic', return_value=10), \
                patch.object(bot.astra_checks, 'warn') as warn:
            reached = bot.Motion._navigate(motion, self.md, 9, max_steps=1)
        self.assertEqual(reached, check_wait)
        warn.assert_not_called()
        motion.kb.release_all.assert_called_once()
        motion.run_edge.assert_not_called()
        self.assertEqual(motion.wait_watch.call_count, int(check_wait))

    def test_long_cooldown_skips_without_false_popup(self):
        self.run_blocked_motion(45)

    def test_short_cooldown_yields_safely_and_rechecks_position(self):
        self.run_blocked_motion(11, check_wait=True)

    def test_normal_jump_on_both_sides(self):
        with patch.object(bot,'SPEED_BONUS',0):
            g=nav.NavGraph(self.md,bot.physics(self.md,preview=(100,100)))
        for goal,ladder in [(9,2),(10,3)]:
            path,wait=bot.Motion._patrol_route_plan(g,self.start,goal,-1400,{},10)
            self.assertIsNone(wait)
            self.assertTrue(path)
            self.assertTrue(any(e.to==('L',ladder) for e in path))
            self.assertTrue(path[0].extra.get('vertical_only'))
            self.assertFalse(path[0].extra.get('toward'))
        self.assertFalse(g.path(self.start,9))

    def test_preview_keeps_active_physics(self):
        with patch.multiple(bot,SPEED_PCT=133,JUMP_PCT=123):
            bot.physics_text(preview=(100,100))
            self.assertEqual((bot.SPEED_PCT,bot.JUMP_PCT),(133,123))
