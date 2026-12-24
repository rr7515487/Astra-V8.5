import sys,time,threading,unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path.cwd()))
from 界面组件.预览性能 import LogQueue
from 主窗口与设置.统计页面 import StatsMixin
from 主窗口与设置.主窗口 import App
class Sink:
 def __init__(self):
  self.lines=[];self.closed=0;self.flushes=0;self.err=set()
 def write(self,line):
  assert threading.current_thread().name=='Astra日志写入'
  if 'write' in self.err:raise OSError()
  self.lines.append(line)
 def flush(self):
  if 'flush' in self.err:raise OSError()
  self.flushes+=1
 def close(self):
  self.closed+=1
  if 'close' in self.err:raise OSError()
class Test(unittest.TestCase):
 def setUp(self):
  self.a=a=App.__new__(App)
  a.log_q=LogQueue();a.root=Mock();a.recorder=NS(_th=None)
  a.level=NS(get=lambda:'普通')
  self.s=a._logfile=Sink();self.detail=a._input_detail=Sink()
  a._closing=True;a._finish_resources85=Mock()
  self.warn=patch('tkinter.messagebox.showwarning').start()
 def tearDown(self):
  patch.stopall()
  w=getattr(self.a,'_writer85',None)
  if w:w.stop();w.thread.join(2);self.assertFalse(w.thread.is_alive())
 def finish(self):
  a=self.a
  for _ in range(100):
   if a._finish_logs85():break
   time.sleep(.01)
  else:self.fail('drain')
  self.assertFalse(a._writer85.thread.is_alive())
 def test_reserve(self):
  q=LogQueue(4,1)
  for i in range(3):self.assertTrue(q.put(i))
  self.assertFalse(q.put('normal'));self.assertTrue(q.put('失败'));self.assertFalse(q.put('error'))
  self.assertEqual((q.peak,q.rejected,q.critical),(4,2,1))
  q.seal();self.assertFalse(q.put('late'))
 def test_order(self):
  for i in range(777):self.a.log_q.put(str(i))
  self.finish()
  self.assertEqual(self.s.lines,[str(i)+'\n' for i in range(777)])
  self.assertEqual((self.s.closed,self.detail.closed),(1,1))
  self.warn.assert_not_called()
 def test_detail(self):
  for x in ['[操作 A] · 模拟','[操作 B] 失败']:self.a.log_q.put(x)
  self.finish();self.assertEqual(len(self.detail.lines),2);self.assertEqual(self.s.lines,['[操作 B] 失败\n'])
 def test_fallback(self):
  self.detail.err.add('write');self.a.log_q.put('[操作 A] · 模拟');self.finish()
  self.assertEqual(len(self.s.lines),1);self.warn.assert_called_once()
 def test_errors(self):
  self.s.err={'write','flush','close'};self.a.log_q.put('失败');self.finish()
  self.assertEqual(self.a._writer85.errors,3);self.warn.assert_called_once()
 def test_open(self):
  self.a._log_fp=Mock(side_effect=OSError());self.a.log_q.put('test');self.finish();self.warn.assert_called_once()
 def test_pressure(self):
  gate=threading.Event();started=threading.Event()
  self.s.flush=lambda:(started.set(),gate.wait(2))
  a=self.a
  try:
   a.log_q.put('first');a._dispatch85();self.assertTrue(started.wait(1))
   for i in range(33):a.log_q.put(str(i));a._dispatch85()
   self.assertEqual(a.log_q.qsize(),1);self.assertEqual(a._writer85.jobs.qsize(),32)
  finally:gate.set()
  self.finish();self.assertEqual(len(self.s.lines),34)
 def test_close(self):
  gate=threading.Event();a=self.a
  self.s.flush=lambda:gate.wait(2)
  a.log_q.put('end')
  try:
   a._finish_close85();a._finish_close85()
   a.root.after.assert_called_once();a.root.destroy.assert_not_called()
  finally:gate.set()
  for _ in range(50):
   if a.root.destroy.called:break
   time.sleep(.01);a.root.after.call_args.args[1]()
  a._finish_close85()
  a._finish_resources85.assert_called_once();a.root.destroy.assert_called_once()
  self.assertFalse(a._writer85.thread.is_alive());self.assertEqual(self.s.lines,['end\n'])
 def test_file(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'log'
   self.a._logfile=path.open('a',encoding='utf8')
   for i in range(503):self.a.log_q.put(f'中文{i}')
   self.finish();self.assertEqual(path.read_text('utf8').splitlines(),[f'中文{i}' for i in range(503)])
if __name__=='__main__':unittest.main(verbosity=2)
