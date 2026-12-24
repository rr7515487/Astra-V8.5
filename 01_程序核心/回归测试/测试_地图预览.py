
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from copy import deepcopy
import tkinter as tk
import 回归测试.测试_路线编辑中心 as base
import 地图与寻路.路线预览 as rp
import 地图与寻路.地图预览 as map_play85
import 战斗与巡逻.核心运行 as bot

class TestPaths(unittest.TestCase):
    setUp=base.CenterTests.setUp
    tearDown=base.CenterTests.tearDown
    sample=base.CenterTests.sample
    def loot(self):
        e=self.sample()
        self.client.vars={'HOME_PLATFORM':(tk.IntVar(self.root,13),)}
        self.client.v_home_x=tk.StringVar(self.root,'300')
        e.selector.current(1)
        e.change_source()
        return e

    def test_exact(self):
        e=self.loot()
        self.assertEqual(len(e.legs),11)
        self.assertEqual(e.legs[0][0][0][1][0],300)
        self.assertEqual(e.legs[-1][0][-1][2][0],300)
        lines=e.legs[1][0]
        self.assertEqual((lines[0][1][0],lines[-1][-1][0]),(140,1251))
        self.assertEqual(set(l[0] for l in lines),{'平走'})
        self.assertIn('绳梯',{k for leg,_ in e.legs for k,u,v in leg})
        e.rows[0]['x']=400
        e.draw()
        self.assertEqual(e.legs[1][0][0][1][0],400)
        self.assertEqual(e.legs[0][0][-1][2][0],400)
        self.assertFalse(self.errors)

    def test_time_and_coverage(self):
        e=self.loot()
        e.cover85.set(True)
        e.draw()
        self.assertTrue(e.canvas.find_withtag('coverage'))
        self.assertIn('含回程',e.info85.get())
        self.assertEqual(map_play85.times(self.client,[dict(dwell=0),dict(dwell=8),dict(dwell=None)]),12)
        self.client.vars['HOME_PLATFORM'][0].set(999)
        e.draw()
        self.assertEqual(len(e.legs),9)
        self.assertIn('未计往返',e.info85.get())
        self.assertIn('未找到路径',rp.leg(e.loot_graph,e.rows[0],dict(p=999))[0][1])

    def test_sort(self):
        e=self.loot()
        e.rows[2]['dwell']=2.5
        e.rows[0],e.rows[4]=e.rows[4],e.rows[0]
        e.refresh()
        before=deepcopy(e.rows)
        seconds=sum(e.cost85)
        with patch('tkinter.messagebox.askyesno',return_value=True):e.sort_loot()
        self.assertLess(sum(e.cost85),seconds)
        self.assertCountEqual(e.rows,before)
        self.assertEqual(self.client.route,base.LOOT)
        e.undo()
        self.assertEqual(e.rows,before)

    def test_player(self):
        e=self.loot()
        e.run_preview()
        self.assertTrue(e.special85[1])
        e.play_path()
        self.assertIsNotNone(e.play85)
        self.assertTrue(e.canvas.find_withtag('walker'))
        e.switch(0)
        self.assertIsNone(e.play85)
        self.assertFalse(e.canvas.find_withtag('walker'))
        e.selector.current(0)
        e.change_source()
        e.play_path()
        self.assertIsNotNone(e.play85)
        e.stop_path()

    def test_flower(self):
        e=self.loot()
        self.client.flower_point=dict(map=base.MID,p=24,x=550)
        e.flower_path()
        legs,back=e.special85
        self.assertTrue(back)
        self.assertEqual(legs[0][0][-1][2][0],550)
        self.assertEqual(legs[1][0][-1][2][0],140)
        self.assertFalse(e.md.flower85)
        self.client.flower_point['map']='invalid'
        e.flower_path()
        self.assertIn('本图',e.msg.get())

    def test_recovery(self):
        e=self.loot()
        e.recovery_path(['P1','P13','P24'])
        legs,back=e.special85
        self.assertFalse(back)
        self.assertEqual(legs[0][0][-1][-1],legs[1][0][0][1])
        self.assertEqual(e.mode.get(),'回正')
        e.play_path()
        self.assertIsNotNone(e.play85)
        e.stop_path()

    def test_draft_actions(self):
        e=self.loot()
        e.switch(4)
        path=e.graph.path(('P',1),13,prefer_safe_transfers=True)
        self.assertTrue(path)
        def name(node):return node[0]+str(node[1])
        chain=[('P1','自动')]+[(name(x.to),x.kind) for x in path]
        e.set_chain(chain)
        e.run_preview()
        self.assertEqual(len(e.special85[0]),len(path))
        self.assertFalse(any('未找到路径' in s for _,s in e.special85[0]))
        self.assertIn('未找到路径',e.draft85([('P1','自动'),('P13','fake')])[0][1])

    def test_cache(self):
        import 地图与寻路.地图拓扑 as topo,numpy as np
        e=self.loot()
        rows=tuple((r['p'],r['x']) for r in e.rows)
        im=np.zeros((600,820,3),np.uint8)
        def draw(r):
            topo.overlay85(im,e.md,lambda x,y:(round((x+140)*.32),round((y-1100)*.4)),[p for p,x in r],r)
        draw(rows)
        self.assertTrue(im.any())
        legs=topo._preview85.legs
        draw(rows)
        self.assertIs(legs,topo._preview85.legs)
        draw(((13,300),)+rows[1:])
        self.assertEqual(topo._preview85.legs[0][0][0][1][0],300)

    def test_nine_stations(self):
        e=self.loot()
        rows=[dict(p=p,x=x,dwell=i) for i,(p,x) in enumerate(((13,140),(13,1251),(15,1510),(11,1488),(12,1273),(1,1843),(1,-43),(24,329),(24,1376)))]
        sorted_rows,prev,new=rp.optimize(e.loot_graph,rows,dict(p=13,x=140))
        self.assertLessEqual(new,prev)
        self.assertCountEqual(rows,sorted_rows)
        self.assertAlmostEqual(sum(rp.trip(e.loot_graph,sorted_rows,dict(p=13,x=140))[1]),new)

    def test_flower_rope(self):
        e=self.loot()
        rope=next(iter(e.graph.lad.values()))
        self.client.flower_point=dict(map=base.MID,p=None,rope=rope.id,x=rope.x,y=rope.y1)
        self.client.vars.update(FLOWER_LEVEL=(tk.IntVar(self.root,22),),FLOWER_RANGE=(tk.BooleanVar(self.root,True),))
        with patch('视觉识别.神圣祈祷识别.radii',return_value=(300,200)):
            e.flower_path()
        self.assertTrue(e.special85,e.msg.get())
        self.assertFalse(e.md.flower85)

