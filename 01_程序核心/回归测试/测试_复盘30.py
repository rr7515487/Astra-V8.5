
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest, tempfile, threading
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
import 战斗与巡逻.核心运行 as bot,连接与构建.远程连接 as remote
from 战斗与巡逻.智能巡逻 import Planner
from 数据与分析.学习记录 import Learner

class Review(unittest.TestCase):
    def test_expired_trial(self):
        with tempfile.TemporaryDirectory() as d:
            a=Learner(d,['test'],Mock())
            a.mode='自动学习'
            for _ in range(6):a.add('刷新/1',20,12)
            self.assertEqual(a.value('刷新/1',12),14)
            a.trial_start-=91
            self.assertEqual(a.value('刷新/1',12),12)
            self.assertEqual(a.rows['刷新/1']['reverted'],1)

    def test_no_permanent_lock(self):
        p=Planner(NS(platforms=[NS(id=1),NS(id=2)]),[1,2],0)
        p.mem[1].update(1,[1,2,3],50)
        self.assertEqual(p.choose(1,3.4,lambda i:1),1)
        self.assertEqual(p.choose(1,35,lambda i:1),2)

    def test_manual_rejection(self):
        link=Mock()
        link.call.return_value=({'manual':True},b'')
        kb=remote.RemoteKeyboard(link)
        self.assertIs(kb.tap('a'),False)

    def test_buff_suspended(self):
        raw=Mock()
        kb=bot.PortalGuardKb(raw,NS(md=NS(portals=[])),Mock())
        kb._suspended.add('pause')
        motion=Mock(paused=False,looting=False,_lie_hit=False,lie_active=False,manual_takeover=False)
        motion.read.return_value=NS(platform=1,on_ladder=False,ok=True)
        b=NS(motion=motion,buff_last={},kb=kb,log=Mock(),_release_patrol_attack=Mock())
        with patch.object(bot,'BUFFS',[dict(key='a',every=180,delay=.001)]),patch.object(bot,'STOP_EVENT',threading.Event()):
            bot.Bot.buffs(b)
        b._release_patrol_attack.assert_called_once()
        raw.tap.assert_not_called()
        self.assertEqual(b.buff_last,{})

class EmptyEvidence(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from 战斗与巡逻.智能巡逻 import Planner
        self.p=NS(id=1)
        md=NS(platforms=[self.p,NS(id=2)],find_platform=lambda *args:self.p)
        self.plan=Planner(md,[1,2],0)
        self.plan.goal=1
        self.plan.mem[1].update(10,[],100)
        self.st=NS(pid=1,platform=self.p,ok=True,on_ladder=False,x=100)
        graph=Mock(cost_generation=1)
        graph.path.return_value=[]
        self.b=NS(md=md,motion=NS(graph=lambda md:graph,_route_frames=(),route_station_empty=lambda p:False))

    def test_expired_empty(self):
        self.assertFalse(self.plan.switch(self.b,self.st,10.7,100))

    def test_reappearing_group(self):
        self.b.motion._route_frames=((10.2,800,600,(),0,0,((10,20),(40,20))),)
        self.plan.mem[2].update(10.1,[10,30],100)
        self.assertFalse(self.plan.switch(self.b,self.st,10.25,100))
        self.assertEqual(self.plan.mem[1].count,0)

    def test_confirmed_empty(self):
        self.b.motion._route_frames=((10.2,800,600,(),0,0,()),)
        self.b.motion.route_station_empty=lambda p:p.id==1
        self.assertTrue(self.plan.switch(self.b,self.st,10.25,100))
