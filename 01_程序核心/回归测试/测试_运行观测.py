
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest, threading, json
from types import SimpleNamespace as NS
import 数据与分析.运行观测 as pulse85, 地图与寻路.移动边界 as flow85, 战斗与巡逻.控制入口 as control85, 数据与分析.运行报告 as astra_report

class Diagnostics(unittest.TestCase):
    def test_bounded(self):
        p=pulse85.Pulse()
        for i in range(10000):
            p.sample(i*.1,'移动' if i%2 else '攻击',{'left'},i*.1,1,0)
        self.assertEqual(len(p.events),32)
        self.assertLessEqual(len(p.switch),601)
        self.assertEqual(p.count['切换'],9999)
        json.dumps(p.result())

    def test_report(self):
        p=pulse85.Pulse()
        for i in range(10):
            p.sample(i,'移动',{'left'},i,1,0)
            p.speed(130)
        self.assertEqual(p.count['实测移速中位数'],130)
        d=dict(times={},pulse85=p.result(),platforms={1:dict(驻留=31,经验=620)})
        self.assertIn('持续移动',' '.join(astra_report.efficiency(d)))
        self.assertIn('1200',' '.join(astra_report.efficiency(d)))

    def test_interrupt(self):
        for k in ('paused','manual_takeover','lie_active','_lie_hit'):
            obj=NS(**{k:True})
            self.assertFalse(control85.execute(obj,'a',threading.Event()))
            self.assertIsNone(control85.preview(obj,[]))

    def test_climb(self):
        e=NS(kind='grab',to=('L',2))
        nxt=NS(kind='climb_exit',frm=e.to,to=('P',6))
        st=NS(ok=True,on_ladder=False)
        def case(node,verified,t):
            return flow85.passed_rope85(e,nxt,('P',node),verified,st,t,10)
        self.assertTrue(case(6,True,9.9))
        self.assertFalse(case(2,True,9.9) or case(6,None,9.9) or case(6,True,9))

    def test_flip(self):
        p=pulse85.Pulse()
        for i,side in enumerate(['left','left','left','right','right','right','left']):
            p.sample(i/10,'移动',{side},i/10,1,i*2)
        self.assertEqual(p.count['同台快速折返'],1)
        self.assertEqual(p.count['方向反转含转身'],2)

    def test_damage_clock(self):
        from unittest.mock import patch,Mock
        import 战斗与巡逻.核心运行 as bot,战斗与巡逻.站位补扫 as station80
        v=station80.Visit()
        b=Mock()
        b.motion.attack.return_value=True
        v.hit_t[3]=[1700000000,1700000001]
        v.hits[3]=4
        danger=NS(memory=NS(live={(1,3):dict(progress85=7.)}))
        with patch.object(bot,'SKILLS',[]),patch.object(bot,'PATROL_MAX_HITS',8):
            for i in (1,2):
                bot._station_cast(b,v,('a','left',0),1700000001+i*.1,1,NS(),[(3,1,1)],None,None,{},None,7.1,True,danger,[],Mock(),False)
                self.assertEqual(v.hits[3],i)
        b.motion.ignore_track.assert_not_called()

    def test_duplicate_turn(self):
        import 战斗与巡逻.核心运行 as bot
        obj=NS(motion=NS(mob_result_captured_at=10),_patrol_hold_targets=lambda s,k,t:[1]*(4 if k=='right' else 1))
        def turn(t,p):
            return bot.Bot._stabilize_patrol_hold_side(obj,('a','right',0),('a','left'),{},[],p,t)
        _,p=turn(10,None)
        act,p=turn(10.2,p)
        self.assertEqual(act[1],'left')
        obj.motion.mob_result_captured_at=10.21
        self.assertEqual(turn(10.22,p)[0][1],'right')
