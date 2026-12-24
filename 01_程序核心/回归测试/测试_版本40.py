
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as N
from pathlib import Path
from tempfile import TemporaryDirectory
import json,time
import 战斗与巡逻.核心运行 as bot,战斗与巡逻.决策层 as decision40,数据与分析.复盘工具 as review40,配置与维护.配置存储 as astra_store

class Test40(TestCase):
    def test_dynamic(self):
        skills=[dict(key='a',type='single',face=False,rx=120,wait=.6),
                dict(key='b',type='aoe',face=False,rx=160,wait=.9,cd=10)]
        b=bot.Bot.__new__(bot.Bot)
        b.skill_last={}
        mobs=[(12,1),(39,0),(45,0)]
        with patch.multiple(bot,MODE='platform',SKILLS=skills,DYNAMIC_SKILLS40=True),patch.object(bot,'big_attack_health_ok',return_value=True):
            self.assertEqual(b.pick_attack(mobs)[0],'b')
            self.assertEqual(b.pick_attack(mobs)[0],'a')
            b.skill_last.clear()
            self.assertEqual(b.pick_attack(mobs[:1])[0],'a')
            bot.DYNAMIC_SKILLS40=False
            self.assertEqual(b.pick_attack(mobs)[0],'a')

    def test_recovery(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'config.json'
            astra_store.save(p,dict(MAP_JSON='old'))
            astra_store.save(p,dict(MAP_JSON='new'))
            (p.parent/'配置备份/astra-999999999999999999999.json').write_text('{')
            self.assertEqual(astra_store.read(astra_store.recovery_candidate(p))['MAP_JSON'],'old')
            self.assertEqual(astra_store.read(p)['MAP_JSON'],'new')

    def test_route(self):
        k=N(mode='自动学习',enabled=lambda k:True,rows={'路线失败/rope':{'x':[1,0,1,0]}})
        self.assertEqual(decision40.route_bias(k,'rope'),2.5)
        self.assertEqual(decision40.route_bias(k,'other'),0)
        k.mode='仅记录'
        self.assertEqual(decision40.route_bias(k,'rope'),0)

    def test_lead(self):
        t=N(tid=1,vx=400,misses=0,fresh=lambda:True)
        self.assertEqual(decision40.lead([t]),{1:20})
        t.misses=1
        self.assertEqual(decision40.lead([t]),{})

    def test_missing(self):
        with TemporaryDirectory() as t:
            self.assertEqual(review40.coverage(t,[]),{})
            self.assertIn('未找到',review40.audit(t,t))
