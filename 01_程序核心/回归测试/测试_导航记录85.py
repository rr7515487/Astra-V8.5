"""只使用临时路线记录、固定时钟和模拟输入。"""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import 战斗与巡逻.核心运行 as core


class Records(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / 'fixture.json'
        self.m = core.Motion.__new__(core.Motion)
        self.m._risk_file = lambda: self.file
        self.md = NS(id=7)
        self.ver = core.ROUTE_RISK_VER
        clock = patch.object(core.time, 'time', return_value=1000.)
        clock.start()
        self.addCleanup(clock.stop)

    def write(self, obj):
        self.file.write_text(json.dumps(obj), 'utf8')

    def test_empty(self):
        for raw in (None, '', '{'):
            if raw is not None:
                self.file.write_text(raw, 'utf8')
            self.m._risk_t = {'stale': 1}
            self.assertEqual(self.m._load_risk(self.md), {})
            self.assertEqual(self.m._risk_t, {})

    def test_old(self):
        self.write({'_ver': 'old', '7': {'x': [8, 1000]}})
        before = self.file.read_bytes()
        self.assertEqual(self.m._load_risk(self.md), {})
        self.assertEqual(self.file.read_bytes(), before)

    def test_invalid_shape(self):
        for obj in ([], {'_ver':self.ver,'7':[]}, {'_ver':self.ver,'7':{'x':[1]}},
                    {'_ver':self.ver,'7':{'x':[None,1]}}):
            self.write(obj)
            self.m._risk_t = {'unchanged':9}
            self.assertEqual(self.m._load_risk(self.md), {})
            self.assertEqual(self.m._risk_t, {})
            self.assertFalse(self.m._risk_source85.writable)

    def test_maps(self):
        self.write({'_ver': self.ver, '7': {'a': [2, 1000]}, '8': {'b': [8, 1000]}})
        for mid, expected in [(7, {'a': 2}), ('8', {'b': 8}), (9, {}), (7, {'a': 2})]:
            self.assertEqual(self.m._load_risk(NS(id=mid)), expected)
            self.assertEqual(self.m._risk_t, {k: 1000. for k in expected})

    def test_decay(self):
        self.write({'_ver': self.ver, '7': {'x': ['0.6', '940'], 'y': [.59, 940]}})
        with patch.object(core, 'ROUTE_RISK_HALF', 1):
            self.assertEqual(self.m._load_risk(self.md), {'x': .3})

    def test_read_pure(self):
        from 地图与寻路.导航记录 import decode_risk
        data = {'_ver': self.ver, '7': {'x': [4, 100]}}
        before = copy.deepcopy(data)
        result = decode_risk(data, 7, self.ver, 1000, 900)
        self.assertEqual(result, {'x': 2})
        result.clear()
        self.assertEqual(data, before)

    def test_navigation_cleanup(self):
        m = self.m
        for expected in (True, False, None, RuntimeError('fixture')):
            m._chained = 'left'
            m.kb = Mock()
            m._navigate = Mock(side_effect=[expected])
            if isinstance(expected, Exception):
                with self.assertRaisesRegex(RuntimeError, 'fixture'):
                    m.navigate(self.md, 7)
            else:
                self.assertIs(m.navigate(self.md, 7), expected)
            m.kb.release.assert_called_once_with('left')
            self.assertEqual((m._chained, m.nav_preview, m.topo_plan, m.nav_diagnostic),
                             (None, (), ((), ()), None))


    def test_save_pure(self):
        from 地图与寻路.导航记录 import encode_risk
        data = {'_ver': self.ver, '8': {'y': [3, 20]}}
        risk = {'x': 2.345, 'tiny': .299}
        before = copy.deepcopy((data, risk))
        result = encode_risk(data, 7, self.ver, 1000, risk)
        self.assertEqual(result['7'], {'x': [2.35, 1000]})
        self.assertEqual((data, risk), before)
        self.assertIsNot(result, data)

    def test_save_maps(self):
        self.write({'_ver': self.ver, '8': {'同名': [7, 10]}})
        self.m._graph = NS(risk={'同名': .3, 'below': .299, 'v': 3.14159})
        self.m._save_risk(self.md)
        raw = self.file.read_text('utf8')
        self.assertIn('同名', raw)
        self.assertEqual(json.loads(raw), {'_ver': self.ver, '8': {'同名': [7, 10]},
                                           '7': {'同名': [.3, 1000], 'v': [3.14, 1000]}})

    def test_save_reset(self):
        self.m._graph = NS(risk={})
        for raw in ('', '{"_ver":"old","8":{}}', '{'):
            self.file.write_text(raw, 'utf8')
            self.m._load_risk(self.md)
            self.m._save_risk(self.md)
            self.assertEqual(self.file.read_bytes(), raw.encode())

    def test_denied(self):
        self.write({'_ver': self.ver, '7': {'x': [2, 1]}})
        before = self.file.read_bytes()
        self.m._graph = NS(risk={'x': 3})
        with patch('配置与维护.配置存储.os.replace',side_effect=PermissionError('fixture')) as op:
            self.assertIsNone(self.m._save_risk(self.md))
            op.assert_called_once()
            self.assertEqual(self.m._risk_status85,'io')
        self.assertEqual(self.file.read_bytes(), before)

    def test_no_graph_or_learning(self):
        self.m._risk_file = Mock()
        self.m._save_risk(self.md)
        with patch.object(core, 'ROUTE_LEARN', False):
            self.m._learn_edge(self.md, NS(risk={}), object(), False)
        self.m._risk_file.assert_not_called()

    def test_invalid_save(self):
        self.write([])
        self.m._graph = NS(risk={'x': 2})
        self.m._save_risk(self.md)
        self.assertEqual(self.file.read_text('utf8'), '[]')

    def test_missing_then_backup(self):
        self.m._graph = NS(risk={'a': 3})
        self.m._save_risk(self.md)
        first = self.file.read_bytes()
        self.m._graph.risk['a'] = 4
        self.m._save_risk(self.md)
        backup = self.file.with_name('fixture.json.bak')
        self.assertEqual(backup.read_bytes(), first)
        self.file.unlink()
        self.assertEqual(self.m._load_risk(self.md), {'a': 3})
        self.m._save_risk(self.md)
        self.assertFalse(self.file.exists())
        self.file.write_bytes(b'{')
        self.assertEqual(self.m._load_risk(self.md), {'a': 3})
        self.m._save_risk(self.md)
        self.assertEqual(self.file.read_bytes(), b'{')
        self.assertEqual(backup.read_bytes(), first)

    def test_bad_backup_only(self):
        self.file.with_name('fixture.json.bak').write_bytes(b'')
        self.m._graph = NS(risk={})
        self.m._save_risk(self.md)
        self.assertFalse(self.file.exists())

    def test_local_isolation(self):
        for bad in ([True,1],[1,False],[1,float('nan')],[float('inf'),0],
                    [2,1e200], [3,-1], ['bad',3], '12', [1,2,3]):
            self.write({'_ver': self.ver, '7': {'bad': bad,'ok':[1,1000]}})
            before = self.file.read_bytes()
            self.assertEqual(self.m._load_risk(self.md), {'ok':1})
            self.m._graph = NS(risk={'ok':2})
            self.m._save_risk(self.md)
            self.assertEqual(self.file.read_bytes(), before)

    def test_sibling_damage(self):
        self.write({'_ver':self.ver,'8':[],'7':{'x':[1,1000]}})
        before = self.file.read_bytes()
        self.assertEqual(self.m._load_risk(self.md), {'x':1})
        self.m._graph = NS(risk={})
        self.m._save_risk(self.md)
        self.assertEqual(self.file.read_bytes(), before)

    def test_duplicate_key(self):
        raw = '{"_ver":"'+self.ver+'","7":{},"7":{}}'
        self.file.write_text(raw,'utf8')
        self.m._graph = NS(risk={'a':1})
        self.m._save_risk(self.md)
        self.assertEqual(self.file.read_text('utf8'),raw)

    def test_read_denied_sticky(self):
        self.write({'_ver':self.ver,'7':{'a':[1,1000]}})
        before = self.file.read_bytes()
        with patch.object(Path,'read_bytes',side_effect=PermissionError):
            self.assertEqual(self.m._load_risk(self.md),{})
        self.m._graph = NS(risk={})
        self.m._save_risk(self.md)
        self.assertEqual(self.file.read_bytes(),before)

    def test_interleaved(self):
        from 地图与寻路 import 导航记录 as r
        self.write({'_ver':self.ver,'meta':{'keep':[True,None]}})
        def save(mid, value, prev):
            return r.commit(self.file,mid,self.ver,1000,900,{'v':value},prev)
        a,b = [r.load(self.file,k,self.ver,1000,900) for k in (7,8)]
        a1,_ = save(7,1,a)
        b1,_ = save(8,2,b)
        self.assertEqual(save(7,9,a)[1],'conflict')
        self.assertEqual(save(8,2,b1)[1],'unchanged')
        self.assertEqual(save(7,3,a1)[1],'saved')
        self.assertEqual(json.loads(self.file.read_bytes()),
            {'_ver':self.ver,'7':{'v':[3,1000]},'8':{'v':[2,1000]},'meta':{'keep':[True,None]}})

    def test_wrong_map(self):
        self.m._load_risk(self.md)
        self.m._graph = NS(risk={'a':1})
        self.m._save_risk(NS(id=8))
        self.assertFalse(self.file.exists())
        self.assertEqual(self.m._risk_status85,'conflict')

    def test_invalid_memory(self):
        self.write({'_ver':self.ver,'7':{}})
        before = self.file.read_bytes()
        for v in (True,float('inf'),float('nan'),None):
            self.m._graph = NS(risk={'x':v})
            self.m._save_risk(self.md)
            self.assertEqual(self.file.read_bytes(),before)

    def test_faults(self):
        from 配置与维护 import 配置存储 as store
        self.write({'_ver':self.ver,'7':{}})
        before = self.file.read_bytes()
        self.m._graph = NS(risk={'x':2})
        for obj,fn in [(store.tempfile,'NamedTemporaryFile'),(store.os,'fsync'),(store.os,'replace')]:
            with patch.object(obj,fn,side_effect=OSError('fixture')):
                self.m._save_risk(self.md)
            self.assertEqual(self.file.read_bytes(),before)
            self.assertEqual(self.m._risk_status85,'io')

    def test_short_write(self):
        from 配置与维护 import 配置存储 as store
        real = store.tempfile.NamedTemporaryFile
        def short(**kw):
            f = real(**kw)
            write = f.write
            f.write = lambda data:write(data[:-1])
            return f
        self.file.write_bytes(b'original')
        with patch.object(store.tempfile,'NamedTemporaryFile',side_effect=short):
            with self.assertRaises(OSError):
                store.atomic(self.file,b'candidate')
        self.assertEqual(self.file.read_bytes(),b'original')
        self.assertEqual(list(self.file.parent.iterdir()),[self.file])

    def test_cleanup_after_replace(self):
        self.m._graph = NS(risk={'x':2})
        with patch.object(Path,'unlink',side_effect=PermissionError):
            self.m._save_risk(self.md)
        self.assertEqual(self.m._risk_status85,'committed_warning')
        self.assertEqual(self.m._load_risk(self.md),{'x':2})

    def test_concurrent_maps(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from 地图与寻路 import 导航记录 as r
        gate = threading.Barrier(4)
        def save(k):
            gate.wait(5)
            return r.commit(self.file,k,self.ver,1000,900,{'x':k},None)[1]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(save,range(1,5))),['saved']*4)
        for k in range(1,5):
            self.assertEqual(self.m._load_risk(NS(id=k)),{'x':k})

    def test_two_locations(self):
        from 地图与寻路 import 导航记录 as r
        other = self.file.with_name('other.json')
        self.assertEqual(r.location(self.file,other),other)
        self.write({'_ver':self.ver})
        self.assertEqual(r.location(self.file,other),self.file)
        other.write_bytes(b'')
        self.assertIsNone(r.location(self.file,other))
        self.assertFalse(r.load(None,7,self.ver,1000,900).writable)
        self.assertEqual(r.commit(None,7,self.ver,1000,900,{},None)[1],'conflict')

    def test_backup_damage(self):
        self.write({'_ver':self.ver,'7':{}})
        before = self.file.read_bytes()
        backup = self.file.with_name('fixture.json.bak')
        backup.write_bytes(b'{')
        self.m._graph = NS(risk={'a':1})
        self.m._save_risk(self.md)
        self.assertEqual(backup.read_bytes(),b'{')
        self.assertEqual(self.file.read_bytes(),before)

    def test_process_lock(self):
        import sys,subprocess
        from 地图与寻路 import 导航记录 as r
        self.write({'_ver': self.ver})
        before = self.file.read_bytes()
        code = ("import sys;from 地图与寻路 import 导航记录 as r;"
                "\ntry:r.commit(sys.argv[1],7,sys.argv[2],1000,900,{'x':5},None)"
                "\nexcept BlockingIOError:print('busy')")
        with r.writer(self.file):
            result = subprocess.run([sys.executable,'-B','-c',code,str(self.file),self.ver],
                                    timeout=15,capture_output=True,check=True)
            self.assertIn(b'busy',result.stdout)
        self.assertEqual(self.file.read_bytes(),before)
        self.assertEqual(r.commit(self.file,7,self.ver,1000,900,{'x':5},None)[1],'saved')

    def test_external_change_during_sync(self):
        from 配置与维护 import 配置存储 as store
        self.write({'_ver':self.ver,'7':{}})
        self.m._graph = NS(risk={'x':2})
        real = store.os.fsync
        calls = []
        def sync(fd):
            real(fd)
            calls.append(fd)
            if len(calls)==2:
                self.file.write_bytes(b'external')
        with patch.object(store.os,'fsync',side_effect=sync):
            self.m._save_risk(self.md)
        self.assertEqual(self.file.read_bytes(),b'external')
        self.assertEqual(self.m._risk_status85,'conflict')

    def test_backup_appears_during_creation(self):
        from 配置与维护 import 配置存储 as store
        self.m._graph = NS(risk={'x':2})
        backup = self.file.with_name('fixture.json.bak')
        with patch.object(store.os,'fsync',side_effect=lambda fd:backup.write_bytes(b'other')):
            self.m._save_risk(self.md)
        self.assertFalse(self.file.exists())
        self.assertEqual(backup.read_bytes(),b'other')
        self.assertEqual(self.m._risk_status85,'conflict')
