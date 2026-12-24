
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import 地图与寻路.移动分析 as m
import 界面组件.状态徽标 as badges60
import 战斗与巡逻.核心运行 as bot
import 战斗与巡逻.巡逻控制 as patrol60
import 数据与分析.收益统计 as yield60
import 地图与寻路.寻路层 as nav


class RuntimeTests(unittest.TestCase):
    def test_calibration(self):
        self.assertEqual(m.calibrated(166,[157]*7),166)
        self.assertEqual(m.calibrated(166,[157]*10+[399,71]),157)
        self.assertEqual(m.calibrated(166,[130,205]*8),166)
        self.assertAlmostEqual(m.calibrated(166,[125]*12),166*.88)
        with patch.multiple(bot,MODE='platform',PATROL_STYLE='full',SPEED_BONUS=0):
            base=bot.physics()['walk']
            with patch.object(bot.time,'monotonic',return_value=100):
                self.assertEqual(bot.Motion._walk60(NS(_speed60=(99,157,base))),157)
                self.assertEqual(bot.Motion._walk60(NS(_speed60=(1,157,base))),base)

    def test_retry(self):
        self.assertEqual([m.retry_distance(70,i) for i in range(3)],[70,61,79])
        self.assertGreaterEqual(m.retry_distance(31,1),28)

    def test_cost_and_recovery(self):
        e=NS(kind='grab',cost=1)
        g=NS(samples={str(e):[]},risk={})
        penalties=[]
        for i in range(3):
            g.samples[str(e)].append((False,2,1))
            penalties.append(nav.NavGraph.extra_seconds(g,e))
        self.assertTrue(0<penalties[0]<penalties[1]<penalties[2])
        g.samples[str(e)].extend([(True,1,1)]*20)
        self.assertLess(nav.NavGraph.extra_seconds(g,e),1)

    def test_attack_edge(self):
        mem=patrol60.TargetMemory()
        for t in (1,1.1):
            mem.bridge('x',t,[(5,119,0)],1,t,False)
        same=[(5,124,0)]
        self.assertTrue(m.boundary_hold(mem,'x',1.2,same,same,1))
        self.assertFalse(m.boundary_hold(mem,'x',1.4,same,same,1))
        self.assertFalse(m.boundary_hold(mem,'x',1.2,same,[(4,123,0)],1))

    def test_map_change(self):
        g=m.MapCheck()
        for stamp in (1,1,1.5):
            self.assertFalse(g.update(('preview','123'),'天空楼梯Ⅰ','天空之城',stamp,stamp))
        self.assertEqual(g.update(('preview','123'),'天空楼梯Ⅰ','天空之城',2,2),'天空之城')
        self.assertTrue(g.active('123',2.1))
        self.assertFalse(g.active('123',5))
        for stamp in (6,7,8):
            self.assertFalse(g.update(('preview','123'),'天空楼梯Ⅰ','天空楼梯I',stamp,stamp))

    def test_yield_cost(self):
        key=['9','角色','','job','','本机','100','100','0','platform','full','p','s']
        data=dict(id='one',key=key,times={'攻击':600},platforms={1:{'驻留':500,'经验':50000,'攻击':410}})
        edge=dict(try_count=10,success=4)
        data['edges']={'rope':edge}
        old=yield60.summarize([],key,data)['9']
        self.assertTrue(old['estimated'])
        self.assertEqual(old['loss'],15)
        edge['failure_seconds']=33
        new=yield60.summarize([],key,data)['9']
        self.assertFalse(new['estimated'])
        self.assertEqual(new['loss'],33)
        self.assertEqual(new['xp'],50000)

    def test_icons(self):
        self.assertEqual(len(set(badges60.sprite(j.name).tobytes() for j in badges60.JOBS)),30)
        self.assertEqual(badges60.resolve('龙骑').name,'龙骑士')
