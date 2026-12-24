"""V8.5 R1。只操作临时配置，不启动运行引擎。"""
from pathlib import Path
import shutil, subprocess
from unittest.mock import patch
import multiprocessing as mp
import sys, tempfile, unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from 配置与维护 import 配置存储 as store


def concurrent(path, barrier, name, same):
    rev = store.Revision(store.read(path))
    barrier.wait(10)
    try:
        store.update(path, {'PLANS': {'A': {'X' if same else name: name}}},
                     revision=rev, elapsed=105)
    except BlockingIOError:
        if not same:
            raise
        sys.exit(3)


def hold(path, ready, release):
    with store._writer(path):
        ready.set()
        release.wait(8)


class R1(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'config.json'
        self.data = dict(PLANS={'A':{'X':1,'扩展':False}}, PROFILES={'甲':{'v':1}},
                         TOTAL_RUN_SEC=100, CFG_VER=2, extra=0)
        store.save(self.path, self.data)
        self.rev = store.Revision(self.data)

    def write(self, changes, seconds=100):
        return store.update(self.path, changes, revision=self.rev, elapsed=seconds)

    def external(self, **values):
        store.save(self.path, {**store.read(self.path), **values})

    def reject(self, changes, seconds=100):
        before = store.current(self.path)
        with self.assertRaises(BlockingIOError):
            self.write(changes, seconds)
        self.assertEqual(store.current(self.path), before)

    def test_stale(self):
        self.external(PLANS={'A':{'X':2},'B':{}}, TOTAL_RUN_SEC=150)
        for sec in (105,155):
            cfg = self.write(self.data,sec)
            self.assertEqual(cfg['PLANS'],{'A':{'X':2},'B':{}})
            self.assertEqual(cfg['TOTAL_RUN_SEC'],155)
        self.reject({'PLANS':{'A':{'X':3}}},155)

    def test_merge(self):
        self.external(PLANS={'A':{'X':1,'扩展':True},'B':{}},
                      PROFILES={'甲':{'v':1,'外':2},'乙':{}})
        cfg = self.write(dict(PLANS={'A':{'X':0},'C':{}}, PROFILES={'甲':{'v':3}}))
        self.assertEqual(cfg['PLANS'],{'A':{'X':0,'扩展':True},'B':{},'C':{}})
        self.assertEqual(cfg['PROFILES'],{'甲':{'v':3,'外':2},'乙':{}})
        self.assertEqual(store.read(self.path),cfg)

    def test_delete(self):
        self.external(PLANS={},PROFILES={})
        self.assertEqual(self.write(self.data)['PLANS'],{})
        self.assertEqual(store.read(self.path)['PROFILES'],{})
        self.reject({'PROFILES':{'甲':{'v':2}}})

    def test_rename(self):
        self.external(PLANS={**self.data['PLANS'],'B':{}})
        self.assertEqual(self.write({'PLANS':{'C':{}}})['PLANS'],{'C':{},'B':{}})

    def test_delete_changed(self):
        self.external(PLANS={'A':{'X':2}})
        self.reject({'PLANS':{}})

    def test_collision(self):
        self.external(PROFILES={'甲':{'v':1},'乙':{'z':1}})
        self.reject({'PROFILES':{'甲':{'v':1},'乙':{'z':2}}})

    def test_scalar(self):
        self.external(extra=3)
        self.reject({'extra':4})
        self.assertEqual(self.write({'extra':0})['extra'],3)

    def test_missing(self):
        self.path.unlink()
        self.reject(self.data)
        self.rev = store.Revision({},False)
        store.save(self.path,{'new':1})
        self.reject(self.data)

    def test_elapsed(self):
        self.external(TOTAL_RUN_SEC=120, extra=1)
        self.assertEqual(self.write({},105.75)['TOTAL_RUN_SEC'],125)
        self.assertEqual(self.write({},self.rev.seconds)['TOTAL_RUN_SEC'],125)
        self.assertEqual(self.write({},126.5)['TOTAL_RUN_SEC'],126)
        self.assertEqual(store.read(self.path)['extra'],1)
        self.external(TOTAL_RUN_SEC=100)
        self.reject({},128)

    def test_failure(self):
        old = self.path.read_bytes()
        with patch.object(store.os,'fsync',side_effect=OSError), self.assertRaises(OSError):
            self.write({'extra':1},110)
        self.assertEqual(self.path.read_bytes(),old)
        self.assertEqual(self.write({'extra':1},110)['TOTAL_RUN_SEC'],110)
        self.assertEqual(store.read(store.history(self.path)[0]),self.data)

    def test_replace(self):
        replace = store.os.replace
        def fail(a,b):
            replace(a,b)
            raise OSError('after')
        with patch.object(store.os,'replace',side_effect=fail):
            self.write({},110)
        self.assertEqual(self.write({},110)['TOTAL_RUN_SEC'],110)

    def test_foreign(self):
        real = store.os.fsync
        def edit(fd):
            real(fd)
            self.path.write_bytes(b'{"foreign":true}')
        with patch.object(store.os,'fsync',side_effect=edit), self.assertRaises(BlockingIOError):
            self.write({},110)
        self.assertEqual(store.read(self.path),{'foreign':True})

    def test_future(self):
        self.external(CFG_VER=99)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.write({},110)
        self.assertEqual(self.path.read_bytes(),before)

    def test_legacy(self):
        self.external(TOTAL_RUN_SEC="100")
        cfg = self.write({'CFG_VER':4,'PLANS':{'A':{'X':2}}},101)
        self.assertIs(cfg['PLANS']['A']['扩展'],False)
        self.assertEqual(cfg['TOTAL_RUN_SEC'],101)

    def test_ambiguous(self):
        read, replace = store.current, store.os.replace
        committed = []
        def mark(a,b):
            replace(a,b)
            if b == self.path:
                committed.append(True)
        def unavailable(path):
            if committed:
                raise OSError('readback')
            return read(path)
        self.external(TOTAL_RUN_SEC=150)
        with patch.object(store.os,'replace',side_effect=mark), patch.object(
                store,'current',side_effect=unavailable), self.assertRaises(OSError):
            self.write({},105)
        self.assertEqual(store.read(self.path)['TOTAL_RUN_SEC'],155)
        self.assertEqual(self.write({},105)['TOTAL_RUN_SEC'],155)

    def test_busy(self):
        ctx = mp.get_context('spawn')
        ready, release = ctx.Event(), ctx.Event()
        owner = ctx.Process(target=hold,args=(self.path,ready,release))
        owner.start()
        try:
            self.assertTrue(ready.wait(5))
            self.reject({},105)
        finally:
            release.set()
            owner.join(10)
        self.assertEqual(owner.exitcode,0)
        self.assertEqual(self.write({},105)['TOTAL_RUN_SEC'],105)

    def test_context(self):
        self.external(PLAN='A')
        self.rev = store.Revision(store.read(self.path))
        self.external(PLAN='B', PLANS={'B':{}})
        self.reject({'PLAN':'A','extra':1})
        self.assertEqual(self.write({},108)['TOTAL_RUN_SEC'],108)

    def test_rename_race(self):
        self.external(PLANS={'C':{'X':1}})
        self.reject({'PLANS':{'D':{'X':1}}})

    def test_extension_delete(self):
        self.write({'PLANS':{'A':{'X':2}}})
        self.assertEqual(self.write({'PLANS':{}})['PLANS'],{})

    def test_broken(self):
        self.path.write_bytes(b'{')
        with self.assertRaises(ValueError):
            self.write({},105)
        self.assertEqual(self.path.read_bytes(),b'{')

    def test_window(self):
        from 配置与维护 import 目录布局 as layout
        dst = self.path.parent
        for pattern in ('icon*','地图数据/101030112.json','map_names*.json','map_regions*.json'):
            for source, rel in layout.fixtures(pattern):
                if source.is_file():
                    target = dst / rel
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(layout.locate(source),target)
        for source in Path(__file__).resolve().parents[1].glob('*/*.py'):
            if source.parent.name in ('回归测试','离线验证') or source.parent.name.startswith('.'):
                continue
            target = dst / source.parent.name / source.name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(source,target)
        self.path.unlink()
        result = subprocess.run([sys.executable,'-B','-X','utf8','-c',WINDOW],
                                cwd=dst,capture_output=True,encoding='utf8',timeout=50)
        self.assertEqual(result.returncode,0,result.stdout + result.stderr)


    def race(self, same):
        ctx = mp.get_context('spawn')
        barrier = ctx.Barrier(2)
        jobs = [ctx.Process(target=concurrent,args=(self.path,barrier,n,same)) for n in ('u','v')]
        for job in jobs:
            job.start()
        for job in jobs:
            job.join(15)
            if job.is_alive():
                job.terminate()
                job.join()
        self.assertEqual(sorted(job.exitcode for job in jobs),[0,3 if same else 0])
        cfg = store.read(self.path)
        self.assertEqual(cfg['TOTAL_RUN_SEC'],105 if same else 110)
        if same:
            self.assertIn(cfg['PLANS']['A']['X'],('u','v'))
        else:
            self.assertTrue({'u','v'} <= cfg['PLANS']['A'].keys())

    def test_process_merge(self):
        self.race(False)

    def test_process_conflict(self):
        self.race(True)


WINDOW = """
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
from 主窗口与设置 import 主窗口 as main
from 界面组件 import 系统托盘, 状态面板
from 配置与维护 import 配置存储 as s
path = Path.cwd() / 'window.json'
main.CONFIG_PATH = str(path)
状态面板.PREF = path.with_name('ui.json')
assert main._layout.locate(path) == path
系统托盘.Tray = lambda *a, **k: None
for key in ('refresh_windows','start_preview','_start_hotkeys','_reload_templates','_reload_map','_pump85','_tick'):
    setattr(main.App,key,lambda *a,**k:None)
root = tk.Tk()
with patch.object(main.messagebox,'showerror') as error:
    a = main.App(root)
    root.update()
    a.vars['LOOT_MAX_SEC'][0].set(31)
    assert a.save_config(quiet=True), error.call_args
    initial = s.read(path)
    s.save(path,dict(initial,PLANS={**initial['PLANS'],'外部':{}},TOTAL_RUN_SEC=150))
    a.vars['LOOT_MAX_SEC'][0].set(33)
    assert a.save_config(quiet=True),error.call_args
    assert '外部' in s.read(path)['PLANS'] and a.total_sec == 150
    s.save(path,dict(s.read(path),LOOT_MAX_SEC=45))
    before = path.read_bytes()
    a.vars['LOOT_MAX_SEC'][0].set(39)
    assert a.save_config(quiet=True) is None and error.called and a.dirty
    assert path.read_bytes()==before and int(a.vars['LOOT_MAX_SEC'][0].get())==39
    a.total_sec += 7
    a._save_elapsed85()
    assert s.read(path)['TOTAL_RUN_SEC']==157 and s.read(path)['LOOT_MAX_SEC']==45
    a._load_config()
    assert a.total_sec==157 and '外部' in a.plans and int(a.vars['LOOT_MAX_SEC'][0].get())==45
root.destroy()
"""


if __name__ == '__main__':
    unittest.main(verbosity=2)
