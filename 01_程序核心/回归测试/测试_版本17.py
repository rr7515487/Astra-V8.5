
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile,unittest
from pathlib import Path
from 数据与分析.学习记录 import Learner
from 配置与维护.运行会话 import atomic
class LearnTest(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.make=lambda k='A':Learner(self.root,[k],lambda *a,**kw:None)
    def test_modes(self):
        l=self.make()
        for _ in range(20):l.add("滑行",16,8)
        self.assertEqual(l.value("滑行",8),8)
        l.save()
        self.assertFalse(self.make('B').rows)
        self.assertEqual(self.make().rows["滑行"]["n"],20)
    def test_trial(self):
        atomic(self.root/'学习数据'/'设置.json',dict(mode='自动学习'))
        l=self.make()
        for _ in range(6):l.add("滑行",16,8)
        self.assertEqual(l.value("滑行",8),10)
        l.save()
        self.assertEqual(self.make().value("滑行",8),8)
        for _ in range(6):l.add("滑行",16,8)
        l.save()
        self.assertEqual(self.make().value("滑行",8),10)
        for _ in range(6):l.add("滑行",16,8)
        for _ in range(6):l.add("滑行",1,8)
        self.assertEqual(l.value("滑行",8),10)
        self.assertEqual(l.rows["滑行"]["reverted"],1)

    def test_inventory(self):
        from 战斗与巡逻.弹药补给 import audit_values
        self.assertEqual(audit_values((798,958177),(800,958175)),(2,2))
        self.assertEqual(audit_values((800,200),(300,500)),(None,None))
        self.assertEqual(audit_values((None,200),(800,None)),(None,None))

class Acceptance(unittest.TestCase):
    def test_session(self):
        from types import SimpleNamespace as N
        from 配置与维护.运行会话 import Session
        from 数据与分析.学习记录 import read
        import time
        with tempfile.TemporaryDirectory() as tmp:
            api=N(_app_dir=lambda:tmp,REMOTE_HOST='',MODE='platform',PATROL_STYLE='full',SKILLS=[{'key':'a'}],SPEED_PCT=100,JUMP_PCT=100,SPEED_BONUS=0)
            s=Session(N(md=N(id=123)),api)
            m=N(kb=N(dry=False,down={'a'}),paused=False,_lie_hit=False,per=N(frame_captured_at=time.monotonic()))
            st=N(ok=True,pid=4,on_ladder=False,x=0)
            s.sample(m,st);s.gain(100,0);s.gain(120,0)
            self.assertEqual(s.platforms[4]['经验'],20)
            m.paused=True;s.sample(m,st);s.gain(200,0)
            self.assertFalse(s.valid)
            s.flush(True)
            self.assertTrue(read(s.root/(s.sid+'.json'))['done'])
            self.assertTrue((s.root/(s.sid+'.txt')).is_file())
    def test_import(self):
        from 界面组件.管理中心 import checked
        r=dict(n=12,x=[4],accepted=1,reverted=0,best=8)
        d=dict(schema=1,key=['x'],rows={'滑行':r})
        checked(d,['x'])
        with self.assertRaises(ValueError):checked(d,['z'])
        r['best']=float('nan')
        with self.assertRaises(ValueError):checked(d,['x'])
