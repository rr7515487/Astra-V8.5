
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

from 回归测试.测试_功能中心 import app,base,patch,Mock,sys,unittest,json,GROUPS
import 配置与维护.设置审查 as review
from 离线验证.界面交互检查 import _widgets40
import tkinter as tk
import math
from copy import deepcopy
class Camp(unittest.TestCase):
    setUp=base.CenterTests.setUp
    tearDown=base.CenterTests.tearDown
    def demo(self):
        file=self.file
        class Demo(app.App):
            def _load_config(self):
                self._apply_loaded(json.loads(file.read_text(encoding='utf-8-sig')) if file.exists() else dict(
                    PROFILE='offline',RUN_MODE='本机',MAP_JSON='地图数据/101030112.json',REMOTE_HOST='',
                    NAMETAG_PATH='',YOLO_MODEL='',PLAYER_BY_YOLO=False,MODE='fixed',HOME_PLATFORM=1,HOME_X=13,
                    SPEED_PCT=133,JUMP_PCT=120,SPEED_BONUS=10,NAV_MODE='graph',
                    LOOT_ROUTE=[7,6,4,2,3,5],LOOT_DWELL=[2.5,4.0]))
            def off(self,*args,**kwargs):pass
            init_panel=refresh_windows=start_preview=_start_hotkeys=_tick=_reload_templates=_run_mode_changed=off
        for p in [patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch('界面组件.操作辅助.install'),patch('界面组件.操作辅助.track'),patch('tkinter.messagebox.askyesno',return_value=True),patch('tkinter.messagebox.showinfo'),patch('tkinter.messagebox.showwarning')]:
            p.start()
            self.addCleanup(p.stop)
        import 战斗与巡逻.核心运行 as bot
        state=patch.dict(vars(bot),{})
        state.start()
        self.addCleanup(state.stop)
        a=Demo(self.root)
        self.root.update_idletasks()
        return a
    def test_camp(self):
        a=self.demo()
        def openmap():
            e=a.hub85.open('地图编辑中心')
            e.selector.current(1)
            e.change_source()
            self.root.update_idletasks()
            return e
        e=openmap()
        def click(name):
            w=next(w for w in _widgets40(e.win) if hasattr(w,'invoke') and 'text' in w.keys() and w.cget('text').strip()==name)
            w.invoke()
            self.root.update_idletasks()
            print(name,e.msg.get(),flush=True)
        print('camp',a.md.id,e.rows,e.info85.get(),flush=True)
        self.assertEqual(str(a.md.id),'101030112')
        self.assertEqual(len(e.legs),7)
        import 战斗与巡逻.核心运行 as bot
        expected=bot.physics(a.md,preview=(133,120),preview_bonus=10)
        self.assertAlmostEqual(e.loot_graph.ph['walk'],expected['walk'])
        self.assertAlmostEqual(e.loot_graph.ph['v0'],expected['v0'])
        self.assertTrue(all(map(math.isfinite,e.cost85)))
        orig=deepcopy(e.rows)
        click('拾取范围')
        self.assertTrue(e.canvas.find_withtag('coverage'))
        click('播放路径')
        e.stop_path()
        e.dwell.delete(0,'end')
        e.dwell.insert(0,'2.5')
        click('应用本站')
        self.assertEqual(e.rows[0]['dwell'],2.5)
        click('撤销')
        self.assertEqual(e.rows,orig)
        click('重做')
        saved=deepcopy(e.rows)
        for answer in (None,True,False):
            with patch('tkinter.messagebox.askyesnocancel',return_value=answer) as ask:
                click('生成路线')
                self.assertIn('覆盖',ask.call_args.args[1])
            if answer is not None:
                self.assertEqual(len(e.rows),8)
                click('撤销')
                self.assertIn('已撤销',e.msg.get())
            self.assertEqual(e.rows,saved)
        click('保存设置')
        e.close()
        print('json',json.loads(self.file.read_text('utf-8-sig'))['LOOT_ROUTE'])
        a._load_config()
        e=openmap()
        self.assertEqual(e.rows,saved)
        e.close()
    def test_modes(self):
        a=self.demo()
        for mode in ('动态规划','严格按表','智能跟随'):
            a.vars['LOOT_POLICY85'][0].set(mode)
            a.save_config()
            a.vars['LOOT_POLICY85'][0].set('')
            a._load_config()
            self.assertEqual(a.vars['LOOT_POLICY85'][0].get(),mode)
        print('groups',list(GROUPS))

    def test_bounds(self):
        a=self.demo()
        self.assertTrue(a.save_config())
        disk=self.file.read_bytes()
        for key,value in [('LOOT_MAX_SEC',-1),('LOOT_MAX_SEC',601),('LOOT_VIEW_FRESH',0),('LOOT_VIEW_FRESH',601),('LOOT_MAX_SEC','Inf')]:
            var=a.vars[key][0]
            w=next(w for w in _widgets40(a.root) if 'textvariable' in w.keys() and str(w.cget('textvariable'))==str(var))
            old=w.get()
            w.delete(0,'end')
            w.insert(0,str(value))
            with patch('tkinter.messagebox.showerror') as msg:
                self.assertIsNone(a.save_config())
                self.assertTrue(msg.called)
            self.assertEqual(self.file.read_bytes(),disk)
            w.delete(0,'end')
            w.insert(0,old)
        self.assertEqual(review.sanitize({'LOOT_MAX_SEC':-1})['LOOT_MAX_SEC'],60)
        self.assertEqual(review.sanitize({'LOOT_MAX_SEC':0})['LOOT_MAX_SEC'],0)

    def test_history(self):
        a=self.demo()
        var=a.vars['LOOT_MAX_SEC'][0]
        var.set(88)
        self.assertTrue(a.save_config())
        var.set(123)
        self.assertTrue(a.save_config())
        disk=self.file.read_bytes()
        win=review.history(a,self.file)
        btn=next(w for w in _widgets40(win) if 'text' in w.keys() and w.cget('text')=='恢复到草稿')
        btn.invoke()
        self.assertTrue(a.dirty)
        self.assertEqual(var.get(),88)
        self.assertEqual(disk,self.file.read_bytes())
        self.assertTrue(a.save_config())
        a._load_config()
        self.assertEqual(var.get(),88)
        with patch.object(a,'mode','bot'):
            with self.assertRaises(ValueError):review.restore(a,{})


    def test_main_redo(self):
        import 界面组件.操作辅助 as ease45
        track=ease45.track
        a=self.demo()
        a.plan=''
        with patch.object(ease45,'prefs',return_value=self.file),patch.object(ease45,'track',track):
            track(a)
            original=deepcopy(a.route)
            a.route.pop()
            track(a)
            ease45.restore(a,True)
            self.assertEqual(a.route,original)
            ease45.restore(a,'redo')
            self.assertEqual(a.route,original[:-1])
            ease45.restore(a,True)
            a.route.pop(0)
            track(a)
            self.assertFalse(a.redo85)
    def test_restore_rollback(self):
        a=self.demo()
        self.assertTrue(a.save_config())
        old=self.file.read_bytes()
        cfg=json.loads(old)
        original=cfg['LOOT_MAX_SEC']
        cfg.update(LOOT_MAX_SEC=155,REMOTE_HOST='invalid.local',MAP_JSON='地图数据/no_such_map.json')
        with self.assertRaises(ValueError):review.restore(a,cfg)
        self.assertEqual(a.vars['LOOT_MAX_SEC'][0].get(),original)
        self.assertEqual(str(a.md.id),'101030112')
        self.assertEqual(self.file.read_bytes(),old)
        cfg['MAP_JSON']='地图数据/101030112.json'
        review.restore(a,cfg)
        self.assertNotEqual(a.vars['REMOTE_HOST'][0].get(),'invalid.local')
        self.assertEqual(a.vars['LOOT_MAX_SEC'][0].get(),155)
