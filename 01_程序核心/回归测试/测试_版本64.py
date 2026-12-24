
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as N
from unittest.mock import Mock
import 战斗与巡逻.战斗逻辑 as combat64

class Cases(unittest.TestCase):
    def test_focus(self):
        a,b=(1,20,0),(2,40,0)
        self.assertEqual(combat64.prioritize([a,b],b,False),[b,a])
        self.assertEqual(combat64.prioritize([a,b],b,True),[b])
    def test_lead(self):
        t=N(tid=2,vx=300,misses=0,fresh=lambda:True)
        self.assertEqual(combat64.project([t],.3),{2:18})
        t.misses=1
        self.assertFalse(combat64.project([t],.2))
    def test_feedback(self):
        f=combat64.Feedback()
        mem=Mock()
        mem.hp.return_value=.7
        j=Mock()
        for t in [0,.5,1,1.5,2,2.5,2.5]:
            f.sample(1,'x',t,[(1,100,0)],mem,j,120)
        j.event.assert_called_once_with('血量未下降',skill='x',target=1,distance=100)
        mem.hp.return_value=.4
        f.sample(1,'x',3,[(1,95,0)],mem,j,120)
        self.assertEqual(j.event.call_args.args[0],'有效射程样本')

    def test_round_trip(self):
        from 战斗与巡逻.智能巡逻 import worthwhile64
        h=N(count=0,cleared=10,refresh=12)
        m=N(count=3)
        self.assertTrue(worthwhile64(h,m,11,3,2,30))
        for cost,back,left in [(3,None,30),(8,6,40),(4,2,12)]:
            self.assertFalse(worthwhile64(h,m,11,cost,back,left))
        self.assertFalse(worthwhile64(h,m,21,4,2,40))

    def test_pressure(self):
        import 界面组件.预览性能 as perf62
        opt=dict(fps=30,target='home')
        self.assertEqual(perf62.render64(opt,.22,10),10)
        self.assertEqual(perf62.render64(opt,.15,10),15)
        self.assertEqual(perf62.render64(opt,.03,10),30)
        self.assertEqual(perf62.render64(dict(opt,eco62=False),.4,60),30)
        self.assertLess(perf62.pressure64(.2,.04),.2)

    def test_manual64(self):
        import 数据与分析.效率对比 as e,time,tempfile,threading
        from unittest.mock import patch
        from pathlib import Path
        from 视觉识别.经验识别 import ExpReading
        a=N(mode='preview',md=N(id=45),latest_lock=threading.Lock(),latest=None)
        self.assertFalse(e.start(a,'手动'))
        a.last_arrival=time.monotonic()
        self.assertTrue(e.start(a,'手动'))
        self.assertFalse(e.start(a,'全图'))
        r=a.comparison64
        for n in (0,1,1,2,3):
            r.feed(ExpReading(r.wall+n,10000+n*100,10+n*.1))
        self.assertEqual(r.samples,4)
        self.assertEqual(r.stats.total(),300)
        with tempfile.TemporaryDirectory() as tmp,patch.object(e,'FILE',Path(tmp)/'s.json'):
            r.start-=601
            e.tick(a)
            self.assertIsNone(a.comparison64)
            rows=e.history()
            self.assertEqual(len(rows),1)
            self.assertIsNone(e.rate(rows[0]))
            rows[0]['seconds']=4
            self.assertIn('100.0%',e.report(r.key,rows+[dict(rows[0],mode='全图')]))
            self.assertNotIn('100.0%',e.report([],rows))
    def test_sampling64(self):
        import 数据与分析.效率对比 as e
        r=e.Run([],'手动',0)
        for n in [0,.2,.4,2]:
            r.observe(n,N(ok=True,x=n*100,pid=1,on_ladder=False))
        self.assertAlmostEqual(r.duration['移动'],.4)
        r.pulse(1,[(.9,40,30)])
        r.pulse(1.4,[(.3,41,31)])
        self.assertEqual(r.pulses,1)
    def test_panel64(self):
        import tkinter as tk,数据与分析.效率对比 as e
        root=tk.Tk()
        root.withdraw()
        try:
            w=e.open_panel(N(),root)
            w.withdraw()
            root.update_idletasks()
            self.assertTrue(w.winfo_exists())
        finally:root.destroy()
