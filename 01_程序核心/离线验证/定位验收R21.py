"""R2.1 离线模板与截止时间验证，不读取用户文件。"""
import sys,time,threading,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from 视觉识别 import 人物定位 as m


class R21(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rng=np.random.default_rng(85)
        self.tag=self.rng.integers(0,256,(28,72,3),np.uint8)
        self.body=self.rng.integers(0,256,(48,32,3),np.uint8)
        self.f=self.rng.integers(0,256,(420,640,3),np.uint8)
        self.paths=[]
        for key,arr in [('tag',self.tag),('body',self.body)]:
            path=Path(tmp.name)/(key+'.png')
            path.write_bytes(cv2.imencode('.png',arr)[1].tobytes())
            self.paths.append(str(path))
        self.loc=m.PlayerLocator(*self.paths)

    def test_tag(self):
        self.f[200:228,150:222]=self.tag
        self.assertEqual(self.loc.detect(self.f)['tag_box'],(150,200,72,28))

    def test_partial(self):
        self.f[200:228,150:186]=self.tag[:,:36]
        result=self.loc.detect(self.f)
        self.assertEqual(result['tag_box'],(150,200,72,28))
        self.assertTrue(result.get('partial'))

    def test_negative(self):
        self.assertFalse(self.loc.detect(self.f)['found'])

    def test_body(self):
        for body in (self.body,self.body[:,::-1]):
            self.f[100:148,200:232]=body
            result=m.PlayerLocator(None,self.paths[1]).detect(self.f)
            self.assertEqual(result['bbox'],(200,100,32,48))

    def test_recover(self):
        self.assertFalse(self.loc.detect(self.f)['found'])
        self.f[160:188,270:342]=self.tag
        self.assertEqual(self.loc.detect(self.f)['tag_box'],(270,160,72,28))

    def test_order(self):
        self.assertEqual(m._ordered([3,1,2],lambda x:x,True),[3,1,2])

    def test_error(self):
        with self.assertRaises(ZeroDivisionError):
            m._ordered([1,0,2],lambda n:1/n,True)
        self.assertFalse(any(t.name.startswith('定位匹配') for t in threading.enumerate()))
        self.assertTrue(m._parallel.acquire(False))
        m._parallel.release()

    def test_busy(self):
        with m._parallel:
            ids=m._ordered([1,2],lambda n:threading.get_ident(),True)
        self.assertEqual(ids,[threading.get_ident()]*2)

    def test_cutoff(self):
        with patch.object(m.time,'monotonic',return_value=10.35),m.frame_budget(10):
            self.assertEqual(m._ordered([1],int,False),[1])
        with patch.object(m.time,'monotonic',return_value=10.351):
            with self.assertRaises(m.FrameExpired),m.frame_budget(10):
                self.loc.detect(self.f)
        self.assertIsNone(m._deadline.get())

    def test_incomplete(self):
        calls=[]
        with patch.object(m.time,'monotonic',side_effect=[10,10.1,10.4]):
            with self.assertRaises(m.FrameExpired),m.frame_budget(10):
                m._ordered([1,2],calls.append,False)
        self.assertEqual(calls,[1])

    def test_final_age(self):
        with patch.object(m.time,'monotonic',return_value=10.351):
            with self.assertRaises(m.FrameExpired),m.frame_budget(10):
                pass
        self.assertIsNone(m._deadline.get())

    def test_peaks(self):
        with patch.object(self.loc.tag,'peaks',side_effect=AssertionError):
            self.assertFalse(self.loc.detect(self.f)['found'])

    def test_duplicate(self):
        for x in [10,270]:
            self.f[200:228,x:x+72]=self.tag
        self.assertEqual(self.loc.detect(self.f)['tag_box'],(270,200,72,28))


if __name__=='__main__':
    unittest.main(verbosity=2)
