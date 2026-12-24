
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import io,zipfile,unittest
from types import SimpleNamespace as N
import 界面组件.桌面工作流 as ui,战斗与巡逻.决策层 as decision40,战斗与巡逻.智能巡逻 as smart_patrol

class Desktop50(unittest.TestCase):
    def test_retention(self):
        import tempfile,time
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'日志';d.mkdir()
            v=d/'录影_20260101_000001.mp4';v.touch()
            (d/'私人.mp4').touch()
            self.assertFalse(list(ui.expired(tmp,time.time())))
            self.assertEqual(list(ui.expired(tmp,time.time()+31*86400)),[v])
    def test_match(self):
        self.assertEqual(ui.best({'1':.95,'2':.8}),'1')
        self.assertIsNone(ui.best({'1':.95,'2':.9}))
        self.assertIsNone(ui.best({'1':.55}))
    def test_report(self):
        x={'times':{'观察':65},'events':[{'event':'到达','token':'NEVER'}],'key':'NEVER','performance':[[0,1,2,3,4,1]]}
        b=io.BytesIO();ui.export(x,b)
        self.assertEqual(len(ui.problems(x)),2)
        with zipfile.ZipFile(b) as z:self.assertNotIn(b'NEVER',z.read('metrics.json'))
    def test_cost(self):
        from 地图与寻路.地图数据 import MapData
        p=smart_patrol.Planner(MapData('地图数据/102040001.json'),[9,10,4],0)
        for i in p.mem:p.mem[i].update(10,[] if i==4 else [1,2],200)
        self.assertEqual(p.choose(4,10,lambda i:30 if i==9 else 16),10)
        p.mem[4].update(11,[1,2],100)
        self.assertEqual(p.choose(4,11,lambda i:1),4)
    def test_failure_streak(self):
        xs=[0]*6+[1]*3
        l=N(mode='自动学习',enabled=lambda k:True,rows={'路线失败/A':{'x':xs}})
        risk=decision40.route_bias(l,'A')
        xs.append(0)
        self.assertGreater(risk,decision40.route_bias(l,'A'))
        l.mode='仅记录'
        self.assertEqual(decision40.route_bias(l,'A'),0)
