
if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path
    if not getattr(_sys, "frozen", False):
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))

import unittest
from pathlib import Path
import json
from contextlib import closing
import 数据与分析.技能目录 as catalog85, 数据与分析.国服数据 as cn_data, 数据与分析.职业预设 as cn_presets

@unittest.skipUnless(Path('国服资料库/国服技能.sqlite').exists(),'需要只读技能库')
class Skills(unittest.TestCase):
    def facts(self,i,l):
        with closing(cn_data.connect()) as db:
            return catalog85.facts(db.execute('select d.*,s.metadata from skill_data d join skills s using(id) where id=? and lv=?',(i,l)).fetchone())

    def test_motion(self):
        for sid in (1311001,1311002):
            for lv in range(1,31):
                self.assertEqual(self.facts(sid,lv)['actions'],('burster1' if lv<=15 else 'burster2',))
        self.assertEqual(self.facts(1311004,30)['weapon'],44)
        self.assertIsNone(self.facts(1311004,30)['recovery_ms'])
        self.assertEqual(self.facts(2111005,10)['boost'],-1)
        self.assertEqual(self.facts(2111005,11)['boost'],-2)
        self.assertEqual(self.facts(2111002,30)['rect'],(-300,-170,300,150))

    def test_weapons(self):
        old=cn_presets.make_preset('cn.warrior.spear.3')
        new=cn_presets.make_preset('cn.warrior.spear.3.pole')
        self.assertEqual([r['cn_id'] for r in old],[1311006,1311003,1311001])
        self.assertEqual([r['cn_id'] for r in new],[1311006,1311004,1311002])
        self.assertEqual(cn_presets.merge_preset(new,new)[1],0)
        self.assertEqual(new[1]['rx'],120)
        self.assertIsNone(self.facts(1311004,30)['rect'])

from 回归测试.测试_设置审查 import Camp as _Camp
class Interface(unittest.TestCase):
    setUp=_Camp.setUp
    tearDown=_Camp.tearDown
    demo=_Camp.demo
    def test_decisions(self):
        from 界面组件.运行看板 import decision,topology
        from types import SimpleNamespace as S
        a=self.demo()
        self.assertTrue(a.map_box.winfo_manager())
        b=S(motion=S(),mini_seen60=(4,1,3),patrol_note=(4,'目标P6','刚刷新'),smart_destination=6)
        st=S(ok=True,pid=1)
        self.assertIn('P6',decision(b,st,True,4.2)[2])
        self.assertNotIn('P6',str(decision(b,st,False,4.2)))
        self.assertNotIn('P6',str(decision(b,st,True,9)))
        topology(a)
        self.root.update_idletasks()
        a.topo_win85.destroy()
del _Camp

class DraftUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_draft(self):
        from 配置与维护.设置草稿 import bounds
        from types import SimpleNamespace
        p=SimpleNamespace(x_min=-100,x_max=100)
        self.assertEqual(bounds(p,'','','',10),(-90,90,0))
        with self.assertRaises(ValueError):bounds(p,'80','55','',10)
        a=self.demo()
        d=a.draft_fields85
        a.show_page('平台巡逻')
        self.assertIn('PLAT_X_MIN',d.fields)
        k=d.active='PLAT_X_MIN'
        d.set(k,'19')
        self.assertEqual(d.values()[k],'19')
        d.undo()
        self.assertEqual(d.values()[k],d.base[k])
        d.diff().destroy()
        a.show_page('共用·进阶')
        d.expert.set(True)
        d.toggle()
        d.refresh()
        self.assertTrue(d.fields)
        a.show_home()
        self.root.update_idletasks()
        self.assertFalse(self.errors)

class LayersUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_layers(self):
        from 地图与寻路.地图图层 import tag_xy
        taken=[]
        self.assertEqual(len({tag_xy(20,20,taken) for i in range(12)}),12)
        a=self.demo()
        e=a.hub85.open('地图编辑中心')
        e.selector.current(1)
        e.change_source()
        self.root.update_idletasks()
        layers=e.layers85
        self.assertTrue(layers.tape)
        layers.seek(.3)
        self.assertTrue(e.canvas.find_withtag('walker'))
        layers.freeze()
        self.assertTrue(layers.compare)
        layers.chosen={1,2}
        before=dict(e.roles)
        layers.apply('辅助')
        self.assertEqual(e.roles[2][0],'辅助')
        e.undo()
        self.assertEqual(before,e.roles)
        layers.fields['刷新点'].set(False)
        layers.change()
        self.assertFalse(self.errors)

class CheckUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_check(self):
        import 配置与维护.启动检查 as launch85
        a=self.demo()
        a.vars['MODE'][0].set('platform')
        a.vars['PLAT_STYLE'][0].set('full')
        a.skills_by['platform']=[dict(cn_id=i,key=k) for i,k in [(1311003,'x'),(1311004,'z')]]
        rows=launch85.results(a)
        self.assertTrue(any('枪和矛' in x[1] for x in rows))
        self.assertFalse(any('拾取' in x[1] for x in rows))
        from unittest.mock import patch
        with patch('配置与维护.启动检查.bot.pick_file',return_value=''):
            self.assertTrue(any(x[0]==2 and x[3]=='LADDER_TEMPLATE' for x in launch85.results(a)))
        a._quick_show_checklist()
        self.root.update_idletasks()
        self.assertIn(a.vars['RUN_MODE'][0].get(),a.q_context.cget('text'))
        self.assertTrue(any('枪和矛' in lab.cget('text') for lab,_ in a.q_checks))
        self.assertFalse(self.errors)

class MiniUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_ribbon(self):
        import 界面组件.迷你面板 as mini60,time
        a=self.demo()
        a.prefs={}
        a.save_ui=a.prefs.__setitem__
        p=mini60.Panel(a)
        p.next_scan=time.monotonic()+500
        p.use_strip(True)
        p.tick()
        self.assertEqual(p.ribbon.winfo_manager(),'pack')
        self.assertIn('HP',p.ribbon_label.cget('text'))
        p.choices['血蓝'].set(False)
        p.next_tick=0
        p.tick()
        self.assertNotIn('HP',p.ribbon_label.cget('text'))
        p.use_strip(False)
        self.assertEqual(p.body.winfo_manager(),'pack')
        p.toggle()
        self.assertTrue(p.small)
        p.win.destroy()

class ScoreUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_score(self):
        from 离线验证.运行评分 import show,metrics,previous,recording
        import tempfile
        d=dict(id='b',key=['map','test']+['']*11,conditions85={'flower':False},times={'移动':50},seconds=60,done=True,
               flowers={'有花秒':10,'无花秒':10,'未知秒':15},xp85={'samples':12,'confirmed':1000,'extra':200},
               counts={'到达':3,'未到达':1},events=[dict(t=42,event='test')])
        a=self.demo()
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            p=Path(tmp)
            (p/'a.json').write_text(json.dumps(dict(d,id='a')))
            self.assertEqual(previous(p,d)['id'],'a')
            self.assertIsNone(previous(p,dict(d,conditions85={'flower':True})))
            self.assertEqual(metrics(d)['确认经验 / 小时'],'60,000')
            self.assertEqual(metrics(d)['寻路到达率'],'75.0%')
            self.assertEqual(metrics(d)['接花覆盖（可判定时段）'],'50.0%')
            (p/'a.mp4.patrol.json').write_text(json.dumps(dict(wall_ms85=[1000,1100,1200])))
            (p/'a.mp4').touch()
            self.assertEqual(recording(p,1080)[1],1)
            self.assertIsNone(recording(p,1300))
            w=show(a,d,p)
            w.update_idletasks()
            w.destroy()

class StyleUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_sort(self):
        import 界面组件.通用控件 as look85
        from tkinter import ttk
        self.assertEqual(look85.fit([-4100,1200],(-1920,0,0,1080),(1180,620)),(-1920,460))
        grid=ttk.Treeview(self.root,columns=('k',))
        for v in ('110','20','9'):grid.insert('','end',values=(v,))
        sort=look85.sortable(grid)
        sort('k')
        self.assertEqual([grid.set(i,'k') for i in grid.get_children()],['9','20','110'])
    def test_old_pages(self):
        a=self.demo()
        for key in a.pages:
            a.show_page(key)
            self.root.update_idletasks()
        a.show_home()
        self.assertFalse(self.errors)

class SamplesUI(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    demo=Interface.demo
    def test_clean_groups(self):
        from 数据与分析.人工观察 import scope,save,read_records,summarize,observation
        import tempfile
        s=scope(dict(job_file='131',id=1311004,lv=30),'角色','01442000','快速矛','base')
        with tempfile.TemporaryDirectory(dir='.') as td:
            f=Path(td)/'isolated.json'
            save(f,s,{'可移动':700,'末次命中':500},'人工样本 A')
            rows=read_records(f)
            self.assertIn('移动后摇   中位 200',summarize(rows,s))
            self.assertEqual('暂无同条件样本',summarize(rows,s[:-1]+['无']))
            with self.assertRaises(ValueError):observation({'可移动':100,'末次命中':300})
            with self.assertRaises(ValueError):observation({'前':'nan'})
    def test_skill_origins(self):
        from 数据与分析.人工观察 import open_samples
        if not cn_data.DB.exists():self.skipTest('需要离线库')
        a=self.demo()
        a._add_job_preset('platform','cn.warrior.spear.3.pole')
        ed=a._sk_ed['platform']
        ed['lst'].selection_clear(0,'end')
        ed['lst'].selection_set(len(a.skills_by['platform'])-2)
        a._sk_do('platform',a._skill_selected)
        w=a._sk_do('platform',catalog85.inspect_draft,a)
        self.assertEqual(ed['cn'][0],1311004)
        with closing(cn_data.connect()) as db:
            r=db.execute('select d.*,s.metadata from skill_data d join skills s using(id) where d.id=1311004 and d.lv=30').fetchone()
        d=open_samples(w,dict(r),'角色',cn_data.DB.parent)
        self.root.update_idletasks()
        d.destroy()
        w.destroy()
        self.assertFalse(self.errors)

class VerifyMaps(unittest.TestCase):
    setUp=Interface.setUp
    tearDown=Interface.tearDown
    def test_preview_both(self):
        import 地图与寻路.地图编辑器 as atlas_editor85, 战斗与巡逻.核心运行 as bot
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        for key,route in [('101030404',[13,15,11,12,1,24]),('200010300',[1,6,7])]:
            with self.subTest(key=key):
                client=NS(root=self.root,md=bot.MapData('地图库/'+key+'.json'),route=[],full_patrol_routes={key:route},full_patrol_dwells={key:[None]*len(route)},hold60={},avoid50={},save_config=Mock(return_value={}))
                e=atlas_editor85.launch(client)
                self.root.update_idletasks()
                e.draw()
                self.assertEqual(len(e.markers),len(route))
                self.assertTrue(e.md.ladders)
                self.assertTrue(e.layers85.tape)
                e.layers85.freeze()
                self.assertTrue(e.layers85.compare)
                e.win.destroy()

    def test_invalid_range(self):
        a=Interface.demo(self)
        a.vars['MODE'][0].set('platform')
        a.vars['PLAT_STYLE'][0].set('sweep')
        a.vars['PLAT_PLATFORM'][0].set('1')
        a.vars['PLAT_X_MIN'][0].set('62')
        a.vars['PLAT_X_MAX'][0].set('17')
        with self.assertRaisesRegex(ValueError,'左右界'):
            a.collect_config()
        a.vars['PLAT_STYLE'][0].set('full')
        a.collect_config()

class SnapshotTests(unittest.TestCase):
    def test_replace_rollback_and_stale(self):
        import tempfile,os,hashlib
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='.') as temp:
            root=Path(temp)
            stage=root/'work'
            stage.mkdir()
            csv=catalog85.CSV_NAME
            db='国服技能.sqlite'
            for name in [db,csv,'上次备份.sqlite']:
                (root/name).write_bytes(b'old')
                (stage/name).write_bytes(b'new')
            sha=hashlib.sha256(b'new').hexdigest()
            (stage/'技能参数索引85.json').write_text(json.dumps(dict(sqlite_sha256=sha,csv_sha256=sha)),encoding='utf8')
            replace=os.replace
            def lock(a,b):
                if b==root/db:raise PermissionError('占用')
                return replace(a,b)
            with patch.object(catalog85.os,'replace',side_effect=lock):
                with self.assertRaises(PermissionError):catalog85.install_snapshot(stage,root)
            self.assertFalse((root/'技能参数索引85.json').exists())
            for name in [db,csv,'上次备份.sqlite']:self.assertEqual((root/name).read_bytes(),b'old')
            (stage/csv).write_bytes(b'new')
            catalog85.install_snapshot(stage,root)
            self.assertFalse(catalog85.check_version(root))
            (root/csv).write_bytes(b'stale')
            self.assertTrue(catalog85.check_version(root))
            with self.assertRaises(ValueError):catalog85.install_snapshot(root,root)

