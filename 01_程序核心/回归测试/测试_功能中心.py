
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import 回归测试.测试_路线编辑中心 as base
from 界面组件.功能中心 import GROUPS, MODES, ANALYSIS, EXTRA
from 界面组件.侧栏导航 import PAGES
from unittest.mock import patch,Mock
from pathlib import Path
from copy import deepcopy
import json,sys,主窗口与设置.主窗口 as app,战斗与巡逻.核心运行 as bot,unittest
MID,FULL,LOOT=base.MID,base.FULL,base.LOOT

class Modules(unittest.TestCase):
    setUp=base.CenterTests.setUp
    tearDown=base.CenterTests.tearDown

    def test_keys(self):
        from 界面组件.功能中心 import key_report
        report=key_report([dict(name='a',key='X'),dict(name='b',key='x'),dict(name='c'),dict(enabled=False,name='d')])
        self.assertIn('重复绑定',report)
        self.assertIn('c 未绑定',report)
        self.assertNotIn('d 未绑定',report)

    def test_centers(self):
        file=self.file
        class Demo(app.App):
            def _load_config(self):
                self._apply_loaded(json.loads(file.read_text(encoding='utf-8-sig')) if file.exists() else dict(
                    PROFILE='offline',RUN_MODE='本机',MAP_JSON='地图库/'+MID+'.json',REMOTE_HOST='',
                    NAMETAG_PATH='',YOLO_MODEL='',PLAYER_BY_YOLO=False,LOOT_ROUTE=deepcopy(LOOT),
                    FULL_PATROL_ROUTES={MID:FULL.copy()}))
            def off(self,*args,**kwargs):pass
            init_panel=refresh_windows=start_preview=_start_hotkeys=_tick=_reload_templates=_run_mode_changed=off
        with patch.dict(sys.modules,{'界面组件.系统托盘':Mock()}),patch('界面组件.操作辅助.install'),patch('界面组件.操作辅助.track'):
            a=Demo(self.root)
            h=a.hub85
            def flush():
                self.root.update_idletasks()
                self.assertFalse(self.errors)
            flush()
            for i,(group,labels) in enumerate(GROUPS.items(),1):
                with self.subTest(group=group):
                    print(i,group,flush=True)
                    if i==1:
                        for mode in ('fixed','platform','grab'):
                            a.vars['MODE'][0].set(mode)
                            a.tree55.click('技能管理')
                            flush()
                            self.assertEqual(h.mode,mode)
                            self.assertEqual(h.active[0],group)
                        with patch.object(bot,'MODE','platform'),patch.object(bot,'PATROL_STYLE','full'),patch.object(a,'mode','bot'):
                            h.open('技能设置')
                            flush()
                            self.assertEqual(h.mode,'platform')
                        from 界面组件.功能中心 import copy_skills
                        with patch.object(a,'skills_by',{'fixed':[dict(name='A'),dict(name='B')],'grab':[dict(name='A',key='x')]}),patch.object(a,'_skills_refresh_all'):
                            self.assertTrue(copy_skills(a,'fixed','grab'))
                            self.assertFalse(copy_skills(a,'fixed','grab'))
                            self.assertEqual(a.skills_by['grab'],[dict(name='A',key='x'),dict(name='B')])
                    if i==2:
                        a.tree55.click('角色方案')
                        flush()
                        self.assertTrue(a._plans60.winfo_exists())
                        a._plans60.destroy()
                    if i==4:
                        with patch('tkinter.messagebox.showinfo') as msg:
                            h.open('运行状态')
                            msg.assert_called_once()
                    if i==5:
                        e=h.open('地图编辑中心')
                        self.assertEqual(e.mode_key,'full')
                        e.close()
                    if i==7:
                        for n in labels[:4]:
                            h.open(n)
                            flush()
                            self.assertEqual(a.tools24.book.index('current'),ANALYSIS.index(n))
                    before=a.vars['MODE'][0].get()
                    for n in labels:
                        if n not in PAGES and n not in EXTRA and n not in MODES:continue
                        h.open(n)
                        flush()
                        if n in MODES:self.assertEqual(h.mode,MODES[n])
                        else:
                            page,part=EXTRA.get(n,PAGES.get(n))
                            self.assertEqual((a._cur_page,a.section55),(page,part))
                            if part:self.assertIn(part,dict(a.jump_targets[page]),n)
                        self.assertEqual(h.active,(group,n))
                        self.assertEqual(a.vars['MODE'][0].get(),before)
            h.open('接花设置')
            flush()
            self.assertIsNotNone(h.timer)
            a.show_home()
            self.assertIsNone(h.timer)
            h.open('定点挂机')
            a._goto_control('定点挂机',dict(a.jump_targets['定点挂机'])['技能'])
            flush()
            self.assertEqual(h.active,('技能管理','定点技能'))
            a.tree55.query.set('接花管理')
            flush()
            self.assertTrue(a.tree55.matches)
            a.tree55.query.set('')
            h.open('接花设置')
            h.open('快速配置')
            flush()
            self.assertIsNone(h.timer)
            for k,v in [('FLOWER_DURATION',137),('FPS_POLICY','45')]:
                a.vars[k][0].set(v)
            from 界面组件.功能中心 import copy_skills
            a.skills_by['fixed'].append(dict(name='验证技能',key='x',type='aoe',rx=100,up=50,down=15,back=0,face=True,wait=.7,cd=0,min=1))
            self.assertTrue(copy_skills(a,'fixed','platform'))
            self.assertEqual(a.vars['LOOT_POLICY85'][0].get(),'智能跟随')
            a.vars['LOOT_POLICY85'][0].set('严格按表')
            a.vars['LOOT_AUTO_TIME85'][0].set(False)
            a.save_config()
            a.vars['LOOT_POLICY85'][0].set('动态规划')
            a.vars['LOOT_AUTO_TIME85'][0].set(True)
            a._load_config()
            self.assertEqual(a.vars['LOOT_POLICY85'][0].get(),'严格按表')
            self.assertFalse(a.vars['LOOT_AUTO_TIME85'][0].get())
            data=json.loads(file.read_text(encoding='utf-8-sig'))
            self.assertEqual(data['FULL_PATROL_ROUTES'][MID],FULL)
            self.assertEqual(int(a.vars['FLOWER_DURATION'][0].get()),137)
            self.assertEqual(a.vars['FPS_POLICY'][0].get(),'45')
            self.assertEqual(data['PLAT_SKILLS'][-1]['name'],'验证技能')
            self.assertEqual(a.skills_by['platform'][-1]['name'],'验证技能')
            self.assertNotIn('验证技能',[x['name'] for x in a.skills_by['grab']])
            self.assertEqual(data['LOOT_ROUTE'][0]['x'],140)

