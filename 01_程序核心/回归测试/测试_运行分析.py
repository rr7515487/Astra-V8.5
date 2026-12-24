
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from types import SimpleNamespace
from 数据与分析.运行分析 import jump_cap,compare,confidence,category
from 数据与分析.运行报告 import efficiency
from 配置与维护.运行会话 import Session
import threading

class Check34(unittest.TestCase):
    def test_isolated_cap(self):
        learn=SimpleNamespace(mode='自动学习',enabled=lambda k:True,rows={'跳距/k':dict(x=[101]*12)})
        self.assertIsNone(jump_cap(learn,'other'))
        self.assertEqual(jump_cap(learn,'k'),101)
        learn.mode='仅记录'
        self.assertIsNone(jump_cap(learn,'k'))
        self.assertEqual(confidence(dict(x=[50,180]*8)),'波动大')

    def test_flower(self):
        from collections import Counter
        s=Session.__new__(Session)
        s.lock=threading.RLock()
        s.flowers=Counter()
        s.flower_trip(False,9,None)
        s.flower_trip(True,11,True)
        lines=efficiency(dict(times={},flowers=s.flowers))
        self.assertIn('50.0%',lines[-2])
        self.assertIn('11.0秒',lines[-1])

    def test_compare(self):
        s=compare(dict(id='a',times=dict(攻击=60,移动=60,暂停或中断=120),platforms={1:dict(经验=10)},counts=dict(到达=3,未到达=1)))
        for v in ['300','50.0%','75.0%']:self.assertIn(v,s)
        self.assertEqual(category('定位未确认'),'定位或画面')

    def test_replay(self):
        import json,tempfile
        from pathlib import Path
        from 战斗与巡逻.巡逻回放 import markers
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a'
            Path(str(p)+'.patrol.json').write_text(json.dumps(dict(frames=10,observations=[[2,'P1'],[11,'P3']])))
            self.assertEqual(markers(p,10,'observations'),[(2,'P1')])
            self.assertEqual(markers(p,10),[])

    def test_nearby_and_old(self):
        from 战斗与巡逻.巡逻精度 import Anchor
        import numpy as np
        a=Anchor()
        image=np.random.default_rng(12).integers(0,255,(120,160,3),dtype=np.uint8)
        p=dict(found=True,feet=(40,60),center=(40,40),tag_box=(30,60,20,14))
        a.update(image,p,1)
        other=dict(p,center=(67,40),tag_box=(57,60,20,14))
        self.assertIsNone(a.update(image,other,.9))
        self.assertEqual(a.update(image,other,1.06)['center'],p['center'])

    def test_plan_copy(self):
        from 主窗口与设置.角色方案 import ProfilesMixin
        from unittest.mock import Mock
        a=SimpleNamespace(mode='idle',plan='A',plans={'A':{'key':'old'},'A-副本':{}},
                          log=Mock(),_plan_refresh_combo=Mock())
        a.save_config=lambda quiet:None
        ProfilesMixin.duplicate_plan(a)
        self.assertEqual(a.plan,'A')
        self.assertEqual(len(a.plans),2)
        def save(quiet):
            a.plans[a.plan]={'key':'edited'}
            return {}
        a.save_config=save
        ProfilesMixin.duplicate_plan(a)
        self.assertEqual(a.plan,'A-副本2')
        self.assertEqual(a.plans['A']['key'],'old')
        self.assertEqual(a.plans[a.plan]['key'],'edited')
