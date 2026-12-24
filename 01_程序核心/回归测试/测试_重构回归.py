
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
from 视觉识别.可见范围 import Sweep

class Coverage(unittest.TestCase):
    def test_half_and_expiry(self):
        sweep=Sweep()
        sweep.bind(1)
        p=NS(id=1,x_min=0,x_max=1600)
        m=NS(route_station_empty=lambda p,x:x[0]==0)
        self.assertFalse(sweep.observe(m,p,[(1,)]*3,1))
        m.route_station_empty=lambda p,x:x[0]>0
        self.assertTrue(sweep.observe(m,p,[(7,)]*3,7))
        self.assertFalse(sweep.complete(7.51,7))
        self.assertFalse(sweep.observe(m,p,[(8,)]*3,8))
        sweep.bind(7)
        self.assertEqual(sweep.times,{})

class Journal(unittest.TestCase):
    def test_partial(self):
        import tempfile,json
        from pathlib import Path
        from audit80.probes import session
        with tempfile.TemporaryDirectory() as tmp:
            s=session(tmp)
            s.root.mkdir(exist_ok=True)
            f=s.root/(s.sid+'.jsonl')
            s.event("校验")
            prefix=(json.dumps(s.pending[0],ensure_ascii=False)+"\\n").encode()
            f.write_bytes(prefix[:-4])
            s._append_batch()
            s.event("重新写入")
            s._append_batch()
            self.assertEqual([json.loads(l)["seq"] for l in f.read_text('utf8').splitlines()],[1,2,3])
            self.assertFalse(s.pending)

    def test_pressure(self):
        import tempfile
        from audit80.probes import session
        with tempfile.TemporaryDirectory() as tmp:
            s=session(tmp)
            for i in range(5000):s.event("状态")
            s.event("结束")
            self.assertEqual(s.pending[-1]["event"],"结束")
            self.assertEqual(len(s.pending)+s.quality["事件未入队"],5002)

class Travel(unittest.TestCase):
    def test_no_double_count(self):
        from 战斗与巡逻.巡逻时间线 import Transfer
        from 战斗与巡逻.智能巡逻 import retry_delay
        runner=NS(journal=Mock())
        t=Transfer(runner,NS(x=0,on_ladder=False,pid=1),7,1)
        t.finish(False)
        t.finish(True)
        self.assertEqual(runner.journal.transfer.call_count,1)
        self.assertFalse(runner.journal.event.call_args.kwargs["已确认出发"])
        self.assertEqual(retry_delay(False,3,False),8)
        self.assertEqual(retry_delay(False,3,True),14)

    def test_route_units(self):
        from 数据与分析.运行报告 import efficiency
        lines=efficiency(dict(times={},transfers={"P1 → P6":{"未到达":1,"中断":2,"到达未复核":3}}))
        self.assertIn("到达 0/1"," ".join(lines))

class Rules(unittest.TestCase):
    def test_visit(self):
        import 战斗与巡逻.站位补扫 as r
        a,b=r.Visit(),r.Visit()
        a.hits[3]=2
        self.assertEqual(b.hits,{})
        s=NS(ok=True,pid=1,x=25,on_ladder=False)
        self.assertIsNone(r.leave(s,1,4,(0,50),2,2,False,False,None,False,False,None,5))
        self.assertEqual(r.leave(s,1,4,(0,50),5,2,False,False,None,False,False,None,5),"done")
        self.assertEqual(r.frame_status(NS(mob_result_captured_at=1),s,True,1.5)[-1],False)
        self.assertEqual(r.nearest_group([(1,-50,0),(2,60,0)],{},10,{},0,True,"right",80,"full")[0],2)

    def test_act_then_release(self):
        import 战斗与巡逻.核心运行 as bot,战斗与巡逻.站位补扫 as station80
        v=station80.Visit()
        runner=Mock()
        with patch.multiple(bot,MODE="platform",SKILLS=[]),patch.object(bot.time,"sleep"):
            stop=bot._station_cast(runner,v,("x","right",.1),4,1,NS(x=10),[],None,None,{},
                                   None,4,True,None,[],None,False)
        runner.motion.attack.assert_called_once_with("x","right")
        self.assertFalse(stop)
        self.assertEqual(v.casts,1)
        self.assertEqual(v.last_seen,4)

    def test_chase(self):
        import 战斗与巡逻.核心运行 as bot,战斗与巡逻.站位补扫 as station80
        v=station80.Visit()
        runner=Mock()
        with patch.object(bot,"PATROL_CHASE_LEAD",False):
            again=bot._station_chase(runner,v,1,NS(x=100),5,(4,180,0),80,(0,600),False,False,lambda x:False,None)
        self.assertTrue(again)
        self.assertEqual(v.chase[0],4)
        runner.motion.walk_to_x.assert_called_once()

class Lifetime(unittest.TestCase):
    def test_session(self):
        import 配置与维护.运行状态 as runtime80
        token=object()
        ui=NS(_active_run80=token,_bot_ended=Mock())
        show=Mock()
        runtime80.finish(ui,object(),True,show)
        ui._bot_ended.assert_not_called()
        runtime80.finish(ui,token,True,show)
        runtime80.finish(ui,token,True,show)
        ui._bot_ended.assert_called_once()
        show.assert_called_once()
        cfg={"skills":[{"level":20}]}
        copy=runtime80.snapshot(cfg)
        cfg["skills"][0]["level"]=1
        self.assertEqual(copy["skills"][0]["level"],20)

    def test_frames(self):
        import 配置与维护.运行状态 as runtime80
        motion=NS()
        self.assertTrue(runtime80.publish(motion,5,None,{}))
        self.assertFalse(runtime80.publish(motion,3,None,{}))
        motion._sstop=True
        self.assertFalse(runtime80.publish(motion,6,None,{}))
        self.assertEqual(motion._direct_player_frame[0],5)

    def test_cleanup(self):
        import 战斗与巡逻.核心运行 as bot
        b=Mock()
        b._run_session80.side_effect=RuntimeError("offline")
        with self.assertRaises(RuntimeError):
            bot.Bot.run(b)
        b.kb.release_all.assert_called_once()
        b.motion.stop_scanner.assert_called_once()
        b.per.stop_async.assert_called_once()
        b.journal.flush.assert_called_once_with(True)

class SplitEvidence(unittest.TestCase):
    def test_lost_sight(self):
        import 战斗与巡逻.核心运行 as bot,战斗与巡逻.智能巡逻 as smart_patrol
        from audit80.probes import md
        for issue in ("occlusion","mob","resume","expired","single","normal"):
            with self.subTest(issue=issue):
                m=NS()
                plan=smart_patrol.Planner(md,[1,6,7],0)
                plan.sweep.bind(1)
                m.route_station_empty=lambda *args:bot.Motion.route_station_empty(m,*args)
                def feed(t,origin,feet=(),mask=()):
                    m._route_frames=tuple((t+delta,1280,720,mask,origin,-180,feet)
                                          for delta in (-.3,-.15,0))
                    with patch.object(bot.time,"monotonic",return_value=t):
                        plan.observe(m,t,120)
                feed(1.,-510)
                if issue=="mob":feed(2.,-510,((0,83),))
                if issue=="resume":m.resume_capture_cutoff=2.
                feed(9. if issue=="expired" else 3., -510 if issue=="single" else -230,
                     mask=((900,190,1170,300),) if issue=="occlusion" else ())
                self.assertEqual(1 in plan.confirmed_empty,issue=="normal")
                self.assertNotEqual(plan.mem[1].count,0)
