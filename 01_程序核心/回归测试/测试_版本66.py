
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
import numpy as np
from 配置与维护.异常恢复 import Recovery
from 视觉识别.人物定位 import PlayerLocator

class Cases(unittest.TestCase):
    def test_reacquire(self):
        r=Recovery()
        self.assertFalse(r.stalled(0,False))
        self.assertTrue(r.stalled(3,False))
        self.assertFalse(r.stalled(4,False))
        self.assertFalse(r.stalled(6,True))
        self.assertFalse(r.stalled(7,False))
    def test_name(self):
        md=N(center_x=150,center_y=130,world_w=320,world_h=220)
        s=N(x=0,y=0,ok=True,pid=1,on_ladder=False)
        r=Recovery()
        a=np.zeros((220,320,3),np.uint8)
        tag=np.random.default_rng(6).integers(0,255,(60,75),dtype=np.uint8)
        loc=N(tag=N(gray=tag),_from_tag=PlayerLocator._from_tag.__get__(N()))
        a[130:148,129:171]=tag[:18,16:58,None]
        check=lambda t:r.check(a,s,md,loc,t)
        self.assertIsNone(check(1))
        self.assertIsNone(check(1))
        self.assertTrue(check(1.1))
        a[130:148,181:223]=tag[:18,16:58,None]
        self.assertFalse(check(1.2))
        s.scroll_trusted=False
        self.assertFalse(check(1.3))

    def test_memory(self):
        from 战斗与巡逻.智能巡逻 import Planner
        p=N(id=1)
        md=N(platforms=[p],find_platform=lambda *a:p)
        plan=Planner(md,[1],0)
        m=N(route_station_empty=lambda p:False)
        m._route_frames=[(t,1,1,(),0,0,hits) for t,hits in [(1,[(0,1)]),(1.2,[]),(1.4,[(1,1)])]]
        self.assertTrue(plan.observe(m,1.5,100))
        self.assertEqual(plan.mem[1].count,1)
        plan.confirmed_empty.add(1)
        self.assertFalse(plan.observe(m,2.5,100))
        self.assertFalse(plan.visible or plan.confirmed_empty)

    def test_review(self):
        from 战斗与巡逻.智能巡逻 import review66 as r
        self.assertIn('画面不足',r(False,False,True,True,0,.1))
        self.assertIn('继续',r(True,False,True,False,0,.1))
        self.assertIn('暂失',r(True,False,False,False,0,.1))
        self.assertIsNone(r(True,False,False,False,0,.6))
        self.assertIsNone(r(True,False,False,True,0,.2))

    def test_map(self):
        from 回归测试.测试_发布检查 import Sky
        s=Sky()
        s.setUp()
        p=s.plan
        cost=lambda i:p.route_cost(s.g,('P',1),i,920,10,frozenset())
        self.assertLess(cost(7),cost(6))
        p.mem[1].update(10,[],120)
        for i in (6,7):p.mem[i].update(10,[1,2,3,4],120)
        self.assertEqual(p.choose(1,10.1,cost),7)
        p.left64=8
        self.assertEqual(p.choose(1,10.2,cost),1)
        self.assertEqual(p.reject66[7],'接花余量不足')
        p.left64=None
        self.assertEqual(p.choose(1,13,cost),1)
        self.assertIn('新鲜',p.reject66[7])

    def test_idle(self):
        from 配置与维护.异常恢复 import Idle
        st=N(ok=True,on_ladder=False,x=5,y=5,pid=1)
        idle=Idle()
        self.assertFalse(idle.due(st,0,False))
        self.assertTrue(idle.due(st,3,False))
        self.assertFalse(idle.due(st,6,True))
        self.assertFalse(idle.due(st,8,False))
        st.x=18
        self.assertFalse(idle.due(st,11,False))
