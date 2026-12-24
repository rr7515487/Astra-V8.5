
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest, json, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
import 地图与寻路.移动边界 as flow85, 战斗与巡逻.巡逻定位 as patrol_position, 战斗与巡逻.智能巡逻 as smart_patrol, 数据与分析.录像分析 as movie65, 战斗与巡逻.稳定性 as stability72

class LoopTests(unittest.TestCase):
    def test_finish(self):
        b=NS(_contact85=(2,'a','left',20,400,None,0),_patrol_hold=('a','left'),kb=NS(down={'a'}),motion=NS())
        st=NS(pid=2,x=400,ok=True,on_ladder=False)
        self.assertTrue(flow85.finish_contact(b,st,2,19,20.1))
        for now in (20.27,21):
            self.assertFalse(flow85.finish_contact(b,st,2,19,now))
        b.motion.resumed_t=1
        self.assertFalse(flow85.finish_contact(b,st,2,19,20.1))

    def test_candidates(self):
        def pick(xs,side):
            return patrol_position.choose(400,(0,800),[(100,0,True,1,xs)],None,side)[0]
        self.assertLess(pick([248,565],0),400)
        self.assertGreater(pick([248,565],1),400)
        self.assertLess(pick([248,249,565],1),400)
        self.assertLess(pick([248],1),400)

    def test_loop(self):
        mem={p:smart_patrol.Memory(0) for p in (10,20,30)}
        plan=NS(mem=mem,order85=list(mem),left64=None,visible=set(),aux63=set(),cost_trace={},reject66={},enter85=0,fail85={},confirmed_empty={10})
        select=lambda:smart_patrol.loop_next(plan,10,18,lambda p:4,10)
        self.assertEqual(select(),20)
        mem[20].retry=30
        self.assertEqual(select(),30)
        plan.left64=8
        self.assertEqual(select(),10)
        smart_patrol.retry_trip85(plan,10,20,100,30)
        smart_patrol.retry_trip85(plan,10,20,142,22)
        self.assertEqual(plan.fail85[(10,20)],(2,186))
        self.assertNotIn((20,10),plan.fail85)

    def test_movie(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'a.mp4'
            data=dict(frames=20,observations=[[0,'P1 (10, 2)'],[5,'P1 (60, 2)'],[10,'P1 (24, 2)'],[15,'P2 (26, 3)']])
            Path(str(f)+'.patrol.json').write_text(json.dumps(data),'utf8')
            self.assertFalse(movie65.trajectory85(f,10,19))
            r=movie65.movement85(movie65.trajectory85(f,10,20),2)
            self.assertEqual(r['turns'],{'P1':1})
            self.assertEqual(r['distance'],{'P1':86})
            self.assertEqual(r['platforms'],{'P1':1.5,'P2':.5})

    def test_reason(self):
        j=NS(quality={},b=NS(_phase85=NS(current=('full','复核',''))))
        stability72.sample_role(j,NS(_direct_player_frame=(4,None,{'found':True})),4.1,'观察',.1)
        self.assertEqual(j.quality['决策细分·复核'],.1)

