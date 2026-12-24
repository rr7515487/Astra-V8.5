"""Astra V8.5 核心接口。只用隔离副本，不实例化输入设备或联网。"""
import ast
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

CORE = '战斗与巡逻.核心运行'
ROOT = Path(__file__).resolve().parents[1]
EXPECTED = '35a17dc944ce3986c3c27bc8e01ef3cf0d6d00df7dd9a183e61f396184157cbd'


def contract():
    """按源码定义生成稳定接口表，避免包含对象地址与动态配置值。"""
    code = (ROOT / '战斗与巡逻/核心运行.py').read_text('utf-8-sig')
    items = {}
    def collect(body, prefix=''):
        for node in body:
            if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            name = prefix + node.name
            item = {'kind': type(node).__name__,
                    'decorators': [ast.unparse(d) for d in node.decorator_list]}
            if isinstance(node, ast.ClassDef):
                item['bases'] = [ast.unparse(b) for b in node.bases]
                collect(node.body, name + '.')
            else:
                item['args'] = ast.unparse(node.args)
                item['returns'] = ast.unparse(node.returns) if node.returns else None
            items[name] = item
    tree = ast.parse(code)
    collect(tree.body)
    # S3 保留同一个冻结摘要，沿显式别名检查迁出类的真实签名和装饰器。
    if '_FrameClock' not in items:
        bindings = [alias for node in tree.body if isinstance(node, ast.ImportFrom)
                    and node.module == '视觉识别.帧时钟' and node.level == 0
                    for alias in node.names if alias.asname == '_FrameClock']
        if len(bindings) != 1 or bindings[0].name != 'FrameClock':
            raise AssertionError('帧时钟兼容导入缺失')
        source = (ROOT / '视觉识别/帧时钟.py').read_text('utf-8-sig')
        clock, = [c for c in ast.parse(source).body
                  if isinstance(c, ast.ClassDef) and c.name == 'FrameClock']
        clock.name = '_FrameClock'
        collect([clock])
    return items


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def require_identity(core, ui, event):
    if sys.modules.get(CORE) is not core or ui.bot is not core:
        raise AssertionError('核心模块身份变化')
    if core.STOP_EVENT is not event or ui.bot.STOP_EVENT is not event:
        raise AssertionError('停止事件被替换')
    if ui.normalize_route is not core.normalize_route:
        raise AssertionError('界面入口与核心入口不一致')


def isolated(code):
    if not ROOT.name.startswith('review85_'):
        raise RuntimeError('请使用离线验证/界面检查.py --extra 回归测试.测试_核心边界85')
    proc = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c',
                           'import sys,os;sys.path.insert(0,os.getcwd())\n' + code],
                          cwd=ROOT, capture_output=True, encoding='utf8', timeout=40)
    if proc.returncode:
        raise AssertionError(proc.stdout + proc.stderr)
    return json.loads(proc.stdout.splitlines()[-1])


PROBE = """
import json, threading, inspect, sys, os
from pathlib import Path
start = Path.cwd()
threads = set(threading.enumerate())
import 战斗与巡逻.核心运行 as core
stop = core.STOP_EVENT
import 界面组件.界面公共组件 as ui
assert Path(core.__file__).resolve() == start/'战斗与巡逻/核心运行.py'
assert core is ui.bot is sys.modules['战斗与巡逻.核心运行']
assert ui.normalize_route is core.normalize_route
assert stop is ui.bot.STOP_EVENT and not stop.is_set()
assert not core._CONFIG_ERROR
assert Path.cwd() == start
assert set(threading.enumerate()) == threads
assert issubclass(core.FlowerTimeout62, core.StopBot)
assert issubclass(core.PickupInterrupted, core.StopBot)
print(json.dumps(dict(exports=sorted(k for k in vars(core) if not k.startswith('_')),
    config_keys=sorted(core._CONFIG_KEYS85),tuple_keys=sorted(core._TUPLE_KEYS85),
    cwd_same=True, thread_delta=0, shared_stop=True, module=core.__name__,
    route=str(inspect.signature(core.normalize_route)))))
"""


class Frozen(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(digest(contract()), EXPECTED)

    def test_signature_negative(self):
        changed = contract()
        changed['normalize_route']['args'] = 'route, incompatible=True'
        self.assertNotEqual(digest(changed), EXPECTED)

    def test_identity_and_negative_controls(self):
        import 战斗与巡逻.核心运行 as core
        import 界面组件.界面公共组件 as ui
        stop = core.STOP_EVENT
        require_identity(core, ui, stop)
        with self.assertRaisesRegex(AssertionError,'停止事件'):
            require_identity(core, ui, threading.Event())
        with patch.dict(sys.modules, {CORE: None}):
            with self.assertRaisesRegex(AssertionError,'模块身份'):
                require_identity(core, ui, stop)
        require_identity(core, ui, stop)

    def test_clean_import(self):
        data = isolated(PROBE)
        self.assertEqual(data['route'],'(route)')
        self.assertEqual(digest(data), '5d767936589c42542e6c40314fb44973bccd56b5df7f83c6e5749c66413ab6d9')

    def test_cleanup_order(self):
        import 战斗与巡逻.核心运行 as core
        from 配置与维护 import 运行状态 as runtime
        owner = Mock()
        owner._run_session80.side_effect = RuntimeError('fixture')
        order = []
        def record(label):
            return lambda *args: order.append(label)
        owner.kb.release_all.side_effect = record('release')
        owner.motion.stop_scanner.side_effect = record('scanner')
        owner.per.stop_async.side_effect = record('capture')
        owner.journal.flush.side_effect = record('flush')
        with patch.object(runtime, 'retire', side_effect=record('retire')):
            with self.assertRaisesRegex(RuntimeError,'fixture'):
                core.Bot.run(owner)
        self.assertEqual(order, ['release','scanner','capture','retire','flush'])

    def test_finish_token_order(self):
        from 配置与维护 import 运行状态 as runtime
        order = []
        ui = Mock()
        token = ui._active_run80 = object()
        ui._bot_ended.side_effect = lambda: order.append('end')
        def report(owner, data):
            self.assertIsNone(owner._active_run80)
            order.append('report')
        for t in (object(),token,token):
            runtime.finish(ui,t,{'ok': True},report)
        self.assertEqual(order,['end','report'])


class RouteContract(unittest.TestCase):
    def test_examples(self):
        from copy import deepcopy
        from 战斗与巡逻 import 核心运行 as core
        from 界面组件 import 界面公共组件 as ui
        def row(p, x=None, dwell=None):
            return dict(p=p, x=x, dwell=dwell)
        for given, expected in [
                (None, []), ([], []), ('', []),
                ([7,6,7], [row(7),row(6),row(7)]),
                ([{'p':'7','x':'0','dwell':'0'}], [row(7,0,0.0)]),
                ([{'p':5,'x':'','dwell':''},'bad',None], [row(5)]),
                ([{},0,{'p':'4','x':'-3','dwell':'2.5'},'8'], [row(0),row(4,-3,2.5),row(8)]),
                ([{'p':3,'x':'bad'},{'p':4,'dwell':[]},9],[row(9)])]:
            with self.subTest(given=given):
                before = deepcopy(given)
                for fn in (core.normalize_route, ui.normalize_route):
                    result = fn(given)
                    self.assertEqual(given, before)
                    self.assertIs(type(result), list)
                    self.assertEqual(result, expected)
                    for actual, reference in zip(result, expected):
                        self.assertIs(type(actual), dict)
                        for key in reference:
                            self.assertIs(type(actual[key]), type(reference[key]))

    def test_route_fresh_objects_and_exceptions(self):
        from 战斗与巡逻 import 核心运行 as core
        item = {'p': 4, 'x': 5}
        one = core.normalize_route([item,item])
        two = core.normalize_route([item,item])
        self.assertIsNot(one, two)
        self.assertIsNot(one[0], one[1])
        one[0]['x'] = -8
        self.assertEqual((two[0]['x'],one[1]['x'],item['x']),(5,5,5))
        with self.assertRaises(OverflowError):
            core.normalize_route([float('inf')])
        with self.assertRaises(TypeError):
            core.normalize_route(12)
        with patch.object(core, 'normalize_route', return_value=['fixture']) as replaced:
            self.assertEqual(core.normalize_route([]), ['fixture'])
            replaced.assert_called_once_with([])



class RouteSplit(unittest.TestCase):
    def test_import_without_core_or_tk(self):
        result = isolated("""
import sys, os, threading, json
from pathlib import Path
before = Path.cwd(), set(threading.enumerate())
files = set(Path.cwd().iterdir())
from 战斗与巡逻 import 路线格式 as routes
assert '战斗与巡逻.核心运行' not in sys.modules
assert 'tkinter' not in sys.modules and '界面组件.界面公共组件' not in sys.modules
assert (Path.cwd(), set(threading.enumerate())) == before
assert files == set(Path.cwd().iterdir())
print(json.dumps(routes.normalize_route([0,7])))
""")
        self.assertEqual([x['p'] for x in result],[0,7])
        leaf = ast.parse((ROOT / '战斗与巡逻/路线格式.py').read_text('utf-8-sig'))
        self.assertFalse(any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(leaf)))

    def test_forwarding_and_failure(self):
        from 战斗与巡逻 import 核心运行 as core, 路线格式 as routes
        from 界面组件 import 界面公共组件 as ui
        self.assertEqual(inspect.signature(routes.normalize_route),inspect.signature(core.normalize_route))
        self.assertIs(ui.normalize_route,core.normalize_route)
        route = [7,{'p':'8'}]
        marker = object()
        with patch.object(routes,'normalize_route',return_value=marker) as impl:
            self.assertIs(core.normalize_route(route),marker)
            self.assertIs(ui.normalize_route(route),marker)
            self.assertEqual(impl.call_count,2)
            self.assertTrue(all(c.args[0] is route for c in impl.call_args_list))
        with patch.object(routes,'normalize_route',side_effect=RuntimeError('route-probe')):
            with self.assertRaisesRegex(RuntimeError,'route-probe'):
                ui.normalize_route(route)

    def test_independent_entry(self):
        from 战斗与巡逻 import 核心运行 as core, 路线格式 as routes
        from 界面组件 import 界面公共组件 as ui
        for fn in (core.normalize_route, ui.normalize_route, routes.normalize_route):
            self.assertEqual(fn(iter([5,5,{'p':'0','dwell':'0'}])), [
                dict(p=5,x=None,dwell=None),dict(p=5,x=None,dwell=None),dict(p=0,x=None,dwell=0.0)])
            with self.assertRaises(OverflowError):
                fn([float('inf')])

class Ownership85(unittest.TestCase):
    def test_headless(self):
        result = isolated("""
import sys,os,threading,json
from pathlib import Path
start = Path.cwd()
threads = set(threading.enumerate())
from 配置与维护 import 配置存储 as store, 运行状态
assert store.normalize({'LOOT_MAX_SEC':0})['LOOT_MAX_SEC']==0
assert 'tkinter' not in sys.modules and '配置与维护.设置审查' not in sys.modules
assert start==Path.cwd() and set(threading.enumerate())==threads
print(json.dumps(True))
""")
        self.assertTrue(result)

    def test_legacy_rules(self):
        from 配置与维护 import 设置审查 as review, 配置存储 as store
        for key in ('sanitize','number','LIMITS','PAIRS'):
            self.assertIs(getattr(store,key),getattr(review,key))
        self.assertEqual(review.sanitize({'LOOT_DWELL':[4,0]}),{'LOOT_DWELL':[0,4]})
        with self.assertRaises(ValueError):
            store.normalize({'LOOT_MAX_SEC':True},strict=True)

    def test_token(self):
        from types import SimpleNamespace
        from 配置与维护 import 运行状态 as rt
        a = SimpleNamespace()
        t = rt.begin_run(a)
        self.assertIsNone(rt.begin_run(a))
        self.assertFalse(rt.release_run(a,object()))
        self.assertTrue(rt.release_run(a,t))
        next_token = rt.begin_run(a)
        self.assertIsNot(next_token,t)
        self.assertFalse(rt.claim_run(a,t))
        self.assertFalse(rt.release_run(a,t))
        self.assertIs(a._active_run80,next_token)

    def test_one_claim(self):
        from concurrent.futures import ThreadPoolExecutor
        from types import SimpleNamespace
        from 配置与维护 import 运行状态 as rt
        a = SimpleNamespace()
        t = rt.begin_run(a)
        barrier = threading.Barrier(4)
        def claim(i):
            barrier.wait(5)
            return rt.claim_run(a,t)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(claim,range(4))),1)
        self.assertTrue(rt.release_run(a,t))
        self.assertFalse(rt.claim_run(a,None))

    def test_close_and_callback(self):
        from types import SimpleNamespace
        from 配置与维护 import 运行状态 as rt
        a = SimpleNamespace(_closing=True)
        self.assertIsNone(rt.begin_run(a))
        a._closing = False
        t = rt.begin_run(a)
        end,show = Mock(),Mock()
        for k in (None,object(),t,t):
            rt.finish(a,k,'report',show,ended=end)
        end.assert_called_once_with()
        show.assert_called_once_with(a,'report')

    def test_task_api(self):
        import 战斗与巡逻.核心运行 as core
        self.assertIs(core._task_api85,core)
        self.assertIs(core._task_api85.StopBot,core.StopBot)
        self.assertIs(core._task_api85.STOP_EVENT,core.STOP_EVENT)
