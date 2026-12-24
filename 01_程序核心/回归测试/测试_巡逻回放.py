
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import cv2,numpy as np
from 数据与分析.录像记录 import Recorder
from 战斗与巡逻.智能巡逻 import Planner
from 战斗与巡逻.巡逻回放 import markers

class Replay(unittest.TestCase):
    def test_decision(self):
        p=Planner(NS(platforms=[NS(id=1),NS(id=2)]),[1,2],0)
        b=NS(journal=Mock())
        p.mem[1].update(1,[2,3],20)
        dest=p.choose(1,1,lambda i:1)
        p.record(b,1,dest,1)
        p.record(b,1,dest,1.2)
        b.journal.event.assert_called_once()
        self.assertIn('本层仍有',b.patrol_note[1])
        p.mem[1].update(2,[],20)
        p.mem[2].update(2,[3,4],20)
        dest=p.choose(1,2,lambda i:1)
        self.assertEqual(p.record(b,1,dest,2),2)
        self.assertIn('已空',b.patrol_note[1])
        self.assertEqual(b.journal.event.call_count,2)

    def test_record(self):
        with tempfile.TemporaryDirectory() as d:
            img=np.zeros((180,320,3),np.uint8)
            i=0
            def frame():
                nonlocal i
                i+=1
                if i==5:r.on=False
                return img,None
            r=Recorder(frame,lambda:'',Mock(),d,get_action=lambda:'巡逻判断  '+('留守' if i<3 else '换层')+'  |  '+str(i))
            r.start()
            r._th.join(5)
            self.assertFalse(r._th.is_alive())
            cap=cv2.VideoCapture(r.path)
            try:
                self.assertEqual(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),5)
                self.assertTrue(cap.read()[0])
            finally:cap.release()
            self.assertEqual([x[0] for x in markers(r.path,5)],[0,2])
            self.assertFalse(markers(r.path,4))
            Path(r.path+'.patrol.json').write_text('{')
            self.assertFalse(markers(r.path,5))
