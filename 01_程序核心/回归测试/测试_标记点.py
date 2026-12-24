
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest, csv, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import numpy as np
from 视觉识别.小地图识别 import find_yellow_dot,RecoveredDot
from 视觉识别.目标身份 import Identity
from 配置与维护.诊断分析 import Review

class TestDot85(unittest.TestCase):
    def setUp(self):
        self.img=np.zeros((36,36,3),np.uint8)
        self.img[15:19,15:19]=(30,250,215)
    def test_recovery(self):
        self.assertIsNone(find_yellow_dot(self.img)[0])
        self.assertIsNone(find_yellow_dot(self.img,previous=(10,10))[0])
        dot=find_yellow_dot(self.img,previous=(17,16))[0]
        self.assertIsInstance(dot,RecoveredDot)
        self.assertIsNone(find_yellow_dot(self.img,self.img,(17,16))[0])
        self.img[16:20,20:24]=(30,250,215)
        self.assertIsNone(find_yellow_dot(self.img,previous=(18,17))[0])
    def test_orange(self):
        self.img[15:19,15:19]=(10,154,249)
        self.assertIsNone(find_yellow_dot(self.img,previous=(16,16))[0])
    def test_ladder_and_unverified_body(self):
        st=NS(ok=True,pid=1,on_ladder=False,scroll_trusted=True,dot=RecoveredDot((12,14)))
        worker=Identity()
        for source in ('YOLO','边缘双帧复核','局部名牌交叉复核'):
            p=dict(found=True,source=source,climbing=True)
            with patch.object(worker,'resolve',return_value=p):
                self.assertFalse(worker.verified(self.img,None,None,st,None,1,p,True,NS(),0)['found'])
        st.on_ladder=True
        self.assertFalse(worker.verified(self.img,None,None,st,None,2,{},True,NS(),0)['found'])
    def test_evidence(self):
        r=Review()
        r.observe(0,'lost',NS(ok=False,pid=None),dict(reason='冲突'),None,{},[(0,0,1,1,.9,32)])
        self.assertEqual(r.rows[0][3],'黄点缺失')
        self.assertEqual(r.rows[0][7],'冲突')
        self.assertEqual(r.rows[0][-1],1)
