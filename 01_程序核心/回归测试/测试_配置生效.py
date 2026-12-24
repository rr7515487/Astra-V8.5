"""只在离线验证的临时副本中使用，不启动真实输入或连接。"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from 配置与维护 import 配置存储 as store
from 配置与维护 import 运行状态 as runtime
from 主窗口与设置 import 主窗口 as app
from 战斗与巡逻 import 核心运行 as bot


class ConfigLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'config.json'
        self.ui = SimpleNamespace(mode='idle', log=Mock(), _reload_templates=Mock(),
                                  _deferred80=True, _applied80={'old': True})
        self.ui.apply_config = lambda cfg: app.App.apply_config(self.ui, cfg)
        state = patch.dict(vars(bot), {})
        state.start()
        self.addCleanup(state.stop)

    def test_backup_overflow_and_bad_entry(self):
        folder = self.path.parent / '配置备份'
        folder.mkdir()
        valid = folder / 'astra-1.json'
        valid.write_text('{"PLANS":{}}')
        (folder/'astra-2.json').write_text('{"PLANS":{"x":false}}')
        (folder/'astra-3.json').write_text('{"CFG_VER":1e999,"PLANS":{}}')
        self.assertEqual(store.recovery_candidate(self.path), valid)
        self.assertFalse(self.path.exists())

    def test_version_invalid(self):
        for version in (4.5, True, -1, 'invalid', None):
            self.path.write_text(json.dumps({'CFG_VER': version}))
            with self.assertRaises(ValueError):
                store.read(self.path)

    def test_local_remote_and_mode_migration(self):
        for mode in ('fixed', 'platform', 'grab'):
            for run in ('本机','双机'):
                cfg = dict(MODE=mode, RUN_MODE=run, REMOTE_HOST='offline.invalid',
                           LOOT_EVERY=[220,120], LOOT_MAX_SEC=0)
                values = store.runtime_values(cfg,vars(bot))
                self.assertEqual(values['REMOTE_HOST'],'' if run=='本机' else 'offline.invalid')
                self.assertEqual(values['MODE'],mode)
                self.assertEqual(values['LOOT_EVERY'],(120,220))
                self.assertEqual(cfg['LOOT_EVERY'],[220,120])

    def test_bad_profile(self):
        self.path.write_text('{"PROFILES":{"x":0}}')
        with self.assertRaises(ValueError):
            store.read(self.path)

    def test_normalize_and_isolation(self):
        a = dict(MODE='patrol', RUN_MODE='本机', REMOTE_HOST='example',
                 LOOT_MAX_SEC=0, LOOT_EVERY=[300,30], LOOT_DWELL=[60,0],
                 LOOT_AUTO_TIME85=False, UNKNOWN_ASTRA_TEST=1)
        store.save(self.path, a)
        other = self.path.with_name('other.json')
        store.save(other, {'PLANS':{}})
        cfg = store.normalize(a, strict=True)
        self.ui.apply_config(cfg)
        self.assertEqual((bot.MODE,bot.REMOTE_HOST,bot.LOOT_MAX_SEC),('fixed','',0))
        self.assertEqual(bot.LOOT_EVERY,(30,300))
        self.assertEqual(bot.LOOT_DWELL,(0,60))
        self.assertFalse(bot.LOOT_AUTO_TIME85)
        self.assertFalse(hasattr(bot,'UNKNOWN_ASTRA_TEST'))
        self.assertEqual(store.read(self.path),a)
        self.assertEqual(store.read(other),{'PLANS':{}})

    def test_bounds(self):
        for k,lo,hi,default in [('LOOT_MAX_SEC',0,600,60),('LOOT_VIEW_FRESH',10,600,90)]:
            for v in [lo,hi]:
                self.assertEqual(store.normalize({k:v},strict=True)[k],v)
            for v in [lo-1,hi+1,False,None,'bad',float('inf')]:
                with self.assertRaises(ValueError):
                    store.normalize({k:v},strict=True)
                self.assertEqual(store.normalize({k:v})[k],default)
        self.assertEqual(store.normalize({}),{})

    def test_read_error_retry_latest_once(self):
        u = self.ui
        with patch.object(store,'read',side_effect=OSError):
            self.assertFalse(runtime.retry_saved(u,bot,self.path))
        self.assertTrue(u._deferred80)
        self.assertEqual(u._applied80,{'old':True})
        store.save(self.path,dict(LOOT_MAX_SEC=25))
        store.save(self.path,dict(LOOT_MAX_SEC=33))
        for _ in range(2):
            self.assertTrue(runtime.retry_saved(u,bot,self.path))
        self.assertEqual(bot.LOOT_MAX_SEC,33)
        self.assertFalse(u._deferred80)
        self.assertEqual(u._applied80['LOOT_MAX_SEC'],33)
        u._reload_templates.assert_called_once()

    def test_apply_and_refresh_rollback(self):
        u = self.ui
        old = bot.LOOT_MAX_SEC
        u.player_det = object()
        prior = u.player_det
        store.save(self.path,dict(LOOT_MAX_SEC=47))
        def broken():
            u.player_det = None
            raise RuntimeError('fixture')
        with patch.object(bot,'apply_mode_overrides',side_effect=ValueError):
            self.assertFalse(runtime.retry_saved(u,bot,self.path))
        self.assertEqual(bot.LOOT_MAX_SEC,old)
        for fault in [broken,lambda: False]:
            u._reload_templates = fault
            self.assertFalse(runtime.retry_saved(u,bot,self.path))
            self.assertIs(u.player_det,prior)
            self.assertEqual(bot.LOOT_MAX_SEC,old)
            self.assertTrue(u._deferred80)
            self.assertEqual(u._applied80,{'old':True})
        u._reload_templates = Mock()
        self.assertTrue(runtime.retry_saved(u,bot,self.path))
        self.assertEqual(bot.LOOT_MAX_SEC,47)

    def test_save_b_c_then_stop(self):
        u = self.ui
        u.mode='bot'
        u.hold60={}
        u.collect_config=Mock(side_effect=[{'LOOT_MAX_SEC':31},{'LOOT_MAX_SEC':42}])
        old=bot.LOOT_MAX_SEC
        store.save(self.path,dict(UNKNOWN_ASTRA_TEST='retained'))
        with patch.object(app,'CONFIG_PATH',str(self.path)),patch('界面组件.界面框架60.baseline'):
            for value in (31,42):
                self.assertEqual(app.App.save_config(u,quiet=True)['LOOT_MAX_SEC'],value)
                self.assertTrue(u._deferred80)
                self.assertEqual(bot.LOOT_MAX_SEC,old)
            self.assertFalse(runtime.retry_saved(u,bot,self.path))
            u.mode='idle'
            self.assertTrue(runtime.retry_saved(u,bot,self.path))
        self.assertEqual(bot.LOOT_MAX_SEC,42)
        self.assertEqual(store.read(self.path)['UNKNOWN_ASTRA_TEST'],'retained')
        self.assertFalse(hasattr(bot,'UNKNOWN_ASTRA_TEST'))


    def test_restart_isolated(self):
        import subprocess, sys
        # 在验收副本内启动新解释器。禁止对维护目录执行此测试。
        root = Path(__file__).resolve().parents[1]
        if not root.name.startswith('review85_') or (root.parent/'02_配置与数据').exists():
            self.skipTest('仅限临时副本')
        config = root/'config.json'
        before = config.read_bytes() if config.exists() else None
        try:
            store.save(config,dict(LOOT_MAX_SEC=0, LOOT_VIEW_FRESH=600, LOOT_DWELL=[5,1],
                                   MODE='patrol', RUN_MODE='本机', REMOTE_HOST='unused',
                                   EXP_STALL_SEC=71, ALERT_SOUND='offline.wav',
                                   FACING_FUSE=False, BOX_FACE_CORR=False, PLAYER_BY_YOLO=False))
            code = ("import 战斗与巡逻.核心运行 as b; "
                    "assert not b._CONFIG_ERROR and b.LOOT_MAX_SEC==0 and b.LOOT_VIEW_FRESH==600; "
                    "assert b.EXP_STALL_SEC==71 and b.ALERT_SOUND=='offline.wav'; "
                    "assert not b.FACING_FUSE and not b.BOX_FACE_CORR and not b.PLAYER_BY_YOLO; "
                    "assert b.LOOT_DWELL==(1,5) and b.MODE=='fixed' and b.REMOTE_HOST==''")
            subprocess.run([sys.executable,'-B','-X','utf8','-c',code],cwd=root,check=True,timeout=45)
        finally:
            if before is not None:
                store.atomic(config,before)
            else:
                config.unlink(missing_ok=True)

    def test_zero_or_skipped_suite(self):
        from 离线验证.界面检查 import summarize
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertNotEqual(summarize('Ran 0 tests in 0.00s',0),0)
            self.assertNotEqual(summarize('Ran 1 test in 0.01s\nOK (skipped=1)',0),0)
            self.assertNotEqual(summarize('',0),0)
            self.assertNotEqual(summarize('Ran 1 test in 0.01s',0,['回归测试.测试_空模块']),0)
            self.assertEqual(summarize('Ran 2 tests in 0.02s\nOK (skipped=1)',0),0)
            self.assertEqual(summarize('Ran 1 test in 0.01s',1),1)


from 回归测试 import 测试_设置审查 as fixtures


class TkLifecycle(unittest.TestCase):
    setUp = fixtures.Camp.setUp
    tearDown = fixtures.Camp.tearDown
    demo = fixtures.Camp.demo

    def test_actual_stop_retry_button(self):
        a = self.demo()
        a.mode = 'bot'
        old = bot.LOOT_MAX_SEC
        for value in (31,42):
            a.vars['LOOT_MAX_SEC'][0].set(value)
            a.save85.invoke()
            self.assertEqual(store.read(self.file)['LOOT_MAX_SEC'],value)
            self.assertEqual(bot.LOOT_MAX_SEC,old)
        a.session_start = None
        with patch('数据与分析.效率对比.finish'), patch('数据与分析.历史记录.flush'), \
             patch.object(store,'read',side_effect=OSError('offline')):
            a._bot_ended()
        self.assertEqual(a.mode,'idle')
        self.assertTrue(a._deferred80)
        self.assertEqual(a._apply_error85,'读取配置')
        a.tree55.paint()
        self.assertEqual(a.save85.cget('text'),'重试生效')
        disk = self.file.read_bytes()
        with patch.object(app,'toast'),patch.object(a,'_reload_templates') as reload:
            a.save85.invoke()
            reload.assert_called_once()
        self.assertFalse(a._deferred80)
        self.assertEqual(bot.LOOT_MAX_SEC,42)
        self.assertEqual(self.file.read_bytes(),disk)

    def test_idle_retry_after_refresh(self):
        a = self.demo()
        a.mode = 'idle'
        a.vars['LOOT_MAX_SEC'][0].set(32)
        a._deferred80=True
        old = bot.LOOT_MAX_SEC
        with patch.object(a,'_reload_templates',return_value=False):
            self.assertIsNone(a.save_config(quiet=True))
        self.assertEqual(a._apply_error85,'刷新模板')
        self.assertEqual(bot.LOOT_MAX_SEC,old)
        self.assertEqual(store.read(self.file)['LOOT_MAX_SEC'],32)
        with patch.object(app,'toast'):
            a.save85.invoke()
        self.assertEqual(bot.LOOT_MAX_SEC,32)
        self.assertFalse(a._deferred80)

class Persistence85(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)/'临时验证'
        self.base.mkdir()
        self.path = self.base/'config.json'

    def session(self):
        from 配置与维护.运行会话 import Session
        api = SimpleNamespace(_app_dir=lambda:str(self.base), SKILLS=[], REMOTE_HOST='',
            SPEED_PCT=100, JUMP_PCT=100, SPEED_BONUS=0, MODE='platform', PATROL_STYLE='full')
        return Session(SimpleNamespace(md=SimpleNamespace(id=7), log=Mock()), api)

    def test_batch_replay(self):
        s = self.session()
        s.event('验证')
        rows = s.pending[:]
        s.flush()
        s.pending.extend(rows)
        s.event('后续')
        s.flush(True)
        path = s.root/(s.sid+'.jsonl')
        self.assertEqual([json.loads(x)['seq'] for x in path.read_bytes().splitlines()],[1,2,3])
        self.assertTrue(s._final_save85)
        self.assertEqual(s._last_batch85,(s.sid,3,3))

    def test_conflicting_replay(self):
        s = self.session()
        row = dict(s.pending[0])
        s.flush()
        path = s.root/(s.sid+'.jsonl')
        before = path.read_bytes()
        s.pending.append(dict(row,event='不同'))
        s.flush(True)
        self.assertFalse(s._final_save85)
        self.assertEqual(path.read_bytes(),before)
        self.assertTrue(s.pending)

    def test_post_sync_replay(self):
        s = self.session()
        with patch('配置与维护.运行会话.os.fsync',side_effect=OSError('private')):
            s.flush(True)
        self.assertTrue(s.pending)
        s.event('继续')
        s.flush(True)
        self.assertTrue(s._final_save85)
        self.assertTrue(s.error)
        self.assertEqual(len((s.root/(s.sid+'.jsonl')).read_bytes().splitlines()),2)
        self.assertNotIn('private',str(s.b.log.call_args_list))

    def test_failed_learning(self):
        s = self.session()
        with patch.object(s.learn,'save',side_effect=OSError),patch('数据与分析.运行报告.trim') as trim:
            s.flush(True)
            trim.assert_not_called()
        self.assertTrue((s.root/(s.sid+'.json')).exists())
        self.assertTrue((s.root/(s.sid+'.txt')).exists())
        self.assertFalse(s._final_save85)
        self.assertEqual(s._storage85['learning'],'OSError')
        self.assertEqual(s._storage85['cleanup'],'skipped')

    def test_report_retry(self):
        s = self.session()
        with patch('数据与分析.运行报告.report',side_effect=ValueError),patch('数据与分析.运行报告.trim') as trim:
            s.flush(True)
            trim.assert_not_called()
        path = s.root/(s.sid+'.jsonl')
        before = path.read_bytes()
        self.assertFalse(s._final_save85)
        self.assertEqual(s._storage85['text'],'ValueError')
        s.flush(True)
        self.assertEqual(path.read_bytes(),before)
        self.assertTrue(s._final_save85)
        self.assertTrue(s.error)
        self.assertEqual(s._storage85['batch'],'unchanged')

    def test_verify_before_trim(self):
        s = self.session()
        with patch('配置与维护.运行会话.atomic'),patch('数据与分析.运行报告.trim') as trim:
            s.flush(True)
            trim.assert_not_called()
        self.assertFalse(s._final_save85)
        self.assertTrue((s.root/(s.sid+'.txt')).exists())

    def test_cleanup_failure(self):
        s = self.session()
        with patch('数据与分析.运行报告.trim',side_effect=PermissionError):
            s.flush(True)
        self.assertFalse(s._final_save85)
        self.assertEqual(s._storage85['cleanup'],'PermissionError')
        s.flush(True)
        self.assertTrue(s._final_save85)
        self.assertTrue(s.error)

    def test_bad_log(self):
        s = self.session()
        s.b.log.side_effect = RuntimeError('private')
        with patch.object(s.learn,'save',side_effect=OSError):
            s.flush(True)
        self.assertFalse(s._final_save85)

    def test_no_change(self):
        cfg = dict(PLANS={}, CFG_VER=4)
        store.save(self.path,cfg)
        with patch.object(store,'atomic') as write:
            store.save(self.path,cfg)
            write.assert_not_called()

    def test_backup_failure(self):
        store.save(self.path,{'PLANS':{}})
        before = self.path.read_bytes()
        with patch.object(store,'atomic',side_effect=OSError),self.assertRaises(OSError):
            store.save(self.path,{'PROFILE':'甲'})
        self.assertEqual(before,self.path.read_bytes())

    def test_after_replace(self):
        real = store.os.replace
        def interrupted(a,b):
            real(a,b)
            raise OSError('internal')
        with patch.object(store.os,'replace',side_effect=interrupted):
            store.save(self.path,{'CFG_VER':4})
        self.assertEqual(store.read(self.path),{'CFG_VER':4})

    def test_unknown_nested(self):
        store.save(self.path,{'PLANS':{'甲':{'扩展':False},'删':{}},'PROFILES':{'乙':{'扩展':0}},'用户':1})
        store.update(self.path,{'PLANS':{'甲':{'A':1}},'PROFILES':{'乙':{'B':2}}})
        data = store.read(self.path)
        self.assertIs(data['PLANS']['甲']['扩展'],False)
        self.assertEqual(data['PROFILES']['乙']['扩展'],0)
        self.assertNotIn('删',data['PLANS'])
        self.assertEqual(data['用户'],1)

    def test_cross_plan_retry(self):
        ui = SimpleNamespace(mode='idle',plan='甲',profile='乙',_deferred80=True,
                             log=Mock(),apply_config=Mock(),_reload_templates=Mock())
        for plan,role in [('丙','乙'),('甲','丙')]:
            store.save(self.path,dict(PLAN=plan,PROFILE=role))
            self.assertFalse(runtime.retry_saved(ui,bot,self.path))
        ui.apply_config.assert_not_called()

    def test_reentrant_switch(self):
        ui = SimpleNamespace(mode='idle',plan='甲',profile='乙',log=Mock(),apply_config=Mock())
        ui._reload_templates = lambda:setattr(ui,'plan','丙')
        self.assertFalse(runtime.commit_saved(ui,bot,dict(PLAN='甲',PROFILE='乙'),refresh=True))
        self.assertTrue(ui._deferred80)

    def test_save_failure_status(self):
        ui = SimpleNamespace(collect_config=lambda:dict(PLAN='甲'), log=Mock(),mode='idle')
        with patch.object(app,'CONFIG_PATH',str(self.path)),patch.object(store,'save',side_effect=OSError('secret')),patch.object(app.messagebox,'showerror') as msg,patch.object(app,'log_exception'):
            self.assertIsNone(app.App.save_config(ui,quiet=True))
            self.assertNotIn('secret',str(msg.call_args))
        self.assertTrue(ui.dirty)
        self.assertEqual(ui._config_status85,'save_failed')

    def test_truncated_journal(self):
        s = self.session()
        s.flush()
        (s.root/(s.sid+'.jsonl')).write_bytes(b'')
        with patch('数据与分析.运行报告.trim') as trim:
            s.flush(True)
            trim.assert_not_called()
        self.assertFalse(s._final_save85)

    def test_bad_learning_archive(self):
        s = self.session()
        s.learn.path.parent.mkdir(exist_ok=True)
        s.learn.path.write_bytes(b'{')
        s.learn.add('滑行',12)
        s.flush(True)
        self.assertFalse(s._final_save85)
        self.assertTrue(s.learn.dirty)
        self.assertEqual(s.learn.path.read_bytes(),b'{')

    def test_stale_learning(self):
        s = self.session()
        b = self.session()
        s.learn.add('滑行',12)
        s.learn.save()
        before = s.learn.path.read_bytes()
        b.learn.add('滑行',10)
        b.flush(True)
        self.assertFalse(b._final_save85)
        self.assertEqual(s.learn.path.read_bytes(),before)

    def test_config_race(self):
        store.save(self.path,{'PLANS':{}})
        real = store.os.fsync
        def change(fd):
            real(fd)
            self.path.write_bytes(b'{"external":1}')
        with patch.object(store.os,'fsync',side_effect=change),self.assertRaises(BlockingIOError):
            store.update(self.path,{'UPDATE':True})
        self.assertEqual(store.read(self.path),{'external':1})

    def test_late_callback(self):
        ui = SimpleNamespace(mode='idle',plan='甲',_closing=True,_deferred80=True,
                             log=Mock(),apply_config=Mock(),_reload_templates=Mock())
        store.save(self.path,dict(PLAN='甲'))
        self.assertFalse(runtime.retry_saved(ui,bot,self.path))
        ui.apply_config.assert_not_called()
