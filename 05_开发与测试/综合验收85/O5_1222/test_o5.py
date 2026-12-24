from bench import *
import unittest
from unittest.mock import patch
from dataclasses import FrozenInstanceError,replace
from 配置与维护 import 状态快照 as sn
from 界面组件 import 预览性能 as perf
class Cases(unittest.TestCase):
 def setUp(self):
  self.root=tk.Tk();self.root.withdraw();self.errors=[]
  self.root.report_callback_exception=lambda *args:self.errors.append(str(args[1]))
  self.a=a=make(self.root);self.token=rt.begin_run(a);self.ch=a._status85
  self.cfg=N(MODE='platform',PATROL_STYLE='full',BUFFS=[],FLOWER_DURATION=60,PLAT_PLATFORM=7,LOOT_ENABLED=True)
 def tearDown(self):
  self.root.update_idletasks();self.root.destroy();self.assertFalse(self.errors)
 def sample(self):
  self.assertTrue(self.ch.sample(self.a,self.cfg,force=True))
  return self.ch.read(self.a)
 def test_immutable(self):
  r=self.sample()
  with self.assertRaises(FrozenInstanceError):r.seq=22
  self.a.bot_obj.stats['rounds']=70;self.a.bot_obj._full_patrol_route.clear()
  self.assertIn('55',r.counts);self.assertIn('P3',r.counts)
 def test_boundary(self):
  r=self.sample();self.assertTrue(r.fresh(r.stamp+2));self.assertFalse(r.fresh(r.stamp+2.001))
  self.assertFalse(r.fresh(r.stamp-.1));self.assertFalse(r.fresh(float('nan')))
 def test_stale_ui(self):
  r=self.sample();self.a._update_stats()
  with patch.object(sn.time,'monotonic',return_value=r.stamp+3):
   self.a._update_stats();self.assertEqual(self.a.s_counts.cget('text'),'—');self.assertEqual(self.a.route_info.get(),'')
   self.assertEqual(self.a.s_state.cget('text'),'状态待更新')
 def test_source(self):
  self.sample();self.a._source_epoch+=1
  self.assertIsNone(self.ch.read(self.a));self.assertFalse(self.ch.sample(self.a,self.cfg,force=True))
 def test_replaced(self):
  self.sample();rt.release_run(self.a,self.token);tok=rt.begin_run(self.a)
  self.assertIsNone(self.a._status85.read(self.a));self.assertFalse(rt.release_run(self.a,self.token))
  self.assertIsNot(tok,self.token);self.assertFalse(self.ch.sample(self.a,self.cfg,force=True))
 def race(self,replace_run=False):
  entered=threading.Event();go=threading.Event();out=[];original=sn.collect
  def late(*args):
   row=original(*args)
   if threading.current_thread() is not threading.main_thread():
    entered.set();go.wait(2)
   return row
  with patch.object(sn,'collect',side_effect=late):
   t=threading.Thread(target=lambda:out.append(self.ch.sample(self.a,self.cfg,force=True)));t.start()
   try:
    self.assertTrue(entered.wait(1))
    if replace_run:rt.release_run(self.a,self.token);rt.begin_run(self.a)
    self.a.bot_obj.stats['rounds']=99
    self.assertTrue(self.a._status85.sample(self.a,self.cfg,force=True))
   finally:go.set();t.join(1)
   self.assertEqual(out,[False]);self.assertIn('99',self.a._status85.read(self.a).counts)
 def test_out_of_order(self):self.race()
 def test_late_session(self):self.race(True)
 def test_closed(self):
  self.sample();self.a._closing=True;self.assertIsNone(self.ch.read(self.a))
  self.assertFalse(self.ch.sample(self.a,self.cfg,force=True))
 def test_error_recover(self):
  r=self.sample()
  with patch.object(sn,'collect',side_effect=ValueError()):
   self.assertFalse(self.ch.sample(self.a,self.cfg,force=True))
  self.assertIs(self.ch.read(self.a),r);self.assertEqual(self.ch.errors,1);self.assertGreater(self.sample().seq,r.seq)
 def test_index(self):
  self.a.bot_obj._full_patrol_index=-1;self.assertIn('等待定位',self.sample().counts)
  self.a.bot_obj._full_patrol_index=100;self.assertIn('等待定位',self.sample().counts)
 def test_bound(self):
  for _ in range(130):self.sample()
  self.assertEqual(len(self.ch.history()),120);self.assertEqual(self.ch.history()[0].seq,11)
 def test_thread(self):
  with sn.sampling(self.a,self.cfg,self.token):
   for i in range(50):
    if self.ch.read(self.a):break
    time.sleep(.01)
   self.assertIsNotNone(self.ch.read(self.a))
  self.assertFalse(any(t.name=='Astra状态快照' for t in threading.enumerate()))
  self.assertIsNone(self.ch.read(self.a));self.assertTrue(self.ch.history())
 def test_no_thread(self):
  with patch.object(threading.Thread,'start',side_effect=RuntimeError()):
   with sn.sampling(self.a,self.cfg,self.token):self.assertTrue(self.ch.closed)
  self.assertEqual(self.ch.errors,1)
 def test_modes(self):
  for k in ['fixed','grab','platform']:
   self.cfg.MODE=k;self.cfg.PATROL_STYLE='normal'
   self.a.bot_obj.motion.paused=True
   r=self.sample();self.assertIn('已暂停',sn.present(r,'',r.stamp)[0])
   self.a.bot_obj.motion.manual_takeover=True
   self.sample();self.a._update_stats();self.assertEqual(self.a.btn_pause.cget('text'),'保持暂停')
   self.a.bot_obj.motion.manual_takeover=False
 def test_frame(self):
  self.a._observed_arrival=(object(),time.monotonic());r=self.sample()
  self.assertIn('画面过期',sn.present(r,'',r.stamp)[0])
 def test_isolation(self):
  self.sample();self.a.bot_obj=None;self.a._update_stats()
  self.assertIn('55',self.a.s_counts.cget('text'));self.assertIn('R2',self.a.route_info.get())
 def test_panel(self):
  self.sample();self.a.prefs={};perf.open_panel(self.a)
  win=self.a._perf62
  for child in win.winfo_children():
   if child.winfo_class()=='TButton' and '回放' in child.cget('text'):child.invoke()
  windows=[c for c in win.winfo_children() if isinstance(c,tk.Toplevel)]
  self.assertEqual(len(windows),2);self.assertEqual(len(self.ch.history()),1)
 def test_play(self):
  seq=[replace(r,stamp=10+i*.02) for i,r in enumerate(sn.demo())]
  box=sn.replay(self.root,seq,'离线')
  label,scale,button=box.winfo_children()
  scale.set(1);self.root.update();self.assertIn('已暂停',label.cget('text'))
  button.invoke();self.root.after(180,self.root.quit);self.root.mainloop()
  self.assertIn('路线已恢复',label.cget('text'));button.invoke();box.destroy()
  self.assertEqual(self.ch.history(),())
if __name__=='__main__':unittest.main(verbosity=2)


