import sys,time,gc,threading,weakref,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
sys.path.insert(0,str(Path.cwd()))
import numpy as np
from 视觉识别.模型检测 import YoloDetector as Detector,_GpuWorker85
def echo(_,feed): return [feed['x']]
class Cases(unittest.TestCase):
 def setUp(self):
  a=self.a=Detector.__new__(Detector)
  a._infer_lock=threading.Lock();a._sess=NS(run=echo);a._in='x';a.on_gpu=True
  a._mk=('dummy',None,None);a.backend='DML';a.names={};a.inference_errors=0
  self.cpu=NS(run=echo,get_inputs=lambda:[NS(name='x')],get_providers=lambda:['CPUExecutionProvider'])
 def tearDown(self):
  w=getattr(self.a,'_gpu_worker85',None)
  if w:w.retire();w.thread.join(1);self.assertFalse(w.thread.is_alive())
 def test_reuse(self):
  a=self.a;a._run_guarded(1);w=a._gpu_worker85
  for i in range(100):self.assertEqual(a._run_guarded(i),i)
  self.assertIs(w,a._gpu_worker85)
 def test_serial(self):
  a=self.a;count=[0];peak=[0]
  def run(_,feed):
   count[0]+=1;peak[0]=max(peak[0],count[0]);time.sleep(.001);count[0]-=1
   return [feed['x']]
  a._sess.run=run
  with ThreadPoolExecutor(4) as pool:self.assertEqual(list(pool.map(a._run_guarded,range(24))),list(range(24)))
  self.assertEqual(peak,[1])
 def test_retire(self):
  a=self.a;a._run_guarded(1);w=a._gpu_worker85;w.thread.join(2)
  self.assertFalse(w.thread.is_alive());self.assertEqual(a._run_guarded(3),3);self.assertIsNot(a._gpu_worker85,w)
 def test_release(self):
  x=np.zeros(3);ref=weakref.ref(x);self.a._run_guarded(x);del x;time.sleep(.02);gc.collect();self.assertIsNone(ref())
 def test_error(self):
  a=self.a;a._sess.run=lambda *_:1/0
  with self.assertRaises(ZeroDivisionError):a._run_guarded(3)
  a._sess.run=echo;self.assertEqual(a._run_guarded(9),9)
 def test_three_errors(self):
  a=self.a;a._sess.run=lambda *_:1/0
  with patch('onnxruntime.InferenceSession',return_value=self.cpu):
   for i in range(3):self.assertEqual(a._infer(np.zeros((8,8,3),np.uint8)).shape,(1,0,4))
  self.assertFalse(a.on_gpu);self.assertEqual(a.rebuilt,1);self.assertEqual(a._run_guarded(2),2)
 def test_late(self):
  a=self.a;gate=threading.Event();a.INFER_TIMEOUT=.08;threads=[]
  def wait(*_):
   threads.append(threading.current_thread());gate.wait(2);return ['stale']
  a._sess.run=wait
  try:
   with patch('onnxruntime.InferenceSession',return_value=self.cpu):
    with self.assertRaises(RuntimeError):a._run_guarded(0)
   self.assertFalse(a.on_gpu);self.assertEqual(a._run_guarded(1),1)
  finally:gate.set()
  threads[0].join(1);self.assertFalse(threads[0].is_alive());self.assertEqual(a._run_guarded(2),2)
 def test_failed_fallback(self):
  a=self.a;gate=threading.Event();a.INFER_TIMEOUT=.08;calls=[]
  def wait(*_):
   calls.append(threading.current_thread());gate.wait(2);return [0]
  a._sess.run=wait
  try:
   with patch('onnxruntime.InferenceSession',side_effect=OSError('offline')):
    for i in range(2):
     with self.assertRaises(RuntimeError):a._run_guarded(i)
   self.assertEqual(len(calls),1);self.assertTrue(a._hung)
  finally:gate.set()
  calls[0].join(1)
 def test_cpu(self):
  self.a.on_gpu=False;self.assertEqual(self.a._run_guarded(1),1);self.assertFalse(hasattr(self.a,'_gpu_worker85'))
if __name__=='__main__':unittest.main(verbosity=2)
