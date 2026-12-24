
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest,threading
from unittest.mock import Mock
from 连接与构建.远程连接 import RemoteKeyboard
class Inputs(unittest.TestCase):
    def test_atomic(self):
        link=Mock()
        kb=RemoteKeyboard(link)
        pool=[threading.Thread(target=kb.press,args=("left",)) for i in range(12)]
        for t in pool:t.start()
        for t in pool:t.join(1)
        self.assertEqual(link.call.call_count,1)
        self.assertTrue(kb.release_all())
        self.assertFalse(kb.down)
    def test_rejected(self):
        link=Mock()
        link.call.side_effect=TimeoutError
        stop=threading.Event()
        kb=RemoteKeyboard(link,stop_event=stop)
        self.assertFalse(kb.press("left"))
        self.assertTrue(stop.is_set())
        self.assertFalse(kb.down)

from types import SimpleNamespace as NS
import 战斗与巡逻.控制入口 as c
class Routing(unittest.TestCase):
    def test_routes(self):
        self.assertEqual([c.route(*args) for args in [
            ('fixed','full',True,False),('platform','sweep',True,False),
            ('platform','full',True,True),('platform','full',True,False)]],
            ['fixed','single','route','adaptive'])
    def test_mixed(self):
        motion=NS(mob_result_captured_at=c.time.monotonic())
        def rows():
            motion.mob_result_captured_at+=.001
            yield (1,2,3)
        self.assertFalse(c.observe(motion,NS(pid=1),True,rows()).status[-1])

class Feedback(unittest.TestCase):
    def test_results(self):
        o=NS(_results85=c.Results())
        @c.measured
        def step(self,x):
            if x is None:raise TimeoutError
            return x
        with self.assertRaises(TimeoutError):step(o,None)
        self.assertFalse(step(o,False))
        self.assertTrue(step(o,True))
        self.assertEqual([r[1] for r in o._results85.recent],['timeout','false','true'])

class Cancellation(unittest.TestCase):
    def test_held_stop(self):
        stop=threading.Event()
        kb=RemoteKeyboard(NS(),dry_run=True,stop_event=stop)
        self.assertTrue(kb.press("right"))
        stop.set()
        self.assertFalse(kb.press("right"))
        self.assertTrue(kb.release_all())
        self.assertFalse(kb.down)
    def test_routes_dispatch(self):
        api=NS(PATROL_STYLE="full",SMART_PATROL=False,DENSITY_ORDER=False)
        owner=Mock()
        c.dispatch(owner,api,"platform")
        owner.full_patrol_cycle.assert_called_once()
        api.PATROL_STYLE="sweep"
        c.dispatch(owner,api,"platform")
        owner._single85.assert_called_once()
        c.dispatch(owner,api,"fixed")
        owner.tick.assert_called_once()

class Timeline(unittest.TestCase):
    def test_wait(self):
        j=Mock()
        p=c.Phase(j,iter([0,1,2,3,4]).__next__)
        for i in range(4):p.enter('single','观察')
        p.enter('single','攻击')
        self.assertEqual(j.event.call_count,2)
        self.assertEqual(p.totals['观察'],4)

class States(unittest.TestCase):
    def test_precedence(self):
        for index,label in enumerate(["暂停或中断","只看不按","定位异常","接花","攻击","移动","观察"]):
            self.assertEqual(c.resolve_state(index==0,index<=1,index>2,"接花" if index<=3 else "",index<=4,index<=5),label)
    def test_gap(self):
        event=Mock()
        p=c.PauseMonitor()
        for i in range(12):p.sample(i,'观察',1,0,i,event)
        self.assertEqual(event.call_count,1)
        p.sample(12,'攻击',1,0,12,event)
        for i in range(13,18):p.sample(i,'观察',1,10*i,i,event)
        self.assertEqual(event.call_count,1)

class Execution(unittest.TestCase):
    def test_refusal(self):
        o=NS(kb=Mock(),journal=Mock())
        stop=threading.Event()
        o.kb.tap.return_value=False
        self.assertFalse(c.execute(o,'x',stop))
        o.kb.down=set()
        self.assertFalse(c.execute(o,'x',stop,hold=True))
        stop.set()
        self.assertFalse(c.execute(o,'x',stop))
        o.journal.cast.assert_not_called()
    def test_modes(self):
        for hold in (True,False):
            o=NS(kb=RemoteKeyboard(NS(),dry_run=True),journal=Mock())
            self.assertTrue(c.execute(o,'x',threading.Event(),hold=hold))
            self.assertEqual(o.journal.cast.call_count,1)
            self.assertEqual('x' in o.kb.down,hold)

class Cooldown(unittest.TestCase):
    def test_fixed_rejection(self):
        import 战斗与巡逻.核心运行 as bot
        o=NS(motion=Mock(),skill_last={},_pending_skill85=(3,'x'))
        o.motion.attack.return_value=False
        self.assertFalse(bot.Bot._cast_fixed_skill(o,('x',None,.7),10))
        self.assertFalse(o.skill_last)
        self.assertFalse(hasattr(o,'_next_cast'))
        o.motion.attack.return_value=True
        self.assertTrue(bot.Bot._cast_fixed_skill(o,('x',None,.7),11))
        self.assertEqual(o.skill_last,{3:11})
    def test_wrong_key(self):
        o=NS(skill_last={},_pending_skill85=(1,'z'))
        c.commit_skill(o,'x',3)
        self.assertFalse(o.skill_last)

class IdentityRecovery(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from 视觉识别.目标身份 import Identity
        self.w=Identity()
        self.frame=np.zeros((720,1280,3),dtype=np.uint8)
        self.tag=np.random.default_rng(12).integers(0,255,(60,75),dtype=np.uint8)
        self.frame[406:466,163:238]=self.tag[:,:,None]
        self.loc=NS(tag=NS(gray=self.tag),_from_tag=lambda x,y,w,h:((x+w//2,y-6),(x+w//2,y-38),(x,y,w,h)))
        self.md=NS(world_w=1280,world_h=720,center_x=0,center_y=0)
        self.st=NS(ok=True,pid=1,on_ladder=False,scroll_trusted=True,x=200,y=400)
        self.key=(id(self.md),id(self.loc),self.frame.shape,1,False)
        self.ref=(self.key,(1,(0,0),(200,400),self.frame[:,:,0].copy()))
        self.w.anchor85=self.ref
    def recover(self,t):
        return self.w._fresh_tag85(self.frame,self.loc,self.st,self.md,t)
    def test_stale(self):
        self.assertEqual(self.recover(1.3)["feet"],(200,400))
        self.assertIs(self.w.anchor85,self.ref)
        self.assertIsNone(self.recover(2.3))
    def test_duplicate(self):
        self.frame[406:466,253:328]=self.tag[:,:,None]
        self.assertIsNone(self.recover(1.3))
    def test_mismatch(self):
        for field,value in [('ok',False),('pid',2),('on_ladder',True),('scroll_trusted',False)]:
            self.setUp()
            setattr(self.st,field,value)
            self.assertIsNone(self.recover(1.3))
    def test_missing_glyph(self):
        self.frame[406:424]=0
        self.assertIsNone(self.recover(1.3))
    def test_edge(self):
        import numpy as np
        self.frame=np.roll(self.frame,-100,axis=1)
        self.st.x=100
        self.w.anchor85=(self.key,(1,(0,0),(100,400),self.frame[:,:,0]))
        det=NS(candidates71=(self.frame,[(80,340,40,60,.9,"left")]))
        def detect(t):return self.w._edge_match85(self.frame,det,self.loc,self.st,self.md,t)
        self.assertIsNone(detect(2))
        self.assertEqual(detect(2.1)["feet"],(100,400))
        det.candidates71[1].append((81,340,40,60,.9,"right"))
        self.assertIsNone(detect(2.2))
        det.candidates71[1].pop()
        self.assertIsNone(detect(2.3))
        self.assertIsNone(detect(7.2))

class Release(unittest.TestCase):
    def test_stop_on_stuck(self):
        kb=Mock(down={'x'})
        kb.release.return_value=False
        stop=threading.Event()
        with self.assertRaises(RuntimeError):c.end_hold(kb,'x',stop,RuntimeError)
        self.assertTrue(stop.is_set())
        kb.release_all.assert_called_once()
    def test_manual(self):
        kb=Mock(down=set())
        kb.release.return_value=False
        stop=threading.Event()
        c.end_hold(kb,'x',stop,RuntimeError)
        self.assertFalse(stop.is_set())
        kb.release_all.assert_not_called()

class RuntimeSelection(unittest.TestCase):
    def test_reserved_only_after_acceptance(self):
        import 战斗与巡逻.核心运行 as bot
        from unittest.mock import patch
        b=bot.Bot.__new__(bot.Bot)
        b.skill_last={}
        b.motion=Mock()
        skill=dict(key='x',type='aoe',face=False,rx=160,wait=.9,cd=10)
        with patch.multiple(bot,MODE="platform",SKILLS=[skill],DYNAMIC_SKILLS40=False):
            act=c.preview(b,[(5,0),(50,1)])
            self.assertEqual(b.skill_last,{})
            b.motion.attack.return_value=False
            self.assertFalse(b._cast_fixed_skill(act,10))
            self.assertEqual(b.skill_last,{})
            b.motion.attack.return_value=True
            self.assertTrue(b._cast_fixed_skill(act,11))
            self.assertEqual(b.skill_last,{0:11})

class CaptureAge(unittest.TestCase):
    def test_repeat(self):
        import 视觉识别.小地图识别 as mm,numpy as np,战斗与巡逻.站位补扫 as station80
        from unittest.mock import patch
        g=mm.Grabber('offline','wgc')
        g._wgc_hwnd=3
        g._wgc_frame=(10.,np.zeros((40,50,3),np.uint8))
        with patch.object(mm,'time',NS(monotonic=lambda:10.5)):
            for i in range(2):
                self.assertIsNotNone(g._grab_wgc(3,dict(width=50,height=40)))
                self.assertEqual(g.frame_time,10.)
                self.assertFalse(station80.frame_status(NS(mob_result_captured_at=g.frame_time),NS(),True,10.5)[-1])
        with patch.object(mm,'time',NS(monotonic=lambda:10.7)):
            self.assertIsNone(g._grab_wgc(3,{}))
            self.assertIsNone(g.frame_time)
    def test_partial(self):
        a=IdentityRecovery()
        a.setUp()
        def recover():return a.w._parts85(a.frame,a.loc,a.st,a.md,1.1)
        self.assertEqual(recover()['feet'],(200,400))
        a.frame[406:466,253:328]=a.tag[:,:,None]
        self.assertIsNone(recover())
        a.st.pid=2
        self.assertIsNone(recover())
