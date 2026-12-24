
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile,time,unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from 战斗与巡逻.巡逻时间线 import Transfer,merge
from 战斗与巡逻.巡逻回放 import markers
from 数据与分析.录像记录 import Recorder
import numpy as np

def state(x,p):
    return NS(ok=True,on_ladder=False,pid=p,x=x,y=100,platform=p,scroll_trusted=True)

class Timeline(unittest.TestCase):
    def setUp(self):
        self.log=[]
        self.b=NS(record_transfer=lambda t,s:self.log.append((t,s)),journal=Mock())
        self.trip=Transfer(self.b,state(100,1),2,10)
    def test_transfer(self):
        with patch('战斗与巡逻.巡逻时间线.time.monotonic',return_value=10.5):
            self.trip.observe(state(103,1),10.1)
            self.trip.observe(state(115,1),10.2)
            self.trip.observe(state(155,2),10.4)
            self.trip.finish(True)
        self.assertEqual([t for t,s in self.log],[10,10.2,10.4])
        self.assertIn('等待 0.20',self.log[1][1])
        self.assertIn('在途 0.20',self.log[2][1])
        self.assertIn('合计 0.40',self.log[2][1])
    def test_failure(self):
        self.trip.observe(state(140,2),10.1)
        self.trip.finish(False)
        self.assertEqual(len(self.log),2)
        self.assertIn('未到达',self.log[-1][1])
    def test_unknown(self):
        self.trip.finish(True)
        self.assertIn('未复核',self.log[-1][1])
    def test_untrusted(self):
        s=state(130,2)
        s.scroll_trusted=False
        with patch('战斗与巡逻.巡逻时间线.time.monotonic',return_value=10.3):
            self.trip.observe(s,10.1)
            self.trip.observe(state(180,2),10.05)
            self.trip.finish(None)
        self.assertEqual(len(self.log),2)
        self.assertIn('中断',self.log[-1][1])
    def test_irregular(self):
        self.assertEqual(merge([10,10.1,11],[],[(10.11,'a'),(10.13,'b'),(11,'c')]),[(1,'a'),(1,'b'),(2,'c')])
    def test_video(self):
        with tempfile.TemporaryDirectory() as d:
            f=np.zeros((180,320,3),np.uint8)
            i=0
            def frame():
                nonlocal i
                i+=1
                if i==2:
                    t=time.monotonic()
                    for stage in ['决定换层','实际出发','到达']:
                        r.record_transfer(t,'第1段 · '+stage)
                if i==4:r.on=False
                return f,None
            r=Recorder(frame,lambda:'',Mock(),d)
            r.start()
            r._th.join(5)
            self.assertEqual([n for n,text in markers(r.path,4)],[1,1,1])
