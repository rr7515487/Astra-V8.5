
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,tempfile
from types import SimpleNamespace as NS
from unittest.mock import Mock
import 战斗与巡逻.巡逻基准 as patrol_bench
class V25(unittest.TestCase):
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            r=patrol_bench.Report(1,d)
            r.add('P1',True,1,'')
            r.add('P1',False,3,'过期')
            r.save()
            s=r.path.read_text(encoding='utf8')
            self.assertIn('50.0%,2.0,过期×1',s)
    def test_invalid_route(self):
        b=Mock()
        b.md.id=1
        patrol_bench.run(b,NS(FULL_PATROL_ROUTES={}))
        b.motion.go_to_platform.assert_not_called()
    def test_chord(self):
        import 连接与构建.游戏机代理 as agent
        a=agent.Agent.__new__(agent.Agent)
        a.kb=Mock(down=set())
        a.stats={'keys':0}
        a.manual_direction=Mock(return_value=False)
        h=dict(cmd='key',op='chord',direction='down',key='alt',hold=.12)
        self.assertTrue(a.handle(h,b'')[0]['ok'])
        a.kb.press.assert_called_once_with('down')
        a.kb.tap.assert_called_once_with('alt',.12)
        a.manual_direction.return_value=True
        self.assertTrue(a.handle(dict(h,takeover=True),b'')[0]['manual'])
        self.assertEqual(a.kb.tap.call_count,1)
        self.assertFalse(a.handle(dict(h,direction='bad'),b'')[0]['ok'])
    def test_transfer(self):
        from 地图与寻路.导航扩展 import Transfer
        t=Transfer(1,2)
        s=NS(ok=True,pid=3,on_ladder=False)
        for x in [1,1.03,1.03]:
            self.assertEqual(t.tick(1.05,x,s),'wait')
        self.assertEqual(t.tick(1.1,1.09,s),'land')
        self.assertEqual(t.tick(1.4,1.2,s),'timeout')
        t=Transfer(1,3)
        self.assertEqual(t.tick(1.1,1.1,s),'wait')
        self.assertEqual(t.tick(1.26,1.26,s),'same')
    def test_velocity(self):
        import 地图与寻路.导航扩展 as nav25
        self.assertEqual(nav25.velocity(120,-1,.02,155),-30)
        self.assertEqual(nav25.velocity(120,-1,0,155),120)
    def test_edge(self):
        import 地图与寻路.导航扩展 as nav25
        p=NS(x_min=50,x_max=90)
        self.assertEqual(nav25.tolerance(None,p,16),5)
        self.assertEqual(nav25.runup(p,5),60)
    def test_anchor(self):
        from 地图与寻路.导航扩展 import anchor
        p=NS(x=102,id=3)
        a,x=anchor(None,1,100,p,2,16)
        self.assertIsNone(x)
        self.assertIsNone(anchor(a,1,100,p,2,16)[1])
        self.assertEqual(anchor(a,1.1,106,p,2,16)[1],104)
        self.assertIsNone(anchor(a,1.1,160,p,2,16)[1])
    def test_density(self):
        from 地图与寻路.导航扩展 import Density,crowded
        d=Density()
        for i in range(90):self.assertFalse(d.leave(i*.2,5,True,True))
        for i in range(5):self.assertFalse(d.leave(20+i*.25,1,True,False))
        self.assertTrue(d.leave(21.2,1,True,True))
        self.assertFalse(d.leave(22,1,False,True))
        self.assertFalse(d.leave(23,1,True,True))
        md=NS(find_platform=lambda *a:NS(id=2))
        f=[(i,[(0,0)]*3) for i in (1,1.2)]
        self.assertTrue(crowded(md,f,2,1.3))
        self.assertFalse(crowded(md,f,2,2.3))
    def test_preview(self):
        import threading,time
        from 主窗口与设置.画面预览 import ViewMixin
        v=ViewMixin()
        v.latest_lock=threading.Lock()
        v._view_opt=dict(visible=True,fps=30)
        v._preview_event=threading.Event()
        v.latest=(object(),None)
        v._compose=Mock(side_effect=lambda o:dict(img=1))
        v._closing=False
        t=threading.Thread(target=v._render_loop,daemon=True)
        t.start()
        try:
            time.sleep(.08)
            self.assertEqual(v._compose.call_count,1)
            v.latest=(object(),None)
            v._preview_event.set()
            time.sleep(.08)
            self.assertEqual(v._compose.call_count,2)
        finally:
            v._closing=True
            v._preview_event.set()
            t.join(1)
    def test_route_order(self):
        from 回归测试.测试_全图路线驻留 import TimerTests
        x=TimerTests()
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.ns.update(DENSITY_ORDER=True,FULL_PATROL_ROUTES={x.key:[2,1]},FULL_PATROL_DWELLS={})
        seen=[]
        x.run.fight_station=lambda pid,*a,**k:seen.append((pid,x.run._density_next)) or 0
        for i in range(2):x.ns["full_patrol_cycle"](x.run)
        self.assertEqual(seen,[(2,1),(1,2)])
        self.assertIsNone(x.run._density_next)
