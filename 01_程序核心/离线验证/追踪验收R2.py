"""R2 offline invariants. No capture or input devices."""
import sys,time,threading,gc,weakref,json,unittest
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from 界面组件 import 预览性能 as perf
from 配置与维护 import 状态快照 as sn
r=perf.r2


class Frame:
    pass


class R2(unittest.TestCase):
    def setUp(self):
        self.f=Frame()
        self.t=time.monotonic()
        self.k=perf.capture(self.f,self.t,7,1)
        self.tr=r.Trace()

    def scan(self,reason='timely'):
        self.tr.scan(self.k,self.t,reason,self.t+.07)

    def test_identity(self):
        self.assertEqual(perf.token(self.f),self.k)
        self.assertFalse(r.exact(self.k,self.t+1))
        self.assertNotEqual(perf.capture(self.f,self.t+1,8,2),self.k)

    def test_snapshot(self):
        self.scan()
        old=self.tr.snapshot()
        perf.record('Tk贴图完成',1,self.k)
        self.assertNotIn('Tk贴图完成',old['frames'][0]['stages'])
        self.assertIn('Tk贴图完成',self.tr.snapshot()['frames'][0]['stages'])
        json.dumps(old,allow_nan=False)

    def test_workers(self):
        self.scan()
        th=threading.Thread(target=perf.record,args=('GPU执行',7,self.k))
        th.start()
        th.join(2)
        events=self.tr.snapshot()['frames'][0]['stages']
        self.assertEqual(events['GPU执行'][2],th.native_id)
        self.assertNotEqual(events['采集调用'][2],th.native_id)

    def test_nested(self):
        blob=Frame()
        with perf.model_frame(self.k):
            with self.assertRaises(ValueError), perf.model_frame(77):
                self.assertEqual(perf.model_token(blob),77)
                raise ValueError
            self.assertEqual(perf.model_token(blob),self.k)
        self.assertNotEqual(perf.model_token(blob),self.k)

    def test_bounds(self):
        for i in range(540):
            t=self.t+i
            k=perf.capture(self.f,t,7,1)
            self.tr.scan(k,t,'expired' if i<20 else 'timely',t+.4)
        x=self.tr.snapshot()
        self.assertEqual((len(x['frames']),x['longest_late']),(44,20))
        self.assertLessEqual(len(r._frames),512)
        self.assertFalse(r.exact(self.k,self.t))

    def test_release(self):
        self.scan()
        ref=weakref.ref(self.f)
        del self.f
        gc.collect()
        self.assertIsNone(ref())

    def test_owner(self):
        self.scan()
        self.scan()
        tr=r.Trace()
        tr.scan(self.k,self.t,'timely',self.t+.1)
        self.assertEqual(tr.snapshot()['counts'],{'unlinked':1})
        self.assertEqual(self.tr.snapshot()['counts'],{'timely':1})

    def test_gap(self):
        for args in [(False,False,None),(False,False,{}),(True,False,{}),(True,False,{'found':True})]:
            self.tr.poll(*args,.25)
        self.tr.poll(True,True,{},1)
        self.tr.poll(False,False,None,.2)
        self.assertEqual(self.tr.snapshot()['max_gap_s'],1)
        self.assertEqual(len(self.tr.snapshot()['gap_sources']),4)

    def test_channel(self):
        token=object()
        ch=sn.Channel(token,7)
        motion=N(paused=False,_direct_player_frame=(self.t,self.f,{}))
        ui=N(_active_run80=token,_status85=ch,_source_epoch=7,bot_obj=N(motion=motion))
        cfg=N(MODE='fixed',LOOT_ENABLED=False,LOOT_ON_DROP=False,BUFFS=[],FLOWER_DURATION=60)
        self.assertTrue(ch.sample(ui,cfg,force=True))
        self.assertEqual(ch.read(ui).pose_tag,self.k)
        ui._source_epoch=8
        self.assertIsNone(ch.read(ui))

    def test_disable(self):
        try:
            r.enabled=False
            self.scan()
            self.assertFalse(self.tr.snapshot()['frames'])
        finally:
            r.enabled=True


if __name__=='__main__':
    unittest.main(verbosity=2)
