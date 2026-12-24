"""S2/S3 仅使用临时副本、内存样本和模拟句柄。"""
import inspect
import itertools
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

from 回归测试.测试_核心边界85 import isolated


class Observation(unittest.TestCase):
    def test_sources(self):
        from 视觉识别.观测规则 import same_observation85
        from 战斗与巡逻 import 核心运行 as core
        self.assertEqual(inspect.signature(same_observation85), inspect.signature(core.same_observation85))
        per = Obj(source_epoch85=7, md=Obj(id='m'))
        for t, e, m in itertools.product((None, 8, 9), (None, 7, 8), (None, 'm', 'n')):
            fields = dict(position_time85=t, source_epoch85=e, map_id85=m)
            st = Obj(**{k:v for k,v in fields.items() if v is not None})
            for fn in (core.same_observation85, same_observation85):
                self.assertIs(fn(per, st, 8), t != 9 and e != 8 and m != 'n')
        self.assertTrue(same_observation85(Obj(), Obj(), 0))
        self.assertFalse(same_observation85(per, Obj(map_id85=None), 8))

    def test_policy(self):
        from 视觉识别.观测规则 import perception_rate
        from 战斗与巡逻 import 核心运行 as core
        self.assertEqual(inspect.signature(perception_rate), inspect.signature(core.perception_rate))
        for x, expected in [(65,60),(66,45),(434,45),(435,60),(None,45)]:
            state = Obj(ok=True, x=x, platform=Obj(x_min=0,x_max=500))
            self.assertEqual(perception_rate('自适应','platform',state),expected)
        for policy in (15,'30',45,'60'):
            self.assertEqual(perception_rate(policy,'fixed',urgent=True),int(policy))
            self.assertEqual(perception_rate(policy,'fixed',slow=True),4)
        self.assertEqual(perception_rate(None,'grab',Obj(on_ladder=True)),60)
        self.assertEqual(perception_rate(None,'platform',Obj(ok=True)),60)

    def test_forward(self):
        from 视觉识别 import 观测规则 as rules
        from 战斗与巡逻 import 核心运行 as core
        with patch.object(rules,'same_observation85',return_value=False) as check:
            self.assertFalse(core.same_observation85(None,None,1))
            check.assert_called_once_with(None,None,1)
        with patch.object(rules,'perception_rate',side_effect=ValueError('fixture')):
            with self.assertRaisesRegex(ValueError,'fixture'):
                core.perception_rate(30,'fixed')

    def test_pure_import(self):
        self.assertTrue(isolated("""
import json, threading
before = os.getcwd(), set(threading.enumerate())
from 视觉识别 import 观测规则
assert before == (os.getcwd(), set(threading.enumerate()))
assert '战斗与巡逻.核心运行' not in sys.modules and 'tkinter' not in sys.modules
print(json.dumps(True))
"""))


class Alarm(unittest.TestCase):
    def test_format(self):
        import io, wave
        from 数据与分析.提示音生成 import build_alarm_wav
        data = build_alarm_wav()
        self.assertIs(type(data),bytes)
        with wave.open(io.BytesIO(data),'rb') as f:
            self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()),
                             (1,2,22050,26460))
        self.assertEqual(data,build_alarm_wav())

    def test_cache(self):
        from 数据与分析 import 提示音生成 as audio
        from 战斗与巡逻 import 核心运行 as core
        with patch.object(core,'_ALARM_WAV',None), patch.object(audio,'build_alarm_wav',wraps=audio.build_alarm_wav) as build:
            first = core._alarm_wav()
            self.assertIs(core._alarm_wav(),first)
            build.assert_called_once_with()
            self.assertEqual(first,audio.build_alarm_wav())

    def test_failed_build(self):
        from 数据与分析 import 提示音生成 as audio
        from 战斗与巡逻 import 核心运行 as core
        with patch.object(core,'_ALARM_WAV',None), patch.object(audio,'build_alarm_wav',side_effect=ValueError):
            with self.assertRaises(ValueError):
                core._alarm_wav()
            self.assertIsNone(core._ALARM_WAV)


class Clock(unittest.TestCase):
    def test_import(self):
        self.assertTrue(isolated("""
import ctypes, json, threading
from unittest.mock import patch
before = os.getcwd(), set(threading.enumerate())
with patch.object(ctypes,'WinDLL',create=True) as loader:
    from 视觉识别.帧时钟 import FrameClock
    from 数据与分析.提示音生成 import build_alarm_wav
    loader.assert_not_called()
assert before == (os.getcwd(), set(threading.enumerate()))
assert '战斗与巡逻.核心运行' not in sys.modules and 'tkinter' not in sys.modules
print(json.dumps(True))
"""))

    def test_alias(self):
        from 战斗与巡逻 import 核心运行 as core
        from 视觉识别.帧时钟 import FrameClock
        self.assertIs(core._FrameClock,FrameClock)

    def test_init_fallback(self):
        from 视觉识别.帧时钟 import FrameClock
        for error in (AttributeError,OSError):
            with patch('ctypes.WinDLL',side_effect=error,create=True), patch('time.sleep') as delay:
                with FrameClock() as timer:
                    self.assertIsNone(timer.handle)
                    timer.sleep(0)
                    timer.sleep(-1)
                    timer.sleep(.02)
                delay.assert_called_once_with(.02)

    def test_wait_and_close(self):
        from 视觉识别.帧时钟 import FrameClock
        for arm,status in [(True,0),(False,0),(True,258)]:
            dll=Mock()
            dll.CreateWaitableTimerExW.return_value=123
            dll.SetWaitableTimer.return_value=arm
            dll.WaitForSingleObject.return_value=status
            with patch('ctypes.WinDLL',return_value=dll,create=True),patch('time.sleep') as delay:
                with FrameClock() as timer:
                    timer.sleep(.01)
                    self.assertEqual(timer.due.value,-100000)
                timer.__exit__(None,None,None)
                self.assertIsNone(timer.handle)
                dll.CloseHandle.assert_called_once_with(123)
                if arm:
                    dll.WaitForSingleObject.assert_called_once_with(123,30)
                else:
                    dll.WaitForSingleObject.assert_not_called()
                if arm and status==0:
                    delay.assert_not_called()
                else:
                    delay.assert_called_once_with(.01)

    def test_exception_exit(self):
        from 视觉识别.帧时钟 import FrameClock
        dll=Mock()
        dll.CreateWaitableTimerExW.return_value=22
        with patch('ctypes.WinDLL',return_value=dll,create=True):
            with self.assertRaisesRegex(RuntimeError,'fixture'):
                with FrameClock():
                    raise RuntimeError('fixture')
        dll.CloseHandle.assert_called_once_with(22)

