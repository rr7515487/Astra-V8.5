"""Native Tk editor, isolated config and no game, network or keyboard."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import json, tempfile, time, unittest
from types import SimpleNamespace as NS
from pathlib import Path
from unittest.mock import patch, Mock
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
import 主窗口与设置.主窗口 as app, 战斗与巡逻.核心运行 as bot, 地图与寻路.平台分析 as platform63, 地图与寻路.地图编辑器 as atlas_editor85
from 离线验证.界面交互检查 import _widgets40

MID='101030404'
FULL=[13,15,11,12,1,24]
LOOT=[dict(p=p,x=x,dwell=None) for p,x in zip([13,13,15,11,12,12,1,1,24,24],
    [140,1251,1510,1488,1376,1171,1843,-43,329,1376])]

class CenterTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file=Path(tmp.name)/'work.json'
        def block(*args,**kw):raise AssertionError('禁止输入或网络访问')
        for p in (patch.object(platform63,'FILE',Path(tmp.name)/'roles.json'),
                  patch.object(app,'CONFIG_PATH',self.file),
                  patch('socket.socket.connect',side_effect=block),patch('socket.socket.connect_ex',side_effect=block),
                  patch.object(bot.Keyboard,'_send',side_effect=block),patch('subprocess.Popen',side_effect=block),
                  patch('配置与维护.数据补写.retry',return_value=0),patch('界面组件.桌面工具.Tools.poll',return_value=None),
                  patch.object(app,'ensure_defaults',return_value=None),
                  patch('tkinter.messagebox.showerror',side_effect=block)):
            p.start()
            self.addCleanup(p.stop)
        self.errors=[]
        root=tk.Tk()
        self.root=root
        root.withdraw()
        root.report_callback_exception=lambda t,v,tb:self.errors.append((str(t),str(v)))
        self.addCleanup(root.destroy)
        real=tk.Toplevel.__init__
        def hide(w,*args,**kwargs):
            real(w,*args,**kwargs)
            w.withdraw()
        for p in [patch.object(tk.Toplevel,'__init__',hide),patch.object(tk.Toplevel,'deiconify',lambda w:None)]:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.root.update_idletasks()
        self.assertFalse(self.errors)

    def sample(self):
        root=self.root
        self.client=NS(root=root,md=bot.MapData('地图库/'+MID+'.json'),route=deepcopy(LOOT),
                       full_patrol_routes={MID:FULL.copy()},full_patrol_dwells={MID:[10,20,None,None,30,15]},
                       hold60={},avoid50={},save_config=Mock(return_value={}))
        return atlas_editor85.launch(self.client)

    def test_roundtrip(self):
        e=self.sample()
        e.reorder(0,3)
        self.assertEqual(e.rows[3]['dwell'],10)
        e.undo()
        self.assertEqual(e.rows[0]['p'],13)
        e.redo()
        e.dwell.delete(0,'end')
        e.dwell.insert(0,'3601')
        self.assertFalse(e.edit_stop())
        e.dwell.delete(0,'end')
        e.dwell.insert(0,'30')
        e.threshold.set('6')
        self.assertTrue(e.edit_stop())
        e.selector.current(1)
        e.change_source()
        self.assertEqual(e.rows,LOOT)
        e.xbox.delete(0,'end')
        e.xbox.insert(0,'-99999')
        self.assertFalse(e.edit_stop())
        e.center_stop()
        self.assertEqual(self.client.route,LOOT)
        self.assertTrue(e.save())
        self.assertEqual(self.client.hold60[MID]['13'],6)
        self.assertEqual(self.client.full_patrol_dwells[MID][3],30)
        self.assertIsNone(self.client.route[0]['x'])
        self.assertEqual(self.client.route[1:],LOOT[1:])
        e.close()
        other=atlas_editor85.launch(self.client)
        self.assertEqual(other.rows[3],dict(p=13,x=None,dwell=30))

    def test_conflict_and_rollback(self):
        e=self.sample()
        e.remove_stop()
        self.client.plan='other'
        e.save()
        self.client.save_config.assert_not_called()
        self.client.plan=None
        self.client.save_config.return_value=None
        e.save()
        self.assertEqual(self.client.full_patrol_routes[MID],FULL)
        self.assertTrue(e.dirty())
        self.client.full_patrol_routes[MID].append(3)
        e.save()
        self.assertEqual(self.client.save_config.call_count,1)

    def test_map(self):
        e=self.sample()
        with patch.object(e.canvas,'winfo_width',return_value=950),patch.object(e.canvas,'winfo_height',return_value=640):
            for button in e.tabs:button.invoke()
            e.switch(0)
            self.assertEqual(len(e.markers),6)
            self.assertTrue(e.legs)
            e.run_preview()
            self.assertTrue(e.report.size())
            other=atlas_editor85.launch(self.client,'loot')
            self.assertIs(other,e)
            self.assertEqual(len(e.markers),10)
            x,y=e.markers[0]
            e.route_press(NS(x=x,y=y))
            e.route_move(NS(x=x+22,y=y+13))
            e.link_end(None)
            self.assertNotEqual(e.rows[0],LOOT[0])
            e.undo()
            self.assertEqual(e.rows,LOOT)

    def test_save_pending_and_invalid(self):
        e=self.sample()
        e.dwell.delete(0,'end')
        e.dwell.insert(0,'nan')
        self.assertFalse(e.save())
        self.client.save_config.assert_not_called()
        e.dwell.delete(0,'end')
        e.dwell.insert(0,'27')
        self.assertTrue(e.save())
        self.assertEqual(self.client.full_patrol_dwells[MID][0],27)
        self.assertFalse(self.client.hold60)
        e.selector.current(1)
        e.change_source()
        e.xbox.delete(0,'end')
        e.xbox.insert(0,'155')
        self.assertTrue(e.save())
        self.assertEqual(self.client.route[0]['x'],155)
        self.assertEqual(self.client.full_patrol_dwells[MID][0],27)

    def test_avoid_and_record(self):
        e=self.sample()
        e.draw()
        x,y=e.markers[0]
        e.avoid_platform(NS(x=x,y=y))
        self.assertFalse(e.data['avoid'])
        e.record_click()
        self.assertEqual(e.tab,3)
        for j,pid in enumerate((13,13,15)):
            self.client.atlas_sample85=(time.monotonic()-.4+j*.1,NS(ok=True,on_ladder=False,
                platform=True,pid=pid,x=3,y=10))
            e.tick()
        e.record_click()
        self.assertEqual([n for n,_ in e.chain],['P13','P15'])
        self.assertEqual(e.data['loot'],LOOT)
        self.assertEqual(self.client.full_patrol_routes[MID],FULL)

    def test_app(self):
        import sys
        file=self.file
        class Demo(app.App):
            def _load_config(self):
                cfg=json.loads(file.read_text(encoding='utf-8-sig')) if file.exists() else dict(
                    PROFILE='offline',RUN_MODE='本机',MAP_JSON='地图库/'+MID+'.json',REMOTE_HOST='',
                    NAMETAG_PATH='',YOLO_MODEL='',PLAYER_BY_YOLO=False,LOOT_ROUTE=deepcopy(LOOT),
                    FULL_PATROL_ROUTES={MID:FULL.copy()})
                self._apply_loaded(cfg)
            def off(self,*args,**kwargs):pass
            init_panel=refresh_windows=start_preview=_start_hotkeys=_tick=_reload_templates=_run_mode_changed=off
        with patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch('界面组件.操作辅助.install'),patch('界面组件.操作辅助.track'):
            client=Demo(self.root)
            self.root.update_idletasks()
            self.assertEqual(str(client.md.id),MID)
            buttons=[b for b in _widgets40(self.root) if isinstance(b,ttk.Button) and b.cget('text')=='地图编辑中心']
            self.assertGreaterEqual(len(buttons),2)
            buttons[-1].invoke()
            e=client._center85
            client.open_route_map()
            self.assertIs(e,client._center85)
            self.assertEqual(e.mode_key,'loot')
            buttons[0].invoke()
            self.assertIs(e,client._center85)
            client.open_route_map()
            self.assertEqual(len(e.rows),10)
            e.reorder(0,1)
            e.selector.current(0)
            e.change_source()
            self.assertEqual(len(e.rows),6)
            e.dwell.insert(0,'16')
            e.threshold.set('4')
            self.assertTrue(e.edit_stop())
            self.assertTrue(e.save(),e.msg.get())
            saved=json.loads(file.read_text(encoding='utf-8-sig'))
            self.assertEqual(saved['FULL_PATROL_DWELLS'][MID]['seconds'][0],16)
            self.assertEqual(saved['SMART_HOLD60'][MID]['13'],4)
            self.assertEqual(saved['LOOT_ROUTE'][0]['x'],1251)
            self.assertEqual(saved['FULL_PATROL_ROUTES'][MID],FULL)
            e.close()
            client._load_config()
            e=atlas_editor85.launch(client)
            self.assertEqual(e.rows[0]['dwell'],16)
            self.assertEqual(e.data['loot'][0]['x'],1251)
            e.close()
            from 地图与寻路.路线收益 import Model,valid_plan
            e=atlas_editor85.launch(client)
            result=Model(e.graph,[dict(key='a',type='single',rx=160)]).plan('收益优先')
            self.assertTrue(result['keep'])
            e.use_plan(result)
            self.assertTrue(e.save(),e.msg.get())
            e.close()
            client._load_config()
            guide=valid_plan(client.route_guides85[MID],client.full_patrol_routes[MID])
            self.assertEqual(guide,result['hints'])
            self.assertFalse(client.vars['SMART_PATROL'][0].get())
            self.assertEqual(client.route[0]['x'],1251)

