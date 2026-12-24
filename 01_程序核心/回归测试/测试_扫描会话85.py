import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import 战斗与巡逻.核心运行 as core


class Scanner(unittest.TestCase):
    def setUp(self):
        self.m = m = core.Motion.__new__(core.Motion)
        m._mob_detector = Mock(return_value=object())
        self.release = threading.Event()
        m._scan_loop = lambda: self.release.wait(5)
        self.addCleanup(m.stop_scanner)
        self.addCleanup(self.release.set)

    def test_no_detector(self):
        self.m._mob_detector.return_value = None
        self.m.start_scanner()
        self.assertIsNone(getattr(self.m, '_sthread', None))

    def test_repeat(self):
        m = self.m
        m.start_scanner()
        thread, lock = m._sthread, m._slock
        m.start_scanner()
        self.assertIs(thread, m._sthread)
        self.assertIs(lock, m._slock)
        self.assertTrue(thread.is_alive())
        self.release.set()
        m.stop_scanner()
        m.stop_scanner()
        self.assertIsNone(m._sthread)

    def test_start_failure(self):
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.m.start_scanner()
        self.assertIsNone(self.m._sthread)
        self.assertTrue(self.m._sstop)

    def test_timeout(self):
        m = self.m
        m.start_scanner()
        t = m._sthread
        m.stop_scanner()
        self.assertIs(m._sthread, t)
        self.assertTrue(t.is_alive())
        m.start_scanner()
        self.assertIs(m._sthread, t)
        self.release.set()
        m.stop_scanner()
        self.assertIsNone(m._sthread)

    def test_exception(self):
        m = self.m
        def crash():
            m._mob_result = ('old',)
            raise ValueError('synthetic')
        m._scan_loop = crash
        with patch.object(threading, 'excepthook') as hook:
            m.start_scanner()
            m._sthread.join(2)
            hook.assert_called_once()
        self.assertTrue(m._sstop)
        self.assertIsNone(m._mob_result)

    def test_parallel_start(self):
        m = self.m
        gate = threading.Barrier(5)
        workers = []
        def loop():
            workers.append(threading.current_thread())
            self.release.wait(4)
        def start():
            gate.wait(3)
            m.start_scanner()
        m._scan_loop = loop
        callers = [threading.Thread(target=start) for _ in range(4)]
        for t in callers:
            t.start()
        gate.wait(3)
        for t in callers:
            t.join(2)
        self.release.set()
        m.stop_scanner()
        self.assertEqual(len(workers), 1)
        self.assertEqual(m._mob_detector.call_count, 1)

    def test_result(self):
        from 视觉识别.扫描会话 import freeze_result
        tracks = [NS(tid=2, feet=[4,5], last_update=6, misses=0),
                  NS(tid=3, feet=[1,2], last_update=3, misses=1, vx=7)]
        result = freeze_result(1, tracks, ('frame',0,0,()), None)
        tracks[0].feet.clear()
        self.assertEqual(result, (1, ((2,4,5,6,0),(3,1,2,3,1)), ('frame',0,0,()), None, ((2,0),)))

    def test_late_worker(self):
        from 视觉识别.扫描会话 import session
        m = self.m
        stop = threading.Event()
        received = []
        def late():
            self.release.wait(3)
            received.append(session(m).put(m, stop, lambda: True, _mob_result=(9,)))
        m._scan_loop = late
        m.start_scanner()
        with patch('配置与维护.运行状态.retire', return_value=False):
            m.stop_scanner()
        self.release.set()
        m._sthread.join(2)
        self.assertEqual(received, [False])
        self.assertIsNone(m._mob_result)

    def test_old_worker(self):
        from 视觉识别.扫描会话 import session
        m = self.m
        m.start_scanner()
        old = m._sthread
        self.release.set()
        m.stop_scanner()
        self.release.clear()
        m.start_scanner()
        self.assertIsNot(old, m._sthread)
        with patch.object(threading, 'current_thread', return_value=old):
            self.assertFalse(session(m).put(m, threading.Event(), lambda: True, _mob_result=(1,)))
        self.assertIsNone(m._mob_result)

    def test_source_switch(self):
        from 视觉识别.扫描会话 import session
        m = self.m
        result = []
        def loop():
            result.append(session(m).put(m, threading.Event(), lambda: False, _mob_result=(1,)))
        m._scan_loop = loop
        m.start_scanner()
        m._sthread.join(2)
        self.assertEqual(result, [False])
        self.assertIsNone(m._mob_result)

    def test_concurrent_read(self):
        from 视觉识别.扫描会话 import session
        m = self.m
        written = threading.Event()
        def loop():
            session(m).put(m, threading.Event(), lambda: True, _mob_result=(7, ((1,2),)))
            written.set()
            self.release.wait(3)
        m._scan_loop = loop
        m.start_scanner()
        self.assertTrue(written.wait(2))
        with m._slock:
            snapshot = m._mob_result
        self.release.set()
        m.stop_scanner()
        self.assertEqual(snapshot, (7, ((1,2),)))
        self.assertIsNone(m._mob_result)

    def test_cancel_loading(self):
        m = self.m
        entered = threading.Event()
        def load():
            entered.set()
            self.release.wait(3)
            return object()
        m._mob_detector = load
        m._scan_loop = Mock()
        caller = threading.Thread(target=m.start_scanner)
        caller.start()
        try:
            self.assertTrue(entered.wait(2))
            m.stop_scanner()
        finally:
            self.release.set()
            caller.join(2)
        self.assertIsNone(m._sthread)
        m._scan_loop.assert_not_called()


    def test_drop_after_stop(self):
        m = self.m
        ready = threading.Event()
        def loop():
            ready.set()
            self.release.wait(3)
            m._note_drops(NS(), None, None)
        m._scan_loop = loop
        with patch.object(core, 'MODE', 'fixed'):
            m.start_scanner()
            self.assertTrue(ready.wait(2))
            with patch('配置与维护.运行状态.retire', return_value=False):
                m.stop_scanner()
            self.release.set()
            m._sthread.join(2)
        self.assertEqual(m.drops_seen, (0, None))

    def test_clear_preview(self):
        m = self.m
        m.start_scanner()
        m.player_view = (123, {})
        m.drops_world = [1]
        self.release.set()
        m.stop_scanner()
        self.assertIsNone(m.player_view)
        self.assertEqual(m.drops_world, [])

