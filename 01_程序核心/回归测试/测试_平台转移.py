"""Offline-only dynamic transfer tests. No game, network or key injection."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from unittest import TestCase
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,地图与寻路.平台转移 as t
import 回归测试.测试_路线编辑中心 as ui

class Dynamic(TestCase):
    @classmethod
    def setUpClass(cls):
        m=bot.MapData('地图库/101030404.json')
        cls.g=nav.NavGraph(m,bot.physics(m))
    def drop(self,x):
        return self.g.path(('P',24),13,x,prefer_safe_transfers=True,dynamic85=({},60,8))[0]
    def test_second_band(self):
        e=self.drop(1200)
        self.assertEqual(e.extra['drop85'][0],1200)
        self.assertNotIn('drop85',self.g.path(('P',24),13,1200)[0].extra)
        self.assertGreater(abs(t.nearest(self.g,e,1200,[1200])[0]-1200),24)
        self.assertFalse(self.g.can_drop_at(e,1047))
    def test_execute(self):
        m=Mock()
        m._bad_drop={}
        m._drops60={}
        st=NS(pid=24,x=1200,x_raw=1200,ok=True,scroll_trusted=True,on_ladder=False)
        m._game_focused.return_value=True
        m.read.return_value=st
        with patch.object(bot.time,'sleep'):
            bot.Motion.run_edge(m,self.g,self.drop(1200),st)
            m.walk_to_x.assert_not_called()
            m.down_jump.assert_called_once()
            m._game_focused.return_value=False
            bot.Motion.run_edge(m,self.g,self.drop(1200),st)
            m.down_jump.assert_called_once()
            m._game_focused.return_value=True
            m.read.return_value=NS(**dict(vars(st),x_raw=1047))
            bot.Motion.run_edge(m,self.g,self.drop(1200),st)
            m.down_jump.assert_called_once()
    def test_evidence(self):
        s=None
        for time in [1,1.15,1.32,1.5]:
            s,leave=t.sparse(s,time,time+.05,True)
        self.assertTrue(leave)
        self.assertEqual(t.sparse(s,1.5,2,True),(None,False))
        self.assertEqual(t.sparse(s,1.55,1.6,False),(None,False))
    def test_coverage(self):
        from 回归测试.测试_巡图拾取 import Sim
        for mode in ('智能跟随','严格按表','动态规划'):
            sim=Sim()
            sim.api.LOOT_POLICY85=mode
            old=sim.go_to_platform
            flags=[]
            def go(md,p):
                flags.append(sim.dynamic_loot85)
                return old(md,p)
            sim.go_to_platform=go
            result=sim.run()
            self.assertEqual(len(result['done']),6)
            self.assertFalse(result['missed'])
            self.assertFalse(sim.dynamic_loot85)
            self.assertTrue(flags and all(v==(mode!='严格按表') for v in flags))

class Layer(TestCase):
    setUp=ui.CenterTests.setUp
    tearDown=ui.CenterTests.tearDown
    sample=ui.CenterTests.sample
    def test_toggle(self):
        e=self.sample()
        # Withdrawn Tk widgets report 1x1. Render the real preview at a desktop size.
        e.canvas.winfo_width=lambda:900
        e.canvas.winfo_height=lambda:600
        layer=e.layers85.fields['可下跳区域（橙色带）']
        with patch.object(t,'overlay',wraps=t.overlay) as draw:
            for i in (0,1):
                e.selector.current(i)
                e.change_source()
                layer.set(True)
                e.layers85.change()
                self.assertTrue(draw.called)
                layer.set(False)
                draw.reset_mock()
                e.layers85.change()
                draw.assert_not_called()
        self.client.save_config.assert_not_called()

