
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import tkinter as tk
import 地图与寻路.地图导航规则 as a
import 地图与寻路.地图编辑器 as atlas_editor85
import 战斗与巡逻.核心运行 as bot, 地图与寻路.寻路层 as nav, 地图与寻路.平台分析 as platform63

class Atlas(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        p=patch.object(platform63,'FILE',Path(temp.name)/'roles.json')
        p.start()
        self.addCleanup(p.stop)
        self.md=platform63.preview(bot.MapData('地图库/200010300.json'))
        self.g=nav.NavGraph(self.md,bot.physics(self.md,preview=(100,100)))
        self.rules=self.md.atlas85=a.read(self.md)
        self.path=lambda i:self.g.path(('P',1),i,prefer_safe_transfers=True)

    def test_sky(self):
        self.assertEqual([a.name(e.to) for e in self.path(7)],['L3','P5','P7'])
        self.assertFalse(platform63.station(self.md,5))
        self.assertIsNone(self.path(12))
        self.rules['ropes']['L3']='禁用'
        self.assertFalse(any(a.name(e.to)=='L3' for e in self.path(7) or ()))

    def test_permissions(self):
        e=self.path(7)[0]
        for mode,yes in zip(a.PERMS,[True,True,False,False,False]):
            self.rules['ropes']['L3']=mode
            self.assertEqual(a.allowed(e,self.rules),yes)
        self.rules['ropes']['L3']='仅接花'
        self.assertTrue(a.allowed(e,self.rules,True))
        self.assertFalse(a.allowed(e,self.rules))
        self.rules['ropes']['L3']='仅下行'
        self.assertFalse(a.allowed(self.g.edges[('L',3)][0],dict(ropes={'L3':'禁用'})))

    def test_priority_and_block(self):
        src=('P',1)
        end=('P',7)
        cheap=nav.Edge('walk_step',src,end,.2)
        selected=nav.Edge('jump_across',src,end,5)
        self.g.edges={src:[cheap,selected]}
        self.rules['routes']['回正 P1→P7']=[['P1','P7','jump_across']]
        self.assertEqual(self.g.path(src,7),[cheap])
        self.md.recover85=True
        self.assertEqual(self.g.path(src,7),[selected])
        self.assertEqual(self.g.path(src,7,blocked_edges={str(selected)}),[cheap])
        self.g.penalty[str(selected)]=100
        self.assertEqual(self.g.path(src,7),[cheap])
        self.md.avoid50.add(7)
        self.assertIsNone(self.g.path(src,7))

    def test_invalid(self):
        for bad in ([['P1','P7','grab']],[['P1','L3','grab']],[['P1','L3','grab'],['P5','P7','自动']]):
            self.rules['routes']['指定']=bad
            self.assertTrue(a.check(self.g,self.rules))

    def test_legacy_and_conflict(self):
        import json
        f=platform63.FILE
        f.write_text(json.dumps({'100':{'1':['普通',5]}}),encoding='utf8')
        roles=platform63.load(self.md)
        original=(roles,a.read(self.md))
        self.rules['ropes']['L3']='禁用'
        a.save(self.md,roles,self.rules,original)
        self.assertEqual(json.loads(f.read_text(encoding='utf8'))['100']['1'],['普通',5])
        with self.assertRaises(ValueError):
            a.save(self.md,roles,self.rules,original)
        self.assertEqual(platform63.preview(self.md).atlas85,self.rules)

    def test_recovery_runtime(self):
        self.rules['routes']['回正 P1→P7']=[['P1','L3','grab'],['L3','P5','climb_exit'],['P5','P7','jump_across']]
        st=NS(ok=True,on_ladder=False,platform=True,pid=1)
        calls=[]
        def go(md,target):
            calls.append((md.recover85,target))
            return True
        runner=NS(md=self.md,per=NS(last_state=st),motion=NS(go_to_platform=go))
        self.assertTrue(bot.Bot._recover_platform(runner,7))
        self.assertEqual(calls,[(True,7)])
        self.assertFalse(self.md.recover85)
        self.assertIsNone(a.capture(NS(ok=False)))
        self.assertIsNone(a.capture(NS(ok=True,scroll_trusted=False)))

    def test_flower_scope(self):
        def fail(pt,zone):
            self.assertTrue(self.md.flower85)
            raise TimeoutError()
        runner=NS(md=self.md,_reach_flower85=fail)
        self.rules['ropes']['L1']='仅接花'
        with self.assertRaises(TimeoutError):
            bot.Bot._reach_flower(runner,{})
        self.assertFalse(self.md.flower85)

    def test_gui(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        app=NS(root=root,md=self.md,full_patrol_routes={str(self.md.id):[1,6,7]})
        editor=atlas_editor85.Editor(app)
        editor.win.withdraw()
        root.update()
        editor.select('P5')
        editor.pad.delete(0,'end')
        editor.pad.insert(0,'501')
        editor.apply()
        self.assertEqual(editor.roles[5][1],0)
        editor.select('L3')
        editor.role.set('禁用')
        editor.apply()
        editor.end.set('P7')
        self.assertFalse(any(a.name(e.to)=='L3' for e in editor.simulate() or ()))
        editor.undo()
        editor.mode.set('回正')
        editor.toggle()
        for j,n in enumerate(['P1','L3','P5','P7']):
            st=NS(ok=True,x=1,y=1,pid=int(n[1:]),platform=True,on_ladder=n.startswith('L'),ladder=NS(id=3))
            app.atlas_sample85=(time.monotonic()-.4+j*.1,st)
            editor.tick()
        editor.toggle()
        editor.commit()
        self.assertIn('回正 P1→P7',editor.rules['routes'])
        self.assertFalse(editor.audit())
        editor.save()
        self.assertEqual(a.read(self.md),editor.rules)
        self.assertEqual(platform63.load(self.md),editor.roles)
        second=atlas_editor85.Editor(app)
        second.win.withdraw()
        self.assertEqual(second.rules,editor.rules)
        self.assertEqual([a.name(e.to) for e in editor.simulate()],['L3','P5','P7'])
        second.saved.set('回正 P1→P7')
        second.remove()
        second.save()
        self.assertFalse(a.read(self.md)['routes'])
        editor.win.destroy()
        second.win.destroy()

