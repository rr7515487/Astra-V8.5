
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch
from tkinter import ttk
from copy import deepcopy
from types import SimpleNamespace
import 回归测试.测试_路线编辑中心 as base
from 地图与寻路.路线收益 import Model, OPTIONS, segment, skill, valid_plan
from 离线验证.界面交互检查 import _widgets40
import 战斗与巡逻.核心运行 as bot,地图与寻路.寻路层 as nav,json,主窗口与设置.主窗口 as app

ROWS=[dict(key='a',type='single',rx=160,up=45,down=25)]
class Strategy(unittest.TestCase):
    def setUp(self):
        m=bot.MapData('地图库/101030404.json')
        self.m=Model(nav.NavGraph(m,bot.physics(m),bot.EXIT_ABOVE),ROWS)

    def test_tiers(self):
        self.assertEqual(self.m.main,{1,13,24})
        self.assertCountEqual(self.m.base,base.FULL)
        self.assertEqual(self.m.base,tuple(dict.fromkeys(s['p'] for s in self.m.g.auto_patrol())))
        self.assertEqual(sum(map(len,self.m.xs.values())),33)

    def test_skill(self):
        m=self.m
        self.assertFalse(m.covers(11,15))
        m.aoe=True
        m.up=m.down=0
        self.assertFalse(m.covers(11,15))
        m.rx=m.up=m.down=500
        self.assertTrue(m.covers(11,15))
        self.assertFalse(skill([dict(key='',type='aoe')])[3])

    def test_no_single_stop_loop(self):
        self.m.main={1}
        with patch.object(self.m,'covers',return_value=True):
            result=self.m.plan('收益优先',skip=False)
            self.assertGreaterEqual(len(result['route']),2)
        with self.assertRaises(ValueError):self.m.plan('自定义',minimum=99)

    def test_orders(self):
        for opt in OPTIONS:
            r=self.m.plan(opt)
            self.assertTrue(self.m.main.issubset(r['route']))
            self.assertTrue(not r['keep'] or r['after']['rate']>=r['before']['rate'])
            for p in r['route']:
                self.assertIn(str(p),r['hints'])
            if opt in (OPTIONS[0],OPTIONS[2],OPTIONS[3]):self.assertEqual(set(r['route']),set(r['base']))

    def test_segment(self):
        h=dict(direction=1,zones=[0,200,800])
        self.assertEqual(segment(h,12,10,500),200)
        self.assertEqual(segment(h,190,10,500),500)
        self.assertIsNone(segment(h,490,10,500))
        fresh=dict(direction=1,zones=[0,200,800])
        self.assertEqual(segment(fresh,410,10,500),10)
        obj=SimpleNamespace(md=self.m.g.md,_guide85=(1,fresh))
        self.assertEqual(bot.Bot._platform_sweep_target(obj,1,10,(10,500),[],1),200)
        self.assertFalse(valid_plan(dict(route=[1],guide85={'1':h}),[2]))

    def test_refresh(self):
        m=self.m
        self.assertLess(m.run(m.base,True,160)['rate'],m.run(m.base,True,10)['rate'])
        with self.assertRaises(ValueError):m.plan('自定义',refresh=0)

    def test_regression(self):
        with patch.object(self.m,'run',side_effect=lambda r,g,*args:dict(rate=1 if g else 2)):
            self.assertFalse(self.m.plan('收益优先')['keep'])

class Dialog(unittest.TestCase):
    setUp=base.CenterTests.setUp
    tearDown=base.CenterTests.tearDown
    sample=base.CenterTests.sample
    def test_apply(self):
        e=self.sample()
        self.client.skills_by={'platform':ROWS}
        old=deepcopy(e.data)
        win=e.generate()
        buttons={b.cget('text'):b for b in _widgets40(win) if isinstance(b,ttk.Button)}
        buttons['模拟对比'].invoke()
        self.assertFalse(buttons['应用到草稿'].instate(['disabled']))
        with patch('tkinter.messagebox.askyesno',return_value=True):
            buttons['应用到草稿'].invoke()
        self.assertTrue(e.data['guide'])
        self.assertFalse(e.data['smart'] or e.data['density'])
        self.assertEqual(self.client.full_patrol_routes[base.MID],base.FULL)
        e.undo()
        self.assertEqual(e.data,old)
        e.redo()
        self.assertTrue(e.save(),e.msg.get())
        dw=app.App._full_route_dump_times(self.client)
        self.assertTrue(valid_plan(dw[base.MID],self.client.full_patrol_routes[base.MID]))
        self.assertEqual(self.client.route,base.LOOT)

