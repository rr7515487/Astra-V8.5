import sys,unittest,tempfile,errno,os,time,threading,queue
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path.cwd()))
from 配置与维护.诊断存储 import Storage,Segments,MARK,FILES,INDEX
from 主窗口与设置 import 统计页面 as ui
import numpy as np
class Cases(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name)/'日志'
  self.s=Storage(self.root,segment=10,log_limit=1,shot_limit=1,keep=1,reserve=0)
  self.tick=0
 def shot(self,pair=True):
  s=self.s;f=s.folder('截图');names=['120000_现场.jpg',INDEX]
  if pair:names.append('120000_现场_过程.jpg')
  for name in names:s.save(f/name,b'example')
  self.assertTrue(s.seal(f,names));self.tick+=1
  stamp=time.time()-100+self.tick;os.utime(f/MARK,(stamp,stamp))
  return f
 def test_segments(self):
  w=Segments(self.s,'运行日志')
  for line in ['中文\n','下一\n','x\n']:w.write(line)
  w.close();items=list(self.root.glob('*/运行日志.log'))
  self.assertEqual(sorted(p.read_text('utf8') for p in items),sorted(['中文\n','下一\nx\n']))
 def test_daily(self):
  w=Segments(self.s,'运行日志');w.write('a');w.day='20010101';w.write('b');w.close()
  self.assertEqual(len(list(self.root.glob('*/运行日志.log'))),2)
 def test_active(self):
  w=Segments(self.s,'运行日志');w.write('A');p=Path(w.fp.name);self.s.sweep()
  self.assertTrue(p.exists());self.assertFalse((p.parent/MARK).exists());w.close()
 def test_keep_streams(self):
  for kind in FILES:
   w=Segments(self.s,kind)
   for i in range(4):w.write('X'*10)
   w.close()
  self.s.sweep()
  for filename in FILES.values():self.assertEqual(len(list(self.root.glob('*/'+filename))),1)
  self.assertIn('容量告警',self.s.status())
 def test_pair(self):
  first=self.shot();last=self.shot();self.s.sweep()
  self.assertFalse(first.exists());self.assertEqual(len(list(last.iterdir())),4)
 def test_evidence(self):
  p=self.shot();m=self.shot(False);n=self.shot(False);self.s.sweep()
  self.assertTrue(p.exists() and n.exists());self.assertFalse(m.exists())
 def test_unknown(self):
  p=self.shot();self.shot();q=p/'user.txt';q.write_bytes(b'user')
  legacy=self.root/'运行日志_20261222_100000.log';legacy.write_bytes(b'legacy')
  self.s.sweep();self.assertEqual(q.read_bytes(),b'user');self.assertEqual(legacy.read_bytes(),b'legacy')
 def test_modified(self):
  p=self.shot();self.shot();(p/INDEX).write_bytes(b'changed!')
  self.s.sweep();self.assertTrue(p.exists())
 def test_invalid(self):
  p=self.shot();self.shot();(p/MARK).write_bytes(b'{')
  self.s.sweep();self.assertTrue(p.exists())
 def test_incomplete(self):
  p=self.s.folder('截图');self.s.save(p/'120000_现场.jpg',b'x')
  self.shot();self.s.sweep();self.assertTrue(p.exists())
 def test_hardlink(self):
  p=self.shot();self.shot();other=self.root/'用户副本';os.link(p/INDEX,other)
  self.s.sweep();self.assertTrue(p.exists());self.assertEqual(other.read_bytes(),b'example')
 def test_pressure(self):
  self.s.limits=(10**6,10**6);self.s.reserve=200
  p=self.shot();q=self.shot()
  with patch('shutil.disk_usage',return_value=NS(free=0)):self.s.sweep()
  self.assertFalse(p.exists());self.assertTrue(q.exists())
 def test_expired(self):
  self.s.limits=(10**6,10**6)
  p=self.shot();q=self.shot();os.utime(p/MARK,(1,1));self.s.sweep()
  self.assertFalse(p.exists());self.assertTrue(q.exists())
 def test_interval(self):
  self.shot();self.s.sweep()
  with patch('shutil.disk_usage',side_effect=AssertionError()):self.s.sweep()
 def test_scan_error(self):
  p=self.shot()
  with patch('shutil.disk_usage',side_effect=PermissionError()):self.s.sweep()
  self.assertEqual(self.s.errors,1);self.assertTrue(p.exists())
 def test_rename_lock(self):
  p=self.shot();self.shot()
  with patch.object(Path,'rename',side_effect=PermissionError()):self.s.sweep()
  self.assertTrue(p.exists());self.assertEqual(self.s.errors,1)
  self.s.sweep(force=True);self.assertFalse(p.exists())
 def test_retired_restart(self):
  p=self.shot();q=self.shot()
  original=Path.unlink
  def blocked(path,*args,**kw):
   if path.name==INDEX:raise PermissionError()
   return original(path,*args,**kw)
  with patch.object(Path,'unlink',blocked):self.s.sweep()
  self.assertFalse(p.exists());self.assertEqual(len(list(self.root.glob('.retired-*'))),1)
  Storage(self.root,reserve=0).sweep();self.assertFalse(list(self.root.glob('.retired-*')));self.assertTrue(q.exists())
 def test_disk_full(self):
  s=self.s;s.limits=(10**6,10**6);first=self.shot();last=self.shot()
  w=Segments(s,'运行日志');real=w._open;attempts=[]
  def start():
   attempts.append(1)
   if len(attempts)==1:raise OSError(errno.ENOSPC,'full')
   real()
  w._open=start;w.write('hello');w.close()
  self.assertFalse(first.exists());self.assertTrue(last.exists());self.assertEqual(s.retries,1)
  self.assertEqual(next(self.root.glob('*/运行日志.log')).read_bytes(),b'hello')
 def test_short_write(self):
  w=Segments(self.s,'运行日志');w.write('A');fp=w.fp
  fake=Mock(wraps=fp);fake.write.side_effect=[1,2]
  def write(data):
   if not hasattr(write,'first'):
    write.first=True;return fp.write(data[:1])
   return fp.write(data)
  fake.write.side_effect=write;w.fp=fake
  try:w.write('BC')
  finally:w.fp=fp;w.close()
  self.assertEqual(Path(fp.name).read_bytes(),b'ABC');self.assertEqual(self.s.retries,1)
 def test_repeat_failure(self):
  w=Segments(self.s,'运行日志')
  with patch.object(w,'_open',side_effect=PermissionError()):
   with self.assertRaises(PermissionError):w.write('abc')
  self.assertEqual(self.s.failed,1);w.write('ok');w.close()
  self.assertEqual(next(self.root.glob('*/运行日志.log')).read_bytes(),b'ok')
 def test_picture_failure(self):
  p=self.s.folder('截图')
  with patch.object(Path,'rename',side_effect=PermissionError()):
   with self.assertRaises(PermissionError):self.s.save(p/'120000_现场.jpg',b'data')
  self.assertEqual(list(p.iterdir()),[])
 def test_writer(self):
  a=ui.StatsMixin();a._storage85=self.s;self.s.limits=(10**6,10**6)
  w=ui.LogWriter85(a);w.submit([('启动',1,False),('[操作 A] · 模拟',2,True)])
  w.stop();w.thread.join(3);self.assertFalse(w.thread.is_alive());self.assertEqual(w.errors,0)
  self.assertEqual(next(self.root.glob('*/运行日志.log')).read_text('utf8'),'启动\n')
  self.assertEqual(next(self.root.glob('*/按键明细.txt')).read_text('utf8'),'[操作 A] · 模拟\n')
 def test_shot_worker(self):
  a=ui.StatsMixin();a._storage85=self.s;a.mode='bot';a.latest_lock=threading.Lock()
  f=np.zeros((120,160,3),np.uint8);a.latest=(f,None);a._ring=[(time.time()-3,f)]
  a.log_q=queue.Queue();a._SHOT_WORDS=('异常',)
  with patch.object(ui,'APP_DIR',str(self.root.parent)),patch.object(ui,'log_exception',side_effect=lambda *_:__import__('traceback').print_exc()) as err:
   a._maybe_shot('异常合成测试');a._shots85[0].join(6)
   self.assertFalse(a._shots85[0].is_alive());err.assert_not_called()
  p=next(self.root.glob('截图_*'));self.assertEqual(len(list(p.glob('*.jpg'))),2)
  self.assertEqual(len(self.s._read(p)[2]),3)
  for path in p.glob('*.jpg'):
   with ui.Image.open(path) as im:im.verify()
 def test_batch_rollover(self):
  s=self.s;w=Segments(s,'运行日志');seen=[];seal=s.seal
  def record(folder,names):
   seen.append((folder/names[0]).read_bytes());return seal(folder,names)
  s.seal=record
  lines=['a','bc','中文','D','E','verylongrecord','xyz','0']
  w.write_lines(lines[:3]);w.write_lines(lines[3:]);w.close()
  self.assertEqual(b''.join(seen),''.join(x+'\n' for x in lines).encode())
  self.assertTrue(all(len(v)<=10 or v==b'verylongrecord\n' for v in seen))
 def test_batch_retry(self):
  s=self.s;w=Segments(s,'运行日志');real=w._open;calls=[]
  def transient():
   calls.append(1)
   if len(calls)==1:raise PermissionError()
   real()
  w._open=transient;w.write_lines(['a','b','c']);w.close()
  self.assertEqual(s.retries,1)
  self.assertEqual(next(self.root.glob('*/运行日志.log')).read_bytes(),b'a\nb\nc\n')
 def test_cap_per_pass(self):
  for _ in range(13):self.shot()
  self.s.sweep()
  self.assertEqual(self.s.removed,8)
  self.s.sweep(force=True);self.assertEqual(self.s.removed,12)

if __name__=='__main__':unittest.main(verbosity=2)




