
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from 战斗与巡逻.稳定性 import Watch

class Test72(unittest.TestCase):
    def test_watch(self):
        w=Watch()
        for t in range(11):idle=w.tick(1,t,True,None)
        self.assertTrue(idle and w.due(t))
        self.assertFalse(w.due(t+1))
        self.assertFalse(w.tick(1,11,True,10.9))
        self.assertFalse(w.tick(1,25,True,None))
        self.assertFalse(w.tick(1,26,False,None))

    def test_probe(self):
        from types import SimpleNamespace as NS
        w=Watch()
        p=NS(mem={i:NS(count=-1,retry=0) for i in (1,2,3)},aux63={2},
             confirmed_empty=set(),visible=set(),back64=lambda i,j:3,left64=None)
        probe=lambda:w.probe(p,1,20,lambda i:5)
        self.assertEqual(probe(),3)
        p.left64=10
        self.assertIsNone(probe())
        p.left64=None
        w.visits[3]=19
        self.assertIsNone(probe())

    def test_short(self):
        import numpy as np
        from types import SimpleNamespace as NS
        from 视觉识别.目标身份 import Identity
        tag=np.random.default_rng(1).integers(0,255,(35,83),dtype=np.uint8)
        loc=NS(tag=NS(gray=tag),_from_tag=lambda *a:((100,100),(100,65),a))
        frame=np.zeros((240,320,3),np.uint8)
        frame[110:145,60:143]=tag[:,:,None]
        st=NS(ok=True,pid=1,on_ladder=False,x=100,y=100)
        md=NS(center_x=0,center_y=0,world_w=500,world_h=500)
        obj=Identity()
        read=lambda t:obj.resolve(frame,None,loc,st,md,t,dict(found=False),False)["found"]
        self.assertFalse(read(1))
        self.assertTrue(read(1.1))
        frame[110:145,180:263]=tag[:,:,None]
        self.assertFalse(read(1.2))

    def test_decay(self):
        import 地图与寻路.寻路层 as nav,time
        from types import SimpleNamespace as NS
        g=nav.NavGraph.__new__(nav.NavGraph)
        e=NS(kind="grab",x=None)
        g.samples={}
        g.record(e,2,False,None)
        self.assertGreater(g.extra_seconds(e),0)
        g.recorded72[str(e)]-=100
        self.assertEqual(g.extra_seconds(e),0)

    def test_center(self):
        from 视觉识别.神圣祈祷识别 import Zone
        from types import SimpleNamespace as NS
        z=Zone(300,0,300,200)
        p=NS(x_min=0,x_max=600,surface_y_at=lambda x:0)
        st=NS(ok=True,on_ladder=False,x=70,y=0,platform=p)
        self.assertTrue(z.inside(st))
        self.assertFalse(z.settled(st,32))
        st.x=310
        self.assertTrue(z.settled(st,32))

    def test_ocr(self):
        from 地图与寻路.移动分析 import MapCheck
        for name in ("东部岩山V教","东部岩山Ⅴ建","东部岩山VI"):
            c=MapCheck()
            for t in range(4):warn=c.update(("a",1),"东部岩山Ⅴ",name,t,t)
            self.assertEqual(bool(warn),name.endswith("VI"))

    def test_quality(self):
        from types import SimpleNamespace as NS
        from 战斗与巡逻.稳定性 import sample_role
        s=NS(quality={},b=NS())
        for t,pred in [(1,True),(1,True),(2,False),(5,False)]:
            sample_role(s,NS(_direct_player_frame=(t,None,dict(found=True,predicted=pred))),t if t!=5 else 6,"观察",.1)
        self.assertEqual((s.quality["人物确认"],s.quality["人物帧"]),(1,2))
        self.assertEqual(s.quality["观察·缺少新人物帧"],.1)

    def test_displaced(self):
        from unittest.mock import Mock,patch
        import 战斗与巡逻.核心运行 as bot
        b=Mock(_travel60={},journal=None,flower_seen=False,flower_got=None,flower_retry=0,
               _flower_fail=0,_flower_pause_until=0,stats={"flower":0})
        b.flower_left.return_value=None
        b._flower_zone.return_value.settled.return_value=False
        b._reach_flower.return_value=True
        with patch.multiple(bot,MODE="platform",PATROL_STYLE="full",FLOWER_RANGE=True,
                            FLOWER_POINT={"p":1,"x":1},record_event=Mock(),STOP_EVENT=__import__("threading").Event()):
            self.assertFalse(bot.Bot.go_flower(b))
        self.assertEqual(b.stats["flower"],0)
        self.assertEqual(b._reach_flower.call_count,3)
        self.assertFalse(b.motion.looting)

    def test_bridge(self):
        from types import SimpleNamespace as NS
        from 战斗与巡逻.稳定性 import sample_role
        s=NS(quality={},b=NS())
        sample_role(s,NS(_direct_player_frame=(1,None,dict(found=True,source="cv_bridge"))),1,"观察",.1)
        self.assertEqual(s.quality["人物确认"],0)
